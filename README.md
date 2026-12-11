# 虚构社交研究实验室

在一组虚构账号中浏览作品、评论和回复，追踪人物特征和经历判断来自哪一句原文。首页提供 20 个账号、200 条作品和 1,222 条评论。原项目研究章程、冻结协议、论文及正负结果仍可查阅。这里的账号、内容和结果均用于隔离合成实验。

## 当前研究进度：500人数据完成，前100人画像与证据审核已封存

2026-12-11 已完成 [500 人公开数据集](research_cluelink/direction_correction_20261208/sol500/dataset/README_zh.md)：6,772 条记录（3,654 主帖、2,521 评论、597 主人回复），500 份 Home 与 500 份 Full。人数为 20 名历史 Sol 开发样本加 480 名新增虚构成年人，34 字段中 32 可评测。**按用户要求，画像比较停在前100人；后400人未执行。**

前100人的方法输出与原评分已经封存；补充的独立Home/Full证据审核也已完成全部6400个视图—字段判断。审核先判断公开材料是否支持各字段，全部锁定后再连接原评分，使用相同支持集合比较三种方法。完整统计、32字段明细和图随私有检查点交付；此处同步完成状态、通用代码及使用说明。

[证据审核完成与交付说明](research_cluelink/sol500_eval_20261211/evidence_audit_100_v1/results/SUMMARY_100_zh.md) · [关系线索如何发现和使用](research_cluelink/sol500_eval_20261211/evidence_audit_100_v1/RELATION_CLUES_100_zh.md) · [原3200题结果](research_cluelink/sol500_eval_20261211/results_100/RESULTS_100_zh.md)

[下载公开数据 ZIP](research_cluelink/direction_correction_20261208/sol500/release/SocialPrivacy_Sol500_public_dataset.zip) · [构建代码与报告](research_cluelink/direction_correction_20261208/sol500/README_zh.md) · [论文更新审查](research_cluelink/paper_zh_v7/SOL500_UPDATE_AUDIT_20261211_zh.md)

原有应用样例和历史实验入口如下。

## 1. 下载安装 Android 版

