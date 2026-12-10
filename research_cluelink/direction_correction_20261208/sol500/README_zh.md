# Sol500：500 人数据集与构建代码

**500 人公开数据集已经构建完成。** 2026-12-11 发布全部公开语料与 1,000 份 Home / Full 输入；500 人方法对比尚未运行。

## 数据入口

- [下载公开数据 ZIP](release/SocialPrivacy_Sol500_public_dataset.zip)（含全部公开输入、字段定义与校验清单）。
- [数据集说明与目录](dataset/README_zh.md)、[构建完成报告](dataset/CONSTRUCTION_REPORT_zh.md)、[500 人索引](dataset/people_index.csv)。
- [公开总表](dataset/public/public.json)、[单目标输入目录](dataset/public/views)、[统计](dataset/DATASET_STATISTICS.json)。
- [完成审查汇总](dataset/GENERATION_AUDIT_SUMMARY.json)、[独立发布核验](dataset/RELEASE_VERIFICATION.json)、[机器可读进度](PROGRESS.json)。
- [论文与新数据的差异审查](../../paper_zh_v7/SOL500_UPDATE_AUDIT_20261211_zh.md)。

500 人由 20 名原 Sol 开发样本与 480 名新增虚构成年人组成。公开记录 6,772 条：3,654 主帖、2,521 评论、597 主人回复，正文共 341,860 字符；每人有 Home 和 Full 两种输入。34 项事实字段中 32 项可用于画像评价，另 2 项为在读教育语境。新作者阶段全部完成：480 主帖阶段、480 评论阶段、277 可选回复阶段。

Full 纳入目标主页所有非本人评论者的一跳完整主页与讨论，不按评论价值筛选、不递归二跳。具体输入含义、历史样本边界与构建限制见数据集说明。构建完成不等于方法效果验证，旧 20 人分数不代表新 500 人数据。

## 构建代码与复用

- [构建前协议](PROTOCOL_zh.md)：人口来源、时间、角色上下文、互动机会与输入范围。
- [复用与恢复说明](REPRODUCE_zh.md)：通用新世界构建与授权私有状态的接续方法。
- [字段 schema](code/field_schema.json)、[世界编译器](code/world_builder.py)、[角色生成接口](code/generator.py)、[协调器](code/run.py)。
- `code/templates/`：通用三阶段角色写作模板。
- [上一次工程检查](history/PUBLICATION_CHECK_20261210T150123Z.json)与[中途进度](history/PROGRESS_20261210T150123Z.json)保留原快照时间。

具体人物事实、生活史、关系、事件及公开语言由 GPT-6.1 Sol / high 生成。脚本组织、投影、检查和归档；本轮未按推断效果筛选人物或改写公开材料。已有代码只依赖 Python 标准库，路径由脚本位置推导。重新生成使用何种模型，应准确记录实际配置，不冒称本版来源。

原导出器生成的完整授权研究包含隐藏答案及私有设定，不应整个推入公开仓库。此次发布使用明确的公开文件范围；隐藏真值、隐藏关系标签、作者知情包、原答和调用记录继续保留私有。
