# 使用与方法说明：literature-kg-builder

## 1. 用途与适用场景

对赛题给定的两篇论文段落文本（`primary-material.json` / `secondary-material.json`，
JATS 段落 ID 锚点）构建小型知识图谱：逐篇独立抽取 method / material / metric /
conclusion 实体与 uses / compares_with / supports / contradicts 关系，每个节点和边
绑定 `source_id`、JATS `paragraph_id` 与逐字证据片段；跨篇同名/相似实体按上下文
规则判定合并或不合并并逐条记录理由；输出结构化 JSON 并支持真实查询回查证据。

适用条件：输入为带 JATS 段落 ID 的段落文本（组织方 JSON 或解析后的 JATS XML）。
仅聚焦上述一个问题，不是完整的文献知识图谱系统；不处理扫描件 OCR。

## 2. 完整调用步骤

1. **准备输入**：组织方案例按 `/input/case.json` 提供两篇论文段落（JATS 段落 ID）。
   若为 JATS XML，先解析 `<sec>`/`<p>` 原 ID 组织成
   `{case_id, papers: [{source_id, role, metadata, paragraphs: [{paragraph_id, text}]}]}`。
   自测只有 PDF 时：`python3 scripts/pdf_to_paragraphs.py <pdf> <case_id> <source_id> <primary|secondary> out.json`。
2. **校验输入**：缺 `case_id`/`papers`/`source_id`/段落文本时停止抽取，输出缺失字段名，
   `status: 无法判断`。
3. **逐篇抽取实体与关系**：按 SKILL.md 工作流步骤 2–3 执行；证据须为所属段落内的
   最短连续逐字片段；无证据的关系不建边并记入 `uncertainties`。
4. **跨篇合并判定**：对跨篇同名/相似实体对按 `references/merge-rules.md` 逐对判定
   `merge`/`not_merge` 并写可复核理由；证据不足一律 `not_merge`。
5. **组装输出**：按 `references/output-schema.md` 产出含 `case_id`、`papers`、`nodes`、
   `edges`、`merge_decisions`、`status`、`uncertainties` 的 JSON。
6. **自查**：`python3 scripts/validate_kg.py result.json case.json`，必须无 ERROR
   （WARNING 需逐条确认）；随后用 `run_queries.py` 执行查询验证可回查性。

## 3. 输入输出解释

- **输入**：`case_id`；每篇论文 `source_id`（`primary`/`secondary`）、`role`、`metadata`、
  `paragraphs`（`paragraph_id` 为组织方 JATS 段落 ID，`text` 为段落正文；行内公式已线性化）。
- **输出节点**：`entity_id`（自动生成）、`label`（原文表述）、`entity_type`、
  `source_id`、`paragraph_id`、`evidence_quote`。
- **输出边**：`subject_id`、`object_id`、`relation_type`、`source_id`、`paragraph_id`、
  `evidence_quote`、`condition`（无适用条件填 `"none"`）。
- **合并记录**：`merge_decisions` 每条含 `node_ids`（2 个）、`decision`、`reason`。
- **状态**：`ok` / `partial`（附 `uncertainties`）/ `无法判断`（缺必要字段）。
  每个节点和边均可经 `(source_id, paragraph_id, evidence_quote)` 回到原文位置与片段。

## 4. 关键方法

- **证据绑定**：抽取时强制附最短连续原文片段；提交前用 `validate_kg.py` 把每条
  `evidence_quote` 与其 `(source_id, paragraph_id)` 段落文本做子串回验（比对前双方做
  Unicode NFKC、断词重组、空白压缩，兼容抽取管线差异；引用本身仍须逐字）。
- **逐篇独立**：边只允许建立在单篇论文的证据之上；不同论文的条件、样本、数值
  不得合成一个结论。
- **合并判定**：字符串相同仅作候选；核对双方段落的样本/数据集/模型实例/实验条件，
  命中"不同对象"信号或证据不足即判 `not_merge` 并记录理由，不强迫别名合并。
- **锚点纪律**：位置一律为组织方 JATS 段落 ID；本工作流不生成、不使用 PDF 页码。

## 5. 最小调用示例（自测示例，非正式案例结果）

输入、调用与输出见 `example_run/`：

- 输入：`example_run/kg_output/ulm_case.json`（一篇真实论文经
  `pdf_to_paragraphs.py` 转换的 119 个合成锚点段落；合成 ID 不对应 PDF 页码）
- 调用：按第 3 节步骤 2–5 人工执行抽取，随后
  `python3 scripts/validate_kg.py ulm_kg.json ulm_case.json`（日志见
  `example_run/validation/validate_kg.log`，通过）
- 示意输出：`example_run/kg_output/ulm_kg.json`（23 节点 / 17 边）
- 查询示例：`example_run/queries/QUERIES.md` 记录 3 条真实执行的查询命令，
  结果存 `q1/q2/q3_*.json`

**以上输出仅用于说明接口与完整使用流程，为自测示例，不冒充正式案例结果。**
正式 3 个固定案例由平台统一运行本 Skill 产生。

## 6. 限制

- 跨篇合并的实质判定依赖上下文证据密度；证据不足时保守判 `not_merge`，可能漏并
  真正同一的对象（理由中可溯）。
- `pdf_to_paragraphs.py` 的自测转换在首页双栏处可能混入脚注/图注碎块、个别句子跨段
  截断；受污染段落应绕开并记入 `uncertainties`。正式输入以组织方 JATS 为准。
- 实体/关系类型覆盖核心四类，扩展类型（如 dataset）校验时给 WARNING，需人工确认。
- 不支持图像、补充材料与未线性化公式的证据定位。

## 7. 失败处理

| 异常 | 处置 |
|---|---|
| 输入缺必要字段 | 输出缺失字段名，`status: 无法判断`，不做抽取 |
| 段落无法提取实体（公式/表格碎片等） | 记入 `uncertainties`，继续其余段落 |
| 候选关系找不到证据片段 | 不建边，记入 `uncertainties` |
| 跨篇同名实体上下文不足 | 判 `not_merge`，理由写明「上下文不足以确认同一对象」 |
| 校验 ERROR（证据非逐字、缺合并判定、引用不存在实体等） | 修正后重跑 `validate_kg.py`，通过后方能交付 |
| 查询无结果 | 返回空结果（退出码 0），属正常；查询语法错误退出码 2 |

