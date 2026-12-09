#!/usr/bin/env python3
"""Bounded prospective revision of ordinary events, never public language.

The v2/v3 constructors remain intact for historical reproduction. This v4
transform reads frozen recipes, reuses the already compiled knowledge projection,
and changes only ordinary event details and corresponding optional opportunities.
All actor objects, truth, relations, historical childhood/education events, field
schema and evaluation code are protected. It cannot process c01 or c02.
"""
from __future__ import annotations
import argparse
from collections import Counter
from copy import deepcopy
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import shutil

import generator
import world_builder as wb
import expand_design as v2
import validate_design

CIRCLES = tuple(f'c{i:02d}' for i in range(3, 15))
OPTIONAL = '这是一次可选的日常发言机会。可只谈本人当时在意的一点，也可不发；无需交代全部背景或复述事件。'

# Private events specify different actions/problems/results. These are not post
# templates. Catalog entries never contain question IDs or desired disclosures.
STAGE = {
 'dorm': [
  ('晾晒位置', '洗过的床单还没干，双方把晾衣位置腾开并分别记住自己的衣夹；没有交换床位'),
  ('物品误拿', '两只外观相近的饭盒放到一起，一人先核对盒盖，另一人取回自己的餐具'),
  ('取件回来', '一起取回的包裹外箱堆在进门处，一人拆开自己的那件，另一人把空纸箱压平'),
  ('安静时段', '一人想早睡而另一人还要听课程录音，双方商量后改用耳机并调暗个人灯光'),
  ('门口雨水', '雨伞滴水把门口弄湿，一人先擦地，另一人找来空盆集中放仍在滴水的伞'),
  ('床边小物', '床边掉下一枚纽扣，两人借着手电找到它并把散落的针线收回盒子'),
  ('清洁工具', '公用扫帚的柄松了，两人检查后先换用另一把，随后把待修那把放到不会绊脚的位置'),
  ('水杯归位', '洗过的杯子都挤在沥水架边上，两人分别取走自己的杯子，留下通风的位置'),
  ('通风商量', '窗边有风吹动纸张，两人把各自物品收好后，约定离开前由最后一人检查窗户'),
  ('出门忘物', '一人走到门口才发现忘带笔袋，另一人当面递过来，随后各自去上课'),
  ('收回床单', '一人回得晚，另一人只帮忙把已干的床单收到干净袋里；本人回来后再自行铺好'),
  ('插线整理', '两条充电线绕在椅脚上，两人拔下各自设备，把线分开后重新固定到各自一侧'),
 ],
 'room': [
  ('冰箱一格', '剩菜盒挤住冰箱的一格，两人分别认领自己的盒子，把要尽快吃的移到前面'),
  ('漏水报修', '厨房水龙头接头缓慢滴水，一人拍下位置，另一人先在下面放盆，随后一起联系房屋维修'),
  ('电费核对', '新一期电费到了，两人对照缴费记录确认前次是否已付，然后各自转好本期分摊'),
  ('门锁电池', '门锁提示电量偏低，一人核对型号，另一人从屋里找出备用电池，当面试了开关'),
  ('错拿快递', '送到门边的两份小件包装相似，两人核对姓名后换回各自的一份'),
  ('雨天晾衣', '晾在外面的衣物遇上阵雨，两人先收进屋，再分别挪到各自能接受的位置'),
  ('水槽堵塞', '洗菜后的碎叶卡住滤网，一人清理滤网，另一人把菜盆里的水分几次倒掉'),
  ('客厅杂物', '临时搬进来的空箱挡住了通道，两人量好可用的角落，把箱子折平后靠墙放好'),
  ('调味料认领', '厨房里几袋开封调料不好区分，两人分别认领，只有确实共用的留下单独一盒'),
  ('共同物资', '洗洁精快用完了，两人查看家里余量，顺路的人带回一瓶，另一人收好购物小票'),
  ('晚归轻声', '一人次日要早起，双方提前商量当天晚归时只用走廊小灯，鞋子留在门边换好'),
  ('清扫一角', '沙发下滚进去一只瓶盖，一人挪开小边几，另一人用长柄工具取出并顺手扫了那一角'),
  ('送修预约', '小家电需要送修，两人核对谁能在约定时间留家，把等待范围写进当天安排'),
  ('布帘清洗', '公共区域布帘到了要清洗的时候，两人先取下挂钩，各自负责冲洗和晾开的一部分'),
  ('饭菜错时', '两人做饭时间临时错开，一人把已洗好的锅留给另一人，用完后各自收拾自己的部分'),
  ('进门坐凳', '进门换鞋的小凳松动，两人先把它移开提醒彼此，之后核对螺丝是否能重新拧紧'),
 ],
 'unit': [
  ('钥匙交接', '周转住处的公共储物间钥匙需要交还，一人确认挂钩位置，另一人把交接时间写到现有记录上'),
  ('被褥晾晒', '利用白天空档晾被褥，一人先腾出晾架，另一人回来时把已干的那床收妥'),
  ('公共水壶', '公用水壶底部积了水垢，两人商量好清洁时间，清洁期间各自用自己的杯子取水'),
  ('收纳柜门', '公用收纳柜的门合不上，两人把卡住的纸袋取出，随后分别整理自己的那一格'),
  ('晚班照明', '一人回来时另一人已休息，双方试了门边小灯的位置，确保进出时看清鞋和门槛'),
  ('临时检修', '住处收到公共设施检修通知，两人核对当天要取用的东西，先将各自必需品拿出来'),
  ('共用洗衣', '洗衣机前一轮结束后无人及时取衣，一人联系到同住者，另一人腾出干净盆供其自行转移'),
  ('换鞋区域', '几双工作鞋带进来灰土，两人先清扫门边，再把各自鞋子排到不挡通道的位置'),
  ('窗帘遮光', '休息时窗帘中间透光，两人试着调整挂扣；只改变住处遮光，没有调整任何人的班表'),
  ('公共晾架', '折叠晾架的一处支撑没扣好，两人展开检查后扣紧，并把重物移到更稳的一边'),
  ('早餐加热', '两人同一时段要热早饭，一人先加热容易凉的那份，另一人先装好自己要带的水'),
  ('借还工具', '住处的一把螺丝刀用后需要归还，一人找回工具，另一人核对工具盒空位后一起收好'),
 ],
 'coworker': [
  ('材料版本', '两人手中的同一份工作说明版本不同，先核对日期，只把各自实际负责的那页更新'),
  ('物资借还', '一件共用物品用完后没有归位，一人询问去向，另一人在现场找到并补上归还记录'),
  ('纸件受潮', '带来的几张工作纸件受潮卷边，两人先摊开晾干，再把自己负责的内容另记在干纸上'),
  ('临时等候', '原定开始时间推迟，两人各自先处理手头可以独立完成的小部分，未擅自替别人确认工作'),
  ('标签不清', '两盒材料的手写标签不好辨认，一人核对来源，另一人只将确认过的一盒重新标清'),
  ('重复记录', '例行记录里同一行出现两次，两人对照实际办过的事情核对，保留原记录并注明重复原因'),
  ('少带附件', '一份工作材料少带了附件，一人确认需要哪页，另一人回到原处取来，双方分别继续原任务'),
  ('摆放避让', '共用通道被临时堆放的箱子占窄，两人分别把自己负责的那几件移回合适位置'),
  ('确认数量', '交接的一小批物品数量与随附纸条差一件，两人现场再数，发现最后一件留在外箱夹层'),
  ('预约更改', '一个普通工作预约临时改时，两人核对各自能到场的时间，修改自己负责的安排'),
  ('操作提醒', '一人在日常操作中漏看一项准备事项，另一人当面提醒；本人补做后继续，没有发生事故'),
  ('整理收尾', '当天共同使用的区域需要归整，两人各收回自己的材料，留下下一次使用必需的空位'),
 ],
}
PET = {
 '猫': [
  ('清洗食盆', '食盆外沿粘了少量食物，先把猫安置在一旁，洗净擦干后再放回原位'),
  ('梳毛', '梳毛时只梳了一小会儿，猫不愿继续就停下，把刷下的毛收进垃圾袋'),
  ('猫砂清理', '铲砂时发现垫子上带出不少砂，先清理盆里，再把地面和垫子分别扫净'),
  ('收起绳线', '猫把露在外面的抽绳当玩具拨弄，照料者把不用的绳线收进柜中，留下原来的安全玩具'),
  ('更换水碗', '水碗被碰到洒了水，先擦干地面，再换到平稳的位置并补上清水'),
  ('晾晒窝垫', '猫窝的可拆垫洗后晾着，照料者先放一块干净备用布，晚上再收回已干的垫子'),
  ('检查外出包', '准备给外出包做日常清洁，检查拉链和提手后把包敞开放好，让猫自行熟悉'),
  ('整理玩具', '把滚到柜底的小玩具取出来，检查是否破损，收起已经散线的那一个'),
  ('擦拭脚印', '猫踩到刚擦过的湿地面留下脚印，照料者等它离开后重新擦干那一片'),
  ('补充抓板', '旧抓板使用后散下许多纸屑，清理碎屑并把备用抓板放到原来的位置'),
  ('体重记录', '照料者在日常照护时量了一次体重，记下结果供以后对照，没有据此作健康诊断'),
  ('纱窗检查', '开窗通风前检查纱窗锁扣，发现一处没扣紧，关好后才让猫回到房间'),
  ('小袋分装', '把已开封的日常猫粮分装到干净密封容器，保留原袋批次标签并擦净周围碎屑'),
  ('餐垫防滑', '食盆垫在吃饭时滑动，照料者擦干垫底并放平，下一次再观察是否稳当'),
  ('窗台留空', '猫常去的窗边堆了纸盒，照料者移走纸盒，确认窗户关好后留出原来的位置'),
  ('清洁掉毛', '收拾常坐的椅垫时发现不少猫毛，照料者用粘毛工具清理，再把用过的部分卷好丢弃'),
 ],
 '狗': [
  ('擦干脚掌', '日常外出回来后擦干脚掌和门边水迹，等毛巾晾好再收起'),
  ('牵引带检查', '出门前查看牵引带扣环，发现缠绕后先理顺，再按平常路线外出'),
  ('清洗食碗', '食碗底部残留了一点食物，清洗后擦干，把饮水碗重新补满'),
  ('梳理毛发', '在狗愿意配合的时候梳了一小段毛，随后停下让它休息并收走浮毛'),
  ('清洗垫子', '狗常睡的垫子需要清洗，先换上备用垫，再将洗好的那块摊平晾开'),
  ('玩具整理', '查看常用玩具，把明显破损的一件收起，其余擦拭后放回原来的篮子'),
  ('出门用品', '补好外出用的拾便袋和纸巾，确认袋扣能闭合后把小包装到牵引用品旁'),
  ('平静等候', '准备出门时狗过于兴奋，照料者先等它平静，再扣好牵引带开门'),
  ('门边清理', '外出用品散在门边，照料者归拢牵引绳和毛巾，留出换鞋走动的位置'),
  ('水盆摆放', '饮水盆旁地面经常湿，照料者洗净原有垫子并重新铺平，未限制饮水'),
 ],
 '金鱼': [
  ('玻璃水痕', '擦去鱼缸外壁的水痕，观察鱼活动后把清洁布单独晾开'),
  ('部分换水', '按平常照料习惯准备好适用的新水，分次换掉部分旧水并把溅水擦净'),
  ('投喂观察', '照料者按原有少量投喂习惯喂食，观察是否吃完，把饲料收回干燥处'),
  ('清理外滤', '例行检查过滤设备外部的堵塞和响声，清理可处理的部分后确认水流恢复'),
  ('缸边杂物', '鱼缸旁放了容易碰倒的杂物，照料者挪走它们，把缸盖重新放稳'),
  ('饲料防潮', '检查饲料容器的密封和干燥情况，擦干盖沿后盖紧，未更改平常喂养量'),
  ('温度记录', '室温变化时查看鱼缸温度并记下来，调整的是观察安排，没有贸然加药或大量换水'),
  ('灯光时段', '整理鱼缸旁的定时照明设置，核对开关时间后保留稳定的昼夜安排'),
  ('捞出落叶', '缸内水草有一片脱落叶，照料者轻轻捞出，再查看是否有其他明显碎屑'),
  ('备好工具', '把换水用的小桶和软管洗净晾干，单独放回原处，避免与家务用品混用'),
 ],
}
LEISURE = {
 '烘焙': [
  ('面包发酵', '做小餐包时先观察面团状态，等到合适再整形，留下两个不太齐整的圆形'),
  ('蛋糕脱模', '烤好的小蛋糕冷却后才脱模，边上粘下一点碎屑，清洗模具花了额外工夫'),
  ('苹果馅饼', '给苹果馅饼铺面皮时边缘不够长，重新擀开一小块补齐，再留出蒸汽孔'),
  ('牛奶布丁', '试做一份牛奶布丁，分到两个小杯后放凉，冷藏定型后才取出自己留的一杯'),
  ('咸味司康', '称好面粉后才发现葱粒还湿，把葱粒吸干再混入，成品只做成少量咸味司康'),
  ('肉桂卷', '卷面团时馅料散了一些，清理台面后分切，最后一只明显小于前面几只'),
  ('模具整理', '准备开烤前整理模具，发现常用的一只仍没干，换成小模并缩小这次份量'),
  ('披萨面团', '把披萨面团拉开时中心偏薄，重新推匀再铺自己已有的配料，留下不规则的边'),
  ('吐司切片', '烤好的吐司充分放凉后才切片，切到最后两片厚度不一，分装时单独留出来'),
  ('酸奶玛芬', '搅拌玛芬面糊时留意不搅太久，纸杯装得深浅不同，出炉后先观察差异'),
  ('黄油软化', '原本想立即做点心，黄油还太硬，于是先处理别的家务，等软化到合适再继续'),
  ('蛋液刷面', '给面包刷蛋液时有一点滴到烤盘边，入炉前先擦掉，剩余蛋液另作熟食使用'),
  ('南瓜面包', '蒸好的南瓜含水较多，分次加入面粉，揉好后记下这次大概用量'),
  ('可可卷', '给可可卷抹馅时靠近末端留白不足，卷起后挤出一点，切开时先处理那一头'),
  ('燕麦小饼', '把燕麦糊分成不同大小的小团，放凉后比较脆度，记录下次需要统一份量'),
  ('备料清单', '翻看想做的配方，核对现有材料后只选一项能完成的，其他想法暂留到下次'),
 ],
 '阅读': [('重读开头','读到后半段发现忘了前面的一个人物，翻回开头重读几页'),('短篇停顿','读完一篇短篇后先停了一会儿，没有接着开下一篇'),('纸条书签','原来的书签找不到了，用手边纸条夹住读到的位置'),('段落摘记','读到一个想回看的段落，只记下页码和一句自己的疑问'),('阅读地点','在家中换到另一处坐着阅读，发现光线合适但旁边有声响'),('借书归还','把借来的书翻到记号页确认已读完，合上书准备按原约定归还')],
 '看电影': [('中途暂停','看电影时暂停去做饭，回来后先回看几分钟接上情节'),('片尾音乐','电影结束后继续听完片尾音乐，再关掉播放设备'),('重看片段','重看以前看过的一段电影，注意到一个先前忽略的小动作'),('字幕调整','开片后发现字幕显示太小，调好位置和大小再继续'),('选片犹豫','翻了几部一直想看的片子，最后只选一部适合当天心情的'),('观后散步','看完电影后出门短走了一圈，回来才整理留在桌上的杯子')],
 '听音乐': [('顺序播放','把平时随机听的一张专辑按原顺序听了一遍'),('耳机线','听音乐前花了片刻理开耳机线，之后坐着听了几首'),('旧曲重听','听到一首许久没放的曲子，重新听完后把它留在列表里'),('低音量','做家务时把音乐调低，忙完才坐下来听清后半段'),('播放列表','把列表里重复保存的几首合并，只留下自己还想听的'),('窗边听完','原本只想听一首，坐到窗边后又听完了同一张唱片的一面')],
 '听广播': [('错过开头','打开广播时节目已过开头，听了一阵才弄明白正在谈什么'),('信号位置','收听时有杂音，换到另一处摆放后声音清楚了一些'),('天气插播','听广播时插播了天气消息，顺手记住当天出门要带的东西'),('节目结束','一边整理衣物一边听，节目结束时还剩几件没有叠好'),('记下题目','听到一个感兴趣的话题，只写下名称准备日后找资料'),('旧节目','找回之前没听完的一期节目，从记得的位置接着听')],
 '下棋': [('复摆残局','独自摆出上次记住的一段残局，试了两种走法后收好棋子'),('数棋子','收棋时发现少一枚，最后从棋盘垫下面找到'),('慢看棋谱','照着棋谱慢慢摆棋，发现自己先前看反了一步'),('轮到等待','参与一局平常棋局时等了较久，后来轮到自己也没有急着落子'),('棋盘归位','擦净棋盘后把棋子分类装好，准备下次再用'),('推翻思路','原本以为有一条好走法，继续摆下去发现不通，退回前面重新看')],
 '养花': [('托盘积水','浇花后检查托盘，把多余积水倒掉并擦干边沿'),('转动花盆','观察窗边受光后小幅转动花盆，留下位置标记供之后比较'),('去除枯叶','清理盆边已经干枯的叶片，再把落叶集中装好'),('支撑枝条','一根枝条向一侧歪，找来合适支撑轻轻固定'),('核对土壤','没有按习惯马上浇水，先查看盆土状态再决定当天是否需要'),('清洗盆托','把空出的盆托洗净晾干，等干了再放回原处')],
 '手工': [('纸样修改','用废纸先试折尺寸，发现合拢时不齐，重新剪了一张纸样'),('线头收尾','做完一小段手工后处理线头，未完成的部分单独装袋'),('材料分类','把同类的小材料分盒收好，意外找到之前找不到的一片'),('接合练习','用边角料练了一次接合，第一遍松，拆开后重新试'),('配色取舍','把已有材料摊开比较颜色，最终少用一种，让配色简单些'),('工具清理','收工时擦净工具并清理桌上碎屑，留下半成品等下次继续')],
 '拼图': [('寻找边块','先把明显的边块挑出来，拼到一半才发现有块方向放反'),('同色误放','把一块相近颜色的拼片放错，过了好一阵才退回重找'),('暂存半幅','当天只拼出一小片区域，把未完成的部分平放盖好'),('分类收纳','按色块分装散片，发现这样整理本身就用了不少时间'),('缺口检查','盯着一个缺口看了很久，后来从另一堆里找到相合的一片'),('换处观察','离开桌边做完一件小事，回来换个方向看出了新的连接')],
 '摄影': [('光线等待','拍同一处日常景物时等光线变动，只保留自己更喜欢的一张'),('倒影取景','试着拍水面或玻璃倒影，移动位置避开自己的影子'),('整理存储','整理照片存储时删掉明显失焦的几张，留下待比较的一组'),('近处纹理','把注意力放在一处近处纹理上，试了不同角度才收起设备'),('雨后地面','在雨后拍了一小段路面，回家先擦干器材表面'),('重新构图','原本想拍宽一点，后来缩小取景只留一个自己在意的局部')],
}
SPORT = {
 '跑步':[('路线调整','出门后发现原先一小段路施工，改走附近可通行的路并缩短了距离'),('放慢速度','跑到一半觉得当天不适合加速，放慢节奏完成短一些的一段'),('收尾拉伸','跑完先慢走一会儿，再做平常习惯的收尾活动'),('系好鞋带','开始前重新系紧鞋带，把随身小物收稳后再出发')],
 '散步':[('小路折返','走到一条小路尽头才折返，途中停下来看看路边变化'),('临时带伞','出门时天气不定，带了伞却没有用上，回家把伞放回原位'),('避开人多','原路线人较多，转去附近安静一点的一段慢慢走'),('走完一圈','本来只想走一小段，最后按自己的节奏走完一圈')],
 '徒步':[('背包整理','出发前减掉不必带的东西，回来后发现背包确实轻了一些'),('路线标记','在熟悉路段确认一个容易错过的转弯，给自己留下简单记号'),('途中休息','途中找到合适位置休息，吃完自带的东西后收好垃圾继续'),('鞋底清理','结束后清理鞋底粘上的泥土，再把鞋放到通风处')],
 '骑行':[('轮胎检查','出发前检查轮胎和刹车，确认能正常使用后骑了平常的一段'),('临时绕路','原本准备走的路口不便通行，按现场情况改走更慢的一条路'),('停靠休息','骑到半程停下来喝水，找好位置停稳车后才休息'),('擦车收尾','回来后擦去车架上的灰水，随手把借出的打气筒放回原处')],
 '游泳':[('泳具晾晒','游完把泳具冲洗后分开放好，回家第一件事是晾开湿毛巾'),('慢一点游','这次只按自己舒服的速度游几趟，中间休息比平时久'),('换道等待','到泳道边先等前面的人拉开距离，再开始自己的这一趟'),('找齐物品','离开前核对泳镜和帽子，发现一件落在换衣处便回去取')],
 '羽毛球':[('拍线检查','开打前查看拍线和握把，整理好后先慢慢热身'),('捡球间歇','一段对打后把散落的球收起来，顺便停下喝水'),('风向影响','打球时风影响落点，调整站位后减少大力击球'),('提前收场','原计划打一会儿，发现当天体力一般就提早收拍')],
 '乒乓球':[('练习落点','把注意力放在控制落点上，几次没落到想去的位置就放慢动作'),('球拍清理','打完用平常的方法清理拍面，再把拍子收回套中'),('捡回滚球','球滚到边角，停下找回后重新开始，没有因此接着计分'),('短暂轮换','场边有人等候，完成当前这一小段便换人，自己先休息')],
 '拉伸操':[('腾出位置','先移开脚边杂物，留出能舒服伸展的一小块空间'),('放慢动作','练习时发现一个动作不够熟，放慢并减小幅度'),('短段练习','当天只完成一小段平常练习，结束后就去处理其他安排'),('整理垫子','练完擦净垫子，等干了再卷起来收好')],
}
# Skills remain the person's actual declared activities. No new credential,
# employer, schooling or long-term hobby is introduced by a small exercise.
SKILL_ACTIONS = {
 '中式烹饪':[('火候调整','试做一小份菜时分两次下料，比较先后顺序对口感的影响'),('备菜顺序','先把需久煮的食材处理好，再切其他配菜，收尾时洗掉砧板上的余料'),('份量缩小','按已有做法缩小份量，发现调味也需要跟着调整')],
 '摄影': LEISURE['摄影'], '植物养护': LEISURE['养花'], '手工制作': LEISURE['手工'],
 '图形排版':[('边距调整','检查一页练习稿的边距，把挤在一处的元素重新排开'),('字号试读','把同一份练习材料缩小查看，发现标题清楚而注释过小'),('导出检查','导出后再打开查看，发现一处换行与编辑时不同便返回调整')],
 '音频剪辑':[('接点试听','反复试听两段声音的接点，剪去一小段空白后再确认'),('电平比较','比较两段素材的响度，先做小幅调整而没有一次压得过重'),('文件命名','保存不同版本时补上清楚的名字，回头试听自己要保留的一版')],
}
SKILL_GROUPS = {
 'record': ['事务协调','图书整理','库存整理','护理记录','研究笔记整理','表格整理','账目核对','货物调度','路线安排','顾客接待'],
 'making': ['教学材料制作','测量与装配','课程模型制作'],
 'repair': ['生活修补','电路检修','设备检修'],
 'plant': ['果蔬种植'], 'care': ['日常照料'],
}
GROUP_ACTIONS = {
 'record':[('核对顺序','使用这项技能处理一小部分记录时，先对照来源，再按实际处理顺序排好'),('更正标记','练习或整理过程中发现自己漏记一个标记，查清后补上并留下更正说明'),('归拢材料','把使用这项技能时需要的材料归到一起，只处理当天来得及的一部分'),('复看遗漏','做完后重新查看一遍，找到一处自己先前忽略的小遗漏')],
 'making':[('先做样件','练习时先用边角材料做一小块样件，发现尺寸不合便重新量过'),('连接检查','检查刚做好的连接处，取下容易松动的部分再重新固定'),('图示比对','把自己的成品同已有图示并排对照，先调整一个最明显的偏差')],
 'repair':[('工具归位','处理练习或检修前先确认对象已处于安全状态，核对工具，结束后逐件归位'),('查找松动','按平常所学检查一个小件的松动位置，确认适合自己处理后只做必要的紧固'),('记录现象','先记下重复出现的现象，排除一项简单原因；没有把尚未查清的问题写成已修好')],
 'plant':[('检查土壤','使用种植经验查看土壤和叶片状态，当天只处理一小处需要整理的地方'),('支架检查','检查种植处的支撑，扶正一个倾斜的位置再收好工具'),('浇水观察','按实际土壤情况安排浇水，之后观察水有没有积在不合适的地方')],
 'care':[('备齐用品','按日常照料习惯先备齐所需用品，发现少一样便先补好'),('整理使用后','完成一小段日常照料后清洁用品，分别放到干燥的位置'),('核对安排','查看当天的照料安排，把容易忘的小事记在自己会看到的地方')],
}
GOAL = {
 'food':[('备菜顺序','先处理最费时间的一样食材，再安排其他步骤，最后留下一部分等下一餐'),('现有食材','查看家里现有食材后缩小当天打算做的份量，缺的一样暂时不用'),('清洗收尾','把准备和清洗分开安排，做完后发现收尾比预计少花了一点时间'),('试用小份','只试了一人份或一小份，记录一处想在下次调整的地方'),('准备容器','先找好要用的容器，发现其中一只不合适便换用已有的另一只'),('调整时间','原来想一次做完，后来把能提前处理的那一步挪到空闲时完成')],
 'reading':[('留下页码','给中途停下的位置夹好纸条，另记一个想回看的问题'),('缩小任务','只完成一小段阅读或材料整理，余下的留在容易继续的位置'),('重看一段','返回一段前面看过的内容，确认自己有没有漏掉关键意思'),('安静一会','给自己留出一小段安静时间，结束后才处理其他琐事'),('归拢摘记','把散在不同地方的摘记收拢，删去一条已不再需要的提醒'),('分开安排','把查资料与正式阅读分开，先完成当天较容易开始的部分')],
 'exercise':[('留出空档','查看当天安排后留下一个较短的活动空档，完成后没有再追加别的计划'),('收好用品','提前把要用的小物准备好，临出门少花了一点找东西的时间'),('缩短路线','因为当天时间有限，把原来的安排缩短，只完成容易坚持的一部分'),('等待天气','先观察天气，换到较合适的时段出门，没有强行照原计划进行'),('记下感受','完成一小段活动后只记下当天感受，没有设定必须达到的次数'),('调整起点','把开始的位置改得离自己更近，最后按实际情况决定走多远')],
 'audio':[('短段试听','只听或练一小段，停下来记住一个需要重来的位置'),('重新排次序','将几段材料重新排顺序，回放后保留自己觉得较自然的一版'),('留空再听','先停下来做其他事，稍后重新听同一段，再处理最明显的问题'),('收好版本','给当天留下的版本做简单标记，下次能接着处理'),('降低干扰','整理手边空间，暂时关掉一处会分散注意力的声音，再开始练习'),('缩短目标','把原本想一次完成的任务分成小段，当天只做前面一段')],
 'photo':[('等光线','在同一处等了一会儿光线变化，只试拍少量画面'),('换个角度','移动取景角度避开一处杂乱背景，再比较两种构图'),('整理照片','把当天的照片先粗略整理，留下几张稍后再比较'),('准备器材','先检查要带的小物和存储空间，再决定当天只拍一小段'),('近处细节','注意到一个原先忽略的局部，临时把这次练习缩到那个细节'),('结束清理','收工后先清洁、收好器材，留下一项需要下次解决的小问题')],
 'plant':[('看水分','先查看土壤和容器的水分，再决定当天只处理哪一部分'),('换个位置','试着调整一个容器的位置，留下记号供之后观察'),('清理边角','清理种植或盆栽周围的杂物，让之后照料时方便伸手'),('整理材料','把可继续使用的材料挑出来，不能用的单独放好'),('记一笔','做完一小段照料后记下观察到的变化，暂时不下结论'),('分次处理','把原本想一次做完的安排分成两次，只先处理最急的一项')],
 'repair':[('先查尺寸','动手前先量清一处尺寸，发现原先估计不准，暂停补齐合适材料'),('找回零件','整理现有小零件，找到一件可以继续用的，先收好其他不用的'),('试装一遍','先做一次可拆开的试装，确认不妨碍使用后再固定'),('等待晾干','处理一小处后需要等待，便先收好工具去做另一件普通家务'),('清洁后观察','先清洁需要处理的位置，发现问题比想象局部，先观察再决定下一步'),('收尾检查','完成小调整后反复试用几次，只确认已经实际验证的部分')],
 'contact':[('商量时间','先和实际要联系的人核对空闲时间，留下一个可以变动的安排'),('收拾手边','在等到方便联系的时间前处理几件手边小事，最终只完成其中一件'),('找出物件','找出准备带去或聊起的一件家中小物，确认还在原来位置'),('缩短日程','把当天安排减掉一项，给聊天或休息留出更从容的时间'),('记住待办','把临时想到的一件小事先记下，等联系或见面时再看是否需要说'),('改为短聊','原本想聊得久一点，实际只进行了一段短聊，约好以后再接着说')],
 'organize':[('分出常用','把常用与不常用的小物分开，只先整理最容易够到的一处'),('腾出通道','先挪走挡路的东西，暂时不处理柜子深处，留下一条容易走动的通道'),('试放一层','先把一小层物品按新的顺序摆放，试用后再决定是否继续'),('写小标签','给容易弄混的两个位置做简单标记，把不需要的旧标签去掉'),('处理空盒','把空盒与仍装着东西的分开，压平其中几只，腾出一点空间'),('核对去向','一边整理一边确认几件小物的去向，找不到的留待之后而没有凭空记账')],
}
TRAVEL=[('路边休息','在当地走到一半找地方坐下休息，随后才继续当天的路程'),('午饭时间','到当地后先解决午饭，再按实际剩余时间安排走动'),('雨中改路','在当地遇到短时降雨，先躲雨再改走较近的一段'),('返程核对','离开前再次核对返程时间，提前收好自己随身的小件'),('街区步行','在当地一个普通街区慢慢步行，途中只停下看了自己感兴趣的一处'),('整理行李','在当地停留期间整理随身物品，发现带来的小东西没有用上'),('找回路口','在当地走过一个不太熟的路口，返回后才找到原来准备去的方向'),('少排一项','在当地临时少去一个地方，给休息留出时间，实际停留经历照常保留')]
COMMUNITY={
 '折叠桌布置':[('桌脚确认','展开桌子后逐个检查桌脚是否稳，再挪到不挡路的位置'),('收回桌布','结束时先收回桌布，再把折叠桌合好放回原处')],
 '物资清点':[('余量核对','把剩余物资按类别清点，发现一小袋仍放在外箱里'),('清单备注','对照清单清点后给已拆封的一包单独作备注')],
 '现场引导':[('转弯提醒','在自己负责的位置提醒来的人留意转弯，结束后收回临时牌子'),('等候位置','把自己负责一处的等候位置说明清楚，之后按安排撤下标识')],
 '签到记录':[('纸表归齐','将签到纸张按次序归齐，给空白页和已用页分别夹好'),('笔归还','结束后先核对自己这处的签到材料，再收回借出的笔')],
 '指示牌安装':[('固定检查','固定自己负责的指示牌后检查是否倾斜，再从来人方向看一次'),('拆下收好','结束时拆下自己安装的几块牌子，擦净后按大小收好')],
 '收场清洁':[('分区清理','只清理自己负责的一小片区域，先收垃圾再擦去水迹'),('工具归还','完成清洁后洗好自己使用的工具，晾开后再归还')],
 '图书整理':[('归位核对','把负责的一批书按已有标记归位，发现一本混在另一摞里'),('书脊朝向','整理时将同一排的书脊朝向排齐，留下需另外确认的一本')],
 '材料分装':[('数量分份','按实际需要把自己负责的材料分成小份，余下部分单独包好'),('袋口检查','装好自己的一批材料后检查袋口，把没封好的几份重新处理')],
}