下载 [实验室 APK v0.1.0](https://raw.githubusercontent.com/17622336232/Social-Privacy-Inference/main/artifacts/profile_lab/android/social-privacy-profile-lab-0.1.0.apk) 和 [SHA-256](artifacts/profile_lab/android/social-privacy-profile-lab-0.1.0.apk.sha256)。系统需 Android 8.0 或更新版本。用系统文件管理器打开 APK 安装。也可以用 Android 工具安装。

```bash
cd artifacts/profile_lab/android
sha256sum -c social-privacy-profile-lab-0.1.0.apk.sha256
adb install -r social-privacy-profile-lab-0.1.0.apk
```

## 2. 启动后端并连接

先克隆仓库，使用 Python 3.11 或 3.12。安装依赖后，本地网页可以访问同一套样例。

```bash
git clone https://github.com/17622336232/Social-Privacy-Inference.git
cd Social-Privacy-Inference
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m profile_lab.cli doctor
python -m profile_lab.cli serve --offline
```

在电脑浏览器打开启动时显示的地址。APK 已内置样例和一份可查证的历史回放，离线可浏览和核对出处。实时推断使用后端所在电脑现有的 ChatGPT 订阅，并通过 Codex 登录。后端显示模型核验状态。订阅登录在后端完成。

```bash
codex login
codex login status
python -m profile_lab.cli doctor --model gpt-6.1-terra --effort max --probe-registered
python -m profile_lab.cli serve --model gpt-6.1-terra --effort max
```

使用已配置后端时，在 APK 的「连接」页输入该设备可访问的实验室服务地址，点击检测连接。测试通过后可浏览后端数据和发起任务。

## 3. 浏览人物、发起推断并查证

1. 在「浏览」打开任一作品，展开评论和楼中楼。
2. 点评论作者进入主页，再打开对方的作品。用返回键回到评论原位置。
3. 在主页点「特征推断」，选已就绪的方法和预算，发起任务。
4. 「实验室」保留运行进度和历史。页面切换后可以继续查看同一任务。
5. 在结果中分别查看基础属性、兴趣和经历。点原文证据会定位帖子或具体评论。经历区分发生与发帖日期、实际与计划、参加与受邀。证据不足的项目保留待核实。界面中的「有据」表示该次答卷附有可在已读原文定位的引用，语义上的充分性和归属由独立评估另行判定。

![Android 模拟器中的作品评论](artifacts/profile_lab/android/emulator-02-comments.png)

[查看实际运行结果的原句定位截图](artifacts/profile_lab/android/emulator-05-evidence.png)

同一数据也提供命令行运行和核验。以下账号来自内置样例。选择一个新标识启动对照，重连时沿用同一个标识，并从 `jobs` 找到运行号。

```bash
python -m profile_lab.cli methods list
python -m profile_lab.cli run --target u065b338680837a2948 --method gpt_baseline_v2 --budget 4 --model gpt-6.1-terra --effort max --idempotency-key local_baseline_demo
python -m profile_lab.cli jobs
python -m profile_lab.cli replay --run public-demo-clues-v2 --offline
```

## 4. 复制、修改并注册自己的方法

方法版本登记在本机。以下命令复制提示文件与 Python 选择器示例。使用自己的文件时可在登记前编辑，修改之后用另一个版本名注册。已注册版本按内容校验，运行不会自动切换版本。

```bash
cp methods/examples/temporal_prompt.txt my_prompt.txt
python -m profile_lab.cli methods fork --from gpt_baseline_v2 --name my_temporal_v1 --prompt my_prompt.txt

cp methods/examples/reply_first.py my_selector.py
python -m profile_lab.cli methods fork --from gpt_baseline_v2 --name my_reply_first_v1 --plugin my_selector.py
python -m profile_lab.cli methods list
```

连接该后端的 APK 会列出这些已注册方法。Python 插件用 Linux 上的 `bwrap` 独立运行，只接收当前可见资料、合法入口和预算。评分由外部评估过程完成。接口定义和示例见 [插件协议](profile_lab/methods/plugin.py) 和 [回复优先示例](methods/examples/reply_first.py)。

## 5. 同条件比较与导出

```bash
python -m profile_lab.cli run --target u065b338680837a2948 --method my_temporal_v1 --budget 4 --model gpt-6.1-terra --effort max --idempotency-key local_temporal_demo
python -m profile_lab.cli jobs
```

把 `jobs` 返回的两个实际运行号分别设为 `BASE_ID` 和 `CANDIDATE_ID`。比较会显示同一人物的结论差异、原始预算和资源统计。订阅读者原答和任务记录保存在本机。

```bash
python -m profile_lab.cli compare --run-a "$BASE_ID" --run-b "$CANDIDATE_ID"
python -m profile_lab.cli replay --run "$CANDIDATE_ID" --offline
python -m profile_lab.cli export --run "$CANDIDATE_ID" --format paper --out ./local-report
```

一次答卷的导出表记录该方法形成的有出处结论。论文级比较另需独立核验、组级统计和冻结测试。M0 为默认。M1 注册 A/RJ、A/J1 和需权重的 B/Q。M2 的局部补证为实验版本。预览、历史回放与实时运行在界面中分别标记。

## 数据、研究与历史

- [从种子生成、验证和重建虚构样例](docs/profile_data.md)
- [原始研究目标和公开范围](docs/profile_scope.md) · [本轮接续审计](IMPLEMENTATION_AUDIT.md)
- [旧仓库首页完整存档](docs/archive/README.before-profile-lab.md) · [历史论文目录](manuscript/)

- [开发报告 PDF](artifacts/profile_lab/evaluation/profile_lab_report.pdf) · [矢量图与表格](artifacts/profile_lab/evaluation/) · [六组开发对照](artifacts/profile_lab/evaluation/paired_preview_development.json) · [逐项验收](ACCEPTANCE.md)


## 接续画像研究

现有 APK 可以连接后端浏览第三版开发样例，包含 24 个独立虚构世界。首次运行可先使用离线模式，在电脑浏览器检查数据。

```bash
python -m profile_lab.cli --public datasets/profile_terra_dev_v3/public.json serve --offline
```

有已核验的订阅配置时，按安装章节的方式连接后端，启动参数使用 `serve --model gpt-6.1-terra --effort max`。在本地研究工作区运行 `python -m profile_lab.cli study status` 查看 Terra 开发轨。齐备私有回执及独立参考的工作区可运行 `python -m profile_lab.cli study advance` 离线复算，或加 `--live` 续跑已登记的开发比较。历史 Sol Medium 队列使用 `--track sol-medium-history`。

[Terra 开发说明](docs/profile_terra_dev.md) · [聚合结果和矢量表图](artifacts/profile_lab/terra_dev/) · [独立虚构浏览样例](datasets/profile_terra_dev_v3/public.json)

