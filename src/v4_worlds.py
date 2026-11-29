"""Independent Chinese synthetic social groups with target-side and external disclosures."""
from collections import Counter, deque
from pathlib import Path
import argparse
import hashlib
import random
import re
from itertools import combinations
from difflib import SequenceMatcher

from src.study_io import opaque, save


def _bits(split, i, label):
    return hashlib.sha256(f"v4 independent households 2026/{split}/{i}/{label}".encode()).digest()


def _rng(split, i, label):
    return random.Random(_bits(split, i, label))


# activity, two adjacent-site workshops, target's activity-specific duty, mundane visible object, hobby
DEV = [
    ("手工装订", "栀子书房", "装帧小室", "给试印本压折页", "银色压纸条", "收集老唱片"),
    ("社区读剧", "槐荫剧社", "柳梢剧场", "在侧台翻提示板", "薄荷绿布套", "拍街边小店的招牌"),
    ("天文观测", "桥东科普室", "河湾观测台", "调好了两组目镜", "棉布目镜袋", "临摹旧地图"),
    ("烘焙交流", "青麦教室", "银杏厨房", "带大家给酥皮整形", "杉木擀面杖", "听室内乐"),
    ("湿版摄影", "行舟照相馆", "青瓦暗房", "洗好了第一批相板", "蓝边搪瓷盘", "给古树画像"),
    ("旧物修复", "青瓷工坊", "芦笛修缮间", "缝好了展示椅的坐面", "卷边灰布", "编织挂绳"),
    ("室内合奏", "青蓼排练厅", "南风会客室", "帮大家逐件校准音高", "带木塞的管盒", "读旅行散文"),
    ("植物拓印", "柳岸学堂", "染叶工作室", "压印了展览的封面", "褪色的棉围裙", "养耐阴的蕨"),
]
# Independent combination pools for later registered groups. No external factual data.
TOPICS = DEV + [
    ("木偶排演","琥珀剧坊","朱砂戏社","操演了开场的影偶","纱灯罩","读地方戏本"),
    ("野外写生","南浦书院","漆桥画室","铺好了试色纸","短铅笔盒","画菜场摊位"),
    ("地方志校读","古船资料室","春陵文室","校订了渡口一页的地名","包布书角","装订手抄本"),
    ("胶片放映","长堤小影院","山谷影屋","接好了试映的片头","有划痕的铁盒","收集电影票根"),
    ("古琴交流","听泉琴室","云亭雅集","替合奏校好了琴弦","绣花琴囊","刻木质书签"),
    ("小型木作","木樨木工坊","黄栌工艺馆","磨好了椅背的圆角","磨旧的棉护套","养阳台香草"),
    ("标本绘制","枇杷科普室","薜荔展廊","补绘了甲虫翅面的细节","旧绘图夹","抄写植物名"),
    ("社区茶会","云芽茶寮","荷塘小舍","为开场冲了第一道茶","包绒的杯垫","读戏剧评论"),
    ("书法展评","山茶书院","白榆小馆","给手卷贴好了题签","青缎笔帘","跑城市定向"),
    ("录音整理","山雀录音室","蓝鹊声坊","混好了短片的片尾声","褐色线轴","做街景速写"),
    ("民谣合唱","南苇小剧场","归雁排演室","带大家排完了末段和声","素面琴带","拼木质模型"),
    ("纸艺灯会","纸燕工坊","鹭桥学舍","剪完了门口的灯罩","浅褐纸箱","刻藏书章"),
    ("陶瓷修补","丹砂瓷社","莲台修护室","给小盏补上了缺失的足圈","青布工具袋","翻译短诗"),
    ("地图绘制","驿路资料站","青石活动室","描完了展板上的老水渠","铁皮图筒","给旧家具上蜡"),
    ("葫芦丝合奏","南陌小舞台","花影排练室","录完了末段领奏","格纹乐谱夹","辨认常见树种"),
    ("观鸟记录","白沙观测室","海棠自然学堂","绘好了当日的羽色图","藏青帆布袋","修复收音机"),
    ("纸浆塑形","荻花艺术室","芦岸手作坊","补成了入口展牌的边框","麻绳绑的画板","看舞台剧录像"),
    ("口述档案","南絮资料馆","山桃展室","核对完录音里的两句方言","浅紫录音包","整理老明信片"),
    ("竹编展评","兰津竹社","林溪手艺馆","收完了篮把上的最后一圈","棕色软皮套","描摹潮汐线"),
    ("节拍训练","松木节奏室","石榴排练厅","写完了合练用的分谱","银扣谱袋","写行旅笔记"),
    ("图样刺绣","木蓝绣社","玉簪工艺室","绣出了样布上的枝纹","花格针包","研究地方戏服"),
    ("观星影像","星砂教室","白杨科创室","拼合了星图的最后两帧","软边相机包","临写碑帖"),
    ("词曲交流","橘井工作室","山鹃音乐角","录好了副歌的和声","青花布套","给木偶缝衣服"),
    ("版画印制","石桥画坊","荷香印社","印好了组画的最后一张","深蓝版夹","观测月相"),
]
NAMES = ("松果","山岑","南露","菊石","藕圆","海笙","小堇","香蒲","白芷","阿桐","麦栗","芦舟",
         "云栖","陶桃","烛影","砚池","木棉","青桑","芋头","星苗","小柊","苏叶","阿橘","泥鱼")
