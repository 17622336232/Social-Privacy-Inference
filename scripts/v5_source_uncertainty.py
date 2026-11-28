"""Paired source increments from complete audited proof sets and common direct reader."""
import csv
from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import load
from scripts.v5_trials import REG
from scripts.v5_navigation_evidence import table
def run(split):
    b=ROOT/'artifacts/paper/v5'/split
    with (b/'audited_sources.csv').open() as f:source=list(csv.DictReader(f))
    plan=load(REG/'design.json')['inference'];rng=np.random.default_rng(plan['seed'])
    raw=[]
    for r in source:
        for x,y in [('core_plus_immediate','core_self'),('core_full','core_plus_immediate'),('core_full','core_self')]:
            raw.append((r['group'],r['distribution'],'audited_witness',x,y,int(r[x])-int(r[y])))
    gs=b/'group_scores.csv'
    if gs.exists():
        with gs.open() as f:rows=list(csv.DictReader(f))
        idx={(r['group'],r['arm']):r for r in rows}
        for r in source:
            g=r['group']
            for x,y in [('immediate','self'),('full','immediate'),('full','self')]:
                if (g,x) in idx and (g,y) in idx:
                    for metric in ('tp','correct_total','f1'):
                        raw.append((g,r['distribution'],'direct_reader_'+metric,x,y,float(idx[g,x][metric])-float(idx[g,y][metric])))
    out=[]
    for scope,x,y in sorted({(r[2],r[3],r[4]) for r in raw}):
        for dist in ['all']+sorted({q[1] for q in raw}):
            z=sorted([r for r in raw if r[2:5]==(scope,x,y) and (dist=='all' or dist==r[1])]);vv=np.array([r[5] for r in z])
            if not len(vv):continue
            boot=rng.choice(vv,(plan['bootstrap_draws'],len(vv))).mean(axis=1)
            lo,hi=np.quantile(boot,[.025,.975])
            out.append(dict(stratum=dist,measure=scope,larger_source=x,smaller_source=y,groups=len(vv),total_difference=float(vv.sum()),mean_difference=float(vv.mean()),
                ci95_low=float(lo),ci95_high=float(hi),groups_with_gain=int(np.sum(vv>0)),groups_with_loss=int(np.sum(vv<0)),draws=plan['bootstrap_draws']))
    table(b/'paired_source_increments.csv',out);return out
if __name__=='__main__':
    for split in sys.argv[1:]:
        for x in run(split):
            if x['stratum']=='all' and x['measure']=='audited_witness':print(split,x['larger_source'],x['smaller_source'],round(x['mean_difference'],3),round(x['ci95_low'],3),round(x['ci95_high'],3))
