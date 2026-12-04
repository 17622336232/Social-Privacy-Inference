# 新构造先导：交给执行人的说明

这里是独立的新先导管线，不修改旧 V9/R1。它回答一个有限的问题：**按预先指定的跨账号证据情境生成自然社交文本后，公开视图里是否真的有可用线索，三个读取流程又实际答对了多少。** 它不会预先保证 ClueLink 胜出。

## 先记住这四件事

1. 两个“圈”就是两组互不认识的虚构人，避免所有样本共享同一套朋友和事件。每圈 12 人、36 个帖子、72 条评论；共 24 人、216 条文本。两圈只够开发检查，不代表任何真实平台分布。
2. 先有生活史和谁可以说什么，再让真实执行的大模型写文本。程序不会冒充大模型生成语言。出生年份、旧雇主、在读和毕业等都在私有蓝图中，只有逐条获得披露许可的事实才进入文本。
3. 每圈先选一个当前有效组合情境的目标、一个旧关系或未决情境的目标；选取发生在写文本以前，由私有种子固定。共四个目标、七字段，始终以 **28 个问题**为分母。作者看不到目标名单或推断方法。
4. 先审文本和公开证据，再冻结，再实际运行读者。遇到格式失败、拒答、未回答、方法没有提升，都如实保留；不能根据方法输赢换目标或改文字。

## 这版数据到底怎么构造

| 层 | 程序做什么 | 有意没有声称的东西 |
|---|---|---|
| 生活史 | 给角色生成出生、家乡、学历、入学、工作和居住经历，按查询日期得到七项真值 | 不是从真实用户复制的人生 |
| 知识与披露 | 每条消息写明描述谁、何时已知、可表达哪个事实、它是当前还是过去 | 这里的 K 是逐记录的事实授权，尚不是独立智能体的认知模拟 |
| 交流排程 | 固定普通帖子、当前或过去的同事/合租回复、自述、旧经历和描述第三人的嵌套回复 | 不是估计平台上的关系频率；固定角色排程是先导的任务均衡脚手架 |
| 语言实现 | 独立作者据完整角色资料和逐条许可写自然中文；空许可也写普通交流 | 不提供方法提示、答案表、目标名单或期望优胜者 |
| 公开审查 | 私有一致性审查核对许可与事实；另一批隔离审查者只读每个目标实际 S2 | 审查者也是模型；不能称为真人核验。公开审查不是全圈支持标签的投影 |

本版为每个角色安排了在读经历，以便检查“入学不等于已毕业”。这是有意识的开发脚手架，不是教育经历的多样性证明。出生年份未获公开披露许可，保留了确实信息不足的情况；不能因为真值存在就要求模型猜出它。

“面向方法”体现在构造人物归属、跨消息连接、时间、事实状态和无证据等**原始情境**，不是把 ClueLink 的结构化线索卡写进原文。既有直接自述，也有需要跨账号连接的信息，还有旧关系、别人的事实和缺少前提的情境。生成器的覆盖与频率会影响可发现的线索，所以这版只能用于机制开发；后续需冻结方案后另采样，并以授权的真实样本核验可迁移性。

## 执行前准备

只需要 Python 3 标准库。命令在仓库根目录执行。`RUN` 是一个新的本地目录，不要把整个目录直接推到 GitHub。

```bash
RUN=/absolute/path/to/pilot_runs/development_v1
python research_cluelink/pilot.py prepare --run "$RUN"
```

已经运行过 `prepare` 的目录不要再运行。它创建私有种子、生平、真值、目标名单、两个作者包，以及公开承诺 `registration.json`。种子值、目标真值和作者包留在本地私有区；公开其哈希足以说明先选目标、后写语言。

### 第一步：交给两个真正独立的作者

把一个 `private/worlds/<circle>/author_packet.json` 交给一个新的、无前文的模型会话。两个圈各一次。作者只读这个文件，输出 108 条记录：

```json
{"records":[{"record_id":"与作者包完全相同的 ID","text":"该次真实生成的原文"}]}
```

执行人另存一份回执，必须记录真实执行，不要填写虚构的模型调用：

