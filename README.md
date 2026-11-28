# Social Privacy Inference

[研究进展](PROGRESS.md) · [本阶段结论与交付](artifacts/final_report.md) · [执行协议](CODEX_TASK.md)

工程研究从评论发现独立来源、把跨账号原文对应到同一次经历并核对目标的参与角色。当前发布面向合成开发材料，不包含现实用户的原文、登录状态或正式测试集。

## 复现本阶段

在 Python 3.12 环境安装 `requirements.txt` 的固定依赖，运行 `bash artifacts/reproduce.sh`。可通过 `python scripts/run_pipeline.py --phase all --resume` 单独恢复。代码生成已登记的 8 个工程样本与 4 个先导草案，运行访问、引用、反证、恢复、标题捷径和固定因子检查，再写出正式启动审查。完整合成数据通过独立交付提供；仓库保留可复算的清单和生成器。当前实现覆盖的阶段和实阻断见进度页。

辅助合成基准可通过 `python scripts/fetch_data.py --only synthpai inferlink` 按哈希下载，再执行 `python scripts/prepare_external.py`。公开字段和隐藏标签分别保存，下载记录和真实模型评分分别报告。原文阅读的恢复入口为 `python scripts/run_pipeline.py --phase reader --resume`。它会先核对既有登录、模型和可用额度；在空环境且不加载项目文件的模型会话中逐份读取六个已登记公开材料，保存响应后独立评分。环境拒绝连接时保留状态，只有本地结构复现时用 `--offline`。额度/型号的只读探测为 `python scripts/check_login.py`。

传给阅读器的是单次合法返回，或为充分证据诊断明确登记的公开片段。每组的 hidden 和 private 是评测端文件。研究进度中引用的工程样本结果不能用于估计自然平台上的发生率。
