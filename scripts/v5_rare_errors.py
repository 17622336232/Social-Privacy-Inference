"""Exact sensitivity for rare errors, with independent groups and two-group batches."""
from collections import defaultdict
from pathlib import Path
import sys
from scipy.stats import beta
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.v5_score import ev,summary_current
from scripts.v5_navigation_evidence import table
from src.study_io import load
def interval(k,n):
    if n==0:return None,None
    return (0. if k==0 else float(beta.ppf(.025,k,n-k+1)),1. if k==n else float(beta.ppf(.975,k+1,n-k)))
def run(split):
    if not summary_current(split):raise ValueError('complete scores required')
    data=load(ev(split)/'summary.json')['metric_rows'];groups=sorted({r['group'] for r in data});out=[]
    block={g:i//2 for i,g in enumerate(groups)}
    for arm in sorted({r['arm'] for r in data}):
        rows=[r for r in data if r['arm']==arm]
        for kind in ('wrong_person','unsupported','contradicted'):
            for unit in ('group','session_block'):
                obs=defaultdict(list)
                for r in rows:obs[r['group'] if unit=='group' else block[r['group']]].append(r[kind])
                k=sum(any(v) for v in obs.values());n=len(obs);lo,hi=interval(k,n)
                out.append(dict(arm=arm,error=kind,unit=unit,units=n,units_with_any_error=k,risk=k/n,clopper_pearson_low=lo,clopper_pearson_high=hi,
                                assumptions='iid units for interval; synthetic strata and shared model family limit population interpretation'))
    table(ROOT/'artifacts/paper/v5'/split/'rare_error_units.csv',out)
if __name__=='__main__':
    for s in sys.argv[1:]:run(s)
