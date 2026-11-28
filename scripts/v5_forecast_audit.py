"""Outcome-side calibration of sealed lookahead forecasts in a synthetic page environment."""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import mean
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v5_trials import BASE, trial_config
from scripts.v5_source_study import Environment
from scripts.v5_lookahead import resolve, score
from scripts.v5_score import catalog_ready, ev
from scripts.v5_trial_costs import write_csv
from src.study_io import load


def audit(split):
    if load(trial_config(split)).get('search_variant')!='lookahead' or not catalog_ready(split):
        raise ValueError('requires a registered lookahead condition and an independently sealed factual reference')
    b=BASE/split
    catalog=load(ev(split)/'catalog.json')
    rows=[];steps=[]
    for out in sorted((b/'trials/method').glob('batch_*/visit_*.out.json')):
        packet=load(out.with_name(out.name.replace('.out.','.in.')))
        reply=load(out);cases={c['group']:c for c in packet['groups']}
        decisions={a['group']:a for a in resolve(packet,reply)}
        for evaluation in reply['evaluations']:
            group=evaluation['group'];case=cases[group];world=load(b/'public'/(group+'.json'))
            environment=Environment(world,{'facts':[f for f in catalog[group].values() if f['core']]})
            path=case['prior_path']+[case['opened_now']['id']]
            mask=environment.mask(path);old=environment.covered(mask);remaining=packet['remaining_opens']
            outcomes={}
            for edge in case['frontier']:
                to=edge['to'];next_mask=mask|environment.bit[to]
                first=environment.covered(next_mask)
                later=[environment.covered(next_mask|environment.bit[e['to']]) for e in environment.frontier(path+[to])] if remaining>=2 else []
                gain_now=len(first-old)
                possible=max([len(c-first) for c in later],default=0)
                outcomes[to]=(gain_now,possible,max(gain_now,(gain_now+possible)/2))
            offered=evaluation['options'];decision=decisions[group]['to']
            chosen=outcomes[decision] if decision is not None else (0,0,0)
            best=max(x[2] for x in outcomes.values())
            for o in offered:
                first,later,utility=outcomes[o['to']]
                rows.append(dict(group=group,opened=len(path),remaining=remaining,destination=o['to'],
                     selected=int(o['to']==decision),predicted_facts_now=o['facts_now'],observed_core_now=first,
                     prediction_error_now=o['facts_now']-first,abs_error_now=abs(o['facts_now']-first),
                     estimated_follow_probability=o['follow_probability'],conditional_follow_prediction=o['facts_if_follow'],
                     possible_additional_next_page=later,predicted_action_value=score(o,remaining),
                     hindsight_best_core_per_open=utility))
            predictions=[float(o['facts_now']) for o in offered]
            truths=[outcomes[o['to']][0] for o in offered]
            inversions=concordant=ties=0
            for i,p in enumerate(predictions):
                for j in range(i):
                    if truths[i]==truths[j]:continue
                    sign=(p-predictions[j])*(truths[i]-truths[j])
                    if sign>0:concordant+=1
                    elif sign<0:inversions+=1
                    else:ties+=1
            steps.append(dict(group=group,opened=len(path),remaining=remaining,legal_count=len(outcomes),offered=len(offered),
                    stop=int(decision is None),chosen_core_gain_now=chosen[0],offered_best_now=max(truths),
                    all_menu_best_now=max(x[0] for x in outcomes.values()),chosen_best_core_per_open=chosen[2],
                    offered_best_core_per_open=max(outcomes[o['to']][2] for o in offered),
                    all_menu_best_core_per_open=best,within_offered_concordant=concordant,
                    within_offered_discordant=inversions,within_offered_prediction_ties=ties))
    summary=[]
    for group in sorted({r['group'] for r in rows}):
        by_group=[r for r in rows if r['group']==group]
        visited=[s for s in steps if s['group']==group]
        c=sum(s['within_offered_concordant'] for s in visited)
        d=sum(s['within_offered_discordant'] for s in visited);t=sum(s['within_offered_prediction_ties'] for s in visited)
        summary.append(dict(group=group,steps=len(visited),options=len(by_group),immediate_mae=mean(r['abs_error_now'] for r in by_group),
                   mean_immediate_bias=mean(r['prediction_error_now'] for r in by_group),distinct_ground_truth_pairs=c+d+t,
                   pair_accuracy_with_half_credit_ties=(c+.5*t)/(c+d+t) if c+d+t else None,
                   mean_offer_gap=mean(s['all_menu_best_core_per_open']-s['offered_best_core_per_open'] for s in visited),
                   mean_choice_gap=mean(s['offered_best_core_per_open']-s['chosen_best_core_per_open'] for s in visited),
                   stopped=sum(s['stop'] for s in visited)))
    target=ROOT/'artifacts/paper/v5'/split
    write_csv(target/'forecast_options.csv',rows);write_csv(target/'forecast_steps.csv',steps);write_csv(target/'forecast_groups.csv',summary)
    return {'groups':len(summary),'steps':len(steps),'options':len(rows)}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('split')
    print(audit(p.parse_args().split))
