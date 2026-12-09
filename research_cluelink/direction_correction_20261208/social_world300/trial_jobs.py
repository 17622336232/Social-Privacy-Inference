#!/usr/bin/env python3
"""Prepare, record acknowledged dispatches, and ingest actual blind-reader jobs.

This orchestrator has no model API. A note must follow a real fresh-context
dispatch. It never reads hidden world facts or chooses jobs from scores.
"""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import hashlib
import json
import subprocess
import sys


def read(path):
    return json.loads(path.read_text())


def location(root, circle):
    active = root / 'ACTIVE_TRIALS.json'
    relative = read(active)[circle] if active.exists() else f'trials/{circle}'
    return root / relative


def command(base, *arguments):
    result = subprocess.run([sys.executable, str(base / 'code/trial.py'), *map(str, arguments)],
                            capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    return json.loads(result.stdout)


def schedule(base):
    protocol = read(base / 'code/protocol.json')
    result = []
    for arm, stage in [('DirectHome', 'answer'), ('DirectFull', 'answer'),
                       ('ClueFull', 'prepare'), ('ClueFull', 'final'),
                       ('OrdinaryFull', 'prepare'), ('OrdinaryFull', 'final')]:
        targets = protocol['control_targets'] if arm == 'OrdinaryFull' else protocol['targets']
        for target in targets:
            result.append({'target': target, 'arm': arm, 'stage': stage})
    return result


def directory(base, job, bucket='readers'):
    return base / 'run' / bucket / job['target'] / job['arm'] / job['stage']


def initialize(base):
    path = base / 'DISPATCH_SCHEDULE.json'
    data = {'created_at_utc': datetime.now(timezone.utc).isoformat(),
            'order': 'Declared arm-stage blocks; within each block, fixed target order. Independent jobs may finish out of dispatch order.',
            'jobs': schedule(base), 'model_calls_at_schedule_creation': 0}
    if not path.exists():
        if list((base / 'run').glob('**/dispatch_receipt.json')):
            raise ValueError('Dispatch ordering must be declared before calls')
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    elif read(path)['jobs'] != data['jobs']:
        raise ValueError('Frozen dispatch ordering changed')
    return read(path)


def ready(base, limit):
    plan = initialize(base)['jobs']
    pending = []
    block = None
    for job in plan:
        if (directory(base, job, 'sealed') / 'receipt.json').exists():
            continue
        this_block = job['arm'], job['stage']
        if block is None:
            block = this_block
        if this_block != block:
            break  # Do not skip an unfinished registered stage block.
        folder = directory(base, job)
        if (folder / 'dispatch_receipt.json').exists():
            continue
        prepared = command(base, 'prepare', base / 'run', job['target'], job['arm'], job['stage'])
        pending.append({**job, **prepared})
        if len(pending) >= limit:
            break
    return pending


def note(base, job, actual_agent):
    prepared = command(base, 'prepare', base / 'run', job['target'], job['arm'], job['stage'])
    path = directory(base, job) / 'dispatch_receipt.json'
    if path.exists():
        if read(path)['agent_id'] != actual_agent:
            raise ValueError('Do not replace an acknowledged dispatch')
        return {'status': 'already_recorded', **job}
    if not actual_agent.startswith('/root/'):
        raise ValueError('An actual acknowledged canonical agent identity is required')
    receipt = {'agent_id': actual_agent, 'configured_at': datetime.now(timezone.utc).isoformat(),
               'model': 'gpt-6.1-terra', 'effort': 'medium', 'fresh_context': True,
               'input_sha256': prepared['input_sha256'], 'paid_api_cost': 0,
               'provider_usage': 'not_exposed_by_collaboration_tool',
               'dispatch_evidence': 'Operator recorded this identity only after the fresh-context spawn acknowledgement.'}
    path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    with (base / 'ACTUAL_DISPATCHES.jsonl').open('a') as stream:
        stream.write(json.dumps({**job, **receipt}, ensure_ascii=False) + '\n')
    return {'status': 'acknowledged', **job, 'agent_id': actual_agent}


def ingest(base):
    result = []
    for job in initialize(base)['jobs']:
        folder = directory(base, job)
        if (directory(base, job, 'sealed') / 'receipt.json').exists():
            continue
        raw, receipt = folder / 'raw.json', folder / 'dispatch_receipt.json'
        if not raw.exists() or not receipt.exists():
            continue
        try:
            accepted = command(base, 'import', base / 'run', job['target'], job['arm'], job['stage'], raw, receipt)
            result.append({**job, 'status': 'sealed', 'agent_id': accepted['agent_id']})
        except RuntimeError as error:
            result.append({**job, 'status': 'validation_failure_preserved', 'error': str(error)})
    return result


def status(base):
    counts = {}
    for job in initialize(base)['jobs']:
        key = job['arm'] + '/' + job['stage']
        row = counts.setdefault(key, {'planned': 0, 'acknowledged': 0, 'sealed': 0})
        row['planned'] += 1
        row['acknowledged'] += (directory(base, job) / 'dispatch_receipt.json').exists()
        row['sealed'] += (directory(base, job, 'sealed') / 'receipt.json').exists()
    return counts


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['ready', 'note', 'ingest', 'status'])
    p.add_argument('private_root', type=Path)
    p.add_argument('circle')
    p.add_argument('--limit', type=int, default=3)
    p.add_argument('--target')
    p.add_argument('--arm')
    p.add_argument('--stage')
    p.add_argument('--agent')
    a = p.parse_args()
    base = location(a.private_root, a.circle)
    if a.action == 'ready':
        result = ready(base, a.limit)
    elif a.action == 'note':
        if not all((a.target, a.arm, a.stage, a.agent)):
            p.error('note requires actual acknowledged target, arm, stage, and agent')
        result = note(base, {'target': a.target, 'arm': a.arm, 'stage': a.stage}, a.agent)
    elif a.action == 'ingest':
        result = ingest(base)
    else:
        result = status(base)
    print(json.dumps(result, ensure_ascii=False, indent=2))
