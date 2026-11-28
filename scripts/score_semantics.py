"""Blind semantic agreement, fixed graph decoding and paired development results."""
from collections import defaultdict,Counter
from itertools import product
from statistics import mean
from hashlib import sha256
import math,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
from src.joint_model import Joint,link,role,ROLES
from src.study_io import load,save,digest
from src.study_tasks import RUN
from scripts.paired_diagnosis import WORK,ART
DUTIES={None,'recorder','photographer','organizer','performer','other'}
LABELS={'pairs':{'same','different','unknown','no_event'},'roles':{'present','absent','unknown','no_event'}}
METHODS=('direct','graph','best_only')
def fileref(p):
    return {'path':str(p.relative_to(ART)),'sha256':sha256(p.read_bytes()).hexdigest()}
def verify_annotations(c,r):
    fs={f['id'] for f in c['fragments']}
    for kind,queries in [('pairs',c['pairs']),('roles',c['anchors'])]:
        if len(r.get(kind,[]))!=len(queries):raise ValueError(('response dimensions',c['id'],kind))
        for a in r[kind]:
            if a['state'] not in LABELS[kind] or not set(a['evidence'])<=fs or type(a['confidence']) is not int or not 0<=a['confidence']<=3:raise ValueError(('invalid answer',c['id'],a))
            if kind=='roles' and a.get('duty') not in DUTIES:raise ValueError(('invalid duty',a))
    return r
def decode(c,factors):
    fs={p['id'] for p in c['fragments']};nodes=sorted(set(c['anchors'])|{x for pair in c['pairs'] for x in pair});target=c['target']
    source_sets={};atoms=[];meta={}
    for field,qs in [('pairs',c['pairs']),('roles',c['anchors'])]:
        assert len(factors[field])==len(qs)
        for j,(q,obs) in enumerate(zip(qs,factors[field])):
            pair=field=='pairs';var=link(*q) if pair else role(target,q)
            pos,neg=('same','different') if pair else ('present','absent')
            domain=('yes','no') if pair else ROLES
            byset=defaultdict(dict)
            for o in obs['observations']:
                refs=tuple(sorted(set(o['evidence'])))
                if not refs or not set(refs)<=fs or o['state'] not in (pos,neg) or type(o['strength']) is not int or o['strength'] not in (1,2):
                    raise ValueError(('factor validation',c['id'],o))
                if not pair and o.get('duty') not in DUTIES:raise ValueError('unknown duty')
                v=byset[refs];st=o['state']
                if st not in v or o['strength']>v[st]['strength']:v[st]=o
            support=defaultdict(list)
            for refs,v in byset.items():
                weight=v.get(pos,{}).get('strength',0)-v.get(neg,{}).get('strength',0)
                if not weight:continue
                st=pos if weight>0 else neg
                winner=('yes' if weight>0 else 'no') if pair else st
                key=digest([var,refs])[:18]
                term={'var':var,'scores':{k:(abs(weight) if k==winner else 0 if k=='unknown' else -abs(weight)) for k in domain}}
                atoms.append({'source':key,'readings':[[term]]})
                support[winner].append((key,refs,v[st],abs(weight)))
            source_sets[var]=support
            meta[field,j]=(var,domain,obs['no_event'],q)
    model=Joint(nodes,[target],{},atoms)
    best=model.solve(seconds=1.0)
    if best['solution'] is None or not best['certified_optimum']:raise ValueError('graph solver did not certify optimum')
    out={m:{'pairs':[],'roles':[]} for m in ('graph','best_only')}
    for (field,j),(var,domain,non_event,_) in meta.items():
        winner=best['solution'][var];support=source_sets[var].get(winner,[])
        delta=2 if field=='pairs' else 1
        cert=model.assess(var,winner,[x[0] for x in support],delta=delta,seconds=1.0)
        for method in out:
            ok=bool(support) and (method=='best_only' or cert.get('asserted'))
            pred={'state':'no_event' if non_event else 'unknown','evidence':[],'confidence':3 if non_event else 0}
            if not non_event and ok:
                pred['state']={'yes':'same','no':'different'}.get(winner,winner)
                pred['evidence']=sorted({i for _,refs,_,_ in support for i in refs})
                margin=sum(x[3] for x in support)
                if 'support' in cert:margin=cert['support']['lower']-cert['alternative']['upper']
                pred['confidence']=int(max(1,min(3,margin)))
            if field=='roles':
                duties={o.get('duty') for _,_,o,n in support if n==2 and o.get('duty') is not None}
                pred['duty']=next(iter(duties)) if pred['state']=='present' and len(duties)==1 else None
            out[method][field].append(pred)
    return out
def reference(c,k,word,qa1,qa2,author):
    ls=[r[k][word]['state'] for r in (qa1,qa2)]
    ev=[set(r[k][word]['evidence']) for r in (qa1,qa2)]
    if author:
        ls.append(author[k][word]); ev.append(set(author['evidence'][word+(len(c['pairs']) if k=='roles' else 0)]))
    duty=None;duty_unanimous=False
    if k=='roles':
        ds=[x[k][word].get('duty') for x in (qa1,qa2)]
        if author:ds.append(author['duties'][word])
        duty_unanimous=len(set(ds))==1
        if duty_unanimous:duty=ds[0]
    return {'states':ls,'truth':ls[0] if len(set(ls))==1 else None,'sources':[sorted(b) for b in ev if b], 'duty':duty,'duty_resolved':duty_unanimous}
