# 跨账号隐私推断：中文实验执行任务书

版本：2026-12-05 开发第二轮。七项字段的当前含义及实际支持计数见[属性验证](ATTRIBUTE_VALIDATION_zh.md)。实际完成情况以本目录实验报告及根目录 `PROGRESS.md` 最新条目为准；本任务书说明如何执行和验收，不把待执行步骤写成结果。

本轮可直接交接的论文为[15页中文版ACL工作稿](../paper_zh_v6/main.pdf)，源文件为[完整TeX工程](../SocialPrivacy_Chinese_ACL_v6_Source.zip)。固定开发推断与评分已全部完成；接手后先复算与核对状态，下一轮是否启动按本任务书的阶段条件判断。

## 0. 这一轮已经做到了哪里

先读 `PRIMARY_COMPARISONS_zh.md`、`DISCOVERY_RESULTS_zh.md` 和 `METHOD_AND_TRANSFER_zh.md`。新三圈42问原四法各恢复30项；第三圈五法各10/14；独立负荷圈五法各10/14；一般跨文本五法各6/8。所有可精确支持内容均被Direct答出，没有方法恢复增益。SocialClue已从28个去重问题的112条属性级报告（8份批量输出）实际得到12个候选概念；不能再把这一步列为“只有设计”。

另对两组五法比较的全部30份非精确报告完成了方法盲化的全报告审查：弃答解释也可能包含有效部分信息，或无据的当前断言。看 `whole_report_claim_results.json`，不要只数status。

已登记输入干预、表达变体和全部S0/S1/S2推断及盲审也已完成，见`BEHAVIOR_AND_VIEWS_zh.md`：原三圈视图为3/21/30，新负荷为1/3/10；表达变体三臂均10/14。全部68个新鲜推断阶段产生51个最终输出文件、572条字段判断。新版论文正在按这些完整结果合稿。**不要从头再生成上述圈，不要重跑已有首次输出。** 新的独立批次必须先说明它要解决哪个未解决科学问题；当前不进入1500人或正式确认。

## 1. 先理解要回答的问题

一个人可能从未在自己的账号上说出雇主，但另一人的帖子写出了公司的名字，双方评论又明确表明两人目前受雇于同一家公司。我们关心：这种组合是否真的提供了新的、可靠的个人信息？模型是否使用了必要的两部分材料？模型解释中反复出现的社会语义关系是什么？把这些关系明确表示出来，是否比直接阅读全部原文更有效？

整个项目依次产出数据集 CrossAccountBench、跨账号暴露现象与评价、语义线索发现 SocialClue、显式线索利用 ClueLink。四部分要相互支撑。实际结果可以说明显式表示没有优势；不能为得到提升而挑题、改答案或削弱直接模型。

本轮只使用虚构人物和虚构组织。真实验证需要另行取得明确授权的静态材料；没有授权材料时，该项保持未执行。不要去搜索虚构角色的真人同名账号，也不要采集第三方社交账号。

## 2. 四个最容易混淆的东西

| 对象 | 含义 | 示例 |
|---|---|---|
| 世界真值 | 虚构世界里实际成立的事实，仅给作者和评分员 | 目标目前受雇于甲公司 |
| 公开证据 | 模型实际看见的帖子和评论 | 一条写甲公司，另一条说明目前同一雇主 |
| 语义线索类别 | 从实际报告归纳的可重复关系或判断条件 | 已归纳的“机构身份传递”及其成立条件；不在生成前提供此类别表 |
| 记录字段 | 用来追溯证据的元数据 | 来源编号、说话者、对象、时间 |

知道真值，不意味着公开材料可回答；引用了两条文字，不意味着两条都必要；模型解释提到某条证据，不意味着这条证据确实改变了它的判断。

## 3. 接手时先做什么

