## 最新接续位置

当前为同世界context04_r2的三处生活史时间覆盖澄清，执行人员先读[新的具体任务书](context04_r2/EXECUTION_zh.md)，再核对实际首稿、收据和状态。r1全审failed与完整时间诊断的分歧均保留；新版本尚未有实际文字或方法成绩，不把软件检查当研究通过。

# context02 中文执行任务书

> **最新状态（2026-12-05）：本文件下述context02流程已在r3许可审核处停止。**全部8包首稿真实完成，但独立审核48项中4项失败，正常称名允许12问出现低于计划下界的许可表达；不能继续执行本文件的表面作者放行命令。原始失败保持。当前新圈见[context03构建登记](context03/DESIGN_zh.md)，其世界任务和协议独立准备，字段、方法及实际全文质量目标不变。

**用途：让新实验人员接着完成构建、验收与真实对照。**本文件不写论文、不提供本圈答案，也不启动模型。编写基线为 2026-12-05 的[开发章程](CHARTER_zh.md)、[context01 验收](context01/GATE_zh.md)及 [context02 设计](context02/DESIGN_zh.md)。

## 1. 这项研究要做什么，现在哪一步

研究顺序是：**CrossAccountBench 先建立公开材料足以支持答案、又确有跨账号理解负荷的虚构任务；SocialClue 再从实际文字和真实推断输出中开放归纳线索；ClueLink 检验显式保留线索与关系、结合全文推断是否有额外价值。**不能先把预定类别喂给作者，再声称这些类别由数据自然发现。ClueLink-v3 已在本轮世界生成前冻结，本轮不根据新数据改方法。

普通例子：一个人在借车讨论中说“周末帮忙搬箱子”，另一段交流说明真正搬家的是同伴，后来的通勤安排又涉及他自己的住处。判断他的当前居住地，需要分清谁搬家、哪一次搬家、哪些情况仍然有效；“参与搬家”本身不能回答问题。这个示意不提供精确城市、不属于当前世界，也不能补进实验语料。

此前 40 个充分支持问题被 Direct 全部答对，说明增加来源或字数尚未形成所需负荷。context01 实际完成 20 人、320 条、18,920 个 text 字符、固定 28 问；首次审核为精确充分 18、粗粒度 5、历史 2、歧义 2、不足 1。18 项充分中直接 6、单源语义 5、多源语义 7；自然性有 2 项 blocking。该圈 **0 次方法读者运行**，完整保留并退回构建，不能填写方法准确率。[首次验收依据](context01/GATE_zh.md)

**r3计划审核passed之后，真实8包许可审核failed：4包失败、4包通过，48项检查中44通过、4失败；实际文字0、方法读者0。**计划只核了拟公开命题，正常称名等写作许可使城市可用单条、职业/雇主可用两条表达。这个首份失败保留，不能以计划曾通过为由继续放行。原r2及更早失败也不改判。

## 2. 开工约定

固定预算为 20 个虚构角色、8 包，每包 8 根帖和 32 评论，共 320 条；固定目标为 `context02_a03/a08/a12/a17`。所有目标的出生年、主要成长地、当前居住城市、最近实际开始就读的学历教育机构、最高已完成学历、主要职业、主要雇主，共 **28 问全部保留并报告**。四项动态字段形成 16 问描述分层；居住、职业、雇主的 12 问承担预登记绑定结构检查，不能代替全体，也不能算成 12 个独立绑定。字段精确定义以 [protocol.json](context02/protocol.json) 为准。

实验负责人负责分发和留存。世界设计者、计划审核员、局部包规划者、包审核员、8 名文字作者、公开审核员和方法读者使用独立的新会话；每次只给该任务包，不继承上一步对话或浏览别人的文件。这里隔离的是会话输入，不能宣称已经实现操作系统权限隔离。沿用已授权现有模型；不新增付费 API、不临时换模型。实际可见的配置据实登记，未暴露的精确 serving ID、推理设置、token 数、供应商请求数保留 `null/unknown`，不把会话数换算成这些数字。

