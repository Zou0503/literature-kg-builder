---
name: literature-kg-builder
description: 面向 Bohrium 赛题「阅读15｜文献知识图谱构建」（challenge product-arena-10-760d1a0b）的实体识别与跨篇证据绑定工作流：对给定的多篇论文 JATS 段落文本，逐篇独立抽取 method/material/metric/conclusion 实体与 uses/compares_with/supports/contradicts 关系，每个节点和边绑定 source_id、JATS 段落 ID 与逐字证据片段，跨篇同名实体按上下文规则判定合并或不合并并记录理由，输出含 merge_decisions 与 uncertainties 的结构化 JSON，并用脚本校验结构和证据、执行至少 3 类查询。适用于「按赛题要求从两篇论文构建带证据的知识图谱」「抽取实体和关系并绑定 JATS 段落锚点与原文证据」「跨篇同名实体判断是否合并」。不用于单篇论文笔记（用 paper-card-notes）、逐段翻译（用 literature-translation）或原子断言拆解（用 nanopub-assertion-extraction）。
---

# 文献知识图谱构建：实体识别 + 跨篇证据绑定

对赛题给定的多篇论文段落文本构建小型知识图谱。设计依据两条外部方法论：抽取时强制附带文本证据片段、验证时回查证据是否支撑断言（agentic 本体约束 KG 框架的思路）；跨篇同名实体只把字符串匹配当候选，由上下文决定是否指向同一对象（别名检索 + 上下文消歧的思路）。

## 硬性约束（全程不可违反）

1. **位置锚点只用 JATS 段落 ID**（如 `p-001`、`sec-2-p-3`）。输入包没有 PDF 页码概念，禁止把自建页序称为原 PDF 页码，禁止在任何输出字段中使用页码。
2. **不预写答案**。本技能只定义流程、规则与 schema；处理具体案例时，所有实体、关系、证据片段必须来自当次输入文本。本技能文件中的示例全部为虚构，不得当作真实案例内容复用。
3. **每篇论文独立处理**。每个节点和边必须携带 `source_id`（`primary`/`secondary`）与 `paragraph_id`；边的证据只能来自单篇论文，不得把不同论文的条件、样本和数值结果合成一个结论。
4. **不强迫合并**。跨篇同名实体必须逐对判定，合并与不合并都要记录可复核的理由。

## 输入契约

期望的输入（赛题案例包或其整理结果）为 JSON 或等价结构：

```json
{
  "case_id": "...",
  "papers": [
    {"source_id": "primary", "role": "primary", "metadata": {},
     "paragraphs": [{"paragraph_id": "p-001", "text": "..."}]},
    {"source_id": "secondary", "role": "secondary", "metadata": {},
     "paragraphs": [{"paragraph_id": "p-001", "text": "..."}]}
  ]
}
```

若输入是原始 JATS XML，先解析出 `<sec>`/`<p>` 的段落 ID 与文本，组织成上述结构；段落 ID 一律沿用 JATS 原 ID。

若手头只有 PDF（练习或自测材料），用转换脚本生成等价输入：

```bash
python3 scripts/pdf_to_paragraphs.py <paper.pdf> <case_id> <source_id> <primary|secondary> [out.json]
```

该脚本按坐标做双栏切分、物理行合并、首行缩进分段、断词重组，产出 JATS 风格的**合成**段落 ID（`p-001` / `sec-N-p-M`）。三条注意：

1. 合成 ID 只是定位锚点，**不是 PDF 页码**，交付材料中不得如此表述；
2. 转换产物必须先抽查再使用：首页双栏可能把摘要后半句与作者单位脚注并入同一段、图注/表格文字可能嵌在正文段落中、个别句子会跨段截断——引用证据时绕开这些碎块，受影响的段落记入 `uncertainties`；
3. 正式赛题输入以组织方 JATS 为准，本脚本不用于替代官方段落划分。

## 工作流程

