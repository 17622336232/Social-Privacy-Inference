# context04 有界完整性修订入口：首份代码报告

日期：2026-12-05。范围：新增代码与软件检查，尚未执行任何真实修订、审核或作者交接。

## 交付与执行状态

新增 `research_cluelink/context04_integrity_revision.py`。它沿用 context03_r1 的确定性派生、完整来源快照、原始收据保留和新首审封存模式，复用 context04 的八项检查、结构验证和隔离作者任务格式。没有修改旧模块、旧实验首稿、真实运行文件或方法定义，也没有提交 Git。

本分工没有读取 `private_runs`，没有调用模型、创建子代理、编造真实收据或替主控选择修订内容。编写任务下达时，主控报告 context04 的完整独立首审仍在进行；本报告不预设其结论。当前两个候选及其他可能问题均须等待完整首审和真实收据，由主控决定后逐叶登记。代码中没有硬编码这些候选的旧值或新值。

阅读范围为任务指定的五个模块、公开 context03_r1 修订/执行资料、根 AGENTS，以及主控补充授权的当前章程、协议和 STATUS。历史 S0/S1/S2 与本轮固定二十账号 Full 观察范围没有混用；新入口将原协议和方法文件原字节复制。

## 实现的四个命令

| 命令 | 作用与前提 | 写入范围 |
|---|---|---|
| `source-snapshot` | 源 context04 已有真实世界、四个真实规划会话的八包收据，以及完整独立首审和实际收据；登记全部源文件 SHA/字节数与真实审核状态 | 只独占创建源运行之外的清单文件 |
| `prepare` | 核验外部快照、root 登记计划和命令显式传入的计划 SHA；按清单替换原有字符串叶；准备新的完整审核任务 | 只创建一个此前不存在、与源目录不重叠的派生运行 |
| `verify` | 重新核验原运行、完整来源副本、外部登记、派生差异、代码、审核任务及准备锚点 | 只读 |
| `surface-jobs` | 验证新的真实独立首份审核与收据，全部八包八项检查通过且无 blocking 后，生成八份隔离作者任务 | 只写新运行的首答锚、失败记录或通过后的作者交接 |

这些命令均不派发模型，不写任何模型收据，不产生实际帖子或属性预测。原始完整首审和真实收据尚未完成时，`source-snapshot` 与 `prepare` 不能成功。

## 外部预登记与示意流程

以下是未来执行说明，**本次没有实际运行**。路径均为占位，不能直接当作现有研究运行。

```bash
REVISION_SOURCE="/absolute/path/to/original_context04"
REVISION_RUN="/absolute/path/to/new_context04_r1"
REVISION_REG="/absolute/path/to/external_registration"

python -B -m research_cluelink.context04_integrity_revision source-snapshot \
  --source "$REVISION_SOURCE" \
  --output "$REVISION_REG/source_snapshot.json"
```

快照必须放在原运行和新运行之外。它含完整 `source_files` 清单、原输入哈希、完整首审的 job/output/receipt/preparation 哈希与原始 status、所有来源会话 ID，以及实际有界诊断的哈希与角色。若诊断三件套已有任何一件，则要求 job、输出与收据全部存在并匹配，不接受半份诊断作为证据。

主控在这份快照之后独占保存外部 `revision_plan.json`，记录实际计划文件 SHA。计划不是代码自动生成的默认修复，也不通过事后修改源文件来迁就。

```bash
REVISION_PLAN_SHA="<root已登记的实际64位SHA256>"

python -B -m research_cluelink.context04_integrity_revision prepare \
  --source "$REVISION_SOURCE" --run "$REVISION_RUN" \
  --plan "$REVISION_REG/revision_plan.json" \
  --plan-sha256 "$REVISION_PLAN_SHA"

python -B -m research_cluelink.context04_integrity_revision verify \
  --run "$REVISION_RUN" --plan-sha256 "$REVISION_PLAN_SHA"
```

