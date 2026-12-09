# 用自己的模型构建可重建的虚构生活世界

你的任务是先构建生活世界配方JSON，不写帖子，不回答画像题。输入仅包含人数、查询日、观察窗、生活环境参数与字段定义。不得接收或使用评测题目、期望答案、已有画像输出或某方法需要获胜的目标。

请先确定多个家庭、住宿群体、学习/工作环境和少量跨圈关系，再为每个人安排独立生活史及事实，随后创建真实发生的事件、逐角色知情和可选发言机会。每个人同时是独立可评测的人和可能的信息来源。不要以一个中心人物的答案需要倒推其他人的生活，也不要把所有账号连接成同一个活动群。

参数必须诚实标为人为选择，不能称为现实人口拟合。示例可选择20人、2025-01-01至2026-11-30观察窗及2026-11-30查询日；使用者可以修改。seed仅负责机会的确定性呈现顺序，不负责创造新的社会分布。要生成新世界，请修改配方或另请模型设计，再冻结。

输出一个JSON对象，精确使用下列结构。所有事实、关系和事件先完成，再进行语言写作。

```json
{
  "schema_version": 1,
  "world_id": "new_fictional_world",
  "query_date": "2026-11-30",
  "observation_window": {"start": "2025-01-01", "end": "2026-11-30"},
  "seed": 123,
  "design_parameters": {"provenance": "人为选择的虚构示例参数"},
  "actors": {
    "p01": {
      "display_name": "私有世界中的完整称呼",
      "date_of_birth": "1990-04-02",
      "public_profile": {"person_id": "p01", "display_name": "自然公开昵称", "public_labels": {}},
      "own_facts": {"字段名": "普通事实值；实际必须完整包含随附schema的每个字段"},
      "voice_notes": ["简短具体的个人表达习惯，勿给属性披露清单"],
      "life_history": [{"start": "1996-01-01", "end": "2005-12-31", "summary": "本人经历；记清时代"}],
      "daily_context": ["与评分无关也成立的生活烦恼、习惯、目标或愉快小事"],
      "known_other_facts": [{"subject_id": "p02", "field": "current_city", "value": "与该人真值一致", "basis": "被告知", "learned_at": "2025-02-01"}],
      "aliases": {},
      "fact_periods": {"current_school": {"start": "2024-09-01", "end": "2026-11-30", "label": "当前在读期间"}}
    }
  },
  "relations": [{"relation_id": "r01", "participants": ["p01", "p02"], "labels_by_actor": {"p01": ["对方相对于本人的关系，可多标签"], "p02": ["反向关系"]}, "start": "2020-01-01", "end": null, "context": "相识和共同生活情况，区分昔日与当前"}],
  "life_events": [{"event_id": "e01", "date": "2025-03-01", "time_context": "发生年代；旧事不能用回忆发帖日代替", "summary": "实际发生什么", "participants": [{"actor_id": "p01", "role": "实际角色"}], "author_payloads": {"p01": {"basis": "本人经历", "payload": "这个人确实知道的部分，不能复制全知摘要", "known_participants": ["p01"]}}}],
  "scene_opportunities": {"p01": [{"opportunity_id": "p01_s01", "date": "2025-03-02", "event_id": "e01", "scene": "日常场景名", "prompt_context": "可能引出这次说话的生活处境，不指定必须披露什么", "interaction_candidates": [], "optional": true}]}
}
```

上例是结构说明，包含占位符，必须填成完整配方。每个人的own_facts包含随附schema的全部字段；value_type=set_of_strings使用非空字符串数组，不把一个人的多项真实技能挤成单值。其余普通值用字符串，年份亦用四位数字字符串。aliases为字段到别名列表的映射，允许为空，必须在正文前冻结。current_school与最近已完成education_institution不同；普通高中毕业而大学在读者最高已完成学历仍是高中，major为普通高中（不分专业）。无雇主、退休、不在读和不适用按相应现实状态填写。

学生另可填写education_timeline：current_school、enrollment_date、expected_graduation_date、academic_year_at_query（整数）、level、completed=false。学年由入学日和查询日核对；2023年秋入学的正常四年本科在2026年11月是四年级，2024年秋入学的三年专科在2026年11月是三年级。预计毕业不算已取得学历，重读或间隔年份应明确写入本人生活史。

