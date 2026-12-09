# 共享社交环境阅读器

仅加载公开public.json，人物数和记录统计从实际文件计算，不显示私有真值或关系表。保留Home/Full、一跳公开来源、完整评论、全文检索及记录定位链接。搜索c01等人物ID前缀可快速定位生活圈。

构建：`python build_viewer.py --source <public.json> --dist built`。本目录dist是源模板；built是可直接发布的结果，offline.html可离线阅读。不得把仅含计划角色的文件包装为已完成300人全文。
