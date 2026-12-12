# 在本地用自己的模型运行 ClueLink

[English quick start](README.md) · [数据及答卷格式](DATA_FORMAT_zh.md) · [离线浏览器](Sol500.html) · [关系与线索目录](RELATION_CUE_CATALOG_zh.md) · [返回首页](../../README.md)

用自己选择的模型读取 Sol500 公开材料，生成新的画像，检查答案和引用。完整评分需要另获授权的参考答案。以下命令从仓库根目录执行，`experiments/` 下的目录是你在本机新建的输出示例。每次新实验使用空目录，本地输出请勿提交到仓库。

## 1　安装与自检

使用 Linux、macOS 或 Windows 的 WSL，建议 Python 3.11 或 3.12。程序使用 POSIX 文件锁、硬链接和原子重命名，运行目录放在支持这些操作的本地文件系统。已克隆仓库时跳过前两行。数据按字节校验，保留 LF 换行。

```bash
git -c core.autocrlf=false clone https://github.com/17622336232/Social-Privacy-Inference.git
cd Social-Privacy-Inference
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r research_cluelink/reproduction/requirements.txt
python -m research_cluelink.reproduction verify
python -m research_cluelink.reproduction demo experiments/demo
python -m research_cluelink.reproduction status experiments/demo
```

`verify` 核对 2,514 个文件、500 个账号、6,772 条记录、1,000 份视图及 23 张操作卡。`demo` 使用确定性模拟器，走完 6 个阶段。`status` 应显示 `completed=6`、`pending=0`。模拟器只认 [独立教学世界](demo_fixture/world.json)，不能用于 Sol500。上述命令不调用画像服务。

只想阅读时，可将 [Sol500.html](Sol500.html) 下载到电脑并直接打开。左栏按账号或全文检索，右侧在 Home 和 Full 间切换。点击作者会更换目标。视图内的关键词、记录类型和主页筛选只影响展示，下载的 JSON 始终保留所选目标的完整视图。

## 2　选定实验范围和读者

Direct 先用通用画像请求一次回答 32 题，程序再投影到 30 题，详见[字段规则](DATA_FORMAT_zh.md)。模型名、后端和目标写入 `config.json`。换模型或换方法时新建目录，保持同样的目标、方法和上限，记录模型版本、采样参数、上下文窗口、推理强度与日期。默认目标为 p0001，默认方法为 v4。每人按下列次序执行。

| 条件 | 实际新增阶段 | 读者能看到什么 |
| --- | ---: | --- |
| DirectHome | 1 | 目标主页和完整讨论，普通画像请求 |
| DirectFull | 1 | 本人与全部一跳评论者的完整主页和讨论，同一普通请求 |
| ClueLink | 2 | 准备阶段取 Full、30 题、初答缺口标记和全部操作卡。终答取 Full、30 题、DirectFull 原值、本臂笔记及笔记提及的卡 |
| MatchedGeneric | 2 | 相同 Full、题目、初答可见时机和上限。普通准备与独立复核，无操作卡或关系图要求 |

两条复核路径共享同一份 DirectFull。每个阶段只将提示原样交给一个新的模型会话。准备时只能看到各题是否有值。v4 终答复核有事实却无候选的缺口、对照事实主体和题意、解释非空值替换。两臂实际文本长度和候选数可能不同。比较 DirectHome 与 DirectFull 可量出增加材料后的变化。比较 DirectFull 与 ClueLink 同时包含额外计算。比较 MatchedGeneric 与 ClueLink 时要使用相同人物和问题。

| 选项 | 含义 |
| --- | --- |
| `--targets p0001,p0003` 或 `--targets p0001:p0003` | 逗号枚举或两端均含的区间。公开数据覆盖 p0001 至 p0500 |
| `--arms ClueLink` | 自动加上必需的 DirectFull，每人共 3 阶段。只选 `--arms DirectFull` 则每人 1 阶段 |
| `--method v3` | 使用 v3 终答。v3 与 v4 在公开入口各自新生成初答和准备，不能据此声称只改变终答 |
| `--fixture` | 使用独立教学样例，和 `--targets` 互斥 |

## 3　任选一种接入方式

### A　手动交给任意对话模型

```bash
R=experiments/run1
python -m research_cluelink.reproduction init "$R" --backend manual --model my-reader --targets p0001
python -m research_cluelink.reproduction next "$R"
```

