# context04：中文实验执行任务书

## 本轮要验证什么

我们研究的是：分散在多个虚构账号中的普通交流，能否共同暴露一个人的属性；模型能否正确找到、关联这些证据；显式线索表示是否改善判断。旧版本常把完整身份结论写入发言许可，局部作者即使不知道问题也会直接说出答案。本轮改为分开“人物知道什么”和“此时有理由公开什么”，让有效关联承担推断工作。

先读[构建依据](DESIGN_zh.md)及[上一批实际失败](../context03_r1/GATE_zh.md)。本轮是新的开发世界，20人、320条、4目标28问；四个单元预定为直接披露对照，其余24个拟间接披露。预定条件不等于实际可回答性或难度。七字段、观察范围、方法配置、四个强对照和评分保持原登记。

## 1. 登记后创建新世界

**当前接续位置：**生成前登记、首份世界、64情境与8包320条许可及真实收据均已完成。完整独立首审真实失败，59/64项通过、3项独立阻断、7项注记；详见[首审验收](PACKET_GATE_zh.md)。主控已回查并按事前公开计划实际应用三处背景事实修订，完整新审已经启动。接手者先核对私有状态与真实收据，不重新运行本节prepare、不覆盖首份世界/许可/审核。同一世界的[三叶计划](../context04_r1/registration.json)已经派生，见[实际阶段](../context04_r1/derivation_summary.json)；按[当前接续说明](../context04_r1/EXECUTION_zh.md)等待完整新审，通过后接续实际文字阶段。以下保留完整流程供新独立批次复用。本批实际文字与方法结果仍待完成，具体阶段见[许可规划聚合](packet_planning_summary.json)及[世界阶段记录](world_generation_summary.json)。

负责人先核定设计、代码和已核对的Git基线提交。以下命令只准备登记文件，不生成世界；私有数据使用新的空目录，旧批次不动。在仓库根目录运行：

```bash
RUN="/workspace/scratch/ed7fdedcf224/private_runs/context_v3_04"
python -m research_cluelink.register_context04 --run "$RUN" \
  --protocol-source research_cluelink/development_v3_context/context03/protocol.json \
  --method-source research_cluelink/development_v3_context/method_runtime.json \
  --base-commit ACTUAL_VERIFIED_COMMIT
```

`ACTUAL_VERIFIED_COMMIT`须替换为已核对的真实提交。该命令只准备任务，不调用模型。发布生成的安全协议与登记摘要并核对哈希后，才把`jobs/world.json`交给一个全新独立会话；只让它读这一个任务。首份`blueprint.json`和`episode_plan.json`保存在任务指定的私有目录。全部20人须有明确真值、生活史和知情来源；64次交流须有具体用途。作者不得读取旧数据、方法或模型结果。

负责人记录真实会话ID及实际输入输出SHA，角色`world_designer`。模型服务ID、推理配置、tokens等未暴露的项记未知；新鲜推断阶段不是服务提供方API请求数。所有首份输出、风险和失败保留。

## 2. 四个规划会话准备八包许可，再完整独立审核

```bash
python -m research_cluelink.context_indirect_construction planner-jobs --run "$RUN"
```

四个全新会话各只读取自己的`jobs/packet_planning/packets_NN_NN.json`，各规划两包；每包40条许可，不写实际帖子。角色`local_packet_planner`。规划者可以看到私有世界，但文字作者后来只能看到一个局部包。

重点检查：拟间接单元不能预装“人物＋属性值＋有效状态”的完整结论或同义改写；具体事件、人物名和机构名可以自然出现。平行事务要有自己的交流目的，并留下能公开区分人物、事件和适用状态的依据。未知的连接不得靠作者补造。

```bash
python -m research_cluelink.context_indirect_construction packet-review --run "$RUN"
```

把生成的完整任务交给另一个独立会话，角色`independent_semantic_packet_auditor`。它须覆盖20人、全部生活史、64情境和320许可，八包各审核八项，共64项。原六项之外，另审披露内容粒度与平行事务依据。实际失败也保存首份；不能用软件测试中的模拟通过替代审核。

```bash
python -m research_cluelink.context_indirect_construction surface-jobs --run "$RUN"
```

只有真实审核全部通过、无阻断且输入输出完整一致，命令才生成八个作者任务。失败时查具体事实与许可，登记新修订后再执行；不能覆盖原失败或直接放行。

## 3. 八个独立作者写真实文字，随后另审

