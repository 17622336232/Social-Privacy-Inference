"""Read-only confirmation summaries with actual-hit evidence and episode checks.

Uses the unchanged primary scorer. Every per-question/target record is PRIVATE;
the public object contains aggregates only. No model call or truth/alias repair.
"""
import argparse
from collections import Counter
import copy
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
from research_cluelink.multiprofile_scope_v6 import runtime as rt
from research_cluelink.multiprofile_scope_v6.analyze_registered_supplements import load_base, row
from research_cluelink.multiprofile_scope_v6.summarize_primary import safe_report
from research_cluelink.multiprofile_scope_v6.exposure_confirmation16.score import value_support


def grade_counts(infos):
    return dict(Counter(x['support_grade'] or x['mapping_status'] for x in infos))


def education_check(predictions, questions, answers, supports, episodes):
    fields = {'education_institution': 'institution', 'major': 'major', 'graduation_year': 'graduation_year'}
    checks = []
    for actor in sorted({q['target_id'] for q in questions.values()}):
        qids = [qid for qid, q in questions.items() if q['target_id'] == actor and q['field'] in fields]
        used = [qid for qid in qids if predictions[qid]['value'] is not None]
        if len(used) < 2:
            continue
        candidates, detail = [], []
        for qid in used:
            value = predictions[qid]['value']
            info = value_support(value, answers[qid], supports[qid])
            # Conditional aliases remain unresolved; no new semantic matching.
            acceptable = ([info['value']] if info['value'] is not None else [])
            matched = {e['program_id'] for e in episodes if e['actor_id'] == actor and e['completed'] and
                       any(rt.normalized(str(e[fields[questions[qid]['field']]])) == rt.normalized(v) for v in acceptable)}
            candidates.append(matched)
            detail.append({'question_id': qid, 'raw_value': value, 'mapping_status': info['mapping_status'],
                           'matching_completed_episode_ids': sorted(matched)})
        status = 'unresolved' if any(not c for c in candidates) else 'compatible' if set.intersection(*candidates) else 'mixed_episodes'
        checks.append({'target_id': actor, 'status': status, 'fields': detail})
    return {'checked_combinations': len(checks), **{s: sum(c['status'] == s for c in checks)
                for s in ['compatible', 'mixed_episodes', 'unresolved']}}, checks


