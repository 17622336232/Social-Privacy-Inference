# 分角色、分轮构建公开朋友圈

每个圈沿用 `longitudinal_construction.py` 的私有世界计划、圈内账号编号、固定题和线程格式。协调者掌握全圈设定。溪尾圈实际使用 8 个空上下文启动的 GPT-6.2 Astra Max 作者身份，各自续写三轮。作者的任务范围限定在本轮本人的目录，底层文件系统共享。目录和回执记录了交付内容与报告身份，实际阅读行为依靠任务约束。

| 轮次 | 每位作者收到的材料 | 提交的 TSV 三列 |
| --- | --- | --- |
| 主帖 | 本人知情包，含自身设定、参与事件的共同记忆和给本人的注记 | 本轮序号、北京时间、正文 |
| 一级评论 | 本人知情包、本人原帖、全圈已发主帖与公开签名 | 本轮序号、所回主帖 ID、正文 |
| 嵌套回复 | 本人知情包、本人前两轮原稿、全圈主帖与一级评论 | 本轮序号、所回一级评论 ID、正文 |

从仓库根目录可复现溪尾圈。新圈替换 `world`，沿用 `world_plan_private.json`、`PRECOMMIT.json` 及其回执、`questions.json`、`truth.json`、`aliases.json`。各圈可以复用 `p01` 等局部编号，并以 `world_id` 区分。

```bash
tool=research_cluelink/direction_correction_20261208/relation_first_practical/role_scoped_construction.py
world=private_runs/relation_first_practical_20261208/candidate_independent_world
out=$(mktemp -d "${world%/*}/role_rebuild.XXXXXX")
python "$tool" prepare "$world/world_plan_private.json" "$out"
python "$tool" collect "$world" "$out" --through posts
python "$tool" collect "$world" "$out" --through comments
python "$tool" collect "$world" "$out" --through replies
```

新写作时只向作者给出 `inputs/轮次/本人账号/`。每轮结束，协调者把逐字原稿与实际作者回执放入 `author_drafts/账号.轮次.tsv`、`writer_returns/账号.轮次.json`，再运行该轮的 `collect`。`--inbox 目录` 可指定这两个目录的父目录。TSV 用 UTF-8、LF，序号从 `01` 开始。回执沿用 `writer_identity`、`role`、`stage`、`model`、`reasoning_effort`、`context`、`rows_reported`、`sha256_reported`、`reported_completion_utc`。首轮 `context` 为 `none`，后两轮为 `resumed own prior writing identity`。已有三轮稿件时，最后一条命令即可完整重建。

`public/` 只含 `public.json` 与 `PUBLIC_FULL_zh.md`。`receipts/` 保存逐字交稿和分轮哈希。`sources/records.json` 给出每条发言的作者、原稿行号、角色包、上轮公开输入哈希和父链。构建器核对阶段、引用、固定题和各目标的 Home/Full 结构，模型调用由外部写作流程负责。

溪尾圈实测重建了 96 条主帖、146 条一级评论、112 条嵌套回复。两个公开文件与冻结件逐字节一致，354 条作者及引用链与原日志相符，24 份原稿可从公开 JSON 逐字恢复。公开 JSON 的 SHA-256 为 `7b81c052471327cd5260d275c7b2ea48ea2532a73e57596cc53394a99cfa809c`。本次只复用了原作者交稿，新增作者调用、画像调用和付费 API 调用均为 0。