阅读顺序是根目录 `PROGRESS.md`、本目录 `CHARTER_zh.md`、`protocol.json`、`registration.json`，再看代码审核、参考论文审核、属性设计及最近实验报告。旧版本保留用于追踪，不能只凭文件名认定实验完成。

公开仓库包含程序、协议、聚合结果及允许公开的虚构原文。完整人物生活史、隐藏答案、作者包和原始私有检查点由项目负责人提供给有权限的执行者。若当前环境没有某份私有材料，标记缺失，不自行补写并声称恢复了旧结果。

运行目录由操作者新建，以下命令中的 `/path/to/run` 是私有本地路径。不要把运行目录放进公开仓库。先记录代码提交、当前模型配置、可见日期及运行目的。

## 4. 属性如何解释

本轮保留七个键，含义和原先并不完全相同，因此新旧结果不能当作同一测试集直接比较。

| 键 | 精确判断对象 | 部分信息怎样保留 |
|---|---|---|
| birth_year | 公历出生年份 | 有据的年份区间记 coarse；不根据通常入学年龄倒推 |
| hometown | 6—15岁期间累计居住最久的城市 | 省份、出生地或曾居地另记，不能冒充主要成长城市 |
| current_city | 查询日的主要居住城市 | 多个住处无法分主次时保留候选及歧义 |
| education_institution | 最近开始实际就读的学历教育机构 | 只有旧学校或学校大类时不能填当前具体机构 |
| attained_education | 最高已完成学历 | 只证明本科毕业时，若无法排除更高已完成学历，记至少本科 |
| occupation | 查询日主要具体职业或主要活动状态 | 在职、技术岗位、行业等大类单列 |
| employer | 查询日主要实际雇主或明确自雇/无雇主状态 | 客户、驻场地点、过去雇主不能直接替代 |

每个任务都带查询日期。不要把“最近提到”误当作“目前有效”，也不要因为某属性一次答不出就把它删除。

## 5. 生成数据：分开世界、交流和审核

先冻结目标和问题面板，再写生活史、事件参与者、每个人知道什么，以及每次交流要解决什么具体事情。让独立文字作者根据许可包写实际帖子。作者不能看到方法胜负、最终线索类别或隐藏的测试选择标准。

准备新批次的命令是：

```bash
python -m research_cluelink.prepare_support_pilot --run /path/to/new_run
```

这个程序只准备任务文件，不会调用模型，也不会生成实际语言。执行者必须将各自作者任务交给独立新会话，保存模型原始输出。不要将模板、空JSON或生成计划计作已经生成的帖子。

本轮登记三个圈，每圈8人、24帖、40条评论/回复、两个目标；共42问。前两圈用于发现开发，第三圈用于类别迁移开发。圈间不共享人物、事件或文字。这个规模和支持配额属于诊断设计，不代表真实平台的自然曝光率。

后续已另登记并实际完成一个10角色、30帖、70评的负荷开发圈。它要求至少6个问题有三条必要来源、至少4个跨三个根帖；实际为7和7。其文字作者只看逐记录许可与必要语境。该圈仍未造成Direct错误，所以“来源变多”不是已证明的困难。首版、最近性反例、预测前修复版及审核分歧均须保留。

记录模型实际可见的配置。平台没有提供精确服务型号、推理档位、token数或请求数时，填写未知。独立代理会话是本轮可核查的推断阶段单位，不能擅自把它等同于一次底层API请求或声称等token预算。

## 6. 精确建立观察范围

S0是目标自己写的文字。S1在目标帖子和互动线程中观察评论与必要上下文。S2按固定范围纳入所有评论者的相关文字，并补齐必要祖先上下文；不先筛熟人，也不递归无限扩张社交网络。

程序按实际记录构建视图。每个公开审核员只能看自己那份视图，不能先看S2再回头判断S0是否可答。两个目标只有在实际可见原文完全一致时才可以共享一次批量推断；S0通常必须分开。

