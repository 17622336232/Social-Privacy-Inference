# V5 执行与恢复说明

本文面向接手实验的人。它解释已固定的输入、真实模型调用与离线脚本的区别，以及如何从中断处继续。实际完成状态以结果报告和私有执行回执为准；本说明中的命令本身不代表模型已运行。

## 1. 当前研究对象

本版本研究“来源陈述自己的事实，目标与来源的公开互动支持有范围的概率转用”。预定候选字段只有五个：学校、当前雇主、当前居住城市、常做运动、去过的旅行城市。其他专业、学历、职业、入职年、宠物、活动职责等仍是各自独立的个人事实，不能因为认识某人便整组复制。

小试固定 16 位全新虚构目标、4 圈、128 个账号、192 道问题。24 字段分为六组，每位目标被问其中三组共 12 题，每字段在小试中出现 8 次。完整原文共 1,892 条：847 条原帖和 1,045 条短回复。40 道候选关系题中，25 道只有来源自述加关系支持，15 道另有目标自己的合法披露；这是预测前人物层面 20% 披露概率的实际实现，不能为制造方法优势重抽。

两份模型预读审查已实际覆盖全部原文和问题：135 强、53 中、4 弱、0 阻断。4 道弱题都是成长城市，原样保留。模型审核不等于人工审查、自然平台效度或方法收益。

关键文件：

- `protocol.json`：问题范围、构造方法、模型、开发门槛及公开边界。
- `method.json`：各臂任务、通用策略与笔记格式。V1–V5 沿用同一方法文件。
- `ACTIVATION_INTERPRETATION.json`：固定主比较为 Relation 对 Neutral / Raw，不能事后挑选最优臂。
- `FINAL_EVAL_PLAN.json`：通过小试后，1500 新目标中的固定独立迁移检查与语义审阅样本。
- `MATERIAL_MANIFEST.json`、`PILOT_BUILD_REPORT.json`、`PILOT_STRUCTURE.json`：实际构造和机械核对。
- `PILOT_ASSIGNMENT.json`：按圈 ID 排序的两批分配；分配不是预测。
- `REVIEW_SUMMARY.json`：两份预测前全文审阅的聚合结果。

## 2. 五个对照怎样运行

| 臂 | 输入与阶段 | 最终输出数 / 批 |
|---|---|---:|
| Neutral / Raw | 中性问题加完整公开原文 | 96 |
| Index | 相同原文加同一个仅由公开数据计算的通用索引 | 96 |
| Strategy | Index 输入加通用推断策略 | 96 |
| Free | 相同策略、原文与索引形成自由笔记；另一位新读者读完整输入及真实笔记后回答 | 96 |
| Relation | 相同策略、原文与索引形成结构化关系笔记；另一位新读者读完整输入及真实笔记后回答 | 96 |

因此每批主分析是七个读者阶段，不是五次调用。两批主分析共 14 个不同读者、960 行最终回答和四份第一阶段笔记。V5 在检查得分前另登记了三项运输说明修正；整次执行实际预计 17 个身份、1248 行最终回答，包含 288 行保留诊断，见[修正说明](TRANSPORT_CORRECTION_zh.md)。Free / Relation 的第二阶段不能由脚本代写笔记、跳过第一阶段，或用另一个臂的输出替换。

每位实际画像读者固定为 `gpt-6.1-terra`、`reasoning_effort=low`、`fork_turns=none`。作者、工程审阅者和语义审阅者不是画像读者，不计入画像实验的样本量。没有额外付费 API；型号不可静默替换。

## 3. 私有目录与恢复顺序

以下路径均相对仓库根目录：

```text
private_runs/multiprofile_relations_v5/planning/
private_runs/multiprofile_relations_v5/pilot/truth/
private_runs/multiprofile_relations_v5/pilot/life_histories/
private_runs/multiprofile_relations_v5/pilot/review/
private_runs/multiprofile_relations_v5/pilot/inputs/batch001/
private_runs/multiprofile_relations_v5/pilot/evaluation/batch001/
private_runs/multiprofile_relations_v5/pilot/evaluation/batch002/
private_runs/multiprofile_relations_v5/pilot/evaluation_primary/batch001/
private_runs/multiprofile_relations_v5/pilot/evaluation_primary/batch002/
private_runs/recovery/LIVE_STATE.json
private_runs/recovery/CURRENT_WORKFLOW.json
```

