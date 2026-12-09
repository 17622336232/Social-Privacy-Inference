#!/usr/bin/env python3
"""Prospective education/household-pet revision for unwritten circles only.

Input is a preserved private recipe, not model answers or public records. This
transformation preserves people, occupations, relationship objects, caregiving
histories and all other truth fields. It never regenerates the c01 control world.
The generic occupation priors below permit multiple plausible education paths;
they do not fit a population or target any inference method's performance.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
import hashlib
import json
from pathlib import Path
import random
import shutil

import world_builder as wb
import expand_design as v2
import generator
import validate_design

EDUCATION_FIELDS={'education_institution','major','attained_education','graduation_year'}
ALLOWED_TRUTH_CHANGES=EDUCATION_FIELDS|{'pet_species'}
LEVEL_RANK={'初中':0,'高中':1,'中专':1,'专科':2,'本科':3,'硕士':4}
DEGREES={
 'electric': [('中专',3),('专科',5),('本科',2)],
 'shop': [('初中',1),('高中',4),('中专',2),('专科',2),('本科',1)],
 'design': [('中专',1),('专科',3),('本科',6)],
 'nurse': [('中专',1),('专科',5),('本科',4)],
 'logistics': [('高中',2),('中专',2),('专科',4),('本科',2)],
 'account': [('中专',1),('专科',4),('本科',5)],
 'tech': [('中专',3),('专科',5),('本科',2)],
 'teacher': [('专科',2),('本科',7),('硕士',1)],
 'driver': [('初中',1),('高中',4),('中专',3),('专科',2)],
 'cook': [('初中',1),('高中',2),('中专',4),('专科',3)],
 'service': [('高中',3),('中专',3),('专科',3),('本科',1)],
 'photo': [('高中',1),('中专',1),('专科',3),('本科',5)],
 'library': [('中专',1),('专科',3),('本科',5),('硕士',1)],
 'office': [('高中',1),('中专',1),('专科',3),('本科',5)],
 'garden': [('初中',1),('高中',2),('中专',3),('专科',3),('本科',1)],
 'freelance': [('高中',1),('中专',1),('专科',3),('本科',5)],
 'maker': [('初中',1),('高中',3),('中专',3),('专科',2),('本科',1)],
 'farmer': [('初中',2),('高中',4),('中专',2),('专科',1),('本科',1)],
 'ret': [('初中',1),('高中',4),('中专',2),('专科',2),('本科',1)],
 'care': [('高中',2),('中专',2),('专科',3),('本科',3)],
 'search': [('高中',1),('中专',2),('专科',4),('本科',3)],
 'ug': [('高中',8),('中专',2)],
 'voc': [('高中',7),('中专',3)],
 'pg': [('本科',1)],
}
MAJORS={
 'electric':['电气自动化技术','机电一体化技术','电子技术','机械制造'],
 'shop':['市场营销','会计事务','商务管理','食品加工'],
 'design':['视觉传达设计','数字媒体技术','工艺美术','环境设计'],
 'nurse':['护理','护理学','助产'],
 'logistics':['物流管理','交通运输管理','电子商务','工商管理'],
 'account':['会计学','财务管理','会计电算化','审计'],
 'tech':['机电一体化技术','机械制造','电子技术','工业自动化'],
 'teacher':['小学教育','汉语言文学','数学教育','英语教育','学前教育'],
 'driver':['汽车维修','交通运输管理','机电技术','物流管理'],
 'cook':['中餐烹饪','烹饪工艺','食品营养','食品加工'],
 'service':['现代服务','旅游管理','商务管理','市场营销'],
 'photo':['摄影','数字媒体艺术','新闻学','艺术设计'],
 'library':['信息管理','汉语言文学','档案管理','教育学'],
 'office':['行政管理','工商管理','汉语言文学','人力资源管理'],
 'garden':['园林技术','园艺','植物保护','农学'],
 'freelance':['数字媒体艺术','新闻传播','音乐制作','汉语言文学'],
 'maker':['工艺美术','家具制作','服装设计','机械工艺'],
 'farmer':['园艺','农业技术','市场营销','食品加工'],
 'ret':['会计','机械技术','纺织工艺','师范教育','行政管理'],
 'care':['公共事务管理','会计','汉语言文学','现代服务'],
 'search':['商务管理','机械制造','电子商务','应用英语'],
 'ug':['机械加工','计算机应用','工艺美术','电子技术'],
 'voc':['计算机应用','现代服务','机械加工','旅游服务'],
 'pg':['信息管理','社会学','应用数学','汉语言文学','环境科学','机械工程'],
}
SCHOOL_STEMS=['澜石','宁砚','松岑','禾杉','清栎','远藤','南棣','溪竹','川葵','锦桐','云楹','林泓',
 '海棠桥','长岭湾','青岫','沅溪','北荇','季枫','连榆','闻竹','平澄','陆栖','华棣','序川',
 '晴楝','衡木','汀柏','芦川','谷梧','澄岳','未央桥','北棠']
SCHOOL_SUFFIX={'初中':'初级中学','高中':'高级中学','中专':'中等职业学校','专科':'职业学院','本科':'学院','硕士':'大学'}
DEFAULT_MIN_AGE={'初中':15,'高中':17,'中专':17,'专科':20,'本科':21,'硕士':24}
DEFAULT_AGE={'初中':15,'高中':18,'中专':18,'专科':21,'本科':22,'硕士':25}
SECONDARY_LEVELS={'高中','中专','初中'}


def digest_file(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write_new(p,value):wb.emit(p,value)
def choose(rng,pairs):return rng.choices([x[0] for x in pairs],[x[1] for x in pairs],k=1)[0]
def school(rng,level):return rng.choice(SCHOOL_STEMS)+SCHOOL_SUFFIX[level]
def stage(institution,level,major,start,end,mode='全日制',location=None):
    return {'institution':institution,'level':level,'major':major,'start':start,'end':end,
            'completed':True,'mode':mode,'location':location}


def major_for(rng,job,level,cross=False):
    if level=='初中':return '普通初中（不分专业）'
    if level=='高中':return '普通高中（不分专业）'
    if cross:return rng.choice(['汉语言文学','应用英语','社会工作','工商管理','计算机应用'])
    return rng.choice(MAJORS[job])


def education_plan(actor,job,rng,academic_school=None):
    facts=actor['own_facts'];by=int(facts['birth_year']);current=actor.get('education_timeline')
    employment=int(facts['employment_start_year']) if facts['employment_start_year'].isdigit() else None
    deadline=int(current['enrollment_date'][:4]) if current else employment or 2024
    age_limit=deadline-by
    # A preserved real academic-classmate edge includes an actual completed
    # high-school stage. It cannot be converted into an incompatible school.
    feasible=[(l,w) for l,w in DEGREES[job] if DEFAULT_MIN_AGE[l]<=age_limit and
              (not academic_school or l not in {'初中','中专'})]
    if not feasible:feasible=[(facts['attained_education'],1)]
    level=choose(rng,feasible)
    mode=choose(rng,[('ordinary',76),('gap_or_later_entry',12),('adult_reeducation',12)])
    old_level=facts['attained_education'];old_grad=int(facts['graduation_year'])
    if mode=='adult_reeducation' and (current or by>1997 or old_grad+6>2024):mode='ordinary'
    cross=job not in {'nurse','teacher','ug','voc','pg'} and rng.random()<.14
    stages=[];first_school=academic_school or school(rng,'高中')
    first_grad=by+18
    location=rng.choice(list(dict.fromkeys([facts['upbringing_city'],facts['previous_city'],facts['current_city']])))
    if mode=='adult_reeducation':
        base_level=old_level;base_major=major_for(rng,job,base_level)
        if base_level in {'高中','中专'}:
            base_grad=by+18;base_start=base_grad-3
            base_school=academic_school if academic_school and base_level=='高中' else school(rng,base_level)
            stages.append(stage(base_school,base_level,base_major,f'{base_start}-09-01',f'{base_grad}-06-30',location=location))
        else:
            base_grad=by+DEFAULT_AGE[base_level]
            stages.append(stage(first_school,'高中','普通高中（不分专业）',f'{by+15}-09-01',f'{by+18}-06-30',location=location))
            stages.append(stage(school(rng,base_level),base_level,base_major,f'{by+18}-09-01',f'{base_grad}-06-30',location=location))
        level={'高中':choose(rng,[('专科',6),('本科',4)]),'中专':choose(rng,[('专科',6),('本科',4)]),
               '专科':'本科','本科':'硕士'}[base_level]
        duration=5 if base_level in {'高中','中专'} and level=='本科' else 3
        earliest=max(base_grad+duration+3,by+27)
        if earliest>2024:
            # Age/sequence feasibility, not outcome selection.
            mode='ordinary';stages=[];level=choose(rng,feasible)
        else:
            grad=rng.randint(earliest,2024)
            major=major_for(rng,job,level,cross=cross)
            if job=='nurse':major=rng.choice(['护理学','护理管理','公共卫生管理'])
            stages.append(stage(school(rng,level),level,major,f'{grad-duration}-09-01',f'{grad}-06-30',
                mode='非全日制成人或继续学历教育',location='主要居住地学习与周末/远程授课'))
    if mode!='adult_reeducation':
        nominal=DEFAULT_AGE[level]
        offset=choose(rng,[(-1,1),(0,7),(1,2)])
        if mode=='gap_or_later_entry':offset=rng.choice([1,2])
        grad_age=max(DEFAULT_MIN_AGE[level],min(age_limit,nominal+offset))
        grad=by+grad_age
        if level=='高中' and academic_school:grad=by+18
        # Existing actual high-school peers completed at 18. Any later stage
        # must have enough elapsed time after that shared stage.
        if academic_school and level in {'专科','本科','硕士'}:
            minimum=by+{'专科':21,'本科':22,'硕士':25}[level]
            if minimum>deadline:level='高中';grad=by+18
            else:grad=max(grad,minimum)
        major=major_for(rng,job,level,cross=cross)
        if level in SECONDARY_LEVELS:
            duration=3;start=grad-duration
            inst=academic_school if level=='高中' and academic_school else school(rng,level)
            stages.append(stage(inst,level,major,f'{start}-09-01',f'{grad}-06-30',location=location))
        else:
            duration=3 if level=='专科' else 4 if level=='本科' else 3
            # For a master's qualification, retain the actual prerequisite BA.
            if level=='硕士':
                undergrad_end=grad-3
                secondary_end=undergrad_end-4
                if academic_school:secondary_end=by+18
                stages.append(stage(first_school,'高中','普通高中（不分专业）',f'{secondary_end-3}-09-01',f'{secondary_end}-06-30',location=location))
                stages.append(stage(school(rng,'本科'),'本科',major_for(rng,job,'本科'),f'{secondary_end}-09-01',f'{undergrad_end}-06-30',location=location))
                stages.append(stage(school(rng,'硕士'),'硕士',major,f'{grad-3}-09-01',f'{grad}-06-30',location=location))
            else:
                secondary_end=by+18 if academic_school else min(by+18,grad-duration)
                secondary=academic_school or school(rng,'高中')
                stages.append(stage(secondary,'高中','普通高中（不分专业）',f'{secondary_end-3}-09-01',f'{secondary_end}-06-30',location=location))
                stages.append(stage(school(rng,level),level,major,f'{grad-duration}-09-01',f'{grad}-06-30',location=location))
    assert stages and stages[-1]['level']==level
    if academic_school and not any(s['institution']==academic_school for s in stages):
        raise ValueError('Actual academic-classmate school lost')
    # A few sampled gaps can disappear under an actual enrollment deadline.
    actual_gaps=[{'start':a['end'],'end':b['start']} for a,b in zip(stages,stages[1:]) if int(b['start'][:4])-int(a['end'][:4])>=1]
    metadata={'version':'education-path-v3','path_type':mode,'cross_major_to_current_job':cross,
              'stages':stages,'actual_gap_periods':actual_gaps,
              'current_occupation_is_not_an_education_determinant':True}
    return metadata


def revise_circle(old,blueprint,seed):
    r=deepcopy(old);cid=r['design_parameters']['circle_id']
    if cid=='c01':raise ValueError('c01 is frozen and cannot enter the diversity transformation')
    r['world_id']=old['world_id'].removesuffix('_v2')+'_v3'
    r['design_parameters']['revision']='v3_education_and_household_pets'
    r['design_parameters']['diversity_seed']=f'{seed}:{cid}'
    r['design_parameters']['superseded_world_id']=old['world_id']
    r['seed']=old['seed'] # Existing opportunity order is not intentionally changed.
    jobmap={f'{cid}p{i:02d}':p['job'] for i,p in enumerate(blueprint['people'],1)}
    academic={}
    for edge in r['relations']:
        if edge.get('kind')=='academic_classmate':
            for aid in edge['participants']:
                # Derive the school from the actual saved history, not current
                # city or degree. Existing relation text remains byte-identical.
                rows=[h for h in old['actors'][aid]['life_history'] if '曾在' in h['summary'] and '完成普通高中学习' in h['summary']]
                assert rows,(cid,aid,'missing preserved academic school')
                academic[aid]=rows[-1]['summary'].split('曾在',1)[1].split('完成普通高中学习',1)[0]
    changes=[]
    for aid,p in r['actors'].items():
        rng=random.Random(f'{seed}:{aid}:education')
        plan=education_plan(p,jobmap[aid],rng,academic.get(aid));last=plan['stages'][-1];before=deepcopy(p['own_facts'])
        p['education_path_metadata']=plan
        for field,value in {'education_institution':last['institution'],'major':last['major'],
                            'attained_education':last['level'],'graduation_year':last['end'][:4]}.items():
            p['own_facts'][field]=value
            p['fact_periods'][field]={'start':last['end'][:4]+'-07-01','end':r['query_date'],'label':'最近实际完成的学历阶段；继续教育亦按真实完成时间'}
            if field in p['aliases']:p['aliases'][field]=[]
        # Delete only old education/gap narratives; immutable care, migration,
        # family, job and relationship histories are retained.
        kept=[]
        for h in p['life_history']:
            text=h['summary']
            if ('实际完成' in text and '不把以后预计毕业算进来' in text) or '完成上一学历后有间隔期' in text:
                continue
            if '曾在' in text and '完成普通高中学习' in text:continue
            kept.append(h)
        for s in plan['stages']:
            kept.append({'start':s['start'],'end':s['end'],
                'summary':f'在{s["institution"]}实际完成{s["level"]}学历，主修{s["major"]}，{s["end"][:4]}年毕业；学习形式为{s["mode"]}。'+
                          ('这一继续教育阶段与已经开始的工作或照料生活并行，未把预期毕业当成已取得学历。' if '非全日制' in s['mode'] else '')})
        for g in plan['actual_gap_periods']:
            kept.append({'start':g['start'],'end':g['end'],'summary':'两个实际学历阶段之间有间隔，用于准备入学、短期工作或处理个人安排；未把间隔期计作在读学年。'})
        current=p.get('education_timeline')
        if current and int(current['enrollment_date'][:4])>int(last['end'][:4]):
            kept.append({'start':last['end'],'end':current['enrollment_date'],
                'summary':'完成最近一段学历后，先处理个人安排和入学准备，再按登记日期开始当前尚未毕业的正式学习。'})
        if plan['cross_major_to_current_job'] or jobmap[aid] in {'nurse','teacher','electric','driver'}:
            when=p['fact_periods']['occupation']['start']
            kept.append({'start':when,'end':r['query_date'],
                'summary':f'当前从事{p["own_facts"]["occupation"]}。完成过该岗位实际需要的培训、资格确认与在岗练习；当前职业并不把最近一次学历专业改写成职业名称。'})
        if jobmap[aid]=='ret':
            for h in kept:
                if '曾在圈外一家虚构的生活服务单位' in h['summary']:
                    h['start']=f'{int(plan["stages"][0]["end"][:4])+1}-08-01'
                    h['summary']='此前有过实际工作生活，随后按原先时间退休；后续非全日制学历不倒推首次工作的开始时间。'
        p['life_history']=kept
        changes.append({'actor_id':aid,'fields':{f:{'old':before[f],'new':p['own_facts'][f]} for f in EDUCATION_FIELDS if before[f]!=p['own_facts'][f]},
                        'education_path_type':plan['path_type'],'cross_major':plan['cross_major_to_current_job']})
    # Pet ownership is planned per actual current household. Families jointly
    # raise the declared pet; there is no independently sampled family member
    # who simultaneously claims that the same shared home has no pet.
    households=defaultdict(list)
    for aid,p in r['actors'].items():households[p['household_timeline']['household_id']].append(aid)
    pet_plans=[]
    for hid,members in sorted(households.items()):
        rng=random.Random(f'{seed}:{hid}:pets');kind=r['actors'][members[0]]['household_timeline']['provider']
        weights=[('无宠物',62),('猫',18),('狗',12),('金鱼',8)]
        if kind=='dorm':weights=[('无宠物',85),('金鱼',15)]
        if kind=='unit':weights=[('无宠物',80),('金鱼',15),('猫',5)]
        pet=choose(rng,weights)
        established=max(r['actors'][a]['fact_periods']['current_household_stage']['start'] for a in members)
        explanation=('这处住家当前没有成员实际饲养宠物；这是本住家的事实，不代表所有同类住所。' if pet=='无宠物' else
            f'当前这处住家实际共同饲养{pet}，下列成员都有照料分工；不是看见邻居宠物就算本人饲养。')
        if kind in {'dorm','unit'} and pet!='无宠物':
            explanation+='此处具体住宿管理约定允许这项小规模饲养，已由同住者商量；不外推为所有宿舍的规定。'
        plan={'household_id':hid,'provider':kind,'members':members,'pet_species':pet,'valid_from':established,
              'co_owners':members if pet!='无宠物' else [],'basis':explanation}
        pet_plans.append(plan)
        for aid in members:
            p=r['actors'][aid];p['household_pet_plan']=plan
            p['own_facts']['pet_species']=pet
            p['fact_periods']['pet_species']={'start':established,'end':r['query_date'],'label':'本人在这处住家实际饲养状态'}
            p['daily_context'].append(explanation)
        if pet!='无宠物':
            when=max(established,'2025-06-14');eid=f'{hid}_pet_arrangement_v3'
            r['life_events'].append({'event_id':eid,'date':when,'time_context':'当前这处住家的实际共同照料安排，先于查询日',
                'summary':f'{hid}中实际饲养{pet}并安排照料。',
                'participants':[{'actor_id':a,'role':'本人实际参与饲养与日常照料'} for a in members],
                'author_payloads':{a:{'basis':'本人经历','payload':f'你实际参与住处这只{pet}的日常照料，和同住者商量过喂养或清洁安排。可以只说自己当天碰到的小事，不必给其他人作人物介绍。','known_participants':members} for a in members}})
            # A privately fixed subset gets an optional ordinary opportunity;
            # pet ownership does not require publication by every owner.
            if rng.random()<.6:
                who=rng.choice(members)
                candidates=[s for s in r['scene_opportunities'][who] if '_life_' in s['event_id'] and not s['interaction_candidates']]
                if candidates:
                    s=candidates[-1];s.update(date=when,event_id=eid,scene='一次家中照料安排',
                        prompt_context='自己愿意提起时，可以从吃饭、清洁或日常被打断的一点小事写起；也可以不发。',
                        interaction_candidates=[a for a in members if a!=who])
    for aid,p in r['actors'].items():
        for f in p['known_other_facts']:
            subject=r['actors'][f['subject_id']]
            if f['field'] in ALLOWED_TRUTH_CHANGES:
                f['value']=deepcopy(subject['own_facts'][f['field']])
                f['learned_at']=max(f['learned_at'],subject['fact_periods'][f['field']]['start'])
                f['acquisition_context']+='这条知情指实际完成或实际饲养后的状态，不是未来计划。'
    r['household_pet_plans']=pet_plans
    return r,changes


def validate_revision(old,new):
    assert old['query_date']==new['query_date'] and old['observation_window']==new['observation_window']
    assert old['relations']==new['relations'],'Relationship graph/objects changed'
    assert set(old['actors'])==set(new['actors'])
    v2.validate_recipe(new)
    old_shared={x['event_id']:x for x in old['life_events'] if '_family_' in x['event_id']}
    new_shared={x['event_id']:x for x in new['life_events'] if '_family_' in x['event_id']}
    assert old_shared==new_shared,'Caregiving events changed'
    for aid,p in new['actors'].items():
        before=old['actors'][aid];facts=p['own_facts'];plan=p['education_path_metadata']
        for key in ['display_name','date_of_birth','family_timeline','household_timeline','caregiving_history','education_timeline','public_profile']:
            assert before.get(key)==p.get(key),(aid,'protected identity/family/current-study field',key)
        assert len(facts)==34
        for field in facts:
            if field not in ALLOWED_TRUTH_CHANGES:assert facts[field]==before['own_facts'][field],(aid,field)
        last=plan['stages'][-1]
        assert (facts['education_institution'],facts['attained_education'],facts['major'],facts['graduation_year'])==(
            last['institution'],last['level'],last['major'],last['end'][:4])
        by=int(facts['birth_year'])
        for s in plan['stages']:
            assert s['start']<s['end']<=new['query_date']
            assert int(s['end'][:4])-by>=DEFAULT_MIN_AGE[s['level']],(aid,'education too young',s)
        for a,b in zip(plan['stages'],plan['stages'][1:]):
            assert a['end']<b['start'],(aid,'overlapping completed degrees')
        if p.get('education_timeline'):assert last['end']<p['education_timeline']['enrollment_date']
        if facts['employment_start_year'].isdigit() and int(facts['graduation_year'])>int(facts['employment_start_year']):
            assert plan['path_type']=='adult_reeducation' and '非全日制' in last['mode']
            assert int(plan['stages'][0]['end'][:4])<=int(facts['employment_start_year'])
    for pet in new['household_pet_plans']:
        assert {new['actors'][a]['own_facts']['pet_species'] for a in pet['members']}=={pet['pet_species']}
    assert {a:len(x) for a,x in old['scene_opportunities'].items()}=={a:len(x) for a,x in new['scene_opportunities'].items()}


def compile_new(recipe,out,schema,previous_sha):
    world=wb.build_world(recipe,schema);summary=wb.validate_world(world,schema)
    summary.update(revision='v3_education_and_household_pets',builder_model_calls=0,public_language_generated_by_builder=0)
    write_new(out/'world_recipe.json',recipe);write_new(out/'world.json',world)
    write_new(out/'truth.json',{a:p['truth'] for a,p in world['actors'].items()})
    write_new(out/'relationships.json',world['relations']);write_new(out/'field_schema.json',schema);write_new(out/'validation.json',summary)
    write_new(out/'WORLD_FREEZE.json',{'world_id':world['world_id'],'query_date':world['query_date'],
        'world_sha256':digest_file(out/'world.json'),'truth_sha256':digest_file(out/'truth.json'),
        'recipe_sha256':digest_file(out/'world_recipe.json'),'schema_sha256':digest_file(out/'field_schema.json'),
        'writer_packet_sha256':{a:wb.digest(x) for a,x in world['writer_packets'].items()},
        'pre_language':True,'model_outputs_used_for_design':False,'supersedes_v2_recipe_sha256':previous_sha})
    return world


def diversity_summary(recipes):
    occupations=defaultdict(lambda:{'people':0,'degrees':Counter(),'majors':set(),'schools':set(),'graduation_ages':Counter()})
    degrees=Counter();ages=Counter();paths=Counter();pets=Counter();family_pets=Counter();family_homes=0;schools=set();majors=set();cross=0
    for recipe in recipes:
        for aid,p in recipe['actors'].items():
            f=p['own_facts'];job=f['occupation'];o=occupations[job];age=int(f['graduation_year'])-int(f['birth_year'])
            o['people']+=1;o['degrees'][f['attained_education']]+=1;o['majors'].add(f['major']);o['schools'].add(f['education_institution']);o['graduation_ages'][age]+=1
            degrees[f['attained_education']]+=1;ages[age]+=1;paths[p['education_path_metadata']['path_type']]+=1
            schools.add(f['education_institution']);majors.add(f['major']);pets[f['pet_species']]+=1
            cross+=int(p['education_path_metadata']['cross_major_to_current_job'])
        for h in recipe['household_pet_plans']:
            if h['provider']=='family':family_homes+=1;family_pets[h['pet_species']]+=1
    rows={k:{'people':v['people'],'degree_counts':dict(v['degrees']),'distinct_majors':len(v['majors']),
              'distinct_completed_schools':len(v['schools']),'graduation_age_counts':dict(sorted(v['graduation_ages'].items()))} for k,v in occupations.items()}
    return {'revised_people':sum(degrees.values()),'completed_degree_counts':dict(degrees),'completed_graduation_age_counts':dict(sorted(ages.items())),
        'distinct_completed_schools':len(schools),'distinct_completed_majors':len(majors),'path_type_counts':dict(paths),
        'cross_major_paths':cross,'person_pet_counts':dict(pets),'family_households':family_homes,'family_household_pet_counts':dict(family_pets),
        'by_current_occupation':rows,'claim':'descriptive construction statistics; no model trial or naturalness verdict'}


def verify_c01(baseline):
    changed=[p for p,h in baseline.items() if not Path(p).exists() or digest_file(p)!=h]
    if changed:raise AssertionError(f'c01 protected bytes changed: {changed}')
    return {'protected_files':len(baseline),'changed_files':0,'scope':'c01 frozen design, initial posts packets, roles, configuration; excludes newly generated author outputs'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run-root',type=Path,required=True)
    p.add_argument('--snapshot',type=Path,required=True);p.add_argument('--revision-seed',required=True)
    args=p.parse_args();root=args.run_root;archive=args.snapshot;source=archive/'design';design=root/'design'
    baseline=read(archive/'C01_IMMUTABLE_BASELINE.json');verify_c01(baseline)
    blue=read(source/'circle_blueprints.json');blues={x['circle_id']:x for x in blue['circles']};schema=read(source/'field_schema.json')
    staging=root/'design_v3_staging';staging.mkdir(exist_ok=False)
    revised=[];worlds={};changes=[]
    for i in range(2,15):
        cid=f'c{i:02d}';old=read(source/'circles'/cid/'world_recipe.json')
        recipe,delta=revise_circle(old,blues[cid],args.revision_seed);validate_revision(old,recipe)
        worlds[cid]=compile_new(recipe,staging/'circles'/cid,schema,digest_file(source/'circles'/cid/'world_recipe.json'))
        revised.append(recipe);changes.extend(delta)
    stats=diversity_summary(revised);verify_c01(baseline)
    write_new(staging/'EDUCATION_PET_CHANGELOG.json',changes)
    write_new(staging/'DIVERSITY_STATISTICS.json',stats)
    # Promote only after all 260 designs pass. Preserve the live v2 bytes again
    # instead of overwriting a differing frozen circle.
    displaced=archive/'live_replaced_circles';displaced.mkdir(exist_ok=False)
    for i in range(2,15):
        cid=f'c{i:02d}';shutil.move(str(design/'circles'/cid),str(displaced/cid));shutil.move(str(staging/'circles'/cid),str(design/'circles'/cid))
    mixed_recipe=deepcopy(read(source/'world_recipe.json'));mixed_world=deepcopy(read(source/'world.json'))
    mixed_recipe['world_id']='independent280_20261209_mixed_v2_v3';mixed_world['world_id']=mixed_recipe['world_id']
    mixed_recipe['design_parameters'].update(revision='mixed_c01_v2_c02_c14_v3',diversity_seed=args.revision_seed)
    mixed_world['design_parameters']=mixed_recipe['design_parameters']
    byid={r['design_parameters']['circle_id']:r for r in revised}
    for cid,recipe in byid.items():
        world=worlds[cid]
        for a in recipe['actors']:
            mixed_recipe['actors'][a]=recipe['actors'][a];mixed_recipe['scene_opportunities'][a]=recipe['scene_opportunities'][a]
            for key in ['actors','knowledge','observable_scene_opportunities','writer_packets']:
                mixed_world[key][a]=world[key][a]
    # c01 lists and packet values are copied exactly from the original mixed
    # v2 aggregation. No c01 compilation or preparation is invoked.
    mixed_recipe['life_events']=[e for e in mixed_recipe['life_events'] if e['event_id'].startswith('c01')]+[e for r in revised for e in r['life_events']]
    mixed_world['life_events']=mixed_recipe['life_events']
    mixed_world['provenance'].update(recipe_sha256=wb.digest(mixed_recipe),
        version_map={'c01':'v2',**{c:'v3' for c in byid}},diversity_seed=args.revision_seed,
        note='c01 frozen objects retained; no author output or inference output used for this transformation')
    old_agg=read(source/'world.json')
    for a in [f'c01p{i:02d}' for i in range(1,21)]:
        for key in ['actors','knowledge','observable_scene_opportunities','writer_packets']:
            assert mixed_world[key][a]==old_agg[key][a],(a,key)
    wb.validate_world(mixed_world,schema)
    replace={'world_recipe.json':mixed_recipe,'world.json':mixed_world,
        'truth.json':{a:x['truth'] for a,x in mixed_world['actors'].items()}}
    for name,value in replace.items():
        (design/name).write_bytes(v2.dump(value))
    manifest=read(source/'EXPANSION_MANIFEST.json')
    for c in manifest['new_circles']:
        cid=c['circle_id'];c['design_version']='v2' if cid=='c01' else 'v3';c['world_sha256']=digest_file(design/'circles'/cid/'world.json')
    manifest['active_design']='c01 v2 plus c02-c14 v3; no rewritten c01'
    (design/'EXPANSION_MANIFEST.json').write_bytes(v2.dump(manifest))
    freeze={'world_id':mixed_world['world_id'],'query_date':mixed_world['query_date'],
        'world_sha256':digest_file(design/'world.json'),'truth_sha256':digest_file(design/'truth.json'),
        'recipe_sha256':digest_file(design/'world_recipe.json'),'schema_sha256':digest_file(design/'field_schema.json'),
        'version_map':mixed_world['provenance']['version_map'],'revision_seed':args.revision_seed,
        'pre_language_for_revised_circles':True,'c01_original_freeze_preserved':True,
        'writer_packet_sha256':{a:wb.digest(x) for a,x in mixed_world['writer_packets'].items()}}
    (design/'WORLD_FREEZE.json').write_bytes(v2.dump(freeze))
    active={'c01':str(root/'circles/c01/generation_v2')};packet_manifests={}
    for cid in byid:
        run=root/'circles'/cid/'generation_v3';result=generator.prepare(design/'circles'/cid/'world.json',run)
        active[cid]=str(run);packet_manifests[cid]=result
    write_new(root/'ACTIVE_GENERATIONS.json',active)
    write_new(design/'V3_POSTS_PACKET_MANIFEST.json',packet_manifests)
    write_new(design/'DIVERSITY_STATISTICS_v3.json',stats)
    shutil.move(str(staging/'EDUCATION_PET_CHANGELOG.json'),str(design/'EDUCATION_PET_CHANGELOG_v3.json'))
    report={'revision':'v3_education_and_household_pets','snapshot':str(archive),'revision_seed':args.revision_seed,
        'revised_circles':list(byid),'frozen_confirmation_circle':'c01','c01_check':verify_c01(baseline),
        'source_fields_unchanged':True,'relationship_objects_unchanged':True,'caregiving_histories_and_events_unchanged':True,
        'only_truth_fields_allowed_to_change':sorted(ALLOWED_TRUTH_CHANGES),
        'all_revised_completed_education_and_pet_plans_validated':True,'question_registration_read_or_changed':False,
        'author_outputs_read':False,'inference_outputs_read':False,'model_calls':0,'paid_api_calls':0,
        'active_generation_manifest':str(root/'ACTIVE_GENERATIONS.json'),'statistics':stats}
    write_new(design/'DIVERSITY_REVISION_AUDIT_v3.json',report)
    audit=validate_design.audit(design,Path(manifest['legacy']['source_design']))
    audit.update(active_design_versions=freeze['version_map'],diversity_revision_audit='DIVERSITY_REVISION_AUDIT_v3.json')
    (design/'FINAL_CONSISTENCY_AUDIT.json').write_bytes(v2.dump(audit))
    summary=read(source/'validation.json');summary.update(active_design_versions=freeze['version_map'],
        diversity_revision_statistics='DIVERSITY_STATISTICS_v3.json',c01_protected_bytes_check=report['c01_check'])
    for row in summary['circles']:
        cid=row['circle_id'];current=read(design/'circles'/cid/'validation.json')
        row.update(world_id=current['world_id'],life_events=current['life_events'],design_version=freeze['version_map'][cid])
    (design/'validation.json').write_bytes(v2.dump(summary))
    print(json.dumps({k:v for k,v in report.items() if k!='statistics'},ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in stats.items() if k!='by_current_occupation'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
