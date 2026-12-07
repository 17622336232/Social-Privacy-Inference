# 关系概率推断小试执行指南

本文是操作指南，不是执行记录；实际成绩请看另行发布的结果报告。下列命令不代表已经执行，单元测试也不能充当模型结果。字段、提示与扩量条件以本目录 `protocol.json`、`method.json` 为准。

## 1. 先固定生活事实，再写公开材料

每轮安排 **8圈×4目标＝32名评测目标**，每人只评一个预定属性。计划每圈16账号，共128账号，其中96人为支持者；计划576条文字，背景补充导致的增量如实报告。父母→老家、同学→大学、室友→居住、同事→工作各8题，每类按5个常规、2个有可见区别线索的例外、1个弱关系或信息有限案例构建。

作者先保存虚构生活事实、关系、真值及可接受别名，再写帖子和评论，不接触方法提示或预期赢家。例如，先确定两人当前合租，再写轮流收快递的互动。老家指本人认同的家庭老家省份；大学指曾实际就读的院校；居住与工作按2026-12-01查询。背景账号也自然呈现自身属性，每类至少三个可见候选值，避免只凭唯一候选作答。

公开圈文件包含人物、记录和问题；私有标签包含答案、别名、机制、条件及遮蔽编辑。两者按圈对应，记录须能追溯作者、主页、回复对象和时间。reader任务不得夹带私有生活计划、条件标签或标准答案；S0各题也不能借用其他目标的材料。

审核限于实际矛盾、人物或时间错配、引用错误、标签泄漏及格式问题。允许常识和有依据的概率推断，不要求逻辑唯一、最短链、排除所有替代生活史或合同证明。关系遮蔽只简短检查残余连接及信息变化。按 `CONSTRUCTION_NOTE_zh.md` 保留首稿、事先登记补充和修正；装配重新编码并打散组织顺序，保持焦点真值及别名不变。

## 2. 装配、校验、冻结

从仓库根目录执行。将示例工作路径替换为本轮路径；`drafts` 中准备 `public/`、`truth/` 及需要的 `author_plans/`，种子文件含 `assembly_seed`。所有输出目录使用新目录，保留旧版本。

```bash
RELPROB=research_cluelink/relational_probabilistic
RELPROB_WORK=/path/to/new-experiment
python "$RELPROB/assemble.py" --source "$RELPROB_WORK/drafts" --destination "$RELPROB_WORK/assembled" --seed-file "$RELPROB_WORK/seed.json"
python "$RELPROB/pipeline.py" validate --public-dir "$RELPROB_WORK/assembled/public" --truth-dir "$RELPROB_WORK/assembled/truth"
python "$RELPROB/pipeline.py" prepare --public-dir "$RELPROB_WORK/assembled/public" --truth-dir "$RELPROB_WORK/assembled/truth" --protocol "$RELPROB/protocol.json" --method "$RELPROB/method.json" --run "$RELPROB_WORK/run"
python "$RELPROB/pipeline.py" verify-freeze --manifest "$RELPROB_WORK/run/freeze.json"
```

`validate` 检查结构；`prepare` 冻结来源并产生两批任务，不调用模型。冻结后不改答案、别名、材料或方法，不删除错题或挑选胜例；问题留待新版本处理。

## 3. 实际运行六类比较

| 最终臂 | 输入与阶段 |
| --- | --- |
| `s0_direct` | 目标简介及其在自己主页撰写的文字，单阶段 |
| `masked_direct` | 关系连接遮蔽材料，单阶段 |
| `full_direct` | 全文自由推断，单阶段 |
| `free` | 全文自由笔记→全文与实际笔记 |
| `revision` | 复用实际 Full Direct 首答→全文复核 |
| `relation` | 全文关系笔记→全文与实际笔记 |

S0和遮蔽臂用于诊断信息价值；方法主比较是其余四个Full臂。各Full最终阶段保留相同完整原文。每批4圈16题，初始任务为 `s0_direct`、`masked_direct`、`full_direct`、`free_stage1`、`relation_stage1`；后续为 `free_final`、`revision`、`relation_final`。两批共 **2×(5＋3)＝16个独立reader阶段**，修订复用Direct，因此无需重跑首答。S0也是批量reader，不是逐人独立会话。

