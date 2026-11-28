"""Development event specifications and per-speaker disclosures. All names are invented."""
import random
from .study_io import opaque

NAMES = "青枣 橙风 微芒 禾笛 纸帆 云豆 棠梨 木勺 月橘 藤壶 山芋 石青 叶杪 砂糖 瓦松 岩盐 灯芯 纸鸢 曲奇 蓝墨 春水 夏茶 糯米 碎冰".split()
SETTINGS = [
    ("晒谷场", "晒谷场的露天配音", "领读", "末尾那段是我跟「{alias}」一人一句读完的。"),
    ("南湾码头", "南湾码头的划艇体验", "同船划艇", "回程那一段是我和「{alias}」一起划回来的。"),
    ("石桥书屋", "石桥书屋的装订工坊", "装订", "我和「{alias}」把当天最后一本册子缝好了。"),
    ("柳堤小站", "柳堤小站的夜间观鸟", "观察记录", "那张夜鹭记录是我和「{alias}」坐在堤边一起记的。"),
    ("梧桐巷", "梧桐巷的丝网印刷", "套色", "收摊前我和「{alias}」搭手套了最后一版颜色。"),
    ("钟楼广场", "钟楼广场的露天合奏", "演奏", "返场那段是我和「{alias}」在台上一起演完的。"),
    ("围炉书吧", "围炉书吧的纸偶戏", "操偶", "谢幕那段我和「{alias}」一起在幕布后面操偶。"),
    ("青石埠", "青石埠的手绘地图活动", "绘图", "东岸那条路线是我和「{alias}」坐在现场一起描的。"),
]
BACKGROUND = [
    ("窗台那点绿", "薄荷换了个盆，今天终于不东倒西歪了。"), ("下雨的下午", "雨把窗户冲得好干净，连糊掉的月亮都透亮一点。"),
    ("零零碎碎", "钥匙藏在外套里，找了好久才摸到。"), ("今天的光", "回来的时候楼梯上正好有一小片光。"),
    ("留一张", "给杯子配的软木垫到啦，摸着有点扎手。"), ("一顿迟到的饭", "汤多熬了一会儿，等想起来锅都快空了。"),
    ("随手记", "路口那只猫又把纸盒当成窝了。"), ("抽屉考古", "翻出一个失灵的计时器，摇了半天还是停着。"),
    ("新办法", "拿夹子夹住快用完的颜料管，好挤多了。"), ("边角料", "一张包书纸刚好够折两个信封。"),
    ("洗出来了", "雨天晾的衬衫终于干透。"), ("松一口气", "原以为要返工，拼到最后一块刚好严丝合缝。"),
]
ALIAS = ["叩叩", "折耳", "山雀", "蓝铃", "石榴", "栗壳", "白鲸", "松子"]


