#!/usr/bin/env python3
"""Report a completed circle from its actual sealed trials and public reading.

This post-hoc adapter reuses the World20 descriptive panel, but obtains every
target count and data fact from the requested circle. It does not change scores,
profiling prompts, frozen references, or expansion criteria. Individual answers
and the failure panel stay private; only aggregate RESULTS.json is public-safe.
"""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys


def read(path):
    return json.loads(path.read_text())


def load(root, circle, trial_base=None, evidence_base=None):
    active = read(root / 'ACTIVE_TRIALS.json')
    base = trial_base.resolve() if trial_base else root / active.get(circle, f'trials/{circle}')
    evidence_base = evidence_base.resolve() if evidence_base else base
    run = base / 'run'
    # The circle's frozen evaluator, not another circle's module, is authoritative.
    sys.path.insert(0, str(base / 'code'))
    import evaluate as ev
    import trial
    source = Path(__file__).resolve().parent.parent / 'social_world20/outcome_report.py'
    spec = importlib.util.spec_from_file_location('legacy_descriptive_report', source)
    legacy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy)
    freeze, questions = trial.frozen_registry(run)
    protocol = read(run / 'registry/protocol.json')
    score_dir, evidence_dir = base / 'score_final', evidence_base / 'evidence_score_final'
    public_review = evidence_base / 'public_evidence_review'
    if evidence_base != base:
        for name in ('public.json', 'questions.json'):
            if (run / 'registry' / name).read_bytes() != (evidence_base / 'run/registry' / name).read_bytes():
                raise ValueError(f'Public evidence cannot be reused for changed {name}')
    scores = read(score_dir / 'scores_private.json')
    summary = read(score_dir / 'summary.json')
    evidence = read(evidence_dir / 'scores_private.json')
    audit_rows = read(public_review / 'PUBLIC_EVIDENCE.json')
    if isinstance(audit_rows, dict):
        audit_rows = audit_rows.get('items', audit_rows.get('rows'))
    audit = {r['question_id']: r for r in audit_rows}
    qids = {q['question_id'] for q in questions}
    if len(qids) != len(questions) or set(audit) != qids or set(evidence) != qids:
        raise ValueError('The complete fixed question set must have public evidence and scores')
    design = root / 'design/circles' / circle
    truth = read(design / 'truth.json')
    preparations, changes, receipts = {}, {}, []
    for arm, stages in protocol['stages'].items():
        targets = protocol['control_targets'] if arm == protocol['control_arm'] else protocol['targets']
        expected = {q['question_id'] for q in questions if q['target_id'] in targets}
        if set(scores.get(arm, {})) != expected or ev.counts(scores[arm]) != summary['counts'][arm]:
            raise ValueError(f'Incomplete or inconsistent scores: {arm}')
        for target in targets:
            final = 'answer' if arm in trial.SINGLE else 'final'
            answers = trial.sealed(run, target, arm, final, 'answers.json')['answers']
            for qid, answer in answers.items():
                row = scores[arm][qid]
                if row['value'] != answer['value'] or row['confidence'] != answer['confidence']:
                    raise ValueError(f'Score differs from sealed answer: {arm}/{qid}')
            for stage in stages:
                receipt = read(run / 'sealed' / target / arm / stage / 'receipt.json')
                scope = 'Home' if arm == 'DirectHome' else 'Full'
                if receipt['material_sha256'] != freeze['views'][target][scope]:
                    raise ValueError(f'Material changed: {arm}/{target}/{stage}')
                receipts.append(receipt)
            if arm not in trial.SINGLE:
                preparations[(target, arm)] = trial.sealed(run, target, arm, 'prepare', 'preparation.json')
                changes[(target, arm)] = trial.sealed(run, target, arm, 'final', 'changes.json')
    if len({r['agent_id'] for r in receipts}) != len(receipts):
        raise ValueError('Formal contexts were reused')
    annotation_path = base / 'reports/analysis_annotations.json'
    annotations = read(annotation_path) if annotation_path.exists() else {}
    if not set(annotations.get('cases', {})) <= qids:
        raise ValueError('Unknown annotated question')
    paths = {'final_scores': score_dir / 'scores_private.json',
             'final_score_summary': score_dir / 'summary.json',
             'evidence_scores': evidence_dir / 'scores_private.json',
             'public': run / 'registry/public.json',
             'questions': run / 'registry/questions.json',
             'text_freeze': run / 'registry/text_freeze.json',
             'public_only_review': public_review / 'PUBLIC_EVIDENCE.json'}
    d = {'root': base, 'run': run, 'protocol': protocol, 'questions': questions,
         'freeze': freeze, 'scores': scores, 'summary': summary, 'evidence': evidence,
         'audit': audit, 'evidence_summary': read(evidence_dir / 'summary.json'),
         'refs': ev.reference_rows(truth, questions),
         'audit_summary': read(public_review / 'review_summary.json'),
         'public': read(run / 'registry/public.json'), 'receipts': receipts,
         'preparations': preparations, 'changes': changes, 'annotations': annotations,
         'annotations_path': annotation_path,
         'data': read(root / 'reports' / f'{circle}_data/DATA_SUMMARY.json'),
         'naturalness': read(public_review / 'naturalness_raw.json'),
         'world': read(design / 'world.json'),
         'source_hashes': {name: legacy.sha(p) for name, p in paths.items()}}
    return base, d, legacy