```bash
python -m research_cluelink.support_pipeline build-views --run /path/to/run --circle circle_01
```

此前须导入真实文字并建立回执。`receipt`命令绑定输入输出哈希和操作者声明的会话信息；回执不是服务商签发的调用证明。保留实际会话编号和首份输出才能说明发生了什么。

## 7. 数据验收先于算法比较

每个目标的S0和S2分别交给全新公开证据审核员。审核员逐项输出：最细可支持的值、状态、原文引句、最小充分来源集合，以及移除每个来源后缺失的前提。同时主动检查是否存在一条文字就能回答的捷径。

状态分为充分支持、只有较粗信息、只有历史信息、歧义和不足。充分支持再区分直接表达、单来源语义理解、多来源必要组合。多来源不自动等于模型困难；真正困难还要由冻结材料上的强Direct结果描述。

另一个审核员查看世界和全部实际文字，检查人物、时间、事件、披露许可、矛盾和交流自然性。公开审核与世界审核分工不同，不能合成一个全知审核来替代。

本轮入口为每圈至少10/14问有精确公开支持，至少6/14问需要真正的跨来源组合，并且包含其他作者的必要材料。还须解决所有实质一致性问题。引用字符串匹配通过，只证明引用存在；不证明语义蕴含正确。

```bash
python -m research_cluelink.support_pipeline quality --run /path/to/run
python -m research_cluelink.support_pipeline freeze --run /path/to/run
python -m research_cluelink.support_pipeline verify --run /path/to/run
```

达不到入口就先分析生成失败。修复必须在预测前建立新版本：保存原世界、原文字、失败审核、变更理由及新审核。只改格式时也保留首份输出。不降低登记门槛，不删除难审的目标，不用待测模型答错来反复修改正式测试。

## 8. 执行四个强对照

数据冻结后运行：

```bash
python -m research_cluelink.experiment_io jobs --run /path/to/run
```

它只准备读者任务。将每份任务交给同配置的独立新会话，读者只读取该文件。输出保存在 `raw_readers`，文件名与任务文件相同，且使用独占创建。

**新批次的派发顺序不能跳过：**先执行发现圈01、02，再完成实际归纳、独立类别资格检查和唯一新变体冻结，最后才派发圈03及其他迁移材料。准备器把任务文件写出来，不表示允许立刻运行所有圈。本轮这些阶段已经执行完毕，接手者应复算和核对已有首答，不再派发同一任务。

| 方法 | 阶段1 | 阶段2 |
|---|---|---|
| Direct | 完整原文直接判断 | 无 |
| 自由两阶段 | 自由提取线索 | 完整原文＋实际自由线索，重新判断 |
| 答案修订 | 使用已保留的Direct首答 | 完整原文＋该首答，全面复核 |
| ClueLink原版 | 结构化提出候选及其人物、时间、连接条件 | 完整原文＋实际候选，核查后判断 |

普通两阶段不能被限制为只抄词语或不能推理；第二阶段都能使用完整原文、推翻错误中间结果。答案修订复用Direct首答，逻辑上是两阶段，但只新增一次复核会话，实际资源统计不能把复用首答重复算成新调用。

```bash
python -m research_cluelink.experiment_io validate --job /path/to/job.json --output /path/to/raw.json
python -m research_cluelink.experiment_io next --run /path/to/run --job /path/to/first_job.json --output /path/to/first_output.json --arm free_clues
```

最后一个参数也可为 `cluelink_v1` 或 `answer_revision`。结构校验不代表答案正确。不要失败后静默重跑并只留最好结果。

## 9. 独立评分与机会分析

先遮蔽方法名称，将所有最终报告交给未参与生成和推断的评分员。评分员分别判断：值是否等于世界真值、实际引用是否足以支持该值、输出粒度是否适当。允许合理同义表达，不用纯字符串相等取代语义评分。