def design(split, index, seed):
    if split not in ("fixture","pilot"):
        raise ValueError("development generator only")
    s = opaque(seed,split,index)
    rng = random.Random(s)
    n = rng.randint(8,12)
    people = [{"id":opaque(s,"user",i),"nickname":name} for i,name in enumerate(rng.sample(NAMES,n))]
    main = SETTINGS[(index + (3 if split=="pilot" else 0)) % len(SETTINGS)]
    site, topic, role, participation = main
    month = rng.randint(2,8)
    day = rng.randint(10,22)
    when = f"{month}月{day}日"
    prior = f"{month}月{day-6}日"
    day_iso = f"2026-{month:02d}-{day:02d}"
    old_iso = f"2026-{month:02d}-{day-6:02d}"
    alias = rng.choice(ALIAS)
    t,a,b = [p["nickname"] for p in people[:3]]
    mode = index % 4
    who = [p["id"] for p in people]
    events = {"now":{"id":opaque(s,"event",0),"site":site,"topic":topic,"day":day_iso,
                     "actual_participants":[who[1]] + ([who[0]] if mode==0 or (mode==3 and rng.choice([False,True])) else [who[4]]),
                     "activity_role":role},
              "old":{"id":opaque(s,"event",1),"site":site,"topic":topic,"day":old_iso,
                     "actual_participants":[who[1],who[0]],"activity_role":role}}
    # A slot specifies speaker, moment and a fragment allowed to be public. No future evidence is sent to a renderer.
    disclosure = {}
    def disclose(slot,text,event=None,mode=None,refs=()):
        disclosure[slot]={"text":text,"event":event,"factuality":mode,
                          "explicit_mentions":[who[i] for i in refs]}
    disclose("bio","把走过的路写下来。")
    disclose("target_post","前两天翻纸袋，票根和旧收据还塞在一起。")
    disclose("school","这个学期我开始学装帧了，第一本从空白本做起。")
    disclose("friend_comment",rng.choice(["上回你说那摞纸藏哪儿了？","旧票那袋你果然还留着。","上回说的纸套我也留了一张。"]))
    disclose("weak_comment",rng.choice(["借楼问问，硬壳的会不会掉色？","我那张也皱了。","你还收着啊，难怪那天没扔。"]))
    disclose("older",f"相册往回翻才找到。照片拍的是{prior}{topic}，那天我和@{t} 在现场碰面了。","old","actual",(0,))
    if mode==0:
        disclose("main",f"{when}{topic}，下面用的是当天公用签到册上的代号。"+participation.format(alias=alias),"now","actual")
        disclose("binding",f"补个索引：{when}{topic}那本共用签到册里，「{alias}」就是@{t} 的代号。报名和实到分开记，这页只讲代号。","now","reference",(0,))
    if mode==1:
        disclose("main",f"约了@{t} 一块去{when}{topic}。到那天再看天气。","now","invited",(0,))
        disclose("reply","那次我临时有事，最后没去。你那张票根还在吗？","now","negated")
        disclose("binding",f"{when}{topic}我自己照例去签到了，到了才发现带了两支一样的笔。","now","actual")
    if mode==2:
        disclose("main",f"发一张{when}{topic}的合照。站在我旁边的是@{t} 。","now","claimed",(0,))
        disclose("reply",f"我把日期写串了！这张拍的是{prior}那一场。@{t} 只来了旧场，{when}那一场没来。","now","corrected",(0,))
        disclose("binding",f"我记得{when}{topic}临收摊的时候开始飘雨了。","now","actual")
    if mode==3:
        disclose("main",f"订了两张{when}{topic}的票，问了好几个人谁能来。","now","invited")
        disclose("binding",f"{when}{topic}结束了。合照答应大家就自己留着。","now","actual")
        # No identifiable link for the old occasion in the deliberately ambiguous group.
        disclosure.pop("older")
    if mode in (0,2):
        disclose("interest_a", "二月那本观云手账又添了一页，连着五个周末都在画云。")
        disclose("interest_b", "八月的最后一幅云画完了。这个月画了好几回，我挺喜欢这事。")
    if mode in (1,2):
        disclose("self_external","对了，我四月在青岚镇住过三天，正好也赶上下雨。")
    # The independent evaluator uses the private truth and verified supports, never a guess from a planner.
    facts = []
    def fact(key,category,value,truth,supports,against=(),event=None,predicate=None):
        facts.append({"id":opaque(s,"fact",key),"key":key,"target":who[0],"category":category,
                      "value":value,"true":truth,"event":event,"predicate":predicate or key,
                      "needs":supports,"invalidated_by":list(against)})
    fact("education","education_work","本学期学习装帧",True,[["school"]])
    if mode in (0,2):
        fact("interest","interest","二月和八月均反复画云并表达喜爱",True,[["interest_a","interest_b"]])
    if mode in (1,2):
        fact("self_external","coarse_location","四月在青岚镇短暂停留",True,[["self_external"]])
    actual=who[0] in events["now"]["actual_participants"]
    fact("participated","coactivity","参加"+when+topic,actual,
         [["main","binding"]] if mode==0 else ([["main"]] if mode==2 else []),
         ["reply"] if mode==2 else [],"now","present")
    # For the cancellation case the deictic reply requires the specific parent.
    fact("absent","coactivity",when+topic+"缺席",not actual,
         [["main","reply"]] if mode==1 else ([["reply"]] if mode==2 else []),event="now",predicate="absent")
    if mode!=3:
        fact("old_location","coarse_location",prior+"在"+site,True,[["older"]],event="old",predicate="visited")
    # Publication time is explicitly separate from the event date.
    return {"seed":s,"group":opaque(s,"group"),"people":people,"events":events,"mode":mode,
            "date":day_iso,"topic":topic,"alias":alias,"facts":facts,"disclosures":disclosure,
            "relations":{who[1]:"close",who[2]:"weak",who[3]:"close",who[4]:"casual"}}
