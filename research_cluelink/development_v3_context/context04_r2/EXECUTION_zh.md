## 最新实际接手点：本批已全部完成

原文320条、六项质量/支持审核、Full六推断阶段、四EvidenceOnly及四目标盲评均已实际完成。四法17值正确/16按本次盲评有据/1无据命中；原10充分和6多来源全部恢复，无方法精确差异。首审10/6及failed不改，六项评分分歧和三项弱coarse完整保留。见[实际结果及复算](RESULTS_zh.md)。不要重跑作者、方法或评分；下一新构建方案另行事前登记。以下为本批历史执行规程，供核查和恢复原结果使用。

# context04_r2 接续执行任务书

本页供执行人员接手同一世界的三处生活史时间范围澄清。先读[修订理由](REVISION_zh.md)和[精确登记](registration.json)，再核对私有当前状态。登记时尚未实际派生、生成文字或执行方法；不能凭目录或命令判断完成。

## 1. 固定源版本，执行唯一派生

r0原62文件及r1完整100文件均已关闭。不要重跑源snapshot、改首稿、追加源报告或重新生成规划。新的私有计划SHA为`800ba3067d3f8a4e8cc603511dbab63b078fe6deb2defe0428ab9c45ba827450`；必须先公开该承诺和审过的代码，再执行一次：

```bash
R1_RUN="/workspace/scratch/ed7fdedcf224/private_runs/context_v3_04_r1"
R2_RUN="/workspace/scratch/ed7fdedcf224/private_runs/context_v3_04_r2"
R1_PLAN_SHA="6483e7acd245632af2894f90f7f11c0fc0bfb807ab08c40b3070f222f70585ae"
R2_PLAN="/workspace/scratch/ed7fdedcf224/private_runs/context_v3_04_r2_registration/revision_plan.json"
R2_PLAN_SHA="800ba3067d3f8a4e8cc603511dbab63b078fe6deb2defe0428ab9c45ba827450"
python -B -m research_cluelink.context04_followup_revision prepare \
  --source "$R1_RUN" --source-plan-sha256 "$R1_PLAN_SHA" \
  --run "$R2_RUN" --plan "$R2_PLAN" --plan-sha256 "$R2_PLAN_SHA"
```

程序只按三叶计划产生确定性版本及新的完整审核任务，模型调用为0。中断或失败保留；不能换目录重放同一计划。负责人保存实际命令返回值、首份输出、全部哈希和真实操作记录。

## 2. 完整新审核，通过后生成真实帖子

新的审核会话只能读r2的`jobs/quality/packet_separation.json`，不能复用任何来源世界、规划、完整审核或诊断会话。实际核读20人/140当前属性/64情境/320许可，逐包8项共64项；不是只核三行差异。指定输出须使用任务EXACT core JSON，额外遥测放最后聊天回复；首份failed也保留，不能清洗后覆盖。负责人根据实际会话保存receipt，然后执行：

```bash
python -B -m research_cluelink.context04_followup_revision surface-jobs \
  --run "$R2_RUN" --plan-sha256 "$R2_PLAN_SHA"
```

只有完整新首审64项全通过、无阻断，才会有8份作者任务。8名fresh作者各只读自己一包，依原有知情与交际目的写40条自然交流，不接收真值、目标或方法；保存首稿和实际收据。所有发言ID、父子关系、时刻、局部发表事实保持给定条件。语言中的省略和间接含义可以保留，但不能添加未知事实或为了答案补证明。

## 3. 审实际文字，决定研究用途

使用[context04主任务书](../context04/EXECUTION_zh.md)的装配与文字审核命令，把RUN设为R2_RUN。世界和自然性各由一个新鲜会话完整核320条；4个目标各由不同公开审核员核全部7字段与同一全文，给真实引句、最小支持集、单条捷径和替代解释。非充分问题仍保留粗粒度、历史、歧义或不足。

负责人在任何方法输出之前核对支持与真值一致性，并保存唯一分支决定：全部实质质量通过且16充分/12必要多源达到则主比较；仅数量不足但有充分必要多来源机会则按原补充完整构建诊断；实质质量失败则继续定位。第三种不能靠诊断名义跳过。完整四臂规则由[续接登记](CONSTRUCTION_DIAGNOSTIC_CONTINUATION.json)明确适用于r2，原r1补充原字节保留。

## 4. 冻结后一次执行完整强对照

先准备3份初始Full任务和全部4个EvidenceOnly任务，再冻结实际档案、28问、140私有真值、全部原始审核、来源副本、方法、代码、三叶计划、原补充、续接登记和分支决定。默认freeze清单不含全部私有世界，须逐文件显式包含；freeze检查字节，不替负责人证明质量。

依原方法执行Direct、自由线索两阶段、答案修订、ClueLink-v3，完整Full共6个fresh阶段，修订复用实际Direct首答。每个最终阶段都有同样原文和顺序；不得按Direct成绩取消或追加臂。EvidenceOnly只用预测前固定的原始证据完整线程并另列。实际最终报告全28项，不择优保留。

方法盲评要分别看精确值、正确且有据、仅补引用、无据命中、错误人物/事件/状态、弃答、下界及历史信息，完整列出新增正确与损坏，并与自由两阶段及修订比较。四臂112项是28问的重复条件，不是112独立样本；本轮没有S0，不补造跨账号增量。若Direct仍恢复全部充分项，保留全部结果并据此改进下一独立开发批次的构建假设，不能改这批冻结题目追求收益。
