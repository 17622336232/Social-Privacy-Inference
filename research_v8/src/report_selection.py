"""Recompute the frozen V8.2 selection rule; never edits or fits a predictor."""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
from collections import Counter
from evaluation_metrics import divide, match_relations, relation_metrics
from fit_relation_calibration import score_row
from report_development import aggregate_type_subset
from experiment_io import digest, write_new
from frozen_pipeline import check_freeze

ROOT=Path(__file__).resolve().parents[1]
WORLDS=[f'w{i:02d}' for i in range(5,9)]
ARMS=['direct','graph_prompt','source_graph','direct_refinement','graph_refinement','graph_synthesis']

def read(path):return json.loads(Path(path).read_text())

def raw_path(wid,arm):
    stage='v82_selection_first' if arm in ARMS[:3] else 'v82_selection_second'
    return ROOT/'experiments'/stage/f'{stage}_{wid}_{arm}'/'raw.json'

def pooled_counts(metrics):
    c={k:sum(m[k] for m in metrics) for k in ['tp','fp','fn','tn']}
    tp,fp,fn,tn=(c[k] for k in ['tp','fp','fn','tn'])
    return {**c,'precision':divide(tp,tp+fp),'recall':divide(tp,tp+fn),
            'f1':divide(2*tp,2*tp+fp+fn),'false_positive_rate':divide(fp,fp+tn),
            'specificity':divide(tn,fp+tn),'accuracy':divide(tp+tn,tp+fp+fn+tn)}