`prepare` 完成后，新的独立审核员只收到 `jobs/quality/packet_separation.json`。其完整首答仍写入 `raw_quality/packet_separation.json`；主控依据实际执行记录创建真实 receipt，角色须为 `independent_semantic_packet_auditor`。新审核员不得复用原世界、任一规划者、原完整审核员或有界诊断者的会话。

只有真实首答与收据齐备后，才执行：

```bash
python -B -m research_cluelink.context04_integrity_revision surface-jobs \
  --run "$REVISION_RUN" --plan-sha256 "$REVISION_PLAN_SHA"
```

该命令先封存首次观察到的输出/收据原字节 SHA，再解析。失败、格式错误或独立性问题都会保留；改写该首答后重试不能通过。成功后八个新作者各只收到自己的一份最终任务。后续真实写作、`context_assembly assemble`、实际文字质量审核和既定 runtime 流程保持原路径及 schema；本次没有运行这些后续步骤。

## revision_plan 的精确格式

以下为结构模板；尖括号内容必须替换为真实登记内容。它不是已登记的研究计划，不指定任何实际修改。

```json
{
  "plan_kind": "context04_registered_integrity_revision_v1",
  "revision_id": "context04_r1",
  "registered_by": "root",
  "registration_stage": "after_complete_source_review_before_deterministic_derivation",
  "registered_at_host_utc": "<快照之后、实际派生之前的带时区时间>",
  "source_root": "<原运行的实际绝对路径>",
  "source_snapshot": {
    "path": "<外部source_snapshot.json的绝对路径>",
    "sha256": "<该文件的实际SHA256>"
  },
  "source_input_hashes": {
    "<完整逐项复制快照的source_input_hashes>": "<不得省略任何项>"
  },
  "source_review": {
    "artifacts": {
      "review_job": "<原审核任务SHA256>",
      "review_output": "<原完整首答SHA256>",
      "review_receipt": "<原真实收据SHA256>",
      "review_preparation": "<原审核准备记录SHA256>"
    },
    "execution_id": "<原完整审核的实际会话ID>",
    "role": "independent_semantic_packet_auditor",
    "status": "<原完整首答的实际passed或failed，不改写>",
    "all_passed": true
  },
  "bounded_diagnostic": {
    "artifacts": {
      "diagnostic_job": "<实际有界诊断任务SHA256>",
      "diagnostic_output": "<实际有界诊断首答SHA256>",
      "diagnostic_receipt": "<其真实收据SHA256>"
    },
    "execution_id": "<实际诊断会话ID>",
    "role": "bounded_source_discrepancy_auditor",
    "scope": "bounded diagnosis",
    "classifications": ["<按原顺序完整复制实际分类>"]
  },
  "decision": {
    "basis": "<source_review或bounded_diagnostic>",
    "reason": "<主控为何授权这些具体一致性修订>",
    "disagreement": "<若原首审passed而依据有界诊断，具体说明分歧；其他情形可为空字符串>",
    "no_method_predictions_used": true,
    "preserve_source_verdict": true
  },
  "replacements": [
    {
      "file": "private/world/blueprint.json",
      "path": "/life_histories/<真实索引>/events/<真实索引>/time",
      "from": "<原文件该叶的完整字符串，不是一个子串>",
      "to": "<主控预登记的完整替换字符串>",
      "reason": "<该一叶为什么需要这项修订及其依据>",
      "evidence": [
        {
          "artifact": "bounded_diagnostic",
          "path": "/findings/<实际索引>/reason",
          "quote": "<该诊断reason叶的完整原字符串>"
        }
      ]
    }
  ]
}
```

`source_review`、`source_input_hashes` 和 `bounded_diagnostic` 必须与外部快照对象完全相同，示例中的 `all_passed` 也必须改用真实值。若源运行没有这类诊断，`bounded_diagnostic` 必须为 `null`。计划只接受显示的键，不接受额外的隐含修改策略。

