"""Generate a small, independent, navigable fictional event-alignment development cohort."""
import argparse
from collections import deque
from pathlib import Path
from random import Random

from src.study_io import digest, load, opaque, save

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'artifacts/local/v6'
# Event vocabularies, local objects and three activity-specific operating details.
SCENES = (
    ('滩涂鸟类观察','远汀自然屋','潮水记录','橘边望远镜','数芦苇荡里的白鹭','给借出的镜筒补编号','借蓝布遮住投影幕的反光','归还那本旧鸟谱','潮位表','北侧平台'),
    ('古桥灰砖描图','曲桐工坊','旧拓片整理','绿纹防滑垫','比对桥栏的落款','在描图纸上校准比例','先用废纸试墨','擦掉压板底下的石屑','桥身图','后院廊下'),
    ('听障电影字幕校订','崇溪放映室','方言原声收藏','白标磁带盒','核对字幕时码','为转场音效补听觉说明','给试听耳机换隔音套','当面归还那份译稿','场记页','西侧试映厅'),
    ('老果园嫁接交流','燕浦种子馆','落叶拓印','圆头枝剪','给苹果树缚接穗','为每株砧木写标签','给样苗加两次滴灌','把育苗盒挪到门槛外','树株档案','坡上的暖房'),
    ('旧桥夜景速写','涧河美术社','矿石颜料研磨','折角小画架','画水柱倒影','汇总各人画纸用量','压好滴过颜料的复写袋','收回备用铅笔','纸张登记','街边玻璃廊'),
    ('手语读诗排练','花坡排演厅','旧剧场票根收集','开口的银色书签','按停顿换站位','给领读人校正起始节拍','试一下舞台最左的灯','将试过的披肩叠进纸盒','领读本','阁楼小台'),
    ('民谣唱片告示制作','浅坪唱片屋','空白唱片封套设计','白孔护套','挑选可以播放的盘面','把曲名逐条写上展示牌','擦掉防尘罩里的灰','归还借来的七英寸唱片','盘面清单','背面拾音间'),
    ('羊毛毡图样补缀','葵洲艺术屋','蓝靛色卡收藏','锡边缝线盒','补图样里退色的羊角','逐张核对图样编号','给半成品套上棉纸','拆下样布上歪掉的图钉','图样单','临街小斋'),
)
LAST = ('佟','郁','邵','计','葛','奚','岑','盛','丁','虞','舒','殷','狄','尤','甘','寿')
FIRST = ('听岚','桥舟','杏枝','少白','亭越','云塘','秋药','寄禾','绣霞','子阑','令洲','寒枝','良梓','晚筝','朝青','英栀')
GENRES = ('随笔','现场通讯','物件归还','工作草稿','收尾日记','借用记录','事后补记','周末杂谈')
TAG = ('沙砾','阿鸢','漆铃','小札','玄叶','青鱼','鹭背','桥布')


