# 20人方法扩展到300人的构建协议

本版本将总规模固定为300名不同人物：原20名继续作为开发资料，14个新生活圈提供280名新人物。所有人的字段、时间和评测粒度相同。独立确认只能统计新资料；不能把旧20人重新称为独立确认，也不能把此前未过的门槛写成已经通过。c01在语言写作前预选为小确认圈，c02—c14按固定编号留作后续，不按公开支持、Direct成绩或ClueLink成绩挑选。

人物与生活圈是人工设计的合成单位。每圈20人只是便于保持局部社会关系、作者隔离和组间划分；不是现实人口抽样或全国代表。14圈的人物、家庭、居住、学习与工作组合不同。每人都拥有完整34字段真值、独立生活目标、生活史、实际知情、真实事件与6—14个可选主帖机会；没有专门只为某位目标补答案的空壳来源。

`field_schema.json` 的34个字段定义、合法类别、多值处理与年份/年龄粒度逐字继承旧20版。32字段属于主问题池，`current_school/enrollment_status` 保留为上下文事实。每人16题仍由固定索引规则决定，具体实验登记由本目录的评测协议与 `instantiate_trials.py` 负责。设计器不读取这些选择来决定事实或披露机会。

家庭共同史先于语言固定。孩子6—15岁的住所、设施和家庭资源，对应实际照料者那时的成年生活；家长本人童年另记。本人经历、亲历、被告知、持有的旧物或记录是允许的知情依据。局部包会保留实际共同抚养、同住、上学与工作阶段，供作者自然说自己的生活；作者不负责为别人组织完整证据链。

当前有效设计是c01-v2与c02—c14-v3的组合。c01已进入实际写作，原世界、真值、角色包与冻结哈希保持不变。其余13圈在派发作者前修正了职业唯一决定学历/专业/毕业年龄、每圈同学历几乎同校及家庭统一无宠物的构建缺陷。v3只更改四个已完成教育字段、宠物事实及其直接依赖的时间线、局部知情和机会；人物ID、关系对象、共同抚养史、其他事实、字段定义与题目保持。新职业教育先验允许多个合理路径，普通毕业为主，部分有间隔或成人继续教育；真实学历同学的已发生同校阶段继续一致。宠物按实际共同住家设定，同一共同养护家庭不分别抽取矛盾值。

原v2完整设计、代码及包清单保存在私有`design_history/construction_v2_pre_diversity_fix/`，新旧字节与修订seed分别留档。`diversify_design.py`是此次前瞻修订的可执行入口；`expand_design.py`中的v2构造保留用于解释和复现旧版本，不应把该旧版本直接当作当前活动设计。后续路由一律读取私有运行根目录的`ACTIVE_GENERATIONS.json`，c01指向`generation_v2`，其余圈指向`generation_v3`。全量设计汇编只是协调资料，不重新编译或派发c01。

v1发现的共同家庭史不足、局部知情过薄、学历同学类型不足等是世界事实与构建接口问题；修订发生在正式画像前，不是根据任何方法成绩筛选。全部v1设计、代码和已产生的v1作者原答保留。v1作者输出不进入v2，v2使用新角色上下文。后续若出现真正事实矛盾，要记录修订原因并保留版本；不得为了涨点更换材料、补台词、换题或丢弃人物。

公开语言分主帖、评论、收尾三阶段，由每个角色的实际独立作者完成。每人只收本人和局部知情，以及本圈公开主页与当阶段真正送达的公开记录。评论发现只在同圈发生，不能把确认圈与其他新圈混成一个作者环境。模板仅用于私有机会；公共记录必须有真实作者原答与回执。低频或沉默不等于构建失败，直接披露也不应被删除。

构建器、编译器、校验与适配接口仅用Python标准库，没有模型SDK、API密钥或付费调用。角色作者本轮按用户指定使用GPT-6 Astra / max；代码本身模型无关，可以接人工聊天或外部JSON适配器。实际模型配置必须由作者回执记录，不能用程序默认值冒充调用事实。设计器检查不读取公共作者输出或画像输出，工程验收不算方法效果或自然性证明。

## 可执行顺序

私有蓝图含真实赋值与seed，不放入公开仓库。`expand_design.py` 把蓝图约束采样成私有配方；其中seed会影响事实采样。`world_builder.py` 则只编译已完成配方，seed仅改变机会展示顺序。这两种seed作用不要混淆。

```bash
# 先构建一个圈；output必须是新的私有设计目录。
python research_cluelink/direction_correction_20261208/social_world300/expand_design.py \
  --blueprints private_runs/my_world300/design/circle_blueprints.json \
  --output private_runs/my_world300/design --circle c01

# 再按同一预定蓝图完成全部14圈；不会覆盖不同内容的冻结产物。
python research_cluelink/direction_correction_20261208/social_world300/expand_design.py \
  --blueprints private_runs/my_world300/design/circle_blueprints.json \
  --output private_runs/my_world300/design \
  --legacy-design private_runs/social_world20_20261209/design

# 只读世界一致性检查；不会读公共作者原答。
python research_cluelink/direction_correction_20261208/social_world300/validate_design.py \
  --design private_runs/my_world300/design \
  --legacy-design private_runs/social_world20_20261209/design \
  --output private_runs/my_world300/design/FINAL_CONSISTENCY_AUDIT.json

# 每圈独立prepare；该操作只产生角色输入，不会生成公开帖子。
python research_cluelink/direction_correction_20261208/social_world300/generator.py prepare \
  --world private_runs/my_world300/design/circles/c01/world.json \
  --run private_runs/my_world300/circles/c01/generation_v2
```

某个角色只接收活动generation目录下自己的 `private/packets/posts/cXXpYY/prompt.md` 或对应的 `request.json`。真实原答写入其指定的 `private/inbox/posts/` 后，使用 `generator.py ingest` 导入。全圈主帖到齐才释放评论；全圈评论到齐才释放收尾。接口的完整说明与示例见 `templates/README_ADAPTER_zh.md`。禁止把私有完整世界、真值、蓝图或本构建协议一并交给角色。

主帖机会与实际主帖分别计数；完整人物设计与公开语料分别计数；已生成公开材料与实际评测人数再分别计数。构建报告中的0模型调用只指构建/校验程序自身，不代表其他并行作者的运行状态。冻结哈希、人物唯一性、年龄/毕业/就业/迁移/子女时序、角色投影和关系图差异检查通过，只说明可交付作者生产；公开自然性、可恢复程度及方法增益仍需实际材料与读者结果。