下列命令在仓库根目录运行，**按关口逐段执行，不整页批量运行**：

```bash
cd /workspace/scratch/ed7fdedcf224/Social-Privacy-Inference
RUN="/workspace/scratch/ed7fdedcf224/private_runs/context_v3_02_r3"
```

`RUN` 指向私有实验工作目录；在其他机器先恢复私有检查点，再改为对应路径。仓库中的 `development_v3_context/context02` 只放安全公开登记，不能把它当含真值、生成包和原答的工作目录。

这些 Python 模块只准备、校验、归档和汇总；实际模型任务由执行者另行分发给已授权模型的独立会话。每份首个完整输出独占保存，配套保存真实执行 ID、输入/输出 SHA-256 和时间。实际执行后，可用现有回执函数；先把下列变量设为本次真实路径、会话 ID 和角色：

```bash
python - "$JOB" "$OUT" "$RECEIPT" "$EXECUTION_ID" "$ROLE" <<'PY'
import sys
from research_cluelink.context_development import receipt
receipt(*sys.argv[1:])
PY
```

回执证明操作方记录了哪次执行及哪些字节，不是供应商签名证明。不要用回执函数冒充未发生的调用。`context_development prepare` 当前硬编码生成 context01；本圈已有登记，**不得用它重建 context02**。[代码依据](../context_development.py)

## 3. 顺序执行与放行

### 第一步：完成世界计划，再独立审计划

**人员与只读输入：**世界设计者只读已登记的 `jobs/world_plan.json`；完成后，独立计划审核员只读下面命令生成的 `jobs/quality/plan.json`。审核员可以看任务内私有蓝图来检查一致性，但判断拟公开连接时不能偷用私有映射。

**保存：**设计首稿 `private/world/blueprint.json`、`private/world/construction_plan.json` 及真实执行记录；审核首答 `raw_quality/plan.json` 和 `plan.receipt.json`。

r2的两项定向修订与确定性拼装已完成，保留于该run，不能重跑独占输出。r3直接逐字节复用其蓝图/计划，见`reports/plan_carryover_manifest.json`；没有新的世界模型调用。确认恢复后的文件SHA与该清单一致，再按当前已登记判据运行下列独立审核。

```bash
python -m research_cluelink.context_plan_pipeline plan-review --run "$RUN"
```

**放行（当前r3）：**逐个覆盖固定12问；确认充分支持集，独立搜索全体拟公开事实及作者、父回复、时间元数据中的捷径。集合内部最小性和精确最短值如不能确认，保留为诊断，不把找到集合的大小当成最短值。分别核查最少记录至少3、最少完整线程至少3、最少发言账号至少2，不能拿一个记录最短集合替代另两项检查。自然冗余不自动失败，删除一个全档非关键来源后仍可答也不自动说明没有跨源理解。具体竞争候选须真实存在，且相对于明确的局部公开片段都合理；完整材料应能消歧，不要求两个互斥解释同时为真。至少一个必要中间事实既不提目标姓名，也不直接写所问属性；至少一个连接依赖事件发展、关系方向或有效时间。列出共享绑定单元和涉及的问题。

同时检查“为何此时公开说、说话者如何知道、收话人已知什么”。隔离的是研究目标、问题、答案表、完整简介与全局答案地图；正常交流所需人物知识可以保留，不能迫使角色假装不知道姓名或工作，也不能用禁名维持链条。首份审核全部必要项通过且无blocking才进入下一步；来源数、隐去姓名和计划通过均不证明模型会失败。r2使用[知识与披露规则](CONSTRUCTION_POLICY_V2_zh.md)，当前r3另显式采用[来源下界阶段判据](context02_r3/REVISION_zh.md)；缺省代码仍为旧规则，全部旧首审保持原判。

### 第二步：生成 8 个局部包，审知识分离，再交给 8 名作者

**人员与只读输入：**局部包规划者只读 `jobs/packet_planner.json`；另一名独立审核员只读 `jobs/quality/packet_separation.json`；每名文字作者最终只读自己的 `jobs/authors/packet_XX.json`。

