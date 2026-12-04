# 中文论文与原生 ACL TeX 源文件

## 阅读顺序

`main.pdf` 是中文完整工作稿，`manuscript.md` 是同一正文的可编辑文本，`main.tex` 是可独立编译的原生 LaTeX。正文包括数据构造、三视图、SocialClue、ClueLink、已执行先导、待执行主实验、相关工作与结论；没有附录。

**实测状态：** 先导三方法均恢复 10/28 个字段，另外 18 项弃答，没有 ClueLink 净增益。10 项支持由 8 项本人直接表达和 2 项雇主组合构成。摘要、引言按研究构思保留预期主结果写法，首个脚注明确标注；正式主实验尚待执行，不能把预期句作为已观察结论。

## 普通 TeX 环境编译

需要支持 XeLaTeX 的完整 TeX Live、BibTeX，以及 Noto Serif CJK SC、Noto Sans CJK SC、Noto Sans Mono CJK SC、DejaVu Sans 字体。英文使用 Nimbus Roman，系统无该字体路径时使用 TeX Gyre Termes。

```bash
xelatex main.tex
bibtex main
xelatex main.tex
xelatex main.tex
```

在 Overleaf 导入时，将编译器设为 XeLaTeX；字体和包需要在该环境可用。模板主文件是 `main.tex`。

## 本次环境的离线重建

在源文件目录运行：

```bash
python scripts/build_local.py
```

脚本使用已安装 TeX 和字体；若全局缺少格式或字体映射，只在 `build_runtime/` 生成本地缓存，随后依次运行 XeLaTeX、BibTeX 和 PDF 驱动。不联网、不更改系统安装。构建清单记录源码、官方样式和 PDF 哈希。

## 从 Markdown 更新排版

常规内容修改可直接编辑 `main.tex`。若继续使用同一 Markdown 工作流，还需 Pandoc：

```bash
python scripts/typeset_from_markdown.py manuscript.md
python scripts/build_local.py
```

两个框图已提供为文字轮廓化的矢量 PDF，编译时无需重新生成。修改框图时可运行 `python scripts/make_figures.py`，需要 Matplotlib、PyMuPDF 和对应中文字体。脚本将文字转为矢量路径以保持中文标签完整；它们是本研究的流程示意，不是性能图。

## 文件结构

| 文件 | 用途 |
|---|---|
| `main.tex`、`manuscript.md` | 最终正文；TeX 与 Markdown 的科学内容一致 |
| `references.bib` | 已核验引用的书目信息 |
| `acl.sty`、`acl_natbib.bst` | 官方 ACL 样式，原文件未修改 |
| `figures/*.pdf` | 两幅原创中文矢量流程图 |
| `scripts/` | 排版、框图生成与离线编译 |
| `xeCJK.sty`、`ctexhook.sty`、`xeCJK.cfg` | 本地中文支持依赖 |
| `vendor/` | 对应 CTeX 官方源码与提取脚本，保留来源与许可 |
| `TEMPLATE_NOTES_zh.md` | 模板提交、字体选择和中文适配说明 |
| `REVIEW_NOTES_zh.md` | 本版审阅与实际版面检查范围 |

源文件包不包含论文引用的原论文 PDF、实验私有真值、种子、作者包或模型访问凭据。实验与数据的执行入口在仓库 `research_cluelink/START_HERE_zh.md`。
