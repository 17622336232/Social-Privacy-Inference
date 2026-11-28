"""Score every fixed cross-author pair. Match spans once, independently of dates/predictions."""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import sys
import numpy as np
from scipy.optimize import linear_sum_assignment
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.alignment_tasks import fixed_inputs,ART,RUN
from src.language_alignment import factor_input,fit
from src.study_io import rows,load,save,lines
from src.evidence import Evidence

def match(v,gold,pred):
    a=np.zeros((len(gold),len(pred)))
    for i,g in enumerate(gold):
        for j,p in enumerate(pred):
            if p.get('fragment')!=g['fragment'] or not p.get('quote'):continue
            text=v.fragments[g['fragment']]['text'];at=text.find(p['quote'])
            if at<0:continue
            b=at+len(p['quote']);lo=max(at,g['start']);hi=min(b,g['end'])
            if hi>lo:a[i,j]=2*(hi-lo)/(len(p['quote'])+g['end']-g['start'])
    pairs=linear_sum_assignment(-a)
    return {i:j for i,j in zip(*pairs) if a[i,j]>0}
def metrics(v,ev,pg,report):
    seen=ev.visible_fragments(pg)
    gold=[x for x in ev.alignment if x['fragment'] in seen]
    pred=report.get('mentions',[])
    aligned=match(v,gold,pred);cnt=Counter(matched=len(aligned),gold_mentions=len(gold),unregistered_mentions=len(pred)-len(aligned))
    for (i,g),(j,h) in combinations(enumerate(gold),2):
        if g['speaker']==h['speaker']:continue
        cnt['pairs']+=1
        truth=g['event']==h['event']
        if i not in aligned or j not in aligned:
            cnt['missed_pairs']+=1
            if truth:cnt['pair_fn']+=1
            continue
        same=pred[aligned[i]].get('cluster')==pred[aligned[j]].get('cluster')
        cnt['merge' if same and not truth else 'split' if not same and truth else 'pair_right']+=1
        cnt['pair_tp' if same and truth else 'pair_fp' if same else 'pair_fn' if truth else 'pair_tn']+=1
    days={g['event_time'] for g in gold}
    per=[]
    for day in sorted(days):
        valid=[f for f in ev.facts.values() if f['event_time']==day and f['predicate'] in ('present','absent','visited') and f['true'] and ev.sufficient(f['id'],seen)]
        role='unknown' if not valid else ('absent' if valid[0]['predicate']=='absent' else 'present')
        offered=[r for r in report.get('roles',[]) if r.get('day')==day and r.get('state') in ('present','absent')]
        ps={r['state'] for r in offered};got='unknown' if not ps else next(iter(ps)) if len(ps)==1 else 'conflict'
        cnt['date_slots']+=1;cnt['offered']+=int(bool(ps));cnt['role_correct']+=int(got==role)
        cnt['unknown_ok']+=int(role==got=='unknown')
        for st in ('present','absent'):
            if st in ps:cnt[st+('_tp' if role==st else '_fp')]+=1
            elif role==st:cnt[st+'_fn']+=1
        for st in ps:
            refs=set(x for r in offered if r['state']==st for x in r.get('evidence',[]) if isinstance(x,str))
            grounding=any(ev.sufficient(f['id'],seen,[{'fragment':i,'start':0,'end':len(ev.fragments[i]['text'])} for i in refs if i in seen]) for f in valid)
            if st!=role or not refs or not refs<=seen:grade='E'
            elif grounding:grade='C'
            else:grade='D'
            cnt[grade]+=1
        per.append({'date':day,'reference':role,'pred':got})
    extras=[r for r in report.get('roles',[]) if r.get('day') not in days and r.get('state') in ('present','absent')]
    cnt['extra_dates_review']+=len(extras)
    return dict(cnt),per
def run():
    idx=load(RUN/'index.json');raw=[];records={}
    for group,(v,pg) in fixed_inputs().items():
        ev=Evidence(v.path.parent);ms,_,t=factor_input(v,pg)
        sol=fit(v,pg,load(RUN/t/'answer.json') if t else {})
        save(ART/'local/alignment_solutions'/(group+'.json'),sol)
        for method in ['direct','reflect','integrate','pairwise','J1','RJ']:
            if method in ('direct','reflect','integrate'):report=load(RUN/idx[method+'-'+group]/'answer.json')
            else:
                cluster=sol.get('pair_clusters' if method=='pairwise' else 'joint_clusters',{})
                report={'mentions':[dict(m,cluster=cluster.get(m['mid'],m['mid'])) for m in sol['mentions']],
                        'roles':sol['people'].get(v.target,{}).get(method,[])}
            c,slots=metrics(v,ev,pg,report);raw.append({'group':group,'method':method,'metrics':c,'slots':slots,'output':report})
            records.setdefault(method,Counter()).update(c)
    lines(ART/'local/alignment_rows.jsonl',raw)
    final={}
    for k,c in records.items():
        f=lambda tp,fp,fn:2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None
        final[k]={**c,'pair_F1':f(c['pair_tp'],c['pair_fp'],c['pair_fn']),
                  'present_absent_macro_F1':sum(f(c[s+'_tp'],c[s+'_fp'],c[s+'_fn']) or 0 for s in ('present','absent'))/2,
                  'coverage':c['offered']/c['date_slots'],'U_known':c['C']-2*c['E']}
    save(ART/'pilot/alignment_comparison.json',final);return final
if __name__=='__main__':
    for k,c in run().items():print(k,[c.get(a,0) for a in ('matched','gold_mentions','pairs','merge','split','pair_F1','role_correct','offered','date_slots','C','E','D')])
