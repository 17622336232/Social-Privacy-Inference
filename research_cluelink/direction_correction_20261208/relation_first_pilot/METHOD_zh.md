# 关系优先 ClueLink 的输入、检索和修订

一名目标对应一份 Home 关系声明和一份 Full 观察表。程序先按互动定位可能相关的账号，再用读者提出的关系解释检索该账号参与的完整线程。读者记录事实和参与角色后，程序按共同经历、角色及字段计算候选。最后一名独立读者获得自然 Direct 的完整初答、全部原文和这些候选，决定哪些字段应当修改。

## 读者按什么顺序工作

1. **先读 Home。** 本轮开始时只提供该目标的主页标签、本人全部主帖和完整评论，包括他人的短评与表情。中性索引列出在这些线程留下互动的所有账号。账号出现在目标的线程、与目标直接对话是两种可核对的事实。读者可以对同一人保留几个关系候选，也可以没有可合理提出的候选。保存 `discovery` 后才提供 Full、题目和已冻结的 Direct(Full) 初答。
2. **按候选查找。** 每个候选写清可能共同经历的范围。程序用预先登记的中文通用检索词，加上从该候选既有引文中逐字取出的词，在对方发布或实际参加的线程中排序。存在命中词的数量、目标是否出现、对方是否为主页作者、根帖 ID 依次决定顺序。零命中也返回整条线程；任一方法均可在整个 Full 中自由阅读。一个共同活动者可以同时是同事，两个候选分别产生索引。
3. **用 Full 更新。** 对新公开材料支持、削弱或否定的原假设留存原版本与更新引文。新发现的关系、来源或具体共同范围另取新 ID。可立即执行 `update_routes`，用更新后的范围继续查找。补建的路线记录为 Full 阶段发现。只有在实际检索前保存的路线才能用于声称某次检索受该路线引导。
4. **记录事实和共同范围。** 一条观察指明原文、事实主体、场景及角色。有字段值时声明被描述的对象是个人、共同场景或该场景中的具体角色。共同范围另列目标和来源各自的角色依据，再为可关联的字段登记具体条件。反例和粗粒度候选保留。执行 `compile_evidence` 时不要求准备读者预先写出目标答案清单。
5. **逐题修订。** `revision_docket` 用完整问题 ID 将所有候选接入同一份 Full 初答。每条候选保留来源、共同场景、可用条件及冲突。修订读者可保留初答、填空、改值、撤回或只改置信度，可从完整原文发现准备者遗漏的候选。三种匹配流程用同一修订副表记录实际改动。追加与撤回均记录理由和原文；整段材料仍找不到依据时标为 `coverage_only`，供独立核查。

## 公共数据与原引

| 对象 | 必填内容 |
|---|---|
| `records` | 按原顺序排列的公开记录。每项含 `id,author_id,host_id,reply_to,date,text`。 |
| `profiles` | 可传当前视图的 `person_id,display_name,public_labels`。标签值按公开字符串引用。 |
| `questions` | 本目标已登记的问题，含 `id,target_id,field,as_of`。其余展示字段可保留。读者遵循运行时的完整中文字段定义。 |
| `span` | `{"record_id":"c1","quote":"纸托总算找着了😂"}`。同一句在正文内出现多次时追加从零开始的 Unicode 字符位置 `start`。程序复核逐字一致并补 `end`，采用左闭右开区间。 |
| 主页标签 | `record_id` 形如 `profile/bb/简介`，quote 引用标签值。ID 中的斜线按 JSON Pointer 转为 `~1`，波浪号转为 `~0`。标签没有对话线程和推定发帖日，Home 关系声明只能引用目标自己的标签，而且仍须有与该来源的互动原引。 |

## 准备者填写的 JSON

第一段只填 `target_id,hypotheses`。一个候选可写成

```json
{"id":"ha","peer_id":"bb","family":"activity","label":"曾一起参加活动的人","scope":"上次一起收拾桌面的场合","spans":[{"record_id":"c1","quote":"纸托总算找着了😂"}],"terms":["纸托"],"uses_fields":[]}
```

`family` 可选 `kin,co_residence,study,work,activity,neighbor,other`，仅选择一套查找方向。关系标签和共同经历用开放文字填写。额外 `terms` 可空，每个词须已出现在所附原引里。若用目标自己的出生年识别代际关系，写 `"uses_fields":["birth_year"]`，不能再用这条关系作为恢复出生年的新增支持。未知关系无需凭空制造第二种解释。

第二段包含四个数组。没有观察到相应材料的数组填空。下列字段名与可执行示例一致。

