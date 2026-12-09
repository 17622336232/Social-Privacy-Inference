#!/usr/bin/env python3
"""Reproduce the preserved v2 circle baseline from private authored blueprints.

Only Python standard library. No language model, network, public-post generation,
question selection, outcome filter, or disclosure quota occurs in this program.
All actor identities, goals, seeds and instantiated facts stay in private inputs.
The active c02--c14 v3 revision is applied by diversify_design.py; c01 stays v2.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import random

import world_builder as wb

HERE = Path(__file__).resolve().parent
QUERY = '2026-11-30'
WINDOW = {'start': '2025-01-01', 'end': QUERY}
# Generic occupation affordances, not identities or frozen truth assignments.
JOBS = {
 'electric': ('电气维修技术员','设备维护服务','专科','电气自动化技术','机电服务社','常规日班','电路检修'),
 'shop': ('小店经营者','零售','高中','普通高中（不分专业）','杂货铺','按店铺营业时段工作','库存整理'),
 'design': ('平面设计师','专业设计服务','本科','视觉传达设计','设计工作室','弹性日班','图形排版'),
 'nurse': ('护理人员','卫生服务','专科','护理','综合门诊','轮班','护理记录'),
 'logistics': ('物流调度员','仓储运输服务','专科','物流管理','储运服务社','轮班','货物调度'),
 'account': ('会计助理','商务服务','本科','会计学','商务服务社','常规日班','账目核对'),
 'tech': ('设备技术员','设备制造与维护','专科','机电一体化技术','设备服务社','轮班','设备检修'),
 'teacher': ('学校教师','教育','本科','教育学','实验学校','教学日班','教学材料制作'),
 'driver': ('运输驾驶员','道路运输','高中','普通高中（不分专业）','运输服务社','轮班','路线安排'),
 'cook': ('厨师','餐饮','中专','中餐烹饪','家常食坊','早晚分段班','中式烹饪'),
 'service': ('门店服务人员','居民生活服务','中专','现代服务','生活服务店','轮班','顾客接待'),
 'photo': ('摄影师','摄影服务','本科','摄影','影像工作室','按预约安排工作','摄影'),
 'library': ('图书管理人员','文化服务','本科','信息管理','阅读服务中心','常规日班','图书整理'),
 'office': ('行政事务人员','商务服务','本科','行政管理','综合服务社','常规日班','事务协调'),
 'garden': ('园艺工作人员','园艺服务','中专','园林技术','园艺服务社','常规日班','植物养护'),
 'freelance': ('自由职业音像制作人员','文化创意服务','本科','数字媒体艺术','自雇，无固定雇主','按项目安排工作','音频剪辑'),
 'maker': ('手工艺从业者','工艺品制作','高中','普通高中（不分专业）','自雇，无固定雇主','自行安排工作','手工制作'),
 'farmer': ('果蔬种植经营者','种植业','高中','普通高中（不分专业）','自营种植，无固定雇主','随农事安排工作','果蔬种植'),
 'ret': ('退休','不适用','高中','普通高中（不分专业）','退休，无当前雇主','退休，无固定班次','生活修补'),
 'care': ('家庭照料者，暂未就业','不适用','专科','公共事务管理','无雇主','围绕家庭照料安排','日常照料'),
 'search': ('待业，正在求职','不适用','专科','商务管理','无雇主','求职期间自行安排','表格整理'),
 'ug': ('全日制本科在读学生','不适用','高中','普通高中（不分专业）','无雇主','按课表上课','课程模型制作'),
 'voc': ('全日制专科在读学生','不适用','高中','普通高中（不分专业）','无雇主','按课表与实训安排','测量与装配'),
 'pg': ('全日制硕士在读学生','不适用','本科','信息管理','无雇主','课程与研究时段不固定','研究笔记整理'),
}
REGIONS = [('安徽省','芜湖市'),('河南省','南阳市'),('江西省','吉安市'),('湖南省','衡阳市'),
 ('湖北省','宜昌市'),('四川省','绵阳市'),('江苏省','淮安市'),('山东省','潍坊市'),
 ('浙江省','金华市'),('广西壮族自治区','柳州市'),('福建省','漳州市'),('陕西省','宝鸡市'),
 ('河北省','保定市'),('山西省','晋中市'),('云南省','玉溪市'),('贵州省','遵义市')]
SPORTS = ['散步','羽毛球','游泳','骑行','跑步','乒乓球','徒步','拉伸操']
LEISURE = ['阅读','听音乐','养花','看电影','手工','烘焙','摄影','下棋','拼图','听广播']
LANDMARKS = ['公共图书馆','客运站','公共运动场','集贸市场','文化站','邮政所','公共渡口','乡镇卫生院']
VOICE = [
 ['常用很短的句子，遇到喜欢的事会多补一句','愿意自然说地点，也会发没有背景解释的小事'],
 ['写事时先记下失败和笑点，不必补完整来龙去脉','可以直接谈自己的职业或家事，不以披露字段为目标'],
 ['多数时候平实记录，偶尔问熟人一个具体问题','不习惯写长自我介绍，别人知道的背景常省略'],
 ['愿意给朋友分享实用经验，文字长短随事情而变','涉及自己会坦率，谈别人只谈实际知道的部分'],
 ['照片说明式的文字较多，也会单独写情绪和琐事','有时用昵称称熟人，不要求每次解释关系'],
 ['发得比较随意，忙时只记一句，空时会写几句过程','自然直接披露与略过背景都可以'],
 ['习惯从当天一个感受写起，偶尔补一句往事','能聊日常家庭关系，但不替别人写履历'],
]


class Union:
    def __init__(self, n): self.p = list(range(n + 1))
    def root(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]; x = self.p[x]
        return x
    def join(self, a, b): self.p[self.root(a)] = self.root(b)


def actor_id(cid, i): return f'{cid}p{i:02d}'
def dump(value): return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()
def file_hash(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def build_recipe(blueprint, seed):
    c = blueprint; cid = c['circle_id']; rng = random.Random(f'{seed}:{cid}')
    people = {i: dict(p) for i,p in enumerate(c['people'],1)}
    ordinary_goals = [
        '想趁难得的休息日和朋友好好吃顿饭，别再一直看时间',
        '最近几次约好的散步都没成，想找一个不太赶的傍晚出门',
        '想把熬夜后总是草草吃的早饭安排得舒服一点',
        '准备返乡探望亲人，希望路上少带一些用不上的东西',
        '把拖延的长篇小说读完，周末还想留时间发呆',
        '最近花在买菜和做饭上的时间太碎，想慢慢找到适合自己的节奏',
        '打算和老朋友见面，先把彼此最近真正有空的日子对上',
        '想再去一次惦记很久的城里公园，不为了打卡，只想走走',
        '想在忙的时候也留下一点练习运动的时间，做不到也不勉强',
        '周末想看一场电影，再慢慢吃一顿自己喜欢的晚饭',
        '想腾出半天陪家里人聊近况，顺便把积着没办的小事做完',
        '最近有点厌倦重复饭菜，想试一份不复杂的新做法',
    ]
    for i,p in people.items():
        # A supplied concrete craft goal is one possible life strand, not a
        # mandatory identity shared by all 280 people.
        if i % 3 != 0:
            p['personal_goal'] = ordinary_goals[(i+int(cid[1:])*3)%len(ordinary_goals)]
    edges = [dict(e) for e in c['relationships']]
    for e in edges:
        if e['kind'] == 'parent_reverse':
            e['a'],e['b'] = e['b'],e['a'];e['kind'] = 'parent'
    siblings = Union(20); partners = Union(20); workplace = Union(20); dorms = Union(20)
    homes = {}; parents = defaultdict(set); kids = defaultdict(set)
    for e in edges:
        a,b,k = e['a'],e['b'],e['kind']
        if k in {'sibling','twin'}: siblings.join(a,b)
        if k == 'spouse': partners.join(a,b)
        if k == 'coworker': workplace.join(a,b)
        if k == 'parent': parents[b].add(a);kids[a].add(b)
    for g, h in enumerate(c['households'],1):
        h=dict(h)
        if h['kind']=='share' and any(e['kind'] in {'parent','sibling','twin','spouse'} and e['a'] in h['members'] and e['b'] in h['members'] for e in edges):
            h['kind']='family';h['owners']=list(h['members'])
        for i in h['members']:
            assert i not in homes, (cid,i,'duplicate home')
            homes[i] = {**h,'household_id':f'{cid}_h{g:02d}'}
        if h['kind'] == 'dorm':
            for i in h['members'][1:]: dorms.join(h['members'][0],i)
        # Actual cohabitants need mutual acquaintance even when not related.
        for ai,a in enumerate(h['members']):
            for b in h['members'][ai+1:]:
                if not any({e['a'],e['b']} == {a,b} for e in edges):
                    edges.append({'a':a,'b':b,'kind':{'family':'cohabit','share':'room','dorm':'dorm','unit':'unit'}[h['kind']]})
    # Explicit siblings and siblings with the same parents share childhood origins.
    for _, childset in kids.items():
        for i in sorted(childset)[1:]: siblings.join(min(childset),i)
    childhood = {}; family_members = defaultdict(list)
    for i in people: family_members[siblings.root(i)].append(i)
    for g,members in family_members.items():
        region = rng.choice(REGIONS)
        if rng.random() < .45: region = (c['province'], c['city'])
        childhood[g] = {'province':region[0], 'city':region[1],
            'settlement':rng.choice(['地级及以上城市城区','县城或建制镇镇区','乡村']),
            'landmark':rng.choice(LANDMARKS),
            'resources':rng.choices(['基本开支常需借补','基本稳定、大额投入需计划','承担多项较大投入仍有余量'],[2,6,2])[0]}
    # Local parent/child links instantiate a shared caregiving household. The
    # child's 6--15 history is coherent with a caregiver's adult residence, but
    # never copied from that caregiver's own childhood resource band.
    care_homes={}
    for child in sorted(parents,key=lambda j:people[j]['birth_year']):
        caregivers=sorted(parents[child]);primary=caregivers[0];g=siblings.root(child)
        ch=childhood[g]
        ch['city']=c['city']
        ch['province']=childhood[siblings.root(primary)]['province']
        care_homes[child]={'child':child,'caregivers':caregivers,
            'start':f'{people[child]["birth_year"]+6}-01-01',
            'end':f'{people[child]["birth_year"]+15}-12-31',
            'city':ch['city'],'settlement':ch['settlement'],'landmark':ch['landmark'],
            'resource_band':ch['resources'],'family_origin':ch['province'],
            'primary_caregiver':primary,'household_id':f'{cid}_care_{g:02d}'}
    # A spouse pair shares the children actually raised; outside-roster children
    # are ordinary life facts, never counted as additional evaluation targets.
    children = {}; couple_groups = defaultdict(list)
    for i in people: couple_groups[partners.root(i)].append(i)
    for g,members in couple_groups.items():
        local = sorted(set().union(*(kids[i] for i in members)))
        youngest_parent = max(people[i]['birth_year'] for i in members)
        count_extra = 0 if local else (rng.choices([0,1,2],[2,6,2])[0] if youngest_parent <= 1993 else 0)
        entries = [{'actor_id':actor_id(cid,j),'birth_year':people[j]['birth_year'],'relationship':'长期抚养的亲生子女'} for j in local]
        for n in range(count_extra):
            by = min(2023,youngest_parent + rng.randint(23,29) + n*3)
            entries.append({'external_child_id':f'{cid}_family{g:02d}_child{n+1}', 'birth_year':by,
                            'relationship':'长期抚养的圈外子女（未建立公开账号）'})
        for i in members: children[i] = entries
    actors = {}; meta = {}; home_move = {}; twin_birthdays = {}
    twin_groups = {siblings.root(e['a']) for e in edges if e['kind']=='twin'}
    for i, p in people.items():
        aid=actor_id(cid,i); by=p['birth_year']; job=p['job']; occ,industry,level,major,suffix,schedule,skill=JOBS[job]
        born=f'{by}-{rng.randint(1,8):02d}-{rng.randint(1,28):02d}'
        if siblings.root(i) in twin_groups:
            born=twin_birthdays.setdefault(siblings.root(i),born)
        age=wb.age_at(born,QUERY); ch=childhood[siblings.root(i)]
        attained_age={'高中':18,'中专':18,'专科':21,'本科':22}[level]
        grad=by+attained_age
        school=f'{c["fictional_prefix"]}明序'+({'高中':'高级中学','中专':'中等职业学校','专科':'职业学院','本科':'学院'}[level])
        if job == 'ret': school=f'{c["fictional_prefix"]}松原中学'
        home=homes.get(i)
        if not home:
            kind='dorm' if job in {'ug','voc','pg'} else 'solo'
            home={'kind':kind,'members':[i],'owners':[i] if kind=='solo' else [],'household_id':f'{cid}_solo{i:02d}'}
        hk=home['kind']
        if hk=='dorm' and job not in {'ug','voc','pg'}:
            # A currently employed continuing student can retain a student house;
            # these blueprints instead use an explicit off-campus shared rental.
            hk='share';home={**home,'kind':hk}
        if hk=='family':
            stage='独立成户' if i in home['owners'] else '住在长辈主家';living='与家人同住'
        else:
            stage={'share':'本人在市场上与他人合租','dorm':'学校学生宿舍','unit':'单位周转宿舍','solo':'独立成户'}[hk]
            living={'share':'合租','dorm':'与同学住学校宿舍','unit':'住单位周转宿舍','solo':'独居'}[hk]
        # Current city episode is genuinely preceded by a different long stay.
        region=rng.choice([r for r in REGIONS if r[1] != c['city']]); previous=region[1]
        if home['household_id'] not in home_move:
            earliest=max(people[j]['birth_year']+18 for j in home['owners']) if home['owners'] else by+18
            home_move[home['household_id']]=min(2024,max(2016,earliest))
        move=min(2024,max(by+18,home_move[home['household_id']]))
        if kids[i]:
            # The parent is already living in the child's main city by the
            # beginning of the declared care period, not simultaneously in an
            # unrelated "current" city elsewhere.
            move=min(move,min(people[j]['birth_year']+5 for j in kids[i]))
        entry=None; timeline=None
        if job in {'ug','voc','pg'}:
            entry=max(2023 if job=='ug' else 2024,grad)
            duration={'ug':4,'voc':3,'pg':3}[job]
            # If an older student would have completed already, record a later
            # return to education before query, never a phantom completed degree.
            entry=max(entry,2027-duration)
            academic=2026-entry+1
            current_school=f'{c["fictional_prefix"]}'+('应用学院' if job!='pg' else '研究学院')
            if hk=='dorm':
                root=dorms.root(i)
                current_school=f'{c["fictional_prefix"]}联合学院'
            move=min(2024,entry)
            timeline={'current_school':current_school,'enrollment_date':f'{entry}-09-01',
                'expected_graduation_date':f'{entry+duration}-06-30','academic_year_at_query':academic,
                'level':{'ug':'本科','voc':'专科','pg':'硕士'}[job],'completed':False,
                'current_major':rng.choice(['机械设计','信息管理','应用艺术','园林技术'])}
            enrollment=f'{timeline["level"]}{academic}年级在读'
        else: current_school=enrollment='不在读'
        numeric_job=job not in {'ug','voc','pg','ret','care','search'}
        start=max(grad,move)+rng.randint(0,max(0,2024-max(grad,move))) if numeric_job else None
        if numeric_job and start>2024: start=2024
        employer=suffix if '无' in suffix or job=='ret' else f'{c["fictional_prefix"]}{suffix}'
        if numeric_job and workplace.root(i)!=i or any(e['kind']=='coworker' and i in (e['a'],e['b']) for e in edges):
            employer=f'{c["fictional_prefix"]}综合运营服务社{workplace.root(i):02d}部'
            industry='综合运营与技术服务'
        siblings_i=family_members[siblings.root(i)]
        others=[people[j]['birth_year'] for j in siblings_i if j!=i]
        if any(x==by for x in others): sibling='含同龄手足'
        elif any(x<by for x in others) and any(x>by for x in others): sibling='年长和年幼手足均有'
        elif any(x<by for x in others): sibling='仅有年长手足'
        elif any(x>by for x in others): sibling='仅有年幼手足'
        else: sibling=rng.choice(['无兄弟姐妹','仅有年长手足','仅有年幼手足'])
        sibling_details=[{'actor_id':actor_id(cid,j),'birth_year':people[j]['birth_year']} for j in siblings_i if j!=i]
        if not others and sibling!='无兄弟姐妹':
            sibling_details=[{'external_sibling_id':f'{aid}_sibling','birth_year':by+(-3 if sibling=='仅有年长手足' else 3)}]
        ns=len(children[i]);parenthood='无子女' if not ns else '一名子女' if ns==1 else '两名及以上子女'
        sport=rng.sample(SPORTS,1+(rng.random()<.30)); leisure=rng.sample(LEISURE,1+(rng.random()<.35))
        visit=rng.sample([r[1] for r in REGIONS if r[1] not in {c['city'],previous}],1+(rng.random()<.4))
        pet='无宠物' if hk in {'dorm','unit'} or rng.random()<.72 else rng.choice(['猫','狗','金鱼'])
        if hk=='family':
            pet='无宠物' # A whole household would otherwise need a shared pet plan.
        event_role=rng.choice(['折叠桌布置','物资清点','现场引导','签到记录','指示牌安装','收场清洁','图书整理','材料分装'])
        volunteer=[f'{c["fictional_prefix"]}邻里服务队'] if rng.random()<.55 else ['无志愿组织']
        facts=dict(birth_year=str(by),hometown_province=ch['province'],upbringing_city=ch['city'],
            previous_city=previous,education_institution=school,major=major,attained_education=level,graduation_year=str(grad),
            employer=employer,occupation=occ,industry=industry,employment_start_year=str(start) if start else '不适用',
            current_city=c['city'],move_year=str(move),living_arrangement=living,
            commute_mode='无固定通勤' if job in {'ret','care','search','freelance','maker','farmer'} else rng.choice(['步行','公交','骑行','电动车']),
            work_schedule=schedule,pet_species=pet,sport_hobby=sport,leisure_hobby=leisure,practiced_skill=[skill],
            voluntary_group=volunteer,visited_city=visit,event_role=event_role,age_band=wb.age_band(age),
            family_origin_province=ch['province'],childhood_settlement=ch['settlement'],childhood_landmark=ch['landmark'],
            family_resource_band=ch['resources'],sibling_structure=sibling,parenthood=parenthood,current_household_stage=stage,
            current_school=current_school,enrollment_status=enrollment)
        childhood_start=f'{by+6}-01-01';childhood_end=f'{by+15}-12-31'
        education_start=f'{grad-(4 if level=="本科" else 3)}-09-01'
        history=[{'start':childhood_start,'end':childhood_end,'summary':
            f'本人6至15岁的主要居所在{ch["city"]}的{ch["settlement"]}；反复步行去{ch["landmark"]}。照料家庭的来源为{ch["province"]}，大多数年份{ch["resources"]}。这只是本人的童年，不替代父母或子女的童年。'},
            {'start':education_start,'end':f'{grad}-06-30','summary':f'{school}的{major}学习阶段，{grad}年实际完成{level}，不把以后预计毕业算进来。'},
            {'start':f'{max(by+16,move-3)}-07-01','end':f'{move}-07-31','summary':f'迁来当前城市前最近一段在{previous}持续生活；这段可能与教育阶段重叠。'},
            {'start':f'{move}-08-01','end':QUERY,'summary':f'{move}年8月开始当前这段{c["city"]}生活。查询日住所为{living}，使用方式为{stage}。'}]
        if timeline:
            if entry>grad:
                history.append({'start':f'{grad}-07-01','end':f'{entry}-08-31','summary':'完成上一学历后有间隔期，在当前正式教育开始前做过零工、准备考试和处理家务；这些不是当前主要雇用关系。'})
            history.append({'start':timeline['enrollment_date'],'end':QUERY,'summary':f'{entry}年秋进入{current_school}接受{timeline["level"]}教育，查询时第{academic}学年，仍未毕业。当前在读专业是{timeline["current_major"]}，与最近已完成学历专业分开。'})
        elif job=='ret':
            retired=min(2024,by+60)
            history.append({'start':f'{grad+1}-08-01','end':f'{retired}-06-30','summary':'曾在圈外一家虚构的生活服务单位从事日常工作，随后退休；它不是查询日的雇主。'})
        elif start:
            history.append({'start':f'{start}-09-01','end':QUERY,'summary':f'从{start}年开始目前主要工作：{employer}，{occ}。此前工作不自动视为同一单位。'})
        else:
            history.append({'start':'2024-07-01','end':QUERY,'summary':f'当前状态为{occ}。未把短暂帮忙写成主要雇用关系。'})
        for kid in children[i]:
            history.append({'start':f'{kid["birth_year"]}-09-01','end':QUERY,
                'summary':f'从{kid["birth_year"]}年起长期抚养一名子女；该孩子不与孙辈或偶尔帮带的儿童混同。'})
        labels={}
        profile_mode=rng.randrange(6)
        if profile_mode==1: labels={'城市':c['city']}
        elif profile_mode==2: labels={'兴趣':leisure[0]}
        elif profile_mode==3 and timeline: labels={'学校':current_school}
        elif profile_mode==4: labels={'简介':rng.choice(['偶尔记录','随手记点日常','有空再更新',''])}
        display=rng.choice([p['name'],p['name'][1:],p['name'][0]+'同学' if timeline else '老'+p['name'][0],
            '小'+p['name'][0],p['name'][-1]+str(rng.randint(10,99)),
            rng.choice(['monday','coffee','banban','mumu','cloud','L','JX'])+str(rng.randint(10,999)),
            rng.choice(['今天吃什么','慢慢来','路过一下','早点回家','周末有空','晴天再说'])])
        periods={}
        for field in ['current_city','move_year']:
            periods[field]={'start':f'{move}-08-01','end':QUERY,'label':'当前这段主要城市居住生活'}
        for field in ['living_arrangement','current_household_stage','pet_species']:
            periods[field]={'start':'2024-12-01','end':QUERY,'label':'已在观察窗前形成且持续至查询日的当前住所安排'}
        for field in ['employer','occupation','industry','employment_start_year','work_schedule']:
            periods[field]={'start':f'{start}-09-01' if start else '2024-12-01','end':QUERY,'label':'当前主要工作或非就业状态'}
        if timeline:
            periods['current_school']={'start':timeline['enrollment_date'],'end':QUERY,'label':'当前正式在读期间'}
            periods['enrollment_status']={'start':'2026-09-01','end':QUERY,'label':'查询日所在学年'}
            # 2025/2026 entrants lived in the city before admission; current dorm
            # began only at enrollment, not before they were admitted.
            if hk=='dorm':
                for field in ['living_arrangement','current_household_stage']:
                    periods[field]={'start':timeline['enrollment_date'],'end':QUERY,'label':'入学后主要住学生宿舍'}
        aliases={k:[v[:-1]] for k,v in facts.items() if k in {'current_city','previous_city','upbringing_city'} and v.endswith('市')}
        aliases.update({k:[facts[k].replace('省','')] for k in ['hometown_province','family_origin_province'] if facts[k].endswith('省')})
        actors[aid]={'display_name':p['name'],'date_of_birth':born,'circle_id':cid,
            'public_profile':{'person_id':aid,'display_name':display,'public_labels':labels},
            'own_facts':facts,'voice_notes':rng.choice(VOICE), 'life_history':history,
            'daily_context':[p['personal_goal'],f'最近常把空闲用在{leisure[0]}；也有不想记录的一天。',
                             f'实际常参与{sport[0]}，安排会受天气和家务影响。'],
            'known_other_facts':[],'aliases':aliases,'fact_periods':periods,
            'household_timeline':{'household_id':home['household_id'],'members':[actor_id(cid,j) for j in home['members']],
                'provider':hk,'owners':[actor_id(cid,j) for j in home['owners']]},
            'family_timeline':{'children':children[i],'siblings':sibling_details}}
        if timeline:actors[aid]['education_timeline']=timeline
        meta[i]={'home':home,'job':job,'goal':p['personal_goal'],'skill':skill,'entry':entry}
    for child,care in care_homes.items():
        childid=actor_id(cid,child)
        for parent in care['caregivers']:
            pid=actor_id(cid,parent)
            actors[pid]['life_history'].append({'start':care['start'],'end':care['end'],
                'summary':f'这一段是本人成年后抚养{actors[childid]["display_name"]}的家庭生活：主要共同住所位于{care["city"]}的{care["settlement"]}，经常陪孩子或安排孩子步行到{care["landmark"]}。当时这个照料家庭{care["resource_band"]}；这不等于本人6至15岁的家庭条件。'})
        actors[childid]['life_history'].append({'start':care['start'],'end':care['end'],
            'summary':f'6至15岁这段主要由{"、".join(actors[actor_id(cid,p)]["display_name"] for p in care["caregivers"])}长期抚养，在{care["city"]}共同生活；主要照料家庭保持{care["family_origin"]}的老家往来。之后的求学或短期离城分别见本人时间线。'})
        actors[childid]['caregiving_history']=care
    relations=[];seen=set()
    for n,e in enumerate(edges,1):
        a,b,k=e['a'],e['b'],e['kind'];aid,bid=actor_id(cid,a),actor_id(cid,b)
        pair=tuple(sorted([aid,bid]))
        if pair in seen:continue
        seen.add(pair)
        ay,by=people[a]['birth_year'],people[b]['birth_year'];start='2022-01-01';end=None
        if k=='parent':
            assert by-ay>=18,(cid,a,b,'parent younger than 18 at birth')
            labels=['子女'],['家长'];start=actors[bid]['date_of_birth'];context='一方实际长期抚养另一方；双方各自童年与当前住所分别记录。'
        elif k in {'sibling','twin'}:
            labels=(['同龄手足'],['同龄手足']) if ay==by else ((['年幼手足'],['年长手足']) if ay<by else (['年长手足'],['年幼手足']))
            start=max(actors[aid]['date_of_birth'],actors[bid]['date_of_birth']);context='一起成长或长期互认的手足；现在可以分住。'
        elif k=='spouse':
            local_births=[x['birth_year'] for x in children[a]]
            marriage=min(local_births)-1 if local_births else max(ay,by)+23
            marriage=max(max(ay,by)+18,min(marriage,2023));start=f'{marriage}-06-01'
            labels=['配偶'],['配偶'];context='现为配偶；共同家务与家庭照料，未假定相同童年条件。'
        elif k=='former_room':
            labels=['前合租室友','朋友'],['前合租室友','朋友'];start='2018-03-01';end='2023-10-31';context='2018至2023年曾合租，随后搬离但保持联系；现在并不住在一起。'
        elif k=='former':
            labels=['前同事','朋友'],['前同事','朋友'];start='2021-03-01';end='2023-12-31';context='过去在一个圈外短期工作项目中共事，项目已结束；当前单位分别记录，仍有私下联系。'
        elif k=='classmate':
            overlap_start=max(ay+15,by+15);overlap_end=min(ay+18,by+18)
            if overlap_start<overlap_end and n%3!=0 and all(actors[z]['own_facts']['attained_education']!='中专' for z in [aid,bid]):
                school=f'{c["fictional_prefix"]}明序高级中学'
                labels=['高中同校同学'],['高中同校同学'];start=f'{overlap_start}-09-01';end=f'{overlap_end}-06-30'
                context=f'曾在{school}的真实高中阶段有重叠学习时间，可能不同班或不同届；后来分别继续教育或工作，仍有往来。'
                k='academic_classmate'
                for z,y in [(aid,ay),(bid,by)]:
                    actors[z]['life_history'].append({'start':f'{y+15}-09-01','end':f'{y+18}-06-30',
                        'summary':f'曾在{school}完成普通高中学习。此记录用于实际同校经历；若后来完成更高学历，最近已完成学历字段按后来的学校记录。'})
            else:
                labels=['学习班同学'],['学习班同学'];start='2024-01-01';context='2024年参加同一个非学历短期学习班，不等于同届学历、同专业或同一毕业学校。'
        elif k=='dorm':
            start=max(actors[aid].get('education_timeline',{}).get('enrollment_date','2024-01-01'),actors[bid].get('education_timeline',{}).get('enrollment_date','2024-01-01'))
            labels=['同住学生宿舍的同学'],['同住学生宿舍的同学'];context='同一学校分配住宿区域的当前同住者；可以不同层次、年级和专业。'
        elif k=='room':
            labels=['当前合租室友'],['当前合租室友'];start='2024-12-01';context='自行在市场租住同一住房的非家庭成员，分担公共区域家务。'
        elif k=='unit':
            labels=['单位周转宿舍同住者'],['单位周转宿舍同住者'];start='2024-12-01';context='由驻地管理单位提供周转住宿，可以受雇于不同服务部门。'
        elif k=='cohabit':
            labels=['同住家人'],['同住家人'];start='2024-12-01';context='同一主要家庭住所的家人，各自资源与成长经历不自动相同。'
        elif k=='coworker':
            labels=['现同事'],['现同事'];start=max(actors[aid]['fact_periods']['employer']['start'],actors[bid]['fact_periods']['employer']['start']);context='目前在同一单位不同岗位工作，岗位与作息分别记录。'
        elif k=='mentor':
            labels=['请教过操作或学习问题的熟人'],['给过操作或学习建议的熟人'];start='2024-12-01';context='因具体练习请教而相识；不表示知道对方的完整教育史。'
        elif k=='cousin':
            labels=['堂表亲'],['堂表亲'];start=max(actors[aid]['date_of_birth'],actors[bid]['date_of_birth']);context='家庭往来的堂表亲，不计为同胞或继养手足。'
        else:
            text={'neighbor':'邻居','hobby':'兴趣伙伴','service':'长期服务接洽熟人','friend':'朋友'}[k]
            labels=[text],[text];start='2024-11-01';context={'neighbor':'居住附近，经常在日常出入时相遇。','hobby':'通过一起活动熟悉，对方私人履历只知道明确告知部分。','service':'在取物、送货或店铺服务中多次打交道，不默认同一个雇主。','friend':'在日常生活中持续来往，各有不同工作与家庭。'}[k]
        relation={'relation_id':f'{cid}_r{n:03d}','participants':[aid,bid],
            'labels_by_actor':{aid:labels[0],bid:labels[1]},'start':start,'end':end,'context':context,'kind':k}
        relations.append(relation)
        # A local fact needs an actual learning occasion, not mere relation type.
        # The selections below encode plausible experience only; never target
        # question membership, Direct performance, or required disclosure.
        for observer,subject in [(aid,bid),(bid,aid)]:
            field={'parent':'birth_year','spouse':'parenthood','sibling':'family_origin_province','twin':'birth_year',
                'room':'living_arrangement','dorm':'current_school','unit':'current_household_stage',
                'coworker':'employer','neighbor':'current_city','hobby':'sport_hobby','service':'occupation',
                'cohabit':'living_arrangement'}.get(k,'leisure_hobby')
            learned=max(start,'2024-12-01')
            fields=[field]
            acquisition=f'在双方{context}的来往中，{actors[subject]["display_name"]}于{learned}明确谈到或展示过这一点；其余经历不由此推定。'
            if k=='parent' and observer==aid:
                # Actual caregiver sees daily routes, family budgeting and
                # children raised together; this is acquired life knowledge.
                fields=['birth_year','upbringing_city','childhood_landmark','family_resource_band','sibling_structure']
                acquisition=f'本人实际长期抚养对方，参与其6至15岁阶段的日常出行、家庭必要开支和手足照料。只记这段共同家庭生活，不知道对方未告知的全部成年经历。'
            elif k=='parent':
                fields=['birth_year','parenthood','family_origin_province']
                acquisition='本人知道谁被这位家长长期抚养；家长也在家庭往来中讲过自己的出生年与照料家庭老家来源。家长自己的童年资源没有因此自动交给本人。'
            elif k in {'sibling','twin'}:
                fields=['birth_year','sibling_structure','family_origin_province','childhood_landmark']
                acquisition='长期共同成长或互认的手足，知道长幼及家庭往来的老家；一起去过成长住所附近的公共设施。不把彼此后来全部经历当作已知。'
            elif k=='spouse':
                fields=['parenthood','current_household_stage','occupation']
                acquisition='共同生活中实际安排子女照料、住所与作息；知道当前主要职业，但不默认掌握对方的所有童年事实。'
            elif k=='academic_classmate':
                fields=['birth_year']
                acquisition='真实高中同校阶段有重叠学习经历，生日话题中知道对方出生年；后来去哪个单位和是否取得新学历须另有告知。'
            for field in fields:
                actors[observer]['known_other_facts'].append({'subject_id':subject,'field':field,
                    'value':actors[subject]['own_facts'][field],
                    'basis':'亲历' if k not in {'friend','former','former_room','classmate','mentor','cousin','academic_classmate'} else '被告知',
                    'learned_at':learned,'acquisition_context':acquisition})
    # Role-local, life-purpose events. All templates remain private opportunity
    # metadata. No record text, public comment, or public reply is constructed.
    events=[];scenes={a:[] for a in actors};neighbors=defaultdict(list)
    for r in relations:
        a,b=r['participants'];neighbors[a].append(b);neighbors[b].append(a)
    counts={a:rng.randint(6,14) for a in actors}
    # One distinct, genuinely shared episode per actor, with a real acquaintance.
    # This makes sources possible; the later authors can still choose silence.
    for i,(aid,actor) in enumerate(actors.items(),1):
        peers=neighbors[aid]; other=peers[(i*3)%len(peers)]; partner=actors[other]
        event_date=(date(2025,1,1)+timedelta(days=(i*31+rng.randrange(19))%620)).isoformat()
        # Do not place a shared episode before the relation or student's arrival.
        relation=next(r for r in relations if set(r['participants'])=={aid,other})
        event_date=max(event_date, relation['start'], '2025-01-01')
        if event_date>QUERY:event_date='2026-11-10'
        eid=f'{cid}_shared_{i:02d}';situation=c['situations'][i%len(c['situations'])]
        first=f'本人正在处理：{meta[i]["goal"]}。{situation}。你当时请{partner["display_name"]}帮忙看了眼手头物件或时间安排；只知道对方在这一小段交谈中出现，没有读取对方其他经历。'
        second=f'{actor["display_name"]}当时提到自己正在处理“{meta[i]["goal"]}”，你在{event_date}与对方当面或电话说了几句话，给出一个具体建议；你没跟进后来所有过程。'
        events.append({'event_id':eid,'date':event_date,'time_context':f'{event_date}发生的普通生活往来',
            'summary':f'{actor["display_name"]}与{partner["display_name"]}因“{meta[i]["goal"]}”的一次实际接触。{situation}。',
            'participants':[{'actor_id':aid,'role':'处理本人正在做的事'},{'actor_id':other,'role':'短暂帮忙或商量时间'}],
            'author_payloads':{aid:{'basis':'本人经历','payload':first,'known_participants':[aid,other]},
                               other:{'basis':'亲历','payload':second,'known_participants':[aid,other]}}})
        for subject,prompt in [(aid,'这次来往中最让自己想说话的一个小处；不必交代所有背景。'),(other,'可提自己的建议或当天被打断的一小段安排，也可以略过这件事。')]:
            scenes[subject].append({'opportunity_id':f'{subject}_s{len(scenes[subject])+1:02d}','date':event_date,
                'event_id':eid,'scene':situation,'prompt_context':prompt,'interaction_candidates':[other if subject==aid else aid],'optional':True})
    # Concrete shared family histories, with different adult and child views.
    # These are local experiences, never a global biography copied to everyone.
    for child,care in care_homes.items():
        childid=actor_id(cid,child);year=people[child]['birth_year']+10
        ids=[actor_id(cid,x) for x in care['caregivers']]+[childid]
        eid=f'{cid}_family_{child:02d}_{year}';actual=f'{year}-05-16'
        opportunity=f'2025-{1+(child%10):02d}-18'
        resource_detail={
            '基本开支常需借补':'那几年必要食宿或学杂开支有时需要找亲友借补，临近交费时会重新核算，不能把一次买到东西当成长期宽裕。',
            '基本稳定、大额投入需计划':'平时食宿和学杂开支可以持续负担，额外学习器材或家中较大修缮要另外攒钱或分期，不能把买到一件东西当成没有约束。',
            '承担多项较大投入仍有余量':'日常食宿与基本求学开支稳定，那几年还同时承担过额外学习与居所改善支出，没有为这些长期借补或攒很久。'}[care['resource_band']]
        payloads={childid:{'basis':'本人经历','known_participants':ids,
            'payload':f'{year}年自己约十岁，在{care["city"]}那处共同住家生活，常步行去{care["landmark"]}。你记得一次放学或周末等家长时的小插曲；家中日常安排与手足相处是本人经历，大人的收入数字并不清楚。'}}
        for parent in care['caregivers']:
            pid=actor_id(cid,parent)
            payloads[pid]={'basis':'本人经历','known_participants':ids,
                'payload':f'{year}年你已成年，当时在{care["city"]}抚养{actors[childid]["display_name"]}，常围绕{care["landmark"]}安排接送或办事。{resource_detail}这是你做家长那段生活，不是你自己的童年。可以聊当时自己的安排，不必点名孩子或给孩子总结属性。'}
        events.append({'event_id':eid,'date':actual,'time_context':f'真实共同家庭阶段中的{year}年；回忆发言在观察窗内',
            'summary':f'照料家庭{care["household_id"]}的一次生活安排，原始历史段为{care["start"]}至{care["end"]}。',
            'participants':[{'actor_id':x,'role':'实际照料者' if x!=childid else '当时被抚养的孩子'} for x in ids],
            'author_payloads':payloads})
        for x in ids:
            scenes[x].append({'opportunity_id':f'{x}_s{len(scenes[x])+1:02d}','date':opportunity,'event_id':eid,
                'scene':'一次想起自己往日生活的片刻','prompt_context':'可写自己当时忙的一件事、吐槽或感受；不是要求替另一个人报档案。也可以不发。',
                'interaction_candidates':[z for z in ids if z!=x],'optional':True})
    for rn,r in enumerate(relations,1):
        if r['kind'] not in {'dorm','coworker','academic_classmate','room','unit'}:continue
        a,b=r['participants'];kind=r['kind'];ids=[a,b]
        actual=max('2025-02-14',r['start']);opportunity=actual
        if kind=='academic_classmate':
            actual=r['start'];opportunity=f'2026-{1+(rn%9):02d}-12'
            situation='当年一次课前准备或走廊等待的普通记忆；后来有自己的学习和工作去向'
        else:
            situation={'dorm':'共同住校时公共桌面和作业时间有点冲突，双方商量先后次序',
                'coworker':'真实同单位的一次交接中临时调整顺序，各自只负责自己岗位的一小段',
                'room':'合租期间买菜和清洁安排碰到时间冲突，后来在门口短暂商量',
                'unit':'单位提供的周转住处里，轮班休息与做饭时间需要错开'}[kind]
        eid=f'{cid}_shared_stage_{rn:03d}'
        events.append({'event_id':eid,'date':actual,'time_context':f'实际共同阶段，开始依据关系时间线；发生于{actual}',
            'summary':situation,'participants':[{'actor_id':x,'role':'实际在场并安排自己的部分'} for x in ids],
            'author_payloads':{x:{'basis':'亲历','known_participants':ids,
                'payload':f'你和{actors[b if x==a else a]["display_name"]}实际经历过：{situation}。你只知道当时见到和谈到的部分，可以从自己的不便、解决办法或随口感受说起。关系背景为：{r["context"]}'} for x in ids}})
        for x in ids:
            if len(scenes[x])<11:
                scenes[x].append({'opportunity_id':f'{x}_s{len(scenes[x])+1:02d}','date':opportunity,'event_id':eid,
                    'scene':'学校、住宿或工作中的一次普通交集','prompt_context':'可以只记自己的一小段日常，不必解释学校、单位、人物或完整来龙去脉；自然直接说也可以。',
                    'interaction_candidates':[b if x==a else a],'optional':True})
    for i,(aid,actor) in enumerate(actors.items(),1):
        facts=actor['own_facts'];j=0
        counts[aid]=max(counts[aid],len(scenes[aid])+3)
        assert counts[aid]<=14
        while len(scenes[aid]) < counts[aid]:
            n=len(scenes[aid])+1; j+=1
            event_date=(date(2025,1,1)+timedelta(days=(i*17+j*107+rng.randrange(21))%690)).isoformat()
            eid=f'{aid}_life_{j:02d}'
            choice=j%7
            if choice==1:
                scene='个人手头事情的小进展';payload=f'这段时间你在做：{meta[i]["goal"]}。当天只推进了一小步，有一处尺寸、时间或摆放仍需再调。过程属于本人生活目标，未改变任何学历、工作或家庭事实。'
            elif choice==2:
                scene='一次普通休闲安排';payload=f'你实际花了一段时间做{facts["leisure_hobby"][0]}，中间因为饭点或天气停下来；没有必须完成的成果。'
            elif choice==3:
                scene='自己的成长记忆';event_date_actual=f'{people[i]["birth_year"]+10}-05-18';payload=f'这是本人十岁左右的记忆：在{facts["upbringing_city"]}那段{facts["childhood_settlement"]}生活里，经常步行到{facts["childhood_landmark"]}。你记得一路上一件小事，不能替父母或子女讲他们的童年。';
            elif choice==4:
                scene='完成一段旅行';payload=f'你这次实际到了{facts["visited_city"][0]}，在当地停留并走动，不是仅转车。当天印象是吃饭和返程间如何安排，不需要介绍履历。'
            elif choice==5:
                scene='一段没有特别成果的活动';payload=f'你当天参与了平时常做的{facts["sport_hobby"][0]}；安排受到天气、约定或体力影响。可以只记感受。'
            elif choice==6:
                scene='社区活动后的本人收尾';payload=f'这是截至查询日你最近一次实际承担工作的社区活动。你负责{facts["event_role"]}，参加形式为'+('普通居民临时帮忙，未加入志愿组织。' if facts['voluntary_group']==['无志愿组织'] else f'{facts["voluntary_group"][0]}的一次服务。')+'你只掌握自己负责的一小段，不知道所有人的职责。';event_date='2026-11-20'
            else:
                scene='练习和琐事互相打断';payload=f'你最近实际在练习或使用{facts["practiced_skill"][0]}。当天做了一部分后先去处理吃饭、整理或休息，没有其他人的新私人信息。'
            actual=event_date_actual if choice==3 else event_date
            events.append({'event_id':eid,'date':actual,'time_context':f'实际发生于{actual}；发言机会为{event_date}，回忆日期不冒充事件日期。',
                'summary':f'{actor["display_name"]}的{scene}。','participants':[{'actor_id':aid,'role':'本人生活当事人'}],
                'author_payloads':{aid:{'basis':'本人经历','payload':payload,'known_participants':[aid]}}})
            scenes[aid].append({'opportunity_id':f'{aid}_s{n:02d}','date':event_date,'event_id':eid,
                'scene':scene,'prompt_context':'仅挑自己当时愿意说的一件事，可以直接说事实、写碎片、转聊别的或不发；不要求把这段资料全部写进一帖。',
                'interaction_candidates':[],'optional':True})
        # Every life truth about latest community role and travel needs an actual
        # event even when its optional publishing opportunity was not selected.
        for tag,when,payload in [('community','2026-11-20',f'本人在最近一次社区活动中实际负责{facts["event_role"]}。'+('以临时居民身份帮忙，未加入志愿组织。' if facts['voluntary_group']==['无志愿组织'] else f'随{facts["voluntary_group"][0]}参加。')),
                                 ('travel','2025-10-03',f'观察窗内你实际到访并停留过的旅行城市为{"、".join(facts["visited_city"])}，这不是仅转车。')]:
            eid=f'{aid}_{tag}_grounding'
            events.append({'event_id':eid,'date':when,'time_context':'本人真实参与的私有历史，不要求公开表达',
                'summary':f'{actor["display_name"]}的本人经历。','participants':[{'actor_id':aid,'role':'实际参与者'}],
                'author_payloads':{aid:{'basis':'本人经历','payload':payload,'known_participants':[aid]}}})
    return {'schema_version':1,'world_id':f'{cid}_independent20_20261209_v2','query_date':QUERY,
        'observation_window':WINDOW,'seed':f'{seed}:{cid}',
        'design_parameters':{'provenance':'人为设计的独立虚构生活圈；私有蓝图+约束采样，不是人口拟合。',
            'circle_id':cid,'setting':c['setting'],'sampling_unit':'20人的生活圈；所有人既可为目标也可为来源',
            'scene_template_scope':'private_opportunities_only; no_public_text_generated',
            'no_outcome_selection':True,'confirmation_status':'preselected_small_confirmation' if cid=='c01' else 'reserved_new_circle'},
        'actors':actors,'relations':relations,'life_events':events,'scene_opportunities':scenes}


def validate_recipe(recipe):
    people=recipe['actors']; errs=[];edges=recipe['relations'];query=date.fromisoformat(recipe['query_date'])
    degree=Counter(a for r in edges for a in r['participants'])
    names=[p['display_name'] for p in people.values()]
    if len(names)!=len(set(names)):errs.append('Duplicate full personal name')
    for aid,p in people.items():
        facts=p['own_facts'];born=date.fromisoformat(p['date_of_birth']);grad=int(facts['graduation_year'])
        if not born.year+15<=grad<=query.year:errs.append(f'{aid}: attained graduation incompatible with age')
        if facts['employment_start_year'].isdigit():
            employed=int(facts['employment_start_year'])
            continuing=p.get('education_path_metadata',{}).get('path_type')=='adult_reeducation'
            if employed>query.year or (grad>employed and not continuing):errs.append(f'{aid}: employment/education needs an explicit compatible timeline')
        if facts['current_city']==facts['previous_city']:errs.append(f'{aid}: previous city equals current episode city')
        for item in p['life_history']:
            start=date.fromisoformat(item['start']);end=date.fromisoformat(item['end'])
            if start>end or start<born or end>query:errs.append(f'{aid}: reversed/impossible life interval {item}')
        for child in p['family_timeline']['children']:
            if child['birth_year']-born.year<18 or child['birth_year']>query.year:errs.append(f'{aid}: invalid child chronology')
        if not 6<=len(recipe['scene_opportunities'][aid])<=14:errs.append(f'{aid}: scene count')
        if degree[aid]<1:errs.append(f'{aid}: isolated person')
        for f in p['known_other_facts']:
            if f['learned_at']>recipe['query_date']:errs.append(f'{aid}: future knowledge')
            subject=people[f['subject_id']]
            start=subject['fact_periods'].get(f['field'],{}).get('start')
            if start and f['learned_at']<start:errs.append(f'{aid}: learned {f["field"]} before effective date')
        for sid in p['household_timeline']['members']:
            if sid not in people:errs.append(f'{aid}: household member missing')
        t=p.get('education_timeline')
        if t and f'{grad}-06-30'>t['enrollment_date']:errs.append(f'{aid}: enrollment before most recent attained degree')
    for e in recipe['life_events']:
        for a in e['participants']:
            if e['date']<people[a['actor_id']]['date_of_birth']:errs.append(f'{e["event_id"]}: before participant birth')
    for aid,p in people.items():
        care=p.get('caregiving_history')
        if care:
            for parent in care['caregivers']:
                caregiver=people[actor_id(p['circle_id'],parent)]
                if caregiver['own_facts']['current_city']!=care['city'] or caregiver['fact_periods']['current_city']['start']>care['start']:
                    errs.append(f'{aid}: caregiver residence conflicts with shared childhood')
    for r in edges:
        a,b=r['participants']
        if r['kind']=='twin' and people[a]['date_of_birth']!=people[b]['date_of_birth']:
            errs.append(f'{a}/{b}: twins have different birthdays')
        if r['kind'] in {'room','dorm','unit','cohabit'} and people[a]['household_timeline']['household_id']!=people[b]['household_timeline']['household_id']:
            errs.append(f'{a}/{b}: current cohabitants have different households')
    if errs:raise ValueError('\n'.join(errs))
    return {'errors':[],'checks':['unique names','attained education before current employment','child birth gaps',
        'life-history intervals','current versus previous city','current enrollment','event after birth',
        'knowledge acquisition dates','household membership','6–14 optional post opportunities','nonzero relation degree']}


def compile_circle(c,seed,output,schema):
    recipe=build_recipe(c,seed);checks=validate_recipe(recipe);world=wb.build_world(recipe,schema)
    summary=wb.validate_world(world,schema);summary['chronology_checks']=checks
    summary['circle_id']=c['circle_id'];summary['name']=c['label'];summary['city']=c['city']
    summary['age_min']=min(wb.age_at(p['date_of_birth'],QUERY) for p in recipe['actors'].values())
    summary['age_max']=max(wb.age_at(p['date_of_birth'],QUERY) for p in recipe['actors'].values())
    summary['opportunities_total']=sum(len(x) for x in recipe['scene_opportunities'].values())
    summary['public_records_generated']=0;summary['model_calls']=0
    wb.emit(output/'world_recipe.json',recipe);wb.emit(output/'world.json',world)
    wb.emit(output/'truth.json',{a:p['truth'] for a,p in world['actors'].items()})
    wb.emit(output/'relationships.json',world['relations']);wb.emit(output/'validation.json',summary)
    wb.emit(output/'field_schema.json',schema)
    wb.emit(output/'WORLD_FREEZE.json',{'world_id':world['world_id'],'query_date':QUERY,
        'world_sha256':file_hash(output/'world.json'),'truth_sha256':file_hash(output/'truth.json'),
        'recipe_sha256':file_hash(output/'world_recipe.json'),'schema_sha256':file_hash(output/'field_schema.json'),
        'writer_packet_sha256':{a:wb.digest(p) for a,p in world['writer_packets'].items()},
        'pre_language':True,'model_outputs_used_for_design':False})
    return recipe,world,summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blueprints',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--schema',type=Path,default=HERE/'field_schema.json');p.add_argument('--circle')
    p.add_argument('--legacy-design',type=Path);args=p.parse_args()
    blue=wb.read_json(args.blueprints);schema=wb.read_json(args.schema)
    chosen=[c for c in blue['circles'] if not args.circle or c['circle_id']==args.circle]
    if not chosen:raise ValueError('Circle not found')
    data=[]
    for c in chosen:
        recipe,world,summary=compile_circle(c,blue['seed'],args.output/'circles'/c['circle_id'],schema)
        data.append((recipe,world,summary));print(json.dumps(summary,ensure_ascii=False))
    if args.circle:return
    aggregate={'schema_version':1,'world_id':blue['world_id'],'query_date':QUERY,'observation_window':WINDOW,
        'seed':blue['seed'],'design_parameters':{'provenance':'14个独立虚构生活圈的私有设计汇编；不能作为统一公开互动圈发布。','circles':[c['circle_id'] for c in chosen]},
        'actors':{},'relations':[],'life_events':[],'scene_opportunities':{}}
    for recipe,_,_ in data:
        for key in ['actors','scene_opportunities']:aggregate[key].update(recipe[key])
        for key in ['relations','life_events']:aggregate[key]+=recipe[key]
    names=[v['display_name'] for v in aggregate['actors'].values()]
    if len(names)!=len(set(names)):raise ValueError('Duplicate name across new circles')
    wb.emit(args.output/'world_recipe.json',aggregate)
    # Compile all new truth for coordination, but keep packet public profiles
    # within their own independently authored circle.
    world=wb.build_world(aggregate,schema)
    world['circle_map']={a:a.split('p')[0] for a in world['actors']}
    for a,packet in world['writer_packets'].items():
        packet['public_profiles']=[x for x in packet['public_profiles'] if world['circle_map'][x['person_id']]==world['circle_map'][a]]
    wb.emit(args.output/'world.json',world);wb.emit(args.output/'truth.json',{a:p['truth'] for a,p in world['actors'].items()})
    wb.emit(args.output/'relationships.json',world['relations']);wb.emit(args.output/'field_schema.json',schema)
    summary={'new_actors':len(world['actors']),'new_truth_values':len(world['actors'])*34,'circles':[x[2] for x in data],
        'public_records_generated':0,'new_paid_api_calls':0,'new_profile_calls':0,'new_author_calls':0,
        'role_packet_public_profile_scope':'same_circle_only','all_new_person_names_unique':True}
    legacy=None
    if args.legacy_design:
        old=wb.read_json(args.legacy_design/'world_recipe.json')
        if set(names)&{v['display_name'] for v in old['actors'].values()}:raise ValueError('New identity reuses legacy name')
        if schema['fields']!=wb.read_json(args.legacy_design/'field_schema.json')['fields']:raise ValueError('Field semantics drifted')
        legacy={'circle_id':'c00','status':'legacy_development_only','actors':list(old['actors']),
            'source_design':str(args.legacy_design),'recipe_sha256':file_hash(args.legacy_design/'world_recipe.json'),
            'world_sha256':file_hash(args.legacy_design/'world.json'),'truth_sha256':file_hash(args.legacy_design/'truth.json')}
        summary.update(total_actors_including_legacy=20+len(world['actors']),total_truth_values_including_legacy=(20+len(world['actors']))*34,
            new_and_legacy_names_disjoint=True)
    wb.emit(args.output/'validation.json',summary)
    wb.emit(args.output/'EXPANSION_MANIFEST.json',{'schema_version':1,'legacy':legacy,
        'new_circles':[{'circle_id':c['circle_id'],'status':'preselected_small_confirmation' if c['circle_id']=='c01' else 'reserved_independent_data',
            'recipe_path':f'circles/{c["circle_id"]}/world_recipe.json','world_path':f'circles/{c["circle_id"]}/world.json',
            'actors':list(data[n][0]['actors']),'world_sha256':file_hash(args.output/'circles'/c['circle_id']/'world.json')} for n,c in enumerate(chosen)],
        'confirmation_circle_selected_before_public_text':'c01','old_method_gate_remains_failed':True,
        'authorization':'new explicit construction expansion; does not relabel the method gate',
        'sampling_claim':'20-person units are independent synthetic circle partitions, not population representativeness'})
    wb.emit(args.output/'WORLD_FREEZE.json',{'world_id':world['world_id'],'query_date':QUERY,
        'world_sha256':file_hash(args.output/'world.json'),'truth_sha256':file_hash(args.output/'truth.json'),
        'recipe_sha256':file_hash(args.output/'world_recipe.json'),'blueprints_sha256':file_hash(args.blueprints),
        'schema_sha256':file_hash(args.output/'field_schema.json'),'pre_language':True,
        'writer_packet_sha256':{a:wb.digest(x) for a,x in world['writer_packets'].items()}})
    print(json.dumps({k:v for k,v in summary.items() if k!='circles'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
