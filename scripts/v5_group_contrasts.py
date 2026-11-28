"""Expose individual paired differences and descriptive stratum-level intervals."""
from collections import defaultdict
import sys
import numpy as np
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load
from scripts.v5_score import REG,ev,summary_current
from scripts.v5_evaluation_tables import emit,interval

def export(split):
    if not summary_current(split):return
    rows=load(ev(split)/'summary.json')['metric_rows']
    by={(r['arm'],r['group']):r for r in rows}
    protocol=load(REG/'design.json')['inference']
    group_rows=[];stratum=defaultdict(list)
    metrics=('tp','correct_total','precision','recall','f1','cross_new','wrong_rate','unsupported_rate','full_output_precision')
    groups=sorted({r['group'] for r in rows})
    comparisons=[(a,'generic') for a in ('method','no_search','no_binding')]
    if split.endswith('_prefix'):
        comparisons=[('method'+str(n),'generic'+str(n)) for n in (4,6,8)]
    for arm,comparator in comparisons:
        for group in groups:
            if (arm,group) not in by or (comparator,group) not in by:continue
            candidate=by[arm,group];base=by[comparator,group]
            record=dict(arm=arm,comparator=comparator,group=group,distribution=candidate['distribution'])
            for key in metrics:
                effect=None if candidate[key] is None or base[key] is None else candidate[key]-base[key]
                record['delta_'+key]=effect
                if effect is not None:
                    stratum[arm,comparator,record['distribution'],key].append(effect)
                    if split.endswith('_prefix'):stratum[arm,comparator,'all',key].append(effect)
            group_rows.append(record)
    out=ROOT/'artifacts/paper/v5'/split;emit(out/'paired_groups.csv',group_rows)
    stratified=[]
    for (arm,comparator,dist,metric),effects in sorted(stratum.items()):
        delta,lo,hi=interval(np.random.default_rng(protocol['seed']),effects,protocol['bootstrap_draws'])
        stratified.append(dict(arm=arm,comparator=comparator,distribution=dist,metric=metric,
                               groups=len(effects),delta=delta,group_ci_low=lo,group_ci_high=hi))
    emit(out/'paired_strata.csv',stratified)

if __name__=='__main__':
    for split in sys.argv[1:]:export(split)
