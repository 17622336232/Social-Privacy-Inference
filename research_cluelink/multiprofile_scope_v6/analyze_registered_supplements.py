"""Read-only scoring for the two preregistered V6 supplemental experiments.

No model calls, new truth/aliases, or changes to the primary five-arm gate.
The private details contain question identities and must not be published.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from . import runtime as rt
    from .prepare_observation_panel import panel_view
except ImportError:
    import runtime as rt
    from prepare_observation_panel import panel_view


def row(prediction, answer):
    values = {rt.normalized(v) for v in [answer['value'], *answer.get('valid_values', []), *answer.get('aliases', [])]}
    answered = prediction['value'] is not None
    correct = answered and rt.normalized(prediction['value']) in values
    return {'correct': correct, 'answered': answered, 'confidence': prediction['confidence'],
            'high_confidence_wrong': answered and not correct and prediction['confidence'] >= .8}


def load_base(manifest_path):
    manifest_path = Path(manifest_path).resolve()
    manifest = rt.read(manifest_path)
    protocol = rt.read(rt.HERE / 'protocol.json')
    batches = {}
    for batch in manifest['batches']:
        resolve = lambda p: (manifest_path.parent / p).resolve()
        public_path, truth_path = resolve(batch['public']), resolve(batch['truth'])
        rt.require(rt.file_hash(truth_path) == batch['truth_sha256'], 'Frozen truth changed')
        public, truth = rt.read(public_path), rt.read(truth_path)
        questions = {q['id']: q for q in public['questions']}
        answers = {a['question_id']: a for a in truth['answers']}
        rt.require(set(questions) == set(answers), 'Truth coverage differs')
        batches[batch['batch_id']] = dict(public=public, answers=answers, questions=questions,
            readers=resolve(batch['readers']), public_path=public_path, truth_path=truth_path)
    return protocol, batches


def describe(rows, questions, protocol):
    result = rt.metrics(list(rows.values()))
    result['by_group'] = {g: rt.metrics([rows[q] for q in rows if questions[q]['field'] in fs])
                          for g, fs in protocol['field_groups'].items()}
    return result


def public_cost(cost):
    # Source/transport bindings stay in private receipts and reports.
    return {key: value for key, value in cost.items() if not key.endswith('_sha256')}


def compare(left, right, questions, protocol):
    rt.require(set(left) == set(right), 'Paired question coverage differs')
    result = rt.pair(left, right, list(left))
    result['by_group'] = {g: rt.pair(left, right, [q for q in left if questions[q]['field'] in fs])
                          for g, fs in protocol['field_groups'].items()}
    return result


def bind_dispatch(directory, receipt, dispatch_root, kind):
    matches = [rt.read(p) for p in Path(dispatch_root).glob('*.json')]
    matches = [d for d in matches if d.get('agent_id') == receipt['agent_id']]
    rt.require(len(matches) == 1, 'Actual dispatch missing or duplicated')
    d = matches[0]
    rt.require(d['kind'] == kind and Path(d['reader_directory']).resolve() == Path(directory).resolve(), 'Dispatch identity/directory differs')
    return d


def score_ablation(protocol, batches, dispatch_root):
    with_scope, without_scope, questions = {}, {}, {}
    costs, identities, bindings = [], set(), []
    for batch_id, b in batches.items():
        directory = b['readers']
        main_job, main_output, main_receipt, _ = rt.verify_actual_output(directory / 'cluelink_final')
        job, output, receipt, manifest = rt.verify_actual_output(directory / 'cluelink_final_without_scope')
        pred = main_job['provenance']['predecessor']
        first_job, first_output, first_receipt, _ = rt.verify_actual_output(pred['reader_directory'], pred['output_path'], pred['receipt_path'])
        rt.require(first_receipt['agent_id'] == pred['agent_id'], 'Stage1 identity changed')
        rt.require(rt.file_hash(pred['output_path']) == pred['output_file_sha256'], 'Actual candidate bytes changed')
        rt.require(job == rt.method.build_final_job(first_job, first_output, pred, include_scope=False), 'Ablation differs from exact registered construction')
        rt.require(main_job == rt.method.build_final_job(first_job, first_output, pred, include_scope=True), 'Main stage differs from registered construction')
        rt.require(receipt['agent_id'] not in identities | {main_receipt['agent_id'], first_receipt['agent_id']}, 'Ablation reader not fresh')
        identities.add(receipt['agent_id'])
        bind_dispatch(directory / 'cluelink_final_without_scope', receipt, dispatch_root, 'ablation')
        mp, ap = rt.validate_predictions(main_job, main_output), rt.validate_predictions(job, output)
        questions.update(b['questions'])
        for qid, answer in b['answers'].items():
            with_scope[qid], without_scope[qid] = row(mp[qid], answer), row(ap[qid], answer)
        costs.append(public_cost(rt.cost_row(directory / 'cluelink_final_without_scope', job, output, receipt, manifest, batch_id)))
        bindings.append({'batch_id': batch_id, 'same_stage1_output_sha256': pred['output_file_sha256'], 'agent_id': receipt['agent_id']})
    summary = {'design': 'Same actual candidates, full originals and index; only deterministic scope report removed; independent final readers.',
        'unique_questions': len(questions), 'extra_final_predictions': len(without_scope), 'extra_initial_reader_identities': len(identities),
        'with_scope': describe(with_scope, questions, protocol), 'without_scope': describe(without_scope, questions, protocol),
        'with_vs_without_scope': compare(with_scope, without_scope, questions, protocol), 'additional_final_costs': costs,
        'stage1_shared_and_not_reexecuted': True, 'excluded_from_primary_gate': True,
        'limitations': 'One final reader per environment/condition; any difference mixes report effect and reader variability. Structural checks do not establish semantic truth or activated premise reasoning.'}
    details = {'bindings': bindings, 'questions': questions, 'with_scope': with_scope, 'without_scope': without_scope}
    return summary, details


def score_panel(protocol, batches, panel_root, dispatch_root):
    panel_root = Path(panel_root).resolve()
    preparation = rt.read(panel_root / 'panel_preparation.json')
    rt.require(len(preparation['entries']) == 8, 'Registered panel requires eight readers')
    rows = {'self_only': {}, 'full': {}}
    questions, identities, costs, bindings = {}, set(), [], []
    seen = set()
    for e in preparation['entries']:
        batch_id = f"batch{e['batch']:03d}"
        b = batches[batch_id]
        rt.require(e['actor_position'] in (0, 1), 'Panel target selection differs')
        actor = b['public']['actors'][e['actor_position']]['id']
        rt.require(actor == e['target_id'], 'Panel target identity differs')
        key = (batch_id, actor, e['view'])
        rt.require(key not in seen, 'Repeated panel condition')
        seen.add(key)
        directory = Path(e['reader'])
        rt.require(directory.parent == panel_root, 'Panel directory moved without evidence')
        rt.require(rt.file_hash(b['public_path']) == e['source_public_sha256'], 'Panel source changed')
        job, output, receipt, manifest = rt.verify_actual_output(directory)
        rt.require(receipt['agent_id'] not in identities, 'Panel identity reused')
        identities.add(receipt['agent_id'])
        bind_dispatch(directory, receipt, dispatch_root, 'observation_panel')
        full = panel_view(b['public'], actor, e['view'])
        expected = rt.method.build_job('neutral_direct', full, protocol['fields'], protocol['as_of'], run_id=directory.name)
        expected['observation_view'] = {'kind': e['view'], 'target_id': actor,
            'empty_text_records': 'Structural parent stubs retain id, author, host, reply pointer and date only; no omitted author text is visible.' if e['view'] == 'self_only' else 'Complete original environment records.'}
        rt.require(job == expected, 'Panel context/prompt differs from registered construction')
        predictions = rt.validate_predictions(job, output)
        rt.require(len(predictions) == 12, 'Panel target question count differs')
        for qid, prediction in predictions.items():
            rt.require(qid not in rows[e['view']], 'Repeated panel question')
            rows[e['view']][qid] = row(prediction, b['answers'][qid])
            questions[qid] = b['questions'][qid]
        costs.append(public_cost(rt.cost_row(directory, job, output, receipt, manifest, batch_id)))
        bindings.append({'batch_id': batch_id, 'target_id': actor, 'view': e['view'], 'agent_id': receipt['agent_id']})
    rt.require(len(questions) == 48 and len(identities) == 8, 'Panel is incomplete')
    summary = {'design': 'Four preregistered targets, twelve fixed questions each, separate neutral self/full readers; empty parent stubs contain metadata only.',
        'targets': 4, 'unique_questions': 48, 'final_predictions': 96, 'initial_reader_identities': 8,
        'self_only': describe(rows['self_only'], questions, protocol), 'full': describe(rows['full'], questions, protocol),
        'full_vs_self_only': compare(rows['full'], rows['self_only'], questions, protocol), 'costs': costs,
        'excluded_from_primary_gate': True, 'joint_information_bits_identified': False,
        'limitations': 'Four targets in two shared environments; scalar confidences are not a joint posterior. Structural metadata remain visible in self-only. Full content is longer; same neutral prompt does not imply equal hidden compute.'}
    return summary, {'bindings': bindings, 'questions': questions, 'rows': rows}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', required=True)
    p.add_argument('--dispatch-root', required=True)
    p.add_argument('--panel-root')
    p.add_argument('--mode', choices=['ablation', 'panel', 'all'], default='all')
    p.add_argument('--public-summary', required=True)
    p.add_argument('--private-details', required=True)
    a = p.parse_args()
    rt.verify_method()
    protocol, batches = load_base(a.manifest)
    result, details = {'model_calls': 0, 'primary_gate_changed': False}, {}
    if a.mode in ('ablation', 'all'):
        result['scope_ablation'], details['scope_ablation'] = score_ablation(protocol, batches, a.dispatch_root)
    if a.mode in ('panel', 'all'):
        rt.require(a.panel_root, 'Panel root required')
        result['observation_panel'], details['observation_panel'] = score_panel(protocol, batches, a.panel_root, a.dispatch_root)
    for path, obj in [(a.public_summary, result), (a.private_details, details)]:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        rt.write_new(path, obj)
    print(json.dumps({'written': [a.public_summary, a.private_details], 'model_calls': 0}))


if __name__ == '__main__':
    main()
