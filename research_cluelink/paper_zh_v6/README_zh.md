# 中文 ACL 研究工作稿与完整 TeX 工程

本工程承载本轮实际开发实验。正文使用ACL官方`acl.sty`与`acl_natbib.bst`，两份样式保持原字节；中文通过XeLaTeX字体配置支持。没有附录。它是研究工作稿，不是已达到投稿证据强度的结论。

## 文件

- `main.tex`：可直接编辑的完整原生LaTeX正文。
- `references.bib`：文中已核对的文献条目。
- `manuscript.md`：经过独立阅读和科学核对的文字稿；如只编辑TeX，无需重新运行Markdown转换。
- `figures/`：两张原创方法示意的PDF、SVG与预览PNG。编译只需PDF；它们不表示实测提升。
- `scripts/build_local.py`：离线编译，不改系统TeX文件。
- `scripts/typeset_from_markdown.py`：从有编号表/图注的稿件生成TeX；转换会更新`main.tex`，不要用它覆盖仅在TeX中做的文字修改。
- `scripts/make_figures.py`：重建图示的绘图源代码。
- `REVIEW_NOTES_zh.md`：实际模型阅读、修订与检查范围。
- `BUILD_VERIFICATION.json`、`SOURCE_MANIFEST.json`：最终构建及源文件校验记录。

## 编译

在此目录执行：

```bash
python scripts/build_local.py
```

需要Python、可用的XeTeX/XeLaTeX、BibTeX、xdvipdfmx、kpsewhich，以及Noto Serif/Sans/Mono CJK SC、DejaVu Sans字体；西文字体使用Nimbus Roman，若系统没有对应字体文件则回退到TeX Gyre Termes。脚本在最小TeX环境中按需生成本地格式与字体映射，文件放在`build_runtime/`，不依赖网络。工程附有当前排版使用的xeCJK/ctexhook支持文件，保留其原始版权与许可头。

若修改Markdown，先运行：

```bash
python scripts/typeset_from_markdown.py manuscript.md
python scripts/build_local.py
```

Markdown转换额外需要Pandoc；重画图示额外需要Matplotlib、PyMuPDF和Noto CJK字体。`main.tex`与图示PDF已提供，所以只重编论文不需要Pandoc或Matplotlib。

本次交付在单独的干净目录中从源文件重新编译，并核对页面和渲染内容。PDF生成时间等元数据可能改变字节哈希；不将成功编译或相同版面当成科研有效性的证明。

## 实验和恢复

实验结果、生成依据、当前章程和执行任务书位于上级`development_v2/`。正文只使用实际运行结果；正式确认、多模型与人工核验、授权真实静态材料验证仍保留明确边界。原始私有世界与隐藏答案不在论文工程中。原始候选稿、首次模型阅读、修订和失败检查记录另在私有检查点保留。
