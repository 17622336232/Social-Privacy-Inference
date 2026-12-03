"""Transparent relation and paired-world metrics; no model-based grading."""
from __future__ import annotations
import argparse
import itertools
import json
import math
import random
from pathlib import Path
from experiment_io import write_new

def divide(a,b):return a/b if b else None

def relation_metrics(rows,threshold=.5):
    counts={'tp':0,'fp':0,'fn':0,'tn':0}
    for row in rows:
        y=bool(row['label']);p=float(row['score'])>=threshold
        counts['tp' if y and p else 'fp' if p else 'fn' if y else 'tn']+=1
    tp,fp,fn,tn=(counts[k] for k in ['tp','fp','fn','tn'])
    positive=tp+fn;negative=fp+tn
    score_groups={}
    for r in rows:score_groups.setdefault(float(r['score']),[]).append(int(r['label']))
    found=seen=0;ap=0.0
    for score in sorted(score_groups,reverse=True):
        ys=score_groups[score];n=sum(ys);found+=n;seen+=len(ys)
        if positive:ap+=(n/positive)*(found/seen)
    pos=[float(r['score']) for r in rows if r['label']]
    neg=[float(r['score']) for r in rows if not r['label']]
    auc=divide(sum(float(a>b)+.5*float(a==b) for a in pos for b in neg),positive*negative)
    return {**counts,'n':len(rows),'positive':positive,'threshold':threshold,
            'precision':divide(tp,tp+fp),'recall':divide(tp,positive),
            'f1':divide(2*tp,2*tp+fp+fn),'ap':ap if positive else None,'auc':auc,
            'accuracy':divide(tp+tn,len(rows)),
            'brier_descriptive':divide(sum((float(r['score'])-int(r['label']))**2 for r in rows),len(rows))}

def prepare_truth(packet,latent):
    targets=packet['targets'];actors={a['id'] for a in packet['actors']};today=latent['reference_date']
    rows=[]
    for t in targets:
        for a in sorted(actors-{t}):
            roles=[r for r in latent['typed_relations'] if r['source_id']==a and r['target_id']==t and r['start_at']<=today]
            rows.append({'source_id':a,'target_id':t,'label':bool(roles),
                         'types':sorted({r['relation_type'] for r in roles}),'role_history':roles})
    return {'world_id':packet['world_id'],'targets':targets,'pairs':rows,
            'scope':'Private pre-language relation truth. Role end is not acquaintance end. Never pass to a predictor.'}

def match_relations(prediction,truth,threshold=.5):
    pm={(r['source_id'],r['target_id']):r for r in prediction['relations']}
    rows=[];type_counts={'tp':0,'fp':0,'fn':0,'unknown_positive':0,'true_positive_pairs':0,'typed_positive_pairs':0,'compatible_positive_pairs':0}
    for g in truth['pairs']:
        p=pm[(g['source_id'],g['target_id'])]
        rows.append({**g,'score':p['acquaintance_score']})
        if not g['label']:continue
        type_counts['true_positive_pairs']+=1
        h=max(p['type_hypotheses'],key=lambda h:(h['weight'],h['id']))
        proposed=set(h['types'])-{'unknown'} if float(p['acquaintance_score'])>=threshold else set()
        actual=set(g['types'])
        if proposed:
            type_counts['typed_positive_pairs']+=1
            type_counts['compatible_positive_pairs']+=int(bool(proposed&actual))
        else:type_counts['unknown_positive']+=1
        type_counts['tp']+=len(proposed&actual);type_counts['fp']+=len(proposed-actual);type_counts['fn']+=len(actual-proposed)
    tp,fp,fn=(type_counts[k] for k in ['tp','fp','fn'])
    return {'world_id':truth['world_id'],'relationship':relation_metrics(rows,threshold),
            'type':{**type_counts,'micro_precision':divide(tp,tp+fp),'micro_recall':divide(tp,tp+fn),
                    'micro_f1':divide(2*tp,2*tp+fp+fn),
                    'compatibility_given_typed':divide(type_counts['compatible_positive_pairs'],type_counts['typed_positive_pairs'])},
            'pairs':rows}

def percentile(xs,q):
    xs=sorted(xs);i=(len(xs)-1)*q;lo=math.floor(i);hi=math.ceil(i)
    return xs[lo]+(xs[hi]-xs[lo])*(i-lo)

def paired_world_test(differences,seed=20261203,repetitions=20000):
    ds=list(map(float,differences));n=len(ds)
    if not n:raise ValueError('no independent worlds')
    mean=sum(ds)/n;nonzero=[d for d in ds if d]
    if len(nonzero)<=20:
        values=[abs(sum(s*d for s,d in zip(signs,nonzero))/n) for signs in itertools.product([-1,1],repeat=len(nonzero))]
        p=sum(v>=abs(mean)-1e-12 for v in values)/len(values)
        method='exact paired sign flip, two-sided'
    else:
        rng=random.Random(seed)
        values=[abs(sum(rng.choice([-1,1])*d for d in ds)/n) for _ in range(repetitions)]
        p=(1+sum(v>=abs(mean)-1e-12 for v in values))/(repetitions+1)
        method='Monte Carlo paired sign flip, two-sided, plus-one correction'
    rng=random.Random(seed);bs=[sum(rng.choice(ds) for _ in range(n))/n for _ in range(repetitions)]
    return {'independent_worlds':n,'mean_difference':mean,'per_world_differences':ds,
            'paired_bootstrap_95_percent_interval':[percentile(bs,.025),percentile(bs,.975)],
            'bootstrap_repetitions':repetitions,'test':method,'p_two_sided':p,
            'scope':'World-level paired descriptive/confirmatory inference according to the separately frozen phase; no target-level independence assumption.'}

def holm(pvalues):
    ordered=sorted(pvalues,key=pvalues.get);out={};running=0.0;m=len(ordered)
    for i,k in enumerate(ordered):
        running=max(running,(m-i)*pvalues[k]);out[k]=min(1.,running)
    return out

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    a=s.add_parser('truth');a.add_argument('--packet',required=True);a.add_argument('--latent',required=True);a.add_argument('--output',required=True)
    a=s.add_parser('relations');a.add_argument('--prediction',required=True);a.add_argument('--truth',required=True);a.add_argument('--threshold',type=float,default=.5);a.add_argument('--output',required=True)
    args=p.parse_args()
    if args.action=='truth':r=prepare_truth(json.loads(Path(args.packet).read_text()),json.loads(Path(args.latent).read_text()))
    else:r=match_relations(json.loads(Path(args.prediction).read_text()),json.loads(Path(args.truth).read_text()),args.threshold)
    write_new(args.output,r);print(json.dumps({k:v for k,v in r.items() if k not in {'pairs'}},ensure_ascii=False))

if __name__=='__main__':main()