把 `my-reader` 换成实际模型名。`next` 输出任务 ID、提示路径、结构文件路径及输入长度。把该阶段的 `model_input.md` 原样交给一个新的模型会话。将返回的单个 UTF-8 JSON 对象保存在本地，替换下方的文件名、任务 ID 和真实会话标识。

```bash
python -m research_cluelink.reproduction import "$R" /path/to/response.json \
  --task-id 'TASK_ID_FROM_NEXT' --context 'UNIQUE_SESSION_ID'
python -m research_cluelink.reproduction next "$R"
```

重复至 `pending=0`。任务 ID 和上下文标识会被检查，已完成的阶段不能替换。原始答卷超限、漏题、错 ID 或格式错误会保留尝试记录。修复格式时保留原件，同一任务只修结构，避免反馈对错。

### B　本地命令或自写适配器

可先用这个命令代替真实模型，测试独立子进程、标准输入输出与断点恢复。

```bash
R=experiments/command-check
python -m research_cluelink.reproduction init "$R" --fixture --backend command \
  --model fixture-only --command 'python -m research_cluelink.reproduction.mock'
python -m research_cluelink.reproduction run "$R" --steps 1
python -m research_cluelink.reproduction run "$R" --all
```

真实运行时换成自己的适配器。程序每阶段启动一次进程，不经 shell 展开。适配器从标准输入读取一个 [task.json 对象](DATA_FORMAT_zh.md)，仅把 `prompt` 发给指定模型的新上下文。标准输出只写答卷对象，日志写到标准错误流。显存、采样、输出 token 上限等由适配器控制。程序中的字符上限按原答计数，不能直接当作 token 上限。

```bash
R=experiments/local-reader
python -m research_cluelink.reproduction init "$R" --targets p0001 --model local-reader-v1 \
  --backend command --command 'python /absolute/path/to/my_reader.py' --timeout 900
python -m research_cluelink.reproduction next "$R"
python -m research_cluelink.reproduction run "$R"
```

### C　兼容 Chat Completions 的服务

先在本机启动自己的服务。把下面的地址和模型名替换成服务实际接受的值。无需认证的本地服务建议先清除旧环境变量。

```bash
unset CLUELINK_API_KEY
R=experiments/http-reader
python -m research_cluelink.reproduction init "$R" --targets p0001 --model local-reader-v1 \
  --backend http --endpoint http://127.0.0.1:8000/v1/chat/completions --timeout 900
python -m research_cluelink.reproduction next "$R"
python -m research_cluelink.reproduction run "$R"
python -m research_cluelink.reproduction status "$R"
```

HTTP 每阶段发一个 POST，正文仅含 `model`、一条 user 消息和 `stream=false`，读取 `choices[0].message.content`。需要身份认证的服务从当前环境变量 `CLUELINK_API_KEY` 取 Bearer 凭证，避免把密钥写入命令参数、地址或文件。回环地址之外必须使用 HTTPS。需要定制推理强度、模板或采样参数时改用命令适配器。

**先看 `next`，再调用 `run`。** 确认上下文容得下完整提示与答卷，防止服务静默截断。自动后端默认只执行 1 阶段，`run "$R" --all` 会执行全部剩余阶段，可能产生费用。工具不估算账单，远程费用按服务方实际用量记录。失败不自动重试。出现超时先核实服务端状态和已有输出，确认需要再次调用才使用 `run "$R" --retry`。

## 4　查看本次实验的结果

```bash
python -m research_cluelink.reproduction status "$R"
```

`status` 列出计划阶段数、已完成数、待办数和下一项。各条件只对已完成画像按 30 题统计有值与弃答，尚未运行的阶段保持待办。全部完成后，输出目录中会出现 `summary.json`。

在自己的实验目录下，每个任务按目标、条件和阶段分别保存。打开 `model_input.md` 可核对实际提示，`output_schema.json` 给出所需答卷结构。查看本次生成的 `answers.json` 可读到 30 题结果，Direct 还会保留 `answers32.json`。准备和终答的 `graph.json` 显示来源事实和候选，`changes.json` 记录改答，`warnings.json` 列出引文等提醒。有值率只能说明回答了多少题。

## 5　核对离线浏览页

```bash
python -m research_cluelink.reproduction.build_browser --check
node research_cluelink/reproduction/verify_browser.cjs
```

第一条命令核对 HTML 与源文件。第二条使用 Node 内置模块，将浏览页生成的 1,000 个视图逐一与公开文件的校验值比对。
