# 关系与共同事件的多候选比较

来源关系开发圈的旧方法在 96 题上得到普通 Full 84、策略 Direct 88、简短理由 87、ClueLink 87。一个可核对的遗漏是，准备者以压花纸沾油推断爱好，并写明只见一次。目标在另一条线程说两人每天合用耳机，另一人还在自己主页说每天在同一路段听广播剧。这些材料已在 Full 中，旧卡没有把后一种解释交给修订者。独立圈前四人的旧 ClueLink 与 Full 都答对 47/48，新增的出生年份来自毕业年和常见年龄，且答错。更早的无反证撤回和空关系 ID 另有原始记录。

## 收集与修订

Home 准备者先提关系，保留来源账号、开放的关系解释及原引。同一人可以是同学、舍友或其他关系候选，亲等和日期允许未知。另记具体事情的原主体、角色、时间、频率和原引。Full 准备者沿互动和来源自述找候选，再把具体事情关联到固定问题。来源所做、双方共同做、收受、在场和观察可区别记录。同一候选的多个来源各留路径，同字段的竞争值并列，无材料的题允许空表。关系标签和字段机制均用开放文本。

编译器逐条核对公开引文，从原文取实际发言者，再按关系 ID、原主体、事件、完整题 ID 绑定路径。每个值保留各路径的关系解释、具体机制、可支持的粒度和局限。同题同值经过 Unicode、空白和大小写规范化后合并，语义同名可由准备者统一写法。程序报告价值陈述的发言者和原线程。两条路径的发言者、线程及标识出的同次事件均无交集，才标为不同来源与语境；共同依赖的关系原引纳入判断。这个标记描述记录间的重叠情况。

三个序数等级为 strong、plausible、tentative，给修订者作阅读顺序。日常爱好更看重目标亲自、共同参与的频率。多次独立具体活动可合并为反复参与的支持。来源独自常做、目标只接触物品或在场的线索进入较弱档。当前状态题会标出只发生在以往的活动；普通日期、时段未知可以保留。亲属与原籍、舍友与共同校园等联系可给出普通的可能候选。年题区分所问事件年份、该人的具体年龄或时距、一般人群年龄，并保留可支持的范围。根据常见年龄推算的单一年份仅作为较弱解释列出。引文能否实质支持读者填写的角色、机制及粒度仍需结合原文判断。

修订者读同一 Full 和普通 Full 原答 D0，可直接用更贴题的不同非空值替换原值。没有更强证据时保留 D0。撤回已有非空值复用旧程序，须有具体冲突、错人或时间冲突及公开引文。可将低把握猜测放进 possibilities，只对最终 answers 计分。

## 同材料比较与接口

同一冻结圈沿用八人、24 个字段和每人六组各两题的完整题表。四个一次性条件保持旧任务原句、问题与中性线程索引。普通复核准备者在 Full 阶段可读 D0。自由两阶段和 ClueLink 的准备者均独立于 D0，Home 不给题目、Full 给全材料与题目。三组均用一个 Home→Full 延续身份和另一个 fresh 修订身份，最终获得相同 D0、Full、问题、索引、笔记额度和修订机会。两个准备阶段原始笔记合计及最终交付的笔记分别限 18,000 个 Unicode 字符。画像仍为 GPT-6.1 Terra medium。实际使用由调度者记入回执。

以下命令从本目录执行。RUN 是新建的私有运行目录。SOURCE 是已封存同圈 Direct 的目录，导入命令可用于全部四种一次性条件，会核对全圈公开输入、固定题、该读者收到的每个文件、原始回答及身份回执。新圈可以用 prepare、seal 完成自己的 Direct。先分别生成匹配臂的 home、full，最后在已有 D0 时生成 final。seal 的最后一个参数使用真实初始身份。

```sh
python runner.py freeze RUN PUBLIC.json QUESTIONS.json
python runner.py import-direct RUN SOURCE p01 direct_full
python runner.py prepare RUN p01 cluelink home
python runner.py seal RUN p01 cluelink home HOME.json --agent PREPARER_ID
python runner.py prepare RUN p01 cluelink full
python runner.py seal RUN p01 cluelink full PANEL.json --agent PREPARER_ID
python runner.py prepare RUN p01 cluelink final
python runner.py seal RUN p01 cluelink final PATCH.json --agent REVISER_ID
```

ordinary、free 与 cluelink 共用阶段命名。Direct 条件使用 answer。最终文件、逐项补丁和回执兼容原评分程序。ClueLink 的 full/compiled.json 保留各候选及无效路径原因，full/preparation.json 是实际交给最终读者的去重引文表。

按事前编号小试并对全臂使用同一语义评分，记录相对普通 Full 的新增正确、损坏、额外高置信错误、不同非空值替换，以及相对策略 Direct、普通复核和自由两阶段的配对差。分别统计真正使用跨账号原引的改动和仅依赖一般年龄的猜测。已诊断开发例可检验程序是否呈交竞争候选；独立圈用另行封存的材料检验方法，门槛沿用既有登记。
