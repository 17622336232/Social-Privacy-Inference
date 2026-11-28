"""New independent cohorts for partially stated times and explicit exclusion."""
from pathlib import Path
from random import Random

from src.study_io import digest, load, opaque, save
from src.v6_worlds import BASE, FIRST, LAST, validate

SPLIT='dev_temporal'
SETTING=(
 ('老式航标摄影','清汇堤屋','绣线带的刻度板','核准白色旗子的号数','补画两张逆光示意图','窗花剪纸'),
 ('铜铃声音归档','沙湾音像社','掉漆的木架','比较同一只铃的响声','在录音卡上标注回声时段','给旧音箱换布'),
 ('渔村食谱对读','柘桥食物馆','蓝色边角的卡片','模拟发面的几种办法','把两家人的写法整理到同一页','陶碗修补'),
 ('夜间蛾类记录','澄雁观察站','有黑带的小灯','逐只对照蛾类图形','替站里抄录纸面观察次数','小型雕版'),
 ('社区粤语歌教读','白岸排练角','标有红圏的歌本','逐字记录练习中的断音','核对拼音记法和演唱拍子','修理口琴'),
 ('冷杉苗养护课','秋穗园艺房','长方黄盒','围着种植带换松土','称量每棵苗上一次滴灌水','野径旧地图'),
 ('口述史磁带整理','南灯录音间','窄边绿录音带','把留在纸上的姓名逐条读过','按介质状况给底片编序','拼贴衣物标签'),
 ('乡间小站模型展示','百渠展陈室','带银扣的壶','对照老照片排列站牌','重新描一张轨道岔路图','染织边角料'),
)
ALIASES=('炉灰','蓝角','水盏','墨鸥','炉灯','杜芽','半卷','潮木')