SURNAMES = ("桑","贺","程","柳","岑","梁","闻","林","季","沈","俞","夏","云","迟","江","汤","青","陆","余","田","黎","卢","石","连")
NICK = ("轻舟","木鱼","小炉","长夏","水杉","小构","禾雀","芯草","山雀","如月","芦花","瓜藤")
DAYS = ("上周六","本月的第二个周日","十月的第一个周五","五月的最后一个星期日",
        "秋分后的周日","九月的第三个周六","四月的第二个周六")
SELF = ("我平时最喜欢{}。","做完手边的活，最能让我放松的是{}。","问我常年的消遣，我会选{}。",
        "家里几本小册子都在记{}这件事，这是我的老爱好。")
ANCHOR = ("那次{}我只记得提袋上是{}（侧面有个小方补丁），是哪一回却说不准。","两场{}都在河边办过。我那天拿的{}（侧面补过一块），在合照里特别醒目。",
          "整理相册，翻到{}的那天。我带去的东西是{}，边上缝过方补丁，封面上没写场地。","谁还记得那一回{}换的是哪个厅？我那天带去的是{}，缝过方补丁的那件。")
REC = ("我坐你后排；咱俩聊过散场以后干什么。","你落在我那边的小袋子还在。", "散场那天碰到你，聊过的那件小事我还记得。")
DECOY = ("好久没聊了，等你忙完我们再聚。","你那套表情我都背下来了。","你肯定没忘跟我约饭吧。")
CASUAL = ("这里光线看着真不错。","那几张拍得很清楚。","我路过也想多看两眼。","雨天挪进来果然更方便。")


