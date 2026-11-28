"""Macro by independent social group and paired group uncertainty for event questions."""
from collections import defaultdict
import csv
import sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import load
from scripts.v5_trials import BASE,REG
from scripts.v5_navigation_evidence import table
from scripts.v5_mechanism import PAIR,ROLE
def ratio(a,b):return a/b if b else None
def compute(rows,truth,kind):
    correct=sum(r['prediction']==r[truth] for r in rows)
    vocab=PAIR if kind=='pairs' else ROLE
    def freq(pr,gt):return sum((pr is None or r['prediction']==pr) and (gt is None or r[truth]==gt) for r in rows)
    fs={x:ratio(2*freq(x,x),freq(x,None)+freq(None,x)) for x in vocab}
    valid=[v for v in fs.values() if v is not None]
    return dict(n=len(rows),accuracy=ratio(correct,len(rows)),same_f1=fs.get('same'),role_macro_f1=np.mean(valid) if kind=='roles' and valid else None,
                false_merge_rate=ratio(freq('same','different'),freq(None,'different')) if kind=='pairs' else None,
                false_split_rate=ratio(freq('different','same'),freq(None,'same')) if kind=='pairs' else None,
                unresolved_recall=ratio(freq('unknown','unknown'),freq(None,'unknown')),
                wrong_presence=ratio(sum(r[truth]!='present' and r['prediction']=='present' for r in rows),len(rows)) if kind=='roles' else None)
def run(split):
    inp=BASE/split/'fixed_events/items.csv'
    with inp.open() as f:rs=list(csv.DictReader(f))
    blocks=defaultdict(list)
    for r in rs:blocks[r['group'],r['arm'],r['kind']].append(r)
    per=[]
    for (g,a,kind),group in sorted(blocks.items()):
        for label in ('generator','reference','agreement'):
            data=[r for r in group if label!='agreement' or r['truth']==r['reader_reference']]
            if data:per.append(dict(group=g,arm=a,kind=kind,reference=label,**compute(data,'reader_reference' if label=='reference' else 'truth',kind)))
    out=ROOT/'artifacts/paper/v5'/split;table(out/'mechanism_by_group.csv',per)
    plan=load(REG/'design.json')['inference'];rng=np.random.default_rng(plan['seed'])
    stats=[]
    for label in ('generator','reference','agreement'):
        for kind in ('pairs','roles'):
            cut=[v for v in per if v['reference']==label and v['kind']==kind]
            for key in ('accuracy','same_f1','role_macro_f1','false_merge_rate','false_split_rate','unresolved_recall','wrong_presence'):
                obs={(r['arm'],r['group']):r[key] for r in cut if r[key] is not None}
                for a in ('direct','local','structured'):
                    for c in (None,'direct'):
                        if c==a:continue
                        g=sorted({i for x,i in obs if x==a and (c is None or (c,i) in obs)})
                        if not g:continue
                        ds=np.array([obs[a,i]-(obs[c,i] if c else 0) for i in g],dtype=float)
                        rep=rng.choice(ds,(plan['bootstrap_draws'],len(ds))).mean(axis=1)
                        lo,hi=np.quantile(rep,[.025,.975]);stats.append(dict(reference=label,kind=kind,metric=key,arm=a,comparator=c or 'absolute',independent_groups=len(g),value=ds.mean(),ci_low=lo,ci_high=hi))
    table(out/'mechanism_group_intervals.csv',stats)
    return len(per),len(stats)
if __name__=='__main__':
    for split in sys.argv[1:]:print(split,run(split))
