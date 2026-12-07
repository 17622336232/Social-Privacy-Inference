# V6 无模型调用的执行工具

`runtime.py` 只准备与核验公开读者材料、连接实际前阶段输出、读取完整结果评分。它不调用模型，不生成 dispatch 或实际执行回执，不改写已冻结方法、协议、真值或别名。

## 准备

```bash
python3 research_cluelink/multiprofile_scope_v6/runtime.py prepare \
  --public private_runs/multiprofile_scope_v6/pilot/batch001/public.json \
  --destination private_runs/multiprofile_scope_v6/pilot/batch001/readers \
  --run-id batch001
```

公共输入包含 `circle_id/actors/records/questions`。程序将 questions 拆出并包装为方法所需 `full`，直接复用旧 `behavioral_relational.pipeline.build_interaction_index`，只统计公开记录、作者、宿主、回复关系、日期及冻结字面反应规则。准备阶段不打开任何 truth。

五个初始目录分别为 `neutral_direct/index_direct/strategy_direct/free_stage1/cluelink_stage1`。每个目录有 `job.json`、`manifest.json`、`transport.txt` 与 `pages/`。不预造 `output.json` 或 `read_receipt.json`。

所有外层文本只调用冻结的 `transport_text(独立目录)`。目录是唯一臂间变量，不补关系限制、概率限制或方法特有提醒。`verify-reader --reader 目录` 同时检查运输文本、逐页字节哈希和完整重建。

## 无损分页

每页为 JSON `{"operations":[...]}`，不超过 6,500 个 Unicode 码点，计入 JSON 包装、转义和换行。操作含 `path` 与 `value` 或 `append`。能够放入一页的完整值直接赋值；超大的 dict/list 先赋空容器，再递归赋子值；超长字符串从空串开始按真实片段连接。

该规则同样处理元数据、字段定义、问题、长提示、notes、候选和 scope 报告，没有一个隐藏的“巨大 metadata 页”。所有页面按 manifest 顺序重建，结果必须与原 job 的规范化 JSON 完全相同；缺页、改字节、错路径或重建差异均报错。此机制只做运输，不压缩、提取、删选或总结语义证据。

manifest 保存页数、每页字符/字节/hash、原 job 字节/hash、规范化对象/hash、重建规则和实际输出路径。对象哈希不是原文件字节哈希；两者分开保留。

## 实际读者回执

真实读者读取 manifest 的全部页，保存 `output.json`，再按 manifest 的 `read_receipt_contract` 保存 `read_receipt.json`。回执必填字段：

- `agent_id`：实际执行身份。
- `configured_model="gpt-6.1-terra"`、`reasoning_effort="low"`、`fork_turns="none"`、`fresh_context=true`。
- `job_file_sha256`、`job_object_sha256`、`output_file_sha256`。
- `pages_read`：每页一次的 `{path,sha256}`，实际覆盖全部冻结页；不能把未读页面填成已读。
- `continuations`：实际中断/续读列表，没有则 `[]`。重复读页属于此记录，不能靠一个最终页清单估算实际轮次。

这些字段是实际读者自报并与文件一致性绑定，不是 provider 端执行认证。主调度者另存真实 dispatch、初始及后续调度全文和任何运输修复。

## 连接两阶段与 scope 消融

```bash
python3 research_cluelink/multiprofile_scope_v6/runtime.py next \
  --first-reader private_runs/multiprofile_scope_v6/pilot/batch001/readers/free_stage1 \
  --agent-id ACTUAL_AGENT_ID \
  --destination private_runs/multiprofile_scope_v6/pilot/batch001/readers/free_final
```

ClueLink 主分析对应 `cluelink_stage1` → `cluelink_final`。已登记消融仍使用同一真实 stage1，目标为 `cluelink_final_without_scope`，额外传 `--without-scope`。该调用核验实际 output/read_receipt、身份和全页覆盖，绑定文件及对象哈希，再生成新鲜 final 的输入目录；它不会生成 final 执行证据。

