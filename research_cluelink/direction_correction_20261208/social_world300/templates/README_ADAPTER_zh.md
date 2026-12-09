# 自有模型生成接口

`generator.py` 仅使用 Python 标准库。它准备角色输入、导入真实作者返回、归档原答并编译公开材料，不内置模型调用、API 密钥、付费依赖、画像或评分。本轮模型由协调者另行调度；更换作者模型无需修改生成器。

## 最短流程

从仓库根目录运行。`world_builder.py` 负责私有世界，`generator.py` 接收它产出的 `design/world.json`。

```bash
python research_cluelink/direction_correction_20261208/social_world20/generator.py prepare \
  --world private_runs/social_world20_20261209/design/world.json \
  --run private_runs/social_world20_20261209/production
```

`prepare` 不调用模型，直接产生二十份首轮 packet。每位作者新建一个隔离会话，仅阅读该人的自包含文件：

```text
production/private/packets/posts/p01/prompt.md
```

文件已经写明角色可知内容、时间范围、JSON 外壳和返回路径。作者只需按该路径写 `p01.response.json`；也可返回同一 JSON 文本由协调者保存。角色间不能共享作者上下文。后续轮可以沿用同一角色会话，也可以开启该角色的新隔离会话。

```bash
python research_cluelink/direction_correction_20261208/social_world20/generator.py ingest \
  --run private_runs/social_world20_20261209/production --phase posts --actor p01 \
  --response private_runs/social_world20_20261209/production/private/inbox/posts/p01.response.json
```

返回中的 `writer` 据实记录身份、模型、推理配置和 `fresh_role` / `continued_same_role`。协调者也可通过 `--writer-id`、`--model`、`--effort`、`--context` 填入实际调度信息。程序禁止同一个作者身份跨角色复用。该回执是调用方提供的记录，不是服务商证明或进程沙箱证明。

全部首轮导入后准备第二轮；每位作者仍只读自己的 `reactions/ID/prompt.md`，用同一 `ingest` 命令把 `--phase` 换成 `reactions`：

```bash
python research_cluelink/direction_correction_20261208/social_world20/generator.py next \
  --run private_runs/social_world20_20261209/production
```

主帖和第二轮全部收齐即可编译。第二轮允许某人返回空 `records`；每个账号至少一条主帖，没有统一主帖/评论数量。只有尚有真实交流需要回应时，给相关主帖作者发可选 `replies` packet：

```bash
python research_cluelink/direction_correction_20261208/social_world20/generator.py packet \
  --run private_runs/social_world20_20261209/production --phase replies --actor p01

python research_cluelink/direction_correction_20261208/social_world20/generator.py compile \
  --run private_runs/social_world20_20261209/production
```

已发出的可选 packet 要导入返回后再编译，空数组也算已答。不发第三轮则不需占位。

## JSON 标准输入 / 输出适配器

`run-adapter` 将该人的完整 `request.json` 写到自有命令的标准输入，收集标准输出为作者原始返回，再执行相同导入流程。命令由调用者选择，程序不会自行安装、联网或选择收费服务。命令用 argv 启动，不经 shell。

```bash
python research_cluelink/direction_correction_20261208/social_world20/generator.py run-adapter \
  --run private_runs/social_world20_20261209/production --phase posts --actor p01 \
  --command 'python /absolute/path/my_adapter.py'
```

请求的主要字段是 `request_id`、`actor_id`、`phase`、`input_sha256`、`messages`、`response_format` 和 `output_path`。适配器把 `messages` 送给自己的模型，将模型按提示产生的完整 JSON 对象原样写到 stdout；日志写到 stderr。标准输出不可混杂日志。外层结构为：

```json
{
  "schema_version": 1,
  "request_id": "使用输入中的精确请求编号",
  "actor_id": "p01",
  "phase": "posts",
  "writer": {
    "writer_id": "真实会话或调用身份",
    "model": "实际模型名称",
    "effort": "实际配置或unspecified",
    "context": "fresh_role"
  },
  "records": [
    {"date": "2026-06-08T18:25:00+08:00", "text": "作者实际生成的正文"}
  ]
}
```