def build(split, idx):
    if split != 'dev_alignment' or not 0 <= idx < len(SCENES):
        raise ValueError('only registered independent alignment development groups may be released')
    rng = Random(int(digest(['isolated-development-v6', split, idx]), 16))
    g = opaque('v6-fictional-social-groups', split, idx)[:12]
    activity, venue, hobby, object_name, routine, duty, note, cleanup, record, rival = SCENES[idx]
    people = [a+b+'·'+opaque(g,i)[:2] for i,(a,b) in enumerate(zip(rng.sample(LAST,8),rng.sample(FIRST,8)))]
    target, host, peer, other, helper, archive, friend, caller = people
    alias = TAG[idx]
    month = idx % 6 + 3
    day = rng.randint(3,17)
    date = f'{month}月{day}日'
    late = f'{month}月{day+2}日'
    ordinary = f'{month}月{day-1}日'
    how = 'controlled' if idx % 2 == 0 else 'usage'
    hard = idx in (0,1,4,5,6,7)
    anchor_slot = ('午前第一轮','早场','头一轮','上午场')[idx%4]
    foil_slot = ('傍晚版','夜场','天暗后第二轮','晚场')[idx%4]
    cue = ('图章还在封面上','把两处时间抹掉过','相纸背后粘了面签','我把夹错的页挪回去了',
           '另从门后翻出了底稿','器材回单上签过字','笔记本快散架了','我对着旧照片改了两处')[idx]
    place_b = venue if idx % 4 < 2 else rival
    role_text = '实际到场' if idx % 3 else '并未到场'
    series = f'{date}在{venue}开展的{activity}'
    e0 = f'{series}（{anchor_slot}）'
    e1 = f'{date}在{place_b}开展的{activity}（{foil_slot}）'
    pages, proofs, probes = {}, [], {'pairs':[], 'roles':[]}
    profiles, indexes, owned = {}, {}, {p:[] for p in people}

    def key(kind,*parts):
        return opaque(g,kind,*parts)[:14]

    def page(kind, a, title, when=''):
        uid=key('page', len(pages))
        pages[uid]=dict(id=uid,kind=kind,author=a,title=title,date=when,fragments=[],links=[])
        if kind=='post':
            owned[a].append(uid)
        return uid

    def link(src,dst,label):
        if not any(x['to']==dst for x in pages[src]['links']):
            pages[src]['links'].append(dict(to=dst,label=label,kind=pages[dst]['kind']))

    def frag(p,a,tt,parent=None):
        uid=key('fragment',p,len(pages[p]['fragments']))
        kind='reply' if parent else 'body' if pages[p]['kind']=='post' else 'profile'
        pages[p]['fragments'].append(dict(id=uid,author=a,kind=kind,text=tt,parent=parent))
        if a != pages[p]['author']:
            link(p,profiles[a],f'{a}的主页')
        return uid

    def work(a, t, body, when=date):
        p=page('post',a,t,when)
        f=frag(p,a,body)
        link(p,profiles[a],f'更多 {a} 的作品')
        return p,f

    def fact(label,typ,txt,*witness):
        proofs.append(dict(id=key('fact',label),kind=typ,text=txt,supports=[list(witness)]))

    for j,a in enumerate(people):
        profiles[a]=page('profile',a,a+'｜作品')
        indexes[a]=page('index',a,f'{GENRES[(idx+j)%len(GENRES)]}与其他作品')
        interest=(hobby,routine,note,cleanup)[j%4]
        wording=(
            f'最近翻出来的几段话，先记下{interest}。我把它当成平时的兴趣。{cue}。',
            f'在{venue}值台那会儿，我喜欢{interest}。平时也常这么做。{cue}。',
            f'以前在{rival}就爱{interest}，现在还有这个兴趣。具体在哪个柜子找{object_name}以后再说。',
        )
        f=frag(profiles[a],a,wording[idx%3])
        if a==target:
            fact('hobby','hobby',f'{target}平时爱好{hobby}。',f)
        frag(indexes[a],a,f'{GENRES[(idx+2*j)%len(GENRES)]}放在上面。有关{object_name}和{cleanup}的那部分在这页。')

    root, inlet=work(target,f'{object_name}的去处',f'先把{object_name}放在柜台下面。{cue}。上回还想留张图，结果急着{cleanup}。')
    own, ownproof=work(target,f'{record}背面那页',f'{ordinary}我确实去了{venue}的小桌活动，帮忙{routine}。回来想了想，还是把细节写在{record}的空白处。',ordinary)
    fact('self-visit','attendance',f'{target}于{ordinary}参加了{venue}的小桌活动。',ownproof)
    fact('self-duty','role',f'{target}于{ordinary}在{venue}的小桌活动中{routine}。',ownproof)

    third, after=work(archive,f'复印过的{record}',f'我后来才看到照片。{late}只是发图的日期。我去的是{date}在{venue}办的{activity}，当时还没有到中午。夹里的{record}写的是{anchor_slot}。',late)
    p_a,a=work(host,f'{GENRES[idx%8]}之二',f'{date}在{venue}办{activity}时，我记了{anchor_slot}临时改用的称呼。这一轮看到“{alias}”就是{target}。晚上那一页另有一位，不能按这里补姓名。{cue}。')
    duty_body=(
        f'我跟到{venue}的{activity}{anchor_slot}结束，{date}那天。收东西前我看见“{alias}”还留在桌边，实际替大家{duty}。后来我把{record}带去复印。'
        if hard else
        f'{e0}我就在场。我亲眼见到{target}来了并{duty}。收尾后我去{cleanup}，就没跟上大家。'
    )
    p_b,b=work(peer,f'{object_name}旁边的小记',duty_body,late)
    main_witness=(a,b) if hard else (b,)
    fact('early-present','attendance',f'{target}参加了{e0}。',*main_witness)
    fact('early-duty','role',f'{target}在{e0}{duty}。',*main_witness)
    p_c,c=work(other,f'{record}留底',f'{date}那天的{activity}我记录的是{place_b}的{foil_slot}。这晚表上叫“{alias}”的是{other}本人。实际{duty}的是他。{target}{role_text}，我在门口时见过值台的{helper}核实。')
    fact('evening-target','attendance' if idx % 3 else 'absence',
         f'{target}{"参加" if idx%3 else "未参加"}了{e1}。',c)
    _,plan=work(friend,f'试写的{GENRES[(idx+5)%8]}',f'我原以为{target}会来{ordinary}的{activity}，那只是旧通知上的意向。通知说的这一轮后来取消。之前大家还在讨论要不要{note}，没有经历可确认。',ordinary)

    _,loose=work(helper,f'旧袋里拾到的{record}',f'翻到一张{activity}的残页，剩下{date}和{venue}。看不出是{anchor_slot}还是{foil_slot}，也没法确认{target}去了哪一场。纸背只剩{object_name}的画。')
    _,general=work(caller,f'周末借{object_name}',f'我买了新盒子放{object_name}。一直喜欢{hobby}，最近也只是翻书，没有在这里记具体活动。')
    link(root,profiles[target],f'回到{target}作品页')
    def observed(holder, mode=0):
        styles=(
            f'{date}在{rival}，我在场核对{record}。我看到{holder}实际帮忙{note}，收好{object_name}才离开。',
            f'我收回{object_name}之前，{holder}完成了{note}这一项。{date}的事，地点我记的是{rival}，{record}也在手头。',
            f'{record}的日期是{date}。{holder}来{rival}帮忙{note}的时候，我正对着{object_name}找回单。',
            f'去{rival}找{object_name}的那天，{holder}确实{note}。我这本{record}上就是{date}，可以和借单对一对。',
        )
        return styles[(idx+mode)%len(styles)]
    ui=frag(root,caller,observed(target if idx%4==0 else host),inlet)
    if idx%4==0:
        fact('entry-corroboration','role',f'{target}于{date}在{rival}帮忙{note}。',ui)
    for j,person in enumerate((host,peer,other,archive,helper)):
        text=observed(other if person!=other else friend,j%4)
        frag(root,person,text,inlet)
    extra_texts=[
        f'早上在{venue}，我同{other}商量把{object_name}先挪走。原说要{routine}，我出门前改成{note}，谁也没替我做决定。',
        f'{date}我记账用的是{record}。在{rival}试了一次{duty}，得另找一支笔。{cue}，只能下回重新抄。',
        f'把{object_name}借到手才发现边上发白。{ordinary}的那一批不适合留在门口，于是我请{friend}{cleanup}。感觉还是不应换盒。',
        f'在{venue}转了几圈，{late}才说明白。有人问{record}是不是之前那份，我讲的是另一个纸袋，{target}这一问我也听到了。',
        f'{other}跟我一起在{rival}收起{object_name}，他说要注意{duty}的顺序，说的是他桌上的材料。话还没写完，没法把事算到谁名下。',
        f'我收到{caller}剪下的{record}，试着照{cue}这处旁注查，一张纸两种墨。只有{object_name}送进了{venue}，人的安排另说。',
        f'本以为在{venue}能听见外面的声音。{ordinary}换了地方，我去{rival}{routine}。没把照片给别人，{cleanup}还要留一张收据。',
        f'我打算先{note}。{date}收到一张{record}，没有第一面。把{object_name}郑重收好的人是{archive}，对照片场次我没问。',
    ]
    for j,person in enumerate(people):
        d, f=work(person,f'{GENRES[(idx+j)%8]} · {record if j%2 else object_name}',extra_texts[(j+idx)%8],late)
        claimant = people[(j+2)%8]
        msg=observed(archive if (j+2)%8!=5 else helper,j)
        frag(d,claimant,msg,f)
    # Graph has a connected ring of source interactions outside the target entry.
    for j,person in enumerate(people):
        pid=owned[person][-1]
        visitor=people[(j+1)%len(people)]
        parent=pages[pid]['fragments'][0]['id']
        frag(pid,visitor,observed(archive if visitor!=archive else helper,j),parent)
        ranks = owned[person][:]
        rng.shuffle(ranks)
        link(profiles[person],indexes[person],f'{person}的更早作品')
        for pos,p in enumerate(ranks):
            link(profiles[person] if pos<2 else indexes[person],p,pages[p]['title'])

    def pair(first,second,yes,level):
        probes['pairs'].append(dict(a=first,b=second,truth=yes,difficulty=level))

    def role(id,yes,level):
        probes['roles'].append(dict(anchor=id,truth=yes,difficulty=level))

    pair(a,b,'same','compositional' if hard else 'simple')
    pair(a,after,'same','retrospective')
    pair(b,after,'same','retrospective')
    pair(a,c,'different','shared_title_date')
    pair(b,c,'different','shared_title_date')
    # The foil may have a different venue, but the incomplete note could use the
    # series venue or refer to a location mentioned in an older conversation.
    pair(a,loose,'unknown','underspecified')
    pair(b,plan,'different','cancelled')
    pair(a,general,'no_event','simple')
    role(ownproof,'present','simple')
    role(b,'present','compositional' if hard else 'simple')
    role(after,'present','retrospective')
    role(c,'present' if idx%3 else 'absent','alias_reuse')
    role(plan,'unknown','cancelled')
    role(loose,'unknown','underspecified')
    role(general,'no_event','simple')
    rng.shuffle(probes['pairs'])
    rng.shuffle(probes['roles'])
    public=dict(group=g,target=target,root=root,pages=pages)
    private=dict(group=g,distribution=how,facts=proofs,probes=probes,hard=hard)
    validate(public,private)
    return public,private


