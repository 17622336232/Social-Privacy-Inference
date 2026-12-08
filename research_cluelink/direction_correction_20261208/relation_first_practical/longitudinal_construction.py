#!/usr/bin/env python3
"""Build local character packets and assemble phased drafts for precommitted longitudinal circles.

packets PLAN OUT writes knowledge/<person>.json and a packet hash manifest.
Events may provide shared local_memory and optional private_notes keyed by account.
Only the permitted common memory and that account's own note enter its packet.
assemble WORLD PACKETS DRAFTS OUT reads the sealed world inputs and author TSVs,
then writes public.json and PUBLIC_FULL_zh.md. Each TSV row is a per-author
number, a local ISO date (posts) or public parent ID (comments/replies), and text.
recover-drafts PUBLIC OUT exports those canonical TSVs from an assembled circle.

All destinations may be reused for identical output. Each command publishes its
files together. Run it in another directory when verifying a sealed circle.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import construction as base
else:
    import construction as base

LOCAL = timezone(timedelta(hours=8))
STAGE = {kind: stage for stage, kind in base.STAGES}


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()


def publish(destination, files):
    """Make the requested tree visible only after each file has been written."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temporary:
        ready = Path(temporary) / 'ready'
        ready.mkdir()
        for relative, body in files.items():
            target = ready / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
        if not destination.exists():
            try:
                ready.rename(destination)
                return
            except OSError:
                if not destination.exists():
                    raise
        for relative, expected in files.items():
            target = destination / relative
            if not target.is_file() or target.read_bytes() != expected:
                raise FileExistsError(f'Conflicting or incomplete output: {target}')


def check_roster(roster):
    for person in roster:
        if not isinstance(person, str) or Path(person).parts != (person,) or person == '..':
            raise ValueError(f'Invalid account filename: {person!r}')


def shared_memories(events, person):
    memories = []
    for event in events:
        if person not in event['accounts']:
            continue
        memory = event.get('local_memory', '')
        personal = event.get('private_notes', {}).get(person)
        if personal:
            memory = '\n'.join(part for part in (memory, personal) if part)
        memories.append({'id': event['id'], 'accounts': event['accounts'], 'local_memory': memory})
    return memories


def make_packets(plan_file, destination):
    plan = base.load(plan_file)
    roster = plan['people']
    check_roster(roster)
    if any(set(event['accounts']) - roster.keys() or set(event.get('private_notes', {})) - set(event['accounts'])
           for event in plan['events']):
        raise ValueError('Shared event contains an account outside the plan')
    files, hashes = {}, {}
    for person, character in roster.items():
        profile = character['public_profile']
        if profile['person_id'] != person or set(character['own']) != set(base.study.FIELDS):
            raise ValueError(f'Incomplete or misbound planned character: {person}')
        packet = {
            'account': person, 'public_profile': profile, 'own_facts': character['own'],
            'own_details': character['stages'], 'voice': character['voice'],
            'shared_experiences': shared_memories(plan['events'], person),
        }
        data = json_bytes(packet)
        files[f'knowledge/{person}.json'] = data
        hashes[person] = sha256(data).hexdigest()
    files['KNOWLEDGE_MANIFEST.json'] = json_bytes({'packets': hashes})
    publish(destination, files)
    return hashes


def read_profiles(directory, registration):
    manifest = base.load(directory / 'KNOWLEDGE_MANIFEST.json')['packets']
    if manifest != registration['packet_sha256'] or set(manifest) != set(registration['roster']):
        raise ValueError('Character packets differ from registration')
    profiles = []
    for person in registration['roster']:
        path = directory / 'knowledge' / f'{person}.json'
        if base.digest(path) != manifest[person]:
            raise ValueError(f'Character packet changed: {person}')
        profiles.append(base.load(path)['public_profile'])
    return profiles


