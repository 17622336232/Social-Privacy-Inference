# Profile Lab 开发进展

当前开发读者为 GPT-6.1 Sol Medium。本轮试验使用隔离的虚构材料，逐份校验了 87 个新模型回执。先前的 Terra 实验保留原协议和严格评分。

## 已公开的开发结果

| 检验 | 汇总 |
| --- | --- |
| 六组历史漏斗 | 零模型调用复算 148 条逐事实记录。每臂 19 项受支持属性中，修正原答预览引文后恢复 10 项。历史兴趣严格分为 0/7，另行盲核和语义匹配后各恢复 2/7。 |
| 跨帖反馈与联合阅读 | 两组同前缀下，按同一评论者聚合和按时间显示各新增 1 项独立见证。四组相同材料中，直接 GPT 与 RJ 各恢复 2 项经独立核准的属性，有据经历分别为 12 与 7 条。同一份联合提取输入的 J1/RJ 比较中，严格门槛在一组挡住一条有据和一条表述过强的断言。 |
| 残差和显式证据核验 | 同一语义核验器接纳了直接 GPT 续看的 5 个有据新经历。M2 v3 无新经历获接纳。双方共用的日期补全修订在原回执上补回 1 项有据月份。共用显式证据核验保留 2 条明确属性正例，拦下 3 条代词误判。 |
| B/Q 有效监督 | 旧 48 个分支维持原封存结果。六条新随机路线的 48 个字段起终点均未断言。固定正对照得到 1 个正确变化、1 个过度断言、1 个未决。 |

开发阶段结果支持上述故障修复与诊断。默认方法为 M0，B/Q 权重隔离，正式确认集保持锁定。详见[完整开发报告](../../artifacts/profile_lab/evaluation/profile_lab_report.pdf)和[脱敏汇总数据](../../artifacts/profile_lab/evaluation/profile_lab_development_summary.json)。

## 公开检出复现

安装仓库的 Python 依赖后，在根目录运行离线演示与图表重建。

```bash
python -m profile_lab.cli replay --run public-demo-clues-v2 --offline
python -m profile_lab.evaluation.current_figures \
  --summary artifacts/profile_lab/evaluation/profile_lab_development_summary.json \
  --out artifacts/profile_lab/evaluation
pdflatex -interaction=nonstopmode -halt-on-error \
  -output-directory=artifacts/profile_lab/evaluation manuscript/profile_lab_report.tex
```

研究队列支持 `python -m profile_lab.cli study status`。完整开发复算依赖已授权的私有材料。
