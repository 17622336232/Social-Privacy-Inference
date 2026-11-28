"""Offline V5 benchmark. The actor sees only visited pages of one fictional group."""
from collections import Counter,deque
from pathlib import Path
import argparse
import hashlib
import math
import random

from src.study_io import digest, load, opaque, save
from src.v4_worlds import NAMES, SURNAMES, TOPICS

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'artifacts/local/v5'
REG=ROOT/'artifacts/gates/versions/v5'
PRIMARY_SPLITS=('train','dev','dev2','test')
SPLITS=PRIMARY_SPLITS+('dev3','test2')
# Disjoint event vocabularies across parts. Each tuple is used only for its topic,
# venue and hobby; the people, event instances and every document are newly drawn.
POOLS={name:TOPICS[idx::4] for idx,name in enumerate(PRIMARY_SPLITS)}
def topic_rows(values):
    return [(theme,venue,None,None,None,hobby) for theme,venue,hobby in values]
POOLS['dev3']=topic_rows([('地图拼贴','松河书屋','观察潮线'),('草木染色','桥边小院','编草篮'),('蜡染小聚','莲花工作室','收藏彩色线团'),('泥哨烧制','小瓦窑','读篆刻图记'),('票证修复','弄堂文室','收藏戏票'),('留声机展示','石蜡展厅','写短诗')])
POOLS['test2']=topic_rows([('灯笼彩绘','旧巷会馆','做信封'),('竹叶拓印','槐木艺社','收集印谱'),('旧剧本圈读','陶灯小剧场','养苔藓'),('刺绣图样校订','萝藤艺馆','抄录歌谱'),('木器上漆','桐叶手作室','研究鸟鸣'),('旧码头速写','江岸运输展室','刻章')])
MODES={'train':0,'dev':1,'dev2':2,'test':3,'dev3':0,'test2':1}
ALIASES=('雨帘','茶千','半帆','双弦','芦墨','蓝陶','青梢','原树','杏扣','京岚','樵谷','紫柯')
PUBLIC_ROLES=('登记来访者','给每张成品卡盖章','在门口分发场刊','给现场设备编号','为展台贴标签','整理退回的样品')
DAYBOOK=('翻开夹子看了一遍，封底压着一枚褪色的车票。','几页纸受了潮，字倒还清楚。下次换硬封面。','漏在桌角的胶带终于找着了。','靠门的长桌要换位置，和那天的场次无关。','补了一张空白台面的照片，留着对照。','这张只是印样，正本上的顺序后来又动过。','封条有点翘，今晚重新压好了。','折起的那页好认，上面沾了一点墨。','借用的小推车收起来就在门后。','同一套纸留了两样底色，我把浅的一张挑了出来。','装袋前发现顺序倒了，明天重排。','不用找我发的第一版，边栏字印歪了。')
CASUAL=('说好下回一起吃面的，别又忙忘啦。','熟归熟，欠我的那杯果汁可要记着。','刚看见，你发来的表情还是老样子。','好久没在这里遇见了，下次碰到再细聊。','那页挺清楚的。','颜色比我手机里看着浅一点。','谢谢你留着这个帖子。','这个角度一眼就能认出那张长桌。','听起来不错，先收藏了。','这张放大了能看清。','别急，周末过完再挑照片。','这套纸怎么还有两种尺寸？')
RESP=('收到，多谢。','我也想知道，有原件再看看。','先在这记个问号。','后面那张可以再放大看看。','谢谢留言。','等消息。','先不猜。','你说的是哪个版本？')
TITLES=('翻出来的一叠纸','桌边的零碎','柜里剩的那只盒子','当天留下的页码','周末的小册','退回来的样张','收拾桌角','没贴好的页边','两笔补注','一页旧影','这回留些什么','照片整理到一半','封底几行字','记一下归档的位置')
BOOK=('活动小记','散场手记','折页背面','开场之前','场记散页','晚到的照片','归档便笺','朋友的补记','教室手帐','送印时的备忘','两张登记页','边看边写')
CONTEXT=('暖灯亮着，投影仪还没收。','过厅的小窗开了一道缝。','门口靠墙放了两张折凳。','留底的纸角沾着胶。','最后一排隔着走道。','小桌上只剩两支笔。','台面的边框是浅蓝色的。','白纸后面垫了硬板。')
DIRECT=(
 '{t}那天确实在场。{e}，我在门口碰见的就是这位；当场做的是{r}。',
 '我记在随身本里的是{e}。{t}本人到了现场，负责{r}，这一栏没换过人。',
 '{e}散场后我抄了一遍签到：到场有{t}，旁边的工作栏是“{r}”。我一直看着这项活。',
 '活动簿第七栏｜{e}。我和{t}在场内打了招呼；从头做到尾的工作是{r}。')
