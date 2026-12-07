# 2026-12-08 ClueLink 审查与执行接口

本目录保存公开安全的方法代码、协议候选和聚合审查。私有原答、逐题证据、回执、人生历史与冻结真值不在这里。

## 已完成

- V1–V5 主分析 70 个初始读者阶段的只读存档/输入一致性审查，保存结果 `ARCHIVE_COST_AUDIT.json`。没有重跑这些实验。
- 实际五臂审查及早期 SocialClue / ClueLink-v1/v2/v3 继承核对：`METHOD_AUDIT_zh.md`。
- 两阶段公开证据 schema、真实前阶段哈希绑定、完整运输模板：`evidence_pipeline.py`。
- 条件性日期/依赖/集合运算：`scope_compiler.py`。
- 开放类别更新留痕：`taxonomy.py`，不是自动完成的归纳实验。
- 14 项确定性契约测试：`verify_invariants.py` 与 `INVARIANT_TEST_REPORT.json`。这些是代码测试，模型调用数为 0。

## 输入格式

`full.json` 只含 `circles` 与 `questions`。每圈为 `circle_id/actors/records`；账号只含 `id/name`；记录只含 `id/author_id/host_id/reply_to/date/text`；问题只含 `id/target_id/field/as_of/definition`。字段定义为字段名到中性定义的字典。私有真值/种子/人生历史不能进入输入。

程序接受由现有公共流水线创建的同一个中性 `interaction_index.json`。它不自行推断人物属性，也不保证任意外部索引未夹带私有信息；冻结前仍需审查实际索引。每个实际 job 都应把外层运输文本、分页清单、读取文件、真实输出及配置并列冻结。

```bash
python3 research_cluelink/cluelink_study_20261208/evidence_pipeline.py prepare \
  --full PRIVATE_RUN/full.json \
  --fields PRIVATE_RUN/fields.json \
  --index PRIVATE_RUN/interaction_index.json \
  --as-of 2026-12-08 \
  --run-id REGISTERED_BATCH \
  --destination PRIVATE_RUN/jobs
```

该命令只准备五个初始 job，`models_executed=false`，不生成运行回执。

第一阶段真实完成后，调用：

```python
from evidence_pipeline import object_hash, build_final_job

predecessor = {
    "agent_id": actual_identity,
    "job_sha256": object_hash(actual_first_job),
    "output_sha256": object_hash(actual_first_output),
}
main_job = build_final_job(actual_first_job, actual_first_output, predecessor)
no_scope_job = build_final_job(
    actual_first_job, actual_first_output, predecessor, include_scope=False
)
```

`include_scope=False` 用于已登记的 ClueLink 同候选 final 消融；不得为它重新生成更好第一阶段。CLI 等价操作为 `next --job ... --output ... --predecessor ... --destination ...`，消融额外带 `--without-scope`。

本模块的 `object_hash` 规范为 UTF-8、JSON keys 排序、无格式空白、禁止 NaN。**它与旧回执的实际文件字节 SHA-256 不同。** 调度层应同时保存规范化对象哈希和原始文件哈希，不能把一种冒充另一种。`agent_id` 非空检查只是输入契约，不认证模型真的运行；真实工具返回的身份和实际过程回执由调度层保存。

## 成本、运输与运行失败

`transport_text(input_directory)` 只插入目录，所有臂同模板；其中没有限制 Direct 关系推断的文字。初次任务、后续续读和修复请求的实际全文仍由调度层保存，不能仅存模板后声称所有外层上下文均已保存。

`cost_observation` 报告规范化 job、输出及外层文本的字符/字节/hash，provider usage 缺失时保持 null。不得将字符计数称 token 或算力；scope 报告增加的输入也必须计入。

解析错误、预算超限、错误引文、前提循环等会报错；程序不静默裁剪、补全或自行重调模型。运输/格式问题按总登记处理，保留首份输出和真实额外轮次；不得把修复过程隐藏成一次完美执行。

## 验证

```bash
python3 research_cluelink/cluelink_study_20261208/verify_invariants.py
```

已验证：全文/索引不变、Neutral 无额外策略、两阶段最终指令相同、同候选 scope 消融差分、未知不当冲突、历史与当前区分、真实已知边界冲突、所有候选保留、循环/坏引文/坏引用/坏前序哈希/超预算拒绝、类别版本不可覆盖及审阅绑定。它们不验证真实画像准确率、支持语义、自然语言质量或方法优势。
