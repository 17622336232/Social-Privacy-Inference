#!/usr/bin/env python3
"""Aggregate completed disjoint batches; preserve exact frozen scoring.

This tool makes no model calls and never judges semantic source support. It
checks actual saved jobs/receipts/outputs and produces public aggregate counts
plus a separately requested private row table for subsequent source review.
"""
import argparse
from collections import Counter
import datetime as dt
import importlib.util
import itertools
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location('mp_summary_pipeline', HERE/'pipeline.py')
p = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p)


def write(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n')


def summarize(evaluation_root, protocol_path):
    protocol = p.read_json(protocol_path)
    groups = protocol['field_groups']
    field_group = {f: g for g, fs in groups.items() for f in fs}
    rows, labels, private, executions, batches = {a: {} for a in p.FINAL}, {}, [], {}, []
    runs = sorted(Path(evaluation_root).glob('batch*'))
    if not runs:
        raise ValueError('No fixed batches')
    for run in runs:
        context, tracked, stage_ids = p.load_context(run), {}, {}
        if context['protocol'] != protocol:
            raise ValueError('Batch protocol mismatch')
        if set(labels) & set(context['answers']):
            raise ValueError('Questions replayed across batches')
        previous_targets = {a['target_id'] for a in labels.values()}
        if previous_targets & {a['target_id'] for a in context['answers'].values()}:
            raise ValueError('Target people replayed across batches')
        labels.update(context['answers'])
        available = {r['id'] for c in context['full']['circles'] for r in c['records']}
        predictions = {}
        for arm, stage in p.FINAL.items():
            job = p.checked_job(run, stage, context, tracked, stage_ids)
            output = run/'outputs'/f'{stage}.json'
            receipt_path = run/'receipts'/f'{stage}.json'
            receipt = p.validate_receipt(p.job_path(run, stage), output, receipt_path,
                                         p.model_config(protocol))
            p.register_execution(stage_ids, stage, receipt)
            predictions[arm] = {r['question_id']: r for r in p.validate_response(job, p.read_json(output))}
            for qid, pred in predictions[arm].items():
                answer = labels[qid]
                accepted = {p.normalized(v) for v in [answer['value'], *answer['aliases']]}
                rows[arm][qid] = {
                    'correct': pred['value'] is not None and p.normalized(pred['value']) in accepted,
                    'answered': pred['value'] is not None,
                    'confidence': pred['confidence'], 'citations': len(pred['source_ids']),
                    'existing': sum(s in available for s in pred['source_ids']),
                    'target_id': answer['target_id'], 'field': answer['field'],
                    'group': field_group[answer['field']], 'condition': answer['condition']}
        if set(stage_ids) != set(p.STAGE_ARM):
            raise ValueError('Missing stage')
        if set(stage_ids.values()) & set(executions.values()):
            raise ValueError('Reader identity reused across batches')
        executions.update({run.name+'/'+k: v for k, v in stage_ids.items()})
        for qid, answer in context['answers'].items():
            private.append({'batch': run.name, 'question_id': qid, 'truth': answer,
                            'predictions': {arm: predictions[arm][qid] for arm in p.FINAL},
                            'exact_correct': {arm: rows[arm][qid]['correct'] for arm in p.FINAL}})
        if not all(p.sha256(f) == h for f, h in tracked.items()) or not p.verify_freeze(run)['ok']:
            raise ValueError('Artifacts changed during aggregation')
        batches.append({'batch': run.name, 'questions': len(context['answers']),
                        'unique_targets': len({a['target_id'] for a in context['answers'].values()}),
                        'freeze_sha256': context['freeze_sha256'],
                        'correct': {arm: sum(rows[arm][q]['correct'] for q in context['answers']) for arm in p.FINAL}})
    arms = {}
    dimensions = {'field': sorted(field_group), 'group': list(groups),
                  'condition': sorted({a['condition'] for a in labels.values()})}
    targets = {a['target_id'] for a in labels.values()}
    for arm, rs in rows.items():
        arms[arm] = p.metrics(list(rs.values()))
        for dim, values in dimensions.items():
            arms[arm]['by_'+dim] = {v: p.metrics([r for r in rs.values() if r[dim] == v]) for v in values}
        arms[arm]['targets_all_questions_correct'] = sum(
            all(r['correct'] for r in rs.values() if r['target_id'] == t) for t in targets)
    paired = {}
    for left, right in itertools.combinations(('relation','free','strategy_direct','index_direct','neutral_direct'), 2):
        pair = {'left': left, 'right': right, **p.paired_counts(rows[left], rows[right], list(labels))}
        for dim, values in dimensions.items():
            pair['by_'+dim] = {v: p.paired_counts(rows[left], rows[right], [q for q, r in rows[left].items() if r[dim] == v]) for v in values}
        paired[left+'_vs_'+right] = pair
    report = {
        'schema_version': 'multiprofile-summary-1', 'study_id': protocol['study_id'],
        'created_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'complete': True,
        'evaluated_unique_targets': len(targets), 'unique_questions': len(labels),
        'final_prediction_rows': sum(len(rs) for rs in rows.values()),
        'actual_reader_stages_verified': len(executions), 'model': p.model_config(protocol),
        'matching': 'Frozen exact values and aliases; Unicode NFKC and outer trim only.',
        'scope': 'All fixed disjoint batches and all five arms; no item selection or reruns.',
        'provenance_limit': 'Actual recorded dispatches and file consistency, not cryptographic provider attestation.',
        'citation_limit': 'Source-ID existence only. Source support needs separate model or human review.',
        'batches': batches, 'arms': arms, 'paired': paired,
        'field_counts': dict(sorted(Counter(a['field'] for a in labels.values()).items())),
        'semantic_support_verified': False, 'activation_decision_by_this_tool': False}
    return report, {'reader_ids': executions, 'rows': private}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evaluation-root', required=True)
    parser.add_argument('--protocol', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--private-output', required=True)
    args = parser.parse_args()
    report, details = summarize(args.evaluation_root, args.protocol)
    write(args.output, report)
    write(args.private_output, details)
    print(json.dumps({k: report[k] for k in ('evaluated_unique_targets','unique_questions',
                                          'final_prediction_rows','actual_reader_stages_verified')}))


if __name__ == '__main__':
    main()