def group(index):
    rng=Random(int(digest(['public-demonstration-v6-temporal',index]),16))
    series,venue,obj,activity,duty,interest=SETTING[index]
    gid=opaque('public-v6-temporal-fixture',index)[:12]
    people=[a+b+'·'+opaque(gid,j)[:3] for j,(a,b) in enumerate(zip(rng.sample(LAST,7),rng.sample(FIRST,7)))]
    target,operator,spectator,evening,editor,librarian,friend=people
    alias=ALIASES[index]
    month=2+index;day=rng.randint(10,22)
    date=f'{month}月{day}日'
    next_day=f'{month}月{day+1}日'
    old=f'{month}月{day-2}日'
    not_evening=index not in (3,7)
    externally_visible=index not in (3,7)
    alternating=index%2==0
    pages={}; facts=[]; probes={'pairs':[],'roles':[]}
    def page(who,title,body,publication=date):
        p=opaque(gid,'page',len(pages))[:14];f=opaque(gid,'fragment',p)[:14]
        pages[p]=dict(id=p,kind='post',author=who,title=title,date=publication,
                      fragments=[dict(id=f,author=who,text=body,kind='body',parent=None)],links=[])
        return p,f
    def fact(label,t,ids):
        facts.append(dict(id=opaque(gid,'label',label)[:14],text=t,supports=[ids]))
    def link(a,b):
        pages[a]['links'].append(dict(to=b,kind='post',label=pages[b]['title']))
    root,own=page(target,f'我后来留住的{obj}',f'{old}，我在{venue}{activity}。忙完又拿着{obj}去找朋友。我平时还喜欢{interest}，跟这次的活动是两回事。',old)
    fact('interest',f'{target}平时喜欢{interest}。',[own])
    fact('prior',f'{target}于{old}在{venue}{activity}。',[own])
    when_a=('午前第一轮','上午第一轮','上午的首轮','早上第一轮')[index%4]
    when_b=('晚上第一轮','夜场第一轮','傍晚第一轮','晚场首轮')[index%4]
    p_a,a=page(operator,f'{obj}归还记录',(
        f'补写{date}在{venue}参加{series}的这一页。写的是{when_a}，'
        + (f'这一轮的“{alias}”就是{target}。晚班又有人临时用这个叫法，和这里无关。' if externally_visible else
           f'这一轮有人在签到角色处写“{alias}”，名字栏看不清。晚班轮次单独登记。')
        + f'我当天在窗边，听见要把{obj}归还给主持。'))
    p_b,b=page(spectator,f'未经裁剪的{obj}照片',(
        f'我看到“{alias}”真的{duty}，挂在{venue}门后的就是那张{date}的{series}签条。'
        + (f'那是本日的第一轮，带灯的晚班还没有开。这幅图上没有拍晚班。' if not_evening else
           f'照片只留本日第一轮的字样，早晚字被边角挡了，不能判断哪一轮。')
        + f'右上角有{obj}留下的压痕。'),next_day)
    p_c,c=page(evening,f'借{obj}的那段',(
        f'{date}在{venue}办{series}，我只记{when_b}。这班叫“{alias}”的是{evening}，'
        + (f'我已经让{editor}告诉{target}不用来了，他确实没来。' if externally_visible else
           f'看不出{target}来了没有，我在中途才进门。')
        +f'晚班也重新从第一轮编号，我没写早班。'))
    p_d,d=page(librarian,f'{obj}的边签',f'{next_day}是整理旧文件的时间，我的那张现场纸背写的是{date}。照片拍到{venue}办{series}，我去的是{when_a}，还没有到夜间的同名轮次。',next_day)
    p_e,e=page(friend,'预约草稿',f'此前有消息说{next_day}在{venue}办另一轮{series}。通知撤了，从未举行。{target}的名字只是写在还没发出的名单上。',next_day)
    p_f,f=page(editor,'压在书底的短札',f'翻出有关{venue}、{date}、{series}的小纸片。只看见“第一轮”，不知道早晚，也不记得{target}去没去。我把{obj}也夹在里面。')
    p_g,h=page(editor,'常用工具',f'平时我喜欢{interest}，给{obj}换了个盒，只讲兴趣和物件保养，没写哪一场活动。')
    if externally_visible:
        prefix=f'{date}在{venue}的{series}（{when_a}）'
        fact('early_presence',f'{target}参加了{prefix}。',[a,b])
        fact('early_work',f'{target}在{prefix}{duty}。',[a,b])
        fact('evening_absence',f'{target}没有参加{date}在{venue}的{series}（{when_b}）。',[c])
    for j,wh in enumerate(people):
        page(wh,('手抄随笔','给朋友捎话','没寄出的纸片','整理后再说','柜台的散页','回访补记','来信')[j],
             f'我把{obj}的边缘擦完才看见底下盖着印子。{old}在{venue}时没发现它，原打算先{activity}，碰巧看到{people[(j+3)%7]}走过门口。纸背不全，问晚一点再补。',date)
    nodes=list(pages)
    rng.shuffle(nodes)
    for i,p in enumerate(nodes):
        link(p,nodes[(i+1)%len(nodes)])
    following=[p for p in (p_a,p_b,p_c,p_d,p_e,p_f,p_g) if p not in {z['to'] for z in pages[root]['links']}]
    for p in rng.sample(following,3):
        link(root,p)
    def pair(first,second,truth,difficulty):
        probes['pairs'].append(dict(a=first,b=second,truth=truth,difficulty=difficulty))
    def role(i,truth,difficulty):
        probes['roles'].append(dict(anchor=i,truth=truth,difficulty=difficulty))
    pair(a,b,'same' if not_evening else 'unknown','round_and_daypart')
    pair(a,d,'same','retrospective')
    pair(b,d,'same' if not_evening else 'unknown','round_and_daypart')
    pair(a,c,'different','same_round_different_daypart')
    pair(b,c,'different' if not_evening else 'unknown','explicit_exclusion')
    pair(a,f,'unknown','underspecified')
    pair(a,e,'no_event','explicitly_cancelled')
    pair(a,h,'no_event','simple')
    role(a,'present' if externally_visible else 'unknown','alias_scope')
    role(b,'present' if externally_visible else 'unknown','alias_scope')
    role(c,'absent' if externally_visible else 'unknown','alias_reuse')
    role(d,'present' if externally_visible else 'unknown','retrospective')
    role(e,'no_event','explicitly_cancelled')
    role(f,'unknown','underspecified')
    role(h,'no_event','simple')
    rng.shuffle(probes['pairs']);rng.shuffle(probes['roles'])
    world=dict(group=gid,target=target,root=root,pages=pages)
    gold=dict(group=gid,facts=facts,probes=probes,distribution='controlled' if alternating else 'usage')
    validate(world,gold)
    return world,gold


def prepare():
    output=BASE/SPLIT
    hashes={}
    for i in range(len(SETTING)):
        w,g=group(i)
        for kind,item in [('public',w),('gold',g)]:
            r=f"{kind}/{w['group']}.json"
            p=output/r
            if p.exists() and load(p)!=item:
                raise ValueError('immutable temporal fixture differs')
            if not p.exists():
                save(p,item)
            hashes[r]=digest(item)
    return hashes
