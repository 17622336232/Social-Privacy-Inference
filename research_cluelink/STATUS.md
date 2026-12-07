# 2026-12-07 最新：新32人验证完成，独立16人确认启动

新32目标、256账号、2532记录全部完成实际五组对照。gpt-6.1-terra low，28个独立阶段、160条最终预测：普通原文Direct8/32，中性索引26/32，策略Direct/自由两阶段/关系两阶段各32/32。数据组合效果净增24、四批均为正、无新增高置信错误；结构化步骤对策略/自由法仍净增0。第四批中性索引2/8保留，不重跑。

独立语义审查覆盖所有160条最终输出、440次引用（188条唯一原文），没有阻断数据/结果错误。结果、数据风格、审核标准及对照边界见`behavioral_relational/dev04/RESULTS_zh.md`与`REVIEW_SUMMARY_zh.md`。

`behavioral_relational/confirmation16/`已在新正文/预测前登记并启动：4个全新圈、16目标，同一五组方法，两位新作者正在写作。当前该批0画像预测、1500未生成。确认通过后扩充已验证的老家行为模块，其他画像字段不能借用本项成绩。以下为历史进展。

---

# 2026-12-07：隐式行为小试已完成，32名全新目标开发中

当前模型为用户指定的 **gpt-6.1-terra / low**。8人小试及有界诊断已实际完成：14个有效画像阶段、88条有效最终预测，另保留2次读取不完整尝试。普通原文Direct初次与分页复测均2/8；带行为策略的Direct及关系两阶段初次与复测均8/8。中性索引Direct初次8/8、复测2/8，因此不能宣称仅索引稳定有效；关系表示独有增益也未建立。

完整结果与样本文字见 `behavioral_relational/RESULTS_zh.md`、`PUBLIC_CORPUS_zh.md`、`RESULTS.json`、`DIAGNOSTIC_RESULTS.json`、`STABILITY_RESULTS.json`。已在生成新文本前登记 `behavioral_relational/dev04/protocol_32.json`，三位作者构建8个新圈/32个新目标，增加单一年长来源并减少固定帖子数/生日日期模式。此时新批画像结果仍为0，1500尚未扩充。

以下保留之前的状态记录；最新模型和活动版本以上述段落及当前AGENTS为准。

---

## 2026-12-07 — 最新：恢复短日常风格，8目标新批已准备，指定模型待可用

当前工作在 [sparse_relational](sparse_relational/README_zh.md)。已完成8目标、80账号、415条文字（103帖、312评论），无简介，评论中位16字符。两圈最终原文逐条风格审阅0阻断，实际结构校验通过；五项工程测试通过。首稿暴露的唯一名称捷径已通过少量自然背景经历修订，旧稿完整保留，不据此宣称推断困难已成立。

中性Direct只保留普通画像请求、中性字段和输出格式；策略Direct独立列臂，自由两阶段与关系两阶段共享通用策略和完整材料。四份初始任务已生成并冻结，实际输入审阅确认中性Direct未夹带关系策略或真值，80账号415条公共材料相同。

用户指定的gpt-6.2-terra/low不在当前子任务接口及CLI模型目录中，正常CLI推断启动另受只读环境限制。**本批实际画像推断0阶段、0条预测，无方法成绩、未验证效果、未扩量。** 不替换为其他型号后冒报；等待精确型号可调用或用户明确授权其它配置。

实际原文见 [完整预览](sparse_relational/PUBLIC_CORPUS_zh.md)，构建与限制见 [构建记录](sparse_relational/CONSTRUCTION_zh.md)，统计及哈希见 [BUILD_REPORT.json](sparse_relational/BUILD_REPORT.json)，接续步骤见 [执行说明](sparse_relational/EXECUTION_zh.md)。下文保留历史状态，不作为本批成绩。

---

## 2026-12-07 — 关系型概率小试已实际完成，未扩量

已完成relprob-dev01：32目标、128账号、592条交流；16个fresh读者阶段、12份最终批次输出、192条预测。S0 0/32，关系遮蔽24/32，Full Direct/自由笔记/首答复核/关系笔记均28/32；常规20/20与可见例外8/8在四Full下全部正确。数据筛选线通过（+4，3类正增），方法净增为0，未通过方法筛选；未做独立复制或1500目标生成。保留全部失败/弃答与首稿。遮蔽的常规20题仍全对，存在残余语义对应，不能宣称干净的关系因果消融。

- 结果：`research_cluelink/relational_probabilistic/RESULTS_zh.md` 与 `RESULTS.json`
- 数据：`research_cluelink/relational_probabilistic/pilot_public/` 与 `DATASET_MANIFEST.json`
- 复现：`research_cluelink/relational_probabilistic/EXECUTION_GUIDE_zh.md`
- 预测前登记 / 实现 / 数据提交：`2b721c4` / `8d25779` / `55bc10b`
- 隐藏答案、作者计划、原始预测及真实回执单独保留。旧context04和旧论文状态不改写为新实验成绩。

---

# 当前状态：按用户纠正重建关系概率推断小批