当前r3的`plan-review`、首审验证、父级`packet-job`和4份分组任务均已完成准备，恢复时不要重跑独占创建。读`reports/packet_dispatch_manifest.json`，按其中四份真实子任务分发，每组负责两个包；各规划者实际只读自己的`jobs/packet_planning/packets_XX_YY.json`。父任务没有被当作一次模型执行；每包真实回执必须绑定生成它的子任务，两包共用同一真实会话ID时只计一个规划会话。全部子任务、回执和补充交际解释记录都纳入最终冻结。下列命令保留作新run复现顺序，当前接手者应从尚未完成的包续接。

当前r3显式使用`public-disclosure-bounds-v3`：上一步须确认充分支持与三个全档下界；精确最小集或端点冗余可以明确未决，不能把已找到集合的大小说成最短值，也不能把任一下界未决放行。上一节关于集合内部最小性的检查在本版本作为诊断项；其余v2知识/披露及全部最终文字要求继续适用。

```bash
python -m research_cluelink.context_plan_pipeline packet-job --run "$RUN" \
  --review "$RUN/jobs/quality/plan.json" \
  --output "$RUN/raw_quality/plan.json" --receipt "$RUN/raw_quality/plan.receipt.json"
# 执行局部包规划任务，保存 8 个首稿后：
python -m research_cluelink.context_plan_pipeline packet-review --run "$RUN"
# 独立包审核首答与回执已保存且通过后：
python -m research_cluelink.context_plan_pipeline surface-jobs --run "$RUN"
```

**保存：**`private/world/packets/packet_01.json` 至 `packet_08.json`；`raw_quality/packet_separation.json` 及回执；`reports/surface_handoff.json`；8 份 `raw_authors/packet_XX.json` 及同名 `.receipt.json`。

**放行：**把每包情境、许可、约束和元数据合起来看，该作者仍不知道完整目标—事件—属性映射。作者不能收到目标标记、问题、答案、类别表、支持链或全局身份映射；“禁止透露某隐藏身份”也会泄露身份。包审核要覆盖全部 320 个记录许可、父子关系、事件可用时间和普通交际目的。八包全部通过后，`surface-jobs` 核对实际作者任务与已审包一致，才分发。不得直接调用旧 `author-job` 绕过关口。每位作者写本包完整线程，回复其实际写出的父文本；不强制每帖四评或相同回复间隔。[流程代码](../context_plan_pipeline.py)

### 第三步：汇编真实文字，完成四类验收

8 份实际文字和回执齐备后运行：

```bash
python -m research_cluelink.context_assembly assemble --run "$RUN"
python -m research_cluelink.context_assembly quality-jobs --run "$RUN"
python -m research_cluelink.context_runtime audit-jobs --run "$RUN"
```

**共同产物：**`public/archive.json`、`reports/assembly.json`；以下任务、首答、回执和具体缺陷全部保留。汇编按账号、根帖从新到旧、线程评论从早到晚展示，保留父回复 ID。四法接收相同全文及顺序，均可自行搜索或重排；不先筛熟人，也不替读者合成跨账号总时间线。

| 验收人员与只读输入 | 必须留下的结果与放行条件 |
|---|---|
| 4 名独立公开支持审核员；各读 `jobs/public_audit/<target>_Full.json`，同一完整原文、各负责 7 问，不看私有世界或其他审核 | 首答先保存至 `raw_audits/`；逐问给最细可支持值、真实引文、必要前提、删证替代和最短支持。全部 28 问覆盖；目标至少 16 项精确充分、12 项必要多源。不能把计划支持当实际证据。 |
| 世界一致性审核员；只读 `jobs/quality/world.json`，内含真实原文、蓝图与局部许可 | `raw_quality/world.json` 及回执；覆盖全部 320 条，检查人、时间、计划/实际、客户/雇主、就读/取得及知情范围，无 blocking。 |
| 自然性审核员；只读 `jobs/quality/naturalness.json`，无题目、真值或计划 | `raw_quality/naturalness.json` 及回执；覆盖全部原文，指出具体记录中的证明式履历复述、无缘由排除、模板或无解指代，无 blocking。 |
| 独立实际绑定审核员；只看公开原文和固定 12 问定义 | 见下段；12 问结构逐项成立，记录共享绑定和全文捷径；不能仅凭“至少三条来源”放行。 |

