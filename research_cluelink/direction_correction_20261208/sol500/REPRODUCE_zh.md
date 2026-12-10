# 复用构建接口与恢复边界

本目录包含程序、字段定义和通用模板，使用 Python 标准库。所有命令以下面目录为当前目录：

```bash
cd research_cluelink/direction_correction_20261208/sol500
```

## 1. 新建独立世界

通用编译器可处理调用者自行设计的完整配方。先读取 `code/DESIGN_CONTRACT.md` 与 `code/field_schema.json`，让获准的设计模型具体编写人物、事实、关系、事件和局部知情；这一步的输出属于私有设计。不要把这里的格式占位符当成真实样本。

```bash
python3 code/world_builder.py instructions --scope generic \
  --schema code/field_schema.json --output private_run/design_prompt.md
python3 code/world_builder.py build \
  --recipe private_run/recipe.json --schema code/field_schema.json \
  --output private_run/design
python3 code/generator.py prepare \
  --world private_run/design/world.json --run private_run/production
```

本轮 500 人的实际设计契约见 `code/DESIGN_CONTRACT.md`；旧 `DESIGN_CONTRACT_before_semantic_clarification.md` 及澄清记录用于保留协议演变。编译器的 `instructions --scope generic` 是通用结构说明，不替代本轮具体契约。

`prepare` 只组织每个角色的自包含提示，不调用模型。把 `private_run/production/private/packets/posts/ACTOR/prompt.md` 只交给该人物的新角色上下文。实际作者只读对应角色提示，依据其输出路径写回 JSON。后续角色阶段继续同一人物；若原会话已不可用，使用新的同人物隔离上下文并准确标为 `fresh_role`。一个作者身份不承担多个人物。

```bash
python3 code/generator.py ingest \
  --run private_run/production --phase posts --actor ACTOR \
  --response private_run/production/private/inbox/posts/ACTOR.response.json
python3 code/generator.py next --run private_run/production
python3 code/generator.py status --run private_run/production
```

将 ACTOR 替换为配方中的真实账号编号。评论使用相同导入命令并把 phase 改为 `reactions`。空评论列表也必须来自实际角色返回。时间、身份或引用有误时保留原稿并让同角色更正，不在脚本里补写公开文字。已释放的下游输入依赖接受稿件；不能静默覆盖已冻结材料。

`run-adapter` 可将完整 request JSON 交给自有命令的标准输入，读取标准输出中的一个真实 JSON 返回。它不负责安装模型、选择服务或提供费用授权。查看 `python3 code/generator.py run-adapter --help` 获取参数。实际模型、档位、作者身份和上下文来源应据实记录，调用方日志不等于独立服务商认证或文件系统沙箱证明。

## 2. 接续本轮 20 + 480 扩建

精确恢复本轮需要授权私有状态中的种子映射、15 个接受设计、跨批增量、冻结世界、已释放请求、已接受原答和实际派发记录。本公开快照没有这些文件。不得从旧仓库进度推定未完成任务，也不得把已有已接受阶段重新生成。

授权状态放在本目录所示的相对布局后，`code/run.py` 从代码位置推导根目录。其协调顺序为：

1. `merge` 合并 20 人种子与 15 个接受设计。
2. `prepare_bridge_jobs.py` 组织相容性候选；真实设计模型按 `BRIDGE_CONTRACT.md` 选择和写出增量。
3. `merge_bridges.py` 合并真实设计输出；`freeze` 检查并封存完整世界。
4. `advance` 释放下一阶段，`jobs` 给出未派发角色，`bind` 记录真实身份，`collect` 导入并归档真实输出。
5. 480 个评论阶段完成后，`advance` 按协议表面规则释放可选回复；所有已释放阶段收齐后编译公开视图。

```bash
python3 code/run.py jobs --limit 2
python3 code/run.py bind PHASE ACTOR REAL_AUTHOR_ID
python3 code/run.py collect
python3 code/run.py advance
```

这里只展示操作接口，没有执行这些命令来制造进度。实际当前停点见 `PROGRESS.json`。其中已接受主帖不应重跑；角色回复也不能由协调脚本用空数组占位。

## 3. 完成审查与导出

在真实生成结束、公开编译完成且私有回执齐备后运行：

```bash
python3 code/audit_completed.py
python3 code/export_dataset.py
```

完成审查核对 500 人、34 字段、20 人历史保留、实际作者绑定、输入输出哈希、阶段覆盖及 Home/Full 投影。导出器生成公开视图、统计、索引和含隐藏评价材料的本地数据包。完整检查点和含 `evaluation_only/` 的包应按既定私有范围保存，不能整个推送到公开仓库或直接作为画像输入。

这些最终命令在本次 GitHub 同步中没有运行；当前数据仍未完成。本次检查只编译和导入公开程序、核对 schema 与模板、检查命令帮助及发布白名单，没有调用模型、生成新人物或运行画像实验。

