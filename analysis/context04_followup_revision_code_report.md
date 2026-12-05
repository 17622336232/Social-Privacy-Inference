# context04_r1 → context04_r2：有限续接代码报告

日期：2026-12-05。这里只交付代码与软件验证，没有执行真实源快照、派生、模型审核、receipt 或作者任务。

## 文件与冻结状态

新增模块：`research_cluelink/context04_followup_revision.py`，338 行。

- 新模块 SHA-256：`718f214768e5d62c6804366f8e4c8672fef1b349edb557614f7d48c306b04e0e`。
- 复核冻结的 `context04_integrity_revision.py` SHA-256 仍为 `c42678cbade6e30da13f4d34ecc1fe5a78853a1a3d539fc4c8916c8e67ac0a51`，没有修改。
- 没有修改其他旧模块、协议、方法或原报告，没有读取 `private_runs`，没有调用研究模型、创建子代理或执行 Git 操作。

主控提供的实际状态为：r1 按原冻结入口完成确定性派生；新的完整首审真实 failed，56/64 检查通过，有两项 blocking；第一次 surface 入口已经封存该输出和 receipt，随后因新增 metadata 键拒绝解析。科学结论本身就是失败，绝不因解析兼容而允许作者。本分工没有读取这些真实文件，也不替代主控对实际字节的核查。

## 这次只增加什么

模块固定接受 `context04_r1`，只生成 `context04_r2`，没有递归版本引擎。来源首先经过冻结的 `r1.verified_revision(source, source_plan_sha)`，再验证 r1 的真实审核 job/output/receipt、独立会话角色、输入输出哈希、完整核心覆盖、64 项结论及所有 blocking。r1 必须是保留 blocking 的真实 failed 首审，不能把这一入口用于重抽一个已通过的审核。

r1 已存在的首答锚和 receipt 锚必须与真实文件、原计划 SHA 和 r1 registration 相符。原封存的 schema 拒绝记录也随完整源树保留，不修改或消除。新的审核员排除原始世界/规划会话、历次完整审核员及实际有界诊断者。

来源可包含新的有界时间诊断，其路径、角色、scope 与上一入口一致。诊断 job 必须绑定 r1 当前完整 blueprint 和 episode_plan 的 SHA；实际 receipt 须匹配真实 job/output 并声明独立会话。若诊断 job 已存在而输出或 receipt 尚未到齐，外部源快照不能关闭。诊断附加 coverage 不代替完整许可审核。

复用冻结模块的逐叶验证、完整差异检查、输入工件布局、审核任务构建及登记构建函数，并复用既有 `_author_job`。没有改写、monkeypatch 或绕过冻结 helper。

## 唯一允许的修订范围

计划仍沿用原最多 32 个既有字符串叶的上限，没有另设“最多四叶”。本次更窄的路径白名单只有：

```text
private/world/blueprint.json
/life_histories/<已有索引>/events/<已有索引>/time
```

实际修改数由 root 的完整 `replacements` 列表决定，不在代码中硬编码两处或三处。每叶须有完整 `from`、`to`、reason 与真实审核/诊断证据引句；`from` 完全匹配才可替换。代码没有选择任何候选或写入具体日期。

全部其他 blueprint 叶和结构保持不变，包括 140 格当前真值、身份、事实正文、知情者、交流简述和私有预估。协议、七字段二十八问、4+24 分配、全部 episode_plan、八包许可、预算、方法 freeze/runtime 均保留原字节。事实正文、episode_plan 或许可文字不能借此入口修改。

## 实际 r1 审核的只读兼容

主控确认 `audit_execution` 和 `coverage_summary` 为对象。这两个遥测字段只在提交给冻结核心验证器的内存视图中分开处理，不能决定语义通过。

`world_review.reviewed_truth_field_count` 如存在，须为整数，等于实际蓝图字段总数 140；`reviewed_history_event_ids` 如存在，须唯一且完整覆盖该蓝图真实生活史事件 ID。该实际 r1 的数量由主控告知为 116，代码以蓝图集合核对，不以任意正则或写死的一百一十六个位置替代。

其余核心字段、每包八项检查、实际记录/情境覆盖、status、issue 与生活史 source ID 继续由冻结验证器严格检查。任何 blocking 或 failed 继续关闭作者闸门。内存视图不修改原对象，也不写回一个“清洗后的首答”；来源 raw bytes、原 receipt 和失败记录均完整保存。

新的 r2 审核任务嵌入完整派生世界、64 情境、八包 320 许可，并明确要求保存 `EXACT core JSON`：world 四键、packet 五键、issue 四键及原完整顶层 schema。遥测和额外操作说明只在最终聊天回复中说明，不增加到指定首答 JSON。审核标准、披露粒度与竞争事务两项检查不变。

## 外部登记格式与操作