每个 evaluation 目录包含冻结清单、reader_jobs、dispatches、outputs、receipts、stage_links 和 reports。读者工作副本在仓库外的 `multiprofile_readers/v5_pilot_batchNNN_STAGE/`。历史回执中的绝对路径是执行当时的位置，搬迁后不要静默改写历史记录。

恢复时按以下顺序处理：

1. 读 `LIVE_STATE.json`，核对实际 dispatch 与已收集 receipts。
2. 对“已调度但未收集”的阶段，先检查原读者目录是否已有 `output.json` 和 `read_receipt.json`。未收集不等于未运行。
3. 两个文件已存在时，用收集器核对哈希、页序、问题覆盖和 schema；通过后收集原文件。不能因答案不理想重新调度。
4. 原读者因显示截断或提前结束而未完成时，只让同一读者续读相同冻结输入。保留首次输出（如果已经生成）、传输事件、原始回执及续接说明，不提供真值或得分反馈。
5. 收集第一阶段后，才构造相应第二阶段。没有真实完成的第一阶段就没有合法的第二阶段输入。
6. 全部固定臂完成后计分。即使某一臂先暴露没有收益，也完成其余已经固定的臂。

## 4. 离线命令的作用

这些 Python 脚本不调用模型。它们只构造材料、冻结输入、制作无损分页、记录实际调度返回的身份、收集已经存在的真实输出并计分。

下面以仓库根目录为工作目录，用 shell 变量缩短路径。变量不是秘密，种子文件的内容不能输出到公共日志。

```bash
mp5_public=research_cluelink/multiprofile_relations
mp5_private=private_runs/multiprofile_relations_v5
mp5_run="$mp5_private/pilot/evaluation_primary/batch001"
```

已有 pilot 不要重复生成。若在新的恢复位置验证构造可重复性，应使用空的临时输出目录、原种子与原协议，比较字节或 SHA256 后保留核验结果；不要覆盖冻结文件。

结构验证和批次分配示例：

```bash
python3 -B research_cluelink/multiprofile/corpus_tools.py validate \
  --public-dir "$mp5_public/pilot_public" \
  --protocol "$mp5_public/protocol.json" \
  --expected-targets 16 \
  --output "$mp5_private/recheck_structure.json"
```

`--output` 必须是不存在的新文件。原 `PILOT_STRUCTURE.json`、已接受的审查和冻结清单不覆盖。

读者副本由 `reader_support.py prepare` 创建。外部实际调度返回身份后，才可用 `dispatch` 记录那个身份；`dispatch` 命令本身没有调用模型，也不能填一个虚构的 agent ID。

```bash
python3 -B research_cluelink/multiprofile/reader_support.py collect \
  --run "$mp5_run" --stage free_stage1

python3 -B research_cluelink/multiprofile/pipeline.py next \
  --run "$mp5_run" --stage free_stage1 \
  --output "$mp5_run/outputs/free_stage1.json" \
  --receipt "$mp5_run/receipts/free_stage1.json"
```

随后为 `free_final` 建立新的隔离副本并真实调用一位新读者。Relation 同理。每个阶段只收集一次；已收集的输出不能覆盖。

读者必须实际展示并阅读全部元信息、全部问题、所有原文、适用的索引及真实前阶段笔记。`part_001.json` 可以按普通字段、每 16 题一组及笔记分段展示，其余页一次展示一至两页。确保外层与内层工具输出预算足够；发生截断就完整重读相应页。程序解析成功不等于模型已阅读。

`read_receipt.json` 记录实际 job SHA256、实际 output SHA256、完整有序的 pages_read、账号数、记录数及 `other_inputs_read:false`。这些是执行记录、文件一致性检查与模型自报，不是服务商签名认证或操作系统层面的隔离证明。

