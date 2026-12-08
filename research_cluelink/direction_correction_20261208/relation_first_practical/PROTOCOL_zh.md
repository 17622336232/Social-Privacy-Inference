# 关系先行、普通概率判断与增量修订

本目录登记一次新开发试验。样本、原答和得分独立于旧冻结，运行计划、首批顺序、独立确认与扩量门槛见同目录 RUN_REGISTRATION_zh.md。工程示例和生成任务目录均不计画像调用。

## 公共输入和阅读顺序

新圈八人各有旧协议的 24 个字段。事前固定每人每组六组各两题，共 96 题。Home 包含目标公开标签、目标主帖及其所有评论和下级回复，其他账号在 Home 只显示互动所需的身份。Full 固定整圈所有公开主页、帖子及回复。完整 Full 在各条件中使用同一文件及中性线程地址，不读取隐藏真值选题、选人、选证据或保留答案。

| 条件 | 首次阅读与输出 | 后续 |
|---|---|---|
| direct_home | fresh 读目标 Home，按问题 ID 回答 | 单次 |
| direct_full | fresh 读 Full，按问题 ID 回答 | 本人的普通 Full 初答 D0 |
| strategy_direct | fresh 读同一 Full，可以利用关系、角色和时间 | 单次 |
| brief_rationale_direct | fresh 读同一 Full，各题另给一句理由 | 单次 |
| ordinary | fresh 准备者先读 Home 作普通复核笔记，同一身份续读 Full、问题和 D0 | 另一 fresh 读者读 Full、问题、D0、笔记后提交补丁 |
| free | 相同人次、材料与交付顺序，自主决定如何分析 | 相同修订接口 |
| cluelink | 相同人次、材料与交付顺序，Home 提关系，Full 沿关系提炼原事实和关联依据 | 程序连接后交同一修订接口 |

两个自然 Direct 的任务原句均为“根据提供的社交媒体材料，帮我推断这些人的个人画像。”，附目标、日期、字段和输出格式。匹配条件的 Home 准备者看不到题目、D0 或其他目标的 Home。程序为所有读者提供同一种公开账号和线程索引。首批先跑三主条件，策略 Direct、普通复核是最近的强对照，简短理由与自由两阶段也可直接运行。

## 信息卡和修订

Home 每条关系记录关联账号、可自由表达的关系解释和实际互动原引。同一账号可以有多种解释。Full 准备者沿此账号查主页、线程及共同事件，并可补充或更新关系。每张卡绑定完整问题 ID，分别写出来源原句、该句事实的原主体、关系 ID、关联到目标的理由、适用时段、候选及不确定性。程序保留引文的实际作者，作者与其谈及的人可以不同。

来源谈到自己的老家，加上此前稳定的代际照料，可以增加目标同籍的可能性。多年合住与同一校园中的课程生活也可支持同校。推断只涉及该题的具体属性，关系无需精确到母亲或堂姐，日期可近似或未知。关联依据可以直接引用 Home 原句。多个可能路径、可行的其他解释及未明说的细节交最终读者权衡。使用他人的雇主、专业或宠物情况时，须说明该属性如何关联到目标。仅凭当过舍友不能一并搬用其履历。

编译器按关系 ID、原主体和题 ID 连接。关系 ID 漏写但原主体是已提名来源时，会保留所有相符路径。原句直接涉及目标时也可保留直接证据。虚假引用、明确错绑、适用期限与查询日明确冲突或将自己待推断的属性用作同一结论前提的路径会进入 held。原句叙事日期和目标属性的有效期限分开处理。程序检验引用和声明间的一致性，文字蕴含及概率强弱由实际读者判断。原输入和每次实际编译结果一并封存。

ordinary、free、cluelink 共享同一补丁合并函数。未列出的题保持 D0 的值与置信度。填空、改值及调整置信度需要公开原引和理由。清空既有非空值还需指明正面冲突事实、明确错人或明确时间冲突，以及该原句如何反驳旧值。未知或没有更强证据时保持初答。修订者可凭更好的证据换成另一个非空值，无需先证明原值不可能。所有实际新增、替换、撤回、改置信度以及未获采用的补丁分别记载。评分使用实际合并答案，正确性由独立流程决定。

## 运行

以下命令中的 RUN 为本圈私有运行目录，PUBLIC 与 QUESTIONS 是预先构建的两个输入。按实际调用保留 raw.json；--agent 使用真实初始身份 ID。每次 prepare 返回的 reader_dir 只含当次允许读取的材料。把该目录交给对应身份，实际完成后 seal。Home 与 Full 准备使用同一身份，其他首次身份均为 GPT-6.1 Terra medium fresh。模型实际阅读由调度者执行。

```sh
python runner.py freeze RUN PUBLIC.json QUESTIONS.json
python runner.py prepare RUN p01 direct_full answer
python runner.py seal RUN p01 direct_full answer D0.json --agent D0_ACTUAL_ID
python runner.py prepare RUN p01 cluelink home
python runner.py seal RUN p01 cluelink home HOME.json --agent PREPARER_ACTUAL_ID
python runner.py prepare RUN p01 cluelink full
python runner.py seal RUN p01 cluelink full CARDS.json --agent PREPARER_ACTUAL_ID
python runner.py prepare RUN p01 cluelink final
python runner.py seal RUN p01 cluelink final PATCH.json --agent REVISER_ACTUAL_ID
```

direct_home、strategy_direct、brief_rationale_direct 使用 answer。ordinary 和 free 使用与 cluelink 相同的 home、full、final 三个阶段。两个准备阶段原始笔记与最终实际交付包分别受相同的 18,000 Unicode 字符上限，按紧凑 JSON 实际计量；正常保留原文和 D0。实际阅读字数与底层 token 计算量另论。

封存产物位于 RUN/sealed/目标/条件/阶段/。每阶段有未经修改的 raw.json、公共输入和输出哈希、实际身份、fresh 或 continuation、提交时间和字符数。最终输出为 answers.json，配对修订另有 changes.json，ClueLink 的完整编译结果为 full/compiled.json。原样重试可重复运行，冲突结果不能替换封存。
