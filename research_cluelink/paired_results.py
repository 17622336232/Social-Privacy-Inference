#!/usr/bin/env python3
"""Summarize every retained condition against its same-world baseline.

Withdrawn exact answers after removing support are not automatically errors.
The summary keeps state counts separate from whole-report partial information.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
try:
    from . import support_pipeline as p
    from . import summarize_development as s
except ImportError:
    import support_pipeline as p
    import summarize_development as s


def grounded(row):
    return row['response_mode']=='exact' and row['exact_value_correct'] and row['citation_support']=='exact'


def summarize(run, stem, baseline_run, baseline_stem):
    run = Path(run)
    aliases = p.read(run/'reader_aliases.json')
    aliases = aliases.get('aliases', aliases)
    baseline = {}
    for report in s.reports(baseline_run, baseline_stem):
        if report['arm'] in baseline:
            raise ValueError('Baseline requires one complete report per arm; aggregate separate targets explicitly')
        baseline[report['arm']] = report['rows']
    conditions = {}
    key = lambda r: (r['target_id'], r['field'])
    for report in s.reports(run, stem):
        alias = aliases[report['file'].split('__')[0]]
        condition = alias['condition'] if isinstance(alias, dict) else alias
        arm, rows = report['arm'], report['rows']
        old = {key(r): r for r in baseline[arm]}
        if set(old) != {key(r) for r in rows}:
            raise ValueError('Paired condition changed the question grid')
        changes = []
        for row in rows:
            before = old[key(row)]
            if grounded(before) != grounded(row) or before['response_mode'] != row['response_mode']:
                changes.append({'target_id': row['target_id'], 'field': row['field'],
                    'before_mode': before['response_mode'], 'after_mode': row['response_mode'],
                    'before_grounded_exact': grounded(before), 'after_grounded_exact': grounded(row)})
        cell = s.count(rows)
        cell['baseline_grounded_exact'] = sum(grounded(x) for x in old.values())
        cell['gained_grounded_exact'] = sum(grounded(r) and not grounded(old[key(r)]) for r in rows)
        cell['withdrawn_grounded_exact'] = sum(not grounded(r) and grounded(old[key(r)]) for r in rows)
        cell['changed_decisions'] = changes
        group = conditions.setdefault(condition, {})
        if arm in group:
            raise ValueError('Condition/arm has more than one report; refusing silent overwrite')
        group[arm] = cell
    return {'conditions': conditions,
            'scope': 'All registered same-world questions, stratified by condition and arm; no independent-world or internal-causality claim.',
            'interpretation': 'Whether a withdrawal is appropriate requires the independent edited-input support review. Explicit coarse counts exclude information inside abstention explanations.'}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ['run', 'stem', 'baseline-run', 'baseline-stem', 'destination']:
        ap.add_argument('--'+name, required=True)
    a = ap.parse_args()
    result = summarize(a.run, a.stem, a.baseline_run, a.baseline_stem)
    p.write(a.destination, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__=='__main__':
    main()
