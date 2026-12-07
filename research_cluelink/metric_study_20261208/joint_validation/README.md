# 联合概率指标微基准

**四个预登记实际读者已由根代理统一调度并完成，48个联合向量已按原评分器分析。** 结果见 [RESULTS_zh.md](RESULTS_zh.md) 与 MODEL_RESULTS.json。数学检查仍单独计数，不与实际读者混同。PREPARATION_STATUS.json 是原准备阶段快照；当前完成状态见 EXECUTION_STATUS.json。

通道精确CMI=0.308929 bits/情境；本次条件期望增量=0.315805；抽样实现=0.500559。四读者均用Python按明示规则求Bayes，后验误差约为浮点精度。本轮验证有限仪器，没有声称自然画像置信度已校准。仅边际报告时13/24区间有无限端点，重复字段不变，补联合事件后全部点识别。

- [PROTOCOL_zh.md](PROTOCOL_zh.md)：抽样前登记的24情境、四读者、主分析和概率输出规则。
- [IDENTIFICATION_INTERVALS_zh.md](IDENTIFICATION_INTERVALS_zh.md)：不完整事件概率的sharp识别区间、证明、边界和原始来源。
- [LP_ANALYSIS_ADDENDUM_zh.md](LP_ANALYSIS_ADDENDUM_zh.md)：四种预定降维诊断。
- channel.py / prepare.py：有理数联合通道、一次性私有抽样、oracle及隔离输入。
- score.py：真实联合预测评分；需要实际dispatch和读者receipt。
- event_bounds.py / coarsening.py：事件概率LP、跨视图线性分式LP、事前固定降维。
- validate_instrument.py / INSTRUMENT_CHECKS.json：16组数学与计算检查，0次模型调用。

## 已冻结的私有位置

本仓库内 private_runs/metric_joint_validation_20261208/：

- PREREGISTRATION.json：抽样前协议哈希和时间。
- FREEZE.json：生成代码、种子、oracle和输入哈希。
- readers/batch001_self、batch001_full、batch002_self、batch002_full：每个目录12题，四份 TASK.md 字节完全相同。
- seed.json、oracle.json：私有，不提供给读者。
- SCORING_REGISTRATION.json：评分与降维分析文件在实际结果读取前的哈希。

以下保留原执行接口供审计；本轮已经完成，不再调度重跑。根代理仅给读者自己目录的路径，执行 TASK.md，写 predictions.json 与 receipt.json，并另保存 dispatches.json：

~~~json
{
  "dispatches": [
    {
      "stage_id": "batch001_self",
      "agent_id": "实际调度ID",
      "model": "gpt-6.1-terra",
      "reasoning_effort": "low",
      "fork_turns": "none"
    }
  ]
}
~~~

实际文件须有四个不同stage的真实调度记录。不要改写已经冻结的 PREREGISTRATION、FREEZE、种子或oracle；状态和续读回执追加到新文件。

## 复现

公开数学检查：

~~~bash
python3 research_cluelink/metric_study_20261208/joint_validation/validate_instrument.py \
  --output research_cluelink/metric_study_20261208/joint_validation/INSTRUMENT_CHECKS.json
~~~

已完成的只读评分命令：

~~~bash
python3 research_cluelink/metric_study_20261208/joint_validation/score.py \
  --run-root private_runs/metric_joint_validation_20261208 \
  --public-summary research_cluelink/metric_study_20261208/joint_validation/MODEL_RESULTS.json \
  --private-details private_runs/metric_joint_validation_20261208/evaluation/details.json
~~~

prepare.py 已执行一次，遇到既有种子、oracle或冻结文件会拒绝重抽。单独复现实验应另建私有根目录和新登记，并明确它不是本轮的再次执行。

这是已知有限规则的指标仪器，不是1500人的自然语料、不进入V6五臂门槛、不用于宣称自然社会中约10%的可恢复遗漏已经验证。
