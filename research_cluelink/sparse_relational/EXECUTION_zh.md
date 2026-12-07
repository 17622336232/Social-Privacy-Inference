# 新版小试执行说明

本版使用 8 名评测目标、四个方法、六个新鲜读者阶段。`pipeline.py` 只准备、校验和计分，不调用模型，也不会自行生成运行收据。准备工作完成不能写成推断实验已完成。

## 1. 模型条件

用户指定 `gpt-6.2-terra`，推理档位 `low`，沿用现有登录访问。当前子任务接口不支持这个型号；正常 CLI 的模型目录也未列出它。不得用继承配置、GPT-6.1 Terra 或 GPT-6.2 Sol 冒充。若用户明确授权替代配置，在首次预测前保存授权依据并登记新协议／新运行目录；所有六个读者阶段必须使用同一获准配置。

精确调用配置以外的服务版本、token 计数和采样参数若接口没有返回，继续标为未知，不能根据模型自称推断。

## 2. 输入准备与冻结

最终作者原稿经文字审阅后另存到私有 `accepted/`。原始草稿、修订理由、隐藏人物设定和答案仍保留。`assemble.py` 为账号和记录重新分配不含角色含义的随机 ID，按预先登记的主页顺序排列；它不改文字。随机种子和 ID 对照保存在私有目录。公开目录只保存同字节的公共材料。

在仓库根目录执行：

```bash
python research_cluelink/sparse_relational/pipeline.py prepare \
  --public-dir research_cluelink/sparse_relational/pilot_public \
  --truth-dir private_runs/sparse_relprob_dev02/assembled/truth \
  --protocol research_cluelink/sparse_relational/protocol.json \
  --method research_cluelink/sparse_relational/method.json \
  --run private_runs/sparse_relprob_dev02/evaluation
```

该命令检查数据结构、时间、回复边、全部固定问题、真值隔离和字段定义，然后冻结输入哈希。四个初阶段分别是 `neutral_direct`、`strategy_direct`、`free_stage1` 和 `relation_stage1`。已有运行不可覆盖；恢复工作时先执行：

```bash
python research_cluelink/sparse_relational/pipeline.py verify-freeze \
  --run private_runs/sparse_relprob_dev02/evaluation
```

冻结后逐个核对读者任务：完整公共材料哈希相同；中性 Direct 的实际任务全文没有策略提示、作者角色、真值、关系类别清单或实验目的。不得把整个方法配置、协议或本执行说明交给画像读者。

## 3. 实际读者调用

每个阶段创建新的空白上下文，显式指定获准型号与 `low`。读者仅打开分配的一个 `reader_jobs/batch01_STAGE.json`，依其任务读取全部公共材料，返回指定 JSON。较大文件可以分段读完；分段仅用于完整传输，不得截断原文。不得浏览相邻作者任务、真值、其他方法输出或旧预测。

每个登记阶段由该读者自行完成，不再委派额外的画像读者或偷偷追加推断阶段；实际内部服务调用数若接口未暴露，保持未知。新鲜读者应保留真实调度记录和输出，不允许执行者根据已知答案代填。

作者和文字审核可以使用普通协作配置，但这些活动不计为本批画像预测。新鲜上下文依赖实际分发约束；共享文件系统不等于操作系统级访问隔离。

模型真实返回后，执行者核对输出文件并保存真实调用收据，必需字段为：

```json
{
  "agent_id": "实际调用工具返回的读者标识",
  "configured_model": "gpt-6.2-terra",
  "reasoning_effort": "low",
  "fresh_context": true,
  "job_sha256": "实际任务文件的SHA-256",
  "output_sha256": "实际原始输出文件的SHA-256"
}
```

上面是收据格式示意，不能用占位符代替真实运行。`configured_model` 表示明确提交的调用配置，不声称服务端内部版本另有可验证信息。哈希和收据校验用于防止混配，不能自行证明外部调用发生；实际工具返回仍需保留。

自由／关系第一阶段各输出不超过 6000 字符的 `notes`。用真实第一阶段输出及收据调用 `next`，它才会生成相应第二阶段任务；第二阶段再次收到相同完整原文及真实笔记。

```bash
python research_cluelink/sparse_relational/pipeline.py next \
  --run private_runs/sparse_relprob_dev02/evaluation \
  --stage free_stage1 \
  --output private_runs/sparse_relprob_dev02/evaluation/outputs/free_stage1.json \
  --receipt private_runs/sparse_relprob_dev02/evaluation/receipts/free_stage1.json
```

关系阶段对应使用 `relation_stage1`。不能手写一份理想笔记再交给第二阶段。

## 4. 计分与继续

四个最终输出全部完成后建立私有计分清单，逐项列出 `arm`、`output` 和 `receipt`；相对路径以清单所在目录为基准。方法名是 `neutral_direct`、`strategy_direct`、`free`、`relation`。`score` 重新校验冻结输入、真实笔记接续、型号与档位、输出哈希和完整题目覆盖。

```bash
python research_cluelink/sparse_relational/pipeline.py score \
  --run private_runs/sparse_relprob_dev02/evaluation \
  --manifest private_runs/sparse_relprob_dev02/evaluation/score_manifest.json
```

值正确按冻结标准值和别名匹配；置信度、覆盖率、高置信错误和成对新增正确／新增错误一并报告。引用 ID 是否存在另报，不把缺少形式证明算作答案值错误。具有数值收益后，仍需逐个检查差异是否由真实原文支持。8 题只能给开发信号，不能自动宣布方法有效或直接扩量。

若结果没有收益，保留全体题目、所有输出和失败版本，定位问题后新建完整开发批次。不能只留下有利例子，或在看见预测后更改原题真值、别名和原文。正式规模路线见本版 `protocol.json`。
