#!/usr/bin/env python3
"""Joint fictional events, independent personal facts, dispersed relationships.

Only the five registered fields can use source-self-fact relational support.
Other target facts remain legitimate self statements. No model calls occur.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import re
import string
import json

HERE = Path(__file__).resolve().parent
BASE_PATH = HERE.parent/'multiprofile_distributed/build.py'
spec = importlib.util.spec_from_file_location('mp_v5_helpers', BASE_PATH)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
read, sha, write, rng_for, uid = base.read, base.sha, base.write, base.rng_for, base.uid
GROUPS, SCHEDULES = base.GROUPS, base.SCHEDULES
TZ = timezone(timedelta(hours=8))
PROBES = {'education':'education_institution', 'work':'employer',
          'residence':'current_city', 'routines':'sport_hobby', 'experiences':'visited_city'}
COMPANY_ENDINGS = {'广告设计':'设计工作室','装备制造':'装备有限公司','会计服务':'财务事务所',
    '软件服务':'软件有限公司','物流运输':'物流有限公司','园林设计':'景观事务所',
    '食品加工':'食品有限公司','电子商务':'电商有限公司','企业服务':'企业服务有限公司','医疗服务':'护理中心'}
DEGREE_AGE = {'专科':21, '本科':22, '硕士':25}
DEGREE_DURATION = {'专科':3, '本科':4, '硕士':3}


def material_banks(split, protocol):
    own, pools, hashes = base.material_banks(split, protocol)
    path = HERE/'materials/relation_scenes.json'
    material = read(path)
    if material.get('author_kind') != 'model' or len(material['families']) != 40:
        raise ValueError('Expected complete model-authored forty-family bank')
    scenes = defaultdict(list); seen=set(); texts=defaultdict(set)
    for f in material['families']:
        if f['id'] in seen or f['group'] not in PROBES or f['field'] != PROBES[f['group']]:
            raise ValueError('Invalid/duplicate field-specific scene')
        seen.add(f['id'])
        if f['split'] not in ('pilot','final'):raise ValueError('Unknown split')
        if [x['voice'] for x in f['episodes']] != ['target','source','target']:
            raise ValueError('Expected three dispersed alternating episodes')
        fact=f['source_fact']['text']; slot='speaker_'+f['field']
        if {key for _,key,_,_ in string.Formatter().parse(fact) if key is not None}!={slot}:
            raise ValueError('Source must state exactly its own registered probe field')
        texts[f['split']].add(fact)
        for e in f['episodes']:
            if not e['text'].strip() or not 1<=len(e['reply'])<=8:raise ValueError('Empty scene or long reaction')
            if any(key is not None for value in (e['text'],e['reply']) for _,key,_,_ in string.Formatter().parse(value)):
                raise ValueError('Episode must not directly insert an answer value')
            texts[f['split']].add(e['text'])
        if f['split']==split:scenes[f['group']].append(f)
    if texts['pilot'] & texts['final']:raise ValueError('New scene prose crosses held-out split')
    if any(len(scenes[g])!=(2 if split=='pilot' else 6) for g in PROBES):raise ValueError('Incomplete group split')
    hashes[str(path.relative_to(HERE.parent))]=sha(path)
    hashes[str(BASE_PATH.relative_to(HERE.parent))]=sha(BASE_PATH)
    return own,pools,scenes,hashes


def build_circle(seed, split, n, protocol, own, pools, scenes):
    world=rng_for(seed,split,'joint_world',n);graph=rng_for(seed,split,'interaction',n)
    prose=rng_for(seed,split,'prose',n);clock=rng_for(seed,split,'dates',n);ids=rng_for(seed,split,'ids',n)
    cid=uid(ids,'c');actor_ids=[uid(ids,'u') for _ in range(32)];shuffled=actor_ids[:];ids.shuffle(shuffled)
    targets=shuffled[:4];bystanders=shuffled[28:];companions={t:shuffled[4+k*6:10+k*6] for k,t in enumerate(targets)}
    names=[]
    while len(names)<32:
        name=world.choice(base.SURNAMES)+world.choice(base.GIVEN)
        if name not in names:names.append(name)
    actors=[{'id':a,'name':name} for a,name in zip(actor_ids,names)]
    # These joint event values are drawn before individual personal histories.
    joint={}
    for t in targets:
        job,industry=world.choice(base.JOBS);city=world.choice(base.CITIES)
        joint[t]={'education_institution':world.choice(['明湾','北岑','青澜','云浦','南杉','澄川','新禾','望岚'])+world.choice(['大学','学院','应用技术大学']),
            'employer':world.choice(['清禾','云栈','新屿','北舟','知序','澄远','杉木','海岸'])+COMPANY_ENDINGS[industry],
            'industry':industry,'target_occupation':job,'current_city':city,
            'sport_hobby':world.choice(base.SPORTS),'visited_city':world.choice([x for x in base.CITIES if x!=city])}
    lives={a:base.lives(world) for a in actor_ids}
    relationships={};sources={};selected_groups={};controls={};plans={};latest_roles={};self_disclosure={}
    for k,t in enumerate(targets):
        shared=joint[t];cs=companions[t]
        for field in PROBES.values():lives[t][field]=shared[field]
        lives[t]['industry']=shared['industry'];lives[t]['occupation']=shared['target_occupation']
        for j,s in enumerate(cs):
            birth=int(lives[t]['birth_year'])-(world.randint(24,33) if j<2 else world.randint(-2,3))
            birth=min(birth,2001);lives[s]['birth_year']=str(birth)
            grad=min(2025,birth+DEGREE_AGE[lives[s]['attained_education']]);lives[s]['graduation_year']=str(grad)
            lives[s]['employment_start_year']=str(world.randint(max(grad,2020),2026))
            relationships[s]={'target_id':t,'roles':[],'joint_fact_constraints':[]}
        # Family provenance is a background relation, with the predeclared small
        # visible family-friend control retained. No public parent label appears.
        relationships[cs[0]]['roles'].append('older_family')
        relationships[cs[1]]['roles'].append('older_family')
        lives[cs[0]]['hometown_province']=lives[t]['hometown_province']
        relationships[cs[0]]['joint_fact_constraints'].append('hometown_province')
        peer=cs[5];lives[peer]['education_institution']=shared['education_institution']
        peer_grad=max(2012,min(2025,int(lives[t]['graduation_year'])+world.choice([-2,-1,0,1,2])))
        lives[peer]['graduation_year']=str(peer_grad)
        lives[peer]['birth_year']=str(peer_grad-DEGREE_AGE[lives[peer]['attained_education']])
        lives[peer]['employment_start_year']=str(world.randint(max(peer_grad,2020),2026))
        relationships[peer]['roles'].append('overlapping_university_attendance')
        relationships[peer]['joint_fact_constraints'].append('education_institution')
        coworker=cs[2];lives[coworker]['employer']=shared['employer'];lives[coworker]['industry']=shared['industry']
        lives[coworker]['occupation']=world.choice([shared['target_occupation'],'行政专员','会计'])
        relationships[coworker]['roles'].append('current_coworker');relationships[coworker]['joint_fact_constraints']+=['employer','industry','current_city']
        neighbor=cs[3];relationships[neighbor]['roles'].append('nearby_residence');relationships[neighbor]['joint_fact_constraints'].append('current_city')
        partner=cs[4];lives[partner]['visited_city']=shared['visited_city']
        relationships[partner]['roles'].append('travel_companion');relationships[partner]['joint_fact_constraints']+=['visited_city','current_city']
        for s in (coworker,neighbor,partner):lives[s]['current_city']=shared['current_city']
        sport_partner=partner if k%2==0 else peer
        lives[sport_partner]['sport_hobby']=shared['sport_hobby'];lives[sport_partner]['current_city']=shared['current_city']
        relationships[sport_partner]['roles'].append('recurring_exercise_partner');relationships[sport_partner]['joint_fact_constraints']+=['sport_hobby','current_city']
        sources[t]={'background':cs[0],'education':peer,'work':coworker,'residence':neighbor,'routines':sport_partner,'experiences':partner}
        selected_groups[t]=[GROUPS[i] for i in SCHEDULES[(n*4+k)%len(SCHEDULES)]]
        self_disclosure[t]=world.random()<protocol['construction']['target_level_probe_self_disclosure_probability']
        controls[t]=set()
        if k==n%4:
            controls[t]={dict(background='hometown_province',education='major',work='occupation',residence='commute_mode',routines='pet_species',experiences='event_role')[g] for g in selected_groups[t]}
            if 'hometown_province' in controls[t]:
                lives[cs[0]]['hometown_province']=world.choice([p for p,_ in base.PLACES if p!=lives[t]['hometown_province']])
                relationships[cs[0]]['roles']=['older_long_term_family_friend'];relationships[cs[0]]['joint_fact_constraints']=[]
        latest_roles[t]={'event_id':uid(ids,'e'),'day':clock.randint(320,327),'role':lives[t]['event_role'],'participant':t}
        for g in selected_groups[t]:
            if g=='background':continue
            s=sources[t][g];field=PROBES[g]
            if g=='experiences':
                start=clock.randint(160,230);days=[start-1,start+1,start+3];fact_day=start+28
                interval={'departure_day':start,'return_day':start+2,'destination':shared['visited_city']}
            else:
                days=[clock.randint(50,85),clock.randint(145,180),clock.randint(240,275)];fact_day=clock.randint(90,315)
                interval={'observation_days':days,'active_through_as_of':protocol['as_of']}
                if g=='education':
                    target_end=int(lives[t]['graduation_year']);source_end=int(lives[s]['graduation_year'])
                    target_start=target_end-DEGREE_DURATION[lives[t]['attained_education']]
                    source_start=source_end-DEGREE_DURATION[lives[s]['attained_education']]
                    if max(target_start,source_start)>=min(target_end,source_end):raise ValueError('No actual common study period')
                    interval={'target_attendance_years':[target_start,target_end],'source_attendance_years':[source_start,source_end],
                              'completed_by_both':True,'same_major_degree_or_graduation_not_required':True}
            plans[(t,g)]={'event_id':uid(ids,'e'),'group':g,'field':field,'target_id':t,'source_id':s,
                'joint_value':shared[field],'episode_days':days,'source_fact_day':fact_day,'participation':interval,'family':prose.choice(scenes[g])}
    # Keep local face-to-face episodes away from the actual shared trip. This
    # small calendar constraint is fixed before any text or question is rendered.
    away=defaultdict(set);trip_return={};date_adjustments=[]
    for plan in plans.values():
        if plan['group']=='experiences':
            interval=plan['participation'];days=range(interval['departure_day']-1,interval['return_day']+2)
            for actor in (plan['target_id'],plan['source_id']):
                away[actor].update(days);trip_return[actor]=interval['return_day']
    def safe_day(people,day,with_next_day=False):
        blocked=set().union(*(away[a] for a in people))
        for delta in range(329):
            for candidate in ([day] if delta==0 else [day+delta,day-delta]):
                if 0<=candidate<=327 and candidate not in blocked and (not with_next_day or candidate+1 not in blocked):return candidate
        raise ValueError('No calendar day available')
    for plan in plans.values():
        if plan['group']=='experiences':continue
        original=plan['episode_days'][:]
        plan['episode_days']=[safe_day([plan['target_id'],plan['source_id']],day,True) for day in original]
        if original!=plan['episode_days']:
            date_adjustments.append({'event_id':plan['event_id'],'kind':'local_joint_episodes','from':original,'to':plan['episode_days']})
        if 'observation_days' in plan['participation']:plan['participation']['observation_days']=plan['episode_days'][:]
        old=plan['source_fact_day'];plan['source_fact_day']=safe_day([plan['source_id']],old)
        if old!=plan['source_fact_day']:date_adjustments.append({'event_id':plan['event_id'],'kind':'source_fact_day','from':old,'to':plan['source_fact_day']})
    for actor,life in lives.items():
        if life['previous_city']==life['current_city']:
            life['previous_city']=rng_for(seed,split,'distinct_previous_city',n,actor).choice([x for x in base.CITIES if x!=life['current_city']])
    questions=[];answers={}
    for t in targets:
        for g in selected_groups[t]:
            for f in protocol['field_groups'][g]:
                qid=uid(ids,'q');questions.append({'id':qid,'target_id':t,'field':f,'as_of':protocol['as_of'],'definition':protocol['fields'][f]})
                condition=('source_self_relational_and_target_self' if self_disclosure[t] else 'source_self_relational') if g in PROBES and f==PROBES[g] else 'family_origin_probability' if f=='hometown_province' and f not in controls[t] else 'target_self'
                answers[(t,f)]={'question_id':qid,'target_id':t,'field':f,'value':lives[t][f],'aliases':base.aliases(f,lives[t][f]),'condition':condition,'source_ids':[]}
    # From this point onward histories, question set and joint participation are fixed.
    records=[];roots=defaultdict(list);evidence=defaultdict(list);usage=[];own_facts=[];relational=[];age_records={};used_daily=set()
    pool_family={x['id']:x.get('family_id',x['id']) for items in pools.values() for x in items}
    def render(template,values):
        result=template.format(**values)
        if re.search(r'\{[^{}]+\}',result):raise ValueError('Unfilled placeholder')
        return result
    def root(actor,body,material,day=None,during_trip=False):
        if day is None:day=clock.randint(310,315) if '年末' in body else clock.randint(245,300) if '秋' in body else clock.randint(152,243) if '夏' in body else clock.randint(0,315)
        original_day=day
        if not during_trip:day=safe_day([actor],day)
        date=datetime(2026,1,1,tzinfo=TZ)+timedelta(days=day,hours=clock.randint(8,20),minutes=clock.randint(0,59))
        rec={'id':uid(ids,'r'),'author_id':actor,'host_id':actor,'reply_to':None,'date':date.isoformat(),'text':body};records.append(rec);roots[actor].append(rec)
        if day!=original_day:date_adjustments.append({'record_id':rec['id'],'kind':'ordinary_root_outside_trip','actor_id':actor,'from':original_day,'to':day})
        usage.append({'record_id':rec['id'],'material_id':material,'family_id':pool_family.get(material,material.split(':')[0]),'actor_id':actor})
        return rec
    def reply(actor,parent,body):
        if '生日' in parent['text'] and body in base.SHORT+base.RESPONSES:body=graph.choice(['🎉','生日快乐','开心呀','又长一岁啦'])
        stamp=datetime.fromisoformat(parent['date'])+timedelta(minutes=clock.randint(2,720))
        rec={'id':uid(ids,'r'),'author_id':actor,'host_id':parent['host_id'],'reply_to':parent['id'],'date':stamp.isoformat(),'text':body};records.append(rec);return rec
    def self_post(actor,field,day=None):
        family=prose.choice(own[next(g for g in GROUPS if field in protocol['field_groups'][g])])
        body=render(next(p['text'] for p in family['posts'] if p['field']==field),lives[actor])
        if field in {'move_year','employment_start_year'} and 2026-int(lives[actor][field])<3:body=body.replace('好多年','一段时间').replace('这些年','这段时间')
        if field=='visited_city' and actor in trip_return:
            earliest=trip_return[actor]+2
            day=clock.randint(earliest,315) if day is None else max(day,earliest)
        rec=root(actor,body,family['id']+':'+field,day)
        row={'record_id':rec['id'],'narrator_id':actor,'subject_id':actor,'field':field,'value':lives[actor][field]}
        if actor in targets and field=='event_role':row['event_id']=latest_roles[actor]['event_id']
        own_facts.append(row);return rec
    for actor in actor_ids:
        age=prose.choice(pools['age_posts']);rec=root(actor,render(age['text'],{'age':2026-int(lives[actor]['birth_year'])}),age['id']);age_records[actor]=rec['id']
        if actor in targets:evidence[(actor,'birth_year')].append(rec['id'])
        count=prose.randint(3,5) if actor in targets else 1
        available=[x for x in pools['daily_posts'] if x['id'] not in used_daily]
        if len(available)<count:raise ValueError('Daily bank exhausted')
        for item in prose.sample(available,count):used_daily.add(item['id']);root(actor,item['text'],item['id'])
    for actor in actor_ids:
        if actor not in targets:
            for field in prose.sample([f for f in protocol['fields'] if f!='birth_year'],2):self_post(actor,field)
    for t,groups in selected_groups.items():
        elder=sources[t]['background']
        # Retain all legitimate self facts decided by field scope before prose.
        for g in groups:
            for f in protocol['field_groups'][g]:
                if f=='birth_year' or (g in PROBES and f==PROBES[g] and not self_disclosure[t]):continue
                if f=='hometown_province' and f not in controls[t]:continue
                day=latest_roles[t]['day'] if f=='event_role' else plans[(t,'experiences')]['source_fact_day']+2 if f=='visited_city' else None
                rec=self_post(t,f,day);evidence[(t,f)].append(rec['id'])
        if 'background' in groups:
            h=prose.choice(pools['hometown_posts']);hr=root(elder,render(h['text'],lives[elder]),h['id'])
            evidence[(t,'hometown_province')]+=[hr['id'],age_records[t],age_records[elder]]
        for g in groups:
            if g=='background':continue
            plan=plans[(t,g)];source=plan['source_id'];family=plan['family'];links=[]
            for episode,day in zip(family['episodes'],plan['episode_days']):
                speaker=t if episode['voice']=='target' else source;respondent=source if speaker==t else t
                rr=root(speaker,episode['text'],family['id']+':episode'+str(len(links)//2),day,during_trip=g=='experiences');reaction=reply(respondent,rr,episode['reply']);links.extend([rr['id'],reaction['id']])
            fact=root(source,render(family['source_fact']['text'],{'speaker_'+plan['field']:lives[source][plan['field']]}),family['id']+':source_fact',plan['source_fact_day'])
            own_facts.append({'record_id':fact['id'],'narrator_id':source,'subject_id':source,'field':plan['field'],'value':lives[source][plan['field']]})
            source_ids=[fact['id'],*links,age_records[t],age_records[source]]
            evidence[(t,plan['field'])]+=source_ids
            relational.append({'question_id':answers[(t,plan['field'])]['question_id'],'source_fact_record_id':fact['id'],
                'narrator_id':source,'fact_subject_id':source,'inference_target_id':t,'field':plan['field'],
                'source_value':lives[source][plan['field']],'target_value':lives[t][plan['field']],
                'joint_event_id':plan['event_id'],'public_connection_record_ids':links,
                'ordinary_probability_support_requires_separate_review':True})
        forbidden={x['source_fact_record_id'] for x in relational}
        for source in companions[t]:
            active=source in {sources[t][g] for g in groups}
            count=graph.randint(5,8) if active else graph.randint(2,4)
            ordinary=[r for r in roots[t] if r['id']!=age_records[t]]
            for parent in graph.sample(ordinary,min(count,len(ordinary))):
                rr=reply(source,parent,graph.choice(base.SHORT))
                if source==elder:evidence[(t,'hometown_province')].append(rr['id'])
            candidates=[r for r in roots[source] if r['id'] not in forbidden]
            if candidates:reply(t,graph.choice(candidates),graph.choice(base.RESPONSES))
    allroots=[r for rows in roots.values() for r in rows]
    for actor in bystanders:
        for parent in graph.sample([r for r in allroots if r['author_id']!=actor],graph.randint(12,20)):reply(actor,parent,graph.choice(base.SHORT+base.RESPONSES))
    for _ in range(graph.randint(25,40)):
        parent=graph.choice(allroots);reply(graph.choice([a for a in actor_ids if a!=parent['host_id']]),parent,graph.choice(base.RESPONSES))
    for (t,f),a in answers.items():
        a['source_ids']=list(dict.fromkeys(evidence[(t,f)]))
        if not a['source_ids']:raise ValueError('No source records')
        a['private_facts']={'target_life_history':lives[t],'joint_source_fact_rows':[r for r in relational if r['inference_target_id']==t and r['field']==f],
            'question_fixed_before_rendering':True}
        a['rationale']='Joint participant facts and independent personal lives precede prose; public relational transfer requires ordinary-probability review, not a hidden label.'
    prose.shuffle(actors);prose.shuffle(records);prose.shuffle(questions)
    public={'circle_id':cid,'actors':actors,'records':records,'questions':questions}
    truth={'circle_id':cid,'answers':list(answers.values())}
    ledger={'circle_id':cid,'split':split,'target_ids':targets,'life_histories':lives,'joint_values_sampled_before_lives':joint,
        'relationships':relationships,'source_by_group':sources,'selected_groups':selected_groups,'self_control_fields':{t:sorted(v) for t,v in controls.items()},
        'target_level_probe_self_disclosure':self_disclosure,
        'joint_events':[{k:v for k,v in plan.items() if k!='family'}|{'family_id':plan['family']['id']} for plan in plans.values()],
        'target_latest_role_events':list(latest_roles.values()),'own_facts':own_facts,'relational_inferences':relational,'material_use':usage}
    ledger['travel_away_days']={actor:sorted(days) for actor,days in away.items() if days}
    ledger['calendar_adjustments']=date_adjustments
    return public,truth,ledger


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--split',choices=['pilot','final'],required=True);p.add_argument('--targets',type=int,required=True)
    for key in ('seed-file','public-dir','private-dir','report'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--protocol',type=Path,default=HERE/'protocol.json');a=p.parse_args()
    if a.targets<=0 or a.targets%4:p.error('Targets must be positive multiple of4')
    for d in (a.public_dir,a.private_dir):
        if d.exists() and any(d.iterdir()):p.error('Refuse nonempty output directory')
    protocol=read(a.protocol)
    if protocol['relational_probe_fields']!=PROBES:raise ValueError('Registered probe fields changed')
    seed=read(a.seed_file)['master_seed'];own,pools,scenes,hashes=material_banks(a.split,protocol)
    counts=Counter();fields=Counter();conditions=Counter();use=Counter();family_use=Counter();texts=Counter();comments=[];seen=set()
    for n in range(a.targets//4):
        public,truth,ledger=build_circle(seed,a.split,n,protocol,own,pools,scenes);name=public['circle_id']+'.json'
        current=[public['circle_id']]+[x['id'] for key in ('actors','records','questions') for x in public[key]]
        if len(current)!=len(set(current)) or set(current)&seen:raise ValueError('Identifier reused')
        seen.update(current);write(a.public_dir/name,public);write(a.private_dir/'truth'/name,truth);write(a.private_dir/'life_histories'/name,ledger)
        counts.update(circles=1,targets=4,accounts=32,questions=len(public['questions']),records=len(public['records']))
        for q in public['questions']:fields[q['field']]+=1
        for row in truth['answers']:conditions[row['condition']]+=1
        for r in public['records']:
            if r['reply_to'] is None:counts['roots']+=1;texts[r['text']]+=1
            else:counts['comments']+=1;comments.append(len(r['text']))
        for row in ledger['material_use']:use[row['material_id']]+=1;family_use[row['family_id']]+=1
    comments.sort()
    report={'build_kind':'Joint fictional events and source-self facts with field-limited relational support; finite model-authored prose families',
        'split':a.split,'counts':dict(counts),'support_accounts':counts['accounts']-counts['targets'],'fields':dict(fields),'conditions':dict(conditions),
        'comment_characters':{'min':min(comments),'median':comments[len(comments)//2],'max':max(comments)},
        'material_hashes':hashes,'protocol_sha256':sha(a.protocol),'generator_sha256':sha(__file__),'seed_sha256':sha(a.seed_file),
        'material_variants_used':len(use),'material_variant_max_reuse':max(use.values()),'family_count_used':len(family_use),
        'material_reuse_histogram':dict(Counter(use.values())),'exact_root_duplicate_groups':sum(x>1 for x in texts.values()),
        'exact_root_duplicate_excess':sum(x-1 for x in texts.values()),'actual_evaluated_unique_targets':0,'actual_prediction_rows':0,
        'semantic_support_independently_reviewed':False}
    write(a.report,report);print(json.dumps({'counts':dict(counts),'conditions':dict(conditions),'split':a.split,'actual_predictions':0},ensure_ascii=False))


if __name__=='__main__':main()
