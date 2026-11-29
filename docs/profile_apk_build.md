# Android 测试版构建与连接

应用版本为 `0.1.0`，包名为 `org.socialprivacy.profilelab`。最低系统为 Android 8.0（API 26），使用 API 35 构建及作为目标版本。旧设备应更新 Android System WebView。安装包和校验文件在 [Android 交付目录](../artifacts/profile_lab/android/)。

## 安装与连接

1. 下载 APK。可对照同目录的 `.sha256` 文件校验下载内容。
2. 在 Android 中打开该 APK，根据系统提示允许本次来源安装。打开后可直接浏览内置的模拟数据。
3. 要连接电脑上的后端，在同一局域网内启动服务并让手机访问电脑的局域网 IP。真机填写如 `http://192.168.1.20:8765`。没有专门配置时，手机上的 `localhost` 只指手机，而 Android Studio 模拟器用 `http://10.0.2.2:8765` 访问宿主机。
4. 在应用点“设置”，填写后端地址以及该后端要求的实验室访问密钥，点“保存并检查连接”。网页入口是同一个后端的根路径。已注册的自定义方法可以在人物主页的“特征推断”中选择。

服务默认监听本机 `127.0.0.1`。真机连接时，在可信的同一局域网把监听地址改为电脑的局域网 IP，并在启动服务前设置至少 16 个字符的 `PROFILE_LAB_KEY`。在手机设置页填写同一个值。HTTPS 转发地址可以用于跨网络连接。模型凭据由电脑后端管理，手机只使用实验室连接密钥。

在包含 Python 项目依赖的电脑上启动本机服务。

```sh
python -m profile_lab.cli serve --host 127.0.0.1 --port 8765
```

运行记录页会保存已查询的任务和结果。断网时可查看本机已有记录，恢复连接后可查同一个任务。首次安装也可直接点“运行”再点“打开演示回放”，查看已公开的真实运行记录、个人属性、经历和原文证据。打开演示回放无需配置后端或模型。联网推断中的新模型请求和缓存命中由对应运行的执行方式及成本记录标明。

后端有明确阻塞时，可以从项目根目录用原启动参数恢复，保留原任务编号和已完成回执。以下命令的目标、方法和预算须与原任务一致。

```sh
python -m profile_lab.cli run --target "$TARGET_ID" --method gpt_baseline_v1 \
  --budget 4 --idempotency-key "$ORIGINAL_REQUEST_KEY" --resume
```

保存的任务绑定实际方法版本。权重或已登记组件有变时，恢复原版本后可接续原任务。训练生成的实验权重默认保存在研究目录。

## 重新构建

从项目根目录执行。准备 JDK 17、官方 Android SDK Command-Line Tools、Build Tools 35.0.0、API 35 平台和 `zip`。需要安装到设备或模拟器时一并安装 Platform Tools。该构建无需 Gradle 或第三方 Android 库。

```sh
sdkmanager 'platforms;android-35' 'build-tools;35.0.0' 'platform-tools'
export JAVA_HOME=/path/to/jdk-17
export ANDROID_HOME=/path/to/android-sdk
bash profile_lab/android/build.sh
```

构建脚本编译及打包，共用后端网页资源、`datasets/profile_demo_v1/public.json` 和 `datasets/profile_demo_v1/replay.json`，随后对 APK 对齐、签名并校验。可以传入第一个位置参数来另选输出目录。测试密钥由 `PROFILE_LAB_TEST_KEYSTORE` 指定，默认保存在系统用户缓存里的 `profile-lab/test-signing.p12`。应在仓库外保存密钥，同一个证书才能覆盖更新先前已安装的版本。这个 APK 经测试证书签名，证书 SHA-256 为 `022ae28d7d4fe8519739e0adce5108f8788bf90986ebcc7b8c291408fa8d44a1`。测试密钥只在构建环境保存。

## 已验证的环境

已通过 `apksigner` 的 v2、v3 校验和 `zipalign` 检查。在本次验证所用的 Android 14（API 34）x86_64 模拟器中，系统 WebView 为 113.0.5672.136。应用内的公开数据字节与仓库演示包一致。兼容范围内其他 Android 版本、真机局域网和跨网络转发尚待实测。

- 打开人物“低云灯”的作品，从评论跳至“风里散步”的主页和作品，按 Android 系统返回键逐级返回。浏览历史保留访问记录。[离线数据目录](../artifacts/profile_lab/android/emulator-01-browse.png) · [公开评论和楼中楼](../artifacts/profile_lab/android/emulator-02-comments.png)
- 通过 `10.0.2.2:8765` 连到宿主机，打开同一目标、相同预算的真实任务核对输出。从职业证据跳到作品原句并高亮，点击系统返回键回到同一任务。[连接](../artifacts/profile_lab/android/emulator-03-connection.png) · [原文高亮](../artifacts/profile_lab/android/emulator-05-evidence.png) · [方法比较](../artifacts/profile_lab/android/emulator-06-comparison.png)
- 选择已注册的 `example_reply_first_v1`，从 APK 提交预算 4 页的任务。切页后强制停止并重启应用，同一任务 `39ffadc3a40a4aa889c68913feec9907` 可查询，后端只有一次提交记录，运行完成且实际新增模型调用为 0。切换到离线模式后仍能打开保存结果。[恢复同一任务](../artifacts/profile_lab/android/emulator-07-resumed.png) · [离线查看保存结果](../artifacts/profile_lab/android/emulator-08-saved-offline.png)
- 在清除模拟器测试应用数据后打开飞行模式，首次进入应用即可离线回放 `public-demo-clues-v2` 及其中的原句。联网尝试会显示无法连接。重新打开网络后，保留原地址并再次点“保存并检查连接”即可恢复。[演示回放](../artifacts/profile_lab/android/emulator-09-packaged-replay.png) · [离线高亮](../artifacts/profile_lab/android/emulator-10-offline-evidence.png) · [断网消息](../artifacts/profile_lab/android/emulator-11-network-failure.png) · [恢复连接](../artifacts/profile_lab/android/emulator-12-reconnected.png)

演示后端尚未提供研究者资料访问接口。APK 发起后实测完成的是使用真实模型回执的缓存任务。手机新建任务触发新增模型调用、活动任务取消以及模型运行中故障的手机操作尚待实测。付费资源与真机均未用于本次测试。