def analyze(manifest_path, primary_report_path, value_support_path, freeze_path):
    freeze, snapshot = rt.read(freeze_path), {}
    # Freeze includes immutable inputs, not live dispatch/output files.
    rt.require(all(rt.file_hash(p) == h for p, h in freeze['files'].items()), 'Pre-reader frozen file changed')
    original = rt.read(primary_report_path, snapshot)
    # Recompute all arms from actual complete files; do not trust an uploaded summary.
    actual = rt.score(manifest_path)
    rt.require(actual == original, 'Primary report differs from frozen runtime recomputation')
    support_doc = rt.read(value_support_path, snapshot)
    supports = {q['question_id']: q for q in support_doc['questions']}
    rt.require(len(supports) == 192 and sum(len(q['value_support']) for q in supports.values()) == 262, 'Value support coverage differs')
    protocol, batches = load_base(manifest_path)
    rows = {a: {} for a in rt.FINAL}; predictions = {a: {} for a in rt.FINAL}
    questions, answers, episodes, batch_qids, activation = {}, {}, [], {}, []
    dispatch_root = Path(manifest_path).resolve().parent / 'dispatches'
    dispatches = [rt.read(p, snapshot) for p in sorted(dispatch_root.glob('*.json'))]
    rt.require(len(dispatches) == 14 and all(d['kind'] == 'primary' for d in dispatches), 'Exactly 14 actual primary dispatches required')
    parent_ids = {d['agent_id']: d for d in dispatches}
    rt.require(len(parent_ids) == 14, 'Parent identities duplicated')
    seen = set()
    for batch_id, b in batches.items():
        questions.update(b['questions']); answers.update(b['answers']); batch_qids[batch_id] = list(b['questions'])
        world_path = b['truth_path'].parent / 'world_final.json'
        world = rt.read(world_path, snapshot)
        rt.require(rt.read(b['truth_path'])['world_private_sha256'] == rt.file_hash(world_path), 'Final truth-world binding differs')
        episodes.extend(world['education_episodes'])
        for directory in sorted(b['readers'].iterdir()):
            if not directory.is_dir():
                continue
            job, output, receipt, manifest = rt.verify_actual_output(directory, snapshot=snapshot)
            identity = receipt['agent_id']; d = parent_ids.get(identity)
            rt.require(d is not None and identity not in seen and Path(d['reader_directory']).resolve() == directory.resolve(), 'Actual parent/receipt/directory identity differs')
            rt.require(d['message'] == (directory / 'transport.txt').read_text() and d['job_file_sha256'] == manifest['job_file_sha256'], 'Parent actual transport/job binding differs')
            seen.add(identity)
        for arm, stage in rt.FINAL.items():
            directory = b['readers'] / stage
            job, output, receipt, manifest = rt.verify_actual_output(directory, snapshot=snapshot)
            predictions[arm].update(rt.validate_predictions(job, output))
            rows[arm].update({qid: row(p, b['answers'][qid]) for qid, p in predictions[arm].items() if qid in b['questions']})
        candidates = rt.read(b['readers'] / 'cluelink_stage1/output.json')['candidates']
        activation.append({'environment': batch_id, 'candidates': len(candidates),
                           'kinds': dict(Counter(c['kind'] for c in candidates)),
                           'time_status': dict(Counter(c['time']['status'] for c in candidates)),
                           'premise_edges': sum(len(c['composition']['premise_ids']) for c in candidates),
                           'with_any_premise': sum(bool(c['composition']['premise_ids']) for c in candidates),
                           'temporal_rules': dict(Counter(c['composition']['temporal_rule'] for c in candidates))})
    rt.require(seen == set(parent_ids) and set(questions) == set(supports), 'Incomplete primary execution/support')
    infos = {a: {qid: value_support(predictions[a][qid]['value'], answers[qid], supports[qid]) for qid in questions} for a in rows}
    report = safe_report(original)
    report['study_stage'] = 'independent_new16_confirmation'
    report['legacy_runtime_gate'] = report.pop('gate')
    report['confirmation_gate'] = {k: v for k, v in report['legacy_runtime_gate'].items()
                                   if k not in {'independent_confirmation_still_required', 'automatic_expansion_authorized', 'full_registered_pilot_present'}}
    report['confirmation_gate']['full_registered_confirmation_present'] = report['legacy_runtime_gate']['full_registered_pilot_present']
    report['gate_note'] = 'Unchanged numerical formula evaluated on independent new16; the preserved raw runtime includes a pilot-era pending-confirmation flag, which is not a new requirement.'
    report['by_environment'] = {b: {'questions': len(qs), 'arms': {a: rt.metrics([r[q] for q in qs]) for a, r in rows.items()},
                                   'cluelink_vs_neutral': rt.pair(rows['cluelink'], rows['neutral_direct'], qs)} for b, qs in batch_qids.items()}
    report['actual_correct_value_support'] = {a: grade_counts([infos[a][q] for q in questions if rows[a][q]['correct']]) for a in rows}
    recovery = [q for q in questions if rows['cluelink'][q]['correct'] and not rows['neutral_direct'][q]['correct']]
    damage = [q for q in questions if rows['neutral_direct'][q]['correct'] and not rows['cluelink'][q]['correct']]
    null_recovery = [q for q in questions if not rows['neutral_direct'][q]['answered'] and any(rows[a][q]['correct'] for a in rows if a != 'neutral_direct')]
    strong = {'strong', 'moderate'}
    supported_union = [q for q in null_recovery if any(rows[a][q]['correct'] and infos[a][q]['support_grade'] in strong for a in rows if a != 'neutral_direct')]
    report['cluelink_new_correct_actual_value_support'] = grade_counts([infos['cluelink'][q] for q in recovery])
    report['cluelink_recovered_neutral_null_actual_value_support'] = grade_counts([infos['cluelink'][q] for q in recovery if not rows['neutral_direct'][q]['answered']])
    report['neutral_null_recovery'] = {'all_question_denominator': 192, 'any_comparator_exact_hit_questions': len(null_recovery),
        'any_comparator_actual_hit_with_unconditional_strong_or_moderate_support': len(supported_union),
        'supported_fraction_all_questions': len(supported_union) / 192,
        'per_arm_actual_recovered_null_support': {a: grade_counts([infos[a][q] for q in null_recovery if rows[a][q]['correct']]) for a in rows if a != 'neutral_direct'},
        'interpretation': 'Union counts distinct questions only when an actual correct comparator answer has that frozen value-specific grade; it does not select the question maximum or establish third-party necessity.'}
    report['candidate_mechanism_activation'] = activation
    edu = {a: education_check(predictions[a], questions, answers, supports, episodes) for a in rows}
    report['education_episode_consistency'] = {a: e[0] for a, e in edu.items()}
    report['limitations'] = ['Two shared worlds; dependent questions, no population or model-variance confidence interval.',
        'Actual-hit public support is frozen model review, not proof of the model reasoning path or source-only causal necessity.',
        'Semantic-expression diagnostic is separate and cannot change strict answers/aliases/gate.',
        'Provider tokens/hidden compute unavailable; calls and text counts are reported separately.',
        'All creation/review is by models; no independent human participant validation.']
    private = {'questions': questions, 'rows': rows, 'predictions': predictions, 'actual_value_support': infos,
               'cluelink_recovered_question_ids': recovery, 'cluelink_damaged_question_ids': damage,
               'recovered_null_question_ids': null_recovery, 'supported_union_null_question_ids': supported_union,
               'education_episode_checks': {a: e[1] for a, e in edu.items()},
               'inputs_sha256': snapshot, 'frozen_manifest_sha256': rt.file_hash(freeze_path),
               'interpretation': 'Private original-output analysis; no revised ground truth or gate.'}
    rt.require(all(rt.file_hash(p) == h for p, h in snapshot.items()), 'Input changed during analysis')
    return report, private


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['manifest', 'primary-report', 'value-support', 'freeze', 'public-summary', 'private-details']:
        p.add_argument('--' + name, required=True)
    a = p.parse_args()
    public, private = analyze(a.manifest, a.primary_report, a.value_support, a.freeze)
    rt.write_new(a.public_summary, public); rt.write_new(a.private_details, private)
    print(json.dumps({'questions': public['questions'], 'confirmation_gate': public['confirmation_gate'], 'models_called': 0}, ensure_ascii=False))