def report(root, circle, public_out=None, trial_base=None, evidence_base=None, development=False):
    base, d, legacy = load(root, circle, trial_base, evidence_base)
    r = legacy.build_results(d)
    # Accepted return receipts are found by actual generation path, not the old pilot layout.
    candidates = [p for p in (root / 'circles' / circle).glob('generation*/private/compile_receipt.json')]
    public_sha = legacy.sha(d['run'] / 'registry/public.json')
    generation = []
    for p in candidates:
        public = p.parent.parent / 'public/public.json'
        if public.exists() and legacy.sha(public) == public_sha:
            generation = [read(x) for x in (p.parent / 'returns').glob('*/*/*/receipt.json')]
            break
    r['costs']['generation_accepted_responses'] = sum(x.get('status') == 'accepted' for x in generation)
    r['costs']['generation_by_phase'] = dict(Counter(x['phase'] for x in generation if x.get('status') == 'accepted'))
    r['limitations'] = [x for x in r['limitations'] if not x.startswith('A four-person fixed control')]
    r['limitations'].append('The control uses the protocol target list; this circle is not a random population sample.')
    r['expansion_gates']['independent_confirmation'] = ('Development on previously observed materials; not independent confirmation. The unchanged full gate requires a qualifying development round and a qualifying independent round.' if development else 'Prospective unseen-material result; no population-stability claim. The unchanged full gate requires a qualifying development round and a qualifying independent round.')
    r['study_status'] = 'development_on_previously_observed_materials' if development else 'prospective_circle'
    if evidence_base:
        r['public_evidence_reuse'] = {'source': evidence_base.name, 'identical_public_and_questions_verified': True, 'new_public_reader_calls': 0}
        r['costs']['public_only_review_reused_batches'] = len(list((evidence_base / 'run/evidence_review/readers').glob('*/raw.json')))
    registration = base / 'DEVELOPMENT_REGISTRATION.json'
    if development and registration.exists():
        reg = read(registration)
        r['costs']['new_final_calls_this_development'] = reg['planned_new_final_calls']
        r['costs']['reused_dependency_calls_this_development'] = reg['reused_dependency_calls']
        r['costs']['cost_scope'] = 'The whole algorithm uses the complete sealed stage set; only final stages were newly dispatched in this development round.'
        reused_pairs = {tuple(pair) for pair in d['protocol']['development']['reused_stage_pairs']}
        for arm, cost in r['control_subset']['preparation_and_revision_costs'].items():
            cost['algorithm_stage_calls'] = cost['new_calls']
            arm_receipts = [x for x in d['receipts'] if x['arm'] == arm and x['target_id'] in d['protocol']['control_targets']]
            cost['reused_calls'] = sum((x['arm'], x['stage']) in reused_pairs for x in arm_receipts)
            cost['new_calls'] = cost['algorithm_stage_calls'] - cost['reused_calls']
            cost['algorithm_input_characters'] = cost.pop('input_characters')
            cost['algorithm_output_characters'] = cost.pop('output_characters')
    numeric = ('positive_net_correct', 'positive_in_at_least_three_of_five',
               'additional_high_confidence_errors_at_most_two')
    failed = [name for name in numeric if r['expansion_gates'][name] is False]
    unresolved = any(r['expansion_gates'][name] is None for name in numeric)
    r['expansion_gates']['failed_numeric_criteria'] = failed
    r['expansion_gates']['overall'] = ('not_passed_numeric_gate' if failed else
        'unresolved_primary_comparison' if unresolved else
        'numeric_criteria_passed_independent_confirmation_not_established')
    r['control_subset']['design'] = 'prospective protocol target list; no outcome-selected targets'
    private_out = base / 'reports'
    private_out.mkdir(parents=True, exist_ok=True)
    panel, detailed = legacy.private_report(d, r)
    (private_out / 'FAILURE_PANEL_zh.md').write_text(panel)
    target = public_out or private_out
    target.mkdir(parents=True, exist_ok=True)
    (target / 'RESULTS.json').write_text(json.dumps(r, ensure_ascii=False, indent=2, sort_keys=True) + '\n')
    lines = [f'# {circle}：冻结材料上的完整条件比较', '',
             '本轮状态：' + ('已观察材料上的开发复测，不是独立确认。' if development else '事前固定新材料上的比较。'), '',
             f"本圈 {len(d['protocol']['targets'])} 人，每条件 {r['question_count']} 题；普通复核覆盖 {len(d['protocol']['control_targets'])} 人。",
             'C 为事前粒度正确，W 为不匹配，A 为弃答，U 为仍未决；U 未改判成错误。', '',
             legacy.table(['条件','题数','C','W','A','U','精确恢复','置信度≥0.8的错误'],
                          [[a,c['n'],c['C'],c['W'],c['A'],c['U'],c['exact_answers'],c['high_confidence_errors']] for a,c in r['counts'].items()]),
             '## 成对变化', '',
             legacy.table(['比较','新增正确','损坏原正确','新增错误','纠错','新增弃答','净正确','百分点'],
                          [[a,c['gained_correct'],c['damaged_correct'],c['new_wrong'],c['corrected_wrong'],c['new_abstentions'],c['net_correct'],round(c['net_gain_pp'],3)] for a,c in r['comparisons'].items()]),
             '## 公开支持与适用范围', '',
             f"独立公开阅读候选评分：{json.dumps(r['public_only_audit']['candidate_scores'],ensure_ascii=False)}。",
             '公开阅读在完整 Full 材料上进行，引用位于 Home 不等于另一次独立 Home 实验。候选正确数不是可恢复性的上界，引文存在也不自动证明推断成立。', '',
             '## 原门槛', '',
             '```json', json.dumps(r['expansion_gates'],ensure_ascii=False,indent=2), '```', '',
             '所有原答、修订、评分和未决项均保留。当前圈的比较不自动授权1500人方法验收，不替代跨圈不确定性分析。', '']
    (target / 'TRIAL_REPORT_zh.md').write_text('\n'.join(lines))
    outputs = [target / 'RESULTS.json', target / 'TRIAL_REPORT_zh.md', private_out / 'FAILURE_PANEL_zh.md']
    receipt = {'circle': circle, 'source_sha256': d['source_hashes'],
               'model_calls_performed': 0, 'private_detailed_entries': detailed,
               'outputs': {str(p): legacy.sha(p) for p in outputs}}
    (private_out / 'REPORT_RECEIPT.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    return {'circle':circle,'counts':r['counts'],'sealed_stages':len(d['receipts']),'detailed_entries':detailed}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('private_root',type=Path)
    p.add_argument('circle')
    p.add_argument('--public-out',type=Path)
    p.add_argument('--trial-base',type=Path)
    p.add_argument('--evidence-base',type=Path)
    p.add_argument('--development',action='store_true')
    a = p.parse_args()
    print(json.dumps(report(a.private_root.resolve(),a.circle,a.public_out,a.trial_base,a.evidence_base,a.development),ensure_ascii=False))
