# TRACE–V10 开发成果

本次公开快照包含研究程序、实验汇总、论文 LaTeX、PDF、表格和矢量图。研究在完全虚构的可导航环境中进行，正式测试仍处于锁定状态。

- [中文论文 PDF](../../artifacts/paper/v10/manuscript/v10_manuscript_zh.pdf) · [实验章 PDF](../../artifacts/paper/v10/manuscript/v10_development_zh.pdf) · [LaTeX 主稿](../../manuscript/v10_manuscript_zh.tex)
- [公开实验汇总 JSON](../../artifacts/paper/v10/public_results.json) · [表格和矢量图](../../artifacts/paper/v10/manuscript) · [C2 配对区间 SVG](../../artifacts/paper/v10/manuscript/open_occurrences_effects.svg)
- [逐页择源](../../scripts/v10_interaction_channels.py) · [开放场次](../../scripts/v10_open_occurrences.py) · [正文长度对照](../../scripts/v10_reading_length.py) · [实验控制器](../../scripts/research_controller.py)

## 主要结果

- 四组同预算择源中，全结构和去结构全文各取得 3 项新证据，显式互动索引取得 4 项。显式索引相对全结构平均每组多 0.25 项，95% 区间为 [0, 0.75]，差异集中在一组。下一批可见去向预检中，只有一组的盲选入口具有更高取证上界，配对条件没有达到派发门槛。
- 八组开放场次中，直接两读找回 23 场、分层证据找回 24 场、平坦证据找回 23 场，额外记录分别为 0、4、1 场。三法均找回全部 30 项可证到场或职责。分层相对直接的盲评完整记录 F1 差为 −0.050，95% 区间为 [−0.110, 0.007]。
- 正文长度干预两臂均报告 11 项严格有据目标事实，均有 3 项未过严格评估。三个末步对照中，有一组出现两项取证差。
- 本检查点新增 126 份真实模型回执，V10 累计 666 份归档回执均通过原实验环境的离线复算。本次增量费用为零。实际实验读者为 GPT-6.1 Terra medium。

## 用公开文件编译论文和运行测试

安装 `requirements.txt` 中的 Python 依赖。公开版本的已附表格和图由冻结汇总生成，使用包含 CTeX 的 TeX Live 和 `latexmk` 可重新编译。以下命令从仓库根目录运行。

```sh
python -m unittest discover -s tests -q
TEXINPUTS=.:artifacts/paper/v10/manuscript: latexmk -xelatex -outdir=build manuscript/v10_manuscript_zh.tex
```

公开仓库可验证已附表格、图、论文构建和独立的程序测试。原始模型答卷、具体评分参考、私有输入和订阅凭据均留在原实验环境，因此逐份回放和重新派发需要有权访问封存材料的环境。论文呈现的是开发证据，跨作者泛化、正式端到端验收和经授权的真实静态验证仍待完成。