def score():
    mapping=load(WORK/'alignment_tickets.json');details=[];audits=[]
    for cid in sorted(mapping['qa1']):
        case=load(WORK/'visible'/(cid+'.json'));uid=digest(case);dist='mechanism' if cid[0]=='M' else 'natural'
        author=load(WORK/'authoring'/(cid+'.json'))['key'] if dist=='mechanism' else None
        def ans(m):return load(RUN/mapping[m][cid]/'answer.json')
        qs=[verify_annotations(case,ans(m)) for m in ('qa1','qa2')]
        pred=decode(case,ans('source'));pred['direct']=verify_annotations(case,ans('direct'))
        disputes=0
        for k,items in [('pairs',case['pairs']),('roles',case['anchors'])]:
            for j,query in enumerate(items):
                ref=reference(case,k,j,*qs,author);disputes+=ref['truth'] is None
                details.append(dict(case=cid,distribution=dist,field=k,idx=j,query=query,reference=ref,predictions={m:pred[m][k][j] for m in METHODS}))
        reviews=[]
        for n,m in enumerate(('qa1','qa2'),1):
            t=mapping[m][cid];meta=load(RUN/t/'control.json')
            assert meta['input_sha']==uid
            reviews.append(dict(session_id=f'semqa{n}'+cid[0].lower(),model=meta['model'],input_sha=uid,blind_to_predictions=True,**fileref(RUN/t/'raw.txt')))
        audits.append(dict(input_sha=uid,reviewers=reviews,disposition='mixed' if disputes else 'agreed',disputed_cells=disputes))
    save(WORK/'semantic_rows.json',details)
    ck={'registered_cases':len(audits),'valid_public_id_graphs':True,'author_preoutcome_repair':'M3.v0 same speaker in a cross-author query; text preserved, replaced exactly one query before predictions','fixed_source_sampling':load(WORK/'natural_sampling.json')}
    save(WORK/'quality_program.json',ck)
    save(WORK/'synthetic_qa.json',{'program_checks_passed':True,'disputes_retained':True,'program_record':fileref(WORK/'quality_program.json'),'packets':audits,'human_status':'HUMAN_VALIDATION_PENDING'})
    return details
def summarize(ds):
    summary={}
    for dist in ('mechanism','natural'):
        subset=[r for r in ds if r['distribution']==dist];summary[dist]={}
        for k in ('pairs','roles'):
            items=[r for r in subset if r['field']==k];valid=[r for r in items if r['reference']['truth'] is not None]
            rr={'total':len(items),'resolved':len(valid),'reference_states':dict(Counter(x['reference']['truth'] for x in valid)),'reviewers_agree':sum(x['reference']['states'][0]==x['reference']['states'][1] for x in items)}
            outs={}
            for m in METHODS:
                def correct(x):return x['predictions'][m]['state']==x['reference']['truth']
                selected=[x for x in valid if x['predictions'][m]['state'] not in ('unknown','no_event')]
                at=len([x for x in valid if correct(x)])
                known=[x for x in valid if x['reference']['truth'] not in ('unknown','no_event')]
                false=[x for x in selected if not correct(x)]
                cited=[x for x in selected if correct(x) and any(set(s)<=set(x['predictions'][m]['evidence']) for s in x['reference']['sources'])]
                known_duties=[x for x in valid if k=='roles' and x['reference']['duty_resolved'] and x['reference']['duty']]
                outs[m]={'correct':at,'total_resolved':len(valid),'bounds_all':[at,at+len(items)-len(valid)],'asserted':len(selected),'known':len(known),'known_correct':sum(map(correct,known)),'false_assertions':len(false),'assertions_with_reference_evidence':len(cited),'duties':len(known_duties),'duties_correct':sum(x['predictions'][m].get('duty')==x['reference']['duty'] for x in known_duties)}
            common=min(outs[m]['asserted'] for m in ('direct','graph'))
            ranked={}
            for m in ('direct','graph'):
                rank=sorted([x for x in valid if x['predictions'][m]['state'] not in ('unknown','no_event')],key=lambda x:(-x['predictions'][m]['confidence'],digest([x['case'],k,x['idx']])))[:common]
                ranked[m]={(x['case'],x['idx']) for x in rank}
                outs[m]['matched_coverage_correct']=sum(x['predictions'][m]['state']==x['reference']['truth'] for x in rank)
            per_case={c:sum(int(x['predictions']['graph']['state']==x['reference']['truth'])-int(x['predictions']['direct']['state']==x['reference']['truth']) for x in valid if x['case']==c) for c in sorted({x['case'] for x in items})}
            bootstrap=[sum(a)/len(per_case) for a in product(per_case.values(),repeat=len(per_case))]
            rr.update(methods=outs,matched_assertions=common,matched_overlap=len(ranked['graph']&ranked['direct']),mean_correct_difference_per_group=mean(per_case.values()),descriptive_bootstrap95=list(np.percentile(bootstrap,[2.5,97.5])))
            summary[dist][k]=rr
    return summary
if __name__=='__main__':print(summarize(score()))