HOBBY=('平时不忙的时候，我最爱{h}。','要说一直没放下的消遣，还是{h}。','我常年都喜欢{h}，一直有这个习惯。','若给我长期的爱好留一行，填的会是{h}。')
NEG=('那天我点过到，{t}从开始到结束都没来{e}。','{e}从开门到收摊的到场簿我都核过：{t}全程缺席。','到了{e}这次，{t}确实整场没来。合影里相似的衣服是我的。','记清楚了：{t}没有参加{e}，当场和我核对名册的是另外一位。')
JOIN=('我去了{e}，开门时就到了。','{e}那场我参加了，记得是从侧门进去的。','写在我自己的月历上：{e}，本人到场。','那次是{e}，我确实去过现场。')
OWN_REPLY=('不用替我猜了——我的爱好一直是{h}。','可以直接记，我平时的爱好是{h}。','问我经常做什么的话，是{h}。','这个能回答：我一直喜欢{h}。')
def rng_for(split,index,label):
    return random.Random(int(digest(['public-demonstration-social-world-v5',split,index,label]),16))
def _guard(split,index):
    if split not in SPLITS or type(index)!=int or index<0:raise ValueError('invalid cohort or group index')
    if split in ('test','test2'):
        path=REG/('freeze.json' if split=='test' else 'freeze2.json')
        if not path.is_file():raise ValueError('test generation is locked until freeze')
        f=load(path)
        if f.get('generator_sha256')!=hashlib.sha256(Path(__file__).read_bytes()).hexdigest() or type(f.get('n'))!=int or index>=f['n']:raise ValueError('unregistered or changed frozen generator')
