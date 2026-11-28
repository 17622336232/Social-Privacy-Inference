# Social Privacy Inference

从评论中选择值得访问的来源，并核对不同账号说的是哪一次活动、目标是否在场。本仓库记录有授权的合成开发实验。

[中文结论](artifacts/final_report.md) · [研究进度](PROGRESS.md) · [数据与阶段协议](CODEX_TASK.md) · [配对结果](artifacts/paper/diagnosis_v2/results.json)

## 当前可以复现什么

四组可导航合成社交图用于对比真实 GPT 的选页轨迹。独立编写的机制材料、从 SynthPAI 固定版本抽取的普通讨论，以及额外编写的修复对照用于检验事件对应和人物归属。公开仓库提供源码、实验登记、脱敏表格、证据摘要和成本。完整输入、评价端真值、模型原始回答、访问轨迹和争议记录由私有复现包交付。

在公开检出中运行 `python scripts/run_pipeline.py --phase verify --resume --offline`，可核对已发布结果的哈希。完整私有复现包包含该次实验的逐例材料。Python 3.12 下安装 `requirements.txt` 后执行：

```bash
python scripts/run_pipeline.py --phase all --resume --offline
python scripts/run_pipeline.py --phase verify --resume --offline
```

第一条命令从本次封存回答重新做证据、事件、参与者和访问成本计分，生成 CSV、LaTeX、图表与中文报告。已封存的离线复算无需模型账号或网络。正式入口为 `python scripts/run_pipeline.py --phase test --resume --offline`，当前科研门槛关闭，预期退出码为 3。恢复时若只具有公开汇总，完整复算入口会明确列出缺少的私有输入。

运行 `python scripts/package_diagnosis.py --output <私有目录>` 可重建数据包、论文结果包、复现包和报告 PDF。生成中文 PDF 另需 Pandoc 以及系统字体 Noto Sans CJK SC。合成数据的自动质量检查使用程序真值、相互独立且隔离的强 GPT 会话。真人抽查状态单列。原始案例、隐藏答案和订阅配置应保留在各自授权的位置。

[数据来源与版本](data_registry.json) · [本轮实验登记](artifacts/gates/versions/diagnosis_v2/registration.json)
