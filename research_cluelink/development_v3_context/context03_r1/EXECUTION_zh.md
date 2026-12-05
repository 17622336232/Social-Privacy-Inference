# context03_r1 中文执行补充

本页接续[完整实验任务书](../context03/EXECUTION_zh.md)。原context03的首份许可审核因一处背景情境时间未决而failed。新的运行目录只保存已登记的时间修订，仍是同一世界。当前代码已实现并经主控逐段核对、知情代码审查与软件故障向量检查；这些不是新的模型实验或语义通过结果。

**实际执行进度（2026-12-05）：**步骤1、2和全部语言与质量审核已完成。原52文件快照、11处差异、全量复审48/48通过、八作者320条首稿及六个文字审核均保留。28问有18充分，但必要多记录仅9项；世界1阻断、自然性2阻断。本批次验收失败，未进入方法推断。恢复时保留本批次，继续[context04的新构建](../context04/EXECUTION_zh.md)，不重跑或覆盖本轮首稿。见[完整验收](GATE_zh.md)、[许可审核摘要](packet_gate_summary.json)和[文字生成摘要](text_generation_summary.json)。以下保留本次实际执行流程，不能将条件命令视为已通过的后续阶段。

## 1. 先准备修订，保存真实差异

恢复原私有运行完整52文件，在仓库根目录执行：

```bash
SOURCE_RUN="/workspace/scratch/ed7fdedcf224/private_runs/context_v3_03"
RUN="/workspace/scratch/ed7fdedcf224/private_runs/context_v3_03_r1"
python -m research_cluelink.context03_time_revision prepare --source "$SOURCE_RUN" --run "$RUN"
```

新目录必须尚不存在；中断后的不完整准备也保留，不能覆盖原答。命令核定固定登记、原始来源与实际failed审核，复制原始快照，只派生登记的11处字段，准备新的完整审核任务。检查`reports/time_revision_diff.json`与`revision_manifest.json`。这些派生文件没有新的世界或规划模型收据；原会话仍只计世界1个、规划4个。

准备后将原运行保持原样，新的操作记录写入新目录。原输入与全部首稿、收据、失败记录同时存在于`source_snapshot/`。人物、140格真值、166生活史事件、242来源事实、全部发言事实许可、其余七包、28问及四方法保持登记版本。

## 2. 新的独立会话重新审核

将`jobs/quality/packet_separation.json`交给一个全新、无继承研究上下文的审核会话。只给该任务；它须核读完整20人、64情境和320许可，使用原六项标准。不能复用原世界设计者、四名规划者或原审核员，也不能把代码测试中的模拟passed用于研究。

保存第一份完整`raw_quality/packet_separation.json`，失败也保存。负责人依据真实执行ID及实际输入输出字节记录receipt，角色为`independent_semantic_packet_auditor`；不可编写虚假的会话或模型参数。精确服务模型ID等未暴露的信息如实标未知。

```bash
python -m research_cluelink.context03_time_revision surface-jobs --run "$RUN"
```

此命令会保留首次看到的审核输出和收据哈希。任何失败、未完整覆盖、源材料变化或会话复用均不能放行。真实首审全部通过时，生成八份`jobs/authors/packet_NN.json`，并核对作者收到的包与被审核包的实际字节相同。

## 3. 实际文字、质量和方法对照

八个全新作者各只读自己的一份任务，分别保存40条`record_id/text`首稿与真实收据。随后使用原任务书的装配、公开支持审核、世界一致性、自然性、冻结与四方法流程，所有命令的`--run`改用本页的新目录。

```bash
python -m research_cluelink.context_assembly assemble --run "$RUN"
python -m research_cluelink.context_assembly quality-jobs --run "$RUN"
python -m research_cluelink.context_runtime audit-jobs --run "$RUN"
```

实际全文至少16问充分、12问必要多来源，并通过世界与自然性审核，才进入四方法主比较。若未达数量目标但一致性无阻断，只能做原登记允许的Direct构建诊断；不能称数据通过。已有计划和代码通过均不能证明Direct有困难。

冻结时纳入全部来源快照、修订登记与diff、真实审核、八作者首稿与收据、交接记录及代码版本。世界一致性审核要使用派生后的`private/world/blueprint.json`；公开支持和模型读者只收到自己的公开任务。28问、动态16问、强对照及评分不改。按完整面板报告新增正确值与损坏，引用补全与真正属性恢复分别计算。
