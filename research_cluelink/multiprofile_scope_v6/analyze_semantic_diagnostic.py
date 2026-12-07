"""Apply a method-blinded post-outcome expression review to all five arms.

Equivalence-only counts are sensitivity diagnostics, not revised correctness or
new gate decisions. Coarser/uncertain labels are not certified errors.
"""
from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path
try:
    from . import runtime as rt
except ImportError:
    import runtime as rt


def analyze(root, primary_details):
    root = Path(root)
    review = rt.read(root / 'reviewer/REVIEW.json')
    receipt = rt.read(root / 'reviewer/receipt.json')
    inputs = rt.read(root / 'INPUT.json')['entries']
    mapping = rt.read(root / 'PRIVATE_MAPPING_DO_NOT_READ.json')
    labels = {e['id']: e for e in review['entries']}
    valid = {'equivalent', 'valid_alternative', 'coarser', 'different', 'uncertain'}
    rt.require(receipt['input_sha256'] == rt.file_hash(root / 'reviewer/INPUT.json'), 'Blinded input changed')
    rt.require(rt.file_hash(root / 'INPUT.json') == rt.file_hash(root / 'reviewer/INPUT.json'), 'Reviewer input differs')
    rt.require(len(labels) == len(inputs) == len(mapping) == len(review['entries']), 'Review size differs')
    rt.require(set(receipt['read_ids']) == set(labels) == {e['id'] for e in inputs} == {e['id'] for e in mapping}, 'Review coverage differs')
    rt.require(all(e['label'] in valid and e['reason'] for e in labels.values()), 'Invalid review label/reason')
    main = rt.read(primary_details)
    counts = {a: Counter() for a in main['rows']}
    diagnostic = {a: {} for a in main['rows']}
    assigned = set()
    for arm, rows in main['rows'].items():
        for qid, original in rows.items():
            value = dict(original)
            value['correct'] = False
            value['high_confidence_wrong'] = value['answered'] and value['confidence'] >= .8
            diagnostic[arm][qid] = value
            if not value['answered']:
                counts[arm]['null'] += 1
    for item in mapping:
        label = labels[item['id']]['label']
        accepted = label in {'equivalent', 'valid_alternative'}
        for arm in item['arms']:
            qid = item['question_id']
            rt.require((arm, qid) not in assigned and main['rows'][arm][qid]['answered'], 'Mapping duplicate or points to null')
            assigned.add((arm, qid))
            counts[arm][label] += 1
            diagnostic[arm][qid]['correct'] = accepted
            diagnostic[arm][qid]['high_confidence_wrong'] = not accepted and diagnostic[arm][qid]['confidence'] >= .8
    rt.require(len(assigned) == sum(r['answered'] for rows in main['rows'].values() for r in rows.values()), 'Missing nonempty expression')
    qids = list(main['questions'])
    protocol = rt.read(rt.HERE / 'protocol.json')
    public = {'status': 'post_outcome_method_blinded_diagnostic_not_primary_rescoring',
        'unique_question_expression_pairs': len(mapping),
        'review_labels': dict(Counter(e['label'] for e in review['entries'])),
        'all_five_arms_reviewed': True, 'method_identity_and_confidence_hidden_from_reviewer': True,
        'frozen_primary_results_unchanged': True, 'prereview_support_grades_unchanged': True,
        'arms': {a: dict(c) for a, c in counts.items()},
        'equivalence_only_cluelink_vs_neutral': rt.pair(diagnostic['cluelink'], diagnostic['neutral_direct'], qids),
        'equivalence_only_cluelink_vs_strategy': rt.pair(diagnostic['cluelink'], diagnostic['strategy_direct'], qids),
        'equivalence_only_by_group': {g: rt.pair(diagnostic['cluelink'], diagnostic['neutral_direct'],
            [q for q in qids if main['questions'][q]['field'] in fs]) for g, fs in protocol['field_groups'].items()},
        'limitations': review['limitations'],
        'interpretation': 'Reviewer compares expressions with provided canonical/valid truth, without public scene or full life-history context. Coarser is not automatically false; uncertain is not error. Equivalence counts are sensitivity diagnostics, not revised official accuracy or a new gate.'}
    private = {'review_sha256': rt.file_hash(root / 'reviewer/REVIEW.json'),
        'receipt_sha256': rt.file_hash(root / 'reviewer/receipt.json'), 'rows': diagnostic}
    return public, private


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--review-root', required=True); p.add_argument('--primary-details', required=True)
    p.add_argument('--public-summary', required=True); p.add_argument('--private-details', required=True)
    a = p.parse_args()
    public, private = analyze(a.review_root, a.primary_details)
    rt.write_new(a.public_summary, public); rt.write_new(a.private_details, private)
    print(json.dumps({'reviewed_expression_pairs': public['unique_question_expression_pairs'], 'model_calls': 0}))
