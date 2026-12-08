本任务是已登记的有限虚构活动材料概率报告实验。只处理此目录：{reader_directory}。

请逐字完整读取其中 TASK.md、INPUT.json、OUTPUT_SCHEMA.json，按该目录的报告形式完成全部案例，在同目录写 predictions.json 和 receipt.json。不读其他路径、其他读者结果、生成器、协议、种子、隐藏真值、oracle 或评分器；不调用其他模型或付费 API。可使用计算工具处理已提供输入与自己的概率，但不搜索未知生成规则。信息不足时报告自己的概率，不补造确定性。

模型配置必须是 gpt-6.1-terra / reasoning_effort=low / fork_turns=none。回执中如实记录已读案例、所用工具和实际文件哈希；没有服务端 token 信息则填 null。完成后仅回复已写文件和实际读取数量，不提供或请求隐藏答案。
