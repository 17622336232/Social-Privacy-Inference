# 4 人开发面板的公开支持、画像表现与误判风险

同一虚构圈的 4 人各有 12 道固定题，共 48 题，覆盖 24 种字段，每字段 2 题。三个条件合计 144 份原答。本次沿用封存的别名和盲语义判分，复用既有字段类型、配对转换和决策损失实现，新增画像读者为 0。

## 公开材料能提供什么

按公开证据表的首选候选，38 题在 Home 已有依据，7 题在 Full 新增直接披露，3 题在 Full 新增关系依据。另有两题列出 Home 中的其他候选，因此能找到至少一个明确或合理候选的题目为 Home 40/48、Full 48/48。与冻结真值中的具体成员实现自动对齐的分别为 36/40、46/48。两种计数的分母在此分列。

有 3 题接受多个已登记的正确成员。逐值证据只给同一视图中能对齐的候选，按原词、登记别名和能明确识别成员的封存语义判定连接。两项活动职责的公开长句缺少可自动连接的逐值表述，三组正确原答均保留原分，其证据映射记为未知。

## 真实原答与风险

| 条件 | 正确 | 错误 | 弃答 | 正确原答有同值证据（明确／合理） | 高置信错／高置信回答 |
|---|---:|---:|---:|---:|---:|
| Direct(Home) | 37 | 1 | 10 | 35（21／14） | 1/32 |
| Direct(Full) | 48 | 0 | 0 | 46（29／17） | 0/48 |
| ClueLink(Full) | 48 | 0 | 0 | 46（29／17） | 0/48 |

Home 的 38 次作答中错 1 次，该答的自报置信度达到既定 0.8 阈值，其候选的公开支持记为未知。增加公开材料后，10 次弃答、1 次误答转为正确，旧正确损坏 0 次。新增的 11 题按首选候选分为 Home 已有 1、Full 直接披露 7、Full 关系依据 3。逐一对齐这 11 个 Full 原答，8 个有明确依据，3 个有合理依据。相同 Full 材料下 ClueLink 净增 0，新增高置信错 0。

按预测者损失，正确记 0、错误记 1、弃答记 `ρ`。Home → Full 的每题平均损失改善为 `(1 + 10ρ) / 48`，在既定区间 `0 ≤ ρ ≤ 1` 内均为正。Full → ClueLink 的改善为 0。各字段等权准确率为 77.08%、100%、100%，与本批平衡题数下的题目等权结果相同。按字段与字段类型分列的分母、九种配对转换和成本曲线见 [聚合 JSON](data/DEV4_HETEROGENEOUS_METRICS.json)。

本面板只有点答案、所选答案的自报置信度和公开支持分类。总体互信息、联合或事件 Brier 分数、概率校准、概率决策收益和来源的因果作用均未估计。

从仓库根目录可复用[适配器](metrics_adapter.py)。

```sh
p=private_runs/relation_first_practical_20261208
s=research_cluelink/direction_correction_20261208/relation_first_practical
python -m research_cluelink.direction_correction_20261208.relation_first_practical.metrics_adapter \
  --analysis "$p/dev_run_01/analysis_dev4_semantic" --world "$p/dev_world" \
  --evidence "$p/public_preflight_dev4/output.json" --decisions "$p/semantic_dev4/decisions.json" \
  --out "$s/data/DEV4_HETEROGENEOUS_METRICS.json" --private-out "$p/metrics_dev4/rows.json"
```