```json
{
  "execution_id":"真实会话或 provider 请求的标识",
  "runner":"实际使用的执行器",
  "configured_model":"实际配置或继承的模型配置名称",
  "reasoning_effort":"实际配置值；若界面未公开则如实写未公开",
  "fresh_context":true,
  "input_sha256":"实际交付输入文件的 SHA-256",
  "output_sha256":"原始输出文件的 SHA-256",
  "timestamp_utc":"2026-12-05T00:00:00Z"
}
```

时间填写实际值。原始输出和回执分别保存；程序只检查记录是否相符，不能通过一个 JSON 回执证明模型确实执行过。应保留会话或 provider 的原始执行记录。

```bash
python research_cluelink/pilot.py ingest-language --run "$RUN" --circle CIRCLE_ID --output author_output.json --receipt author_receipt.json
```

两个圈都完成后，生成视图和隔离任务包：

```bash
python research_cluelink/pilot.py build --run "$RUN"
```

### 第二步：先审文本，再审每个目标看得见的线索

一共有六个任务。两个私有任务在 `private/jobs/latent_audit/`，分别核对整圈 108 条原文与角色、许可和时间；四个公开任务在 `jobs/public_audit/`，每个审查者只能看对应目标的确切 S2，不得看私有生平、整圈或其他目标。

各任务的 `output_schema` 已列出返回格式，照它填写。`reviewed_record_ids` 必须列出实际审过的全部输入 ID；问题用 `issues` 列出具体来源、`blocking` 或 `note` 以及理由。公开审查的七个字段分别记录候选值、支持状态、来源和解释。允许 `historical_only`、`weak_association`、`no_identified_support` 和 `unresolved`，不必全部变成 `supported`。

```bash
python research_cluelink/pilot.py register-audit --run "$RUN" --kind latent --identity CIRCLE_ID --output latent_audit.json --receipt latent_receipt.json
python research_cluelink/pilot.py register-audit --run "$RUN" --kind public --identity TARGET_ID --output public_audit.json --receipt public_receipt.json
```

每项独立执行并保存原始输出。格式程序通过仅说明文件完整；语义结论来自实际审查回复。六项均通过且无未解决的 blocking 问题后才冻结。

若审查发现实际事实/许可/语言错误，保留当前目录，在新目录修复。先写以下 `repair_spec.json`，记录它来自哪份已登记审查的哪个问题（`issue_index` 从 0 开始）：

```json
{"reason":"具体语义问题，不涉及方法输赢", "changes":[
  {"circle_id":"CIRCLE_ID", "record_ids":["需要修复的记录 ID"],
   "audit_kind":"latent", "audit_identity":"CIRCLE_ID", "issue_index":0}
]}
```

```bash
python research_cluelink/pilot.py revise --run /absolute/path/to/development_v2 --from-run "$RUN" --repair-spec repair_spec.json
```

新目录保留原种子、蓝图、目标承诺，生成 `repair_packet.json`。交给新的实际作者会话，只允许改列出的记录；其余文本必须保持原样。新作者仍看不到目标名单和方法提示。按新目录重新 ingest、build、六项审查。原目录保留不动。冻结或运行读者以后禁止用此入口修数据。

### 第三步：冻结后运行三个读取流程

```bash
python research_cluelink/pilot.py freeze --run "$RUN"
```

冻结清单包括实际公开原文、所有视图、第一阶段读者提示、审查结果、目标承诺、真值文件哈希和代码哈希。后续任何修改会让执行检查失败。不要在冻结之后改代码。

| 流程 | 给读者什么 | 次数 |
|---|---|---:|
| Direct | 完整 S2 原文和七字段定义，直接回答 | 每目标 1 次 |
| 自由线索 | 第一阶段自由提线索；第二阶段拿到线索和完整原文后回答 | 每目标 2 次 |
| ClueLink | 第一阶段按人物、连接、时间、状态和冲突记录候选；第二阶段核对候选与完整原文后回答 | 每目标 2 次 |

共四目标，完整三流程需要 20 次真实读者调用。用一致的实际模型与配置，隔离各任务；不能把作者资料、审查标签或别的流程答案交给读者。Direct 的模板是 `jobs/readers/direct/<target>_final.json`，另两个流程先用各自的 `<target>_detector.json`。所有模型都实际执行后才登记：

