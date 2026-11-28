# 社交媒体跨账号证据研究进展

## 2026-11-28 · 同预算导航与事件归属复测

**正式独立测试维持关闭。** 在每组 16 页的新配对导航中，通用 GPT 与可见线索排序分别取得 1 和 0 条有据的外部新增事实。旧来源表取得过 2 条，本轮排序没有重复这一优势。两种新条件各 64 页，终读由同一配置的独立模型完成。[逐条件成绩](artifacts/paper/diagnosis_v2/systems.csv)

- **来源与成本。** 首次出现竞争的 9 个合法来源中，可在后续三步读全外部证据的有 0 个。在评价器定位的成对前缀，打开最后一张关键页，阅读器找对 6/6 项，改开另一页为 0/6。5/6 条已知证据路径涉及关联账号的作品翻页。早期没有可用入口、后期没有打开需要的页面和拿到材料后的阅读效果已分别记录。[分支对照](artifacts/paper/diagnosis_v2/branches.csv) · [访问漏斗](artifacts/paper/diagnosis_v2/source_funnel.csv)
- **事件与人物。** 撤去待比较的片段编号后，在机制组的可裁决事件对上，直接 GPT、原联合、修正版依次为 11/11、10/11 和 11/11。一次错配来自把证人对出席的分歧传递到了场次身份。修复沿用原始模型输出。额外两组和语料哈希抽样均已保留分歧与无事件材料。[对齐与消融](artifacts/paper/diagnosis_v2/alignment.csv) · [独立开发复测](artifacts/paper/diagnosis_v2/new_controls.csv)
- **质量与学习。** 合成实验按程序检查、独立强 GPT 盲核、第二会话交叉核验执行。真人抽查为 `HUMAN_VALIDATION_PENDING`。现有普通前缀无法区分可训练动作收益，训练 B、Q 暂缓。正式数据规模、核心效果、冻结与成本控制仍按原门槛检查。[执行协议](CODEX_TASK.md) · [启动审查](artifacts/gates/formal_launch_review.json)
- **本轮可复核范围。** 116 份新实验原始回执、38 个实验会话和 120 次自主选页，附独立出题记录。先前模型的逐例回答没有从旧交付包中找回。新旧轮次单独存档。未新增付费 API，也没有使用真人账号材料。[成本](artifacts/paper/diagnosis_v2/costs.csv) · [历史检查点](https://github.com/17622336232/Social-Privacy-Inference/blob/d07b073483cd573b43d2403b33452b52a20b97e2/PROGRESS.md)

## 恢复位置

公开仓库可运行 `python scripts/run_pipeline.py --phase verify --resume --offline` 校验脱敏结果。完整私有复现包解压后，从项目根目录运行 `python scripts/run_pipeline.py --phase all --resume --offline`，可从本轮封存的输入、输出和轨迹重新评分、生成图表并复核启动决定。后续研究优先在独立开发数据上检验可见信号能否预告作品翻页的价值，当前决策保留冻结方案和负结果。

[中文结论报告](artifacts/final_report.md) · [完整研究汇总](artifacts/paper/diagnosis_v2/results.json)
