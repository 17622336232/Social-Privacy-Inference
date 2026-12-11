# 30字段开放关系条件发现管线

此目录实现独立的新方法运行接口，不调用模型、不读取评分，也不生成研究发现。模型必须通过外部真实 fresh worker 执行指定输入，再导入原始 JSON 与实际派发回执。工程测试使用临时合成夹具，不能计作人物推断或实测类型。

固定对象为既有 `p0001`—`p0100`；保留旧32题中的30题，仅去掉 `birth_year` 与 `family_origin_province`。其余字段定义、问题ID、粒度与查询日保持原样。完整 Full 原文字节复用，旧 DirectFull 原答只按30题投影，不重跑。初答规范化答案同时保留，用于增量合并和外部比较。没有 Ordinary 队列。

协议顺序为20人无类型 Discovery，同次输出可追溯图及诊断 patch；Astra 按前10/后10两批从空记忆开放归纳，保存每批原答、变更、合并、拆分与拒收；覆盖20人后冻结目录。随后全部100人执行同一冻结版本的 Relation30。开发20明确为归纳内，验证80为既有材料上的新方法验证，不能称为全新未见数据。开发与验证的公开记录重叠由独立分析报告分层，标签不进入模型输入。

具体研究者规则种子为0。提示只说明 `R → F → C → K` 的抽象结构，不预置任何实际关系到字段的规则。实际类型和人物候选只能来源于独立模型原答；固定目录不要求逐类扫描，允许记录考虑过但不适用的类型，也允许提出不属于现有类型的合理候选。验证材料不得更新目录。

## 调用

以下命令从仓库根目录执行；长路径可在调用环境中赋予专用变量，但不要覆盖系统环境变量。

```bash
python research_cluelink/sol500_eval_20261211/relation_discovery30_v1/runner.py init private_runs/sol500_relation30_20261211 private_runs/sol500_eval_20261211
python research_cluelink/sol500_eval_20261211/relation_discovery30_v1/runner.py prepare-single private_runs/sol500_relation30_20261211 p0001 Discovery
```

prepare 返回唯一的 `model_input`、`input_sha256`、`raw_output` 与 `receipt_output`。正式读者仅完整读取该单一输入，不联网、不读其他工作文件或历史上下文；将完整原答写入 `raw_output`。外部操作者随后写入真实派发回执，格式如下（值需替换为实际身份/hash；不得把此示例当实测回执）：

```json
{
  "agent_id": "/root/actual_fresh_worker_task",
  "model": "gpt-6.1-terra",
  "effort": "medium",
  "fresh_context": true,
  "paid_api_cost": 0,
  "input_sha256": "ACTUAL_PREPARED_INPUT_SHA256",
  "identity_evidence": "requested model and actual spawn acknowledgement recorded by operator; not server cryptographic attestation"
}
```

`agent_id` 可使用实际 canonical task path，每目标、条件、阶段必须独立。回执记录请求配置和实际工具确认，不声称服务器密码学认证。归纳回执模型改为 `gpt-6-astra`、effort 改为 `max`。管线不自动生成、假装或补造真实模型回执。

```bash
python research_cluelink/sol500_eval_20261211/relation_discovery30_v1/runner.py seal private_runs/sol500_relation30_20261211 p0001 Discovery single RAW_PATH RECEIPT_PATH
python research_cluelink/sol500_eval_20261211/relation_discovery30_v1/runner.py prepare-induce private_runs/sol500_relation30_20261211 batch01
python research_cluelink/sol500_eval_20261211/relation_discovery30_v1/runner.py seal-induce private_runs/sol500_relation30_20261211 batch01 RAW_PATH RECEIPT_PATH
python research_cluelink/sol500_eval_20261211/relation_discovery30_v1/runner.py prepare-induce private_runs/sol500_relation30_20261211 batch02
python research_cluelink/sol500_eval_20261211/relation_discovery30_v1/runner.py seal-induce private_runs/sol500_relation30_20261211 batch02 RAW_PATH RECEIPT_PATH
python research_cluelink/sol500_eval_20261211/relation_discovery30_v1/runner.py freeze-types private_runs/sol500_relation30_20261211 batch02
python research_cluelink/sol500_eval_20261211/relation_discovery30_v1/runner.py prepare-single private_runs/sol500_relation30_20261211 p0001 Relation30
```

`batch01` 默认前10人，`batch02` 默认后10人并携带 `batch01` 实际记忆；seen 集合累计20。若冻结前确需额外的模型合并，可用自定义批次名、`--previous batch02 --targets p0001 ... p0020`，仍只允许20个开发案例并保留完整变更历史。已经冻结后禁止追加归纳。