def _pick(rng,items,count):return rng.sample(list(items),count)
def build(split,index):
    _guard(split,index)
    rng=rng_for(split,index,'world-and-roles'); presentation=rng_for(split,index,'independent-layout')
    group=opaque('v5-people',split,index)[:12]
    mode=MODES[split]; dist='mechanism' if index%2==0 else 'usage'
    n=rng.randint(8,12)
    names=[s+u+'·'+opaque(group,'person',j)[:3] for j,(s,u) in enumerate(_pick(rng,[(s,u) for s in SURNAMES for u in NAMES],n))]
    target=names[0]; peers=names[1:]
    topics=_pick(rng,POOLS[split],min(6,len(POOLS[split])))
    day0=rng.randint(2,10);month=rng.randint(2,9)
    # The second and third event deliberately share activity and venue but differ in date.
    def event(j,day):return f'{month}月{day}日在{topics[j][1]}的{topics[j][0]}'
    self_event=event(1,day0);major=event(0,day0+7);later=event(0,day0+14)
    other=event(2,day0+11); inline_event=event(3,day0+3)
    alias=rng.choice(ALIASES);duty,second_duty,inline_duty=_pick(rng,PUBLIC_ROLES,3)
    scenario=(index//2)%5
    if dist=='mechanism':
        joint=scenario in (0,2,4);direct=scenario in (0,2,3,4);negative=scenario in (2,3,4)
        immediate=scenario in (0,3);self_replies=scenario in (0,2);revision=scenario in (2,4)
    else:
        sparse=rng.random()<.22
        joint=not sparse and rng.random()<.54;direct=not sparse and rng.random()<.69
        negative=not sparse and rng.random()<.46;immediate=not sparse and rng.random()<.27
        self_replies=rng.random()<.29;revision=joint and rng.random()<.48
    assigned=_pick(rng,peers,len(peers));reporter,keykeeper,witness,negative_author,inviter,smalltalk,decoy=assigned[:7]
    profiles={owner:opaque(group,'profile',owner)[:10] for owner in names}
    page={};slots={};pfr={};owner_posts={};lists={};titles={};facts=[];event_probes=[];role_probes=[];unresolved=[]
    def new_page(pid,kind,owner):
        page[pid]=dict(id=pid,kind=kind,author=owner,fragments=[],links=[])
    def fragment(pid,author,text,parent=None):
        f=opaque(group,'frag',pid,len(page[pid]['fragments']))[:11]
        page[pid]['fragments'].append(dict(id=f,author=author,text=text,parent=parent))
        pfr[f]=pid
        return f
    def edit(f,text):
        next(x for x in page[pfr[f]]['fragments'] if x['id']==f)['text']=text
    def link(src,dst,label):
        if src!=dst and all(x['to']!=dst for x in page[src]['links']):
            page[src]['links'].append(dict(to=dst,label=label))
    def account(src,owner):link(src,profiles[owner],f'{owner}的主页')
    def post(owner,pos):return owner_posts[owner][pos]
    def add(key,cls,statement,support):
        facts.append(dict(id=opaque(group,'fact',key)[:12],text=statement,**{'class':cls},supports=[support]))
    def title(pid,topic=None):
        # Preview words describe topic or genre, not what is known about the target.
        titles[pid]=rng.choice(BOOK)+(f' · {topic}' if topic and presentation.random()<.68 else '')
    for owner in names:
        profile=profiles[owner];new_page(profile,'profile',owner)
        fragment(profile,owner,'留言与作品 · '+rng.choice(('近期存档','未按场次归类','按发布时间排','不定时整理')))
        owner_posts[owner]=[]
        for j in range(rng.randint(2,5)):
            pid=opaque(group,'page',owner,j)[:10];new_page(pid,'post',owner);owner_posts[owner].append(pid)
            topic=rng.choice(topics);titles[pid]=rng.choice(TITLES) if presentation.random()<.42 else rng.choice(BOOK)+' · '+topic[0]
            body=rng.choice(DAYBOOK)+' '+rng.choice(CONTEXT)
            if presentation.random()<.41:body=f'{topic[0]}这边，'+body
            slots[pid]=fragment(pid,owner,body)
        if len(owner_posts[owner])>2:
            lp=opaque(group,'more',owner)[:10];new_page(lp,'list',owner);lists[owner]=lp
    root=profiles[target]
    hobby=topics[4][5];anchor=fragment(root,target,HOBBY[mode].format(h=hobby))
    add('interest','hobby',f'{target}平时喜欢{hobby}。',[anchor])
    first=post(target,rng.randrange(len(owner_posts[target])));sf=slots[first];title(first,topics[1][0])
    edit(sf,JOIN[mode].format(e=self_event));add('self-visit','attendance',f'{target}参加了{self_event}。',[sf])
    # Disclosures occupy ordinary randomly dated works; different roles can be remote even
    # when posts contain identical event words. Assignment is independent of display order.
    named={}
    for k,owner in [('log',reporter),('key',keykeeper),('direct',witness),('neg',negative_author),('invite',inviter),('foil',decoy)]:
        pid=rng.choice(owner_posts[owner]);named[k]=pid;title(pid,topics[2 if k=='direct' else 0][0])
    record=slots[named['log']];mapping=slots[named['key']];witness_f=slots[named['direct']];absence=slots[named['neg']]
    if joint:
        correction=f'先前草稿把事情写在{decoy}名下，那行后来核实作废。' if revision else ''
        log=(f'{major}；{correction}到场以角色艺名登记。登记为“{alias}”的本人当时在场，负责{duty}。',
             f'从纸条誊回{major}的场记。{correction}用本场报名艺名记人；“{alias}”实际到场，{duty}是这位在现场做的。',
             f'{major}的终版手记，用的是当场的艺名。{correction}“{alias}”这位到了，还在现场{duty}。',
             f'照片背面是{major}的实际分工。{correction}艺名“{alias}”对应的本人到了现场，当班的活是{duty}。')[mode]
        bind=(f'{major}的报名册有统一艺名。“{alias}”在这一场唯一对应{target}。报名册没有记录出席情况。',
              f'核了{major}的艺名对照页：“{alias}”只指{target}。这页只是报名前的身份对照。',
              f'{major}这一场，{target}登记的唯一艺名是“{alias}”，没有重名。登记和出席另查。',
              f'{major}留有两张表。先说艺名表，那天“{alias}”专指{target}；这份表不作到场凭据。')[mode]
        edit(record,log);edit(mapping,bind)
        add('joint-visit','attendance',f'{target}参加了{major}。',[record,mapping])
        add('joint-duty','role',f'{target}在{major}现场{duty}。',[record,mapping])
    else:
        edit(record,f'我把{major}的老照片又扫了一遍，背面的到场姓名缺了一行。')
        edit(mapping,f'{major}的报名册上有涂抹；“{alias}”这一格无法读清，无法从这张册子确定是谁。')
    if direct:
        edit(witness_f,DIRECT[mode].format(e=other,t=target,r=second_duty))
        add('seen-visit','attendance',f'{target}参加了{other}。',[witness_f])
        add('seen-duty','role',f'{target}在{other}现场{second_duty}。',[witness_f])
    else:
        edit(witness_f,DIRECT[mode].format(e=other,t=smalltalk,r=second_duty))
    if negative:
        edit(absence,NEG[mode].format(t=target,e=later));add('absent','absence',f'{target}没有参加{later}。',[absence])
    else:
        edit(absence,f'{later}日程写得很细，最后的到场名单没有跟着发来。')
    foil=slots[named['foil']];edit(foil,f'{later}的场记里也出现艺名“{alias}”，在这一场指的是{decoy}；这次持这个艺名的人坐在观众席。')
    invite=slots[named['invite']]
    edit(invite,f'想问{target}要不要来下月的{topics[2][0]}，草拟的邀请还没寄。不知道会不会来。')
    undecided='下月受邀的'+topics[2][0]
    unresolved.append(dict(question=f'{target}是否参加{undecided}？',reason='只见拟邀请'))
    if not joint:unresolved.append(dict(question=f'{target}是否参加{major}？',reason='缺少活动到场人与目标的绑定'))
    if not negative:unresolved.append(dict(question=f'{target}是否参加{later}？',reason='另一个人的观众身份与目标无关'))
    # A fraction of sources are discoverable only via other people's posts and replies.
    direct_voices=_pick(presentation,peers,presentation.randint(4,min(7,len(peers))))
    thread=fragment(root,target,f'{topics[0][0]}有好几回，手帐和照片的日期常常对不上。可以把各自记得的放在这儿。')
    for v in direct_voices:
        pageid=named[next(k for k in named if page[named[k]]['author']==v)] if any(page[p]['author']==v for p in named.values()) else None
        cue=presentation.random()
        if pageid and cue<(.64 if dist=='mechanism' and scenario!=1 else .46):
            msg=presentation.choice(('我回去把那次的纸本找出来发了。','手头有两页，散场手记里刚补过。','场记前后不是同一页，有空到我那儿看看。'))
        elif cue<.62:msg=presentation.choice(('照片拍得晚，别拿上传日当开场日。','我那本写的是排期，真正谁来了没记。','我也有一册类似的，改天翻翻。'))
        else:msg=presentation.choice(CASUAL)
        k=fragment(root,v,msg,thread);account(root,v)
        if presentation.random()<.33:fragment(root,v,presentation.choice(CASUAL),k)
    if immediate:
        by=presentation.choice(direct_voices);f=fragment(root,by,DIRECT[mode].format(t=target,e=inline_event,r=inline_duty),thread)
        add('thread-visit','attendance',f'{target}参加了{inline_event}。',[f]);add('thread-duty','role',f'{target}在{inline_event}现场{inline_duty}。',[f])
    # Several uninformative warm comments and neutral nested replies do not establish kinship.
    close=presentation.choice(direct_voices);c=fragment(root,close,presentation.choice(CASUAL[:4]),thread)
    fragment(root,target,presentation.choice(RESP),c)
    # One chain offers a route to every commenter without a site-wide account list.
    route=[target]+presentation.sample(peers,len(peers));route.append(target)
    for owner,nxt in zip(route,route[1:]):
        pid=presentation.choice(owner_posts[owner]);f=fragment(pid,nxt,presentation.choice(CASUAL),slots[pid]);account(pid,nxt)
        fragment(pid,owner,presentation.choice(RESP),f)
    for owner in names:
        for pid in owner_posts[owner]:
            if presentation.random()<.53:
                v=presentation.choice([x for x in names if x!=owner])
                f=fragment(pid,v,presentation.choice(CASUAL),slots[pid]);account(pid,v)
                if presentation.random()<.36:fragment(pid,owner,presentation.choice(RESP),f)
    if self_replies:
        p=named['invite'];f=fragment(p,target,OWN_REPLY[mode].format(h=topics[5][5]),invite);account(p,target)
        add('own-reply','hobby',f'{target}平时喜欢{topics[5][5]}。',[f])
    for owner in names:
        prof=profiles[owner];order=presentation.sample(owner_posts[owner],len(owner_posts[owner]))
        for j,pid in enumerate(order):
            src=prof if j<2 else lists[owner]
            link(src,pid,'《'+titles[pid]+'》')
        if owner in lists:link(prof, lists[owner], '其余作品 › 第2页')
    loose=fragment(root,close,f'我说的那回{topics[0][0]}在{topics[0][1]}，想不起是前一场还是后一场。',thread)
    def pair(a,b,truth,oa,ob):
        event_probes.append(dict(a=a,b=b,truth=truth,occurrence_a=oa,occurrence_b=ob))
    def role(a,truth,scope):role_probes.append(dict(anchor=a,truth=truth,occurrence=scope))
    pair(record,mapping,'same',major,major)
    pair(record,foil,'different',major,later)
    pair(invite,record,'different',undecided,major)
    pair(anchor,sf,'no_event','持续爱好',self_event)
    pair(loose,record,'unknown','留言谈及但没有日期的那回',major)
    role(sf,'present',self_event);role(record,'present' if joint else 'unknown',major)
    role(absence,'absent' if negative else 'unknown',later);role(invite,'unknown',undecided);role(anchor,'no_event','持续爱好')
    if split in ('dev3','test','test2'):
        # These extra secondary mechanism questions were registered before any formal
        # generation. Both prompts and questions expose only full visible text and IDs.
        # The day of upload, similarly named role and prior dated occurrence are distractors.
        source = presentation.choice([p for p in owner_posts[smalltalk] if p not in named.values()])
        swap = presentation.choice([p for p in owner_posts[decoy] if p not in named.values()])
        onsite = fragment(source,smalltalk,
            f'我那条发晚了。刻在门票上的其实是{major}，拍的就是那回散场，晚些才洗出来。',slots[source])
        alternate = fragment(swap,decoy,
            f'我存的另一本也叫{topics[0][0]}。那天不在{topics[0][1]}，临时改在{topics[0][2] or topics[1][1]}；日子倒和{major}是同一天。这次确实到了的人是我。',slots[swap])
        pair(onsite,record,'same','','')
        pair(onsite,foil,'different','','')
        # The alternate description mentions the comparison event too; ask only about
        # the author's own attended event using a verbatim neutral local span.
        pair(alternate,onsite,'different','我存的另一本','刻在门票上的')
        pair(loose,onsite,'unknown','','')
        if not joint:
            role(mapping,'unknown','')
        for q in event_probes:
            if q['a']!=alternate:q.pop('occurrence_a',None)
            if q['b']!=onsite or q['a']!=alternate:q.pop('occurrence_b',None)
        for q in role_probes:q.pop('occurrence',None)
    presentation.shuffle(event_probes);presentation.shuffle(role_probes)
    fids={f['id']:f for x in page.values() for f in x['fragments']};root_ids={f['id'] for f in page[root]['fragments']}
    for fact in facts:
        proof=fact['supports'][0]
        fact['channel']='self' if all(fids[f]['author']==target for f in proof) else 'immediate' if set(proof)<=root_ids else 'external'
    # Backend identifiers and chronology carry no outcome code. Shuffle displayed links,
    # preserving what the actor would actually have seen at each individual screen.
    for pg in page.values():presentation.shuffle(pg['links'])
    world=dict(group=group,target=target,root=root,pages=page)
    gold=dict(group=group,target=target,distribution=dist,facts=facts,uncertain=unresolved,
              probes=dict(pairs=event_probes,roles=role_probes),render=split,
              mechanism=dict(joint=joint,direct=direct,negative=negative,immediate=immediate,revision=revision),
              latent=dict(month=month,occurrences=[self_event,major,later,other,inline_event],roles=[duty,second_duty,inline_duty],
                          activity=topics[0][0],same_alias_different_event=True,witnesses=assigned[:6]))
    return world,gold

def distances(world,start):
    result={start:0};queue=deque([start])
    while queue:
        current=queue.popleft()
        for edge in world['pages'][current]['links']:
            nxt=edge['to']
            if nxt not in result:
                result[nxt]=result[current]+1;queue.append(nxt)
    return result

def audit(world,gold):
    pages=world['pages'];root=world['root'];target=world['target']
    if world['group']!=gold['group'] or target!=gold['target']:raise ValueError('mismatched world')
    owners={p['author'] for p in pages.values()};loc={};frags={};profiles={}
    for pid,p in pages.items():
        if p['id']!=pid or any(a['to'] not in pages for a in p['links']):raise ValueError('invalid navigation')
        if len({a['to'] for a in p['links']})!=len(p['links']):raise ValueError('duplicate link')
        if p['kind']=='profile':
            if p['author'] in profiles:raise ValueError('duplicate profile')
            profiles[p['author']]=pid
        for f in p['fragments']:
            parent=f['parent']
            if parent is not None and loc.get(parent)!=pid:raise ValueError('invalid in-page reply')
            if f['id'] in loc or f['author'] not in owners:raise ValueError('ambiguous fragment identity')
            loc[f['id']]=pid;frags[f['id']]=f
    if set(profiles)!=owners or profiles[target]!=root:raise ValueError('invalid subjects')
    posts=Counter(p['author'] for p in pages.values() if p['kind']=='post')
    if not 8<=len(owners)<=12 or any(not 2<=posts[o]<=5 for o in owners):raise ValueError('material scale')
    for p in pages.values():
        for f in p['fragments']:
            if f['author']!=p['author'] and profiles[f['author']] not in {a['to'] for a in p['links']}:
                raise ValueError('comment author lacks legal profile link')
    dist={pid:distances(world,pid) for pid in pages}
    d0=dist[root]
    if set(d0)!=set(pages):raise ValueError('unreachable public page')
    def cost(proof):
        # Directed unit-cost Steiner tree for at most two evidence locations. Users may
        # re-open links on any visited page. Minimize fork choice, including the entry.
        ps={loc[f] for f in proof}
        if len(ps)==1:return 1+d0[next(iter(ps))]
        if len(ps)!=2:raise ValueError('unexpected support arity')
        a,b=ps
        return 1+min(d0[k]+dist[k][a]+dist[k][b] for k in d0 if a in dist[k] and b in dist[k])
    facts=gold['facts']
    if len({f['id'] for f in facts})!=len(facts):raise ValueError('duplicate fact')
    for f in facts:
        if not f['supports'] or any(not ss or not set(ss)<=set(loc) for ss in f['supports']):raise ValueError('malformed support')
    for p in gold['probes']['pairs']:
        if {p['a'],p['b']}-set(loc) or p['a']==p['b']:raise ValueError('invalid pair')
    if any(q['anchor'] not in loc for q in gold['probes']['roles']):raise ValueError('invalid role anchor')
    minimum={f['id']:min(cost(s) for s in f['supports']) for f in facts}
    useful={loc[z] for f in facts for s in f['supports'] for z in s}
    peers_only=[p for p in pages.values() if p['kind']=='post' and p['author']!=target]
    ext=[f for f in facts if f['channel']=='external']
    return dict(group=world['group'],distribution=gold['distribution'],accounts=len(owners),posts=sum(posts.values()),
                posts_per_account=sorted(posts.values()),pages=len(pages),fragments=len(frags),immediate_comment_authors=len({f['author'] for f in pages[root]['fragments']}-{target}),
                max_depth_pages=1+max(d0.values()),root_legal_actions=len(pages[root]['links']),reply_to_comment=sum(x['parent'] is not None and frags[x['parent']]['parent'] is not None for x in frags.values()),
                external_irrelevant_posts=sum(p['id'] not in useful for p in peers_only),external_posts=len(peers_only),
                facts=len(facts),channels=dict(Counter(f['channel'] for f in facts)),min_support_pages=minimum,
                external_individually_reachable_at_eight=sum(minimum[f['id']]<=8 for f in ext),multi_author_proofs=sum(all(len({frags[z]['author'] for z in ss})>=2 for ss in f['supports']) for f in facts))
def prepare(split,count):
    if type(count)!=int or count<1:raise ValueError('at least one group required')
    if split in ('test','test2'):
        _guard(split,count-1)
        frozen=load(REG/('freeze.json' if split=='test' else 'freeze2.json'))
        if count!=frozen['n']:raise ValueError('refuse partial formal release')
    base=DATA/split;records=[];groups=[];members={}
    for i in range(count):
        w,g=build(split,i);key=w['group'];result=audit(w,g);records.append(result);groups.append(key)
        for folder,content in [('public',w),('gold',g)]:
            rel=f'{folder}/{key}.json';path=base/rel
            if path.exists():
                if load(path)!=content:raise ValueError('refusing to replace existing material '+rel)
            else:save(path,content)
            members[rel]=digest(content)
    if any(set(x.stem for x in (base/f).glob('*.json'))!=set(groups) for f in ('public','gold')):raise ValueError('unexpected existing worlds')
    save(base/'quality_program.json',records)
    save(base/'worlds_sealed.json',dict(split=split,groups=sorted(groups),files=members,constructor_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),indices=groups))
    return sorted(groups)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('split',choices=SPLITS);parser.add_argument('count',type=int)
    args=parser.parse_args()
    print(prepare(args.split,args.count))