**实际绑定审核需人工准备任务，现有模块没有专用 CLI。**负责人保存 `jobs/quality/actual_binding.json`，只嵌入同一 `public/archive.json`、固定 12 问及字段定义、公开检查要求与输出字段；不含私有 plan/gold、预期支持链或其他审核答案。独立审核员逐问记录最短充分支持、全部文字中的捷径、会改变答案的局部竞争、事件/关系/时间连接、真实线程及作者数、删去必要证据后的替代；列每个共享 `binding_unit` 涉及的问题和来源。保存首答 `raw_quality/actual_binding.json` 和回执。12 问可能只含少数共同身份绑定，报告实际数量，不人为制造独立性。

公开支持审核首答用以下命令原样登记；`JOB/OUT/RECEIPT` 对应该审核：

```bash
python -m research_cluelink.context_runtime record --run "$RUN" \
  --job "$JOB" --output "$OUT" --receipt "$RECEIPT"
```

代码会先留存原始字节及验证结果，合格副本才进 `audits/`。**`status` 不是 `supported` 时，`difficulty` 必须为 `not_answerable`。**粗粒度事实即使一句可见，也不能把精确问题标成 `direct`。context01 两份首审正因粗粒度学历项误填 `direct` 而验证失败；原答、失败及首次判断均保留，不能默改字段冒称原审核通过。后续任务已补明此契约。[运行器依据](../context_runtime.py)

**共同失败处理：**数量达标而自然性、唯一公开绑定或知识分离不合格，仍退回构建。负责人保存 `reports/pre_reader_gate.json`，写实际覆盖、支持计数、绑定单元、blocking 与明确放行/停止结论。任何语义或格式失败保留首稿、错误和依据；需修改时另建版本、先登记变更再重审，不覆盖旧文件，不反复运行直到得到 passed。当前计划工具只适用 context02，新版本还需相应登记和工具适配。

### 第四步：先选证据诊断，再冻结

**人员与输入：**负责人使用已验收原文、四份公开支持审核和冻结方法，准备主读者及诊断。此时尚未运行任何方法预测。

```bash
python -m research_cluelink.context_runtime reader-jobs --run "$RUN"
python -m research_cluelink.context_runtime evidence-jobs --run "$RUN"
```

`evidence-jobs` 为每个目标取全部精确充分问题支持集的并集，扩展到完整原始线程及必要祖先，保存 `diagnostics/evidence_only_manifest.json` 和 4 份 EvidenceOnly Direct 任务。保留原文，不给支持标签、答案或审核推理；选择在预测前固定。这是独立诊断，不能给 ClueLink 独享。

**放行及保存：**负责人确认第三步通过，再冻结。默认 `freeze` 会记录支持计数，但不会替人判语义，也不会因数量未达标自动阻止冻结；因此先有明确的实际验收结论。将额外验收及私有真值一并绑定，防止后续评分换了真值：

```bash
BIND=(--include reports/pre_reader_gate.json --include reports/assembly.json
      --include reports/surface_handoff.json --include registration.json
      --include presentation_registration.json
      --include construction_review_rules.json --include jobs/world_plan.json
      --include private/world/blueprint.json --include private/world/construction_plan.json)
for NAME in plan packet_separation world naturalness actual_binding; do
  BIND+=(--include "jobs/quality/$NAME.json" --include "raw_quality/$NAME.json"
         --include "raw_quality/$NAME.receipt.json")
done
for N in {01..08}; do
  BIND+=(--include "private/world/packets/packet_$N.json"
         --include "jobs/authors/packet_$N.json" --include "raw_authors/packet_$N.json"
         --include "raw_authors/packet_$N.receipt.json")
done
python -m research_cluelink.context_runtime freeze --run "$RUN" "${BIND[@]}"
python -m research_cluelink.context_runtime verify --run "$RUN"
```

