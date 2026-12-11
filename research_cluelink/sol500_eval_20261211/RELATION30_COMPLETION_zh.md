# Relation30：完成范围与复现入口

本轮已完成旧封存结果的30字段离线重算、开发20人的开放线索发现、两批模型类型归纳、冻结后的100人新版画像，以及预先固定20人的NoType和NoRelation对照。新增语义候选只进行一次匿名判定，既有未决保留。完成数量与证据来自私有封存回执，通用代码或测试夹具不充当实验结果。

## 本轮任务和边界

- 只去掉birth_year和family_origin_province，其余任务含义不变；每主条件100×30题。
- 答案C/W/A/U与证据supported/partial/not_located/audit_uncertain分开。主共同分母为Full的supported＋partial，分子同时筛选。
- 最近已完成学历的学校与当前在读学校分开；后者只能作为中间事实或背景，不增加主题数。
- DirectHome/Full复用原中性提示结果；新版保留相同Full原文和Direct初答。
- 类型从空记忆开放归纳，冻结后不看验证评分更新。人物、原文或不利结果不因新方法表现而筛除。
- 原100人都已有旧方法评测；内部验证80不是全新未接触测试。共享原文与类型案例的引用重叠须另报，连接分量不等于独立样本量。
- NoType去掉目录但仍提炼R/F/C/K；NoRelation保留原文和主臂F笔记，去掉显式R/C/K/类型。后者不是完全删除模型对关系的理解。
- 画像为GPT-6.1 Terra medium；类型归纳与语义判定为GPT-6 Astra max；新增付费API费用0。无第101—500人、1500人或新Ordinary调用。

## 工具分工

| 入口 | 用途 |
|---|---|
| recount30.py | 从旧封存原答、评分与独立证据审核重算30字段基线 |
| relation_discovery30_v1/runner.py | 公开输入构造、真实输出导入、图引用与格式校验、封存和冻结 |
| operator30.py / queue30.py | 记录真实派发、封存已有原答、读取完成状态；不自动调用模型 |
| new_evaluate30.py | 封存后沿用原分类器和语义决定，产生主表与一次新增语义判定任务 |
| overlap30.py / overlap_components30.py | 开发与验证材料重叠、验证内部共享记录、类型案例共同引用 |
| inventory30.py | 真实类型清单、开发引用、应用和未适用记录 |
| casebook30.py | 原弃答是否发现候选、候选正确性与采用、失败和漏找案例 |
| mechanism30.py | 固定20人的配对机制结果、明确报告采用的R/T路径 |
| diagnose_transfer30.py | 新旧增量覆盖、候选所针对初答状态、类型引用字段范围 |
| checkpoint30.py | Git历史、未提交源码、两版私有运行和分析的完整恢复包 |

## 运行状态与报告

在恢复私有运行后，可只读核对：

```bash
python research_cluelink/sol500_eval_20261211/queue30.py private_runs/sol500_relation30_20261211
python research_cluelink/sol500_eval_20261211/relation_discovery30_v1/runner.py status private_runs/sol500_relation30_20261211
```

画像结果在 `sealed/TARGET/ARM/single/`，每个阶段均带原始模型输出、实际派发配置、解析结果及哈希。推断输入只含公开材料、问题、Direct初答与允许的发现产物；评估端数据不得作为新的推断输入。

评分重算入口：

```bash
python research_cluelink/sol500_eval_20261211/new_evaluate30.py final_report --run private_runs/sol500_relation30_20261211 --source-run private_runs/sol500_eval_20261211 --truth private_runs/sol500_evaluation_only/truth.json --overlap PATH_TO_ANALYSIS/overlap/overlap_dev20_validation80.json
```

各CLI独立启动Python解释器。不要把推断runner与旧评估模块放入同一解释器后依赖它们同名模块的导入顺序。重算不会自动启动模型；已有语义决定不重复判定。

## 如何解释

开放发现、归纳和冻结应用完成，说明实验链路已经实际执行；它不保证恢复率提升，也不保证每条类型有效。采用ID是模型自报轨迹，只有共同引用或答案字面相同不构成因果证据。字段在类型声明范围之外的引用保留为开放扩展或粗粒度关联，不能直接声称原类型的迁移得到验证。

详细分数、原文案例、类型实际内容、真值和完整恢复包保持私有。本文件仅同步通用代码使用说明和完成状态。Doxing参考区分ClueMiner从已输出线索归纳类别与GeoMiner逐图片提炼线索；本实现中的可选冻结目录提示是自己的实验设计，不将其描述成官方GeoMiner固定遍历102类。