当 `decision.basis` 为 `source_review` 时，每一叶都必须引用原完整审核输出的实际字符串，例如 `/issues/0/reason`；完整审核已全部通过时，不能选择这一依据并假装首审失败。当依据为 `bounded_diagnostic` 时，每一叶须引用该实际诊断的 `findings/i/reason` 或 `findings/i/evidence/j/quote`，并且对应分类必须为 `contradiction` 或 `underdetermined`。分类为 `no_contradiction` 的条目不能授权修订。原首审的实际 `passed` 必须照录，并在主控决定中明确说明分歧。

`quote` 必须与被引用字符串整叶一致。它绑定的是实际诊断/首审文字，不替代主控核对该诊断与原始世界的语义关系。代码不代替研究判断。

## 精确允许与禁止边界

每份计划接受一至三十二个唯一、已有、非空字符串叶的整体替换。`from` 必须完全匹配；不能做模糊搜索、子串批量替换、增加键、增加记录、删除记录、改列表长度、改变值类型或重复登记同一路径。使用标准 JSON Pointer 和无前导零的数组索引。

| 文件 | 允许的叶 |
|---|---|
| blueprint | `life_histories/i/events/j/time`、`fact`；`communication_episodes/i/time`、`purpose`、`development` |
| episode_plan | `episodes/i/purpose`、`shared_context`、`time_window/start`、`time_window/end`；局部 `source_facts/j/fact`、`knowledge_source`、`communication_use`；已有 `unresolved_local_arrangements/j` 字符串 |
| 八个局部许可包 | 记录的 `purpose`、`context_constraints`、已有 `permitted_facts/j`；已有 `per_speaker_knowledge/i/known_facts/j`；包的 `local_situation`、`shared_conversational_context` |

人物 140 格当前真值、公开身份、目标、七字段定义、私有质量预估、披露分配、观察范围、协议、预算、方法与运行配置均不在白名单。人物/事件/记录 ID、知情者和参与者 ID 列表、事实 speaker ID、包序号、线程槽位、发言者、host、parent、post ID、记录 `at`、作者指令也不能通过本入口修改。

所有列表和对象结构保持不变；完整 JSON 差异必须与逐叶清单一一对应。情境 UTC 窗口须留在原 archive/query 边界内，八包还须通过原 context04 的 ID、人物、父子、参与者、时间、预算、研究隔离和字面泄漏检查。局部允许修改并不意味着已语义通过。

三十二叶是本入口的保守软件上限，不是建议修订数量，也不是研究质量配额。如果审核暴露需要大范围重新设计的问题，这个入口不会自动扩权或重建一批数据。

## 来源、字节一致性与独立审核

新运行的 `source_snapshot/` 保留原运行每个常规文件的完整字节，包括原世界、八包、全部原实际收据、真实首审及原有失败记录。新的 `registration.json` 明确写明：这是同一世界的主控确定性派生，准备调用模型为零，没有新的世界或规划模型收据。原始 `registration.json` 只作为来源快照保存，不冒充新运行的生成登记。

派生世界或包下面一旦出现 `*.receipt.json`，验证即拒绝；新运行也不能凭旧回执补出新的 world/planner job。原协议、`method/freeze.json`、`method/runtime.json` 与未修改的数据文件保留原字节。修改文件只重新序列化明确登记的 JSON 叶，完整 before/after 差异落盘。

每次 `verify` 和作者交接都核验外部计划 SHA、快照、原运行、来源副本、代码 SHA、派生字节和首份新审核任务。新审核任务包含完整派生世界、64 情境和八包 320 许可，不是补丁局部审核。保留以下八项检查，共 64 项：

1. `research_design_isolated`
2. `no_global_answer_map`
3. `speaker_knowledge_and_disclosure_coherent`
4. `natural_nonproof_permissions`
5. `meaningful_background_and_varied_threads`
6. `ids_parents_and_times`
7. `indirect_disclosure_granularity`
8. `_competing_event_grounding`

