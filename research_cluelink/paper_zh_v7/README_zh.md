# 中文 ACL 研究工作稿 v7 与完整 TeX 工程

本工程从 v6 完整源工程复制，保留官方 ACL 样式、全部前导区、既有两张方法图和11条参考文献。v6 保持原样。v7 是当前构建证据的有限同步稿：新增 context03_r1 的320条真实文字验收、独立来源追溯及 context04 事前披露条件，区分前期圈级作者与后续局部作者，并加入冻结待检验的 ClueLink-v3。

前期 v2 的真实成绩、SocialClue 12类及68阶段／51最终输出／572重复判断均保留其原范围。Full 完整圈条件与原 S0/S1/S2 分开。context04 没有本批次实际原文或方法结果，正文第8.4节保留具体待填证据，不含预期成绩。没有附录。

## 文件与编译

`manuscript.md`和`main.tex`同步更新，`references.bib`保持原字节。`figures/`中的两张既有示意图及源资产仅复制，正文说明其前期流程范围；未运行重画图脚本。`REVIEW_NOTES_zh.md`给出本次证据增补及核查范围，`BUILD_VERIFICATION.json`和`SOURCE_MANIFEST.json`记录当前构建与源文件校验。

在本目录离线重建：

```bash
python scripts/build_local.py
```

若编辑Markdown，先运行：

```bash
python scripts/typeset_from_markdown.py manuscript.md
python scripts/build_local.py
```

转换会覆盖原生TeX正文；仅在TeX中修改后不要再用旧Markdown覆盖。新增表插入构建节后，旧表顺延；转换脚本只相应将概念表列宽规则由表8改为表9。

依赖为Python、Pandoc（仅Markdown转换需要）、XeLaTeX、BibTeX、xdvipdfmx、kpsewhich以及Noto CJK字体。构建脚本只使用本地TeX与字体，在build_runtime中生成本地格式和映射，不改系统TeX文件，不访问网络。已有完整原生TeX与图PDF时，不需要Pandoc或绘图工具即可编译。

## 本次交付状态

科学状态为PRE_SUBMISSION_DRAFT，风格状态为STYLE_LIMITED。本次是已完成证据的有限同步及实际离线构建；新版全稿的最终独立科学审阅和逐页视觉核验由主控接续，不能沿用v6的全稿阅读或视觉记录冒充v7已通过。具体实际构建页数与警告见BUILD_VERIFICATION.json。

当前公开源码、协议、验收及中文执行任务书位于上级development_v3_context；前期实验与词表位于development_v2。私有世界、隐藏答案、原始私有审核和凭据不在本工程中。

## 后续独立审查与发布核验

新版候选已由独立新会话实际全文审查并逐页查看17页渲染，0项阻断、2项注记；见INDEPENDENT_REVIEW.json。核对限于本次公开证据同步、旧表迁移与指定PDF，未重新执行旧模型实验或认证正式投稿。主控另实际查看新增证据页与带有字距注记的页面。BUILD_VERIFICATION.json保留修订者当时记录；后续干净目录重建与发布包核验另见RELEASE_VERIFICATION.json。

方法运行内容保持事前冻结原字节，早期status字段仍描述最初提案状态；后续冻结状态以协议及冻结清单为准，不通过改写运行内容来消除该元数据历史。
