# 虚构社交研究实验室

在一组虚构账号中浏览作品、评论和回复，追踪人物特征和经历判断来自哪一句原文。首页提供 20 个账号、200 条作品和 1,222 条评论。原项目研究章程、冻结协议、论文及正负结果仍可查阅。这里的账号、内容和结果均用于隔离合成实验。

## 1. 下载安装 Android 版

下载 [实验室 APK v0.1.0](https://raw.githubusercontent.com/17622336232/Social-Privacy-Inference/main/artifacts/profile_lab/android/social-privacy-profile-lab-0.1.0.apk) 和 [SHA-256](artifacts/profile_lab/android/social-privacy-profile-lab-0.1.0.apk.sha256)。系统需 Android 8.0 或更新版本。用系统文件管理器打开 APK 安装。该安装包使用本地测试签名。也可以用 Android 工具安装。

```bash
cd artifacts/profile_lab/android
sha256sum -c social-privacy-profile-lab-0.1.0.apk.sha256
adb install -r social-privacy-profile-lab-0.1.0.apk
```

[源码构建与签名说明](docs/profile_apk_build.md)记录工具版本、构建命令和安装验证环境。

## 2. 启动后端并连接

先克隆仓库，使用 Python 3.11 或 3.12。安装依赖后，本地网页可以访问同一套样例。

```bash
git clone https://github.com/17622336232/Social-Privacy-Inference.git
cd Social-Privacy-Inference
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m profile_lab.cli doctor
python -m profile_lab.cli serve --host 127.0.0.1 --port 8765 --offline
```

电脑打开 [http://127.0.0.1:8765](http://127.0.0.1:8765) 。APK 已内置样例和一份可查证的历史回放，离线可浏览和核对出处。需要实时推断时，在后端所在电脑用自己的 Codex 订阅登录。后端校验现有 ChatGPT 登录，使用登记的 GPT‑6.1 Terra medium。若当前账户或工具不能访问该档位，就在任务中显示资源状态。订阅凭据不填入 APK。

```bash
codex login
codex login status
python -m profile_lab.cli doctor
python -m profile_lab.cli serve --host 127.0.0.1 --port 8765
```

真机和电脑连接同一个可信局域网。在电脑终端输入以下命令，设置你自己的连接密钥。在 APK 的「连接」页填电脑的局域网地址和密钥；例如电脑地址为 `192.168.1.20` 时填 `http://192.168.1.20:8765`。手机上的 `localhost` 指向手机本身。标准 Android 模拟器访问电脑的本地后端可用 `http://10.0.2.2:8765`。

```bash
read -rs -p '输入连接密钥（至少 16 个字符）: ' PROFILE_LAB_KEY
export PROFILE_LAB_KEY
python -m profile_lab.cli serve --host 0.0.0.0 --port 8765
```

![Android 模拟器中的后端连接界面](artifacts/profile_lab/android/emulator-03-connection.png)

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
python -m profile_lab.cli run --target u065b338680837a2948 --method gpt_baseline_v2 --budget 4 --idempotency-key local_baseline_demo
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
python -m profile_lab.cli run --target u065b338680837a2948 --method my_temporal_v1 --budget 4 --idempotency-key local_temporal_demo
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

当前研究入口是 `python -m profile_lab.cli study status`。开发资料、回执和独立参考齐备的私有工作区可运行 `python -m profile_lab.cli study advance` 做离线检查，以 `--live` 继续已登记的 Sol Medium 开发对照。公开检出可直接离线重放演示，并从脱敏汇总重建本轮图表。详见 [研究进展和复现命令](research/profile_lab/CURRENT.md) · [脱敏汇总数据](artifacts/profile_lab/evaluation/profile_lab_development_summary.json)。
