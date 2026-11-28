"""Registered two-evaluation sensitivity for the separate primary F1 differences."""
import sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v5_score import REG, ev, summary_current
from scripts.v5_evaluation_tables import emit
from src.study_io import load

def export():
    splits=('test','test2')
    if not all(summary_current(s) for s in splits):
        return []
    plan=load(REG/'design.json')['inference'];out=[]
    for split in splits:
        readings=load(ev(split)/'summary.json')['metric_rows']
        by={(r['group'],r['arm']):r for r in readings};groups=sorted({r['group'] for r in readings})
        dif=[by[g,'method']['f1']-by[g,'generic']['f1'] for g in groups]
        rng=np.random.default_rng(plan['seed'])
        draws=rng.choice(dif,(plan['bootstrap_draws'],len(dif))).mean(axis=1)
        lo,hi=np.quantile(draws,[.0125,.9875])
        out.append(dict(split=split,contrast='method minus generic',metric='group_mean_F1',groups=len(dif),
                        delta=float(np.mean(dif)),ci_97_5_low=float(lo),ci_97_5_high=float(hi),bootstrap_draws=plan['bootstrap_draws']))
    emit(ROOT/'artifacts/paper/v5/two_test_sensitivity.csv',out)
    return out
if __name__=='__main__':print(export())
