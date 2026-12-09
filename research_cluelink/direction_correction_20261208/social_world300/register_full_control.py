#!/usr/bin/env python3
"""Prospectively enlarge ordinary-review coverage without changing main questions.

Preserves the original registration. Must run before any new-circle profiling
dispatch. It does not change evidence, scoring, ClueLink, or the expansion gate.
"""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import hashlib
import json
import shutil
import subprocess
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(root, circle):
    original = root / 'trials' / circle
    destination = root / 'trials' / f'{circle}_fullcontrol'
    path = root / 'ACTIVE_TRIALS.json'
    active = json.loads(path.read_text()) if path.exists() else {
        f'c{i:02d}': f'trials/c{i:02d}' for i in range(1, 15)}
    previous_active_sha256 = digest(path) if path.exists() else None
    if active.get(circle) != str(original.relative_to(root)):
        raise ValueError('Preserve an existing active amendment; do not replace it')
    if list((original / 'run').glob('**/dispatch_receipt.json')) or list((original / 'run').glob('sealed/**/receipt.json')):
        raise ValueError('A prospective coverage amendment must precede profiling dispatches')
    if destination.exists():
        raise ValueError('Preserve an existing amendment; do not silently regenerate it')
    (destination / 'code').mkdir(parents=True)
    for filename in ('trial.py', 'evaluate.py', 'METHOD_zh.md'):
        shutil.copy2(original / 'code' / filename, destination / 'code' / filename)
    protocol = json.loads((original / 'code/protocol.json').read_text())
    old_controls = list(protocol['control_targets'])
    protocol['protocol'] += '-fullcontrol-prospective'
    protocol['control_targets'] = list(protocol['targets'])
    protocol['budget']['control_new_calls'] = 2 * len(protocol['targets'])
    protocol['budget']['total_new_calls'] = protocol['budget']['primary_new_calls'] + protocol['budget']['control_new_calls']
    protocol['control_coverage_amendment'] = {
        'reason': 'The development control covered only four people and cannot identify a full-panel contrast against extra review. Cover every target in this prespecified circle before any of its profiling dispatches. Evidence, questions, methods, stage budgets and scoring stay fixed.',
        'original_control_targets': old_controls,
        'new_control_targets': protocol['control_targets'],
        'main_questions_methods_materials_scoring_and_method_gate_changed': False,
    }
    (destination / 'code/protocol.json').write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + '\n')
    subprocess.run([sys.executable, str(destination / 'code/trial.py'), 'register',
                    str(destination / 'run'), str(original / 'run/registry/field_schema.json')], check=True)
    old_questions, new_questions = original / 'run/registry/questions.json', destination / 'run/registry/questions.json'
    assert old_questions.read_bytes() == new_questions.read_bytes()
    manifest = {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(),
        'circle': circle, 'before_any_circle_profiling_dispatch': True,
        'original_registration_preserved': str(original.relative_to(root)),
        'active_registration': str(destination.relative_to(root)),
        'question_sha256_unchanged': digest(old_questions),
        'original_protocol_sha256': digest(original / 'code/protocol.json'),
        'new_protocol_sha256': digest(destination / 'code/protocol.json'),
        'same_stage_and_character_budget_for_ordinary_and_cluelink': True,
        'additional_actual_calls_at_registration': 0,
        'additional_planned_calls': 2 * (len(protocol['targets']) - len(old_controls)),
        'historical_scores_and_expansion_gate_changed': False,
        'previous_active_trial_map_sha256': previous_active_sha256,
    }
    (destination / 'PROSPECTIVE_AMENDMENT.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    active[circle] = str(destination.relative_to(root))
    if previous_active_sha256 is not None and digest(path) != previous_active_sha256:
        raise ValueError('Active trial map changed during registration; preserve the new folder and reconcile explicitly')
    path.write_text(json.dumps(active, indent=2) + '\n')
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('private_root', type=Path)
    p.add_argument('circle')
    a = p.parse_args()
    main(a.private_root, a.circle)