def read(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def emit(path, value): wb.emit(path, value)
def integer(seed, key): return int(hashlib.sha256(f'{seed}:{key}'.encode()).hexdigest(), 16)
def choose(items, seed, key): return items[integer(seed, key) % len(items)]


def day_between(seed, key, low, high):
    lo, hi = date.fromisoformat(low), date.fromisoformat(high)
    if lo > hi: raise ValueError(f'No feasible event date: {key}: {low}..{high}')
    return (lo + timedelta(days=integer(seed, key + ':day') % ((hi-lo).days+1))).isoformat()


def lower_bound(recipe, ids, fields=(), relation=None):
    bounds = [recipe['observation_window']['start']]
    if relation: bounds.append(relation['start'])
    for aid in ids:
        a = recipe['actors'][aid]
        bounds.extend([a['date_of_birth'], a['fact_periods']['current_city']['start']])
        for field in fields:
            if field in a['fact_periods']: bounds.append(a['fact_periods'][field]['start'])
        if 'current_school' in fields and a.get('education_timeline'):
            bounds.append(a['education_timeline']['enrollment_date'])
    return max(bounds)


def goal_group(goal):
    # Specific subject takes priority over generic words such as "整理".
    rules=[('food',('饭','厨房','烙饼','早餐','买菜')),('audio',('音频','声部','旋律','练琴','合唱','配音','播客','练习曲')),
      ('photo',('拍摄','拍下','光线','雨后街角')),('plant',('植物','育苗','浇水','种地','盆托','日照')),
      ('reading',('小说','阅读','文献','读书','摘记','借来','提问卡')),
      ('exercise',('散步','运动','游泳','公园')),('contact',('家里人','探望','视频通话')),
      ('repair',('修好','门轴','木工','不再左右晃','接合','螺丝','门帘','照明','台灯','拉绳','防锈'))]
    for label, words in rules:
        if any(w in goal for w in words): return label
    return 'organize'


def skill_actions(skill):
    if skill in SKILL_ACTIONS: return SKILL_ACTIONS[skill]
    for group, names in SKILL_GROUPS.items():
        if skill in names: return GROUP_ACTIONS[group]
    raise ValueError(f'Missing actual-skill scenario: {skill}')


def revised_event(event, when, scene, detail, role_details=None):
    e = deepcopy(event); e['date'] = when; e['summary'] = detail
    e['time_context'] = f'本次日常事件实际发生于{when}；只记当时已经做过和当面或直接联系中得知的部分。'
    for aid, payload in e['author_payloads'].items():
        payload['payload'] = (role_details or {}).get(aid, f'本人在{when}实际经历：{detail}')
    return e


def revise_circle(old, seed):
    r = deepcopy(old); cid = r['design_parameters']['circle_id']
    if cid not in CIRCLES: raise ValueError('Only c03—c14 may enter the scene revision')
    r['world_id'] = old['world_id'].removesuffix('_v3') + '_v4'
    r['design_parameters'].update(revision='v4_ordinary_event_variety', scene_revision_seed=f'{seed}:{cid}',
        superseded_world_id=old['world_id'], scene_revision_scope='ordinary events and optional opportunities only; actor objects and truth unchanged')
    edges={e['relation_id']:e for e in r['relations']}
    bypair={frozenset(e['participants']):e for e in r['relations']}
    scenes_by_event={}
    for aid, scenes in r['scene_opportunities'].items():
        for s in scenes: scenes_by_event.setdefault(s['event_id'], []).append((aid,s))
    changes=[]; updates={}; bounds={}; metadata={}
    for original in old['life_events']:
        eid=original['event_id']; ids=[x['actor_id'] for x in original['participants']]
        # Child histories, actual historical academic stages, and their dates
        # are deliberately out of scope, including the existing recollection.
        kind=None; scene=None; detail=None; local=None; related=None; fields=()
        if '_family_' in eid: continue
        if '_shared_stage_' in eid:
            related=edges[f'{cid}_r{eid.rsplit("_",1)[1]}']
            kind=related['kind']
            if kind=='academic_classmate': continue
            fields=('current_school','living_arrangement') if kind=='dorm' else ('living_arrangement',) if kind in {'room','unit'} else ('employer','occupation')
            scene,detail=choose(STAGE[kind],seed,eid)
            detail=f'{scene}：{detail}。'
        elif '_pet_arrangement_v3' in eid:
            kind='pet'; pet=r['actors'][ids[0]]['own_facts']['pet_species']
            scene,detail=choose(PET[pet],seed,eid); fields=('pet_species','living_arrangement')
            detail=f'本住处实际饲养的{pet}的一次日常照料：{detail}。'
        elif '_shared_' in eid:
            kind='shared_goal'; related=bypair[frozenset(ids)]
            primary=ids[0]; goal=r['actors'][primary]['daily_context'][0]
            topic=goal_group(goal); scene,step=choose(GOAL[topic],seed,eid)
            detail=f'围绕本人原有生活打算“{goal}”，{r["actors"][primary]["display_name"]}这次实际做了：{step}。'
            mode=choose(['当面碰到时','通话时','直接消息联系时'],seed,eid+':contact_mode')
            local={primary:f'你一直有这项生活打算：{goal}。这次实际做了：{step}。你在{mode}把当时碰到的一个小问题告诉了{r["actors"][ids[1]]["display_name"]}，对方只回应了这一小段。',
                   ids[1]:f'{r["actors"][primary]["display_name"]}{mode}向你讲了当时正在处理的一小步：{step}。你只对当时听见的这件事给出自己的一个建议；没有见过对方全部过程或后来结果。'}
        elif '_life_' in eid:
            number=int(eid.rsplit('_',1)[1]); choice=number%7; aid=ids[0]; actor=r['actors'][aid]; f=actor['own_facts']
            if choice==3: continue
            if choice==1:
                kind='personal_goal'; goal=actor['daily_context'][0]
                scene,step=choose(GOAL[goal_group(goal)],seed,eid)
                detail=f'本人原有的生活打算是“{goal}”。这次实际推进的一小步：{step}。'
            elif choice==2:
                kind='leisure'; hobby=choose(f['leisure_hobby'],seed,eid+':hobby'); scene,step=choose(LEISURE[hobby],seed,eid)
                detail=f'本人这次做{hobby}时的小经历：{step}。'; fields=('leisure_hobby',)
            elif choice==4:
                kind='travel'; scene,step=choose(TRAVEL,seed,eid)
                detail=f'本人这次实际在{"、".join(f["visited_city"])}到访并停留：{step}。地点是实际停留地。'
            elif choice==5:
                kind='sport'; sport=choose(f['sport_hobby'],seed,eid+':sport'); scene,step=choose(SPORT[sport],seed,eid)
                detail=f'本人这次参与{sport}的实际经历：{step}。'; fields=('sport_hobby',)
            elif choice==6:
                kind='community'; role=f['event_role']; scene,step=choose(COMMUNITY[role],seed,eid)
                detail=f'截至查询日最近一次实际负责的社区活动中，本人负责{role}，具体做了：{step}。'+('以普通居民身份临时帮忙，没有加入志愿组织。' if f['voluntary_group']==['无志愿组织'] else f'随{"、".join(f["voluntary_group"])}参与。')
            else:
                kind='skill'; skill=choose(f['practiced_skill'],seed,eid+':skill'); scene,step=choose(skill_actions(skill),seed,eid)
                detail=f'本人这次练习或使用{skill}时：{step}。'; fields=('occupation',) if skill not in {'摄影','植物养护','手工制作','生活修补'} else ()
        elif eid.endswith('_travel_grounding') or eid.endswith('_community_grounding'):
            # This is an event-level grounding of the same ordinary experience;
            # it is not a migration, education, employment or childhood date.
            aid=ids[0]; f=r['actors'][aid]['own_facts']
            kind='travel' if eid.endswith('_travel_grounding') else 'community'
            if kind=='travel':
                scene,step=choose(TRAVEL,seed,eid)
                detail=f'本人实际在{"、".join(f["visited_city"])}到访并停留：{step}。'
            else:
                scene,step=choose(COMMUNITY[f['event_role']],seed,eid)
                detail=f'截至查询日最近一次实际负责的社区活动中，本人负责{f["event_role"]}，具体做了：{step}。'+('以普通居民身份临时帮忙，没有加入志愿组织。' if f['voluntary_group']==['无志愿组织'] else f'随{"、".join(f["voluntary_group"])}参与。')
        else: raise ValueError(f'Unclassified event, refusing broad rewrite: {eid}')
        low=lower_bound(r,ids,fields,related)
        if kind=='community': low=max(low,'2026-03-01')
        high=r['observation_window']['end']
        temporal_anchors=[]
        if kind in {'travel','community'}:
            # A person cannot tell another actor about a completed visit/latest
            # event before it happens. Existing dated histories are not rewritten
            # to make a wider calendar: retain their event date conservatively.
            dependent={'visited_city'} if kind=='travel' else {'event_role','voluntary_group'}
            for observer, person in r['actors'].items():
                for known in person['known_other_facts']:
                    if known['subject_id'] in ids and known['field'] in dependent:
                        high=min(high,known['learned_at'])
                        temporal_anchors.append({'kind':'known_other_fact','observer':observer,'field':known['field'],'date':known['learned_at']})
            markers=('旅行','到访') if kind=='travel' else ('社区活动','志愿')
            for aid in ids:
                for h in r['actors'][aid]['life_history']:
                    if any(marker in h['summary'] for marker in markers):
                        temporal_anchors.append({'kind':'existing_life_history','actor':aid,'start':h['start'],'end':h['end']})
                for field in dependent:
                    if field in r['actors'][aid]['fact_periods']:
                        temporal_anchors.append({'kind':'explicit_fact_period','actor':aid,'field':field})
            if any(x['kind']!='known_other_fact' for x in temporal_anchors):
                low=max(low,original['date']);high=min(high,original['date'])
        if low>high:
            raise ValueError(f'Existing temporal constraint blocks consistent revision: {eid}: {low}..{high}; no truth/history edited')
        when=day_between(seed,eid,low,high)
        if local:
            local={a:f'{when}的本人视角：{text}' for a,text in local.items()}
        elif kind=='pet' and len(ids)>1:
            # A real shared episode with distinct, compatible local roles.
            lead=choose(ids,seed,eid+':lead')
            helper=choose([a for a in ids if a!=lead],seed,eid+':helper')
            local={a:f'{when}本住处这次实际的照料经过：{detail} '+
                ('你实际处理了这次照料的主要步骤，其他同住者只看见或帮了自己那一部分。' if a==lead else
                 '你在场帮着取来或收好本次使用的用品，主要照料由同住者完成；你只知道自己当时见到的部分。' if a==helper else
                 '你在场见到并短暂参与了收拾，具体照料主要由其他同住者完成；你没有替别人经历完整过程。') for a in ids}
        e=revised_event(original,when,scene,detail,local); updates[eid]=e
        bounds[eid]={'low':low,'high':high,'fields':list(fields),'relation_id':related['relation_id'] if related else None,'temporal_anchors':temporal_anchors}
        metadata[eid]={'category':kind,'variant':scene}
    # The duplicate event records that ground travel/latest community role refer
    # to the same real episode. Keep date and action identical in every view.
    for aid in r['actors']:
        for tag in ['travel','community']:
            grounding=f'{aid}_{tag}_grounding'
            candidates=[k for k,v in metadata.items() if k.startswith(aid+'_life_') and v['category']==tag]
            if candidates:
                source=updates[candidates[0]]; target=updates[grounding]
                for k in ['date','time_context','summary','author_payloads']:target[k]=deepcopy(source[k])
                metadata[grounding]=deepcopy(metadata[candidates[0]])
                bounds[grounding]=deepcopy(bounds[candidates[0]])
    r['life_events']=[updates.get(e['event_id'],e) for e in old['life_events']]
    for eid,e in updates.items():
        for aid,s in scenes_by_event.get(eid,[]):
            s.update(date=e['date'],scene=metadata[eid]['variant'],prompt_context=OPTIONAL)
        olde=next(e0 for e0 in old['life_events'] if e0['event_id']==eid)
        changes.append({'event_id':eid,'category':metadata[eid]['category'],'variant':metadata[eid]['variant'],
            'previous_date':olde['date'],'date':e['date'],'feasible_interval':bounds[eid],
            'old_event_sha256':wb.digest(olde),'new_event_sha256':wb.digest(e),
            'opportunities':[s['opportunity_id'] for _,s in scenes_by_event.get(eid,[])]})
    assert r['actors']==old['actors'] and r['relations']==old['relations']
    assert r['household_pet_plans']==old['household_pet_plans']
    return r, changes


def project(old_world, recipe):
    """Reuse everything except the two existing event/scene projection lists."""
    world=deepcopy(old_world); world['world_id']=recipe['world_id']
    world['design_parameters']=deepcopy(recipe['design_parameters'])
    world['life_events']=deepcopy(recipe['life_events'])
    events={e['event_id']:e for e in recipe['life_events']}
    scenes={a:{s['opportunity_id']:s for s in rows} for a,rows in recipe['scene_opportunities'].items()}
    for aid, knowledge in world['knowledge'].items():
        payloads=[]
        for old in knowledge['event_payloads']:
            event=events[old['event_id']]; local=event['author_payloads'][aid]
            payloads.append({'event_id':event['event_id'],'date':event['date'],'time_context':event['time_context'],
                'payload':local['payload'],'basis':local['basis'],'known_participants':deepcopy(local.get('known_participants',[]))})
        knowledge['event_payloads']=payloads
        world['writer_packets'][aid]['event_payloads']=deepcopy(payloads)
        ordered=[deepcopy(scenes[aid][s['opportunity_id']]) for s in old_world['observable_scene_opportunities'][aid]]
        world['observable_scene_opportunities'][aid]=ordered
        world['writer_packets'][aid]['scene_opportunities']=deepcopy(ordered)
    world['provenance'].update(recipe_sha256=wb.digest(recipe),scene_revision='v4_ordinary_event_variety',
        previous_world_sha256=wb.digest(old_world),method_outputs_used_for_design=False,
        construction_trigger='Repeated date and ordinary-event structure identified in c02 public author material; no inference output was read')
    return world


def verify(old, new, oldworld, world, schema, changes):
    assert old['actors']==new['actors'],'An actor object changed'
    for key in ['query_date','observation_window','seed','relations','household_pet_plans']:
        assert old[key]==new[key],key
    assert oldworld['actors']==world['actors']
    assert oldworld['relations']==world['relations']
    oldevents={e['event_id']:e for e in old['life_events']}; events={e['event_id']:e for e in new['life_events']}
    changed={e['event_id'] for e in changes}
    assert set(oldevents)==set(events)
    scene_count=0
    for eid,e in events.items():
        oe=oldevents[eid]
        if eid not in changed: assert e==oe
        assert e['participants']==oe['participants']
        assert set(e['author_payloads'])==set(oe['author_payloads'])
        for aid,p in e['author_payloads'].items():
            assert p['basis']==oe['author_payloads'][aid]['basis']
            assert p['known_participants']==oe['author_payloads'][aid]['known_participants']
    for row in changes:
        interval=row['feasible_interval']; assert interval['low']<=row['date']<=interval['high']
    for aid,ss in new['scene_opportunities'].items():
        before={s['opportunity_id']:s for s in old['scene_opportunities'][aid]}
        assert set(before)=={s['opportunity_id'] for s in ss}
        for s in ss:
            prev=before[s['opportunity_id']]
            for k in ['opportunity_id','event_id','interaction_candidates','optional']: assert s[k]==prev[k]
            if s['event_id'] in changed: assert s['date']==events[s['event_id']]['date']
            else: assert s==prev
            assert events[s['event_id']]['date']<=s['date']
            scene_count+=1
        for key in oldworld['writer_packets'][aid]:
            if key not in {'event_payloads','scene_opportunities'}:
                assert oldworld['writer_packets'][aid][key]==world['writer_packets'][aid][key],(aid,key)
        for key in oldworld['knowledge'][aid]:
            if key!='event_payloads':assert oldworld['knowledge'][aid][key]==world['knowledge'][aid][key]
        for p in world['knowledge'][aid]['event_payloads']:
            e=events[p['event_id']]; assert p['date']==e['date'] and p['payload']==e['author_payloads'][aid]['payload']
        assert world['writer_packets'][aid]['event_payloads']==world['knowledge'][aid]['event_payloads']
        assert world['writer_packets'][aid]['scene_opportunities']==world['observable_scene_opportunities'][aid]
    v2.validate_recipe(new)
    result=wb.validate_world(world,schema)
    result.update(revision='v4_ordinary_event_variety',actor_objects_unchanged=True,relationships_unchanged=True,
        historical_events_unchanged=True,event_date_and_local_projection_checks=True,opportunity_count=scene_count,
        builder_model_calls=0,public_language_generated_by_builder=0)
    return result


def write_circle(out, source, recipe, world, validation):
    emit(out/'world_recipe.json',recipe);emit(out/'world.json',world);emit(out/'validation.json',validation)
    # Copy unchanged bytes rather than reserialize the protected tables.
    for name in ['truth.json','relationships.json','field_schema.json']:
        out.mkdir(parents=True,exist_ok=True);shutil.copy2(source/name,out/name)
    emit(out/'WORLD_FREEZE.json',{'world_id':world['world_id'],'query_date':world['query_date'],
        'world_sha256':sha(out/'world.json'),'truth_sha256':sha(out/'truth.json'),
        'recipe_sha256':sha(out/'world_recipe.json'),'schema_sha256':sha(out/'field_schema.json'),
        'writer_packet_sha256':{a:wb.digest(p) for a,p in world['writer_packets'].items()},
        'supersedes_v3_world_sha256':sha(source/'world.json'),'pre_language_for_v4':True,
        'v3_author_outputs_preserved_not_reused':True,'truth_and_relationship_bytes_unchanged':True})


def verify_files(baseline):
    return [p for p,h in baseline.items() if not Path(p).is_file() or sha(p)!=h]


def stats(recipes):
    dates=Counter();categories=Counter();stage=Counter();pets=Counter();hobbies=Counter()
    for r in recipes:
        for e in r['life_events']:
            if '_family_' in e['event_id']:continue
            dates[e['date']]+=1
            if '_shared_stage_' in e['event_id']:stage[e['summary']]+=1
            if '_pet_arrangement_' in e['event_id']:pets[e['summary']]+=1
            if '_life_' in e['event_id'] and int(e['event_id'].rsplit('_',1)[1])%7==2:
                for p in e['author_payloads'].values():hobbies[p['payload']]+=1
    return {'event_date_distinct':len(dates),'most_common_event_dates':dates.most_common(8),
        'shared_stage_summary_distinct':len(stage),'shared_stage_summary_max_count':max(stage.values(),default=0),
        'pet_summary_distinct':len(pets),'pet_summary_max_count':max(pets.values(),default=0),
        'leisure_payload_distinct':len(hobbies),'leisure_payload_max_count':max(hobbies.values(),default=0)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run-root',type=Path,required=True);p.add_argument('--snapshot',type=Path,required=True)
    p.add_argument('--revision-seed',required=True);args=p.parse_args()
    root=args.run_root;archive=args.snapshot;source=archive/'design';design=root/'design'
    assert (archive/'SNAPSHOT_MANIFEST.json').is_file(),'A full v3 backup is required first'
    oldactive=read(archive/'ACTIVE_GENERATIONS.json');active=read(root/'ACTIVE_GENERATIONS.json')
    assert active==oldactive,'Active routing changed after snapshot'
    protected=read(archive/'C01_C02_EXISTING_BYTES_BASELINE.json')
    oldgens=read(archive/'V3_GENERATION_MANIFEST.json')
    assert not verify_files(protected),'Protected existing c01/c02 bytes changed before revision'
    assert not verify_files(oldgens),'Old v3 generation bytes changed before revision'
    schema=read(source/'field_schema.json');staging=root/'design_v4_staging';staging.mkdir(exist_ok=False)
    recipes={};worlds={};rows=[];reports={}
    for cid in CIRCLES:
        src=source/'circles'/cid;old=read(src/'world_recipe.json');oldworld=read(src/'world.json')
        recipe,changes=revise_circle(old,args.revision_seed);world=project(oldworld,recipe)
        validation=verify(old,recipe,oldworld,world,schema,changes)
        write_circle(staging/'circles'/cid,src,recipe,world,validation)
        recipes[cid]=recipe;worlds[cid]=world;rows.extend(changes);reports[cid]=validation
    emit(staging/'SCENE_EVENT_CHANGELOG_v4.json',rows)
    # Build mixed coordinator documents by copying c01/c02 objects exactly.
    mixedrecipe=read(source/'world_recipe.json');mixed=read(source/'world.json')
    mixedrecipe['world_id']='independent280_20261209_mixed_v2_v3_v4';mixed['world_id']=mixedrecipe['world_id']
    mixedrecipe['design_parameters'].update(revision='mixed_c01_v2_c02_v3_c03_c14_v4',scene_revision_seed=args.revision_seed)
    mixed['design_parameters']=deepcopy(mixedrecipe['design_parameters'])
    for cid,r in recipes.items():
        for a in r['actors']:
            mixedrecipe['scene_opportunities'][a]=r['scene_opportunities'][a]
            for key in ['knowledge','observable_scene_opportunities','writer_packets']:mixed[key][a]=worlds[cid][key][a]
    replacement={e['event_id']:e for r in recipes.values() for e in r['life_events']}
    mixedrecipe['life_events']=[replacement.get(e['event_id'],e) for e in mixedrecipe['life_events']]
    mixed['life_events']=deepcopy(mixedrecipe['life_events'])
    versions={'c01':'v2','c02':'v3',**{c:'v4' for c in CIRCLES}}
    mixed['provenance'].update(recipe_sha256=wb.digest(mixedrecipe),version_map=versions,scene_revision_seed=args.revision_seed,
        note='c01/c02 objects copied exactly; c03-c14 event/scene projections revised; no profiling outputs read')
    assert mixed['actors']==read(source/'world.json')['actors']
    assert mixedrecipe['actors']==read(source/'world_recipe.json')['actors']
    wb.validate_world(mixed,schema)
    # No overwriting of old generation runs. The replaced live design directories
    # are additionally retained even though the complete source snapshot exists.
    displaced=archive/'live_replaced_circles';displaced.mkdir(exist_ok=False)
    for cid in CIRCLES:
        shutil.move(str(design/'circles'/cid),str(displaced/cid))
        shutil.move(str(staging/'circles'/cid),str(design/'circles'/cid))
    for name,val in [('world_recipe.json',mixedrecipe),('world.json',mixed)]:
        (design/name).write_bytes(wb.json_bytes(val))
    assert sha(design/'truth.json')==sha(source/'truth.json')
    assert sha(design/'relationships.json')==sha(source/'relationships.json')
    manifest=read(source/'EXPANSION_MANIFEST.json')
    for row in manifest['new_circles']:
        cid=row['circle_id'];row['design_version']=versions[cid];row['world_sha256']=sha(design/'circles'/cid/'world.json')
    manifest['active_design']='c01 v2, c02 v3, c03-c14 v4; all older generation directories preserved'
    (design/'EXPANSION_MANIFEST.json').write_bytes(wb.json_bytes(manifest))
    freeze={'world_id':mixed['world_id'],'query_date':mixed['query_date'],'world_sha256':sha(design/'world.json'),
        'truth_sha256':sha(design/'truth.json'),'recipe_sha256':sha(design/'world_recipe.json'),
        'schema_sha256':sha(design/'field_schema.json'),'version_map':versions,'scene_revision_seed':args.revision_seed,
        'writer_packet_sha256':{a:wb.digest(x) for a,x in mixed['writer_packets'].items()},
        'pre_language_for_v4':True,'c01_c02_original_freezes_preserved':True}
    (design/'WORLD_FREEZE.json').write_bytes(wb.json_bytes(freeze))
    packets={}
    for cid in CIRCLES:
        run=root/'circles'/cid/'generation_v4';assert not run.exists()
        packets[cid]=generator.prepare(design/'circles'/cid/'world.json',run)
        active[cid]=str(run)
    assert {k for k in active if active[k]!=oldactive[k]}==set(CIRCLES)
    assert not verify_files(protected),'Protected existing c01/c02 bytes changed'
    assert not verify_files(oldgens),'Old v3 generation files changed'
    # Activate only after all 240 new inputs and invariant checks exist.
    (root/'ACTIVE_GENERATIONS.json').write_bytes(wb.json_bytes(active))
    emit(design/'V4_POSTS_PACKET_MANIFEST.json',packets)
    shutil.move(str(staging/'SCENE_EVENT_CHANGELOG_v4.json'),str(design/'SCENE_EVENT_CHANGELOG_v4.json'))
    summary=read(source/'validation.json');summary.update(active_design_versions=versions,scene_revision_audit='SCENE_REVISION_AUDIT_v4.json')
    for row in summary['circles']:
        cid=row['circle_id'];row.update(design_version=versions[cid])
        if cid in reports:row.update(world_id=reports[cid]['world_id'],life_events=reports[cid]['life_events'])
    (design/'validation.json').write_bytes(wb.json_bytes(summary))
    audit=validate_design.audit(design,Path(manifest['legacy']['source_design']))
    audit.update(active_design_versions=versions,scene_revision_audit='SCENE_REVISION_AUDIT_v4.json')
    (design/'FINAL_CONSISTENCY_AUDIT.json').write_bytes(wb.json_bytes(audit))
    report={'revision':'v4_ordinary_event_variety','snapshot':str(archive),'revision_seed':args.revision_seed,
        'revised_circles':list(CIRCLES),'protected_circles':['c01','c02'],'old_v3_generation_files_preserved':len(oldgens),
        'c01_c02_existing_files_checked':len(protected),'c01_c02_changed_existing_files':verify_files(protected),
        'people':240,'truth_values_unchanged':240*34,'relationship_objects_unchanged':True,'all_actor_objects_unchanged':True,
        'schema_and_aggregate_truth_relation_bytes_unchanged':True,'historical_childhood_academic_events_unchanged':True,
        'event_records_changed':len(rows),'event_change_categories':dict(Counter(x['category'] for x in rows)),
        'new_posts_packets':sum(v['actors'] for v in packets.values()),'author_responses_reused':0,
        'public_author_texts_created':0,'model_calls':0,'paid_api_calls':0,'inference_outputs_read':False,
        'question_or_method_selection_used':False,'before_statistics':stats([read(source/'circles'/c/'world_recipe.json') for c in CIRCLES]),
        'after_statistics':stats(list(recipes.values())),'active_generation_manifest':str(root/'ACTIVE_GENERATIONS.json'),
        'fresh_roles_required':True,'holds_left_for_root_to_release':True,'global_design_audit_errors':audit.get('errors'),
        'limitations':['Finite private event catalog is still a manually designed prior, not a natural population model or a semantic naturalness validation.',
          'Historical childhood and academic recollection opportunities remain unchanged by scope.',
          'Input-scope isolation does not establish perfect day-by-day cognition; new event dates and local projections were checked without reading generated v4 language.']}
    emit(design/'SCENE_REVISION_AUDIT_v4.json',report)
    emit(design/'V4_DELIVERY_HASHES.json',{'code_sha256':sha(Path(__file__)),'files':{str(p):sha(p) for cid in CIRCLES for p in (root/'circles'/cid/'generation_v4').rglob('*') if p.is_file()}})
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