def build(include_profiles=True):
    freeze=ROOT/'experiments/v82_selection/freeze_receipt.json';check_freeze(freeze)
    byworld={};hashes={};summaries={}
    for wid in WORLDS:
        truth=read(ROOT/f'data/evaluation/{wid}.private_relations.json')
        refs=read(ROOT/f'annotations/v82_selection/{wid}/public_reference.json')
        outcomes={}
        for arm in ARMS:
            path=raw_path(wid,arm);pred=read(path);hashes[str(path)]=digest(path)
            raw=match_relations(pred,truth)
            fitpath=ROOT/f'experiments/development_final_calibration_v1/fits/{arm}__score_only.fit.json'
            fit=read(fitpath);assert set(fit['training_world_ids'])<= {'w01','w02','w03','w04'}
            rows=[{**p,'model_score':p['score'],'features':{}} for p in raw['pairs']]
            for row in rows:row['score']=score_row(row,fit)
            calibrated=relation_metrics(rows,fit['deployment_threshold'])
            assert (raw['relationship']['ap'] is None)==(calibrated['ap'] is None)
            outcomes[arm]={'raw':raw['relationship'],'development_calibrated':calibrated,
                          'types_conditional_on_true_acquaintance':raw['type'],
                          'preannotated_observable_types':aggregate_type_subset(pred,truth,refs),
                          'development_fit_sha256':digest(fitpath),'model_sessions':1 if arm in ARMS[:3] else 2}
        byworld[wid]={'relations':outcomes,'public_reference_atoms':len(refs['reference_atoms']),
                      'external_required_atoms':sum(x['external_evidence_status']=='external_required' for x in refs['reference_atoms'])}
    for arm in ARMS:
        rows=[byworld[w]['relations'][arm] for w in WORLDS]
        defined=[w for w in WORLDS if byworld[w]['relations'][arm]['raw']['ap'] is not None]
        undefined=[w for w in WORLDS if w not in defined]
        summaries[arm]={'macro_world_ap':sum(byworld[w]['relations'][arm]['raw']['ap'] for w in defined)/len(defined) if defined else None,
                        'ap_defined_world_ids':defined,'ap_undefined_world_ids':undefined,
                        'raw_0_5':pooled_counts([r['raw'] for r in rows]),
                        'development_calibrated':pooled_counts([r['development_calibrated'] for r in rows]),
                        'all_negative_worlds':{w:{'raw':byworld[w]['relations'][arm]['raw'],
                             'development_calibrated':byworld[w]['relations'][arm]['development_calibrated']} for w in undefined},
                        'model_sessions':rows[0]['model_sessions']}
    ranking=sorted(ARMS,key=lambda a:(-(summaries[a]['macro_world_ap'] if summaries[a]['macro_world_ap'] is not None else -1),
                    -(summaries[a]['development_calibrated']['f1'] or 0),summaries[a]['model_sessions'],a))
    result={'phase':'selection','world_ids':WORLDS,'independent_worlds':4,
            'freeze_sha256':digest(freeze),'prediction_hashes':hashes,'worlds':byworld,
            'relation_summary':summaries,'relation_ranking':ranking,'selected_relation_component':ranking[0],
            'scope':'Independent selection after development, not once-only confirmation. AP excludes only truth-defined undefined worlds; all other outcomes retain all four worlds.'}
    if not include_profiles:return result
    all_scores={w:read(ROOT/f'claim_audits/v82_selection/{w}/scores.json')['arms'] for w in WORLDS}
    declared=set()
    for arm in ['direct','graph_prompt']:
        for policy in ['native','supported_to_probable']:
            declared.add('first_'+arm+'__'+policy)
    for mode in ['strict_v1','semantic_overlap','family_prior']:
        for policy in ['native','supported_to_probable']:
            declared.add('first_source_'+mode+'__'+policy)
    for arm in ['direct_refinement','graph_refinement','graph_synthesis']:
        for policy in ['native','supported_to_probable']:
            declared.add(arm+'__'+policy)
    # Fail closed on missing/undeclared primary arms; never silently intersect
    # away a failed condition or admit a newly named matching-suffix candidate.
    observed_sets=[set(s) for s in all_scores.values()]
    for wid,scores in all_scores.items():
        observed_primary={a for a in scores if not a.startswith('ablation_')}
        if observed_primary!=declared:
            raise ValueError(f'{wid}: frozen profile roster mismatch; missing={sorted(declared-observed_primary)}, unexpected={sorted(observed_primary-declared)}')
    if any(s!=observed_sets[0] for s in observed_sets[1:]):
        raise ValueError('Diagnostic roster differs between worlds; report failure explicitly instead of dropping it.')
    common=observed_sets[0]
    profiles={}
    for arm in sorted(common):
        scores=[all_scores[w][arm] for w in WORLDS]
        total={k:sum(x[k] for x in scores) for k in ['C','E','reference_covered','reference_total','external_reference_covered','external_reference_total']}
        errors=Counter()
        for x in scores:errors.update(x['error_categories'])
        profiles[arm]={**total,'mean_utility':sum(x['utility'] for x in scores)/4,
            'grounded_precision':divide(total['C'],total['C']+total['E']),
            'reference_coverage':divide(total['reference_covered'],total['reference_total']),
            'external_reference_coverage':divide(total['external_reference_covered'],total['external_reference_total']),
            'error_categories':dict(errors),'per_world':{w:{k:all_scores[w][arm][k] for k in ['C','E','utility','reference_covered','external_reference_covered']} for w in WORLDS}}
    baseline='first_direct__supported_to_probable';base=profiles[baseline]
    candidates=sorted(a for a in declared if a.endswith('__supported_to_probable'))
    def sessions(a):return 1 if a.startswith('first_') else 2
    def eligible(a):
        x=profiles[a]
        return x['grounded_precision'] is not None and x['grounded_precision']>=base['grounded_precision'] and x['reference_coverage']>=base['reference_coverage']
    eligible_arms=[a for a in candidates if eligible(a)]
    profile_ranking=sorted(eligible_arms,key=lambda a:(-profiles[a]['mean_utility'],profiles[a]['E'],sessions(a),a))
    structured=[a for a in eligible_arms if a.startswith('first_source_') or a.startswith('graph_synthesis')]
    comparisons=[]
    for a in structured:
        comparisons.append({'arm':a,'utility_minus_direct_one_session':profiles[a]['mean_utility']-base['mean_utility'],
                            'utility_minus_direct_two_session':profiles[a]['mean_utility']-profiles['direct_refinement__supported_to_probable']['mean_utility'],
                            'utility_minus_strong_two_session':profiles[a]['mean_utility']-profiles['graph_refinement__supported_to_probable']['mean_utility']})
    result.update(profile_summary=profiles,profile_baseline=baseline,eligible_profile_candidates=eligible_arms,
                  eligible_structured_profile_candidates=structured,profile_ranking=profile_ranking,
                  selected_profile_component=profile_ranking[0],structured_profile_comparisons=comparisons,
                  profile_scope='Anonymous model public-support audit, not latent biography or human accuracy. Separate open-claim and frozen-reference denominators.',
                  compute_composition_warning='Independent best relation and profile components may require the union of their distinct model sessions. Never call a three-session hybrid a two-session method.')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--relations-only',action='store_true');a=p.parse_args()
    report=build(not a.relations_only);write_new(a.output,report)
    print(json.dumps({k:v for k,v in report.items() if k in ['phase','selected_relation_component','relation_ranking','selected_profile_component','eligible_structured_profile_candidates','structured_profile_comparisons']},ensure_ascii=False))
