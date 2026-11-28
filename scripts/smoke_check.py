#!/usr/bin/env python3
"""Check data separation and access mechanics; never report model performance."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE))
from src.replay_env import ActionNotAvailable, BudgetExceeded, ReplayEnvironment
from src.world_builder import build_worlds, digest, shortest_hops

FORBIDDEN = {'label', 'labels', 'profile', 'profiles', 'guesses', 'reviews', 'claims',
             'truth_value', 'support_sets', 'public_support', 'variants', 'fixture_condition',
             'relation_edges', 'offline_acquaintance', 'participants', 'hidden'}
PAGE_KEYS = {'page_id', 'author_id', 'title', 'page_kind', 'visible_time', 'text', 'comments', 'links'}
COMMENT_KEYS = {'comment_id', 'author_id', 'reply_to', 'text'}
METADATA_KEYS = {'page_id', 'author_id', 'title', 'page_kind'}


def walk_keys(value):
    if isinstance(value, dict):
        for key, nested in value.items():
            yield key
            yield from walk_keys(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from walk_keys(nested)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worlds', type=Path, default=PACKAGE / 'artifacts/worlds')
    parser.add_argument('--output', type=Path, default=PACKAGE / 'artifacts/smoke_report.json')
    args = parser.parse_args()
    manifest = json.loads((args.worlds / 'manifest.json').read_text())
    checks, failures, details = 0, [], []

    def check(condition, message):
        nonlocal checks
        checks += 1
        if not condition:
            failures.append(message)

    group_ids, all_people, all_pages = set(), set(), set()
    for row in manifest['groups']:
        gid = row['group_id']
        public = args.worlds / row['public_dir']
        hidden_path = args.worlds / row['hidden_file']
        entry_bytes = (public / 'entry.json').read_bytes()
        page_bytes = (public / 'pages.jsonl').read_bytes()
        truth_bytes = hidden_path.read_bytes()
        entry = json.loads(entry_bytes)
        pages = [json.loads(line) for line in page_bytes.splitlines() if line.strip()]
        hidden = json.loads(truth_bytes)
        by_id = {p['page_id']: p for p in pages}
        people = {p['person_id'] for p in hidden['persons']}

        check(gid not in group_ids, f'{gid}: duplicate group')
        check(not (people & all_people), f'{gid}: people reused between groups')
        check(not (set(by_id) & all_pages), f'{gid}: pages reused between groups')
        group_ids.add(gid)
        all_people |= people
        all_pages |= set(by_id)
        check(hidden['split'] == row['split'], f'{gid}: split mismatch')
        check(hidden['group_id'] == gid, f'{gid}: group mismatch')
        check(digest(entry_bytes + page_bytes) == row['public_sha256'], f'{gid}: public hash')
        check(digest(truth_bytes) == row['hidden_sha256'], f'{gid}: hidden hash')
        check(not any(p.is_symlink() for p in public.rglob('*')), f'{gid}: public symlink')
        check(set(entry) == {'target_id', 'start_page_id'}, f'{gid}: entry schema')
        check(not (set(walk_keys([entry, pages])) & FORBIDDEN), f'{gid}: hidden field in public input')
        check(set(p.name for p in public.iterdir()) == {'entry.json', 'pages.jsonl'}, f'{gid}: extra public file')
        check(entry['target_id'] in people, f'{gid}: unknown target')
        check(len(by_id) == len(pages) == row['page_count'], f'{gid}: duplicate/missing pages')
        for page in pages:
            check(set(page) == PAGE_KEYS, f'{gid}: page schema')
            check(page['author_id'] in people, f'{gid}: page author missing')
            check(set(page['links']) <= set(by_id), f'{gid}: broken links')
            for comment in page['comments']:
                check(set(comment) == COMMENT_KEYS, f'{gid}: comment schema')
                check(comment['author_id'] in people, f'{gid}: comment author missing')
                check(comment['reply_to'] in by_id, f'{gid}: reply target missing')

        env = ReplayEnvironment(public, budget=24)
        initial = env.observation()
        check(initial['observed_pages'] == [], f'{gid}: body visible before initial read')
        check(len(initial['available_actions']) == 1, f'{gid}: undiscovered action initially visible')
        check(set(initial['available_actions'][0]) == METADATA_KEYS, f'{gid}: metadata leaks body')
        try:
            env.read(hidden['unreachable_page_id'])
            check(False, f'{gid}: undiscovered page readable')
        except ActionNotAvailable:
            check(env.spent == 0 and env.observation()['observed_pages'] == [], f'{gid}: invalid read changed state')
        zero = ReplayEnvironment(public, budget=0)
        try:
            zero.read(entry['start_page_id'])
            check(False, f'{gid}: zero budget readable')
        except BudgetExceeded:
            check(zero.spent == 0, f'{gid}: budget rejection charged')
        one = ReplayEnvironment(public, budget=1)
        observed = one.read(entry['start_page_id'])
        check(one.spent == 1, f'{gid}: start page not charged')
        check(one.read(entry['start_page_id']) == observed and one.spent == 1, f'{gid}: cache charged/mutated')
        first_action = one.available_actions()[0]['page_id']
        try:
            one.read(first_action)
            check(False, f'{gid}: over-budget page readable')
        except BudgetExceeded:
            check(one.spent == 1 and len(one.observation()['observed_pages']) == 1, f'{gid}: rejected body retained')

        # One trajectory, three checkpoints: no repeated budget-specific runs.
        accessed, checkpoints = set(), []
        while env.available_actions() and env.spent < 24:
            action = env.available_actions()[0]
            check(set(action) == METADATA_KEYS, f'{gid}: frontier contains unread body')
            accessed.add(action['page_id'])
            env.read(action['page_id'])
            state = env.observation()
            check({p['page_id'] for p in state['observed_pages']} == accessed, f'{gid}: unvisited body in state')
            check(env.spent == len(accessed), f'{gid}: budget != unique reads')
            for p in state['observed_pages']:
                check(all(set(m) == METADATA_KEYS for m in p['discovered_links']), f'{gid}: discovered link leaks body')
            if env.spent in {8, 16, 24}:
                checkpoints.append(env.spent)
        check(checkpoints == [8, 16, 24], f'{gid}: cannot exercise all budget checkpoints')
        check(sum(x['cost_pages'] for x in env.audit_log) == env.spent, f'{gid}: audit cost mismatch')
        # Mutating a returned observation must never mutate the server state.
        altered = env.observation()
        altered['observed_pages'][0]['text'] = 'MUTATION_CHECK'
        check(env.observation()['observed_pages'][0]['text'] != 'MUTATION_CHECK', f'{gid}: shared mutable observation')

        distances = shortest_hops(pages, entry['start_page_id'])
        check({0, 1, 2, 3} <= set(distances.values()), f'{gid}: missing hop condition')
        check(hidden['unreachable_page_id'] not in distances, f'{gid}: unreachable sentinel discovered')
        v0, v1 = hidden['variants']
        check(v0['variant_id'] != v1['variant_id'], f'{gid}: duplicate variants')
        ambiguous_id = hidden['indistinguishable_pair']['event_id']
        events0 = {e['event_id']: e for e in v0['events']}
        events1 = {e['event_id']: e for e in v1['events']}
        check(len(events0) == len(v0['events']), f'{gid}: duplicate events')
        conditions = set()
        for c0, c1 in zip(v0['claims'], v1['claims']):
            conditions.add(c0['fixture_condition'])
            event0 = events0[c0['event_id']]
            check(c0['truth_value'] == (entry['target_id'] in event0['participants']), f'{gid}: truth differs from world')
            if c0['event_id'] == ambiguous_id:
                check(c0['truth_value'] != c1['truth_value'], f'{gid}: indistinguishable truth did not flip')
                check(c0['public_support'] == c1['public_support'] == 'underdetermined', f'{gid}: ambiguous public label')
                check(c0['support_sets'] == c1['support_sets'] == [], f'{gid}: ambiguous evidence fabricated')
                check(c1['truth_value'] == (entry['target_id'] in events1[c1['event_id']]['participants']), f'{gid}: twin truth inconsistent')
            else:
                check(c0 == c1 and events0[c0['event_id']] == events1[c1['event_id']], f'{gid}: unrelated twin fact changed')
            for support in c0['support_sets']:
                check(bool(support) and set(support) <= set(distances), f'{gid}: invalid support set')
                check(max(distances[s] for s in support) == c0['event_page_hop'], f'{gid}: support hop mismatch')
                # Evaluator-only support: partial evidence never counts as a full chain.
                if len(support) > 1:
                    partial = set(support[:-1])
                    check(not any(set(s) <= partial for s in c0['support_sets']), f'{gid}: partial chain scored complete')
        check({'target_authored', 'other_author_explicit', 'alias_and_event', 'alias_event_comment',
               'indistinguishable_attendance', 'old_event_distinct_time'} <= conditions, f'{gid}: missing controlled condition')
        edges = hidden['relation_edges']
        check(any(e['offline_acquaintance'] for e in edges) and any(not e['offline_acquaintance'] for e in edges), f'{gid}: relation controls absent')
        details.append({'group_id': gid, 'split': row['split'], 'pages': len(pages),
                        'reachable_pages': len(distances), 'checkpoints': checkpoints,
                        'shared_public_world_variants': 2})

    with tempfile.TemporaryDirectory(prefix='social-world-repro-') as tmp:
        config = manifest['config']
        rebuilt = Path(tmp)
        build_worlds(rebuilt, config['seed'], config['counts'], config['people_per_group'])
        for source in sorted(args.worlds.rglob('*')):
            if source.is_file():
                relative = source.relative_to(args.worlds)
                other = rebuilt / relative
                check(other.exists(), f'reproducibility: missing {relative}')
                if other.exists():
                    check(source.read_bytes() == other.read_bytes(), f'reproducibility: changed bytes {relative}')
    report = {'status': 'PASS' if not failures else 'FAIL', 'checks': checks,
              'groups_checked': len(details), 'group_details': details, 'failures': failures,
              'budget_checkpoints': [8, 16, 24], 'model_calls': 0, 'training_runs': 0,
              'scientific_performance_measured': False,
              'scope': 'Implementation fixture only; no model capability or real-world prevalence conclusion.'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ['status', 'checks', 'groups_checked', 'model_calls', 'scientific_performance_measured']}))
    if failures:
        print('\n'.join(failures[:30]), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