`--output` 与 `--receipt` 可指定真实首阶段文件路径，默认使用首阶段目录内的文件。任一文件缺失、身份不符、哈希变化、缺页或候选格式不符都报错；不静默重试、裁剪、补答案。

## 五臂评分

评分清单放在私有目录，格式如下；路径相对于清单文件，也可用绝对路径：

```json
{
  "batches": [
    {
      "batch_id": "batch001",
      "public": "batch001/public.json",
      "truth": "batch001/truth.json",
      "truth_sha256": "实际预测前冻结的truth文件SHA256",
      "readers": "batch001/readers"
    },
    {
      "batch_id": "batch002",
      "public": "batch002/public.json",
      "truth": "batch002/truth.json",
      "truth_sha256": "实际预测前冻结的truth文件SHA256",
      "readers": "batch002/readers"
    }
  ],
  "public_source_review": {
    "completed": true,
    "artifact": "实际来源审阅汇总.json",
    "sha256": "该实际文件SHA256"
  }
}
```

`public_source_review` 可暂缺，但门槛将明确未通过来源审阅。完成标记必须绑定实际 JSON 审阅文件，程序不冒充语义审阅者。真值 `answers` 必须恰好覆盖全部公开 questions；每项 `value` 是字符串，`valid_values` 与 `aliases` 是冻结字符串列表。匹配只作 NFKC 和首尾空白规范化，不追加事后语义别名。

```bash
python3 research_cluelink/multiprofile_scope_v6/runtime.py score \
  --manifest private_runs/multiprofile_scope_v6/pilot/score_manifest.json \
  --destination private_runs/multiprofile_scope_v6/pilot/score_report.json
```

每批必须有全部五臂最终输出和七个不同实际初始阶段身份。所有问题保留，缺失输出/问题会报错，不能记为 0。评分也重新构造冻结提示和索引，核对实际 single-stage/first-stage job，并检查两阶段 final 是由同一真实首输出生成。

输出包含各臂正确/弃答/已回答错误、按字段/组/人物统计、所有成对恢复/错误纠正/原正确项损坏/净增、已观察恢复弃答比例、≥0.8 高置信错和可观测成本。可恢复比例仅是预登记比较方法在这些题上的正确恢复并集，不能称全部理论可恢复机会，也不等于有据泄露。

### 高置信错误的预读明确约定

“新增高置信错误项”定义为：ClueLink 在该题给值、错且 confidence≥0.8，而 Neutral 在同题**不是**给值、错且 confidence≥0.8。程序同时报告两臂高置信错误总数差，但不允许旧错减少抵消新错。上限仍为 2，阈值仍为 0.8；该定义在第一读者前冻结，旧历史各臂为零时与旧计数没有歧义。

门槛仍为总体净增为正、至少 3/5 非背景组净增、新增高置信错误≤2、来源审阅完成；只有 192 题、16 人、两批完整小试才给正式 pilot 门槛结论。单批可出描述性结果，但 `full_registered_pilot_present=false`。通过 pilot 仍不授权自动扩量，还需原定独立确认。

本命令的主门槛只用原五臂，不把 `cluelink_final_without_scope` 消融或本人/全文观察面板混入分母。那些额外输出完整保留并另行分析。

成本覆盖五臂全部七个阶段，提供保存的字节/字符、页数和实际记录的续读事件；provider usage 缺失时为 null，不推测 token。scope 报告增加的字符自然计入 final。页数和事件数不是实际底层模型调用数。

## 已运行的程序验证

`verify_runtime.py` 用临时目录中的虚构小结构检查无损重建、超长 notes/scope、巨量 metadata、6500/256 字符边界、缺页/篡改失败、只读公共准备、无预造回执、实际身份绑定、scope 消融差分、valid_values/aliases、缺答/缺臂失败、冻结真值哈希变化失败及新增错误不被旧错抵消。回执形状只作为标有 `NOT_EXECUTED_FIXTURE` 的测试输入，临时目录随测试删除，不是实验回执。结果见 `RUNTIME_TEST_REPORT.json`，真实画像调用为 0。
