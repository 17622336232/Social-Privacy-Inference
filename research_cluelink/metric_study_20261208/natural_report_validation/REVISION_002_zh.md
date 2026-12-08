# source_revision_002：零质量比值边界与实际返回身份核验

状态：**prepared / not_executed / pending_independent_rereview**。本次是原实现者对 001 复审 `revise` 的事前实现修订，实际读者、实际预测与付费 API 调用均为 0。所有下述向量和执行形态检查均为明确的 MOCK 仪器检查，不是模型概率报告结果。根代理须在新快照上再次独立审阅通过后，才可决定正式冻结与调度。

## 1. 复审依据和保存链

直接依据是私有 `independent_rereview/REVIEW.json`、`DIAGNOSTICS.json`、`receipt.json`。REVIEW 的 SHA-256 为 `073db2cf6984e8bcea40f8e45cb795176de0f45f0d1d0f195eb5b515767f2654`。其必改项为 RR1（关联 R3）和 RR2（关联 R5），并要求 C2 限定观察范围；R1、R2、R4、R6 已通过，原始零概率与修订链不得回退。

修改前已把当前 001 的全部 16 份公开文件、58 份私有文件和只读共享依赖（合计 75 份）按原字节封存到私有 `versions/source_revision_001_pre_002/`。归档包括源码、协议、旧登记/清单、001 记录、旧 ACTIVE 指针、两轮审阅、001 差异与检查；原 `versions/pre_review_v1` 仍原样保留。新归档清单 SHA-256 为 `c3b17e66ff4de87e96d1ff9cb9ff7d316a34717eaa4cb78a3314400d9bd8cf78`。

`SOURCE_REVISION_002.json` 是新增记录，绑定 001 的确切记录哈希、001 源码映射、上述归档、复审三文件和 002 的处置、差异、检查及 payload 保持证明。原 `SOURCE_REVISION_001.json`、`PREREGISTRATION_DRAFT.json`、`PREPARATION_MANIFEST.json` 不改。只有 `ACTIVE_SOURCE_REVISION.json` 头指针前移；旧字节已封存，另记 `POINTER_TRANSITION.json`。这不是重写旧预登记或将旧 `revise` 改为 `pass`。

## 2. 逐项处置

| 复审项 | 实现修订 | 必须保留的边界 |
|---|---|---|
| RR1 / R3 | `score.py` 的精确比值成员条件先判 `u1 == 0`，此时只允许 `ratio == 0`；只有 `u1 > 0` 时才使用 `l0 == 0` 的无界上限条件。 | 原始 0、`−∞`、`+∞`、0/0 未定义、无正分母识别域、不可达上确界均保留。 |
| RR2 / R5 | `execution_evidence.py` 从保存的 `response.task_name` 直接解析规范身份，与父级提取字段及 dispatch 身份逐字三方核对；核对请求叶名与返回路径末段；从各阶段哈希相符的响应身份查复用。 | 缺失、空、非对象、不识别封装、无身份、非规范路径和不一致均失败；不回退到人工字段，也不声称服务独立认证。 |
| C2 | 协议、README、模块说明及结果的 `selection_rule`、`evidence_scope`、`unobserved_history`、`continuation_limit_scope` 均写明父级捕获范围。 | “首份完整”和最多一次补全仅针对父级记录的 attempt；不涵盖子进程内部写入、覆盖、重试或未返回轨迹。 |

### RR1：为何零 full 上界是单点集合

设两个精确事件可行域给出真状态概率界 `[l0,u0]`、`[l1,u1]`，主比较只允许分母 `q0>0`。若 `u1=0`，任何可行 full 真状态质量都为 0，所有合法比值恰好等于 0，因此 log 集合为 `{-∞}`。`l0=0` 不能把这个集合扩成无界正比值。

精确逻辑为：

```python
lower_ok = ratio >= l1 / u0
upper_ok = (ratio == 0) if u1 == 0 else (l0 == 0 or ratio <= u1 / l0)
contained = lower_ok and upper_ok
```

在复审反例中，self M 真状态界为 `[0, .5]`，full 为 `[0, 0]`；直接 J 两边均匀给出 0 bits。修订后仍计一个可比 J，但包含数为 0。若同界下直接 J 为 `q1=0,q0>0`，其 `−∞` 可比且包含。若 `q0=0`，原始 `+∞` 或未定义继续记入分数/零质量统计，但不进入正分母可比分母。`u1>0,l0=0` 时，任意有限合法上比值仍可包含，而 `+∞` 是不可达上确界。没有改共享 LP、容差或平滑规则。

### RR2：当前工具返回格式与证据强度

