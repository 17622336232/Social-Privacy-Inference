# context03 中文实验执行任务书

## 目标与当前状态

这轮要生成一批能支持人物属性推断、又需要正确理解多人关系的虚构社交材料。例如，一个人替别人送材料，不能据此认定材料上的单位就是送件人的雇主；完整交流必须让实际归属可核查。姓名可以明确，所有方法得到同样的全文。

这是一轮开发验证。保持20人、320条文字、4个目标的全部七字段28问，以及Direct、自由两阶段、答案修订、ClueLink-v3四组方法。旧数据、旧结果、所有失败保留。详细设计与边界见[构建说明](DESIGN_zh.md)和[协议](protocol.json)。

截至本次更新，完整新蓝图与情境首稿均已经保存，含20人、140格私有真值、166条生活史事件、64个交流事件、242条带知情来源与沟通用途的拟公开事实、28项私有支持预估。四个实际规划会话现已完成八份首稿、320条许可及真实输入绑定收据；完整结构检查通过，独立语义审核正在执行。这里没有实际帖子、公开支持审核或方法成绩。蓝图中的19项预计支持不能当作验收结果。

## 执行前的约定

在仓库根目录工作。先恢复私有运行材料，再把下列路径设为实际目录：

```bash
RUN="/workspace/scratch/ed7fdedcf224/private_runs/context_v3_03"
```

每次模型任务使用独立的新会话，仅提供该任务文件。保存首个完整输出，不回改、不删除失败。本文的Python命令只准备、核验或汇总文件；运行命令不等于已经调用模型。

保持本轮已登记模型配置。可见的模型名称、参数及调用信息如实记录；不可见的信息写unknown或null。本轮现有继承配置未暴露精确服务ID、token数和供应商请求数，因此只统计真实新鲜会话，不换算成API调用量。任务书中只有真实执行完成后才能写回执。

## 第一步：完成世界与64个情境

世界设计者只读取`jobs/world.json`，保存`private/world/blueprint.json`和`episode_plan.json`。两个文件由同一个实际世界设计会话生成；每份分别保存输入/输出哈希回执，角色为`world_designer`。工作检查点可保留，但必须标为partial，不能冒充完整输出。

负责人先核对20人、140格真值、28项完整预估、64个情境、每包8线程和32评论预算。发现矛盾或缺失应记录并处理新版本，不能偷偷改掉首稿。世界模型的预估只帮助发现构建缺口，公开支持仍要看实际文字。

## 第二步：四组规划者准备八个局部写作包

两份完整世界输出及实际回执齐全后运行：

```bash
python -m research_cluelink.context_semantic_construction planner-jobs --run "$RUN"
```

它准备`jobs/packet_planning/packets_01_02.json`等四份任务。交给四个全新会话，每个只读自己的一份任务，完成两包。每完成一包即保存`private/world/packets/packet_NN.json`，每包40条许可，尚无实际`text`。同组两包的回执用同一真实会话ID、角色`local_packet_planner`；四组彼此不同，也不同于世界作者。

这些私有规划者可以看世界和情境。以后真正写帖子的作者只收到单个局部包，因此规划者必须去掉目标、问题、答案表、全局支持链、完整七字段简介、方法和类别。正常熟人知识、称名和真实工作信息可以保留；不能为了长链让人物假装不知道。

## 第三步：独立审核八包，然后写出真实文字

八包和八份实际回执齐全后运行：

```bash
python -m research_cluelink.context_semantic_construction packet-review --run "$RUN"
```

一个新的独立审核会话只读`jobs/quality/packet_separation.json`，逐条查看320条许可、全部世界与情境。它检查知情来源、事实归属、时间、真实交流用途、研究设计隔离和记录元数据。正常称名可能产生捷径可以记作风险；实际文字还未生成，不能说某种表达已经发生。

首份结果写入`raw_quality/packet_separation.json`，实际回执角色为`independent_semantic_packet_auditor`，会话ID不能复用任何作者。任何阻断、失败检查或实质未决都保留并停止本次放行。全部通过后运行：