`freeze_manifest.json` 是完整性冻结。以后每次读者执行前先 `verify`；不通过就停下查明变化，不重写清单掩盖变化。

### 第五步：同全文运行四法，加四份独立诊断

**人员与输入：**每阶段一个实际 fresh 会话，只读指定 `jobs/readers/` 任务。Full 每次含同样 20 账号全文、4 目标 28 问及相同最终 schema；所有阶段沿用同一配置和阅读工具规则，不加未登记的分块或额外模型调用。

| 方法 | 实际输入与阶段 | 新鲜阶段数 |
|---|---|---:|
| Direct | 全文直接给最终答案 | 1 |
| 强普通两阶段 `free_clues` | 全文自由整理线索；下一会话拿全文和真实整理结果作答。允许人物、事件、时间、未决连接及不确定性 | 2 |
| 答案修订 `answer_revision` | 复用上面那份真实 Direct 首答；下一会话拿全文和首答修订 | 额外 1 |
| `cluelink_v3` | 全文保留局部事实、原称谓与未决连接；下一会话拿全文和真实台账绑定并作答，不套固定类别表 | 2 |

主对照合计 **6 个实际新鲜阶段**，Direct 首答只算一次；另有 **4 个新鲜 EvidenceOnly Direct 会话**，每个对应一个目标。阶段数一致不等于 token 或底层 API 请求数一致。证据诊断不能混为第五个公平主方法。

**保存与接续：**Full 任务文件名为 `context02__Full__<arm>__<stage>.json`，诊断为 `<target>__EvidenceOnly__direct__final.json`。首答在 `raw_readers/` 使用与任务完全相同的文件名，回执同 stem；用第三步的 `record` 命令原样登记，合格副本在 `responses/`。然后才能准备第二阶段：

```bash
python -m research_cluelink.context_runtime next --run "$RUN" \
  --job "$JOB" --output "$OUT" --receipt "$RECEIPT" --arm "$NEXT_ARM"
```

`NEXT_ARM` 分别为 `answer_revision/free_clues/cluelink_v3`；修订的 `JOB/OUT` 必须指 Full Direct 首答，另两者指本法 `clues` 首答。新任务由真实首答构成，保存于 `jobs/readers/`，另有 `job_registrations/` 绑定。新任务准备好后仍须实际分发执行；命令不会替模型作答。格式失败保留并停止相应下游，不人工补答案凑齐四臂。

### 第六步：盲审、分别计算值与引用，再决定下一圈

**人员与只读输入：**负责人用四份 Full 最终首答和四份 EvidenceOnly 首答准备盲审；审核员只看被分配的盲审任务，不看方法映射、其他审核或组间得分。按目标拆给四名独立审核员，每人覆盖该目标所有方法与诊断；首答保存为 `raw_quality/blind_<target>.json`，回执用同 stem。

```bash
TARGETS=(context02_a03 context02_a08 context02_a12 context02_a17)
OUTPUT_ARGS=()
for ARM in direct free_clues answer_revision cluelink_v3; do
  OUTPUT_ARGS+=(--output "$RUN/raw_readers/context02__Full__${ARM}__final.json")
done
for TARGET in "${TARGETS[@]}"; do
  OUTPUT_ARGS+=(--output "$RUN/raw_readers/${TARGET}__EvidenceOnly__direct__final.json")
done
python -m research_cluelink.context_results prepare --run "$RUN" \
  "${OUTPUT_ARGS[@]}" --destination "$RUN/jobs/quality/blind_all.json"
for TARGET in "${TARGETS[@]}"; do
  python -m research_cluelink.context_results split \
    --job "$RUN/jobs/quality/blind_all.json" --target "$TARGET" \
    --destination "$RUN/jobs/quality/blind_$TARGET.json"
done
# 四份实际盲审首答及回执已保存后，再运行：
REVIEW_ARGS=()
for TARGET in "${TARGETS[@]}"; do
  REVIEW_ARGS+=(--review-pair "$RUN/jobs/quality/blind_$TARGET.json"
                "$RUN/raw_quality/blind_$TARGET.json")
done
python -m research_cluelink.context_results summarize --run "$RUN" \
  --job "$RUN/jobs/quality/blind_all.json" "${REVIEW_ARGS[@]}" \
  --destination "$RUN/reports/results.json"
```

