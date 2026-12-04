# ACL 中文排版依据

- 使用 acl-org/acl-style-files 的官方 article[11pt] + acl[review] 双栏样式。acl.sty 与 acl_natbib.bst 来自已核验的官方模板提交 d5adc823ff0f80f98c80405ca0ab66c68e684409，文件未修改。官方 Unicode 示例明确支持 XeLaTeX/LuaLaTeX：https://github.com/acl-org/acl-style-files/blob/master/acl_lualatex.tex 。
- 本文件是中文研究工作稿，采用 XeLaTeX、xeCJK、Noto Serif CJK SC 正文、Noto Sans CJK SC 无衬线和 Nimbus Roman 英文字体。正文、标题、摘要及图注为中文；引用保留原论文书目。页边距、栏宽、正文字号和行距使用 ACL 默认值。
- 中文字体支持未改变官方 .sty/.bst。xeCJK 和 ctexhook 因本执行环境缺少而从官方 CTeX-org/ctex-kit 提交 9599832f18486e503eeeed23130210c0c451d8f1 的源文件用 DocStrip 提取，包版本分别 3.9.1 与 2.5.10。源文件和提取脚本一并保留。最新开发源码要求更新的 LaTeX 核心，故采用与本机 TeX 版本兼容的上述提交。
- 构建脚本在缺少全局 TeX 格式/字体映射的环境下建立本地运行缓存，不需要系统安装权限；普通完整 TeX Live 也可直接 XeLaTeX + BibTeX。字体文件由系统安装提供，不打包。
- 本地当前环境需显式 OpenType 字体路径以及 xdvipdfmx 的标准字体映射。build_local.py 复现这一过程；不存在将 PDF 页面拼贴为论文的步骤。
- 实际社交原文中的两个表情字符采用 DejaVu Sans 的黑白字形，保留原字符；系统须安装该免费字体。宽表按原生 tabularx 排版，不缩放正文页面。
- 框图的中文TTC字体直接经Matplotlib Type42导出时出现字形缺失；最终图由SVG文字路径转换为矢量PDF，标签完整保留，未使用整页栅格拼贴，也未将正文转为图片。
- 此中文版本用于研究讨论和执行交接；正式会议投稿语言、篇幅和当年政策须按最终 CFP 再核对。
