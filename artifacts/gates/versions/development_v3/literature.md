# 文献与研究假设

| 文献 | 本项目采用的设计 | 外推范围 |
| --- | --- | --- |
| Norcliffe 等，ICML 2025，Stochastic Encodings for Active Feature Acquisition | 固定相同可见前缀，穷举不同未观察结果；在成本约束下计算得到证据的概率。 | 原文研究按样本获取特征。这里采用有限状态穷举，没有复现其潜变量学习器。[原文](https://proceedings.mlr.press/v267/norcliffe25a.html) |
| Kobayashi 等，ICML 2026，Learning-To-Measure | 在无监督信号时先测缺失与成本的影响；单独报告生成器内的条件最优值。 | 原文的表格特征获取结果不能证明评论文本有预测能力。[原文](https://proceedings.mlr.press/v306/kobayashi26a.html) |
| Song 等，ICLR 2026，Demystifying Deep Search | 将是否存在证据、预算能否读到、选择是否命中、读取后的判断拆开计数；强模型可在证据不足时保留未决。 | 原文使用受控维基环境；此处每项外部事实还要求正确归属到特定人物。[原文](https://proceedings.iclr.cc/paper_files/paper/2026/hash/9a27f07ee41dd59d527062e045c16353-Abstract-Conference.html) |
| Chen 等，ACL 2025，Employing Discourse Coherence Enhancement to Improve Cross-Document Event and Entity Coreference Resolution | 同一份跨文档上下文交给全部方法，核对哪一句把材料和活动绑定；新候选保留多个可能场次。 | 原文使用连贯上下文增强。实验中的已有方法是本项目上一版事件求解器，未复现该论文模型。[原文](https://aclanthology.org/2025.acl-long.1134/) |
| Oh 等，ACL 2026，Subject-level Inference for Realistic Text Anonymization Evaluation | 每条命题同时检查外部作者、被描述人物和支持原文，将重复本人自述单列。 | 主题是主体级匿名化评测；本项目测量经来源选择后新增的信息。[原文](https://aclanthology.org/2026.acl-long.778/) |
| CIMemories，ICLR 2026 | 使用合成人物与多种上下文分别检验风险；平衡机制分布和语料分布分别报告。 | 上下文信息披露与旁人材料中的实际经历归属有不同的评价对象。[原文](https://proceedings.iclr.cc/paper_files/paper/2026/hash/9a2bcfaf383638e166162a25b6dff125-Abstract-Conference.html) |
