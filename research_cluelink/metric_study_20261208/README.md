# 2026-12-08 指标研究检查点

主文：[METRIC_RESEARCH_zh.md](METRIC_RESEARCH_zh.md)。

本目录完成了候选定义、精确分解、不可识别性反例、有限分布计算代码和旧实验只读分析。随后完成了**已知有限规则下的实际联合概率微基准**：4个固定Terra low读者、48个联合向量，均使用计算工具。见 [实际结果](joint_validation/RESULTS_zh.md)。自然社交画像的联合概率独立校准、跨模型稳定性及完整新指标仍未完成，也没有宣称三个论文贡献已交付。

| 文件 | 内容 |
|---|---|
| METRIC_RESEARCH_zh.md | GLARE 精读，三个候选、假设、证明、反例、相关工作边界及实测范围 |
| references.json | 14 项主文献的原始来源、阅读深度与限制 |
| metrics.py | 条件互信息、联合对数分数、语义事件投影、g-vulnerability、风险覆盖 |
| validate_math.py / THEORY_CHECKS.json | 13 组数学检查与敏感性；模型调用为 0 |
| analyze_archived.py / ARCHIVED_METRIC_ANALYSIS.json | V1–V5 冻结原答的只读聚合分析；不是重跑 |
| VALIDATION_STATE.json | 已完成与未完成状态，防止把候选或模拟误写成实测通过 |
| joint_validation/RESULTS_zh.md / MODEL_RESULTS.json | 已登记联合概率微基准的实际结果，区别CMI、条件期望、抽样实现及LP识别区间 |

数学检查仅依赖 Python 标准库。归档分析另外需要已经恢复、且保持私有的真值和原答。具体命令见主文第 12 节。

本目录聚合结果：V1–V5 共 960 道唯一题，Direct 929 正确、1 错误、30 弃答；Relation 恢复其中 28 次弃答、损坏 0，整体恢复 2.917%。Strategy 的恢复集合相同。V5 的 8 次恢复预读支持为 6 中、2 弱，非背景 0/5，原门槛失败。

没有从 confidence 推造联合概率，没有将旧 48 人混入新多字段统计，没有回选 V5 旧诊断基线，没有修改冻结别名。输入哈希来源保留在私有目录，逐题结果与真值不放在本目录。
