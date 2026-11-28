"""How much audited short-horizon return is indistinguishable in the actual feature representation?"""
from collections import defaultdict
from pathlib import Path
from statistics import mean
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load,save
from scripts.v5_source_study import BASE,OUT,csv_out

def calculate():
    examples=load(BASE/'training/source_examples.json')
    by=defaultdict(list)
    for p in examples:
        buckets=defaultdict(list)
        for o in p['options']:buckets[tuple(o['features'])].append(o['return_label'])
        oracle=max(max(s) for s in buckets.values())
        expected=max(mean(s) for s in buckets.values())
        tied=any(len(set(s))>1 for s in buckets.values())
        by[p['group']].append((len(p['prefix']),float(oracle),expected,tied,len({x for s in buckets.values() for x in s})>1))
    results=[]
    for group,ls in sorted(by.items()):
        results.append(dict(group=group,prefixes=len(ls),informative=sum(r[4] for r in ls),different_returns_same_features=sum(r[3] for r in ls),
             feature_tie_oracle_gap=sum(r[1]>r[2]+1e-12 for r in ls),perfect_action=mean(r[1] for r in ls),
             best_expected_equivariant=mean(r[2] for r in ls)))
    csv_out('observable_feature_ties',results)
    out=dict(groups=len(by),prefixes=len(examples),informative=sum(r['informative'] for r in results),mixed_feature_tie_prefixes=sum(r['different_returns_same_features'] for r in results),
        irreducible_top_action_gap_for_this_feature_map=sum(r['feature_tie_oracle_gap'] for r in results),
        group_mean_oracle=mean(r['perfect_action'] for r in results),group_mean_feature_oracle=mean(r['best_expected_equivariant'] for r in results),
        interpretation='Oracle best feature-vector bucket with uniform tie breaking versus best legal action at that prefix. Uses actual train-family forced short continuations, not open-report F1. This diagnoses representation insufficiency; richer prose may remain informative.')
    save(OUT/'observable_feature_ties.json',out);return out
if __name__=='__main__':print(calculate())
