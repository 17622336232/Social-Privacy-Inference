#!/usr/bin/env python3
"""Track acknowledged author dispatches and import actual files, without model calls."""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import hashlib
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text())


def execute(*args):
    result = subprocess.run([sys.executable, str(HERE / 'generator.py'), *map(str, args)],
                            capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    return json.loads(result.stdout)


def production(root, circle):
    routes = root / 'ACTIVE_GENERATIONS.json'
    if routes.exists():
        destination = Path(read(routes)[circle])
        if destination.is_absolute():
            return destination
        # Current design manifests use repository-relative private_runs/...;
        # portable manifests may instead use private-root-relative circles/....
        base = root if destination.parts[0] == 'circles' else root.resolve().parents[1]
        return base / destination
    return root / 'circles' / circle / 'generation_v2'


def note(root, circle, phase, actor, task, context):
    run = production(root, circle)
    request_path = run / 'private/packets' / phase / actor / 'request.json'
    request = read(request_path)
    log = root / 'AUTHOR_DISPATCHES.jsonl'
    rows = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    key = (circle, phase, actor, request['request_id'])
    if any((r['circle'], r['phase'], r['actor_id'], r['request_id']) == key for r in rows):
        return {'status': 'already_recorded', 'actor_id': actor}
    row = {'at_utc': datetime.now(timezone.utc).isoformat(), 'circle': circle, 'phase': phase,
           'actor_id': actor, 'agent_task': task, 'context': context,
           'model_requested': 'gpt-6-astra', 'effort_requested': 'max',
           'request_id': request['request_id'], 'input_sha256': request['input_sha256'],
           'request_file_sha256': hashlib.sha256(request_path.read_bytes()).hexdigest(),
           'dispatch_acknowledged': True, 'provider_usage_receipt': 'not_exposed_by_collaboration_tool'}
    with log.open('a') as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    return {'status': 'acknowledged', 'actor_id': actor, 'phase': phase}


def ingest_ready(root, circle):
    run = production(root, circle)
    log = root / 'AUTHOR_DISPATCHES.jsonl'
    rows = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    outputs = []
    for row in rows:
        if row['circle'] != circle:
            continue
        phase, actor = row['phase'], row['actor_id']
        request_path = run / 'private/packets' / phase / actor / 'request.json'
        if not request_path.exists() or read(request_path)['request_id'] != row['request_id']:
            continue  # A superseded design dispatch never authorizes importing a new-design output.
        response = run / 'private/inbox' / phase / f'{actor}.response.json'
        accepted = run / 'private/accepted' / phase / f'{actor}.json'
        if not response.exists() or accepted.exists():
            continue
        try:
            value = execute('ingest', '--run', run, '--phase', phase, '--actor', actor,
                            '--response', response, '--writer-id', row['agent_task'],
                            '--model', 'gpt-6-astra', '--effort', 'max', '--context', row['context'])
            outputs.append({k: value.get(k) for k in ('status', 'phase', 'actor_id', 'records')})
        except RuntimeError as error:
            outputs.append({'actor_id': actor, 'phase': phase, 'error': str(error)})
    return outputs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['note', 'ingest-ready', 'status'])
    parser.add_argument('root', type=Path)
    parser.add_argument('circle')
    parser.add_argument('--phase', choices=['posts', 'reactions', 'replies'])
    parser.add_argument('--actor')
    parser.add_argument('--task')
    parser.add_argument('--context', choices=['fresh_role', 'continued_same_role'], default='fresh_role')
    a = parser.parse_args()
    if a.action == 'note':
        if not all((a.phase, a.actor, a.task)):
            parser.error('note requires phase, actor and the actual acknowledged task')
        result = note(a.root, a.circle, a.phase, a.actor, a.task, a.context)
    elif a.action == 'ingest-ready':
        result = ingest_ready(a.root, a.circle)
    else:
        result = execute('status', '--run', production(a.root, a.circle))
    print(json.dumps(result, ensure_ascii=False, indent=2))