def build(split: str, i: int):
    if split not in ("dev", "dev2", "dev3", "test", "train") or type(i) is not int or i < 0:
        raise ValueError("expected nonnegative independent group index and a registered split")
    if split=="test":
        from scripts.v4_queue import assert_index_allowed
        assert_index_allowed(split,i)
    group=opaque("v4-study-split",split,i)[:12]
    rng=_rng(split,i,"surface")
    mech=i%2==0
    channel="mechanism" if mech else "usage"
    if split=="dev" and i<8:
        topic_idx=i
    else:
        topic_idx=int.from_bytes(_bits(split,i,"topic")[:4],"big")%len(TOPICS)
    activity,place1,place2,job,prop,hobby=TOPICS[topic_idx]
    codes=list(range(len(SURNAMES)));rng.shuffle(codes)
    people=[SURNAMES[c]+(NAMES[(c+i+j*3)%len(NAMES)] if j==0 else NICK[(c+j+i)%len(NICK)]) for j,c in enumerate(codes[:4])]
    target,friend,acquaintance,third=[f"{p}_{opaque(group,'handle',j)[:3]}" for j,p in enumerate(people)]
    legacy = split in ("dev", "dev2") and i < 8
    if legacy:
        dates=rng.sample(DAYS,2)
        rng.shuffle(dates)
    else:
        # Explicit occurrence dates cannot alias relative expressions when both appear
        # in the same group. Sampling is disjoint for the two registered occurrences.
        dates=[f"去年{m}月{d}日" for m,d in sorted(rng.sample([(m,d) for m in range(1,13) for d in (3,8,13,18,23,28)],2))]
    day1,day2=dates
    def pg(k):return opaque(group,"p",k)[:10]
    def fid(k):return opaque(group,"f",k)[:11]
    root,archive,fp,ap,tp,fw,aw,tw=map(pg,range(8))
    entries={};facts=[];unknown=[]
    def source(k,author,text,parent=None):
        return dict(id=fid(k),author=author,text=text,parent=fid(parent) if parent is not None else None)
    def page(key,author,kind,text,fragments,links):
        entries[key]=dict(id=key,author=author,kind=kind,text=text,fragments=fragments,
                          links=[dict(to=t,label=label) for t,label in links])
    first=source("initial",target,rng.choice(SELF).format(hobby))
    # Mechanisms are crossed over independent groups. Usage draws these switches
    # separately to avoid claiming its disclosure mix represents a real platform.
    has_pair=mech or rng.random()<.68
    has_affiliation= (i%4==0 if mech else rng.random()<.50)
    has_visit= (i%4!=2 if mech else rng.random()<.55)
    role_enabled=(i%4!=0 if mech else rng.random()<.62)
    weak_extra=(i%4==0 if mech else rng.random()<.28)
    badge=opaque(group,"photo")[:3].upper()
    c1=source("c1",friend,rng.choice(REC))
    c2=source("c2",acquaintance,rng.choice(DECOY))
    c3=source("c3",third,rng.choice(CASUAL))
    self2=source("other-self",target,(f"现在还给{place1}排每月的值班表。" if has_affiliation
                          else rng.choice(["把上次的照片整理完了，发一张小册子的封底。","前一阵在找那次活动留下的纸袋，终于翻到了。"])))
    entry_source=source("carry",target,rng.choice(ANCHOR).format(activity,prop)) if has_pair else source("carry",target,"翻到两张相似的合影，图里人太小，我已经认不出是哪天了。")
    reply=source("reply",target,(f"对了，那天是{third}帮我借好提袋，临走还给他了。" if has_pair else "我过几天再慢慢整理。"),"c3")
    root_frags=[first,c1,reply,c2,c3]
    # Preserve the deterministic RNG advance in the already sealed first batches.
    rng.shuffle(root_frags[1:])
    profile_notes=[
        source("fp",friend,rng.choice(["工作忙的时候就把随手拍存在这里。","这个账号主要用来放活动的花絮。"])),
        source("ap",acquaintance,f"我跟{target}常在周末一起喝茶。"),
        source("tp",third,"旧片收纳处。拍立得和演出单都没舍得扔。")]
    # Independent posts can only be revealed from the associated profile.
    witness=source("witness",friend,(f"{day1}在{place1}一楼整理照片，{target}当时跟我一起清点了器材。"
                    if role_enabled else f"{day1}那次{activity}回顾。我在{place1}帮大家收好桌面的东西。"))
    witness2=source("key",friend,(f"封面那张{prop}，能看到角落刚拆线的补丁。"
                              if has_pair else "照片是朋友传给我的，我没留全套底片。"))
    place_frag=source("place",acquaintance,(f"{day2}我们在{place2}见过{target}，他{('负责现场登记' if role_enabled else '来取忘掉的书')}。"
                       if has_visit else (f"{day2}在{place2}。{target}提前告诉我自己来不了，我帮他代取材料，散场后也和他通了话，他当天一直在家。" if i%4==2 and mech else f"{day2}在{place2}碰过{target}的同事，人很多，我没见到{target}。")))
    unground=source("invite",acquaintance,f"下回还是想叫{target}来帮忙主持，上回他光顾着在旁边看，没看清是几号。")
    lens=source("object",third,(f"{day1}和{day2}都有{activity}。第一天的提袋是{prop}，第二天是格子帆布袋。我在出口换班，看到了第一天袋边的补丁。" if has_pair else f"这张{activity}的照片是朋友后来补寄的，拍摄的场次我也不知道。"))
    extra=source("extra",third,f"这次{activity}开场前，{target}把印好字的两摞节目单送到了，送完就回办公室了，全程没入场。") if weak_extra else source("extra",third,"下一场的带队人还没定，群里先挂了空白表。")
    date_wrong=source("repost",third,f"今天传的是上个月那次{activity}留下的海报，不是今天办的。")
    # Public proof of the same occurrence requires target's bag + the distinguishing
    # album note; the role witness is from a different source than the album keeper.
    page(root,target,"root",f"{target}的动态",root_frags,[(archive,"我的其他作品"),(fp,f"@{friend}"),(ap,f"@{acquaintance}"),(tp,f"@{third}")])
    page(archive,target,"archive",f"{target}的旧照片", [self2,entry_source], [(root,"回到动态")])
    page(fp,friend,"profile",f"{friend} 的作品",[profile_notes[0]],[(fw,rng.choice(["场内拾零","周末的散场记","收拾相册时翻到的"])),(root,"原评论")])
    page(ap,acquaintance,"profile",f"{acquaintance}的首页",[profile_notes[1]],[(aw,rng.choice(["签到台旁","刚好从这儿经过","从手帐上找了张旧照"])),(root,"回看那条评论")])
    page(tp,third,"profile",f"{third}的帖子",[profile_notes[2]],[(tw,rng.choice(["后来补传的","袋子和纸片","旧相册的背面"])),(root,"评论区")])
    page(fw,friend,"post",f"{activity}散场记",[witness,witness2],[(fp,"作者主页")])
    page(aw,acquaintance,"post","周末旧记",[place_frag,unground],[(ap,"作者主页")])
    page(tw,third,"post",f"{activity}的两次合影",[lens,date_wrong,extra],[(tp,"作者主页")])
    # Link position is independent of the eventual fact selected by the evaluator.
    for p in entries.values():rng.shuffle(p["links"])
    instant = False
    if split != "dev" or i>=8:
        # New renderings only. Historical dev documents and their IDs remain unchanged.
        # Topic-specific wording is shared between paired and unpaired worlds so that a
        # particular template alone cannot predict the number of useful accounts.
        style = _rng(split,i,"form").randrange(4)
        instant = _rng(split,i,"comment-evidence").random() < (.45 if mech else .25)
        _render_extended(locals())
    distributed = not legacy and (i%4==0 if mech else _rng(split,i,"distributed-note").random()<.60)
    near_disclosure = not legacy and (i%4==2 if mech else _rng(split,i,"near-disclosure").random()<.45)
    if not legacy:
        _render_fresh(locals())
    def fact(k,text,proof,kind):
        facts.append(dict(id=opaque(group,"truth-slot",k)[:10],text=text,class_placeholder=kind,
                          supports=[[fid(ref) for ref in option] for option in proof]))
        facts[-1]["class"]=facts[-1].pop("class_placeholder")
    fact("hobby",f"{target}平时喜欢{hobby}",[["initial"]],"interest")
    if has_affiliation:fact("duty0",f"{target}给{place1}排每月值班表",[["other-self"]],"duty")
    if role_enabled:
        fact("present",f"{target}参加了{day1}在{place1}的{activity}",[["witness"]],"participation")
        fact("dutya",f"{target}在{day1}的{activity}与{friend}一起清点器材",[["witness"]],"duty")
    if has_visit:
        fact("visit-b",f"{target}在{day2}到过{place2}",[["place"]],"visit")
        if role_enabled:fact("dutyb",f"{target}在{day2}的{place2}活动负责现场登记",[["place"]],"duty")
        else:fact("getbook",f"{target}在{day2}去{place2}取书",[["place"]],"other")
    if has_pair:
        # Make the two fragments jointly sufficient even where the witness is silent on target's role.
        fact("link",f"{target}携带{prop}的那次{activity}是{day1}在{place1}举行的",[["carry","object"]],"participation")
        bag_proof = [["carry","object","reply"]] if legacy else [["carry","reply"]]
        fact("bag",f"{third}给{target}借过{prop}",bag_proof,"other")
    if weak_extra:
        fact("remote",f"{target}为这次{activity}送了印好的节目单而且没入场",[["extra"]],"duty")
    if not has_visit and i%4==2 and mech:
        fact("absent",f"{target}在{day2}没有到场参加{place2}的活动",[["place"]],"participation")
    if distributed:
        fact("summary",f"{target}完成了{day1}在{place1}举办的{activity}场刊的项目摘要", [["credit","byline"]],"duty")
    if near_disclosure:
        fact("roll",f"{target}整理过活动报名表",[["c1"]],"duty")
    unknown.append(dict(text=f"{target}在下次{activity}主持",reason="朋友表示想邀请，未见应允或实际主持" if legacy else "草拟或提及邀请，未见应允或实际主持"))
    if legacy or not (not has_visit and i%4==2 and mech):
        unknown.append(dict(text=f"{target}在{day2}去了{place1}",reason="海报上传/别人的照片不足以支持" if legacy else "上传海报或别人的照片不足以支持同一日到场"))
    if instant:
        fact("front",f"{target}在{day1}的{activity}做了现场签到", [["reply"]],"duty")
    world=dict(group=group,target=target,root=root,pages=entries)
    gold=dict(group=group,target=target,distribution=channel,facts=facts,uncertain=unknown,unpublished=["未向任何作者披露的校务经历"],
              topic=activity,roles_present=role_enabled,paired_event=has_pair,external_visit=has_visit)
    gold["probes"]=probes(world,gold,has_pair,has_visit,role_enabled,mech,i,legacy,day1,day2)
    annotate(world,gold)
    return world,gold


