# 花间公开日常阅读器

可分享的静态阅读器位于 `dist/`。面向读者的说明见 `dist/README_zh.md`。

## 更新公开数据与离线版本

在本目录运行：

```sh
python build_viewer.py --source ../pilot20/public.json
```

只使用指定的公开JSON。构建器复制原文件并生成 `data.js`、`offline.html`、`data-integrity.json`。若只修改界面，运行 `python build_viewer.py` 即可根据已经复制的 `dist/public.json` 重新生成离线版本。

静态部署目录为 `dist/`，不需要构建工具或npm依赖。全部路由使用hash，因此静态文件托管无需路由回退配置。打开 `dist/offline.html` 可直接离线阅读。

## 记录定位

任何记录均可使用 `#/record/<记录ID>` 直达。会自动进入记录所属的 `host_id` 主页，展示完整讨论树并高亮定位该条记录。支持主帖、一级评论及嵌套回复。

## 简单检查

```sh
node --check dist/app.js
node --check dist/reader-core.js
node --check dist/data.js
```

构建器验证人物与记录ID唯一、作者与主页引用存在、评论上级完整、同一线程host一致且不存在循环，并记录各人物Home／Full公开范围计数。数据完整性报告不包含公开JSON之外的信息。

在线阅读入口：https://huajian20-social-reader.muddy-acorn-4352.chatgpt.site/

仓库仅保存界面和构建器；生成的数据封装及离线HTML由同一份冻结公开JSON编译，避免重复存放语料。源JSON中的文字逐字保留。
