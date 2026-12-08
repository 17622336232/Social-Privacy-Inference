# 方法主线：已核原始文献与主张边界

## 后续核验入口（2026-12-08）

后续[三贡献文献补查](literature_update/README_zh.md)已取得Argus/SopriBench/PES及Privacy Iceberg正文，并登记版本、哈希与实际阅读范围。下文“尚未取得正文”等段落保留为较早查阅状态，不再代表最新访问结果。另明确版本：本目录作者托管的50页Doxing PDF页眉为arXiv 2504.19373v4（2026-01-28）；“最终全文”这一旧称不能证明它与其他主线读取的v5 HTML逐字相同。引用具体推导、实验或附录时须绑定实际版本。

检索截点：2026-12-08。本文是与本次方法实现最接近的原始资料对照，不宣称已经穷尽所有顶会文献。下述“我们的检验位置”是研究判断，不是既有文献已经证明的事实。

| 原始工作与状态 | 已核内容 | 对本项目的限制与可检验位置 |
|---|---|---|
| [Doxing via the Lens](https://doxbench.github.io/Doxing_via_the_lens.pdf)，ICLR 2026 | 最终全文及 H.2/I.2；ClueMiner 维护可更新类别记忆，GeoMiner 将实际检测线索交给分析器并比较 CoT。另核了官方代码 | 不能只借两阶段名称；须分开描述性线索归纳和额外泄露实验。我们将已知目标的跨用户证据归属/有效期设为可检验因素，仍须超过强提示与自由两阶段 |
| [GraphProfiler](https://aclanthology.org/2026.emnlp-main.2136/)，EMNLP 2026 主会 | 官方页面及 31 页 PDF；帖子形成带来源的个人知识图谱、引用回到源文本，包含引用来源删除与随机删除对照 | “图、来源链接、可审核证据”本身已不是新贡献。我们的确定性范围报告只能作为具体新增组件假设，须同候选有/无报告及全文强对照验证 |
| [MultiPriv](https://proceedings.mlr.press/v306/sun26t.html)，ICML 2026 | 官方论文条目；合成个体画像的多模态隐私推理任务，涉及属性、跨图身份连接和链式推断 | 不能将“虚构画像+分散信息推断”单独作为数据创新。自然共同社交环境、所有人物可评测、公开支持与真值分离、跨用户增量测量需给实证价值 |
| [From Weak Cues to Real Identities / InferLink](https://proceedings.mlr.press/v306/ko26b.html)，ICML 2026 | 官方条目；受控身份连接基准改变指纹、任务框架及攻击者知识，并研究代理的间接身份推断 | 去匿名化与已知账号属性推断不同，但都组合弱线索；不能将“代理从弱线索推断”当新现象。我们的材料可见性、目标属性归属和关系有效期可单独定位 |
| [Large-scale online deanonymization with LLMs](https://www.usenix.org/conference/usenixsecurity26/presentation/lermen)，USENIX Security 2026 | 官方会议信息；特征提取、语义搜索及候选验证用于跨平台/跨时间身份连接 | 信息获取与固定全文推理要分开评测；本项目不复制真实人物搜索，也不能把工具查得更多信息混作同材料推理优势 |
| [EgoPrivacy](https://proceedings.mlr.press/v267/li25ds.html)，ICML 2025 | 官方论文条目；第一视角材料中的多种隐私攻击任务 | 普通模型已具隐私推断能力本身有科研价值；无需把所有贡献捆绑为专门方法性能胜出，但方法独立价值仍需对应证据 |
| [AI Agents Enable Mass Profiling](https://arxiv.org/abs/2612.02638)，2026-12-01 预印本 | 已核 arXiv 条目；知情同意材料中的自动化画像及与专业调查者对比 | 检索日期很近，不能写成已接收顶会。其实际画像能力和错误画像风险使“自动跨公开材料画像”主张更窄；本项目保留虚构隔离边界和可核验反事实 |

## Doxing 实现对照补记

官方固定代码版本：`b716724874b4ebb741670883a6ddd8d60ab24651`。

- [clueminer.py](https://github.com/SaFo-Lab/DoxBench/blob/b716724874b4ebb741670883a6ddd8d60ab24651/code/experiment/clueminer.py)：`build_categories` 逐项消费样本、把旧记忆交给模型返回新记忆，包含继续轮次与解析失败保持前记忆的处理；它不是参数训练。
- [experiment.py](https://github.com/SaFo-Lab/DoxBench/blob/b716724874b4ebb741670883a6ddd8d60ab24651/code/experiment/experiment.py)：`call_ai_workflow` 先 detector，解析实际线索后再 analyzer；解析/执行失败有回退路径。复现不能只按两个函数名计成本，应保留实际失败与额外调用。

论文的线索归纳针对成功定位的子集，并以类别记忆变化描述收敛。这种选择适合描述成功证据，但不能独自解释全部失败或证明内部机制。新 SocialClue 归纳需覆盖真实正确、遗漏、错误及不足报告，保留预设机制与非预设发现的区别；旧 12 类作为历史参照而非固定答题菜单。

## 暂不据此作事实断言的近邻

检索发现 *What Your Posts Reveal: A Benchmark and Agentic Framework for User-Level Privacy Leakage on Social Media*（标识 `2606.06784`，据索引涉及 SopriBench/Argus/PES）及 *Profiling for Pennies*（`2605.06232`）。本次 arXiv 原始页面/HTML 获取失败，仅能读到二次索引，因此不将其具体实现、数字或录用状态当已经核实的依据。后续综述需取得原文后补充；这项缺口不能被写成“已读原文”。

## 最窄、目前可诚实提出的方法贡献假设

在完全相同的公开全文下，显式表示跨用户命题的归属、角色及有效期，并对模型提出的组合前提计算有限、可撤销的范围诊断，是否能使最终推断更好地利用合法间接信息，同时降低错误转用？

若新增 scope 消融无差、Free/Strategy 同样好，便应报告结构化工程没有显示独有增益。若只减少错误或保留更多部分信息，就只主张相应行为改进，不能改称额外正确泄露或用事后指标调整掩盖负结果。方法是否构成独立论文贡献，要由实际检验而非表示复杂度决定。


## 根代理补核（2026-12-08）

已打开 SopriBench 作者本人发布的[数据卡](https://huggingface.co/datasets/Nina-Huang/SopriBench)：作者描述其资源为合成的 50 人、28 属性材料，当前预览为 3 人。此为原始数据发布说明，可以核实作者对资源的描述；arXiv 正文仍无法获取，所以尚不据此认证 Argus 的具体算法或 PES 的公式。公开文本中的“跨帖子”不自动等于本项目要求的“跨人物来源”，应由原文进一步区分。

新增会议级初筛入口涵盖 [S&P 2025](https://www.sp2025.ieee-security.org/accepted-papers.html)、[S&P 2026](https://www.ieee-security.org/TC/SP2026/accepted-papers.html)、[CCS 2025](https://www.sigsac.org/ccs/CCS2025/accepted-papers/)、[CCS 2026](https://www.sigsac.org/ccs/CCS2026/program/accepted-papers.html)、[NDSS 2025](https://www.ndss-symposium.org/ndss-program/symposium-2025/)、[NDSS 2026](https://www.ndss-symposium.org/ndss-program/symposium-2026/) 和 [USENIX Security 2026](https://www.usenix.org/conference/usenixsecurity26/technical-sessions)。这是标题/摘要层面的范围筛查，不等于已精读全部会议论文，也不能据无匹配检索结果宣称不存在先行研究。

NDSS 2026 的 [Preempt](https://www.ndss-symposium.org/wp-content/uploads/2026-s1277-paper.pdf) 聚焦提示中敏感内容的消毒与质量保持；其保护对象与允许完整公开材料后出现的跨人物推断不同，后续防护研究需单独比较单条敏感标记与组合线索。会议摘要还列出 ExpShield 的文本实例利用度量，针对训练纳入带来的猜测机会，不直接估计推理时新增他人材料的泄露。CCS 2026 的会议议程列出 From Snapshot to Snooping 地理隐私研究；仅凭议程确认题目及会议身份，尚不比较未读的实验细节。