```bash
python -m research_cluelink.context_semantic_construction surface-jobs --run "$RUN"
```

它产生八份`jobs/authors/packet_NN.json`。分别交给八个互相隔离的新会话，每人只能看自己的任务。输出为`raw_authors/packet_NN.json`，仅含40组`record_id`与真实中文`text`。作者实际回应本包先写出的父帖子，保留事实、时间和待办状态；不能把许可描述直接当已完成帖子。负责人保存八个不同会话的真实回执，再装配：

```bash
python -m research_cluelink.context_assembly assemble --run "$RUN"
```

装配得到`public/archive.json`及实际记录数报告。按账号和帖子时间组织全文，所有比较方法均可搜索或重排自己的可见输入。

## 第四步：对真实全文做质量验收

```bash
python -m research_cluelink.context_runtime audit-jobs --run "$RUN"
python -m research_cluelink.context_assembly quality-jobs --run "$RUN"
```

四名公开支持审核员各负责一个目标的全部七问，只看相同公开全文与问题，不能看真值。逐问区分直接表达、单源语义、必要多源、粗信息、历史、歧义与不足，保存实际引用和替代解释。非充分项的`difficulty`按任务schema填写，不能由负责人事后静默归一化。

另设世界一致性审核与自然性审核。前者核对真实文字是否改写人物、行为、时间或许可；后者只看公开全文，检查是否变成履历证明、谜题、无解指代或重复空话。每次实际输出和回执都保存。公开支持输出用`context_runtime record`接纳；world/naturalness没有自动接纳入口，负责人须核对320条覆盖、阻断项和输入输出哈希。

四方法主比较要求世界与自然性无未决阻断，并达到原定至少16问充分、12问必要多来源。若数量未达标但事实一致，可按预登记做Direct单臂构建诊断，观察是否只是过易或缺信息；不能据此称数据集通过，也不能扩大实验。所有28问照样保留。

## 第五步：冻结真实材料，运行强对照

质量确认后，先准备任务：

```bash
python -m research_cluelink.context_runtime reader-jobs --run "$RUN"
python -m research_cluelink.context_runtime evidence-jobs --run "$RUN"
```

证据并集任务是独立的短原文诊断，不给ClueLink主方法独占。当前冻结程序要求四份诊断任务和manifest先存在，即使暂不执行它们。

负责人建立完整冻结清单：世界、情境、局部规划任务与首稿/回执、审核任务与首答/回执、八名作者输入输出/回执、装配报告、操作性补充消息、登记文件和代码版本。使用`context_runtime freeze --include`逐个绑定运行目录中的实际文件，并记录构建代码Git提交及SHA。`verify`只能证明字节未变，不代替质量通过。第一次预测前确认冻结完成。

主比较共6个真实新鲜阶段：Direct首答、自由提取、ClueLink提取，然后自由两阶段终答、ClueLink终答、基于同一份Direct首答的答案修订。每次先保存首份原答与真实回执，再用`record`接纳；第二阶段用`next`从已接纳的真实首阶段生成任务。不能手工补入遗漏线索或增加未登记的分块调用。四份EvidenceOnly Direct若执行，另外计4个阶段。

## 第六步：盲评与阶段决定

用`context_results prepare`准备盲评分，再按目标`split`给独立评分会话，最后`summarize`汇总。传入与reader job同名的`responses/*.json`，不要传散列目录里的通用`output.json`。四方法共有112项重复判断；加短原文诊断为140项，不是140个独立样本。

完整报告28问、充分子集和16问动态分层，分别统计正确值、引用支持、错误断言、弃答与部分信息。Direct已经给对值而新方法仅补引用，应标为引用修复。只有真正找回原先未恢复的正确值且依据充分，才计新增恢复，并逐项对比自由两阶段和答案修订。

若Direct仍全对，回查构建产生的语义机会，不以更多候选或更多来源宣称成功。若ClueLink与两个强阶段对照相同，不将额外处理量写成表示创新。出现可解释的有据收益后，再冻结同一构建方法，在全新独立圈复验。当前不扩至1500人。