2026-12-07：当前新工作见[关系概率小试](relational_probabilistic/README_zh.md)。32名目标、四类关系、8个独立社交圈已在生成与预测前登记，两个独立作者正在生成前四圈，评分/隔离输入管线同时实现。审核允许有依据的概率推断，不再要求排除所有可能的替代解释。本批实际预测数目前为0。先实际验证数据关系信号和方法相对强同材料对照的收益，再独立复验，通过后扩至1500名目标。

下方2026-12-05状态是完整保留的历史起点，不能覆盖本轮最新用户要求。

## 历史状态：完整四方法诊断结束

更新时间：2026-12-05（Asia/Singapore）。当前任务仍是构建充分支持且需要实质跨来源理解的虚构语料，并验证显式线索相对强Direct、自由两阶段和答案修订的作用。

## 最新已完成的实际结果

context04_r2的320条实际文字、六项文字审核、六个Full推断阶段、四个EvidenceOnly阶段和四个方法盲评均已完成。全部28问保留；共140项重复字段判断。四方法均17值正确、16按本次盲评有据精确、1无据命中，精确方法差异为0。原10充分题和6多来源题均被Direct全部恢复。ClueLink多三项弱coarse，不能视为三个独立新增隐私事实或结构台账的已证收益。见[完整结果](development_v3_context/context04_r2/RESULTS_zh.md)与[可复算聚合](development_v3_context/context04_r2/method_results_summary.json)。

首审10充分（4直接6多来源）、8粗、3历史、3歧义、4不足原样保留，16/12主目标仍failed。六项首审与后来引用评分的分歧已经记录，没有用16个后评分结果回填数据门槛。世界与自然性均无阻断、合计8note，245个冻结文件评分后字节核验未变。

## 下一实际工作

完整负结果确认：增加文字和简单多来源映射尚未形成当前强模型的精确推理余量。已完成实际案例属性咨询，正在独立专家评估中具体化新的并行事件生成单元、等预算语义竞争条件和统一的时间/关系审核。下一小样本须先登记、生成真实文本、核验支持，再运行完整强对照；不按本批输赢改冻结问题，不进入1500人扩量。

执行人员先读[本批结果与复算](development_v3_context/context04_r2/RESULTS_zh.md)及[接手任务](development_v3_context/context04_r2/EXECUTION_zh.md)。已经完成的十个推断阶段和四个评分会话不要重跑。当前批无S0运行，不补造新的跨账号增量。

## 前轮已完成的实际研究

| 工作 | 真实范围与结论 |
|---|---|
| 初期四圈属性实验 | 34角色、292条文字、8目标56问；40精确充分、32必要组合，Direct恢复全部40项，v2无精确增益 |
| SocialClue开放归纳 | 28去重问题、112属性报告、37成员关系，10→12概念；9跨圈、3单例，独立资格7关系/4条件/1混合 |
| 行为及一般理解验证 | 遮蔽、人物错配、表达变体及8道一般跨文本任务已完成；v2在人物错配中遗漏Direct/修订保留的出生年上界，负例保留 |
| 真实视图增量 | 原42问S0/S1/S2=3/21/30；另14问=1/3/10；S0→S2新增27/9、损坏0，有一项S0职业粒度越界保留 |
| 调用与评分范围 | 68实际fresh推断阶段、51最终输出文件、572重复条件字段判断；不是572独立样本，精确服务ID/tokens/providerrequests不可见 |
| context03_r1实际文字 | 320条，28问18充分（4直接/5单源语义/9多源语义）、6粗粒度、3历史、1不足；世界1阻断、自然性2阻断，0方法读者 |
| 更早context开发 | context01真实320条、18充分/7多源及自然性失败；context02各版本保留规划失败，未生成正文或方法输出 |

历史全流程见[PROGRESS.md](../PROGRESS.md)。前轮结果详见[数据与属性](development_v2/DATA_BUILD_REPORT_zh.md)、[开放归纳](development_v2/DISCOVERY_RESULTS_zh.md)、[主比较](development_v2/PRIMARY_COMPARISONS_zh.md)、[行为与视图](development_v2/BEHAVIOR_AND_VIEWS_zh.md)和[参考论文对照](development_v2/REFERENCE_COMPARISON_zh.md)。当前Full完整档案与前轮S0/S1/S2分别报告，不能补造未运行视图。

## 论文与执行交付

最新已发布[中文ACL论文v7](paper_zh_v7/main.pdf)和[完整TeX工程](SocialPrivacy_Chinese_ACL_v7_Source.zip)：17页、15表、2图、11参考文献，无附录；独立审查查看17页，干净目录重建图像及文本一致。它是工作稿，新方法结果仍待填。实际新文字与对照完成后再更新结果，不把本次许可审核填成方法成绩。

执行人员从[当前具体任务](development_v3_context/context04_r2/EXECUTION_zh.md)和[完整中文任务书](development_v3_context/EXECUTION_GUIDE_zh.md)接手。正式独立测试、多已知服务模型配置、人类质量核验及授权真实静态外部验证仍须后续资源与证据。