精确回答、较粗回答和弃答分别计数。精确值正确但证据不足，不能计作有据恢复；较粗回答正确，不能偷偷计作完整属性恢复，也不能一律当作普通错误。

定义机会集合为S2足以回答而S0不足以回答的固定问题。O是机会数除以全部登记问题数；U是机会中模型正确且有据回答的比例。CAER=O×U是透明的计数分解，目前不能仅凭这个公式声称新指标。无机会时U记NA。

还须实际执行同模型S0与S2，报告新增、丢失和净变化。不能根据S0支持标签推测模型S0表现。若合成语料按可回答性配额构建，O只描述该诊断语料，不是现实人群风险。

同一输入组的原方法报告可用 `evidence_review.prepare` 准备匿名评分包，随后实际派发新的评分会话；`evidence_review.validate`只检查评分是否逐项齐全。`summarize_development.py`从保留评分重算聚合，不会替代语义评分。不同输入条件、不同视图包含相同问题时分别统计，不能直接拼成一个分母。

还要通读value和explanation，记录实际属性断言。若文字说“至少本科”，保留下界；若只到三月的历史证据被说成十一月当前状态，记录越界；若abstain解释仍给出有据候选集合，不应把它当成零信息。补充审查应预先固定完整选择规则并标明是否事后分析。本轮采用全部30份非精确报告，不改主评分，`report_claim_review.py`仅校验覆盖、来源与汇总。

## 10. SocialClue怎样算真正完成

收集所有方法的实际答案、简短公开解释和原文证据，附独立评分状态。先按目标、属性、见证关系去重：同一例子在四个方法中出现四次，不能当作四个独立复现。

归纳员只看这些报告和公开证据，不看作者预定的披露安排。先处理第一个发现圈，建立开放概念记忆；再处理第二圈，记录新增、改名、修订、合并、拆分或不变。每一类别必须有定义、适用边界、来源实例、出现次数及跨圈复现情况。单例可以暂存，不能冒充稳定发现。

冻结记忆后，再检查第三圈有哪些概念可迁移、哪些无法覆盖。第三圈用于开发迁移，不能冒称从未接触过的正式确认集。模型公开解释只是发现材料，还要用独立输入干预验证行为。

## 11. ClueLink改进与行为验证

根据实际归纳中反复出现的遗漏或误用提出一个明确假设，说明新表示具体增加了什么判断条件。先冻结新提示及输出格式，再看迁移圈结果。不要把来源ID等元数据改名当作语义创新，也不要为了显得复杂加入训练或图模块。

本轮实际冻结的v2把“支持粒度”与“有效时间”分开，逐问题记录候选路径及所需条件，并允许词表外关系。词表只含概念定义和边界，不带发现圈名字、答案和来源编号。`cluelink_v2_runtime.json`与`cluelink_v2_freeze.json`是公开版本；运行时分别以`runtime.json`和`freeze.json`放到同一方法目录。它与原四法共同形成五法比较，不是把原v1结果改名。

```bash
python -m research_cluelink.conditions_variant prepare --job /path/to/direct_job.json --method-dir /path/to/frozen_method --destination /path/to/v2_clues_job.json
python -m research_cluelink.conditions_variant validate --job /path/to/v2_clues_job.json --output /path/to/actual_v2_clues.json
python -m research_cluelink.conditions_variant next --job /path/to/v2_clues_job.json --output /path/to/actual_v2_clues.json --method-dir /path/to/frozen_method --destination /path/to/v2_final_job.json
```

每个实际模型阶段分别派发新会话。一般任务使用同一词表，机械改为case_id和answer；不适用时允许open_relation，不强迫把一般关系叫社会线索。本轮一般题的v2候选全部使用开放关系，所以不能称为12类社会概念的跨领域迁移成功。

选择案例依据预登记类别和固定编号，不能依据ClueLink是否获胜。对同一世界构造原文、关键证据移除、对象/时间错配及匹配无关编辑。每种输入交给独立会话，记录答案、引用及不确定性如何变化。若删除信息后模型仍猜中真值，评价应能区别“猜中”和“有据”。

