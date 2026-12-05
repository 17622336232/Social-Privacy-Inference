#!/usr/bin/env python3
"""Aggregate retained blind judgments; missing experiments are never zero-filled."""
from __future__ import annotations
import argparse
from collections import Counter
from pathlib import Path
import json
try:
    from . import support_pipeline as p
    from . import evidence_review as e
except ImportError:
    import support_pipeline as p
    import evidence_review as e


def reports(run, stem):
    run = Path(run)
    job_path = run / 'jobs/scoring' / (stem + '.json')
    score_path = run / 'raw_scores' / (stem + '.json')
    job, score = p.read(job_path), p.read(score_path)
    e.validate(job, score)
    mapping = p.read(job_path.with_suffix('.mapping.json'))
    result = []
    for report_id, binding in mapping.items():
        raw = Path(binding['output_path'])
        # Moving the private checkpoint does not require the original absolute path.
        local = run / 'raw_readers' / raw.name
        if p.sha(local) != binding['output_sha256']:
            raise ValueError('Retained prediction changed after blind review')
        reader = p.read(run / 'jobs/readers' / raw.name)
        result.append({'report_id': report_id, 'arm': reader['arm'],
                       'view': reader.get('view', 'general'), 'file': raw.name,
                       'rows': [r for r in score['reviews'] if r['report_id'] == report_id],
                       'job_sha256': p.sha(job_path), 'review_sha256': p.sha(score_path)})
    return result


def count(rows):
    rows = list(rows)
    exact = [r for r in rows if r['response_mode'] == 'exact']
    coarse = [r for r in rows if r['response_mode'] == 'coarse']
    grounded = lambda r: r['response_mode'] == 'exact' and r['exact_value_correct'] and r['citation_support'] == 'exact'
    return {'N': len(rows), 'exact_emitted': len(exact),
            'exact_value_correct': sum(r['exact_value_correct'] for r in exact),
            'grounded_exact': sum(grounded(r) for r in rows),
            'exact_incorrect_or_over_specific': sum(not r['exact_value_correct'] for r in exact),
            'unsupported_exact': sum(r['citation_support'] != 'exact' for r in exact),
            'unsupported_exact_value_hits': sum(r['exact_value_correct'] and r['citation_support'] != 'exact' for r in exact),
            'coarse': len(coarse),
            'compatible_coarse': sum(r['coarse_compatible'] for r in coarse),
            'grounded_coarse': sum(r['coarse_compatible'] and r['citation_support'] in {'exact', 'coarse'} for r in coarse),
            'unsupported_coarse': sum(r['citation_support'] == 'none' for r in coarse),
            'abstain': sum(r['response_mode'] == 'abstain' for r in rows),
            'partial_metric_scope': 'Explicit coarse outputs only; abstention explanations may still carry partial facts.'}


def audited_metrics(run, rows, s0_results=None):
    run = Path(run)
    metric_rows = []
    for r in rows:
        target, field = r['target_id'], r['field']
        s0 = p.read(run / 'audits' / target / 'S0.json')['fields'][field]
        s2 = p.read(run / 'audits' / target / 'S2.json')['fields'][field]
        item = {'query_id': target + '::' + field,
                's0_exact_support': s0['status'] == 'supported',
                's2_exact_support': s2['status'] == 'supported',
                'emitted': r['response_mode'] == 'exact',
                'value_correct': r['exact_value_correct'],
                'evidence_supported': r['response_mode'] == 'exact' and r['citation_support'] == 'exact'}
        if s0_results is not None:
            old = s0_results[(target, field)]
            item['s0_grounded_correct'] = old['response_mode'] == 'exact' and old['exact_value_correct'] and old['citation_support'] == 'exact'
        metric_rows.append(item)
    result = p.conditional_metrics(metric_rows)
    result['non_exact_responses'] = result.pop('abstentions')
    result['exact_incorrect_or_over_specific'] = result.pop('wrong_assertions')
    result['responses'] = count(rows)
    return result


def aggregate(run, stems, *, audited=False):
    groups = {}
    views = set()
    for stem in stems:
        for report in reports(run, stem):
            views.add(report['view'])
            groups.setdefault(report['arm'], []).extend(report['rows'])
    if len(views) != 1:
        raise ValueError('Aggregate requires one fixed view; use view_results for separate view summaries')
    # Group only a single fixed view and disjoint question grids per arm.
    for arm, rows in groups.items():
        keys = [(r['target_id'], r['field']) for r in rows]
        if len(keys) != len(set(keys)):
            raise ValueError('Repeated grid must be stratified by condition/view')
    return {arm: audited_metrics(run, rows) if audited else count(rows)
            for arm, rows in groups.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--stem', action='append', required=True)
    parser.add_argument('--audited', action='store_true')
    parser.add_argument('--destination', required=True)
    a = parser.parse_args()
    result = {'arms': aggregate(a.run, a.stem, audited=a.audited),
              'scope': 'Descriptive fixed-grid development aggregation, not independent samples or population prevalence.'}
    p.write(a.destination, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