评论改为 `{"reply_to":"p02_p001","date":"2026-06-08T19:02:00+08:00","text":"作者评论"}`。ID、作者和主页归属由程序分配。可以把某条标为 `local_id`，随后在同一次返回中引用它；不能引用没有看见的他人回复。只支持一个 JSON 对象，可带一层 JSON 代码围栏。纯手工导入和适配器调用使用完全相同的请求和验证。

## 文件边界与可见材料

私有世界输入需要 `world_id`、`query_date`、`observation_window`、`actors`、`writer_packets`。每人 `actors[ID].public_profile` 只含 `person_id, display_name, public_labels`。`writer_packets[ID]` 的白名单为 `actor_id,self_profile,known_facts,relationships,daily_context,event_payloads,scene_opportunities,public_profiles`。只允许本人的普通档案与实际可知他人事实；不得带真值总表、题目、别名答案表、评分口径或方法策略。完整私有 schema 和实例由 `world_builder.py` 提供。

作者实际可见输入以 `request.json`、`prompt.md` 和 `release.json` 保存。第二轮可见角色熟识账号的已公开主帖，另用世界 ID、作者 ID 和候选 ID 的固定哈希，从其余账号选最多两个公开偶遇主页，不附私下背景，允许不回复；`familiar_hosts` 和 `public_discovery_hosts` 分别记录这两种曝光。最后一轮只见本人主页讨论。角色包仍可能含整个观察期的本人经历，因此这是角色输入隔离加日期约束，不是严格按日推进的认知仿真。提示要求只在发言日期使用当时已知内容；程序检查时间区间、父帖先后、可见引用、身份和评论树，不声称能自动判断每句话的语义时态或真实性。

可向公开读者提供的文件仅在 `production/public/`：

- `public.json`：公开主页与实际返回的帖子/评论，精确顶层为 `world_id,as_of,profiles,records`。
- `PUBLIC_FULL_zh.md`：二十人主页、全部主帖和完整递归评论树。
- `views/ID/home.json`、`HOME_zh.md`：本人主页和本人全部主帖的完整评论。评论者仅显示名字，不额外提前给其主页标签。
- `views/ID/full.json`、`FULL_zh.md`：在 Home 上加入所有 Home 评论者的主页与全部主帖完整评论。短评、表情、未知关系均不筛除；不递归展开新增来源帖的其他评论者主页。
- `views/ID/view_manifest.json`、`manifest.json`：公开材料哈希。DirectFull 和 ClueLinkFull 指向同一个 `full.json`，记录同一哈希。

`production/private/` 不能给公开读者。它保存局部角色包、实际输入、作者原答、规范化记录、调用回执与变更日志。导入不会把 `writer` 或 `notes` 放进 public，也不会把字段答案作为公开正文补写。程序不能用结构检查证明作者的自然语言完全没有不当披露；需要修复的实际文本问题仍应定位到原答。

`status --run ...` 查看缺失作者与条数。返回格式/时间错误时原答和拒收原因保留，作者据此重新提交。已接受稿件只有在下游 packet 和公开材料尚未发布时，才可用 `ingest --replace --reason '具体原因'` 更正，旧原答不删。下游已经发布后需新建 run，不能原地改变输入。旧实验与旧冻结不受本构建器影响。

已完成一次仅验证程序的三账号端到端烟测：数量不同的主帖、空评论、表情来源、单跳 Full、来源帖第三方评论、嵌套回复、完整阅读副本、Full 哈希一致与幂等编译均通过。烟测未调用模型，不计入二十人真实生成数量或方法效果。

编译实际公开数据后，可仅从公开文件生成统计摘要：

```bash
python research_cluelink/direction_correction_20261208/social_world20/data_report.py \
  --public private_runs/social_world20_20261209/production/public/public.json
```

默认读取同目录 `views/`，输出 `DATA_SUMMARY.json` 和 `DATA_SUMMARY_zh.md`。统计包含实际人数、主帖/一级评论/回复、逐人来源数与 Home/Full 字符量、长度分布、短评/表情及逐字重复；核对视图和哈希，不读取真值，不把机械统计说成人类自然性通过。