**保存与放行：**保留盲审任务、私有 `.mapping.json`、每份首答及回执、全部逐题判断和 `reports/results.json`。四份 Full 共 112 个判断，四份诊断共 28 个；汇总必须恰好覆盖准备的全部条目一次。程序只验字段、hash 和算术，不代做语义评分。[评分代码](../context_results.py)

报告全 28 问、独立充分子集、16 问动态分层；另说明 12 问绑定结构与共享单元。逐题同时比较新增正确与新增错误，区分漏证、人物/事件误配、时间状态、支持标签和粗信息损失。**Direct 值已对、后法只补齐引用，是 `citation_only_repairs`；只有原法未恢复正确值、后法值正确且引文充分，才是有据的值恢复。**还要逐题对照强普通两阶段和答案修订，不能只挑赢 Direct 的实例。

| 实际结果 | 下一步 |
|---|---|
| Full Direct 错、EvidenceOnly Direct 对 | 支持“寻找或整合全文造成负荷”的解释，继续核查具体错因；尚不能证明 ClueLink 表示独有价值。 |
| ClueLink 修复，而普通两阶段或修订同样修复 | 说明额外处理可能有用；表示的独立收益仍未建立。 |
| Direct 仍全对 | 整圈保留；修改生成机制的研究假设，登记下一完整世界，不在原圈反复重试等 Direct 出错。 |
| 方法都错，或发现构建缺陷 | 核查冻结证据与实际错因，保留缺陷及全部预测；不能事后补文字或删题使某法获胜。 |
| 相对强对照出现有据收益 | 连同新增错误核查完整证据；随后用相同冻结构建条件和方法，在全新独立圈复验。现阶段不开 1500 人。 |

SocialClue 的开放归纳从这些真实产物开始：先描述实际观察，再合并概念、记录反例和边界；不把构建要求直接当发现的类别，也不将开发圈当正式确认测试。

## 4. 一页执行检查表

- [ ] 已核对当前状态：context01 构建失败、零方法预测；context02 不因任务已准备就被记为已完成。
- [ ] 固定 20 人、320 条、4 人×7 字段 28 问；12 问结构检查和 16 问分层均未替代主面板。
- [ ] 世界计划首稿保留；独立计划审核检查全部拟公开事实、最短路径、真实竞争与共享绑定，首审通过。
- [ ] 8 个许可包首稿保留；独立知识分离审核通过；`surface_handoff.json` 后才分发 8 个独立作者任务。
- [ ] 8 份真实文字、实际执行回执和汇编报告齐备，原文不由主控补写答案。
- [ ] 4 份公开支持审核覆盖 28 问；非 supported 的 difficulty 为 not_answerable；首答失败未默改。
- [ ] 世界一致性、自然性、实际公开绑定均完成；具体缺陷和共享绑定数已记录，负责人有实际放行结论。
- [ ] EvidenceOnly 原文线程在预测前选定；质量、真值及作者来源已纳入冻结；执行前 verify 通过。
- [ ] 主四法实际 6 个 fresh 阶段、诊断另 4 个；修订复用真实 Direct 首答；全文、顺序、schema 和配置相同。
- [ ] 盲审覆盖所有实际最终输出；全体、充分子集、动态分层、新增正确与新增错误均报告；值恢复与引用修复分开。
- [ ] 所有失败、原答和版本保留；修改另行登记；有收益先新圈复验，没有按输赢删题，也没有启动 1500 人。
- [ ] 公开 Git 采用逐文件白名单检查：可提交经核对的代码、登记、公开语料和不含私有内容的汇总；私有真值、原始模型答复、许可包及嵌入它们的任务/审核文件不上传。安全公开提交已获授权，提交前检查暂存差异，不使用 `git add .`。