def compile_records(roster, drafts):
    records, root_dates = {}, {}
    for stage, kind in base.STAGES:
        for author in roster:
            source = drafts / f'{author}.{stage}.tsv'
            for line in source.read_text(encoding='utf-8').splitlines():
                number, reference, text = line.split('\t', 2)
                ident = f'{author}_{kind}{number}'
                if ident in records or not number.isascii() or not number.isdecimal():
                    raise ValueError(f'Invalid or duplicate per-author number: {ident}')
                if kind == 't':
                    date = datetime.fromisoformat(reference)
                    date = date.replace(tzinfo=LOCAL) if date.tzinfo is None else date.astimezone(LOCAL)
                    parent_id, host, root = None, author, date.isoformat(timespec='seconds')
                else:
                    parent = records.get(reference)
                    parent_kind = 't' if kind == 'c' else 'c'
                    if parent is None or not reference.startswith(f"{parent['author_id']}_{parent_kind}"):
                        raise ValueError(f'Unknown parent or wrong layer for {ident}: {reference}')
                    date = datetime.fromisoformat(parent['date']) + timedelta(minutes=base.offset_minutes(ident, stage))
                    parent_id, host, root = reference, parent['host_id'], root_dates[reference]
                records[ident] = {
                    'id': ident, 'author_id': author, 'host_id': host, 'reply_to': parent_id,
                    'date': date.isoformat(timespec='seconds'), 'text': text,
                }
                root_dates[ident] = root
    return sorted(records.values(), key=lambda r: (r['host_id'], root_dates[r['id']], r['date'], r['id']))


def assemble(world_dir, packet_dir, drafts, destination):
    registration = base.load(world_dir / 'PRECOMMIT.json')
    for filename, key in [('world_plan_private.json', 'world_plan_sha256'), ('questions.json', 'questions_sha256'),
                          ('truth.json', 'truth_sha256'), ('aliases.json', 'aliases_sha256')]:
        if base.digest(world_dir / filename) != registration[key]:
            raise ValueError(f'Precommitted input changed: {filename}')
    roster = registration['roster']
    check_roster(roster)
    world = {
        'world_id': registration['world_id'], 'as_of': registration['as_of'],
        'profiles': read_profiles(packet_dir, registration), 'records': compile_records(roster, drafts),
    }
    base.study.validate_world(world)
    questions = [q for person in roster for q in base.study.questions(world, person)]
    if questions != base.load(world_dir / 'questions.json'):
        raise ValueError('Registered questions disagree with public roster or cutoff')
    records = world['records']
    roots = Counter(r['host_id'] for r in records if r['reply_to'] is None)
    lower, upper = registration['scope']['roots_per_host']
    if any(not lower <= roots[p] <= upper for p in roster):
        raise ValueError('Root-post count outside the registered per-host scope')
    lower, upper = registration['scope']['total_records']
    if not lower <= len(records) <= upper:
        raise ValueError('Public record count outside the registered scope')
    public = json_bytes(world)
    markdown = base.markdown(world, registration['public_title']).encode()
    publish(destination, {'public.json': public, 'PUBLIC_FULL_zh.md': markdown})
    return {'records': len(records), 'roots_per_host': dict(roots), 'public_sha256': sha256(public).hexdigest()}


def recover_drafts(public_file, destination):
    """Recover canonical number/date-or-parent/text rows in per-author order."""
    world = base.load(public_file)
    base.study.validate_world(world)
    check_roster(p['person_id'] for p in world['profiles'])
    rows = defaultdict(list)
    for record in world['records']:
        author = record['author_id']
        prefix = f'{author}_'
        if not record['id'].startswith(prefix):
            raise ValueError(f"Record ID does not match its author: {record['id']}")
        suffix = record['id'][len(prefix):]
        kind, number = suffix[:1], suffix[1:]
        if kind not in STAGE or not number.isascii() or not number.isdecimal():
            raise ValueError(f"Unrecognized record numbering: {record['id']}")
        reference = record['reply_to']
        if reference is None:
            date = datetime.fromisoformat(record['date']).astimezone(LOCAL).replace(tzinfo=None)
            reference = date.isoformat(timespec='seconds' if date.second else 'minutes')
        body = f"{number}\t{reference}\t{record['text']}\n"
        rows[author, STAGE[kind]].append((int(number), body))
    files = {}
    for profile in world['profiles']:
        author = profile['person_id']
        for stage, _ in base.STAGES:
            name = f'{author}.{stage}.tsv'
            files[name] = ''.join(body for _, body in sorted(rows[author, stage])).encode()
    publish(destination, files)
    return {name: sha256(data).hexdigest() for name, data in files.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    actions = parser.add_subparsers(dest='command', required=True)
    commands = {
        'packets': (make_packets, ('plan', 'destination')),
        'assemble': (assemble, ('world_dir', 'packet_dir', 'drafts', 'destination')),
        'recover-drafts': (recover_drafts, ('public', 'destination')),
    }
    for name, (_, params) in commands.items():
        action = actions.add_parser(name)
        for param in params:
            action.add_argument(param, type=Path)
    args = parser.parse_args()
    function, params = commands[args.command]
    result = function(*(getattr(args, name) for name in params))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
