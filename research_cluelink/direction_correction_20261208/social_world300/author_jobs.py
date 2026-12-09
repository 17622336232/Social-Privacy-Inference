#!/usr/bin/env python3
"""Prepare role-isolated work queues; actual model dispatch remains external.

This helper reads sealed public metadata, response pointers, and actual dispatch
acknowledgements. It does not generate text, fabricate calls, inspect truth, or
choose authors from inference outcomes. Roles retain their own context on later
phases. Circle order and actor order are deterministic.
"""
from pathlib import Path
import argparse
import json

from controller_author import production, ingest_ready
from generator import config, packet, accepted_path, compile_public


def read(path):
    return json.loads(path.read_text())


def jobs(root, limit):
    log = root / 'AUTHOR_DISPATCHES.jsonl'
    dispatches = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    acknowledged = {(r['circle'], r['phase'], r['actor_id'], r['request_id']) for r in dispatches}
    agent_map = {r['actor_id']: r['agent_task'] for r in dispatches if r['phase'] == 'posts'}
    holds_path = root / 'AUTHOR_HOLDS.json'
    held = set(read(holds_path).get('circles', [])) if holds_path.exists() else set()
    result = {'ready': [], 'awaiting_reply_selection': [], 'compiled_now': [], 'held_circles': sorted(held)}
    for number in range(1, 15):
        circle = f'c{number:02d}'
        if circle in held:
            continue
        run = production(root, circle)
        if (run / 'public/manifest.json').exists():
            continue
        roster = config(run)['roster']
        posts_done = all(accepted_path(run, 'posts', actor).exists() for actor in roster)
        reactions_done = all(accepted_path(run, 'reactions', actor).exists() for actor in roster)
        if not posts_done:
            phase, actors = 'posts', roster
        elif not reactions_done:
            phase, actors = 'reactions', roster
            if not all((run / 'private/packets/reactions' / actor / 'request.json').exists() for actor in roster):
                packet(run, phase)
        else:
            selection_path = root / 'production_control' / f'{circle}_REPLY_SELECTION.json'
            if not selection_path.exists():
                result['awaiting_reply_selection'].append(circle)
                continue
            selection = read(selection_path)
            phase, actors = 'replies', [r['actor_id'] for r in selection['selected']]
            for actor in actors:
                if actor not in roster:
                    raise ValueError(f'Unknown selected host: {actor}')
                if not (run / 'private/packets/replies' / actor / 'request.json').exists():
                    packet(run, phase, actor)
            if all(accepted_path(run, phase, actor).exists() for actor in actors):
                compile_public(run)
                result['compiled_now'].append(circle)
                continue
        for actor in actors:
            if accepted_path(run, phase, actor).exists():
                continue
            folder = run / 'private/packets' / phase / actor
            request = read(folder / 'request.json')
            if (circle, phase, actor, request['request_id']) in acknowledged:
                continue
            if len(result['ready']) < limit:
                result['ready'].append({'circle': circle, 'phase': phase, 'actor': actor,
                    'prompt': str(folder / 'prompt.md'), 'output': request['output_path'],
                    'context': 'fresh_role' if phase == 'posts' else 'continued_same_role',
                    'existing_agent': None if phase == 'posts' else agent_map[actor]})
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['ready', 'ingest'])
    parser.add_argument('root', type=Path)
    parser.add_argument('--limit', type=int, default=3)
    args = parser.parse_args()
    if args.limit < 1:
        parser.error('limit must be positive')
    args.root = args.root.resolve()
    if args.action == 'ingest':
        result = {f'c{i:02d}': ingest_ready(args.root, f'c{i:02d}') for i in range(1, 15)}
        result = {k: v for k, v in result.items() if v}
    else:
        result = jobs(args.root, args.limit)
    print(json.dumps(result, ensure_ascii=False, indent=2))
