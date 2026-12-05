#!/usr/bin/env python3
"""Validate and aggregate a retained whole-report claim audit.

The model review supplies semantic judgments. Code checks coverage, bindings and
reported logical summaries; it never infers claims or silently changes primary
answer-status metrics. Audit selection and post-hoc status belong in registration.
"""
from __future__ import annotations
import argparse
from pathlib import Path
import json
try:
    from . import support_pipeline as p
except ImportError:
    import support_pipeline as p


def validate(job, result):
    key = lambda r: (r['report_id'], r['target_id'], r['field'])
    expected = {key(r): r for r in job['reports']}
    actual = {key(r): r for r in result['reviews']}
    if len(actual) != len(result['reviews']) or set(actual) != set(expected):
        raise ValueError('Every registered report must be reviewed exactly once')
    for k, row in actual.items():
        source = expected[k]
        if row['response_mode'] != source['answer']['status']:
            raise ValueError('The primary status is immutable')
        material = job['materials'][source['material_id']]
        if 'records' in material:
            ids = {r['record_id'] for r in material['records']}
        else:
            case = next(c for c in material['cases'] if c['case_id'] == row['target_id'])
            ids = {d['source_id'] for d in case['documents']}
        for claim in row['partial_claims']:
            if type(claim['supported']) is not bool:
                raise ValueError('A retained boolean semantic judgment is required')
            if not set(claim['source_ids']) <= ids:
                raise ValueError('A claim cites unavailable material')
            for field in ('claim', 'scope', 'reason'):
                if not isinstance(claim[field], str) or not claim[field].strip():
                    raise ValueError('Claim text, scope and reason must be retained')
        if row['any_supported_partial'] != any(c['supported'] for c in row['partial_claims']):
            raise ValueError('Supported-claim summary disagrees with retained claims')
        if row['any_unsupported_assertion'] != any(not c['supported'] for c in row['partial_claims']):
            raise ValueError('Unsupported-claim summary disagrees with retained claims')
    return True


def summarize(run, source_root=None):
    run = Path(run)
    job, review = p.read(run/'input.json'), p.read(run/'first_output.json')
    validate(job, review)
    mapping = p.read(run/'mapping_private.json')
    groups = {}
    for row in review['reviews']:
        binding = mapping[row['report_id']]
        original = Path(binding['output_path'])
        # Hash-bound sibling runs can be restored under a different workspace.
        root = Path(source_root) if source_root is not None else run.parent
        raw = root/original.parent.parent.name/'raw_readers'/original.name
        if p.sha(raw) != binding['output_sha256']:
            raise ValueError('Source report changed after audit registration')
        reader = p.read(raw.parent.parent/'jobs/readers'/raw.name)
        corpus = 'general_crossdoc' if 'cases' in reader else 'semantic_load'
        groups.setdefault((corpus, reader['arm']), []).append(row)
    output = {}
    for (corpus, arm), rows in groups.items():
        output.setdefault(corpus, {})[arm] = {
            'nonexact_reports': len(rows),
            'reports_with_supported_partial': sum(r['any_supported_partial'] for r in rows),
            'reports_with_unsupported_assertion': sum(r['any_unsupported_assertion'] for r in rows),
            'abstain_with_supported_partial': sum(r['response_mode']=='abstain' and r['any_supported_partial'] for r in rows),
            'abstain_with_unsupported_assertion': sum(r['response_mode']=='abstain' and r['any_unsupported_assertion'] for r in rows),
        }
    return {'posthoc': True, 'selected_reports': len(review['reviews']), 'groups': output,
            'input_sha256': p.sha(run/'input.json'), 'review_sha256': p.sha(run/'first_output.json'),
            'scope': 'All nonexact reports of five arms on two fixed development tasks; overlapping supported/unsupported flags; no primary scoring change or new weighted metric.'}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run', required=True)
    ap.add_argument('--destination', required=True)
    ap.add_argument('--source-root', help='Parent directory of restored source runs; defaults to audit-run parent')
    a = ap.parse_args()
    result = summarize(a.run, a.source_root)
    p.write(a.destination, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