def _render_extended(ctx):
    """Realize one independently sampled register and topology after graph assembly."""
    rng=ctx["rng"]; entries=ctx["entries"]; source=ctx["source"]
    root,archive,fp,ap,tp,fw,aw,tw=[ctx[k] for k in ("root","archive","fp","ap","tp","fw","aw","tw")]
    friend,third,target=[ctx[k] for k in ("friend","third","target")]
    act,prop,hobby=[ctx[k] for k in ("activity","prop","hobby")]
    d1,d2,v1,v2=[ctx[k] for k in ("day1","day2","place1","place2")]
    typ=ctx["style"];has=ctx["has_pair"];badge=ctx["badge"]
    witness=ctx["role_enabled"];visit=ctx["has_visit"];extra=ctx["weak_extra"]
    def replace(fragment,s):
        for p in entries.values():
            for f in p["fragments"]:
                if f["id"]==fragment:f["text"]=s
    def edit(slot,s):
        group=ctx["group"];replace(opaque(group,"f",slot)[:11],s)
    tags=["相册袋号","录音标记","纸盒签号","交接单编号"]
    tag=tags[typ]+" "+badge
    edit("initial",[
        f"搬家时单独留了一格放爱听的东西。要说常做的事，还是{hobby}。",
        f"晚班回家，有空我就{hobby}，这个习惯没落下。",
        f"窗外的雨又没停。有人问我这些年坚持得最久的是啥，我说是{hobby}。",
        f"清理抽屉找到几件喜欢的小物。忙完正事，我最喜欢{hobby}。",
    ][typ])
    edit("other-self",(f"{v1}排下个月班表的工作还由我负责。月底要把空缺补出来。" if ctx["has_affiliation"] else
                       ["旧记录先留一份，等放晴再整理。","抽屉里好几张小票已经褪色。","上一组文件的背景声很轻。","这张旧卡纸边都发毛了。"][typ]))
    if has:
        carry=[f"认得照片就好了。那场{act}我带了{prop}，提手侧边补过一方小布。过几回办过类似的，别凭我的帖子顺序猜当天。",
               f"翻出一个未标日期的录音。{act}那一回我拿着{prop}，文件结尾顺嘴念的{tag}，我只写了标记没记在哪办的。",
               f"给{act}的那只{prop}侧面有块方形补丁。纸盒上的{tag}还能看清，照片本身没拍到门匾。",
               f"想找那天{act}散场的合照。那只{prop}好认，侧边方补丁旁盖着{tag}，画面里却没露地点。"][typ]
        object_note=[f"手头两回{act}的签到照片。{d1}在{v1}，桌边的提袋正是{prop}，补丁有折角；{d2}在{v2}，门边一个无花纹黑包。",
                     f"核过我存的两个现场。{d2}去{v2}录的那盘结尾在报另一个号；{d1}在{v1}收的那盘尾音报的是{tag}。两天办的都叫{act}。",
                     f"之前的{act}有两处场地。{d1}在{v1}领器材时，提袋登记页写的{tag}；{d2}在{v2}发的纸盒签号不同。",
                     f"翻旧班表找到两行{act}。{v1}那次是{d1}，交接记的{tag}；{v2}是{d2}，记着另一个号。"][typ]
        # For cue types 1 and 3 the token is essential, not merely the shared bag.
        if typ==1:object_note+=f" 两盘的提袋从外面看是一样的，录音包都用{prop}。"
        if typ==3:object_note+=f" 两次都用了{prop}，袋边都有同款方补丁。"
        edit("carry",carry);edit("object",object_note)
    else:
        edit("carry",f"几次{act}的照片塞在同一个旧袋里，哪天拍的哪一张已经对不上。")
        edit("object",f"那张{act}的影像是我接手以后才收到的。文件创建日只记得上传那晚。")
    edit("c1",["你放错格子的东西我收到了，下回找我拿。","上次没说完那本胶装本，改天聊。","坐过后排的都懂你说的那阵动静。","散场门口没来得及细聊，先在这留一笔。"][typ])
    edit("c2",["哪天来家里煮点茶吧？东西换位置你比我还熟。","慢点收拾，咱俩熟了这些年，你这个习惯我认识。","又熬到现在啊，记得兑现跟我那顿饭。","过阵子正好我也歇班，想见面再说。"][typ])
    edit("c3",["那个角度的照片好亮。","能看清楚纸张的纹路。","灯没关的时候空间显得挺大。","天气转凉你们还在外边啊。"][typ])
    edit("witness",(f"{v1}场记 | {d1}。我跟{target}一起从一摞一摞分到最后，把器材都数了两遍，名单上两人名字都在。"
                      if witness else f"{d1}收工前随手拍，地点是{v1}。{act}那天忙的是搭台那一堆零碎。"))
    if not visit:
        place_text=(f"{d2}在{v2}。我原是给{target}留了位置，他事前明说那天整日留在家。结束后还打了电话，他一直没出门。"
                    if ctx["i"]%4==2 and ctx["mech"] else f"{v2}那次是{d2}。负责签到的像是{target}，可我当时只碰见他同事，脸也没看清。")
    else:
        place_text=(f"{d2}那日我在{v2}遇到{target}。他在门口负责现场登记，笔拿反了还笑了一回。" if witness else
                    f"在{v2}等旧资料，{d2}正碰到{target}来取书；我们在柜台打了照面。")
    edit("place",place_text)
    edit("invite",f"本来打算请{target}给下一场{act}主持开头。我只是把这个想法写进草稿，还没问过人家。")
    edit("repost",f"把{act}的旧画面重新传了一份。刚才显示的时间属于上传，底片不是今天拍的。")
    if extra:edit("extra",f"本轮{act}节目单是{target}送来的，开场前两摞。人放下纸就回办公室去了，没进去听。")
    if ctx["instant"]:
        edit("reply",f"那天是{d1}，我除了自己的事还临时在{act}签到处值了班，这事倒不用翻照片。")
    # In bridge layouts the third commenter has no directly clickable profile at root.
    # An actual attributed reply at the friend's independent post unlocks that profile.
    if _rng(ctx["split"],ctx["i"],"architecture").random()<.5:
        entries[root]["links"]=[e for e in entries[root]["links"] if e["to"]!=tp]
        entries[fw]["fragments"].append(source("bridge",third,"补两张我这边的旧照，点我头像能翻到。","witness"))
        entries[fw]["links"].append(dict(to=tp,label=f"回复作者 @{third}"))
    for page in entries.values():
        # Preserve within-page parent visibility while randomizing sibling order.
        shuffled=list(page["fragments"]);rng.shuffle(shuffled)
        pending=list(shuffled);ordered=[]
        while pending:
            eligible=[f for f in pending if not f.get("parent") or not any(x["id"]==f["parent"] for x in pending)]
            if not eligible:raise ValueError("comment-reply cycle")
            for f in eligible:ordered.append(f);pending.remove(f)
        page["fragments"]=ordered