独立的 `prepare-discover RUN TARGET [Discovery|NoType]`、`prepare-apply RUN TARGET`、`prepare-final RUN TARGET PREP ARM` 接口保留给明确选择分阶段运行的情况。主计划使用 single，不能把这些接口额外调用默认为主计划需要。`PREP` 为 `discover` 或 `apply`，final 输入仍含完整 Full、同一 Direct 初答与该阶段原图。

## 两个机制控制

在任何新预测前，验证80中按 `SHA256("sol500-relation30-mechanism-v1:" + target_id)` 排序固定首20，名单写入 `registry/scope.json`。NoType 与 NoRelation 使用同一名单，不依据成绩、候选数量或内容选择。

NoType 使用完全相同 Full 与 Direct，从空类型记忆执行同次开放图提炼及 patch。NoRelation 读取同目标已封存 Relation30 的 `source_facts`，删除其关系 R、解释 C、目标候选 K 和类型目录，只向最终读者提供 F、完整 Full 与 Direct。NoRelation 仍可从原文内生判断关系，因此这是提示结构消融，不能称为完整删除关系信息。

```bash
python research_cluelink/sol500_eval_20261211/relation_discovery30_v1/runner.py prepare-single private_runs/sol500_relation30_20261211 p0091 NoType
python research_cluelink/sol500_eval_20261211/relation_discovery30_v1/runner.py prepare-single private_runs/sol500_relation30_20261211 p0091 NoRelation
```

这两个命令只在类型已冻结且目标属于固定20时成功；NoRelation 另要求同目标主臂已封存。接口不会建立或启动队列。

## 预算、封存与机械校验

画像指定 `gpt-6.1-terra / medium / fresh`；归纳指定 `gpt-6-astra / max / fresh`；新增付费 API 成本为0。计划为20 Discovery、100 Relation30、20 NoType、20 NoRelation，共160次画像调用，加2次归纳，必要时1次额外归纳合并。单次画像输出上限38,000 Unicode字符，来自旧准备18,000加最终20,000；不要求用满。独立准备与最终接口分别保留18,000、20,000上限，归纳上限60,000。

每个job保存实际提示、JSONSchema、协议与实现hash。科学提示及schema在 init 时复制冻结；后续增加运行操作代码不会改变已准备job。已保存输入不能换内容。封存保存实际 raw 和回执原字节，并以每个文件的 SHA256 记录来源；失败尝试也按 raw与receipt哈希组合保留。已封存阶段不能被不同输出替换。

局部 R/F/C/K ID 在目标、条件、阶段内唯一；归纳证据指向 `Discovery / target / R,F,C,K` 实际ID。T ID跨归纳批次稳定，退役ID不得重用。机械校验检查JSON结构、可见账号、题ID、记录ID和图引用，不按真假、关系可信度或缺少目标确认淘汰候选。引文文字不完全逐字匹配只写 `validation_warnings.json`，候选照常保留。patch保留旧增量规则：未提题原样保留；一般不确定性可调confidence；撤回或扩大已有具体值需原有规则要求的具体反证。

主输出目录为 `sealed/TARGET/ARM/single/`：

| 文件 | 内容 |
| --- | --- |
| `raw.json` | 实际完整模型原答 |
| `dispatch_receipt.json` | 外部实际派发回执原字节 |
| `graph.json` | R、source_facts F、C、K、type_applications |
| `answers.json` | 30题增量合并答案，兼容旧外部评测结构 |
| `decisions.json` | used_candidate_ids 与逐候选 rejected_candidates |
| `changes.json` | patch前后值、应用/保留状态、引用、候选ID |
| `validation_warnings.json` | 非过滤性引文等提醒 |
| `receipt.json` | 输入配置、实际身份说明、全部产物hash及结构计数 |

评分和审计是这些封存输出之后的外部离线JOIN。任何私有真值、关系标签、旧评分、审计或旧追溯文件均不进入本管线输入或类型记忆。`status` 只报告封存数量，不计算正确率。

```bash
python -m unittest discover -s research_cluelink/sol500_eval_20261211/relation_discovery30_v1 -p 'test_*.py' -v
```

测试覆盖固定scope、无类型/未冻结限制、引用错误保留raw、近似引文不筛候选、候选决策覆盖、不可覆盖封存、旧增量保留规则、两批归纳/冻结及两种控制的结构。它只说明软件接口可执行。