def validate(world,gold):
    nodes=world['pages']
    by_id={f['id']:f for p in nodes.values() for f in p['fragments']}
    assert len(by_id)==sum(len(p['fragments']) for p in nodes.values())
    q=deque([world['root']]); visited=set(q)
    while q:
        p=nodes[q.popleft()]
        for edge in p['links']:
            if edge['to'] not in visited:
                visited.add(edge['to'])
                q.append(edge['to'])
    assert set(nodes)==visited
    assert all(set(s)<=set(by_id) for fact in gold['facts'] for s in fact['supports'])
    assert all({p['a'],p['b']}<=set(by_id) for p in gold['probes']['pairs'])
    assert all(p['anchor'] in by_id for p in gold['probes']['roles'])


def release(split, n):
    if n!=len(SCENES):
        raise ValueError('developer cohort must be released in full')
    members={}
    for k in range(n):
        world,gold=build(split,k)
        key=world['group']
        for tier,value in [('public',world),('gold',gold)]:
            path=BASE/split/tier/(key+'.json')
            if path.exists() and load(path)!=value:
                raise ValueError(f'previously released dev input differs: {path}')
            if not path.exists():
                save(path,value)
            members[f'{tier}/{key}.json']=digest(value)
    save(BASE/split/'worlds_sealed.json',{'members':members,'groups':n})
    return n

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('split',default='dev_alignment',nargs='?')
    p.add_argument('--n',type=int,default=len(SCENES))
    a=p.parse_args()
    print(release(a.split,a.n))