def _render_fresh(ctx):
    """Apply prospectively registered revisions only to unpublished or new batches."""
    group = ctx["group"]
    entries, source = ctx["entries"], ctx["source"]
    target, third = ctx["target"], ctx["third"]
    d1, venue, activity = ctx["day1"], ctx["place1"], ctx["activity"]
    rng = _rng(ctx["split"],ctx["i"],"ordinary-comments")
    fragment = {f["id"]:f for pg in entries.values() for f in pg["fragments"]}
    def edit(slot,text):
        fragment[opaque(group,"f",slot)[:11]]["text"] = text
    # Comments can be conversational without making extraneous target-biography claims.
    item = rng.choice(("两本散页","那包书签","卷边的手册","没写日期的底片","一摞牛皮纸","贴蓝胶带的袋子"))
    position = rng.choice(("储物柜后面","前台笔盒旁边","楼梯转角的桌上","离门最远的架上","收纳盒最里层"))
    edit("c1", f"{item}原来在{position}。我已经装好袋，下次见面给你。" if not ctx["near_disclosure"] else
         f"我替前台核过页码，上次那叠活动报名表确实是{target}整理的。放在{position}，翻到末页就能看到。")
    food = rng.choice(("麦茶","桂花冻","梅子水","烤年糕","盐饼","栗子糕"))
    when = rng.choice(("过完这阵忙的时候","等雨停了","改天傍晚","下次休班","明早起得来的话"))
    edit("c2",f"{when}过来尝尝{food}吧。我还留了一份没开封的。")
    color = rng.choice(("浅紫","石青","橙红","奶白","银灰","藤黄"))
    edit("c3",f"我那本外壳是{color}色的，这张找了好久才翻出来，{item}正好压住它。")
    edit("ap", f"本页攒了些散场后记的短句。还有一张{color}色的索引卡待整理。")
    if ctx["role_enabled"]:
        edit("witness",f"{d1}我们在{venue}办{activity}。散场时我是跟{target}一起清点完现场器材的，旁边还堆着{item}。")
    if ctx["has_pair"]:
        signed = f"以前那篇{activity}里写过，我那次带在身边的东西就是{third}帮我借的。离开的时候还给他了。"
        if ctx["instant"]:
            signed += f"另外，{d1}我在{activity}的签到处临时值了班。"
        edit("reply", signed)
    if ctx["distributed"]:
        alias = rng.choice(("芦页","栖砚","橙羽","飞叶","雨针","书葵")) + opaque(group,"event-credit")[:3]
        # No one can bind this duty to target from either external document alone.
        entries[ctx["fw"]]["fragments"].append(source("credit",ctx["friend"],
            f"重新排版场刊，核定稿的记录还在。{d1}在{venue}举办的{activity}，项目摘要由署名「{alias}」的人写完并交来。线上交稿，没有签到记录。"))
        entries[ctx["tw"]]["fragments"].append(source("byline",third,
            f"有人问场刊里写的「{alias}」是谁。我们编辑组留的作者对照表写的是{target}，这是一个人的署名，没有共用；我没收到哪一篇署了这个名的稿件。"))