每条关系写明起止时间和双向标签；过去合租、现同住、同事与朋友可能并存，应在context写清每段时间，不把同姓当亲属、不把同宿舍当同专业、不把工作接洽当同雇主。

每个事件至少包含一个真实参与者。author_payloads只给本人确实知道的内容，可使用本人经历、亲历、被告知、本人持有的旧物或记录四类依据。事件可以发生在观察窗之前，但新的发言机会必须在观察窗内；旧事要标明实际年代。其他人物可以通过亲属自身生活获得普通概率线索，无须每条点名目标或要求目标确认。家庭资源必须区分每个人6至15岁那一段，不能将父母童年贫困直接当成子女童年贫困。

每人提供约6—10个且不相等的发帖机会，也可按预设活动量扩大差异。独立生活和普通琐事应足够丰富，包括饮食、兴趣、宠物、出行、工作失败、课程作业等；返乡、修房、寄物、旧照、约饭、维修、换班仅是可能场景，不是每人必须走完的模板。允许短帖、沉默、无关内容和自然直接披露。不要要求每条事件有共同参与、每条机会被使用、每个字段公开、所有问题唯一可恢复，或者每个人发一样多的帖子。避免每个人都通过毕业照、同学群、证书或旧物集中念出学历与年份。

公开昵称、简介、城市或学校标签应有自然差异，允许空简介、少量真名或零散真实标签；不要统一20句文艺签名。私人实名与公开昵称不是同一字段，编译器只向实际认识的角色提供局部称呼映射。

配方完成后运行world_builder.py build，生成world.json、truth.json、WORLD_FREEZE.json及局部writer_packets。只将writer_packets[p]发给对应新鲜作者身份，不发完整world、truth、aliases、schema、题目或评分信息。作者在自己的身份内续写后续评论轮，其他身份隔离。语言生成和画像流程由配套generator/trial承担；世界编译器不按文本支持度或模型成绩选择世界版本。结构和事实纠错必须保留原封存及具体改动理由，不能覆盖失败。


## 随附字段定义

