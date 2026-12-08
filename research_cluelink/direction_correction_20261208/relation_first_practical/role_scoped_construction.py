#!/usr/bin/env python3
"""Prepare per-role writing inputs and collect a precommitted circle's three TSV rounds."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import longitudinal_construction as build
else:
    import longitudinal_construction as build

base = build.base
STAGES = tuple(stage for stage, _ in base.STAGES)
FEEDS = {'posts': 'public_posts.txt', 'comments': 'public_posts_and_comments.txt'}


def digest(body):
    return sha256(body).hexdigest()


def writer_inputs(destination, stage, packets, roster, drafts=None, feed=None):
    """Each role receives its own packet, its own earlier drafts, and one public feed."""
    files = {}
    for actor in roster:
        files[f'{actor}/knowledge.json'] = (packets / 'knowledge' / f'{actor}.json').read_bytes()
        for earlier in STAGES[:STAGES.index(stage)]:
            files[f'{actor}/{earlier}.tsv'] = (drafts / f'{actor}.{earlier}.tsv').read_bytes()
        if feed is not None:
            name, body = feed
            files[f'{actor}/{name}'] = body
    target = destination / 'inputs' / stage
    if target.exists() and any(p.is_symlink() or (p.is_file() and p.relative_to(target).as_posix() not in files)
                               for p in target.rglob('*')):
        raise FileExistsError(f'Unexpected content in writer inputs: {target}')
    build.publish(target, files)


def prepare(plan, destination):
    with TemporaryDirectory() as tmp:
        packets = Path(tmp) / 'packets'
        hashes = build.make_packets(plan, packets)
        writer_inputs(destination, 'posts', packets, hashes)
    return {'role_count': len(hashes), 'packet_sha256': hashes}


def public_feed(world):
    profiles = world['profiles']
    names = {p['person_id']: p['display_name'] for p in profiles}
    lines = ['公开账号与签名']
    for p in profiles:
        lines.append(f"{p['person_id']}　{p['display_name']}　{p['public_labels']['签名']}")
    lines.append('')
    children = defaultdict(list)
    for r in sorted(world['records'], key=lambda r: (r['date'], r['id'])):
        children[r['reply_to']].append(r)
    for root in children[None]:
        lines.append(f"{root['id']} | {root['date'][:16]} | {names[root['author_id']]} | {root['text']}")
        for c in children[root['id']]:
            lines.append(f"    {c['id']} → {root['id']} | {c['date'][:16]} | {names[c['author_id']]} | {c['text']}")
        lines.append('')
    return ('\n'.join(lines) + '\n').encode()


def read_handoff(inbox, actor, stage, earliest):
    stem = f'{actor}.{stage}'
    raw = (inbox / 'author_drafts' / f'{stem}.tsv').read_bytes()
    returned = (inbox / 'writer_returns' / f'{stem}.json').read_bytes()
    report = json.loads(returned)
    rows = [line.split('\t') for line in raw.decode('utf-8').splitlines()]
    if ((raw and not raw.endswith(b'\n')) or b'\r' in raw or
            any(len(row) != 3 or row[0] != f'{i:02}' or not all(x.strip() for x in row)
                for i, row in enumerate(rows, 1))):
        raise ValueError(f'Invalid TSV numbering or fields: {stem}')
    identity = report['writer_identity']
    expected = {'role': actor, 'stage': stage, 'model': 'gpt-6.2-astra', 'reasoning_effort': 'max',
                'context': 'none' if stage == 'posts' else 'resumed own prior writing identity',
                'rows_reported': len(rows), 'sha256_reported': digest(raw)}
    if not isinstance(identity, str) or not identity.strip() or any(report[k] != v for k, v in expected.items()):
        raise ValueError(f'Misbound writer receipt or changed draft: {stem}')
    completed = datetime.fromisoformat(report['reported_completion_utc'].replace('Z', '+00:00'))
    if completed.tzinfo is None or completed < earliest:
        raise ValueError(f'Writer completion precedes this round: {stem}')
    receipt = {'writer_identity': identity, 'model': report['model'], 'reasoning_effort': report['reasoning_effort'],
               'live_writer_return_sha256': digest(returned), 'raw_sha256': digest(raw), 'raw_rows': len(rows)}
    return raw, returned, receipt, completed


def check_archived_stage(inbox, stage, receipt, previous, completed):
    """Where original release receipts exist, bind the replay to those actual releases."""
    directory = inbox / 'stage_receipts'
    if not directory.exists():
        return None, completed
    path = directory / f'{stage}.json'
    original = base.load(path)
    if (original['parent_stage_sha256'] != previous or set(original['authors']) != set(receipt['authors']) or
            any(original[k] != receipt[k] for k in ('stage', 'returned_records', 'public_transcript_sha256'))):
        raise ValueError(f'Archived stage or public feed differs: {stage}')
    for actor, fields in receipt['authors'].items():
        if any(original['authors'][actor][k] != v for k, v in fields.items()):
            raise ValueError(f'Archived handoff differs: {actor}.{stage}')
    closed = datetime.fromisoformat(original['archived_utc'])
    if closed.tzinfo is None or closed < completed:
        raise ValueError(f'Archived stage predates its handoffs: {stage}')
    return base.digest(path), closed


def check_views(world):
    counts = {}
    for profile in world['profiles']:
        actor = profile['person_id']
        home = base.study.view(world, actor, 'home')
        hosted = [r for r in world['records'] if r['host_id'] == actor]
        authors = {r['author_id'] for r in hosted} | {actor}
        expected_profiles = [dict(p, public_labels=p['public_labels'] if p['person_id'] == actor else {})
                             for p in world['profiles'] if p['person_id'] in authors]
        if home['records'] != hosted or home['profiles'] != expected_profiles:
            raise ValueError(f'Home differs from complete hosted threads: {actor}')
        if base.study.view(world, actor, 'full') != world:
            raise ValueError(f'Full differs from the shared public snapshot: {actor}')
        counts[actor] = len(hosted)
    return counts


def record_sources(world, receipts):
    by_id = {r['id']: r for r in world['records']}
    result = []
    for r in world['records']:
        actor = r['author_id']
        suffix = r['id'][len(actor) + 1:]
        stage = build.STAGE[suffix[0]]
        report = receipts[stage]['authors'][actor]
        chain, parent = [], r['reply_to']
        while parent is not None:
            chain.append(parent)
            parent = by_id[parent]['reply_to']
        result.append({'id': r['id'], 'author': actor, 'writer_identity': report['writer_identity'],
                       'local_packet_sha256': report['role_packet_sha256'], 'public_thread_ancestors': chain[::-1],
                       'stage': stage, 'raw_file': f'{actor}.{stage}.tsv', 'raw_line': int(suffix[1:]),
                       'raw_sha256': report['raw_sha256'], 'writer_return_sha256': report['live_writer_return_sha256'],
                       'public_input_sha256': receipts[stage]['public_input_sha256']})
    return result


def collect(world_dir, destination, through='replies', inbox=None):
    inbox = world_dir if inbox is None else inbox
    reg_path = world_dir / 'PRECOMMIT.json'
    reg = base.load(reg_path)
    seal = base.load(world_dir / 'PRECOMMIT_RECEIPT.json')
    plan = world_dir / 'world_plan_private.json'
    if seal['precommit_sha256'] != base.digest(reg_path) or reg['world_plan_sha256'] != base.digest(plan):
        raise ValueError('Changed world plan or precommitment')
    roster = reg['roster']
    build.check_roster(roster)
    earliest = datetime.fromisoformat(seal['created_utc'])
    previous, original_previous, previous_feed = None, None, None
    identities, receipts = {}, {}
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        packets, drafts = work / 'packets', work / 'drafts'
        build.make_packets(plan, packets)
        profiles = build.read_profiles(packets, reg)
        writer_inputs(destination, 'posts', packets, roster)
        drafts.mkdir()
        for actor in roster:
            for stage in STAGES:
                (drafts / f'{actor}.{stage}.tsv').touch()
        for index, stage in enumerate(STAGES[:STAGES.index(through) + 1]):
            authors, completed, archive = {}, [], {}
            for folder, ext in [('author_drafts', 'tsv'), ('writer_returns', 'json')]:
                names = {p.name for p in (inbox / folder).glob(f'*.{stage}.{ext}')}
                if names != {f'{a}.{stage}.{ext}' for a in roster}:
                    raise ValueError(f'Incomplete or additional {stage} submissions in {inbox / folder}')
            for actor in roster:
                raw, returned, authors[actor], finished = read_handoff(inbox, actor, stage, earliest)
                authors[actor]['role_packet_sha256'] = reg['packet_sha256'][actor]
                completed.append(finished)
                name = f'{actor}.{stage}'
                (drafts / f'{name}.tsv').write_bytes(raw)
                archive[f'author_drafts/{name}.tsv'] = raw
                archive[f'writer_returns/{name}.json'] = returned
            writers = {a: r['writer_identity'] for a, r in authors.items()}
            if len(set(writers.values())) != len(roster) or (index and identities != writers):
                raise ValueError(f'Writer identity reused across roles or switched between rounds: {stage}')
            identities = writers
            world = {'world_id': reg['world_id'], 'as_of': reg['as_of'], 'profiles': profiles,
                     'records': build.compile_records(roster, drafts)}
            base.study.validate_world(world)
            feed = public_feed(world) if stage in FEEDS else None
            receipt = {'stage': stage, 'precommit_sha256': seal['precommit_sha256'], 'parent_stage_sha256': previous,
                       'public_input_sha256': previous_feed, 'public_transcript_sha256': digest(feed) if feed else None,
                       'authors': authors, 'returned_records': sum(r['raw_rows'] for r in authors.values())}
            original_previous, earliest = check_archived_stage(inbox, stage, receipt, original_previous, max(completed))
            if original_previous:
                receipt['original_stage_receipt_sha256'] = original_previous
            receipts[stage] = receipt
            archive['receipt.json'] = build.json_bytes(receipt)
            if feed is not None:
                archive[FEEDS[stage]] = feed
            build.publish(destination / 'receipts' / stage, archive)
            previous, previous_feed = digest(archive['receipt.json']), receipt['public_transcript_sha256']
            if feed is not None:
                writer_inputs(destination, STAGES[index + 1], packets, roster, drafts, (FEEDS[stage], feed))
        summary = {'world_id': reg['world_id'], 'stage_counts': {s: r['returned_records'] for s, r in receipts.items()}}
        if through == 'replies':
            emitted = work / 'public'
            summary.update(build.assemble(world_dir, packets, drafts, emitted))
            final = base.load(emitted / 'public.json')
            summary['home_records'] = check_views(final)
            summary['reading_copy_sha256'] = base.digest(emitted / 'PUBLIC_FULL_zh.md')
            sources = {**summary, 'final_stage_receipt_sha256': previous, 'author_input_manifest': record_sources(final, receipts)}
            build.publish(destination / 'sources', {'records.json': build.json_bytes(sources)})
            build.publish(destination / 'public', {p.name: p.read_bytes() for p in emitted.iterdir()})
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    first = actions.add_parser('prepare', help='prepare role-specific first-round inputs from a private plan')
    first.add_argument('plan', type=Path)
    later = actions.add_parser('collect', help='collect through this round and prepare the next public inputs')
    later.add_argument('world_dir', type=Path)
    later.add_argument('--through', choices=STAGES, default='replies')
    later.add_argument('--inbox', type=Path, help='directory containing author_drafts/ and writer_returns/ (default: world_dir)')
    for action in (first, later):
        action.add_argument('destination', type=Path)
    args = parser.parse_args()
    result = prepare(args.plan, args.destination) if args.action == 'prepare' else collect(
        args.world_dir, args.destination, args.through, args.inbox)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