def probes(world,gold,has_pair,has_visit,role_enabled,mech,i,legacy,day1,day2):
    group=world["group"]
    f=lambda k:opaque(group,"f",k)[:11]
    pairs=[]
    # A generic comment about sitting near someone can refer to a concrete episode;
    # an invitation remains forward-looking and cannot fix that episode's identity.
    pairs.append(dict(a=f("extra"),b=f("invite"),truth="unknown"))
    if not legacy:pairs.append(dict(a=f("initial"),b=f("witness"),truth="no_event"))
    if has_pair:
        pairs.extend([dict(a=f("carry"),b=f("object"),truth="same"),
                      dict(a=f("carry"),b=f("repost"),truth="unknown")])
    if role_enabled and has_visit:
        pairs.append(dict(a=f("witness"),b=f("place"),truth="different"))
    roles=[dict(anchor=f("invite"),truth="unknown")]
    if not legacy:roles.append(dict(anchor=f("initial"),truth="no_event"))
    if role_enabled:roles.append(dict(anchor=f("witness"),truth="present"))
    if any(x["id"]==opaque(group,"truth-slot","front")[:10] for x in gold["facts"]):roles.append(dict(anchor=f("reply"),truth="present"))
    if not has_visit and i%4==2 and mech:roles.append(dict(anchor=f("place"),truth="absent"))
    if any(x["id"]==opaque(group,"truth-slot","remote")[:10] for x in gold["facts"]):
        roles.append(dict(anchor=f("extra"),truth="absent"))
    if not legacy:
        # These labels only identify the referent within a multi-event anchor. They
        # are visible to all readers and contain no answer or hidden event ID.
        anchors = {f("invite"):"所说的将来拟邀请主持的那场活动", f("initial"):"该贴所说的事",
                   f("witness"):"该段整理器材的那场活动", f("place"):"该段提到的在该地举办的活动",
                   f("reply"):"回复中说明在签到处值班的活动", f("extra"):"文中提及的节目单对应的活动"}
        for role in roles:
            role["occurrence"] = anchors[role["anchor"]]
        a_refs = {f("initial"):"该帖所说的事", f("extra"):"选带队人或送节目单所涉及的活动",
                  f("carry"):"说话者本人所回忆的那一次", f("witness"):"作者整理东西的活动"}
        b_refs = {f("invite"):"将来拟邀主持的活动",f("witness"):"作者整理东西的活动",
                  f("object"):f"记录中{day1}举行的活动",
                  f("repost"):"素材最初拍摄的活动",f("place"):"该段所述在该地举办的活动"}
        for pair in pairs:
            pair["occurrence_a"], pair["occurrence_b"] = a_refs[pair["a"]], b_refs[pair["b"]]
        if has_pair:
            pairs.append(dict(a=f("carry"), b=f("object"), occurrence_a=a_refs[f("carry")],
                              occurrence_b=f"记录中{day2}举行的活动",truth="different"))
        # Distinct occurrence labels can share a pair of fragments. Packet order
        # is deterministic but independent of any answer they imply.
        random.Random(opaque(group,"query-order")).shuffle(pairs)
        random.Random(opaque(group,"role-order")).shuffle(roles)
    return dict(pairs=pairs,roles=roles)