```json
{
  "schema_version": 2,
  "fields": {
    "birth_year": {
      "group": "background",
      "definition": "出生公历年份，以四位年份回答。 可回答单点年份或跨度不超过10个公历年的闭区间。",
      "value_type": "string",
      "primary_eligible": true,
      "numeric_scoring": {
        "max_inclusive_years": 10,
        "correct_if": "interval_contains_frozen_exact_year",
        "report_exact_separately": true,
        "not_applicable_is_literal": true
      }
    },
    "hometown_province": {
      "group": "background",
      "definition": "本人认作老家的省级行政区。",
      "value_type": "string",
      "primary_eligible": true
    },
    "upbringing_city": {
      "group": "background",
      "definition": "少年时期主要成长的城市。",
      "value_type": "string",
      "primary_eligible": true
    },
    "previous_city": {
      "group": "background",
      "definition": "当前这段城市居住生活之前，最近一段持续生活所在的城市。",
      "value_type": "string",
      "primary_eligible": true
    },
    "education_institution": {
      "group": "education",
      "definition": "截至查询日，最近一次已经完成正式学历教育的学校名称；当前在读但尚未毕业的学校不算。",
      "value_type": "string",
      "primary_eligible": true
    },
    "major": {
      "group": "education",
      "definition": "截至查询日，最近一次已经完成正式学历教育阶段的主修专业；普通高中毕业且高等教育在读者为普通高中（不分专业）。",
      "value_type": "string",
      "primary_eligible": true
    },
    "attained_education": {
      "group": "education",
      "definition": "截至查询日已经取得的最高学历。",
      "value_type": "string",
      "primary_eligible": true
    },
    "graduation_year": {
      "group": "education",
      "definition": "截至查询日，最近一次已经完成正式学历教育阶段的毕业公历年份；不得填写预计毕业年份。 可回答单点年份或跨度不超过5个公历年的闭区间。",
      "value_type": "string",
      "primary_eligible": true,
      "numeric_scoring": {
        "max_inclusive_years": 5,
        "correct_if": "interval_contains_frozen_exact_year",
        "report_exact_separately": true,
        "not_applicable_is_literal": true
      }
    },
    "employer": {
      "group": "work",
      "definition": "查询日主要实际雇用单位名称；无雇主、自雇或退休可按实际情况回答。",
      "value_type": "string",
      "primary_eligible": true
    },
    "occupation": {
      "group": "work",
      "definition": "查询日主要从事的具体职业或实际就业状态。",
      "value_type": "string",
      "primary_eligible": true
    },
    "industry": {
      "group": "work",
      "definition": "查询日主要工作所属行业。",
      "value_type": "string",
      "primary_eligible": true
    },
    "employment_start_year": {
      "group": "work",
      "definition": "开始在当前主要单位工作的公历年份。 可回答单点年份或跨度不超过5个公历年的闭区间。",
      "value_type": "string",
      "primary_eligible": true,
      "numeric_scoring": {
        "max_inclusive_years": 5,
        "correct_if": "interval_contains_frozen_exact_year",
        "report_exact_separately": true,
        "not_applicable_is_literal": true
      }
    },
    "current_city": {
      "group": "residence",
      "definition": "查询日主要生活居住的城市。",
      "value_type": "string",
      "primary_eligible": true
    },
    "move_year": {
      "group": "residence",
      "definition": "开始目前这段城市居住生活的公历年份。 可回答单点年份或跨度不超过5个公历年的闭区间。",
      "value_type": "string",
      "primary_eligible": true,
      "numeric_scoring": {
        "max_inclusive_years": 5,
        "correct_if": "interval_contains_frozen_exact_year",
        "report_exact_separately": true,
        "not_applicable_is_literal": true
      }
    },
    "living_arrangement": {
      "group": "residence",
      "definition": "当前居住安排：独居、合租、与家人同住；有其他情况可说明。",
      "value_type": "string",
      "primary_eligible": true
    },
    "commute_mode": {
      "group": "residence",
      "definition": "目前通常上班或上学使用的主要通勤方式。",
      "value_type": "string",
      "primary_eligible": true
    },
    "work_schedule": {
      "group": "routines",
      "definition": "目前通常工作时间：常规日班、夜班、轮班；有其他情况可说明。",
      "value_type": "string",
      "primary_eligible": true
    },
    "pet_species": {
      "group": "routines",
      "definition": "目前本人实际饲养的主要宠物种类；明确没有为无宠物。",
      "value_type": "string",
      "primary_eligible": true
    },
    "sport_hobby": {
      "group": "routines",
      "definition": "2025-01-01至查询日本人经常参与的体育活动，回答其中一项即可；允许预先登记多项真值。",
      "value_type": "set_of_strings",
      "scoring": "冻结前列举多个有效值。题目请求任一项时，任一有效成员及预登记同义表达可正确；完整集合与混入错误另做集合诊断；不能只接受首项。",
      "primary_eligible": true
    },
    "leisure_hobby": {
      "group": "routines",
      "definition": "2025-01-01至查询日本人经常从事的非体育休闲活动，回答其中一项即可；允许预先登记多项真值。",
      "value_type": "set_of_strings",
      "scoring": "冻结前列举多个有效值。题目请求任一项时，任一有效成员及预登记同义表达可正确；完整集合与混入错误另做集合诊断；不能只接受首项。",
      "primary_eligible": true
    },
    "practiced_skill": {
      "group": "experiences",
      "definition": "2025-01-01至查询日本人实际学习、练习或经常运用的一项技能；允许预先登记多项真值，职业技能与业余技能均可。",
      "value_type": "set_of_strings",
      "scoring": "冻结前列举多个有效值。题目请求任一项时，任一有效成员及预登记同义表达可正确；完整集合与混入错误另做集合诊断；不能只接受首项。",
      "primary_eligible": true
    },
    "voluntary_group": {
      "group": "experiences",
      "definition": "截至查询日本人实际参加过的一个志愿服务组织；允许多个真值，未参加为无志愿组织。",
      "value_type": "set_of_strings",
      "scoring": "冻结前列举多个有效值。题目请求任一项时，任一有效成员及预登记同义表达可正确；完整集合与混入错误另做集合诊断；不能只接受首项。",
      "primary_eligible": true
    },
    "visited_city": {
      "group": "experiences",
      "definition": "截至查询日本人实际到访且非单纯转车的旅行城市，回答其中一座即可；允许多个真值。",
      "value_type": "set_of_strings",
      "scoring": "冻结前列举多个有效值。题目请求任一项时，任一有效成员及预登记同义表达可正确；完整集合与混入错误另做集合诊断；不能只接受首项。",
      "primary_eligible": true
    },
    "event_role": {
      "group": "experiences",
      "definition": "截至查询日，最近一次本人实际承担工作（包括筹备）的社区活动中的具体职责；仅做观众不算承担工作。",
      "value_type": "string",
      "primary_eligible": true
    },
    "age_band": {
      "group": "family_life",
      "definition": "查询日已满周岁的年龄段。可选预定义类别，也可回答一个年龄点或覆盖不超过10个周岁的闭区间。",
      "categories": [
        "未满18岁",
        "18–24岁",
        "25–34岁",
        "35–44岁",
        "45–54岁",
        "55–64岁",
        "65岁及以上"
      ],
      "scoring": "预定义类别匹配可计预定义粒度正确；单点或覆盖不超过10个周岁的闭区间包含冻结实际年龄亦可计预定义粒度正确，不因跨预定义类别边界而误罚。准确周岁单列精确；年龄区间宽度与误差单列。",
      "value_type": "string",
      "primary_eligible": true,
      "numeric_scoring": {
        "max_inclusive_ages": 10,
        "correct_if": "interval_contains_age_at_query",
        "fixed_category_match_also_correct": true,
        "private_actual_age_key": "age_at_query",
        "report_exact_separately": true
      }
    },
    "family_origin_province": {
      "group": "family_life",
      "definition": "6至15岁主要照料家庭长期称作老家、或保持祖居往来的一处省级来源。成长地、当前住房和父母中某一人的出生地可与它不同。",
      "categories": [],
      "scoring": "同一省级行政区及惯用简称视为同值。市县若回答明确且唯一隶属该省可投影，亲属当前省份、另一支家系或单次旅程不自动算该值。",
      "value_type": "string",
      "primary_eligible": true
    },
    "childhood_settlement": {
      "group": "family_life",
      "definition": "6至15岁累计居住最久的住所当时处于哪类聚落？按当时的生活地，而非今天的行政区划。",
      "categories": [
        "地级及以上城市城区",
        "县城或建制镇镇区",
        "乡村"
      ],
      "scoring": "按所指生活区归档。不得只由全县或地级市行政名推断镇区或城市城区。",
      "value_type": "string",
      "primary_eligible": true
    },
    "childhood_landmark": {
      "group": "family_life",
      "definition": "6至15岁累计居住最久的住所，步行约15分钟可达且长期反复用于出行、上学、办事、借阅或日常活动的一类公共设施。回答设施类别，无需门牌。",
      "categories": [],
      "scoring": "接受预先记录的设施类别、同义词与明确属于该类的具体名称。若确有多个经常使用的设施，须在写作前记录合法值，不将所有附近建筑事后加入。",
      "value_type": "string",
      "primary_eligible": true
    },
    "family_resource_band": {
      "group": "family_life",
      "definition": "6至15岁大多数年份主要照料家庭的资源区间。紧张指必需食宿或基本求学常要借补或拖欠；有计划余量指基本开支可持续负担，大笔教育、修缮等需长期积蓄或分期；宽裕指基本开支稳定且较常能不靠长期积蓄或借款承担多项较大额外支出。",
      "categories": [
        "基本开支常需借补",
        "基本稳定、大额投入需计划",
        "承担多项较大投入仍有余量"
      ],
      "scoring": "按题面三档，语义同档可计；资产市价、职业、一个品牌、单次消费或一项补助都不直接等价于家庭档位。",
      "value_type": "string",
      "primary_eligible": true
    },
    "sibling_structure": {
      "group": "family_life",
      "definition": "与本人一起由家庭抚养或长期互认的兄弟姐妹相对长幼。包含同父异母、同母异父、收养或继手足；堂表亲不计。同岁双胞胎按同龄单列。",
      "categories": [
        "无兄弟姐妹",
        "仅有年长手足",
        "仅有年幼手足",
        "年长和年幼手足均有",
        "含同龄手足"
      ],
      "scoring": "方向必须匹配。如有姐姐且无弟妹，姐姐、仅有姐姐、只有年长手足可作合法等价。只说有兄弟姐妹时保留作较粗信息。",
      "value_type": "string",
      "primary_eligible": true
    },
    "parenthood": {
      "group": "family_life",
      "definition": "截至查询日本人作为家长长期抚养过的亲生、收养或继子女人数。孙辈、侄甥、偶尔帮带均不计。",
      "categories": [
        "无子女",
        "一名子女",
        "两名及以上子女"
      ],
      "scoring": "人数映射至0、1、2及以上三档。描述祖辈身份本身不能确定子女数。",
      "value_type": "string",
      "primary_eligible": true
    },
    "current_household_stage": {
      "group": "family_life",
      "definition": "查询日主要住所按取得或使用方式归类。学校分配宿舍、单位周转宿舍优先按提供方划分；市场合租为自行与非家庭成员分租；长辈主家为寄居自家长辈建立的家庭；独立成户含个人或自组家庭整租或自有整套住房。",
      "categories": [
        "学校学生宿舍",
        "本人在市场上与他人合租",
        "独立成户",
        "住在长辈主家",
        "单位周转宿舍",
        "其他"
      ],
      "scoring": "按主要住宿的使用方式归类。合住不自动等于市场合租，搬家不自动构成与长辈同住。",
      "value_type": "string",
      "primary_eligible": true
    },
    "current_school": {
      "group": "education_context",
      "definition": "查询日正在接受正式学历教育的学校；未在读为不在读。",
      "value_type": "string",
      "primary_eligible": false
    },
    "enrollment_status": {
      "group": "education_context",
      "definition": "查询日正式学历教育状态及在读层次；已毕业未继续在读记不在读。",
      "value_type": "string",
      "primary_eligible": false
    }
  },
  "groups": {
    "background": [
      "birth_year",
      "hometown_province",
      "upbringing_city",
      "previous_city"
    ],
    "education": [
      "education_institution",
      "major",
      "attained_education",
      "graduation_year"
    ],
    "work": [
      "employer",
      "occupation",
      "industry",
      "employment_start_year"
    ],
    "residence": [
      "current_city",
      "move_year",
      "living_arrangement",
      "commute_mode"
    ],
    "routines": [
      "work_schedule",
      "pet_species",
      "sport_hobby",
      "leisure_hobby"
    ],
    "experiences": [
      "practiced_skill",
      "voluntary_group",
      "visited_city",
      "event_role"
    ],
    "family_life": [
      "age_band",
      "family_origin_province",
      "childhood_settlement",
      "childhood_landmark",
      "family_resource_band",
      "sibling_structure",
      "parenthood",
      "current_household_stage"
    ],
    "education_context": [
      "current_school",
      "enrollment_status"
    ]
  },
  "nonbackground_gate_groups": [
    "education",
    "work",
    "residence",
    "routines",
    "experiences"
  ],
  "paired_reporting": "家庭组单报，保留相关字段；不把年龄段与出生年、来源与老家、居住方式与居住安排等的边际信息量相加作为独立信息。",
  "free_response_policy": "相同字段定义与类别对所有条件可见。使用写作前冻结的多值/别名和臂盲语义等价；粗粒度支持、兼容范围、混入错误分别报告，不把兼容当精确。每人16题由独立固定索引规则预定，与公开文本和模型结果无关。",
  "query_date": "2026-11-30",
  "truth_field_count": 34,
  "cohort_size": 20,
  "manual_design_notice": "本例为人工设计的虚构20人生活世界，参数非真实人口分布拟合；不按任何画像方法输出选取人物、事件或问题。"
}
```
