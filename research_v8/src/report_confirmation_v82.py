"""Once-only acquaintance confirmation; no tuning or profile-superiority scoring."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from evaluation_metrics import match_relations, relation_metrics, paired_world_test, holm, divide
from fit_relation_calibration import score_row
from report_development import aggregate_type_subset
from frozen_pipeline import check_freeze
from experiment_io import digest, write_new

ROOT = Path(__file__).resolve().parents[1]
WORLDS = [f'w{i:02d}' for i in range(9, 25)]
ARMS = ['direct', 'graph_prompt', 'source_graph']


def read(p):
    return json.loads(Path(p).read_text())


def pooled(rows):
    c = {k: sum(r[k] for r in rows) for k in ['tp', 'fp', 'fn', 'tn']}
    tp, fp, fn, tn = (c[k] for k in ['tp', 'fp', 'fn', 'tn'])
    return {**c, 'precision': divide(tp, tp+fp), 'recall': divide(tp, tp+fn),
            'f1': divide(2*tp, 2*tp+fp+fn), 'false_positive_rate': divide(fp, fp+tn),
            'specificity': divide(tn, fp+tn), 'accuracy': divide(tp+tn, tp+fp+fn+tn)}


def aggregate(worlds, ids):
    out = {}
    for arm in ARMS:
        valid = [w for w in ids if worlds[w][arm]['raw']['ap'] is not None]
        out[arm] = {'worlds': len(ids), 'ap_defined_world_ids': valid,
                    'ap_undefined_world_ids': [w for w in ids if w not in valid],
                    'macro_world_ap': sum(worlds[w][arm]['raw']['ap'] for w in valid)/len(valid) if valid else None,
                    'raw_0_5': pooled([worlds[w][arm]['raw'] for w in ids]),
                    'development_calibrated': pooled([worlds[w][arm]['calibrated'] for w in ids])}
    return out


def contrasts_with_family(worlds, summary):
    contrasts = {}
    for control in ['direct', 'graph_prompt']:
        ids = summary['source_graph']['ap_defined_world_ids']
        assert ids == summary[control]['ap_defined_world_ids']
        differences = [worlds[w]['source_graph']['raw']['ap']-worlds[w][control]['raw']['ap'] for w in ids]
        if ids:
            contrasts[control] = {'status': 'estimable', 'paired_world_ids': ids, **paired_world_test(differences)}
        else:
            contrasts[control] = {'status': 'unestimable_no_positive_worlds', 'paired_world_ids': [],
                'independent_worlds': 0, 'mean_difference': None, 'per_world_differences': [],
                'paired_bootstrap_95_percent_interval': None, 'p_two_sided': None,
                'scope': 'All worlds and their threshold/false-positive outcomes remain; no artificial AP or measured p-value is assigned.'}
    pvalues = {k: v['p_two_sided'] if v['p_two_sided'] is not None else 1.0 for k, v in contrasts.items()}
    pvalues.update(profile_direct_not_executed=1.0, profile_strong_not_executed=1.0)
    corrected = holm(pvalues)
    for k, v in contrasts.items():
        v['holm_adjusted_p_family_4'] = corrected[k] if v['p_two_sided'] is not None else None
        v['positive_superiority_at_0_05'] = v['p_two_sided'] is not None and v['mean_difference'] > 0 and corrected[k] < .05
    return contrasts


def build():
    outer = ROOT / 'experiments/v82_confirmation/freeze_receipt.json'
    check_freeze(outer); check_freeze(ROOT / 'experiments/v82_selection/freeze_receipt.json')
    worlds, execution = {}, []
    for wid in WORLDS:
        truth = read(ROOT / f'data/evaluation/{wid}.private_relations.json')
        refs = read(ROOT / f'annotations/v82_confirmation/{wid}/public_reference.json')
        expected = {(r['source_id'], r['target_id']) for r in truth['pairs']}
        worlds[wid] = {}
        for arm in ARMS:
            run = ROOT / f'experiments/v82_confirmation_first/v82_confirmation_first_{wid}_{arm}'
            pred = read(run / 'raw.json'); finish = read(run / 'finish.json'); start = read(run / 'start.json')
            assert pred['world_id'] == wid
            assert digest(run / 'raw.json') == finish['raw_sha256'], 'Raw output changed after sealing'
            assert digest(start['input_path']) == start['input_sha256'] == finish['input_sha256']
            assert start['configured_model'] == 'gpt-6.1-sol' and start['configured_reasoning'] == 'low'
            expected_world = read(ROOT / f'data/public_packets/{wid}.json')
            expected_world['task_scope'] = 'relations_and_profile'  # Exact frozen preparer annotation; no source changes.
            assert read(start['input_path'])['world'] == expected_world
            # A missing acquaintance response is a failed/incomplete experiment,
            # never a world to silently discard or a fabricated zero-score output.
            relations = pred['relations']
            assert len(relations) == len(expected)
            assert {(p['source_id'], p['target_id']) for p in relations} == expected
            assert all(type(p['acquaintance_score']) in (int, float) and 0 <= p['acquaintance_score'] <= 1 for p in relations)
            result = match_relations(pred, truth)
            fitpath = ROOT / f'experiments/development_final_calibration_v1/fits/{arm}__score_only.fit.json'
            fit = read(fitpath); assert set(fit['training_world_ids']) <= {'w01','w02','w03','w04'}
            calrows = [{**p, 'model_score': p['score'], 'features': {}} for p in result['pairs']]
            for row in calrows: row['score'] = score_row(row, fit)
            worlds[wid][arm] = {'raw': result['relationship'],
                'calibrated': relation_metrics(calrows, fit['deployment_threshold']),
                'type_conditional_on_true_acquaintance': result['type'],
                'preannotated_observable_types': aggregate_type_subset(pred, truth, refs),
                'raw_sha256': digest(run / 'raw.json'), 'fit_sha256': digest(fitpath),
                'whole_output_validation_status': finish['status'], 'whole_output_validation_errors': finish.get('errors', [])}
            execution.append({'world_id': wid, 'arm': arm, 'input_bytes': start['input_bytes'],
                'output_bytes': finish.get('raw_bytes', (run/'raw.json').stat().st_size),
                'input_sha256': start['input_sha256'], 'raw_sha256': finish['raw_sha256'],
                'whole_output_validation_status': finish['status'], 'whole_output_validation_errors': finish.get('errors', []), 'model_sessions': 1})
    pooled_result = aggregate(worlds, WORLDS)
    contrasts = contrasts_with_family(worlds, pooled_result)
    return {'phase': 'once_only_narrowed_confirmation', 'world_ids': WORLDS,
            'independent_worlds': 16, 'target_candidate_pairs': 480, 'model_sessions': len(execution),
            'selected_component': 'source_graph', 'freeze_sha256': digest(outer),
            'relation_summary': pooled_result,
            'strata': {'in_distribution_w09_w16': aggregate(worlds, WORLDS[:8]),
                       'exposure_shift_w17_w24': aggregate(worlds, WORLDS[8:])},
            'primary_contrasts': contrasts, 'worlds': worlds, 'execution': execution,
            'multiplicity': {'family_size': 4, 'actual_tests': 2,
                'unexecuted_profile_tests': 'p=1 mathematical placeholders for conservative family retention, not measured p-values'},
            'profile_confirmation': 'not advanced; no structured candidate qualified selection',
            'scope': ['Complete prespecified synthetic worlds retained.',
                      'Only acquaintance AP is confirmatory; fine type and threshold outcomes are secondary.',
                      'No cold-start acquisition, speed, real-platform transfer, family-prior or profile-superiority conclusion follows.',
                      'Configured fresh model sessions, not provider token/billing/isolated-latency receipts.']}


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--output', required=True); a = p.parse_args()
    result = build(); write_new(a.output, result)
    print(json.dumps({'phase': result['phase'], 'primary_contrasts': result['primary_contrasts']}, ensure_ascii=False))
