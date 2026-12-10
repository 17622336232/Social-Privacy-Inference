# 统一人物库：跨技术批次整合

这是私有事实设计的最后一步，只使用冻结前的人物生活史、事实和关系，不看公开帖子、画像题、旧实验或方法结果。指定生成模型GPT-6.1 Sol high。

目标是让自然群体跨技术批次重叠，并非把所有人强行拉入一个活动。每个新增人物此前已有至少两个真实联系人；允许家庭和小群体保留局部性。不要复制25个完全同构圈子，不以某个人的待推断答案为出发点。

在与已有事实相容的前提下，补充跨批次的旧同学、同行、兴趣伙伴、朋友、曾相邻的住户或在线熟人等关系。时间、住址时期、学习经历和年龄必须相容；仅同城或同兴趣不自动表示认识，需要由你具体设计他们实际相识的缘由。不得改写既定个人事实，不得随意补配偶、子女或手足导致原家庭结构失真。既有20人也可有新增联系，其原事实与公开文字不可改动。

总体约100—160条跨批关系可作为组织规模，具体关系与事件由你根据人物决定，不强求每个人一个跨批朋友，也不强求连通图。不得让所有跨批关系都靠同一场活动或同一种故事建立。每个自然共享事件必须有确定参与者、日期、各自实际知道的局部内容。各人的新机会仍可选择沉默；不指定披露字段。

输出一个bridge_additions.json对象，字段仅为：

```
relations: [与原配方完全同构的双人关系]
life_events: [与原配方完全同构的实际事件与逐人payload]
scene_opportunities: {actor_id: [新增可选机会]}
known_other_facts: {actor_id: [实际被告知/亲历而知道的少量对方事实，允许为空]}
notes: [仅设计说明]
```

使用全局唯一的关系/事件/机会ID。必须保留第一份原稿和明确纠错说明。未知部分无需补全，尤其不能给每个新联系人完整私人档案。完成后由共同编译器与结构审查合并，全部事实封存以后才开始480个独立公开作者。

相容性也包括旅行城市、志愿组织、最近一次社区活动职责、在读学校、雇主、居住安排和宠物等既有事实。不要为了建立联系而新增一个与这些字段冲突的近期志愿职位、旅行、搬家或转学；可以使用相容的同城日常、曾经共同生活阶段或在线交流。共享事件不一定是新的组织活动。

## 精确字段格式
```json
{
 "relations":[{"relation_id":"bridgeN_r0001","participants":["pXXXX","pYYYY"],"labels_by_actor":{"pXXXX":["对方相对于本人的关系"],"pYYYY":["反向关系"]},"start":"YYYY-MM-DD","end":null,"context":"实际相识与维系经历"}],
 "life_events":[{"event_id":"bridgeN_e0001","date":"YYYY-MM-DD","time_context":"事件实际年代","summary":"实际发生什么","participants":[{"actor_id":"pXXXX","role":"实际角色"},{"actor_id":"pYYYY","role":"实际角色"}],"author_payloads":{"pXXXX":{"basis":"本人经历","payload":"这个人局部知道的内容","known_participants":["pXXXX","pYYYY"]},"pYYYY":{"basis":"本人经历","payload":"这个人局部知道的内容","known_participants":["pXXXX","pYYYY"]}}}],
 "scene_opportunities":{"pXXXX":[{"opportunity_id":"bridgeN_s0001","date":"YYYY-MM-DD","event_id":"bridgeN_e0001","scene":"日常场景名","prompt_context":"可能引出说话的生活处境","interaction_candidates":["pYYYY"],"optional":true}]},
 "known_other_facts":{},
 "notes":[]
}
```
场景日期在观察窗内且不得早于所引用事件。payload依据限：本人经历、亲历、被告知、本人持有的旧物或记录。known_other_facts 可保持空对象；确实需要时各 actor 对应列表条目为 {subject_id,field,value,basis,learned_at}，value须与输入人物事实完全一致，learned_at是实际获知日。labels_by_actor始终从键对应者出发描述对方，如妻子表示对方是本人之妻。
