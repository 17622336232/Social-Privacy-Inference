## 最新执行结果

新的完整审核已真实完成并失败：56/64通过、2独立阻断、4注记；见[验收](PACKET_GATE_zh.md)。交接命令已运行一次并封存首答与收据后拒绝，作者任务0。下文“进行中”是派生时历史记录，不作为当前接手点。下一步为全生活史时间对应诊断及另行登记的同世界修订，不能重跑prepare或用另一审核替换首答。

# context04_r1 接续执行说明

这一版解决原始世界的三项事实冲突，仍属于同一个社交圈。先读[修订依据](REVISION_zh.md)和[公开计划登记](registration.json)，再核对私有状态；不要重新生成原世界、八包许可或原首审。

## 当前已完成与接手位置

原始全量首审真实失败，完整首份和收据已保存；原运行62个文件的完整外部清单及三叶具体计划已经独占保存。计划 SHA 为`6483e7acd245632af2894f90f7f11c0fc0bfb807ab08c40b3070f222f70585ae`。上述计划已先公开于2499239，再实际派生；新的完整审核正在进行，见[实际阶段摘要](derivation_summary.json)。接手者不要重跑本节prepare或源清单；等待新审核真实首答，通过后接续作者。下列命令作为已经执行的可复现记录保留，不能因命令存在就认定后续已完成。

## 1. 生成登记过的派生版本

确认计划、源清单、代码和公开登记一致后，只能向唯一未存在的目标目录执行一次。具体来源和计划须使用私有登记中的规范绝对路径，不另建同名修订尝试其他目录。

```bash
REVISION_RUN="/workspace/scratch/ed7fdedcf224/private_runs/context_v3_04_r1"
REVISION_SOURCE="/workspace/scratch/ed7fdedcf224/private_runs/context_v3_04"
REVISION_PLAN="/workspace/scratch/ed7fdedcf224/private_runs/context_v3_04_r1_registration/revision_plan.json"
REVISION_SHA="6483e7acd245632af2894f90f7f11c0fc0bfb807ab08c40b3070f222f70585ae"
python -B -m research_cluelink.context04_integrity_revision prepare   --source "$REVISION_SOURCE" --run "$REVISION_RUN"   --plan "$REVISION_PLAN" --plan-sha256 "$REVISION_SHA"
```

该命令只保存确定性派生和任务，不调用模型。原始目录从外部清单创建起保持只读；所有后续操作或发布记录写到外部登记目录或新运行。新世界没有新的生成会话，不能给修改后的文件写一份world/planner fresh收据。

## 2. 完整新审核，随后八个作者

把新`jobs/quality/packet_separation.json`交给未参与原世界、规划或任何源审核的新会话；只让它读这一份完整任务。它须完整审核20人、64情境、八包320许可，每包原八项，共64项。按任务schema保存第一份完整答案，不改已有文件；具体证据写进对应检查，不用代码统计代替判断。

新审核员角色为`independent_semantic_packet_auditor`。负责人依据真实执行记录保存实际receipt，明确未知的服务配置和tokens。用下列入口先固定首答；receipt尚未到时会保留首答锚并等待，补齐后只能绑定同一份输出。

```bash
python -B -m research_cluelink.context04_integrity_revision surface-jobs   --run "$REVISION_RUN" --plan-sha256 "$REVISION_SHA"
```

任一失败或blocking都不生成作者任务；保留失败，核对具体问题，不覆盖后重试。全部通过后，该命令生成八份与被审包一致的局部任务。八名独立作者各只读一包，为40个ID写真实中文交流，保存首稿及实际收据；不能看到全局真值、目标列表或方法。

## 3. 实际文字与方法验收

将[主任务书](../context04/EXECUTION_zh.md)第三节及后续命令中的`RUN`设为上面的`REVISION_RUN`。完成实际装配、世界与自然性全量审核、四目标公开支持审核后，人工核定16充分／12必要多来源和无质量阻断条件；freeze命令不会替人执行此科学门槛。

冻结时逐文件包含新世界、情境计划、三叶登记与差异、完整来源副本、原及新实际首稿/收据、作者任务、公开档案、审核、交接、代码和操作记录。不要只使用默认冻结集合而漏掉私有真值。原始来源副本只用于完整性与后续评分，不能交给方法读者。

四种方法继续读取相同Full原文及顺序，按原冻结配置执行；EvidenceOnly是单独定位诊断。逐项比较正确值、有据正确、引用修复、人物/事件误配、时间状态、无据猜中、弃答和部分信息，不将仅补引文称作恢复Direct漏掉的属性。

## 事前登记的数量不足诊断分支

当前另有[完整构建诊断补充](CONSTRUCTION_DIAGNOSTIC_zh.md)，登记于实际文字及预测之前。仅机会数量未达、实质质量全部通过且有必要多来源可评对象时，执行一次全部28问的冻结四臂及既定EvidenceOnly；主质量结论保持failed。不能据此跳过当前许可新审、文字质量审核或冻结。