0. **准备输入**：按输入契约取得段落 JSON（JATS 解析或 PDF 转换）。
1. **校验输入**：缺少 `case_id`、`papers`、`source_id` 或段落文本等必要字段时，不继续抽取；输出中列出缺失字段名，`status` 置为 `无法判断`。
2. **逐篇抽取实体**：对每篇论文独立处理，抽取 `method`（方法）、`material`（材料）、`metric`（指标）、`conclusion`（结论）四类实体（确有需要的扩展类型允许，但核心四类必须覆盖）。每个实体记录：`entity_id`（自动生成，建议 `n-001` 起顺序编号）、`label`（原文表述）、`entity_type`、`source_id`、`paragraph_id`、`evidence_quote`（支撑该实体的**最短连续**原文片段，逐字摘录，不得改写）。某段落无法提取任何实体时，记入 `uncertainties` 并继续。
3. **逐篇抽取关系**：只建立有直接原文证据支持的关系，核心类型 `uses` / `compares_with` / `supports` / `contradicts`。每条边记录 `subject_id`、`object_id`、`relation_type`、`source_id`、`paragraph_id`、`evidence_quote`、`condition`（原文有适用条件必录，无则填 `"none"`）。找不到证据片段支撑的关系**不得建边**，把该候选关系及原因记入 `uncertainties`。允许存在没有边的孤立节点：某结论或实体与图中其他节点之间没有核心关系类型可表达的、且有原文证据的关系时，保留节点即可，不要为连边而勉强选择关系类型。
4. **跨篇合并判定**：对不同论文间 label 相同或相似（含全称/缩写）的实体对，按 [references/merge-rules.md](references/merge-rules.md) 的判定流程与可合并/不得合并条件逐对判定，每条判定写入 `merge_decisions` 并附引用双方上下文的理由。
5. **组装输出**：按 [references/output-schema.md](references/output-schema.md) 输出 JSON（`case_id`、`papers`、`nodes`、`edges`、`merge_decisions`、`status`、`uncertainties`），可参照 [assets/output_template.json](assets/output_template.json)。
6. **脚本校验**：运行结构校验，通过后才能交付：

```bash
python3 scripts/validate_kg.py <output.json> <case_input.json>
```

   提供案例输入时脚本会额外回验每条 `evidence_quote` 确为其段落文本的逐字子串（比对前双方做 Unicode NFKC 规范化、断词重组与空白压缩，以兼容不同抽取管线的差异；引用本身仍须逐字），并检查合并判定覆盖：跨篇 **label 相同** 的实体对缺判定为错误，**label 相似**（缩写/全称、词集包含）的实体对缺判定为警告。校验失败必须修正后重跑。
7. **执行查询**：交付材料需展示至少 3 个真实执行的查询及结果，用查询脚本完成：

```bash
python3 scripts/run_queries.py <output.json> conclusions-for-method "<某方法 label>"
python3 scripts/run_queries.py <output.json> nonmerge-pairs
python3 scripts/run_queries.py <output.json> edge-info <边的序号>
```

   查询结果必须返回节点/边及其 `evidence_quote`；把实际执行的命令与 JSON 结果一并纳入交付说明。

## 异常处理汇总

| 异常 | 处理 |
|---|---|
| 输入缺必要字段 | 输出缺失字段名，`status: 无法判断`，不做抽取 |
| 某篇论文某段落提取不到实体 | 记入 `uncertainties`，继续处理其余段落 |
| 候选关系找不到证据片段 | 不建立该边，记入 `uncertainties` |
| 跨篇同名实体上下文不足以确认同一对象 | 判 `not_merge`，理由写明「上下文不足以确认同一对象」 |
| 部分完成（有 uncertainties 但主体可用） | `status: partial` |

## 交付清单

- 输出 JSON（通过 `validate_kg.py` 校验）
- 至少 3 个真实查询的命令与结果（含 evidence_quote）
- `uncertainties` 非空时的简要说明