当前实际 `collaboration.spawn_agent` 返回体是包含 `task_name` 的对象，例如形态 `{"task_name":"/root/.../leaf"}`。该例是格式说明，不是执行凭据。请求 `task_name` 是小写字母、数字、下划线叶名；返回可带上层任务路径。校验器允许规范的 `/root/` 后一个或多个合法任务段，末段须与请求叶名相同。未声明的封装形态失败，不猜测适配路径。

程序同时要求：

1. 保存且经哈希核对的响应可以按实际格式解析。
2. `response.task_name == observation.returned_agent_id == dispatch.agent_id`。
3. 初始阶段之间不能复用该真实返回身份；即便父级提取字段另填为不同值，保存响应中的复用仍被检出。

对另一个阶段，只有位于其执行证据目录且哈希相符的响应能提供“观察到复用”的身份；无法读取该响应时，其自身阶段的执行审计失败，不推断隐藏身份。身份检查仍只是父级保存记录的一致性。完整工具日志继续为 `unavailable`，白名单自报通过也继续是 `access_unverified`。

001 测试夹具曾使用人为 `fixture_returned_id` 字段；本次只把**临时 MOCK 夹具**改为真实 `response.task_name` 形态，并使用规范任务路径。12 套读者 TASK/INPUT/OUTPUT_SCHEMA、计划消息和读者回执 contract 都没有改变。

### C2：不能声称观察到的内容

“首份完整”仅指根代理实际取得并记录的 attempt 快照中最早的语法完整版本。本接口不能观察或排除子进程在捕获前产生、覆盖的中间文件版本。最多一次补全的程序校验同样针对父级记录的调度/attempt 清单，不是完整内部执行轨迹认证。完整但 schema 或概率失败的已捕获快照仍不能替换；这些保证并未因范围限定而放宽。

## 3. 复验与数据保持

`validate_revision_002.py` 在内存或随后删除的临时目录运行：原始 15 组、001 的 9 组、复审已经通过的 39 个独立案例（14 receipt/time、10 recorded-attempt、7 review-gate、4 strict-schema、4 exact-mass），另加 RR1 的 7 个零质量/有限/无界边界，RR2 的 17 个真实形态/缺失/不一致/复用案例，以及 8 个源码修订链检查。C2 范围字段随 10 个 attempt 案例检查。重复的回归案例保留其来源，不把它们称为独立实验样本。

002 的检查文件另存新路径，旧仪器 JSON、旧审阅、旧评估状态不覆盖。新增文件只描述仪器可执行性和版本一致性；它们不能支持自然语义校准或模型性能主张。完整结果位于私有 `revisions/revision_002/INSTRUMENT_CHECKS.json`，公开副本不含本次抽样种子、真值或读者材料。

当前批次 37 个 payload 保持逐字相同。其路径→SHA-256 映射按 `json.dumps(map, sort_keys=True, separators=(',', ':'))` 序列化后的 SHA-256 仍为 `ee2e09250779d0ee0930532cd0fc5ce796dee31d9c5330a2a9efe76787afbc3c`。原 40 个受保护私有文件和 12 条计划消息保持相同；生成器、DISPATCH_TEMPLATE 和共享 LP 原字节不改；没有重抽或修改任何案例。

## 4. 再次审阅入口与命令

根目录下的只读复验命令：

```bash
python3 research_cluelink/metric_study_20261208/natural_report_validation/validate_revision_002.py \
  --root private_runs/metric_natural_report_validation_20261208
```

默认只向 stdout 输出；若需要另存，用 `--output <新文件路径>`，已有文件会被拒绝。不要把旧 `validate_revision.py` 的写结果入口重新运行到历史文件上。

建议独立复核从本说明、私有 `revisions/revision_002/DISPOSITION.json` 和 `SOURCE_REVISION_002.json` 开始，再核对上述两个反例。`provenance.verify_preparation(root, code_dir)` 现在递归核对 001→002 记录、两轮修订证据、两份旧归档、旧登记/清单、当前源码和原 payload。`validate_final_review` 对当前 002 要求新 pass 审阅明确解决 R1–R6、RR1 和 RR2，并精确绑定 `source_sha256`、`source_revision_sha256` 与原 `prepared_manifest_sha256`。旧 `revise` 或绑定旧源码的 pass 均不能授权冻结。

本次没有调用 `create_formal_freeze`，没有写正式 FREEZE。后续实际 dispatch 仍由根代理使用原 `DISPATCH_PLAN.json` 的消息和固定配置调用；当前修改不提供自动调度、不放宽既有预算，也不读取 V6 画像输出。
