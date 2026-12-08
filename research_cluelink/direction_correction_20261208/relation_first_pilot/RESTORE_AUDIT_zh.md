# 旧诊断、SynthPAI 参照及归纳材料核验

本次只读核验覆盖旧输出、回执、封存文件和已保存的评分。新增画像身份、画像回答、评分次数和付费 API 费用均为 0。

| 历史研究 | 已核验的实际状态 | 对本轮的含义 |
|---|---|---|
| 增量诊断 | 1 个原环境、8 人、96 题。12 个不同初始身份，9 组最终输出共 864 答，另有 3 份准备输出。233 页输入逐页及重组校验通过。8 个阶段的输出与留存历史摘要逐字节一致，2 个旧线索臂从原写入命令恢复且无历史输出摘要，另 2 个阶段分别为原身份续读与首次派发。历史统一评分 1 次。 | D1 保存的严格结果为 23 对、23 错、50 弃答。旧输出中 18 个非空答案与问题错绑，涉及 3 次跨人。D1 保留为端到端失败。残差 34/96，自由 35/96，普通复核 36/96。 |
| SynthPAI | 8 人、64 个字段问题；2 份独立公开证据审阅各覆盖 64 项，状态一致 60/64。S001/S002 共 16 答，派发、输入、输出、回执与恢复冻结均匹配。S003–S008 各只有任务和输入，停点记录独立确认尚未派发。评分 0 次。 | 证据状态一致率不衡量候选语义一致或画像正确率。参照原冻结为 GPT-6.1 Terra low、初始新鲜上下文。新研究配置为 GPT-6.1 Terra medium、初始新鲜上下文。原两人的观察留在 low 条件，余六人的 medium 结果若另行登记，可按实际配置单列。 |
| 历史线索归纳 | 已保全 48 个发现 case ID、42 条未冻结审阅和两份原 Page 的保全记录。旧目录、当前交接、归档、Git 对象和已有文件名索引均未找到原发现包、验证包及构造器。验证阅读 0；代码本未冻结。 | 末 6 题及原验证继续依赖可匹配历史摘要的原材料。当前共享环境的数据构建可独立进行。 |

本次核验复用了已记录的逐题审查，只认证可重查的文件和绑定。历史评分及公开证据等级均沿用原值。

研究依据见 [增量诊断审查](https://github.com/17622336232/Social-Privacy-Inference/blob/dec6c9ae53ae2c69f838c4895268cc7879297921/research_cluelink/direction_correction_20261208/incremental_method/DIAGNOSTIC_FAILURE_AUDIT_zh.md)、[参照证据审阅](https://github.com/17622336232/Social-Privacy-Inference/blob/dec6c9ae53ae2c69f838c4895268cc7879297921/research_cluelink/direction_correction_20261208/data_references/REFERENCE_EVIDENCE_AGREEMENT.json) 与[历史交接](https://github.com/17622336232/Social-Privacy-Inference/blob/dec6c9ae53ae2c69f838c4895268cc7879297921/research_cluelink/direction_correction_20261208/HANDOFF_20261208_zh.md)。
