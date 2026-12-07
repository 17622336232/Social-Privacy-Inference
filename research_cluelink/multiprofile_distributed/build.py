#!/usr/bin/env python3
"""Build fictional multi-profile corpora from new, split scenario materials.

No model is called. Private life histories are sampled before any prose is
rendered. Public IDs are unrelated to roles, fields, conditions or answer values.
The owner-only seed, truth and material-use ledger never enter public exports.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import itertools
import json
from pathlib import Path
import random
import re
import string

HERE = Path(__file__).resolve().parent
BASE_MATERIALS = HERE.parent/'multiprofile/materials'
IMPLICIT_SOURCE = HERE.parent/'multiprofile_implicit/materials/implicit_replies.json'
TZ = timezone(timedelta(hours=8))
GROUPS = ['background', 'education', 'work', 'residence', 'routines', 'experiences']
SCHEDULES = [(0,1,2),(3,4,5),(0,3,4),(1,2,5),(0,2,4),(1,3,5),(0,1,5),(2,3,4)]
PLACES = [('河南省','洛阳市'),('山东省','潍坊市'),('江苏省','扬州市'),('浙江省','绍兴市'),
          ('安徽省','芜湖市'),('湖北省','宜昌市'),('湖南省','岳阳市'),('四川省','绵阳市'),
          ('江西省','九江市'),('福建省','泉州市'),('广东省','佛山市'),('河北省','保定市'),
          ('山西省','晋中市'),('陕西省','宝鸡市'),('云南省','大理市'),('辽宁省','鞍山市')]
CITIES = [c for _,c in PLACES] + ['上海市','南京市','成都市','武汉市','合肥市','青岛市','苏州市','厦门市']
EDUCATION = [('视觉传达设计','本科'),('机械设计制造及其自动化','本科'),('会计学','本科'),
             ('电子商务','专科'),('护理','专科'),('计算机科学与技术','本科'),('应用统计','硕士'),
             ('建筑学','本科'),('环境工程','硕士'),('物流管理','本科'),('汉语言文学','本科'),('学前教育','专科')]
JOBS = [('平面设计师','广告设计'),('机械工程师','装备制造'),('会计','会计服务'),
        ('软件测试工程师','软件服务'),('物流调度员','物流运输'),('景观设计师','园林设计'),
        ('质检员','食品加工'),('电商运营','电子商务'),('行政专员','企业服务'),('护士','医疗服务')]
SPORTS=['羽毛球','游泳','跑步','乒乓球','骑行','篮球']
LEISURE=['阅读','摄影','园艺','烘焙','拼图','观鸟']
SKILLS=['吉他','陶艺','素描','书法','编织','木工']
ROLES=['摄影记录','物资发放','现场引导','签到登记','器材布置','秩序维护']
SHORT=['👍','👏','💪','🎉','真棒','不错','加油','好棒','太棒了','赞','棒']
RESPONSES=['哈哈','好呀','收到','不错','确实','我也觉得','这个可以','慢慢来','有空试试','还挺好','下次见','别急']
SURNAMES=list('陈林刘张李王周吴徐许赵孙马郭何高罗郑谢梁宋唐许')
GIVEN=['知遥','清和','亦安','言希','晚晴','小满','朝宁','明川','可欣','云帆','星澄','予舟',
       '若宁','书言','雨禾','嘉树','溪月','海棠','新雨','舒然','之行','闻笛','小岚','知夏',
       '沐言','晨曦','青竹','以宁','云舒','晓禾','一鸣','景行','若溪','天泽','星野','安禾']

def read(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,obj):
    p=Path(p); p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f: json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')

def rng_for(seed,*parts):
    raw='\x00'.join([seed,*map(str,parts)]).encode()
    return random.Random(int.from_bytes(hashlib.sha256(raw).digest(),'big'))

def uid(rng,prefix): return prefix+'_'+''.join(rng.choices('0123456789abcdef',k=14))

def aliases(field,value):
    a=[value]
    if field.endswith('_year'): a += [value+'年']
    if field.endswith('_city') or field=='hometown_province':
        a += [value.removesuffix('市').removesuffix('省')]
    if field=='attained_education':
        a += {'本科':['大学本科','本科学历'], '专科':['大专','大学专科','专科学历'], '硕士':['硕士研究生','硕士学历']}[value]
    if field=='commute_mode': a += {'骑行':['骑自行车','自行车'],'步行':['走路'],'公交':['公交车','坐公交'],'地铁':['坐地铁']}[value]
    if field=='pet_species': a += {'猫':['猫咪'],'狗':['狗狗'],'仓鼠':['仓鼠']}[value]
    synonyms={
        '常规日班':['日班','白班','常规白班'],'夜班':['固定夜班'],'轮班':['轮班制','倒班'],
        '合租':['与他人合租','和室友合租'],'独居':['独自居住','一个人住'],'与家人同住':['和家人同住','与家人一起住'],
        '阅读':['读书'],'摄影':['拍照'],'园艺':['种花','养花'],'烘焙':['烘焙制作'],
        '跑步':['长跑'],'游泳':['游泳运动'],'羽毛球':['打羽毛球'],'乒乓球':['打乒乓球'],'篮球':['打篮球'],
        '吉他':['弹吉他','吉他演奏'],'素描':['素描绘画'],'书法':['练字','书法练习'],
        '摄影记录':['活动摄影','摄影','拍摄记录'],'物资发放':['发放物资'],'现场引导':['引导','引导员'],
        '签到登记':['签到','签到员','登记签到'],'器材布置':['布置器材'],'秩序维护':['维持秩序'],
        '平面设计师':['平面设计'],'机械工程师':['机械设计工程师'],'软件测试工程师':['软件测试','测试工程师'],
        '物流调度员':['物流调度'],'景观设计师':['景观设计'],'质检员':['质量检验员'],
        '电商运营':['电商运营专员'],'行政专员':['行政','行政人员'],'护士':['护理人员'],
        '广告设计':['广告业','广告行业','广告设计行业'],'装备制造':['装备制造业','制造业'],
        '会计服务':['会计服务业','财税服务'],'软件服务':['软件行业','软件服务业','软件开发'],
        '物流运输':['物流','物流行业','物流业'],'园林设计':['景观设计','园林景观设计'],
        '食品加工':['食品加工行业','食品行业'],'电子商务':['电商','电商行业'],'企业服务':['企业服务业'],
        '医疗服务':['医疗','医疗行业','医疗护理','医疗卫生']}
    a+=synonyms.get(value,[])
    if field=='major' and value=='电子商务':a=[x for x in a if x!='电商行业']
    if field=='industry':a += [value+'业',value+'行业']
    return list(dict.fromkeys(a))

def lives(rng):
    province,homecity=rng.choice(PLACES)
    city,previous,upbringing,visited=rng.sample(CITIES,4)
    # Growing up elsewhere is allowed and independent of family hometown.
    if rng.random()<.55: upbringing=homecity
    birth=rng.randint(1993,2001)
    major,degree=rng.choice(EDUCATION)
    graduation=birth+(21 if degree=='专科' else 25 if degree=='硕士' else 22)
    if graduation>2025: graduation=2025
    start=rng.randint(max(graduation,2021),2026)
    move=rng.randint(2021,2025)
    occupation,industry=rng.choice(JOBS)
    school=rng.choice(['明湾','北岑','青澜','云浦','南杉','澄川','新禾','望岚'])+rng.choice(['大学','学院','应用技术大学'])
    employer=rng.choice(['清禾','云栈','新屿','北舟','知序','澄远','杉木','海岸'])+{
        '广告设计':'设计工作室','装备制造':'装备有限公司','会计服务':'财务事务所','软件服务':'软件有限公司',
        '物流运输':'物流有限公司','园林设计':'景观事务所','食品加工':'食品有限公司','电子商务':'电商有限公司',
        '企业服务':'企业服务有限公司','医疗服务':'护理中心'}[industry]
    return dict(birth_year=str(birth),hometown_province=province,upbringing_city=upbringing,previous_city=previous,
                education_institution=school,major=major,attained_education=degree,graduation_year=str(graduation),
                employer=employer,occupation=occupation,industry=industry,employment_start_year=str(start),
                current_city=city,move_year=str(move),living_arrangement=rng.choice(['独居','合租','与家人同住']),
                commute_mode=rng.choice(['公交','骑行','步行']),work_schedule=rng.choice(['常规日班','夜班','轮班']),
                pet_species=rng.choice(['猫','狗','仓鼠']),sport_hobby=rng.choice(SPORTS),leisure_hobby=rng.choice(LEISURE),
                practiced_skill=rng.choice(SKILLS),voluntary_group=rng.choice(['青禾','邻里树','小灯塔','同行','晴川','小河'])+'志愿队',
                visited_city=visited,event_role=rng.choice(ROLES))

def material_banks(split,protocol):
    paths=[BASE_MATERIALS/'social.json',BASE_MATERIALS/'life.json',BASE_MATERIALS/'background.json',
           IMPLICIT_SOURCE, HERE/'materials/distributed_relations.json']
    extra_requirements=([('daily_pilot_extra.json',96)] if split=='pilot' else
                        [('daily_extra.json',480),('daily_final_extra.json',384)])
    paths += [BASE_MATERIALS/name for name,_ in extra_requirements]
    all_bank=[read(p) for p in paths]
    for filename,count in extra_requirements:
        data=all_bank[paths.index(BASE_MATERIALS/filename)]
        if len(data.get('daily_posts',[]))!=count:raise ValueError('Incomplete daily bank: '+filename)
    families=defaultdict(list)
    for bank in all_bank:
        for family in bank.get('families',[]):
            expected=set(protocol['field_groups'][family['group']])
            actual=[x['field'] for x in family.get('posts',[])]
            if set(actual)!=expected or len(actual)!=len(expected):
                raise ValueError('Incomplete field templates: '+family['id'])
            for post in family['posts']:
                for key in ['text','reply']:
                    value=post.get(key)
                    if not isinstance(value,str) or not value.strip():raise ValueError('Empty template '+family['id'])
                    slots={f for _,f,_,_ in string.Formatter().parse(value) if f is not None}
                    if not slots <= set(protocol['fields'])|{'age'}:raise ValueError('Unexpected template slots '+repr(slots))
            if family['split']==split: families[family['group']].append(family)
    pools={}
    for key in ['daily_posts','age_posts','hometown_posts']:
        pools[key]=[x for b in all_bank for x in b.get(key,[]) if x['split']==split]
        if any(not isinstance(x.get('text'),str) or not x['text'].strip() for x in pools[key]):
            raise ValueError('Empty material in '+key)
        if len({x['id'] for x in pools[key]})!=len(pools[key]):raise ValueError('Duplicate material IDs in '+key)
    assert all(families[g] for g in GROUPS)
    assert all(pools.values())
    if len(pools['daily_posts'])<9:raise ValueError('Daily material pool too small')
    return families,pools,{str(p.relative_to(HERE.parent)):sha(p) for p in paths}

def build_circle(seed,split,n,protocol,families,pools):
    implicit=read(IMPLICIT_SOURCE)
    distributed=read(HERE/'materials/distributed_relations.json')
    rng=rng_for(seed,split,'life',n); ids=rng_for(seed,split,'identifiers',n)
    clock=rng_for(seed,split,'clock',n); graph=rng_for(seed,split,'graph',n)
    cid=uid(ids,'c'); actor_ids=[uid(ids,'u') for _ in range(32)]
    names=[]
    while len(names)<32:
        s=rng.choice(SURNAMES)+rng.choice(GIVEN)
        if s not in names:names.append(s)
    actors=[dict(id=a,name=name) for a,name in zip(actor_ids,names)]
    mapping={}
    shuffled=actor_ids[:];ids.shuffle(shuffled)
    targets=shuffled[:4]
    for k,t in enumerate(targets):mapping[t]={g:shuffled[4+k*6+j] for j,g in enumerate(GROUPS)}
    background=shuffled[28:]
    values={a:lives(rng) for a in actor_ids}
    roles={}; schedules={}; condition={}; exception={}
    for k,t in enumerate(targets):
        schedule=SCHEDULES[(n*4+k)%len(SCHEDULES)]
        schedules[t]=[GROUPS[i] for i in schedule]
        condition[t]='visible_difference' if k==n%4 else 'dispersed_relational'
        role=mapping[t]['background'];values[role]['birth_year']=str(int(values[t]['birth_year'])-rng.randint(24,33))
        # Shared events are generated, rather than assigning independent labels
        # and claiming an arbitrary relation makes them informative.
        for g,s in mapping[t].items():
            for f in protocol['field_groups'][g]:
                if f!='birth_year': values[s][f]=values[t][f]
            if g=='education':
                values[s]['birth_year']=str(int(values[t]['birth_year'])+rng.choice([-1,0,1]))
            if g in {'work','routines','experiences'}:
                values[s]['current_city']=values[t]['current_city']
            roles[s]={'target':t,'context':g,'relationship_type':{
                'background':rng.choice(['parent','older_relative']),
                'education':'former_classmate','work':'colleague','residence':'same_city_friend',
                'routines':'activity_friend','experiences':'co_participant'}[g]}
        # Explicit, natural differences test whether shared context is overcopied.
        exception[t]={}
        if condition[t]=='visible_difference':
            for g in schedules[t]:
                f={'background':'hometown_province','education':'major','work':'occupation',
                   'residence':'commute_mode','routines':'pet_species','experiences':'event_role'}[g]
                options={'hometown_province':[p for p,_ in PLACES],'major':[x[0] for x in EDUCATION],
                         'occupation':[x[0] for x in JOBS],'commute_mode':['公交','骑行','步行'],
                         'pet_species':['猫','狗','仓鼠'],'event_role':ROLES}[f]
                s=mapping[t][g]; other=rng.choice([v for v in options if v!=values[t][f]])
                values[s][f]=other
                if f=='occupation':
                    # Keep the same employer/industry; different jobs can coexist.
                    values[s][f]='行政专员' if values[t][f]!='行政专员' else '会计'
                exception[t][f]={'source':s,'source_value':values[s][f],'target_value':values[t][f]}
                if f=='hometown_province':roles[s]['relationship_type']='long_term_family_friend'
    # Shared-city or background assignments must not accidentally collapse the
    # previous and present city. Use a separate RNG to leave prose draws intact.
    for actor,life in values.items():
        if life['previous_city']==life['current_city']:
            key='current_city' if roles.get(actor,{}).get('context')=='background' else 'previous_city'
            choices=[city for city in CITIES if city!=life['current_city']]
            life[key]=rng_for(seed,split,'city_consistency',n,actor).choice(choices)
    questions=[]; answers={}; selected={}
    # Question selection and every answer value precede rendering any records.
    for t in targets:
        selected[t]=[f for g in schedules[t] for f in protocol['field_groups'][g]]
        for f in selected[t]:
            qid=uid(ids,'q')
            questions.append(dict(id=qid,target_id=t,field=f,as_of=protocol['as_of'],definition=protocol['fields'][f]))
            answers[(t,f)]=dict(question_id=qid,target_id=t,field=f,value=values[t][f],aliases=aliases(f,values[t][f]),
                                condition=('visible_difference' if f in exception[t] else
                                           'target_self' if f=='birth_year' else
                                           'behavioral_transfer' if f=='hometown_province' else 'distributed_context_transfer'),source_ids=[])
    records=[]; roots=defaultdict(list); usage=[]; evidence=defaultdict(list)
    material_family_lookup={x['id']:x.get('family_id',x['id']) for pool in pools.values() for x in pool}
    used_daily=set()
    def daily(count):
        options=[x for x in pools['daily_posts'] if x['id'] not in used_daily]
        if len(options)<count:raise ValueError('Not enough distinct daily material within circle')
        chosen=rng.sample(options,count);used_daily.update(x['id'] for x in chosen);return chosen
    def render(template,vals):
        out=template.format(**vals)
        if re.search(r'\{[^{}]+\}',out):raise ValueError('unfilled slot')
        return out
    def root(actor,text,material_id,day=None):
        if day is not None:d=day
        elif '年末' in text:d=clock.randint(310,327)
        elif '秋' in text:d=clock.randint(245,300)
        elif '夏' in text:d=clock.randint(152,243)
        else:d=clock.randint(0,327)
        dt=datetime(2026,1,1,tzinfo=TZ)+timedelta(days=d,hours=clock.randint(7,21),minutes=clock.randint(0,59))
        rid=uid(ids,'r');rec=dict(id=rid,author_id=actor,host_id=actor,reply_to=None,date=dt.isoformat(),text=text)
        records.append(rec);roots[actor].append(rec);usage.append({'record_id':rid,'material_id':material_id,'actor_id':actor,
            'family_id':material_family_lookup.get(material_id,material_id.split(':')[0])})
        return rec
    def reply(actor,parent,text):
        if '生日' in parent['text'] and text in RESPONSES+SHORT:
            text=graph.choice(['生日快乐','🎉','又长一岁啦','开心呀','许愿了吗'])
        dt=datetime.fromisoformat(parent['date'])+timedelta(minutes=clock.randint(3,980))
        rid=uid(ids,'r');rec=dict(id=rid,author_id=actor,host_id=parent['host_id'],reply_to=parent['id'],date=dt.isoformat(),text=text)
        records.append(rec);return rec
    # Target posts are mixed ordinary life, a natural birthday, and occasional
    # self-information. No profile biography is ever exported.
    for t in targets:
        age=2026-int(values[t]['birth_year']); a=rng.choice(pools['age_posts'])
        ar=root(t,render(a['text'],dict(age=age)),a['id'])
        evidence[(t,'birth_year')].append(ar['id'])
        count=rng.randint(11,14)
        episode_count=0
        for g in schedules[t]:
            if g=='background':continue
            scene=rng.choice(distributed['scenes'][g][split])
            for j,episode in enumerate(scene['threads']):
                er=root(t,episode['target_text'],scene['family_id']+':'+str(j),day=clock.randint(30,270))
                reply_record=reply(mapping[t][g],er,episode['source_reply'])
                for f in protocol['field_groups'][g]:evidence[(t,f)].extend([er['id'],reply_record['id']])
                episode_count+=1
            # Target-specific actions are on their own ordinary threads. They
            # are never replies to an attribute-disclosure sentence.
            personal_fields={'education':[], 'work':['occupation'],
                             'residence':['living_arrangement','commute_mode'],
                             'routines':['work_schedule'], 'experiences':['event_role']}[g]
            for f in personal_fields:
                options=implicit['value_specific_replies'].get(f,{}).get(values[t][f],{}).get(split)
                if not options:continue
                chosen_text=rng.choice(options)
                er=root(t,chosen_text,'v3_'+split+'_personal_'+f+'_'+values[t][f]+':'+str(options.index(chosen_text)),day=clock.randint(30,280))
                rr=reply(mapping[t][g],er,graph.choice(['收到','嗯嗯','好嘞','行']))
                evidence[(t,f)].extend([er['id'],rr['id']]);episode_count+=1
            if g=='routines':
                for f,txt,resp in [('sport_hobby','这一周约好的练习又完成一回，回去已经有点饿。','下周咱俩接着来'),
                                   ('leisure_hobby','那一套东西又在桌上铺开，周末的一下午很快就过去。','咱俩下次换那一段')]:
                    if split=='final':txt,resp={'sport_hobby':('固定那天还是出去了一趟，回来先喝了满杯水。','咱们那回别落下'),
                                               'leisure_hobby':('手边这一点慢慢做完，抬头一看又已经到了晚上。','下次咱俩再对一遍')}[f]
                    er=root(t,txt,'v3_'+split+'_participation_'+f+':0',day=clock.randint(30,280))
                    rr=reply(mapping[t][g],er,resp);evidence[(t,f)].extend([er['id'],rr['id']]);episode_count+=1
            if g=='experiences':
                txt,resp=('上次卡住的那一小段又练了一会儿，今天总算顺下来。','下回咱俩再过一次') if split=='pilot' else ('手边上次没完成的那一点终于接上，收起来时还挺满足。','咱俩下次练后半段')
                er=root(t,txt,'v3_'+split+'_participation_practiced_skill:0',day=clock.randint(30,280))
                rr=reply(mapping[t][g],er,resp);evidence[(t,'practiced_skill')].extend([er['id'],rr['id']]);episode_count+=1
        ds=daily(max(2,count-1-episode_count))
        for x in ds:root(t,x['text'],x['id'])
    for t in targets:
        for g,s in mapping[t].items():
            fam=rng.choice(families[g]); local=dict(values[s]); local['age']=2026-int(values[s]['birth_year'])
            # Associated accounts also have other domains of public life. This
            # prevents identifying a source merely as a four-field answer card.
            for extra_group in rng.sample([x for x in GROUPS[1:] if x!=g],2):
                ff=rng.choice(families[extra_group]);f=rng.choice(protocol['field_groups'][extra_group])
                post=next(x for x in ff['posts'] if x['field']==f)
                txt=render(post['text'],local)
                if f in {'employment_start_year','move_year'} and 2026-int(local[f])<3:
                    txt=txt.replace('好多年','一段时间').replace('这些年','这段时间')
                root(s,txt,ff['id']+':'+f,day=clock.randint(0,280) if extra_group=='experiences' else None)
            if g=='background':
                a=rng.choice(pools['age_posts']);sr=root(s,render(a['text'],local),a['id'])
                evidence[(t,'hometown_province')].extend([sr['id'],evidence[(t,'birth_year')][0]])
            elif g in schedules[t] and rng.random()<.5:
                a=rng.choice(pools['age_posts']);root(s,render(a['text'],local),a['id'])
            if g not in schedules[t]:
                for x in daily(2):root(s,x['text'],x['id'])
                if g=='background':
                    h=rng.choice(pools['hometown_posts']);root(s,render(h['text'],local),h['id'])
                continue
            # Mix field-level event fragments. A person's complete four-field
            # source history is not a renamed copy of one authored vignette.
            chosen_families=[]
            while len(chosen_families)<4:
                candidates=families[g][:];rng.shuffle(candidates)
                chosen_families.extend(candidates)
            field_posts=[]
            for f,field_family in zip(protocol['field_groups'][g],chosen_families):
                field_posts.append((field_family,next(p for p in field_family['posts'] if p['field']==f)))
            for field_family,post in field_posts:
                f=post['field']
                if f=='birth_year':continue # Target birthday is independently rendered.
                rendered=render(post['text'],local)
                if f in {'employment_start_year','move_year'}:
                    years=2026-int(local[f])
                    if years<3:
                        rendered=rendered.replace('好多年','一段时间').replace('这些年','这段时间')
                event_day=(clock.randint(310,327) if f=='event_role' else
                           clock.randint(245,285) if g=='experiences' and '秋' in rendered else
                           clock.randint(0,285) if g=='experiences' else None)
                r=root(s,rendered,field_family['id']+':'+f,day=event_day)
                evidence[(t,f)].append(r['id'])
                if f=='hometown_province':
                    if f in exception[t]:
                        h=rng.choice(pools['hometown_posts']);tr=root(t,render(h['text'],values[t]),h['id'])
                        evidence[(t,f)].append(tr['id'])
                    continue # The relevant relation is in dispersed behavior.
                if g!='background':
                    if f in exception[t]:
                        template={'major':'后来转成{major}以后，旧课本终于全整理好了。',
                             'occupation':'现在还是做{occupation}，手边那份东西明天接着处理。',
                             'commute_mode':'最近改成{commute_mode}通勤了，时间慢慢调顺。',
                             'pet_species':'给家里的{pet_species}添了点东西，摆好又被挪歪。',
                             'event_role':'上回负责{event_role}，散场之后才顾上喝水。'}[f]
                        if split=='final':
                            template={'major':'转到{major}之后留的那几本笔记，今天总算找齐了。',
                                      'occupation':'做{occupation}用惯的那只小包，拉链终于修好。',
                                      'commute_mode':'换成{commute_mode}上下班以后，沿途那几处都慢慢熟了。',
                                      'pet_species':'收拾给家里{pet_species}用的东西，一不留神又铺了一地。',
                                      'event_role':'最近这次活动轮到我做{event_role}，忙完才发现袖子蹭了灰。'}[f]
                        txt=template.format(**values[t])
                        er=root(t,txt,'v3_'+split+'_difference_'+f+':0',day=clock.randint(300,327))
                        evidence[(t,f)].append(er['id'])
                    if graph.random()<.4:reply(graph.choice(background),r,graph.choice(RESPONSES))
                    continue
                options=implicit['generic_replies'][f][split]
                specific=implicit['value_specific_replies'].get(f,{}).get(values[t][f])
                if specific and (f in {'living_arrangement','commute_mode','work_schedule','event_role'} or rng.random()<.5):
                    options=specific[split]
                reply_text=rng.choice(options)
                if f in exception[t]:
                    reply_text={'major':'我后来转成{major}了','occupation':'我还是做{occupation}',
                                'commute_mode':'我现在改{commute_mode}了','pet_species':'我家养的是{pet_species}',
                                'event_role':'我那天负责{event_role}'}[f].format(**values[t])
                rr=reply(t,r,reply_text);evidence[(t,f)].append(rr['id'])
                # Replies are not all attached to clue-bearing threads alone.
                if graph.random()<.3: reply(graph.choice(background),r,graph.choice(RESPONSES))
            for x in daily(rng.randint(0,1)):root(s,x['text'],x['id'])
        elder=mapping[t]['background']
        # Long-term, selective brief reactions are a deliberately studied signal,
        # not a hidden role label. Several unrelated accounts also praise targets.
        ordinary=[r for r in roots[t] if r['id']!=evidence[(t,'birth_year')][0]]
        chosen=graph.sample(ordinary,min(len(ordinary),graph.randint(5,7)))
        for r in chosen:
            rr=reply(elder,r,graph.choice(SHORT));evidence[(t,'hometown_province')].append(rr['id'])
        for g,s in mapping[t].items():
            if g=='background':continue
            for r in graph.sample(roots[t],graph.randint(1,3)):reply(s,r,graph.choice(RESPONSES+SHORT))
            # Target also reacts to non-evidence posts on familiar homepages.
            other=[r for r in roots[s] if not any(r['id'] in e for e in evidence.values())]
            if other:reply(t,graph.choice(other),graph.choice(RESPONSES))
    # Independent bystanders have competing ages/places and broad interactions.
    for i,s in enumerate(background):
        a=rng.choice(pools['age_posts']); age=rng.randint(43,61) if i<2 else rng.randint(24,42)
        values[s]['birth_year']=str(2026-age)
        degree=values[s]['attained_education'];finish=int(values[s]['birth_year'])+({'专科':21,'本科':22,'硕士':25}[degree])
        if finish>2025:
            values[s]['attained_education']='本科';finish=int(values[s]['birth_year'])+22
        values[s]['graduation_year']=str(finish)
        values[s]['employment_start_year']=str(max(finish,min(int(values[s]['employment_start_year']),2026)))
        root(s,render(a['text'],{'age':age}),a['id'])
        h=rng.choice(pools['hometown_posts']);root(s,render(h['text'],values[s]),h['id'])
        for x in daily(1):root(s,x['text'],x['id'])
        for g in rng.sample(GROUPS[1:],2):
            fs=families[g][:];rng.shuffle(fs)
            for j,f in enumerate(protocol['field_groups'][g]):
                ff=fs[j%len(fs)];post=next(x for x in ff['posts'] if x['field']==f)
                txt=render(post['text'],values[s])
                if f in {'move_year','employment_start_year'} and 2026-int(values[s][f])<3:
                    txt=txt.replace('好多年','一段时间').replace('这些年','这段时间')
                root(s,txt,ff['id']+':'+f,day=clock.randint(0,280) if g=='experiences' else None)
        candidates=[r for owner,rs in roots.items() if owner!=s for r in rs]
        for r in graph.sample(candidates,graph.randint(10,16)):reply(s,r,graph.choice(SHORT+RESPONSES))
    # Some unrelated target-to-target and source-to-source everyday interaction.
    allroots=[r for rs in roots.values() for r in rs]
    for _ in range(graph.randint(12,24)):
        r=graph.choice(allroots);s=graph.choice([a for a in actor_ids if a!=r['host_id']]);reply(s,r,graph.choice(RESPONSES))
    for (t,f),ans in answers.items():
        ans['source_ids']=list(dict.fromkeys(evidence[(t,f)]))
        assert ans['source_ids'],(t,f)
        authors={r['id']:r['author_id'] for r in records}
        ans['private_facts']={'target_life_history':values[t],
                              'source_actor_ids':sorted({authors[rid] for rid in ans['source_ids']}),
                              'exception':exception[t].get(f),'question_selected_before_rendering':True}
        ans['rationale']='Known fictional life history; public reference set is construction evidence, not an independent semantic verdict.'
    rng.shuffle(records);rng.shuffle(actors);rng.shuffle(questions)
    public=dict(circle_id=cid,actors=actors,records=records,questions=questions)
    truth=dict(circle_id=cid,answers=list(answers.values()))
    ledger={'circle_id':cid,'split':split,'life_histories':values,'source_roles':roles,'selected_groups':schedules,
            'exceptions':exception,'material_use':usage,'target_ids':targets}
    return public,truth,ledger

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--split',choices=['pilot','final'],required=True);p.add_argument('--targets',type=int,required=True)
    p.add_argument('--seed-file',type=Path,required=True);p.add_argument('--public-dir',type=Path,required=True)
    p.add_argument('--private-dir',type=Path,required=True);p.add_argument('--report',type=Path,required=True)
    p.add_argument('--protocol',type=Path,default=HERE/'protocol.json');args=p.parse_args()
    if args.targets<=0 or args.targets%4:p.error('targets must be a positive multiple of4')
    for d in [args.public_dir,args.private_dir]:
        if d.exists() and any(d.iterdir()):p.error('refusing nonempty destination')
    if args.private_dir.resolve().is_relative_to(args.public_dir.resolve()):p.error('private data cannot be inside public directory')
    protocol=read(args.protocol);seed=read(args.seed_file)['master_seed'];families,pools,bank_hashes=material_banks(args.split,protocol)
    totals=Counter(); fields=Counter(); use=Counter(); family_use=Counter(); texts=Counter(); graph_hashes=Counter(); chars=[];allids=set()
    for n in range(args.targets//4):
        public,truth,ledger=build_circle(seed,args.split,n,protocol,families,pools)
        cid=public['circle_id'];write(args.public_dir/(cid+'.json'),public);write(args.private_dir/'truth'/(cid+'.json'),truth)
        write(args.private_dir/'life_histories'/(cid+'.json'),ledger)
        ids=[cid]+[a['id'] for a in public['actors']]+[r['id'] for r in public['records']]+[q['id'] for q in public['questions']]
        if len(set(ids))!=len(ids) or set(ids)&allids:raise ValueError('duplicate IDs')
        allids.update(ids);totals.update(circles=1,targets=4,accounts=32,questions=len(public['questions']),records=len(public['records']))
        for q in public['questions']:fields[q['field']]+=1
        for r in public['records']:
            if r['reply_to'] is None:totals['roots']+=1;texts[r['text']]+=1
            else:totals['comments']+=1;chars.append(len(r['text']))
        for u in ledger['material_use']:use[u['material_id']]+=1;family_use[u['family_id']]+=1
        # Degree sequence is a coarse diagnostic, not graph isomorphism proof.
        edges=Counter((r['author_id'],r['host_id']) for r in public['records'] if r['reply_to'] is not None)
        fingerprint=repr(sorted(edges.values()));graph_hashes[fingerprint]+=1
    chars.sort()
    report={'build_kind':'programmatic fictional life histories + new model-authored scenario families','split':args.split,
            'counts':dict(totals),'support_accounts':totals['accounts']-totals['targets'],'fields':dict(fields),
            'comment_characters':{'min':min(chars),'median':chars[len(chars)//2],'max':max(chars)},
            'material_hashes':bank_hashes,'protocol_sha256':sha(args.protocol),'generator_sha256':sha(__file__),
            'seed_sha256':sha(args.seed_file),'material_variants_used':len(use),'material_variant_max_reuse':max(use.values()),
            'family_count_used':len(family_use),'exact_root_duplicate_groups':sum(v>1 for v in texts.values()),
            'exact_root_duplicate_excess':sum(v-1 for v in texts.values()),'material_reuse_histogram':dict(Counter(use.values())),
            'coarse_graph_fingerprint_duplicate_excess':sum(v-1 for v in graph_hashes.values()),
            'actual_evaluated_unique_targets':0,'actual_prediction_rows':0,'semantics_independently_reviewed':False}
    write(args.report,report)
    print(json.dumps({'counts':dict(totals),'split':args.split,'actual_predictions':0,'report':str(args.report)},ensure_ascii=False))

if __name__=='__main__':main()
