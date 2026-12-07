# 输出 JSON 结构定义

最终交付为一个 JSON 对象。下列每个字段均为必填；示例中的实体、论文、片段全部为虚构，仅用于说明格式。

## 顶层字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `case_id` | string | 本案例标识，取自输入 |
| `papers` | array | 每篇论文一条：`source_id`、`role`（`primary`/`secondary`）、`metadata`（标题、作者、年份等，按输入给什么记什么） |
| `nodes` | array | 实体节点，见下 |
| `edges` | array | 关系边，见下 |
| `merge_decisions` | array | 跨篇合并/不合并判定记录，见下 |
| `status` | string | `ok`（全部完成）/ `partial`（部分完成，原因进 `uncertainties`）/ `无法判断`（输入缺必要字段） |
| `uncertainties` | array of string | 无法抽取实体的段落、因缺证据而未建立的候选关系、输入缺陷等，逐条写明 |

## nodes 元素

| 字段 | 说明 |
|---|---|
| `entity_id` | 自动生成的唯一 ID，建议 `n-001`、`n-002`……按处理顺序编号 |
| `label` | 原文中的表述（保持原文语言与拼写） |
| `entity_type` | 核心类型：`method` / `material` / `metric` / `conclusion`；确有需要可扩展（如 `dataset`），但核心四类必须覆盖 |
| `source_id` | 所属论文的 `source_id`，`primary` 或 `secondary` |
| `paragraph_id` | JATS 段落 ID（如 `p-001`、`sec-2-p-3`）。**禁止使用 PDF 页码** |
| `evidence_quote` | 原文中支撑该实体的最短连续片段，逐字摘录 |

## edges 元素

| 字段 | 说明 |
|---|---|
| `subject_id` / `object_id` | 两端实体的 `entity_id` |
| `relation_type` | 核心类型：`uses` / `compares_with` / `supports` / `contradicts`；确有需要可扩展 |
| `source_id` | 证据所在论文（关系只允许建立在单篇论文内部证据之上） |
| `paragraph_id` | 证据所在 JATS 段落 ID |
| `evidence_quote` | 支撑该关系的最短连续原文片段，逐字摘录；找不到则**不得建边** |
| `condition` | 原文给出的适用条件（温度、剂量、数据集、人群等）；原文无条件时填字符串 `"none"` |

## merge_decisions 元素

| 字段 | 说明 |
|---|---|
| `node_ids` | 恰好 2 个 `entity_id` |
| `decision` | `merge` 或 `not_merge` |
| `reason` | 判定理由，必须引用双方上下文（哪一段、什么条件/样本/对象） |

来自不同论文且 `label` 规范化后相同的每一对实体，都必须在此数组中有一条记录。

## 虚构示例（仅示意格式）

```json
{
  "case_id": "demo-case-000",
  "papers": [
    {"source_id": "primary", "role": "primary",
     "metadata": {"title": "Fictional Study Alpha", "year": 2099}},
    {"source_id": "secondary", "role": "secondary",
     "metadata": {"title": "Fictional Study Beta", "year": 2100}}
  ],
  "nodes": [
    {"entity_id": "n-001", "label": "CryoMill-X", "entity_type": "method",
     "source_id": "primary", "paragraph_id": "sec-2-p-1",
     "evidence_quote": "we applied CryoMill-X to all powder batches"},
    {"entity_id": "n-002", "label": "purity yield", "entity_type": "metric",
     "source_id": "primary", "paragraph_id": "sec-3-p-2",
     "evidence_quote": "purity yield reached 92%"},
    {"entity_id": "n-003", "label": "CryoMill-X", "entity_type": "method",
     "source_id": "secondary", "paragraph_id": "p-004",
     "evidence_quote": "CryoMill-X was run at half speed on sample B"}
  ],
  "edges": [
    {"subject_id": "n-001", "object_id": "n-002", "relation_type": "uses",
     "source_id": "primary", "paragraph_id": "sec-3-p-2",
     "evidence_quote": "using CryoMill-X, purity yield reached 92%",
     "condition": "powder batches prepared at 77 K"}
  ],
  "merge_decisions": [
    {"node_ids": ["n-001", "n-003"], "decision": "not_merge",
     "reason": "同名方法，但 secondary 的 p-004 明确为 sample B 上的半速运行实例，与 primary 的全速批次处理属不同实验条件，判定为不同对象"}
  ],
  "status": "ok",
  "uncertainties": []
}
```
