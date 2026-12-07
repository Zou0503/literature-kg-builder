# 实际执行的查询记录（≥3 类，含命令与结果）

以下查询在输出图谱 `kg_output/ulm_kg.json` 上真实执行，查询工具为 Skill 自带脚本
`skill/literature-kg-builder/scripts/run_queries.py`。完整 JSON 结果见同目录文件。

## Q1：列出所有涉及方法 X 的结论及其证据

```bash
python3 scripts/run_queries.py ulm_kg.json conclusions-for-method "mSPCN-ULM"
```

结果（`q1_conclusions-for-method.json`）：count = 5，返回 5 个 conclusion 节点，
每条含结论的 `paragraph_id`、`evidence_quote` 及连边的 `relation_type` 与 `condition`：

1. high localization precision and reliability under high-density MBs（p-002；条件：6.4 MBs/mm² 高密度仿真）
2. in vivo detection and separation of microvessels（p-002；条件：15.625 MHz 平面波扫描在体实验）
3. 3-4 orders of magnitude faster data processing than CS-ULM（sec-5-p-3；条件：GPU 加速）
4. no parameter tuning needed after training（p-010；条件：网络训练完成后）
5. DL-based methods obtain superior localization capability than CS-ULM and Centroid（sec-4-p-8；条件：1.6–6.4 MBs/mm² 密度仿真）

## Q2：找出两篇论文中 label 相同但判定为不得合并的实体对

```bash
python3 scripts/run_queries.py ulm_kg.json nonmerge-pairs
```

结果（`q2_nonmerge-pairs.json`）：count = 0。本测试用例仅含一篇论文（primary），
跨篇不合并对不存在，空结果符合预期；该查询在双论文正式用例上返回
`merge_decisions` 中全部 `not_merge` 记录及其理由与双方证据。

## Q3：查询某条边的关系类型和条件

```bash
python3 scripts/run_queries.py ulm_kg.json edge-info 15
```

结果（`q3_edge-info.json`）：第 15 条边为 mSPCN-ULM → "3-4 orders of magnitude
faster data processing than CS-ULM"，`relation_type: supports`，`condition: GPU
acceleration`，证据段 `sec-5-p-3`，附逐字 `evidence_quote`。

## 附：校验命令

```bash
python3 scripts/validate_kg.py ulm_kg.json ulm_case.json
```

输出见 `validation/validate_kg.log`：结构校验通过，全部 evidence_quote 经逐字回验
（1 条 WARNING：`dataset` 为核心四类之外的扩展实体类型，系有意使用）。
