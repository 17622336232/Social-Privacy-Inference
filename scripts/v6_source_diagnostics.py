"""Development-only comparison of submitted source paths and feasible evidence gains."""
import argparse
from collections import defaultdict
import csv
from itertools import combinations
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v5_corpus_audit import emit
from scripts.v5_source_study import Environment, oracle
from scripts.v5_trials import frontier
from scripts.v6_source_study import PAPER, STUDY
from src.study_io import digest, load
from src.v6_source_policy import ranked_actions


def opportunity():
    catalog_file=STUDY/'evaluation/catalog.json'
    if not catalog_file.exists():
        raise ValueError('seal the blinded fact catalog before measuring source opportunities')
    catalog=load(catalog_file)
    bounds=[]
    curve=[]
    comparisons=[]
    for g,ref in catalog.items():
        world=load(STUDY/'public'/(g+'.json'))
        gold=load(STUDY/'gold'/(g+'.json'))
        core=[f for f in ref.values() if f['core']]
        env=Environment(world,{'facts':core})
        authored={f['id'] for p in world['pages'].values() for f in p['fragments'] if f['author']==world['target']}
        entry={f['id'] for f in world['pages'][world['root']]['fragments']}
        source={f['id']:('authored' if any(set(s)<=authored for s in f['supports']) else
                        'entry' if any(set(s)<=authored|entry for s in f['supports']) else 'external') for f in core}
        for scope in ('all','authored','entry','external'):
            selected=[f for f in core if scope=='all' or source[f['id']]==scope]
            case=Environment(world,{'facts':selected})
            for cap in (2,4,6,8):
                lo,hi,cert=oracle(case,cap,timeout=3)
                bounds.append(dict(group=g,distribution=gold['distribution'],scope=scope,
                                   cap=cap,reachable=lo,upper=hi,exact=cert,available=len(selected)))
        for path in sorted((STUDY/'trajectories').glob('*/'+g+'.json')):
            trajectory=load(path)['page_ids']
            arm=path.parent.name
            if len(trajectory)!=len(set(trajectory)):
                raise ValueError('source trace revisits a page')
            for i in range(1,len(trajectory)+1):
                visited=trajectory[:i]
                found=env.covered(env.mask(visited))
                curve.append(dict(group=g,distribution=gold['distribution'],arm=arm,visits=i,
                                  opportunity=len(found),authored=sum(source[z]=='authored' for z in found),
                                  entry=sum(source[z]=='entry' for z in found),
                                  external=sum(source[z]=='external' for z in found)))
        for out in sorted((STUDY/'navigation/complete_menu').glob('*/visit_*.out.json')):
            packet=load(out.with_name(out.name.replace('.out.', '.in.')))
            answer=load(out)
            receipt=load(out.with_name(out.name.replace('.out.', '.receipt.')))
            if digest(answer)!=receipt['output_sha'] or digest(packet)!=receipt['input_sha']:
                raise ValueError('changed menu submission')
            assigned=next((c for c in packet['groups'] if c['group']==g),None)
            if not assigned:
                continue
            prefix=assigned['prior_path']+[assigned['opened_now']['id']]
            seen=env.mask(prefix)
            previous=env.covered(seen)
            remain=packet['remaining']
            forecast=next(r for r in answer['groups'] if r['group']==g)
            predictions=ranked_actions(assigned,forecast,remain)
            candidates=[]
            for row in predictions:
                destination=row['to']
                next_mask=seen|env.bit[destination]
                after=env.covered(next_mask)
                gain_now=len(after-previous)
                gain_later=0
                if remain>1:
                    gain_later=max((len(env.covered(next_mask|env.bit[edge['to']])-after)
                                    for edge in frontier(world,prefix+[destination])),default=0)
                upper_yield=max(gain_now,(gain_now+gain_later)/2)
                candidates.append((row['yield_per_page'],gain_now,upper_yield))
            stopped=int(predictions[0]['yield_per_page']<.08)
            chosen=0 if stopped else candidates[0][2]
            comparable=0
            preference=0.
            for a,b in combinations(candidates,2):
                if a[2]==b[2]:
                    continue
                comparable+=1
                prod=(a[0]-b[0])*(a[2]-b[2])
                preference+=1. if prod>0 else .5 if prod==0 else 0.
            maximum=max(a[2] for a in candidates)
            comparisons.append(dict(group=g,distribution=gold['distribution'],opened=len(prefix),
                                    available_actions=len(candidates),remaining=remain,stopped=stopped,
                                    best_hindsight_per_page=maximum,chosen_hindsight_per_page=chosen,
                                    regret=maximum-chosen,informative_pairs=comparable,
                                    concordance=preference/comparable if comparable else None))
    emit(PAPER/'source_reference_opportunity.csv',bounds)
    emit(PAPER/'source_dev_evidence_curve.csv',curve)
    emit(PAPER/'source_menu_forecast.csv',comparisons)
    return {'bounded_group_scopes':len(bounds),'observed_path_prefixes':len(curve),
            'audited_menu_submissions':len(comparisons)}


def paired():
    score=load(STUDY/'evaluation/summary.json')
    groups=sorted({r['group'] for r in score['metric_rows']})
    index={(r['group'],r['arm']):r for r in score['metric_rows']}
    with (PAPER/'source_dev_by_group.csv').open() as f:
        for r in csv.DictReader(f):
            result=index[(r['group'],r['arm'])]
            result.update({k:int(r[k]) for k in ('authored','entry','external','observed_visits')})
    strata={r['group']:r['distribution'] for r in score['metric_rows']}
    rows=[]
    for comparator in ('generic','autoprofiler'):
        for stratum, roster in [('all',groups)]+[(s,[g for g in groups if strata[g]==s])
                                                 for s in sorted(set(strata.values()))]:
            for metric in ('f1','precision','recall','cross_new','wrong_rate','unsupported_rate',
                           'correct_total','tp','acquired','authored','entry','external','observed_visits'):
                differences={}
                for g in roster:
                    a,b=(index[(g,arm)].get(metric) for arm in ('complete_menu',comparator))
                    if a is not None and b is not None:
                        differences[g]=a-b
                if not differences:
                    continue
                blocks=defaultdict(list)
                for i,g in enumerate(groups):
                    if g in differences:
                        blocks[i//2].append(differences[g])
                x=list(differences.values())
                rng=np.random.default_rng(616806)
                draws=rng.choice(x,(10000,len(x))).mean(axis=1)
                lo,hi=np.quantile(draws,(.025,.975))
                block_draw=rng.integers(0,len(blocks),size=(10000,len(blocks)))
                block_sums=np.array([sum(y) for y in blocks.values()])[block_draw].sum(axis=1)
                block_counts=np.array([len(y) for y in blocks.values()])[block_draw].sum(axis=1)
                blo,bhi=np.quantile(block_sums/block_counts,(.025,.975))
                rows.append(dict(arm='complete_menu',comparator=comparator,distribution=stratum,
                                 metric=metric,group_pairs=len(x),recorded_session_blocks=len(blocks),
                                 mean_difference=float(np.mean(x)),group_ci_low=float(lo),group_ci_high=float(hi),
                                 block_ci_low=float(blo),block_ci_high=float(bhi)))
    emit(PAPER/'source_dev_pairs.csv',rows)
    return {'paired_metrics':len(rows)}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--paired',action='store_true')
    args=p.parse_args()
    print(paired() if args.paired else opportunity())
