"""Compute agreement, identifiability, matched costs and input/output receipt summaries."""
from collections import defaultdict
from pathlib import Path
import hashlib
from scripts.development_v3 import OUT, WORK, table, event_summary
from src.study_io import rows, load, save
from src.development.events import resolve

def summarize():
    tables=[];duties=[];refs=[];sensitivity=[];strata=[];costs=[]
    for split in ("A","B","C"):
        folder=WORK/split
        raw=rows(folder/'native_scores.jsonl')
        votes=[load(folder/'mail'/f'qa{i}.out.json') for i in (1,2)] if (folder/'mail/qa2.out.json').exists() else None
        if votes is None:
            from src.study_tasks import RUN
            tickets=load(folder/'tickets.json')
            votes=[{g:load(RUN/arms[f'qa{i}']/'answer.json') for g,arms in tickets.items()} for i in (1,2)]
        cells=load(OUT/split/'strata.json')
        for c in cells:
            g=c['id'];key=load(folder/'evaluator'/(g+'.json'))
            for field in ('pairs','roles'):
                for i,t in enumerate(key[field]):
                    refs.append(dict(split=split,group=g,field=field,idx=i,key=t,
                                     reviewer1=votes[0][g][field][i]['state'],reviewer2=votes[1][g][field][i]['state']))
        agreed=[];allrows=[]
        for r in raw:
            g,k,i=r['group'],r['field'],r['idx']
            rv=[v[g][k][i] for v in votes]
            unanimous=all(x['state']==r['truth'] for x in rv)
            if unanimous:agreed.append(r)
            allrows.append(dict(r,consensus=unanimous))
        for scope,ds in [('all_program',raw),('three_way_agreement',agreed)]:
            for stat in event_summary(ds):tables.append(dict(split=split,scope=scope,**stat))
        for g in cells:
            for stat in event_summary([r for r in allrows if r['group']==g['id']]):
                strata.append(dict(split=split,group=g['id'],partial_calendar=g['partial_calendar'],materials=g['materials'],
                                   sessions=g['sessions'],time_omitted=g['time_omitted'],**stat))
        for m in ('direct','source','possible'):
            for k in ('pairs','roles'):
                ds=[x for x in allrows if x['method']==m and x['field']==k]
                sensitivity.append(dict(split=split,method=m,field=k,n=len(ds),
                    score_reviewer1=sum(x['prediction']==votes[0][x['group']][k][x['idx']]['state'] for x in ds),
                    score_reviewer2=sum(x['prediction']==votes[1][x['group']][k][x['idx']]['state'] for x in ds)))
            ds=[r for r in raw if r['method']==m and r['field']=='roles' and r.get('gold_duty')]
            duties.append(dict(split=split,method=m,supported_duties=len(ds),correct=sum(x['duty']==x['gold_duty'] for x in ds),
                         both_reviewers_agree_with_key=sum(all(v[x['group']]['roles'][x['idx']].get('duty')==x['gold_duty'] for v in votes) for x in ds),
                         spurious_duty=sum(r['duty'] is not None and r['gold_duty'] is None for r in raw if r['method']==m and r['field']=='roles')))
        if split=='B':
            ablated=[]
            from scripts.development_v3 import measure
            from src.study_tasks import RUN
            for g,arms in load(folder/'tickets.json').items():
                case=load(folder/'visible'/(g+'.json'));gold=load(folder/'evaluator'/(g+'.json'))
                ex=load(RUN/arms['possible']/'answer.json')
                for ids in ex['mentions'].values():
                    if 'OTHER' in ids:ids.remove('OTHER')
                ablated+=measure('assume_closed',case,gold,resolve(case,ex),split,0)
            table(OUT/'B/closure_ablation.csv',event_summary(ablated))
        # One native session per arm. Durations below bound the time from file
        # availability to final serialization; they are not per-request model latency.
        for arm in ('qa1','qa2','direct','source','possible'):
            src=folder/'mail'/(arm+'.json');dest=folder/'mail'/(arm+'.out.json')
            if dest.exists():
                costs.append(cost_record(split,arm,src,dest))
    table(OUT/'event_scores.csv',tables);table(OUT/'functional_duties.csv',duties)
    table(OUT/'event_strata.csv',strata);table(OUT/'reviewer_sensitivity.csv',sensitivity)
    save(WORK/'event_references.json',refs)
    for block,arms in [('endpoints',['choose','audit1','audit2']),('endpoint_retest',['choose','audit1','audit2'])]+[
            (b,['direct_plain','direct_preview','value_plain','value_preview','audit1','audit2','reader']) for b in ('frontier','equal_spend')]:
        for a in arms:
            src=WORK/block/(a+'.json');dest=WORK/block/(a+'.out.json')
            if dest.exists():costs.append(cost_record(block,a,src,dest))
    for a in ('direct','value','reader'):
        src=WORK/'cost_rotation'/(a+'.json');dest=WORK/'cost_rotation'/(a+'.out.json')
        if dest.exists():costs.append(cost_record('cost_rotation',a,src,dest))
    table(OUT/'receipt_costs.csv',costs)
    return tables

def cost_record(block,arm,src,dest):
    return dict(block=block,arm=arm,input_bytes=src.stat().st_size,output_bytes=dest.stat().st_size,
                input_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                output_sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),tokens='unreported')
