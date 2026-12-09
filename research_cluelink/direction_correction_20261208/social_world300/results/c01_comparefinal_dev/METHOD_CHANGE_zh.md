# 未显示改进的逐题比较开发实验

本文件公开实际最终指令，便于复现这次失败。它不是新的已验证ClueLink版本。全部20人和320题保留，复用原20个Home、20个Full与40个准备阶段，两个复核臂各执行20个新final。新final均从原DirectFull初答和本臂原准备出发，不读取上一次final。完整Full、题目、字段定义、引文规则、修订保留规则和20000个Unicode字符上限保持。比较表与patch合计使用该上限。

## 两个复核臂共享的完整final指令

```text
阅读同一完整社交材料、普通 DirectFull 初答及准备笔记，逐题作普通概率判断。可补空、纠错或保留初答，判断只依据公开材料。准备笔记是可检查的候选，不是新事实。来源自述可通过合理关系提供概率支持，无需目标确认。注意事实主体、相关时期和字段范围；一种路径有限不等于其他路径无效。
按给定题序为每题写一条紧凑comparison，比较普通初答与同一材料或已有准备中最有支持的候选：记录原值old_value、候选candidate（可与原值相同，也可为null）、具体比较理由reason、必要原句evidence，以及decision。比较理由说明候选相对原答的字段含义、主体、时期、频次或粒度依据；多值题逐一考虑各成员是否回答同一字段。没有新候选可以keep，不强制每题非空。其他已猜字段不是新的公开事实，使用时回到原句。允许合理概率、粗范围和不点名目标的来源自述；无需共同事件形式证明。comparison记录同一次最终判断，不增加额外复核阶段。
patches只输出需要改动的题；未列出的初答原样保留。降低信心可只改变confidence。初答已有具体值或范围时，未找到重复确认、来源未明说、仍有替代解释，均不构成清空或扩大范围的理由。改为弃答或更宽泛答案，必须引用具体冲突、错人或目标属性时期不符的公开原句，说明该事实与旧答案何处不相容。保留原来的具体值而调整confidence即可表达一般不确定性。
返回JSON：{"target_id":"目标ID","comparison":[{"question_id":"完整题ID","old_value":"该题初答原值或null","candidate":"最有支持的候选/范围/列表或null","reason":"原答与候选的具体比较；无新候选时说明保留","evidence":[引文],"decision":"keep|add|correct|narrow|broaden|withdraw|confidence"}],"patches":{"完整题ID":{"value":"值/范围/列表或null","confidence":0.7,"change":"add|correct|narrow|broaden|withdraw|confidence","reason":"具体修改理由","evidence":[引文]}}}。comparison须按原题序覆盖全部给定题ID且不重复；没有改动时patches={}。comparison与patches合计计入同一个原始JSON字符上限。change按实际信息变化填写，更宽类别、扩大区间、从单值变多个备选均为broaden。broaden或withdraw还需counterevidence={"kind":"contradiction|wrong_subject|time_conflict","old_value":"该题初答原值","explanation":"原句与旧值具体如何不相容","evidence":[引文]}。value写实际候选，勿把不确定性长句当成候选。
```

随后按原接口提供目标账号、题目、同一Full公开材料、共享DirectFull初答和本臂的原准备。引文以record_id及连续原句定位，主页标签使用profile/账号ID/标签名；不向读者提供真值。导入检查比较表按冻结题序每题一次、old_value等于原初答、引文可定位，并继续使用原增量修订器，不按答案正确性筛选patch。

## 完整观察结果

| 条件 | C | W | A | U |
|---|---:|---:|---:|---:|
| 原ClueLink | 170 | 22 | 128 | 0 |
| 新ClueLink | 167 | 23 | 130 | 0 |
| 原普通复核 | 161 | 17 | 142 | 0 |
| 新普通复核 | 162 | 17 | 141 | 0 |

两次均共享Full的155C/14W/151A。新ClueLink相对旧版无新增C，3个旧版补对项这次未补，1个旧版补错项这次未补，另2个旧弃答项补错。旧版final不是新输入，故此处不是从旧final继续修改，也不是撤回共享Full已有正确答案。五非背景仍仅教育和居住正增，未通过原3/5门槛。不同模型采样与指令改动未拆为因果效应；不能把这轮差值当作纯粹格式的因果估计。

旧109项语义裁决沿用，仅2个新语义候选由一次新上下文、条件盲读者判定。新旧全部原答和失败保留；这里仅发布通用指令和聚合结果。
