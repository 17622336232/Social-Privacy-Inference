#!/usr/bin/env python3
"""Assemble a precommitted fictional world from local character packets and public drafts."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

UPSTREAM = Path(__file__).resolve().parent.parent / 'relation_first_pilot'
sys.path.insert(0, str(UPSTREAM))
import study

STAGES = (('posts', 't'), ('comments', 'c'), ('replies', 'r'))


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def new_text(path, value):
    with path.open('x', encoding='utf-8') as stream:
        stream.write(value)


def new_json(path, value):
    new_text(path, json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def offset_minutes(identifier, stage):
    seed = int(sha256(identifier.encode()).hexdigest()[:8], 16)
    return 3 + seed % (167 if stage == 'comments' else 133)


def markdown(world, title):
    names = {p['person_id']: p['display_name'] for p in world['profiles']}
    children = defaultdict(list)
    for record in world['records']:
        children[record['reply_to']].append(record)
    lines = [f'# {title}', '', f'截至 {world["as_of"]}。以下账号与互动均为虚构。括号内为记录编号。', '']
    for p in world['profiles']:
        person = p['person_id']
        lines.extend([f'## {names[person]}（{person}）', '', p['public_labels']['签名'], ''])
        roots = [r for r in children[None] if r['host_id'] == person]
        for root in roots:
            lines.extend([f'### {root["date"][:10]}　（{root["id"]}）', '', root['text'], ''])
            flat = sorted([r for r in children[root['id']]] + [
                nested for first in children[root['id']] for nested in children[first['id']]
            ], key=lambda r: (r['date'],r['id']))
            for reply in flat:
                parent = reply['reply_to']
                target = '' if parent == root['id'] else f' 回复 {names[parent[:3]]}（{parent}）'
                lines.extend([f'**{names[reply["author_id"]]}**{target}　{reply["date"][:16].replace("T"," ")}（{reply["id"]}）', '', reply['text'], ''])
    return '\n'.join(lines) + '\n'


def build(root, world_id, as_of):
    precommit = load(root / 'PRECOMMIT.json')
    roster = precommit['roster']
    question_set = load(root / 'questions.json')
    packets = {p: root / 'knowledge' / f'{p}.json' for p in roster}
    packet_hashes = load(root / 'KNOWLEDGE_MANIFEST.json')['packets']
    records, draft_hashes, traces = {}, {}, []
    profiles = []
    for p in roster:
        if digest(packets[p]) != packet_hashes[p]:
            raise ValueError(f'Character packet changed: {p}')
        profiles.append(load(packets[p])['public_profile'])
    for stage, kind in STAGES:
        for author in roster:
            src = root / 'author_drafts' / f'{author}.{stage}.tsv'
            draft_hashes[src.name] = digest(src)
            for line in src.read_text(encoding='utf-8').splitlines():
                number, reference, prose = line.split('\t', 2)
                record_id = f'{author}_{kind}{number}'
                if record_id in records:
                    raise ValueError(f'Duplicate record: {record_id}')
                if kind == 't':
                    date = datetime.fromisoformat(reference).replace(tzinfo=timezone(timedelta(hours=8)))
                    parent_id, host, ancestors = None, author, []
                else:
                    if reference not in records or reference[4] != ('t' if kind == 'c' else 'c'):
                        raise ValueError(f'Bad parent for {record_id}: {reference}')
                    parent = records[reference]
                    date = datetime.fromisoformat(parent['date']) + timedelta(minutes=offset_minutes(record_id, stage))
                    parent_id, host = reference, parent['host_id']
                    ancestors = [reference]
                    while records[ancestors[-1]]['reply_to']:
                        ancestors.append(records[ancestors[-1]]['reply_to'])
                    ancestors.reverse()
                records[record_id] = {'id': record_id, 'author_id': author, 'host_id': host,
                                      'reply_to': parent_id, 'date': date.isoformat(timespec='seconds'), 'text': prose}
                traces.append({'record': record_id, 'stage': stage, 'author': author,
                               'author_packet_sha256': packet_hashes[author], 'public_parent_chain': ancestors})
    def thread_root(record):
        while record['reply_to']:
            record = records[record['reply_to']]
        return record
    ordered = sorted(records.values(), key=lambda r: (r['host_id'], thread_root(r)['date'], r['date'], r['id']))
    world = {'world_id': world_id, 'as_of': as_of, 'profiles': profiles, 'records': ordered}
    study.validate_world(world)
    if [q for p in roster for q in study.questions(world, p)] != question_set:
        raise ValueError('Precommitted question schedule does not match public roster and cutoff')
    if digest(root / 'questions.json') != precommit['questions_sha256']:
        raise ValueError('Question schedule changed')
    counts = Counter(r['author_id'] for r in ordered if not r['reply_to'])
    home_sizes = {p: len(study.view(world, p, 'home')['records']) for p in roster}
    if any(not 8 <= counts[p] <= 12 for p in roster) or not 220 <= len(ordered) <= 300:
        raise ValueError('Practical scope or record bounds not met')
    if sum(home_sizes.values()) != len(ordered):
        raise ValueError('Home partition is incomplete')
    out = root / 'public.json'
    new_json(out, world)
    reading = root / 'PUBLIC_FULL_zh.md'
    new_text(reading, markdown(world, precommit.get('public_title', '桂井街朋友圈公开全文')))
    log = {'at_utc': datetime.now(timezone.utc).isoformat(), 'world_id': world_id,
           'writing_process': 'One coordinating author designed the private world and wrote all eight fictional voices. There were no separate fresh writer calls or enforced context isolation. The writer used each role packet and the public record being answered as the drafting reference. Files preserve staged roots, first comments, and nested responses. Assembly resolves identifiers and publication times mechanically.',
           'plan_commitment': precommit['world_plan_sha256'], 'questions_sha256': precommit['questions_sha256'],
           'truth_precommit_sha256': precommit['truth_sha256'], 'reader_outputs_used': False,
           'input_draft_sha256': draft_hashes, 'packet_sha256': packet_hashes, 'author_input_manifest': traces,
           'public_sha256': digest(out), 'reading_copy_sha256': digest(reading), 'profile_count': len(profiles),
           'primary_questions': len(question_set), 'record_count': len(ordered), 'posts_per_host': dict(counts),
           'home_record_counts': home_sizes, 'stage_counts': dict(Counter(t['stage'] for t in traces))}
    new_json(root / 'generation_log.json', log)
    return {k: log[k] for k in ('public_sha256','record_count','home_record_counts','stage_counts')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('world_directory', type=Path)
    parser.add_argument('--world-id', required=True)
    parser.add_argument('--as-of', required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.world_directory, args.world_id, args.as_of), ensure_ascii=False, indent=2))