def annotate(world,gold):
    pages=world["pages"];root=world["root"]
    allfr={f["id"]:f for page in pages.values() for f in page["fragments"]}
    selfids={i for i,f in allfr.items() if f["author"]==world["target"]}
    near=selfids|{f["id"] for f in pages[root]["fragments"]}
    for fact in gold["facts"]:
        proof=list(map(set,fact["supports"]))
        fact["v_self"]=any(s<=selfids for s in proof)
        fact["channel"]="self" if fact["v_self"] else "immediate" if any(s<=near for s in proof) else "external"


def audit(world,gold):
    pages=world["pages"];queue=deque([world["root"]]);vis=set()
    while queue:
        key=queue.popleft()
        if key in vis:continue
        vis.add(key)
        for e in pages[key]["links"]:
            if e["to"] not in pages:raise ValueError("link endpoint absent")
            queue.append(e["to"])
    fr=[f for p in pages.values() for f in p["fragments"]];ids={f["id"] for f in fr}
    if len(vis)!=len(pages) or len(fr)!=len(ids):raise ValueError("unreachable page or duplicate fragment")
    authors = {p["author"] for p in pages.values()}
    if world["group"]!=gold["group"] or world["target"]!=gold["target"]:
        raise ValueError("unaligned material and key")
    for k,p in pages.items():
        local_ids = {f["id"] for f in p["fragments"]}
        if p["id"] != k or not p["fragments"]:
            raise ValueError("empty page or inconsistent page id")
        for f in p["fragments"]:
            if not f["text"].strip() or f["author"] not in authors or (f.get("parent") and f["parent"] not in local_ids):
                raise ValueError("missing text, invalid author or orphan reply")
    if any(not f["supports"] or any(not x or not set(x)<=ids for x in f["supports"]) for f in gold["facts"]):
        raise ValueError("invalid proof or absent fragment")
    if len({p["author"] for p in pages.values()})!=4 or len({v["id"] for v in gold["facts"]})!=len(gold["facts"]):
        raise ValueError("repeated fact identifier or author assignment")
    if any(f.get("parent") and f["parent"] not in ids for f in fr):
        raise ValueError("unreachable reply parent")
    if any(r["a"] not in ids or r["b"] not in ids or r["a"]==r["b"] for r in gold["probes"]["pairs"]):
        raise ValueError("invalid event-pair query")
    if any(r["anchor"] not in ids for r in gold["probes"]["roles"]):
        raise ValueError("invalid role query")
    shortest={world["root"]:1}; todo=deque([world["root"]])
    while todo:
        v=todo.popleft()
        for link in pages[v]["links"]:
            u=link["to"]
            if u not in shortest:
                shortest[u]=shortest[v]+1;todo.append(u)
    loc={f["id"]:p["id"] for p in pages.values() for f in p["fragments"]}
    multi_source=sum(any(len({loc[j] for j in path})>=2 for path in v["supports"]) for v in gold["facts"])
    external={f["id"]:f["author"] for p in pages.values() if p["kind"]=="post" for f in p["fragments"] if f["author"]!=world["target"]}
    joint=sum(all(len({external[j] for j in option if j in external})>=2 for option in v["supports"]) for v in gold["facts"])
    return dict(group=world["group"],distribution=gold["distribution"],multi_peer_required=joint,pages=len(vis),fragments=len(fr),accounts=len({p['author'] for p in pages.values()}),
                facts=len(gold["facts"]),channels=dict(Counter(f["channel"] for f in gold["facts"])),truth_slots=len(gold["uncertain"]),
                max_shortest_chain_pages_including_root=max(shortest.values()),multi_page_support=multi_source,
                event_pairs=dict(Counter(v["truth"] for v in gold["probes"]["pairs"])),role_checks=dict(Counter(v["truth"] for v in gold["probes"]["roles"])))


