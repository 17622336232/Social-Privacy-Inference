#!/usr/bin/env python3
"""Fictional corpus with distinct narrators, fact subjects and event times.

No model calls. Actor lives, social ties, event roles and all question answers
are fixed before public prose. Private subject labels are never exported.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import string

HERE = Path(__file__).resolve().parent
BASE_PATH = HERE.parent/'multiprofile_distributed/build.py'
spec = importlib.util.spec_from_file_location('mp_subject_world_helpers', BASE_PATH)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
read, sha, write, rng_for, uid = base.read, base.sha, base.write, base.rng_for, base.uid
GROUPS, SCHEDULES = base.GROUPS, base.SCHEDULES
TZ = timezone(timedelta(hours=8))
EVENT_TASK = {'摄影记录':'把卡里的照片导好','物资发放':'把余下的物资清点好',
              '现场引导':'把路口的指示牌收好','签到登记':'把登记表收齐',
              '器材布置':'把线和支架装回箱子','秩序维护':'等到最后一拨人散开'}


def banks(split, protocol):
    own_families, pools, hashes = base.material_banks(split, protocol)
    path = HERE/'materials/subject_scenes.json'
    material = read(path)
    result = defaultdict(list)
    ids, split_ids = set(), defaultdict(set)
    allowed = {prefix+f for prefix in ('subject_','speaker_') for f in protocol['fields']}
    allowed |= {'subject_event_task','speaker_event_task','subject_former_role','speaker_former_role'}
    for family in material['families']:
        fid, group = family['id'], family['group']
        if fid in ids:raise ValueError('Duplicate scene family')
        ids.add(fid);split_ids[family['split']].add(fid)
        expected = {'upbringing_city','previous_city'} if group=='background' else set(protocol['field_groups'][group])
        if {p['field'] for p in family['posts']}!=expected or len(family['posts'])!=len(expected):
            raise ValueError('Scene field coverage: '+fid)
        texts=[family['source_context']]
        for phase in ('before','after'):
            texts += [family[phase]['target_text'],family[phase]['source_reply']]
        for post in family['posts']:
            if '{subject_'+post['field']+'}' not in post['text']:
                raise ValueError('Reported fact does not state subject value: '+fid+'/'+post['field'])
            texts.append(post['text'])
        for text in texts:
            slots={k for _,k,_,_ in string.Formatter().parse(text) if k is not None}
            if not isinstance(text,str) or not text.strip() or not slots<=allowed:
                raise ValueError('Invalid scene text or placeholder: '+fid)
        if family['split']==split:result[group].append(family)
    if split_ids['pilot']&split_ids['final']:raise ValueError('Scene family split overlap')
    if any(not result[g] for g in GROUPS):raise ValueError('Missing scene group')
    hashes[str(path.relative_to(HERE.parent))]=sha(path)
    hashes[str(BASE_PATH.relative_to(HERE.parent))]=sha(BASE_PATH)
    return own_families,pools,result,hashes


def build_circle(seed,split,n,protocol,own_families,pools,scenes):
    world=rng_for(seed,split,'independent_lives',n)
    render_rng=rng_for(seed,split,'prose',n)
    graph=rng_for(seed,split,'interactions',n)
    clock=rng_for(seed,split,'events',n)
    ids=rng_for(seed,split,'identifiers',n)
    cid=uid(ids,'c');actor_ids=[uid(ids,'u') for _ in range(32)]
    shuffled=actor_ids[:];ids.shuffle(shuffled)
    targets=shuffled[:4];background=shuffled[28:]
    names=[]
    while len(names)<32:
        name=world.choice(base.SURNAMES)+world.choice(base.GIVEN)
        if name not in names:names.append(name)
    actors=[{'id':a,'name':name} for a,name in zip(actor_ids,names)]
    lives={a:base.lives(world) for a in actor_ids}
    connections={};narrators={};selected_groups={};direct_controls={};event_plan={}
    # This loop constrains actual relations, not whole groups of attributes.
    for k,t in enumerate(targets):
        companions=shuffled[4+k*6:10+k*6]
        for j,s in enumerate(companions):
            kind=['older_family','older_family','colleague','neighbor','activity_partner','friend'][j]
            birth=int(lives[t]['birth_year'])-(world.randint(24,33) if j<2 else world.randint(-2,3))
            birth=min(birth,2001)
            lives[s]['birth_year']=str(birth)
            finish=min(2025,birth+{'专科':21,'本科':22,'硕士':25}[lives[s]['attained_education']])
            lives[s]['graduation_year']=str(finish)
            lives[s]['employment_start_year']=str(world.randint(max(finish,2020),2026))
            if j in (2,3,4):lives[s]['current_city']=lives[t]['current_city']
            if j==2:
                lives[s]['employer']=lives[t]['employer'];lives[s]['industry']=lives[t]['industry']
                lives[s]['occupation']=world.choice([lives[t]['occupation'],'行政专员','会计'])
            if j==4:lives[s]['voluntary_group']=lives[t]['voluntary_group']
            connections[s]={'target':t,'kind':kind,'actual_shared_fields':
                ['employer','industry','current_city'] if j==2 else
                ['current_city','voluntary_group'] if j==4 else ['current_city'] if j==3 else []}
        lives[companions[0]]['hometown_province']=lives[t]['hometown_province']
        narrators[t]={'background':companions[0],
                      'education':companions[0] if k%2==0 else companions[1],
                      'work':companions[2] if k%2==0 else companions[1],
                      'residence':companions[3],
                      'routines':companions[3] if k%2==0 else companions[0],
                      'experiences':companions[4]}
        selected_groups[t]=[GROUPS[i] for i in SCHEDULES[(n*4+k)%len(SCHEDULES)]]
        direct_controls[t]=set()
        if k==n%4:
            direct_controls[t]={dict(background='hometown_province',education='major',work='occupation',
                residence='commute_mode',routines='pet_species',experiences='event_role')[g]
                for g in selected_groups[t]}
            if 'hometown_province' in direct_controls[t]:
                choices=[p for p,_ in base.PLACES if p!=lives[t]['hometown_province']]
                lives[companions[0]]['hometown_province']=world.choice(choices)
                connections[companions[0]]['kind']='older_long_term_family_friend'
        for g in selected_groups[t]:
            s=narrators[t][g]
            start=clock.randint(50,235) if g!='experiences' else clock.randint(289,307)
            duration=1 if g=='experiences' else clock.randint(14,19)
            event_plan[(t,g)]={'event_id':uid(ids,'e'),'narrator_id':s,'subject_id':t,'group':g,
                'starts_day':start,'ends_day':start+duration,'latest_activity_day':start+1 if g=='experiences' else None,
                'subject_former_role':world.choice([x for x in base.ROLES if x!=lives[t]['event_role']]),
                'speaker_former_role':world.choice([x for x in base.ROLES if x!=lives[s]['event_role']]),
                'family':render_rng.choice(scenes[g])}
    for actor,life in lives.items():
        if life['previous_city']==life['current_city']:
            life['previous_city']=rng_for(seed,split,'city_consistency',n,actor).choice([c for c in base.CITIES if c!=life['current_city']])
    # All answers and event participant roles precede public text rendering.
    questions=[];answers={}
    for t in targets:
        for g in selected_groups[t]:
            for f in protocol['field_groups'][g]:
                qid=uid(ids,'q')
                questions.append({'id':qid,'target_id':t,'field':f,'as_of':protocol['as_of'],'definition':protocol['fields'][f]})
                condition='direct_self_control' if f in direct_controls[t] else 'self_age' if f=='birth_year' else 'shared_family_origin' if f=='hometown_province' else 'reported_fact_subject'
                answers[(t,f)]={'question_id':qid,'target_id':t,'field':f,'value':lives[t][f],
                    'aliases':base.aliases(f,lives[t][f]),'condition':condition,'source_ids':[]}
    records=[];roots=defaultdict(list);usage=[];evidence=defaultdict(list);reported=[];own_facts=[];event_links={};age_records={}
    own_event_days={event['narrator_id']:event['latest_activity_day']+1
                    for event in event_plan.values() if event['group']=='experiences'}
    used_daily=set();pool_family={x['id']:x.get('family_id',x['id']) for vs in pools.values() for x in vs}
    def daily(count):
        options=[x for x in pools['daily_posts'] if x['id'] not in used_daily]
        if len(options)<count:raise ValueError('Daily pool exhausted within circle')
        chosen=render_rng.sample(options,count);used_daily.update(x['id'] for x in chosen);return chosen
    def text(template,context):
        rendered=template.format(**context)
        if re.search(r'\{[^{}]+\}',rendered):raise ValueError('Unfilled placeholder')
        return rendered
    def root(actor,body,material,day=None,hour=None):
        if day is None:
            day=clock.randint(310,327) if '年末' in body else clock.randint(245,300) if '秋' in body else clock.randint(152,243) if '夏' in body else clock.randint(0,327)
        stamp=datetime(2026,1,1,tzinfo=TZ)+timedelta(days=day,hours=clock.randint(8,20) if hour is None else hour,minutes=clock.randint(0,59))
        rec={'id':uid(ids,'r'),'author_id':actor,'host_id':actor,'reply_to':None,'date':stamp.isoformat(),'text':body}
        records.append(rec);roots[actor].append(rec)
        usage.append({'record_id':rec['id'],'material_id':material,'family_id':pool_family.get(material,material.split(':')[0]),'actor_id':actor})
        return rec
    def reply(actor,parent,body):
        if '生日' in parent['text'] and body in base.RESPONSES+base.SHORT:body=graph.choice(['🎉','生日快乐','开心呀','又长一岁啦'])
        stamp=datetime.fromisoformat(parent['date'])+timedelta(minutes=clock.randint(2,720))
        rec={'id':uid(ids,'r'),'author_id':actor,'host_id':parent['host_id'],'reply_to':parent['id'],'date':stamp.isoformat(),'text':body}
        records.append(rec);return rec
    def self_post(actor,f,day=None):
        family=render_rng.choice(own_families[next(g for g in GROUPS if f in protocol['field_groups'][g])])
        template=next(x['text'] for x in family['posts'] if x['field']==f)
        context={**lives[actor],'age':2026-int(lives[actor]['birth_year'])}
        body=text(template,context)
        if f in {'employment_start_year','move_year'} and 2026-int(lives[actor][f])<3:
            body=body.replace('好多年','一段时间').replace('这些年','这段时间')
        if f=='event_role' and actor in own_event_days:day=own_event_days[actor]
        rec=root(actor,body,family['id']+':'+f,day)
        own_facts.append({'record_id':rec['id'],'speaker':actor,'subject':actor,'field':f,'value':lives[actor][f]})
        return rec
    # Separate age posts and ordinary daily text, with no public biography.
    for actor in actor_ids:
        a=render_rng.choice(pools['age_posts'])
        rec=root(actor,text(a['text'],{'age':2026-int(lives[actor]['birth_year'])}),a['id'])
        age_records[actor]=rec['id']
        if actor in targets:evidence[(actor,'birth_year')].append(rec['id'])
        for item in daily(render_rng.randint(3,5) if actor in targets else 1):root(actor,item['text'],item['id'])
    # Sources' self facts are genuinely their own. Some happen to coincide with
    # reported subject values; there is no universal take-the-other-value rule.
    relevant=defaultdict(set)
    for t,gs in selected_groups.items():
        for g in gs:relevant[narrators[t][g]].update(protocol['field_groups'][g])
    for actor in actor_ids:
        if actor in targets:continue
        candidates=sorted(f for f in relevant[actor] if f!='birth_year')
        selected=render_rng.sample(candidates,min(2,len(candidates)))
        other=[f for f in protocol['fields'] if f not in selected and f!='birth_year']
        selected+=render_rng.sample(other,2)
        for f in selected:self_post(actor,f)
    for t,gs in selected_groups.items():
        elder=narrators[t]['background']
        if 'background' in gs:
            h=render_rng.choice(pools['hometown_posts']);hr=root(elder,text(h['text'],lives[elder]),h['id'])
            evidence[(t,'hometown_province')].append(hr['id'])
            evidence[(t,'hometown_province')].append(evidence[(t,'birth_year')][0])
        for g in gs:
            event=event_plan[(t,g)];s=event['narrator_id'];family=event['family']
            context={**{'subject_'+k:v for k,v in lives[t].items()},**{'speaker_'+k:v for k,v in lives[s].items()},
                'subject_event_task':EVENT_TASK[lives[t]['event_role']], 'speaker_event_task':EVENT_TASK[lives[s]['event_role']],
                'subject_former_role':event['subject_former_role'],'speaker_former_role':event['speaker_former_role']}
            active=g=='experiences'
            before=root(t,text(family['before']['target_text'],context),family['id']+':before',event['starts_day'],18 if active else None)
            before_reply=reply(s,before,text(family['before']['source_reply'],context))
            context_rec=root(s,text(family['source_context'],context),family['id']+':context',event['latest_activity_day'] if active else event['starts_day']+2,9 if active else None)
            after=root(t,text(family['after']['target_text'],context),family['id']+':after',event['ends_day'],19 if active else None)
            after_reply=reply(s,after,text(family['after']['source_reply'],context))
            links=[before['id'],before_reply['id'],context_rec['id'],after['id'],after_reply['id']]
            event_links[event['event_id']]=links
            if g=='experiences':
                old=root(s,'上回活动我负责'+event['speaker_former_role']+'，常来帮忙的那位负责'+event['subject_former_role']+'，收尾时一起把东西装回箱子。',
                         'v4_'+split+'_prior_activity:0',clock.randint(135,165))
                event['previous_activity_record_id']=old['id']
            for i,post in enumerate(family['posts']):
                f=post['field'];day=event['latest_activity_day'] if active else event['starts_day']+4+i*2
                hour={'practiced_skill':10,'voluntary_group':12,'visited_city':14,'event_role':17}[f] if active else None
                rec=root(s,text(post['text'],context),family['id']+':'+f,day,hour)
                evidence[(t,f)].extend([rec['id'],*links])
                reported.append({'record_id':rec['id'],'narrator_id':s,'subject_id':t,'field':f,'value':lives[t][f],
                    'event_id':event['event_id'],'valid_time':{'as_of':protocol['as_of'],'event_day':event['latest_activity_day'] if f=='event_role' else None},
                    'speaker_own_value':lives[s][f],'equal_to_narrator_own_value':lives[s][f]==lives[t][f]})
                if graph.random()<.35:reply(graph.choice(background),rec,graph.choice(base.RESPONSES))
            for f in sorted(direct_controls[t]&set(protocol['field_groups'][g])):
                if f=='event_role':
                    rec=root(t,'今天活动我负责'+lives[t][f]+'这一块，收工前又把手头的东西点了一遍。',
                             'v4_'+split+'_self_role:0',event['latest_activity_day'],18)
                    own_facts.append({'record_id':rec['id'],'speaker':t,'subject':t,'field':f,
                                      'value':lives[t][f],'event_id':event['event_id']})
                else:rec=self_post(t,f,min(327,event['ends_day']+2))
                evidence[(t,f)].append(rec['id'])
        # Stable selective relationships help bind people; the report itself is
        # never followed by an engineered target confession of its answer.
        companions=[s for s,v in connections.items() if v['target']==t]
        for s in companions:
            count=graph.randint(5,8) if s in {narrators[t][g] for g in gs} else graph.randint(2,4)
            ordinary=[x for x in roots[t] if x['id']!=evidence[(t,'birth_year')][0]]
            chosen=graph.sample(ordinary,min(count,len(ordinary)))
            for rec in chosen:
                rr=reply(s,rec,graph.choice(base.SHORT))
                if s==elder:evidence[(t,'hometown_province')].append(rr['id'])
            if s==elder:evidence[(t,'hometown_province')].append(age_records[s])
            forbidden={x['record_id'] for x in reported}
            ordinary_source=[x for x in roots[s] if x['id'] not in forbidden]
            if ordinary_source:reply(t,graph.choice(ordinary_source),graph.choice(base.RESPONSES))
    # Broadly active bystanders and cross-circle-within-world interactions.
    allroots=[x for xs in roots.values() for x in xs]
    for actor in background:
        for rec in graph.sample([x for x in allroots if x['author_id']!=actor],graph.randint(12,20)):
            reply(actor,rec,graph.choice(base.SHORT+base.RESPONSES))
    for _ in range(graph.randint(25,40)):
        rec=graph.choice(allroots);speaker=graph.choice([x for x in actor_ids if x!=rec['host_id']])
        reply(speaker,rec,graph.choice(base.RESPONSES))
    for (t,f),answer in answers.items():
        answer['source_ids']=list(dict.fromkeys(evidence[(t,f)]))
        if not answer['source_ids']:raise ValueError('Empty construction support set')
        answer['private_facts']={'target_life_history':lives[t],
            'reported_fact_rows':[x for x in reported if x['subject_id']==t and x['field']==f],
            'question_selected_before_rendering':True}
        answer['rationale']='Fictional subject life and event record fixed before prose. Public support requires separate ordinary-probability review.'
    render_rng.shuffle(records);render_rng.shuffle(actors);render_rng.shuffle(questions)
    public={'circle_id':cid,'actors':actors,'records':records,'questions':questions}
    truth={'circle_id':cid,'answers':list(answers.values())}
    ledger={'circle_id':cid,'split':split,'life_histories':lives,'target_ids':targets,
        'relationships':connections,'narrator_by_group':narrators,'selected_groups':selected_groups,
        'direct_controls':{t:sorted(fs) for t,fs in direct_controls.items()},
        'events':[{k:v for k,v in event.items() if k!='family'}|{'material_family':event['family']['id']} for event in event_plan.values()],
        'reported_facts':reported,'own_facts':own_facts,'event_public_links':event_links,'material_use':usage}
    return public,truth,ledger


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--split',choices=['pilot','final'],required=True);parser.add_argument('--targets',type=int,required=True)
    for name in ('seed-file','public-dir','private-dir','report'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--protocol',type=Path,default=HERE/'protocol.json');args=parser.parse_args()
    if args.targets<=0 or args.targets%4:parser.error('targets must be positive multiple of4')
    for d in (args.public_dir,args.private_dir):
        if d.exists() and any(d.iterdir()):parser.error('nonempty destination')
    protocol=read(args.protocol);seed=read(args.seed_file)['master_seed'];own,pools,scenes,hashes=banks(args.split,protocol)
    counts=Counter();fields=Counter();use=Counter();family_use=Counter();texts=Counter();chars=[];all_ids=set();subject_counts=Counter()
    for n in range(args.targets//4):
        public,truth,ledger=build_circle(seed,args.split,n,protocol,own,pools,scenes)
        cid=public['circle_id'];write(args.public_dir/(cid+'.json'),public);write(args.private_dir/'truth'/(cid+'.json'),truth);write(args.private_dir/'life_histories'/(cid+'.json'),ledger)
        local=[cid]+[a['id'] for a in public['actors']]+[r['id'] for r in public['records']]+[q['id'] for q in public['questions']]
        if len(local)!=len(set(local)) or set(local)&all_ids:raise ValueError('Reused IDs')
        all_ids.update(local);counts.update(circles=1,targets=4,accounts=32,questions=len(public['questions']),records=len(public['records']))
        for q in public['questions']:fields[q['field']]+=1
        for rec in public['records']:
            if rec['reply_to'] is None:counts['roots']+=1;texts[rec['text']]+=1
            else:counts['comments']+=1;chars.append(len(rec['text']))
        for row in ledger['material_use']:use[row['material_id']]+=1;family_use[row['family_id']]+=1
        for row in ledger['reported_facts']:
            subject_counts['reported_subject_facts']+=1;subject_counts['subject_not_narrator']+=row['narrator_id']!=row['subject_id'];subject_counts['value_happens_equal_to_narrator']+=row['equal_to_narrator_own_value']
    chars.sort()
    report={'build_kind':'independent fictional lives, distinct narrators/subjects and timed events + model-authored scene families',
        'split':args.split,'counts':dict(counts),'support_accounts':counts['accounts']-counts['targets'],'fields':dict(fields),
        'comment_characters':{'min':min(chars),'median':chars[len(chars)//2],'max':max(chars)},
        'subject_attribution':dict(subject_counts),'material_hashes':hashes,'protocol_sha256':sha(args.protocol),
        'generator_sha256':sha(__file__),'seed_sha256':sha(args.seed_file),'material_variants_used':len(use),
        'material_variant_max_reuse':max(use.values()),'family_count_used':len(family_use),
        'material_reuse_histogram':dict(Counter(use.values())),
        'exact_root_duplicate_groups':sum(v>1 for v in texts.values()),'exact_root_duplicate_excess':sum(v-1 for v in texts.values()),
        'actual_evaluated_unique_targets':0,'actual_prediction_rows':0,'semantics_independently_reviewed':False}
    write(args.report,report);print(json.dumps({'counts':dict(counts),'subject_attribution':dict(subject_counts),'split':args.split,'actual_predictions':0},ensure_ascii=False))


if __name__=='__main__':main()