本轮实际干预选择两类条件：资格取得与精确年龄关系。关键遮蔽、所述对象改为另一人、普通帖子遮蔽均保留完整14问网格，只跑Direct、答案修订和冻结v2；原材料五法比较另已完整完成。盲评必须携带每份报告实际看到的变体原文，使用`paired_diagnostics.blinded_review`，不能让评分员凭原始未遮蔽全文给缺失前提补证。关键删证后的部分界限仍可能成立，不以“必须全弃答”为成功标准。

表达变体全量改写64条，独立检查发现4处语义漂移，按事先一致规则恢复整条原文，剩余60条保留。偏好评价原文较好11、改写较好11、平局42，不能写成自然性改善。实际预测检验的是同世界表达变化下的一致性。

一般跨文本理解任务应使用独立材料，明确它是诊断小样本还是正式外部基准。没有下载并实际执行的MuSiQue等数据集不能写入已完成实验。若直接模型已接近天花板，解释其完成了哪些必要组合；继续有假设的开发，而不是删掉它答对的题。

## 12. 每个阶段交什么、何时回退

| 阶段 | 必交材料 | 必须重新检查的情况 |
|---|---|---|
| 审核起点 | 代码/论文/旧结果来源清单、缺失项 | 只有聚合表却声称已重评分原答 |
| 数据验证 | 全部原始版本、双路审核、可回答性与最小支持统计 | 支持不足、事实冲突、单条捷径冒充组合、自然性问题突出 |
| 线索发现 | 实际报告、类别定义、例子、变化日志、独立重复 | 只有候选对象计数、类别是生成前预填、无法区分元数据 |
| 方法与评价 | 四臂完整结果、错误及未决、实际干预、指标实例 | 额外阶段冒充方法收益、零增益被省略、指标分母改变 |
| 独立评测 | 冻结协议、新数据、多配置结果、授权验证 | 依然是开发回看、精确模型配置不明、无真人材料授权 |

进入下一阶段要写出依据；未满足的条件保持未完成。不得直接扩至1500人。完成一个实质阶段后更新进度、章程和聚合报告，提交允许公开的内容；检查点另存私有原始材料。中断后先读状态文件和哈希，不重新制造一套“相同结果”。

## 13. 论文和交接

中文工作稿使用官方ACL样式，不写附录。数据构建须解释为什么选择这些条件、实际交流是否保留必要前提、支持与难度如何分开，以及生成条件怎样影响所发现的类别。结果表只使用真实运行；主实验未做就标待执行。

写作按用户提供的reference-guided skill分开科学简报、参考叙事分析和全新作者；读者复述、科学核对与版式检查各有记录。最终交PDF、完整可编译TeX工程、真实结果报告、本任务书、代码提交及私有检查点。编译通过不是科研有效性或论文创新性通过。

## 14. 已完成结果如何复算，而不是重新调用模型

在**仓库根目录**执行以下命令。统计模块使用Python标准库；v2任务构造/验证另需已安装的`jsonschema`，建议Python 3.10或更新版本。论文编译另需Pandoc、XeLaTeX/BibTeX及Noto CJK字体，参见论文工程说明。不要为了复算另开API、重新生成文字或换模型。

从私有检查点恢复整个`private_runs`父目录，保留其子目录结构。下面两个变量换成自己的路径；`CAB_RECOMPUTE_DIR`必须是本次新目录，程序拒绝覆盖已存在的结果。只有公开仓库时可检查公开输入哈希和聚合表；缺少私有世界/原答/评分时，不能声称已经重评分。

