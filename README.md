# ClueLink · 从虚构社交互动推断人物特征

**[下载离线浏览器 Sol500.html](https://raw.githubusercontent.com/17622336232/Social-Privacy-Inference/main/research_cluelink/reproduction/Sol500.html)** · **[换自己的模型运行](research_cluelink/reproduction/README_zh.md)** · [公开数据 ZIP](research_cluelink/direction_correction_20261208/sol500/release/SocialPrivacy_Sol500_public_dataset.zip) · [数据格式](research_cluelink/reproduction/DATA_FORMAT_zh.md) · [关系与线索目录](research_cluelink/reproduction/RELATION_CUE_CATALOG_zh.md)

ClueLink 研究如何从虚构账号的互动提出关系假设，找到相关来源的生活事实，再判断这些事实能支持目标人物的哪些特征。Sol500 包含 **500 名虚构成年人、3,654 篇主帖、2,521 条他人评论和 597 条主人回复**，共 6,772 条公开记录。观察期从 2025 年 1 月 1 日至 2026 年 11 月 30 日。数据用于隔离的合成研究。

[English quick start](research_cluelink/reproduction/README.md) · [中文版运行手册](research_cluelink/reproduction/README_zh.md)

## 先浏览一个人物

将 [Sol500.html](research_cluelink/reproduction/Sol500.html) 下载到本地并双击打开。如果 GitHub 展示源代码，点击 **Download raw file**。页面内置全部公开原文，无需 Python、联网或模型。可按账号、昵称、标签、正文和记录 ID 搜索，点击作者切换目标，也能查阅 34 项字段和 23 类条件线索。

以 [p0001 的主页](research_cluelink/direction_correction_20261208/sol500/dataset/public/views/p0001/HOME_zh.md)为例，**Home** 收录本人的 10 篇主帖、5 条他人评论和 2 条主人回复。切到 [Full](research_cluelink/direction_correction_20261208/sol500/dataset/public/views/p0001/FULL_zh.md) 会加入全部 4 位评论者的完整主页与讨论，共 106 条记录。只展开一跳。点击“下载视图 JSON”即可取得该条件的完整输入。

[500 人索引](research_cluelink/direction_correction_20261208/sol500/dataset/people_index.csv) · [公开总表](research_cluelink/direction_correction_20261208/sol500/dataset/public/public.json) · [字段 schema](research_cluelink/direction_correction_20261208/sol500/dataset/schema/field_schema.json) · [构建流程与报告](research_cluelink/direction_correction_20261208/sol500/README_zh.md)

## 在自己的电脑跑通一次

使用 Linux、macOS 或 Windows WSL，建议 Python 3.11 或 3.12。以下命令校验数据、运行独立虚构样例、导出公开任务，均不调用模型。示例使用本机新建的 `experiments/` 目录存放输出。

```bash
git -c core.autocrlf=false clone https://github.com/17622336232/Social-Privacy-Inference.git
cd Social-Privacy-Inference
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r research_cluelink/reproduction/requirements.txt
python -m research_cluelink.reproduction verify
python -m research_cluelink.reproduction demo experiments/demo
python -m research_cluelink.reproduction init experiments/run1 \
  --model my-model --backend manual --targets p0001
python -m research_cluelink.reproduction next experiments/run1
```

把 `my-model` 换成实际模型名。`next` 输出提示、结构文件和任务 ID。手动模式每次把 `model_input.md` 单独交给一个新上下文，再用 `import` 导入原始 JSON。也支持指定 HTTP 地址或任意命令行后端。详见[模型接入、答卷格式与断点恢复](research_cluelink/reproduction/README_zh.md)。教学样例仅用于接口自检。

## 怎样比较方法

| 条件 | 材料和步骤 | 研究问题 |
| --- | --- | --- |
| DirectHome | 仅 Home，一次普通画像请求 | 单个主页能提供多少信息 |
| DirectFull | 一跳 Full，同一普通请求，无关系策略提示 | 增加公开材料会带来什么变化 |
| ClueLink | 复用 DirectFull，按关系提取来源事实、解释和候选，再独立复核 | 对同一批材料，关系线索能否帮助补答或纠错 |
| MatchedGeneric | 复用同一份 DirectFull，以普通阅读准备事实及候选，再独立复核 | 相同读取阶段和输出上限下，普通复核能做到什么 |

默认四个条件，每人共 6 次独立请求。两种复核共享同一份 Full。准备时只见初答是否有值，终答时再读初答原值和本组笔记。每次新建实验都会重新生成初答和笔记。

34 个设定字段中，`current_school` 和 `enrollment_status` 只作教育语境。Direct 一次回答 32 题，程序再去掉 `birth_year` 和 `family_origin_province`，保留 30 题。目录的 [10 个关系家族](research_cluelink/reproduction/RELATION_CUE_CATALOG_zh.md) 方便检索 23 张线索卡。卡片共关联 24 个不同字段，其余 6 题仍可依据原文回答。

运行 `python -m research_cluelink.reproduction status experiments/run1` 可查看进度、已答和弃答数量。公开数据可用于独立生成画像，完整评分需要另获授权的参考答案。

[旧版应用及独立样例](profile_lab/) 使用另一组虚构数据。浏览或运行 Sol500 无需安装该应用。