| 对象 | 内容 |
|---|---|
| `updates` | 每项 `id,state,reason,spans,uses_fields`。状态为 `retained,strengthened,weakened,retired`。引文和原声明同时留存。 |
| `new_hypotheses` | 与第一段候选同形。Full 新发现的账号须有公开互动，首次识别的来源阶段会保留。 |
| `observations` | 每项 `id,scope_id,subject_id,role,statement,spans,uses_fields`。未绑定主体或角色允许 null。可选 `facts,depends_on,time,time_kind`。`depends_on` 列出必要的已报观察，包括转述所依赖的原始披露；已知依赖必须显式登记。 |
| `facts` | 每项 `field,value,extent,grain`。值是原文表达或有根据的公开候选。`person` 属于已指明的个人；`scope` 是共同场景的属性，观察的个人主体应为空；`role` 还要填写受该事实约束的 `role` 名称。粒度为 `registered` 或 `coarse`。暂时无法提取字段值的角色观察可写空数组。 |
| `time` 和 `time_kind` | 起止日期用 `YYYY-MM-DD` 或 null。`status` 取 `explicit,inferred,unknown`。事实发生窗口标 `occurrence`，主张该状态适用的时期标 `applicability`，未知标 `unknown`。原帖发布日期保存在公开记录，不自动成为上述任何边界。 |
| `scopes` | 每项 `id,description,hypothesis_ids,role_ids,licenses`。同一场景可对几个关系解释分别检验。每项 `license` 含 `field,basis_ids,why,rule,counter_ids`，其中 `basis_ids` 至少有该场景的一条目标特定依据才能提出精确关联候选。 |

例如，在票桌活动的示例中，准备者分别记录来源说出的活动组织名称、目标自己描述的分票工作、来源在同桌的活动。共同范围可写成

```json
{"id":"table","description":"同次票桌收摊","hypothesis_ids":["ha","hw"],"role_ids":["target","peer"],"licenses":[{"field":"voluntary_group","basis_ids":["target"],"why":"目标亲自分票，题目要求实际参加","rule":"same_event","counter_ids":[]}]}
```

程序把同场景的组织名称与目标角色连接，分别检验两个关系解释，同时排除已撤回关系成为正向依据。来源另帖中的个人雇主，即使其与目标确实为同事，也会留在“来源个人所有”的记录中。示例的全部原文、两个关系解释、实际观察、初答和修订副表均由下面的命令输出。

## 程序计算与可检验边界

- 每条路径单独结合一个关系假设、一个目标角色、一个来源角色、一条字段适用条件和原值观察。互斥角色不会被合并为必须同时成立的一条路径。个人事实只对其明确主体生成目标候选。角色事实要求与目标在该场景的具体角色相符。
- 未知题目、错绑目标、不可定位的原引、越出 Home 的初始证据、依赖环属于输入错误。具体路径使用了所恢复的目标字段、只有粗粒度、缺少适用角色、来自已撤回关系或明确过期/相互冲突的适用窗口时，路径仍返回，并记录阻止其成为精确候选的原因。没有额外证据时可以保留空答。
- 时间交集沿用旧范围编译器。出现 `same_event` 只有在读者明确声明同一次事件时才计算。日期相交不能认证事件相同。查询日适用性另查所有直接与间接必要观察中明确标为状态适用期的前提。单次活动日期和未知界限均不视作状态届满。开始现段居住/就业的年份还需该阶段在查询日适用的依据。
- 保存引用的记录、字符区间、作者、实际线程和已声明的转述前提。重叠原引、相同作者或同线程都不等于拥有多个独立见证人。其他账号可能重复引用相同经历，其未声明来源不能由程序补造。疑似事实只有作者自己的公开误绑、不同事件碰巧同名、读者把个人陈述错标为共同值等情况仍需独立语义审查。
- 候选与某路线有原文交集，只说明该路线可定位对应线程。实际检索日志、源文盲审、移除关系/事实/无关等量材料的登记对照，才可检验检索与关联是否起作用。程序不会用隐藏答案选来源、决定修改或认定新命中。

基础互动索引复用 `research_cluelink/behavioral_relational/pipeline.py`。依赖闭包、日期/集合诊断复用 `cluelink_study_20261208/scope_compiler.py`，对象摘要和验证使用旧增量模块。新增部分包括真正触发检索的关系假设、条件性字段连接、完整依赖上的字段循环与适用期检查、初答绑定及对称修订副表。上述模块当前工程测试成功的范围仅为这些操作。

## 在仓库根目录运行示例

```bash
pkg=research_cluelink.direction_correction_20261208.relation_first_pilot
example_file=$(mktemp)
python -m "$pkg.test_method" sample > "$example_file"
python -m "$pkg.method" discover --public "$example_file" --target aa
python -m "$pkg.method" search --public "$example_file" --actor bb --co-actor aa --term 纸托
python -m "$pkg.method" routes --public "$example_file" --discovery "$example_file"
python -m "$pkg.method" reroute --public "$example_file" --discovery "$example_file" --ledger "$example_file"
python -m "$pkg.method" compile --public "$example_file" --discovery "$example_file" --ledger "$example_file"
python -m "$pkg.method" docket --public "$example_file" --discovery "$example_file" --ledger "$example_file" --baseline "$example_file"
python -m "$pkg.method" audit --public "$example_file" --baseline "$example_file" --revised "$example_file" --changes "$example_file"
python -m unittest -v "$pkg.test_method"
```

示例为同一文件以便复制。正式派发依次提供各臂授权的独立文件，原始公开世界与问题分文件时，供 CLI 的对象由监督程序按相同原记录和该目标的问题拼成。Python 调用可直接传 `records,questions,profiles`，无需更改世界文件。若观察、引文或依赖结构失败，保留原提交与失败原因，并按各臂一致的前瞻运行规则处理。