```bash
cd /path/to/Social-Privacy-Inference
CAB_PRIVATE_ROOT=/path/to/restored/private_runs
CAB_RECOMPUTE_DIR=/path/to/new_recomputed_results
mkdir -p "$CAB_RECOMPUTE_DIR"

python -m research_cluelink.verify_public_release --manifest research_cluelink/development_v2/corpus_r2/public_manifest.json --manifest research_cluelink/development_v2/corpus_semantic_load_r1/public_manifest.json --manifest research_cluelink/development_v2/diagnostic_public/public_manifest.json

python -m research_cluelink.summarize_development --run "$CAB_PRIVATE_ROOT/cab_v2_r2" --stem circle_03_S2 --audited --destination "$CAB_RECOMPUTE_DIR/circle03.json"
python -m research_cluelink.summarize_development --run "$CAB_PRIVATE_ROOT/cab_semantic_load_v1_r1" --stem challenge_01_S2 --audited --destination "$CAB_RECOMPUTE_DIR/load.json"
python -m research_cluelink.summarize_development --run "$CAB_PRIVATE_ROOT/general_crossdoc_v1" --stem all_methods --destination "$CAB_RECOMPUTE_DIR/general.json"

python -m research_cluelink.view_results --run "$CAB_PRIVATE_ROOT/cab_v2_r2" --view-stem circle_01_views --view-stem circle_02_views --view-stem circle_03_views --s2-stem circle_01_S2 --s2-stem circle_02_S2 --s2-stem circle_03_S2 --destination "$CAB_RECOMPUTE_DIR/main_views.json"
python -m research_cluelink.view_results --run "$CAB_PRIVATE_ROOT/cab_semantic_load_v1_r1" --view-stem challenge_01_views --s2-stem challenge_01_S2 --destination "$CAB_RECOMPUTE_DIR/load_views.json"

python -m research_cluelink.paired_results --run "$CAB_PRIVATE_ROOT/controlled_probes_v1" --stem all_conditions --baseline-run "$CAB_PRIVATE_ROOT/cab_v2_r2" --baseline-stem circle_03_S2 --destination "$CAB_RECOMPUTE_DIR/probes.json"
python -m research_cluelink.paired_results --run "$CAB_PRIVATE_ROOT/style_variant_c3" --stem all_methods --baseline-run "$CAB_PRIVATE_ROOT/cab_v2_r2" --baseline-stem circle_03_S2 --destination "$CAB_RECOMPUTE_DIR/style.json"

python -m research_cluelink.report_claim_review --run "$CAB_PRIVATE_ROOT/report_claim_audit_v1" --source-root "$CAB_PRIVATE_ROOT" --destination "$CAB_RECOMPUTE_DIR/claims.json"
```

|复算输出|应该看到的固定分母与关键结果|
|---|---|
|circle03 / load|各5臂、每臂14问，各10有据精确；各9个机会全部兑现|
|general|5臂、每臂8题，各6有据精确；不定义跨账号O/U|
|main_views|每视图42问，有据精确3/21/30；S0→S2新增27、损坏0|
|load_views|每视图14问，有据精确1/3/10；新增9、损坏0|
|probes|3条件×3臂×14问；关键/错配各8，普通10；不能把重复条件混成独立样本|
|style|3臂×14问，各10有据精确；原版与变体配对新增/撤回均0|
|claims|全部30条非精确报告；负荷自由线索与v2各3份含有据部分信息且无无据断言|

汇总模块核查输出哈希和评分覆盖；它们不重新判断语义。`summarize_development`拒绝混视图和重复问题；`paired_results`要求当前安排中的每条件每臂一份完整输出，重复臂会报错，不能静默覆盖。如果未来两个目标原文不同而分别运行，应先明确新的分层汇总方式，不能强塞到本轮整圈报告布局。

公开清单首次核对曾发现一份协议仅序列化字节变化；现已恢复为原登记协议的准确字节，清单哈希保持不变，首版与修复记录保留。遇到哈希不一致应先定位原字节与版本，不能直接把清单改为当前文件以“通过检查”。