审核必须覆盖全部二十人、64 情境及每包四十个实际记录 ID，并给出具体证据。任一缺项、failed 检查、failed 包、failed 世界审核、blocking 或错误收据都不能放行。代码保留源输出声明的 status，即使它与检查内容不一致，也只记录不能全部通过，不替原审核员改标签。

作者任务复用现有 context04 `_author_job`。在交接前后核对被审包文件的 SHA，核对审核与作者嵌入包按同一序列化得到的字节完全相同，并记录包文件 SHA 与规范序列化 SHA。包文件原有空白格式不被偷偷改写；任务外壳的缩进不作为内容变更。作者仍只收到单包与既有通用写作、知情和时钟规则，收不到派生登记、完整世界、目标、答案、4/24 分配或全局修改依据。

## 已执行的软件检查

执行了 Python AST 解析、模块导入和 CLI `--help`。未调用任何针对真实运行的命令。

纯内存 fixture 的每段证据和状态均明确标作软件验证。没有把 fixture 写成真实输入、研究输出或实际 receipt，也没有创建临时研究运行目录。

| 软件检查组 | 通过数 | 具体覆盖 |
|---|---:|---|
| 派生、登记和完整审核 schema | 33 | 单叶替换与原字节保留；真值、身份、预估、时间戳、ID、作者指令禁改；`from` 不匹配、重复、非规范索引、类型变化、超量修改拒绝；八项检查与记录/情境覆盖；实际 status 不改写；passed 与诊断的显式分歧；真实引句、外部 SHA、登记顺序；`no_contradiction` 禁止用作修订依据 |
| 首审输出封存与作者闸门 | 9 | failed 与畸形输出先封存；失败改 passed 重试拒绝；缺收据、旧会话复用、错误角色、非 fresh、错误输出 SHA、错误输入路径均不调用作者任务生成 |
| 源/派生阶段任务边界 | 6 | 原世界与有界诊断任务允许；派生仅允许完整新审核任务；源和派生的 reader job、reader output 均拒绝 |

九项闸门检查使用完全位于内存的文件映射，并显式替换来源验证以隔离测试该闸门。它们没有测试或认证真实来源；该限制没有被算成真实审核通过。三组三十三、九、六个软件向量与研究的 64 项审核是不同对象。

## 残留风险与使用限制

代码验证哈希、角色声明、会话 ID、结构和登记边界；它无法证明源事实正确、诊断合理、权限文字没有语义泄漏、模型会真正遵守隔离，或数据已具备实际困难。这些仍须通过新的真实完整审核、实际文字质量/支持审核和同条件强对照检验。不得把本报告用于宣称 Direct 困难或 ClueLink 收益。

收据沿用现有 operator-declared 约定，不是服务方签名。哈希也不能把可写文件系统变成不可变证据库，无法证明未记录或已删除的模型调用从未存在。已记录的任务、源文件、输出和收据更改会被比对发现；root 外部计划 SHA 需要保留在真实登记记录中。

来源和派生目录禁止符号链接，目的地须从未存在，文件采用独占写入。并发改动或中断可能留下不完整的派生准备或部分交接文件；这些文件应保留，不能覆盖重试。成功 handoff 才是可派发作者任务的完成凭据。

外部计划、源快照、源运行及准备代码需保持不变；恢复到不同绝对路径或更改代码后不能假称旧审核仍绑定新字节。当前诊断兼容性有意限定为主控给出的实际路径、角色、`bounded diagnosis` 输出和两个完整源文件哈希字段，不提供任意诊断插件或自写 failed 的替代入口。

本次未对真实 run 做端到端试运行，也未产生任何语义审批。源全量首审结束后，主控应先核读真实完整结论、真实收据及候选修改，再使用上述登记入口；任何失败都继续保留。
