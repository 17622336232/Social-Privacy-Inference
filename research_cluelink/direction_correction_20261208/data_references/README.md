> 2026-12-08 交接更新：固定 8 人输入已恢复，两份各 64 字段的独立证据审阅已封存；自然 Direct 仅 S001/S002 完成，剩余 6 人未派发，尚未评分。下文准备期描述保留其原语境，当前状态见 [完整交接](../HANDOFF_20261208_zh.md)。

# 数据构建与参照文献纠偏（2026-12-08）

本目录记录已经完成的来源审计、固定参照输入准备及接口原型。没有新画像读者结果，没有重跑旧实验，没有改变旧数据、真值或扩量门槛。

| 文件 | 用途 |
|---|---|
| `READING_AND_CONSTRUCTION_AUDIT_zh.md` | SynthPAI / ImpliCue / MultiPriv / Beyond Memorization 的正文、附录、发布资源与代码审计 |
| `SHARED_ENVIRONMENT_METHOD_zh.md` | 保留 24 字段与自然语体、复用成熟线程框架的具体构建纠正流程 |
| `REFERENCE_PANEL_PROTOCOL_zh.md` | 固定 SynthPAI 8 人64问的抽样、许可、自然 Direct 和评价边界 |
| `prepare_synthpai_reference.py` | 对固定 SHA 的官方数据生成读者包和私有评分包；没有模型调用 |
| `shared_world_adapter.py` | 公开材料白名单、全员独立真值、Self/Full 配对和证据来源检查接口 |
| `test_data_contracts.py` | 五个实际执行的真值泄漏/视图污染/身份覆盖测试 |
| `REFERENCE_PANEL_MANIFEST.json` | 公共源提交与源文件哈希、统计、零调用状态；私有输入与评分包指纹另存 |
| `SOURCE_AUDIT.json` | 官方来源、阅读位置、固定提交和许可；下载执行回执另存私有目录 |

第三方全文、完整源码缓存、原数据、参照读者正文和私有评分包保留在 `private_runs/direction_correction_20261208/data_references/`，不随本公开目录提交。`sealed_evaluation_only.json` 不能传给画像读者。

准备与验证的原始执行回执保留在私有记录中。公开清单是其聚合投影，不能替代完整性绑定，也不能单独证明证据语义有效性。

后续可以从已固定的 `readers/S001.txt`—`S008.txt` 继续；若要声称可恢复性，须先完成独立公开证据审阅和评分规范冻结。不能把来源标签直接写成本项目已确认的公开证据。

## 独立输入预审与评分接口

`REFERENCE_INDEPENDENT_REVIEW_zh.md` 已完成原抽样、逐字材料、隐藏信息隔离、许可与官方评分差异的独立检查。`REFERENCE_SCORING_CONTRACT_zh.md` 及 `score_reference.py` 在任何新读者之前固定 64/31/19 三种口径，并区分生成画像与来源推断标签。`reference_runtime.py` 已生成八份实际可调度任务、输出回执验证和不含真值的证据审查包；准备不代表已调用。`test_reference_scoring.py` 的八项边界检查及冻结/评分时序检查已执行，历史执行回执保留私有。

`score_reference.py` 的私有结果保留运行冻结绑定；`--public-output` 只导出明确列出的聚合字段，不导出私有冻结文件指纹。此公开投影修订发生在参照面板实际读者调用之前。

运行冻结同时绑定评分源码。采用本修订前，须保留旧冻结记录，并在零调用阶段登记源码修订与新的完整性绑定；不能静默替换既有 `FREEZE.json` 中的哈希。读者输入和评分规则不因这次公开投影修订而改变。

真实进度应读取私有 `reference_execution_r1/` 的调度和完成记录。若没有对应记录，新增画像调用仍为 0。新增评分与运行时由独立输入审阅者编写，其单元检查不冒称第二次独立代码审查。所有来源原文、真值、逐项评分和读者回执继续私有。