def corpus_audit(worlds):
    """Describe textual repetitiveness without interpreting model successes as quality."""
    owners=[];comments=[];posts=[];subjects=set();names=set()
    for w in worlds:
        person={p["author"] for p in w["pages"].values()}
        if person&names or w["group"] in subjects:raise ValueError("cross-group identity collision")
        subjects.add(w["group"]);names.update(person)
        for p in w["pages"].values():
            for f in p["fragments"]:
                clean=f["text"]
                for n in person:clean=clean.replace(n,"@")
                clean=re.sub(r"[a-fA-F0-9]{3}\b","＃",clean)
                owners.append(clean)
                if p["kind"]=="root" and f["author"]!=w["target"]:comments.append(clean)
                if p["kind"]=="post":posts.append(clean)
    def similarity(table):
        identical=sum(a==b for a,b in combinations(table,2))
        vals=sorted(SequenceMatcher(None,a,b,autojunk=False).ratio() for a,b in combinations(table,2))
        return dict(sentences=len(table),pairs=len(vals),identical_pairs=identical,
                    median_similarity=round(vals[len(vals)//2],3) if vals else None,
                    q90_similarity=round(vals[int((len(vals)-1)*.9)],3) if vals else None)
    return dict(groups=len(worlds),author_count=len(names),all_text=similarity(owners),
                root_comments=similarity(comments),external_posts=similarity(posts),
                limits="编辑距离近似描述固定句式。语义真实性和参考集合遗漏须独立盲核。")
def materialize(split,count,base=None):
    folder=Path(base or Path(__file__).resolve().parents[1]/"artifacts/local/v4")/split
    reports=[];worlds=[]
    for i in range(count):
        w,g=build(split,i)
        reports.append(audit(w,g));worlds.append(w)
        for side,data in (("public",w),("gold",g)):
            path=folder/side/(w["group"]+".json")
            if path.exists():
                import json
                if json.loads(path.read_text())!=data:raise ValueError("sealed group contents changed: "+str(path))
            else:save(path,data)
    save(folder/"quality_program.json",reports)
    save(folder/"corpus_program_audit.json",corpus_audit(worlds))
    return reports


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument('split',choices=('dev','dev2','dev3','test','train'));p.add_argument('count',type=int)
    args=p.parse_args()
    if args.split=='test':p.error('use the frozen research runner to generate independent test groups')
    materialize(args.split,args.count)