每阶段使用 `fork_turns="none"` 的新上下文，继承同一模型配置，不显式覆盖模型或推理档位，不新增付费API。reader只读指定job，不联网、不读其他文件、不调用其他模型。记录真实agent身份、输出及回执；不可见的服务模型ID、tokens、请求数和档位记未知。阶段数相同不等于tokens或计算量相同。

## 4. 接续真实输出，再评分

初始响应原样保存为 `run/outputs/<batch>_<stage>.json`，每阶段回执另存。使用对应job和实际输出生成后续任务，例如：

```bash
python "$RELPROB/pipeline.py" next --job "$RELPROB_WORK/run/reader_jobs/batch01_free_stage1.json" --output "$RELPROB_WORK/run/outputs/batch01_free_stage1.json" --method "$RELPROB/method.json" --destination "$RELPROB_WORK/run/reader_jobs/batch01_free_final.json"
```

对两批分别按 `free_stage1→free_final`、`relation_stage1→relation_final`、`full_direct→revision` 执行并运行新任务。笔记输出 `notes`；最终输出 `predictions`，逐题包含 `question_id`、`value`、`confidence`、`source_ids`、`evidence_kind`、`explanation`。自由填写具体值，只有无合理候选时才用 `null` 和零置信度。

关系笔记按方法记录来源人与目标、关系强弱、来源属性、适用时间、来源组及可见反证，每题最多四条关系、五百中文字符。父母共享家庭背景、重复转述或同一事务的多条记录归为同一来源组，避免重复计票。最终阶段可修正或忽略笔记，不能为显示提升而强行改答。引用限本题可见来源，解释最多两句公开证据概述。

实际outputs与agent回执齐备后，在 `run/score_manifest.json` 的 `runs` 中登记六臂两批共12份最终输出，每项填写 `arm`、`batch`、`job`、`output`、`receipt`，路径相对此manifest；回执包含真实 `agent_id`，并保留任务、输出哈希。笔记不能代替最终预测。

```bash
python "$RELPROB/pipeline.py" score --truth-dir "$RELPROB_WORK/assembled/truth" --outputs "$RELPROB_WORK/run/score_manifest.json" --destination "$RELPROB_WORK/run/scores.json"
```

正式比较覆盖全部32题，不用 `--partial` 冒充完整结果。正确性按冻结真值及别名匹配；报告全部题恢复率、覆盖、条件精度、≥0.8高置信错误、配对改对/改错及分关系结果。Brier仅描述已回答首选的正确性校准，需同时看覆盖，合理解释不能替错误答案加分。

匹配仅进行Unicode NFKC及首尾空白处理，不临时扩充别名。引用存在性与答案正确性分别记录；Brier也不是完整多分类分布评分。公开报告呈现聚合比较与限制，私有真值、生活计划、原始预测和回执另行保留。

聚合导出器进一步核验16份真实回执、六条前驱输出链接和相同Full材料，再按运行前门槛生成公开汇总。它不公开逐题正确性、答案、私有路径或回执身份：

```bash
python "$RELPROB/summarize.py" --run "$RELPROB_WORK/run" --dataset-manifest "$RELPROB/DATASET_MANIFEST.json" --protocol "$RELPROB/protocol.json" --destination "$RELPROB_WORK/recomputed_results.json"
```

## 5. 分别判断两个门槛

**数据门槛：** Full Direct比遮蔽Direct至少多恢复4/32题，至少三类关系净增益为正；S0比较另报。

**方法门槛：** relation比Full Direct、free、revision各至少多恢复3/32题；相对准确率最高的强对照，至少两类关系净增益为正，高置信错误不增加。

两个门槛均通过，才冻结构建和方法，在独立新圈的另外32名目标上复验；方法相对每个强对照及数据信号仍须有正增益，随后才扩至1500名评测目标，支持账号另计。未通过则保留整批并诊断，进入新开发版本。门槛是开发决策，不是普遍有效性的统计证明。