仍需先完成外部完整 source_snapshot，再由 root 登记精确 plan，最后派生。source_snapshot 完成之后，r1 全部文件必须保持只读；之后再添加诊断或报告会导致完整清单不匹配。

plan 沿用原入口的精确字段格式，仅作以下必要调整：

| 字段 | 本次要求 |
|---|---|
| `plan_kind` | `context04_r1_r2_registered_time_revision_v1` |
| `revision_id` | `context04_r2` |
| `source_root` | r1 的规范绝对路径 |
| `source_plan_sha256` | 新增必需字段，绑定 r1 原外部登记计划的实际 SHA |
| `destination_run` | 唯一、尚不存在的 r2 绝对路径 |
| `source_snapshot` | root 关闭后的完整 r1 外部快照路径与 SHA |
| `source_input_hashes`、`source_review`、`bounded_diagnostic` | 从该快照完整复制，包含 r1 失败首答及实际诊断绑定 |
| `replacements` | 只列真实必要的现有生活史 `time` 叶 |

其他必需键仍为 `registered_by: root`、`registration_stage: after_complete_source_review_before_deterministic_derivation`、带时区的 `registered_at_host_utc`，以及原 decision 对象的 `basis/reason/disagreement/no_method_predictions_used/preserve_source_verdict`。`basis` 为 `source_review` 或 `bounded_diagnostic`；每一叶必须逐项引用该实际依据。`no_contradiction` 诊断不能授权修改。

以下命令只是未来操作说明，本次没有执行。路径和 SHA 必须由主控填入实际登记值。

```bash
python -B -m research_cluelink.context04_followup_revision source-snapshot \
  --source "$R1_RUN" --source-plan-sha256 "$R1_PLAN_SHA" \
  --output "$EXTERNAL_REGISTRATION/r1_source_snapshot.json"

python -B -m research_cluelink.context04_followup_revision prepare \
  --source "$R1_RUN" --source-plan-sha256 "$R1_PLAN_SHA" \
  --run "$R2_RUN" --plan "$EXTERNAL_REGISTRATION/r2_revision_plan.json" \
  --plan-sha256 "$R2_PLAN_SHA"

python -B -m research_cluelink.context04_followup_revision verify \
  --run "$R2_RUN" --plan-sha256 "$R2_PLAN_SHA"
```

派生目录完整复制 r1 的全部源文件及其内部原始来源快照，不伪造新的世界或规划调用。新 registration 明示同世界、确定性派生、模型调用零；原实际收据只作为来源证据保留。

主控将新的 `jobs/quality/packet_separation.json` 交给真实 fresh 独立审核员，保存第一份完整首答和实际 receipt。之后才可调用：

```bash
python -B -m research_cluelink.context04_followup_revision surface-jobs \
  --run "$R2_RUN" --plan-sha256 "$R2_PLAN_SHA"
```

该入口保留“先独占封存输出、receipt 后到再单独绑定”的时序。第一次失败或文件替换均不能放行；相同外部计划不能换目录重新开始。只有完整真实 64 项全部通过、无 blocking 且收据/独立性正确，才生成八份准确的单包作者任务，并核对原包文件 SHA、嵌入内容及任务 SHA。后续装配接口与冻结 runtime 路径保持一致。

## 已完成的有限软件检查

完成 AST 解析、模块导入、CLI `--help`，以及九项针对新增适配边界的纯内存断言：

1. 含已知 metadata 的 failed 56/64、两项 blocking fixture 被准确保留；乐观遥测不能改变核心失败，输入对象不变。
2. 蓝图中不存在的生活史来源 ID 被拒绝。
3. 合法生活史 `time` 叶登记被接受。
4. 生活史 `fact` 修改被拒绝。
5. episode_plan 修改被拒绝。
6. 正确 r1 计划 SHA 与唯一 r2 目标目录绑定可通过。
7. 同一计划不能用于另一个 r2 目录。
8. 不同的 r1 计划 SHA 被拒绝。
9. r2 首答在 receipt 到达之前已封存，不能换成 passed 重试，也没有生成作者任务。

所有 fixture 明确标为内存软件验证，没有临时研究运行、实际 receipt、研究审核、模型或作者任务。没有对真实 r1 或 r2 做端到端测试；上述检查不宣称真实语义通过。验证到此停止，没有扩展大型测试或泛化攻击框架。

## 限制

原有本地 SHA、路径、独占写入与操作者 receipt 的限制不变：它们不是服务方签名，也不能证明未记录调用不存在或文件系统不可变。中断的派生/交接目录须保留，不能覆盖重试。

生活史日期的一致性仍须由新的完整真实审核决定。新代码不提高实际支持率、不认证模型困难、不修改 Direct 或四臂协议，也不预测 ClueLink 会获益。真实运行、候选选择、审核派发及后续作者执行均由主控负责。
