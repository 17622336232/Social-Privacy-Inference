"""Exact expected acquisition under uniform legal choices, separate from native model reports."""
from collections import defaultdict
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.v4_mechanisms import BASE,OUT,ids,known,legal,table
from src.study_io import load

def curves(split):
    b=BASE/split;catalog=load(b/'evaluation/catalog.json');out=[];observed=[]
    for group,reference in sorted(catalog.items()):
        w=load(b/'public'/f'{group}.json');gold=load(b/'gold'/f'{group}.json')
        facts=[v for v in reference.values() if v['core']]
        own={f['id'] for f in facts if f['self_only']}
        layer={frozenset([w['root']]):1.0}
        trajectories={p.parent.name:load(p)['page_ids'] for p in (b/'trajectories').glob('*/'+group+'.json')}
        for budget in range(1,len(w['pages'])+1):
            utility={s:len(known(facts,ids(w,s))-own) for s in layer}
            p_total=sum(layer.values())
            if abs(p_total-1)>1e-8:raise ValueError('lost legal trajectory probability')
            out.append(dict(group=group,stratum=gold['distribution'],pages=budget,reachable_sets=len(layer),
                uniform_expected_external=sum(p*utility[s] for s,p in layer.items()),oracle_external=max(utility.values()),
                worst_external=min(utility.values())))
            for arm,path in trajectories.items():
                if budget<=len(path):observed.append(dict(group=group,stratum=gold['distribution'],arm=arm,pages=budget,
                    external_acquired=utility[frozenset(path[:budget])]))
            nextlayer=defaultdict(float)
            for s,prob in layer.items():
                choices=legal(w,s)
                for a in choices:nextlayer[s|{a}]+=prob/len(choices)
            layer=nextlayer
    table(OUT/split/'legal_budget_sensitivity.csv',out);table(OUT/split/'observed_prefix_acquisition.csv',observed)
if __name__=='__main__':curves(sys.argv[1])
