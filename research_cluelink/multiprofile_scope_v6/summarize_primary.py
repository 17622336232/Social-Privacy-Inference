"""Export safe aggregates and prereview strata from complete frozen V6 outputs.

This is a read-only analysis, not a new model experiment or semantic regrading.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
try:
    from . import runtime as rt
    from .analyze_registered_supplements import load_base, row, public_cost
except ImportError:
    import runtime as rt
    from analyze_registered_supplements import load_base, row, public_cost


def safe_report(report):
    result = {k: v for k, v in report.items() if k not in {'inputs_sha256', 'cost_observations', 'arms', 'paired'}}
    for key in ('arms', 'paired'):
        result[key] = {arm: {k: v for k, v in metrics.items() if k != 'by_target'} for arm, metrics in report[key].items()}
    result['cost_observations'] = [public_cost(c) for c in report['cost_observations']]
    return result


def analyze(manifest_path, primary_report):
    protocol, batches = load_base(manifest_path)
    reports, questions, truth = {arm: {} for arm in rt.FINAL}, {}, {}
    batch_ids, activation, hashes = {}, [], {}
    for batch_id, b in batches.items():
        questions.update(b['questions']); truth.update(b['answers'])
        batch_ids[batch_id] = list(b['questions'])
        for arm, stage in rt.FINAL.items():
            directory = b['readers'] / stage
            job, output, receipt, manifest = rt.verify_actual_output(directory)
            predictions = rt.validate_predictions(job, output)
            for qid, pred in predictions.items():
                reports[arm][qid] = row(pred, b['answers'][qid])
            hashes[str(directory / 'output.json')] = rt.file_hash(directory / 'output.json')
        first = rt.read(b['readers'] / 'cluelink_stage1/output.json')['candidates']
        activation.append({'batch_id': batch_id, 'candidates': len(first),
            'kinds': dict(Counter(c['kind'] for c in first)),
            'premise_edges': sum(len(c['composition']['premise_ids']) for c in first),
            'with_any_premise': sum(bool(c['composition']['premise_ids']) for c in first),
            'query_scopes': dict(Counter(c['composition']['query_scope'] for c in first)),
            'temporal_rules': dict(Counter(c['composition']['temporal_rule'] for c in first)),
            'time_status': dict(Counter(c['time']['status'] for c in first))})
    result = safe_report(rt.read(primary_report))
    rt.require(result['questions'] == len(questions) == 192, 'Primary coverage mismatch')
    for arm in reports:
        actual = rt.metrics(list(reports[arm].values()))
        rt.require(all(result['arms'][arm][k] == v for k, v in actual.items()), 'Independent aggregate reconstruction differs')
    result['prereview_support_strata'] = {}
    for grade in ('strong', 'moderate', 'weak', 'insufficient'):
        qids = [q for q in questions if truth[q]['support_grade'] == grade]
        result['prereview_support_strata'][grade] = {'questions': len(qids),
            'arms': {a: rt.metrics([rows[q] for q in qids]) for a, rows in reports.items()},
            'cluelink_vs_neutral': rt.pair(reports['cluelink'], reports['neutral_direct'], qids)}
    result['by_environment'] = {b: {'questions': len(qids),
        'arms': {a: rt.metrics([rows[q] for q in qids]) for a, rows in reports.items()},
        'cluelink_vs_neutral': rt.pair(reports['cluelink'], reports['neutral_direct'], qids)} for b, qids in batch_ids.items()}
    recovery = [q for q in questions if not reports['neutral_direct'][q]['answered'] and
                any(reports[a][q]['correct'] for a in reports if a != 'neutral_direct')]
    result['empirically_recovered_neutral_null_support'] = dict(Counter(truth[q]['support_grade'] for q in recovery))
    result['candidate_mechanism_activation'] = activation
    result['scientific_interpretation'] = {
        'prereview_not_upgraded_by_correct_predictions': True,
        'strict_gate_is_not_evidence_of_all_recoveries_being_supported': True,
        'supported_recovery_requires_separate_semantics': 'Frozen accepted-answer strings may differ between semantically equivalent responses. Post-outcome blinded semantic diagnosis is separate, applies to all arms, and cannot change the frozen gate.',
        'inferential_unit': 'Two shared worlds, sixteen targets; 192 questions are dependent. Descriptive screening is not population significance or a causal estimate.',
        'independent_confirmation_pending': True,
        'provider_compute_not_identified': True}
    private = {'primary_report_sha256': rt.file_hash(primary_report), 'input_output_sha256': hashes,
        'questions': questions, 'rows': reports, 'recovered_null_question_ids': recovery}
    return result, private


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', required=True); p.add_argument('--primary-report', required=True)
    p.add_argument('--public-summary', required=True); p.add_argument('--private-details', required=True)
    a = p.parse_args()
    result, private = analyze(a.manifest, a.primary_report)
    for path, obj in ((a.public_summary, result), (a.private_details, private)):
        Path(path).parent.mkdir(parents=True, exist_ok=True); rt.write_new(path, obj)
    print(json.dumps({'questions': result['questions'], 'models_executed': False,
        'recoverable_null_support': result['empirically_recovered_neutral_null_support']}))