八名新会话各只读`jobs/authors/packet_NN.json`，输出任务指定的40条`record_id/text`。角色`isolated_local_surface_author`。作者看不到问题、答案、披露分层和类别表，不能通过后续反馈修饰已交出的首稿。每条回复须回应实际父文本；相对日期依据本条自己的时间，跨日承接要清楚，不能把计划写成已完成。

```bash
python -m research_cluelink.context_assembly assemble --run "$RUN"
python -m research_cluelink.context_assembly quality-jobs --run "$RUN"
python -m research_cluelink.context_runtime audit-jobs --run "$RUN"
```

分别执行世界一致性、公开自然性两项全量审核，以及四个目标的公开支持审核。每名公开支持审核员读全部320条，但看不到私有真值、预定披露层和模型答案。逐问题保存引用、最细支持粒度、直接或单源捷径、互补记录及有依据的替代解释。记录数、线程数和发言账号数分别统计；两条记录不自动代表真正跨账号依赖。

世界与自然性任务分别用角色`independent_world_consistency_auditor`和`independent_public_naturalness_auditor`保存首份原始结果及实际收据；现有`context_runtime record`不接收这两种任务，不能强行传入或改任务类型。负责人核对其320条覆盖及阻断结论。四个公开支持任务使用`independent_public_support_auditor`并由`context_runtime record`登记。

本轮至少16问充分、12问必要多来源，且真实文字世界与自然性审核均无未解决阻断，才能进入原定四方法主比较。2026-12-05另在实际文字和预测之前登记了[一次完整构建诊断](../context04_r1/CONSTRUCTION_DIAGNOSTIC_zh.md)：若仅数量目标未达、其他实质质量均通过且有确认的必要多来源机会，可以按该补充执行全部28问的冻结强对照，主门槛仍记failed。原协议文件及主门槛不变。若不满足，完整保留28问和全部失败，查是公开连接不足、直接结论泄露、时间错误还是不自然的证明性语言。继续新开发版本，不能通过删除失败问题达标。

## 4. 冻结后做同材料的强对照

实际质量通过后，按[通用任务书](../context03/EXECUTION_zh.md)准备`reader-jobs`与`evidence-jobs`，冻结全部原文、审核、方法、真实收据和代码版本，核验冻结清单。冻结只证明字节固定，不代表质量通过。

负责人必须先人工核定本节的16／12和无阻断条件，现有freeze命令只记录阈值是否满足，不自动拒绝低于阈值的运行。默认冻结集合也不包括私有世界真值；首次freeze须用逐文件`--include`补入blueprint、episode_plan、登记、世界／规划／作者／质量任务、全部实际首稿及收据、交接与装配报告、操作跟进和构建代码哈希登记。不能传目录代替文件。先生成三份初始Full任务、四份EvidenceOnly任务及其manifest，再freeze；否则依赖不齐。真值文件须冻结在评分之前，不能评分时再读取未固定的另一份。

Direct、自由两阶段、答案修订、ClueLink-v3共享同一全文、顺序和工具条件。先执行Direct最终答案、自由线索、v3线索三个独立阶段；根据真实输出准备另三个最终阶段，其中答案修订使用真实Direct首答。共六个新鲜主阶段。另四个按目标准备的EvidenceOnly Direct只做定位困难诊断，与主比较分开。

用`context_runtime record`登记实际首份输出，用`context_results prepare`准备独立盲评分。原始不合法输出也保留；不能把自动格式校验误当语义正确。评分输入须使用已接受的`responses/任务名.json`，不要把哈希目录下同名`output.json`当目标名。

## 5. 怎样决定下一步

完整报告全部28问、充分支持子集、动态16问，以及预定披露条件和实际支持层。分别统计正确值、正确且有据、引用补全、无据猜中、错误归属、弃答及部分信息损坏。若Direct在充分项上仍全对，回查生成机制；若自由两阶段和修订同样修复，说明额外处理有作用，尚不能归因于结构表示。

只有完整配对输出产生可解释的效果，再用另一个独立新圈复验。SocialClue只从真实输出与证据归纳，保留失败与未决；本轮主动设定的生成条件要明确标为研究者设置，不能再宣称它们是完全自由发现的类别。正式测试另行冻结，不按模型错误修改。

每阶段更新PROGRESS、研究章程、实际运行记录和私有检查点。公开提交只包含安全代码、协议和聚合结果；私有真值、隐藏答案和原始私有档案不上传GitHub。接手者先核对最新状态和收据，接续未完成阶段，避免重新生成已完成首稿。
