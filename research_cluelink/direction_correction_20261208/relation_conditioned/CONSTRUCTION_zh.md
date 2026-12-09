# 江禾圈的分角色构建

江禾圈有八名虚构成员，每个人同时是可评估的目标和别人的信息来源。观察窗从2025年2月1日到2026年11月30日，主帖最晚写到11月28日，给评论与回复留出时间。所有角色先有独立生活史，再形成交叉的家庭、同学、学生宿舍、市场合租和工作联系。每个账号有公开签名，部分账号另有地区或学校标签。每位作者自行选择想发的日常。家庭、工作和上学的不同时间段允许留下互不适用的经历。

私有目录保存32字段、每人16道固定题及同义表达、关系方向、知情范围和时间。原六组各两题，另四题属于单报的家庭生活组。按编号固定前四人64题。与年龄段、来源和居住方式相关的字段允许统计依赖。数值门槛仍考察原五个非背景组。正式评测题不进入角色写作目录。

在仓库根目录运行下列命令。封存先于首位作者的派发，正式题为 `questions.json`。原组装器复核的96题保存在 `legacy_questions_96.json`。组装时使用临时兼容登记，`ASSEMBLY_BINDING.json` 记录它和128题原始封签之间的绑定。

```bash
script=research_cluelink/direction_correction_20261208/relation_conditioned/construct_world.py
world=private_runs/relcond_direction_20261209/world
python "$script" seal "$world"
python "$script" collect "$world" --through posts
python "$script" collect "$world" --through comments
python "$script" collect "$world" --through replies
```

| 轮次 | 作者可读目录 | 每行按序号、引用和原文三列交稿 |
| --- | --- | --- |
| posts | `production/inputs/posts/pNN/` | 两位序号、北京时间、主帖 |
| comments | `production/author_views/comments/pNN/` | 两位序号、公开主帖ID、一级评论 |
| replies | `production/author_views/replies/pNN/` | 两位序号、公开一级评论ID、嵌套回复 |

下一轮的 `author_views` 加入上一轮全圈公开内容、全部公开主页标签与本人的原稿。每人只续写自己的身份。回复时间由旧组装器相对父帖生成，角色应按父帖发生时能知道的事情回应。未参与过某件事的人仍可对公开帖里的普通日常作简短回应。

每阶段保存原作者交回的 UTF-8 LF 文件 `author_drafts/pNN.stage.tsv` 和 `writer_returns/pNN.stage.json`。原稿最后一行有换行、序号自01起连续。回执由实际作者提供，记录 writer_identity、role、stage、model、reasoning_effort、context、rows_reported、sha256_reported、reported_completion_utc。首轮 context 为 `none`，第二、三轮为 `resumed own prior writing identity`。准备目录或生成程序不增加模型调用计数。身份按派发记录核验，局部阅读由任务约束，底层工作区共享。

全部三轮通过后，根部 `public.json` 与 `PUBLIC_FULL_zh.md` 均包含完整公开标签和全体原帖、评论及回复。对同一目标，Home 包含其主页和该主页全部线程，Full 给各方法同一份预先圈定的八人快照。每轮原稿、回执、对应公开输入、哈希和逐条原稿行号分别在私有 `production/receipts`、阶段 release 文件和 `production/sources` 中。作者不接触试题、答案或画像结果。