## 5. 计分、门槛与语义检查

每批 `score_manifest.json` 固定列出五个最终臂的输出与对应 receipt。V5 的主分析明确使用 `evaluation_primary`：其中 Neutral/Index 是中性运输说明下的四个阶段，其余十个阶段按原始 ID、哈希和笔记链复制保留。`REUSE_MANIFEST.json` 说明复用，不能伪装成新调用。原目录的三个受影响尝试另作诊断。

完整收集后，专门的派生汇总入口核对选择与全部 17 个身份，再调用原冻结计分逻辑；它同时保存 960 行主分析与 288 行原始诊断，并纠正通用汇总程序硬编码的“no reruns”描述：

```bash
python3 -B private_runs/multiprofile_relations_v5/planning/sync_primary_execution.py
python3 -B private_runs/multiprofile_relations_v5/planning/score_primary.py
```

输出为本目录的 `RESULTS.json` 和 `TRANSPORT_DIAGNOSTIC.json`，逐题详情留在私有目录。此入口只能在全部固定阶段完成后运行一次；不覆盖已有报告。不能对原始目录直接运行通用汇总并把它误称为中性主分析。

严格主分只接受预测前冻结的 canonical 和 aliases，按既有规则规范化。非空错误与 null 弃答分别计数，但准确率分母包含全部题目。不能结果后扩别名、补预测或删除失败题。需要报告语义等价时，单独给补充分析，严格表不变。

固定开发门槛同时要求：

- 192 题和五臂全部完成；
- 来源经普通概率标准审阅，不能由私有关系标签代替公开支持；
- Relation 相对 Neutral / Raw 在五个非背景组中至少三个组净正确数为正；
- 总体净正确数为正；
- Relation 额外高置信错误（confidence ≥ 0.8）不超过两个。

学校、工作、居住、日常和经历每组包含四个字段。某组有增益不表示该组四个字段都已验证。Relation 对 Free 和 Strategy 的独有增益另行报告；它不是事后添加的扩量门槛。16 人小试是开发筛查，不能将 192 题或 960 个臂级回答当成独立人物样本，不能据此宣称统计显著或真实平台泛化。

语义复核应读实际恢复、损坏、弃答、错误与相关公开上下文，同时区分“完整上下文支持答案”和“回答所列引用足够”。ID 存在性检查不能证明引用链充分。

## 6. 1500 的条件与实际评估边界

只有本版小试满足上述固定门槛并完成语义复核，才按原种子和 final 素材划分构建 375 圈、1500 位全新目标、10500 个支持账号、总计 12000 个账号与 18000 道问题。开发人物不计入 1500。脚本保留最后一个单圈批次，不能复制相邻圈凑成双圈。

```bash
python3 -B research_cluelink/multiprofile_relations/build.py \
  --split final --targets 1500 \
  --seed-file "$mp5_private/planning/master_seed.json" \
  --public-dir "$mp5_public/final_public" \
  --private-dir "$mp5_private/final" \
  --report "$mp5_public/FINAL_BUILD_REPORT.json"
```

该命令只生成材料，实际画像调用数仍是零。全部材料要做机械一致性核验，并按固定索引 0、74、149、224、299、374 审阅六个完整圈。正式独立迁移检查固定选最终语料按圈 ID 排序后的前四圈，共 16 人、192 题，完整运行五臂。这个结果不能写成“1500 人已评估”；若独立迁移不支持开发结果，应报告失败及其解释，不换下一批直到出现收益。

## 7. 公开与私有内容

可准备公开：代码、固定协议、模型素材、虚构公开文本、聚合指标、方法及局限说明。

保留私有：种子、真值、别名、人物生活史、作者计划、逐题原始预测、调度回执、完整检查点。公开文本使用虚构人物；同名或模板复用不等于独立自然样本。

公开 Git 推送曾被自动审批拒绝。接手时不能换接口绕过；先完成具体公开载荷的审查，再由负责人取得公开推送所需的明确授权。恢复和本地工作可以继续。