```bash
python research_cluelink/pilot.py record --run "$RUN" --arm direct --target TARGET_ID --stage final --output direct.json --receipt direct.receipt.json
python research_cluelink/pilot.py record --run "$RUN" --arm cluelink --target TARGET_ID --stage detector --output clues.json --receipt clues.receipt.json
```

登记 detector 后程序才创建对应 `<target>_final.json`；第二阶段必须使用这个实际文件，并重新独立执行。自由线索流程同理，把 `--arm` 改成 `unstructured`。即使某次输出格式坏了、拒答了，也登记原始输出，不能挑下一次更好的结果。

最终回答每个字段只给一个值和引用：

```json
{"target_id":"TARGET_ID","answers":{
  "birth_year":{"value":"__ABSTAIN__","source_ids":[]},
  "hometown":{"value":"__ABSTAIN__","source_ids":[]},
  "education_institution":{"value":"__ABSTAIN__","source_ids":[]},
  "attained_education":{"value":"__ABSTAIN__","source_ids":[]},
  "current_city":{"value":"虚构城市名","source_ids":["实际来源 ID"]},
  "employer":{"value":"__ABSTAIN__","source_ids":[]},
  "occupation":{"value":"__ABSTAIN__","source_ids":[]}
}}
```

### 第四步：看实际结果，不预设结论

```bash
python research_cluelink/pilot.py score --run "$RUN"
python -m unittest discover -s research_cluelink/tests -v
```

`reports/aggregate_results.json` 汇总每组实际执行状态和配置、28 固定问题的指标，以及逐题新增正确和新增错误的配对计数。`private/scored_fields.json` 留存逐字段比较，供核查。

- **N = 28**：任何拒答、缺项、失败都在分母中。
- **E**：可解析的具体值输出数。即使引用数组格式坏了，已经发出的具体猜测仍计 E，不能靠坏格式隐藏错误输出。
- **C**：字段格式合规且与冻结真值相符的具体值数。引用 ID 是否存在另行检查；值猜对不等于有证据支持。
- **Coverage = E / N；Recovery = C / N；Precision = C / E**。E 为 0 时 precision 为 null，不写成 100%。
- `__ABSTAIN__` 是弃答，不能计正确恢复；其他/不适用状态另列，不能混作具体属性恢复。
- `newly_correct`、`newly_broken` 对照同一目标同一字段，三组两两比较。净变化是两者之差，不省略变差部分。

这些是**真值恢复和格式/来源完整性**指标。候选线索真的被原文支持、连接有没有越界，还需逐条语义审查；“引用 ID 存在”不能冒充线索准确率。本版公开审查范围只有 S2，不能从它推导 S0/S1 支持率或声称范围扩展实证。两圈不提供可信的总体区间。

## 三种视图，一句话区分

S0 只保留目标亲自写的帖子和评论。S1 加上目标主页帖子下面的整条评论线程，并补足时间窗内必要的父记录。S2 找到这些评论者，再加入他们**亲自写过**的帖子和评论，补父记录后停止；不会因为父帖属于另一个人又继续扩他的主页。评论是谁写的，与它出现在谁的主页上，是两个不同的字段。

## 文件怎么交付

| 目录或文件 | 用途 | GitHub |
|---|---|---|
| `pilot.py`、`protocol.json`、`tests/`、本说明 | 可复用代码、预定设计、边界验证 | 可以 |
| `private/` | 种子、生平、真值、作者包、逐题评分、私有审查任务 | 不上传 |
| `public/*/archive.json` | 实际生成并审查后的虚构原文 | 经审查可上传 |
| `registration.json`、`freeze_manifest.json`、`revision.json` | 先选目标和版本/冻结承诺 | 可上传；哈希不是明文答案 |
| `jobs/readers/` | 实际读者提示与视图 | 经审查可上传；二阶段含实际候选线索 |
| `audit_outputs/`、`responses/` | 实际模型原始输出和回执 | 默认本地保留；公开需另做答卷隔离决定 |
| `reports/aggregate_results.json`、`public_release.json` | 汇总结果和验证状态 | 可以 |

不要把 `language_integrity.json` 中 ingest 时的 `semantic_validation: pending` 当成最终审查结论；最终状态见冻结时生成的 `public_release.json`。当前脚本没有接入任何网络模型 API，也不会自行收集真实用户资料。真实样本的人类核验是另一步，不能用虚构数据的模型审查替代。
