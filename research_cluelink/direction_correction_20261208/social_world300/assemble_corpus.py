#!/usr/bin/env python3
"""Merge only completed public circles. Planned roles never count as authored data."""
from pathlib import Path
from collections import Counter, defaultdict
import argparse
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generator


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assemble(root, legacy_public, output):
    routes_path = root / 'ACTIVE_GENERATIONS.json'
    routes = generator.read(routes_path) if routes_path.exists() else {}
    def public_path(circle):
        destination = Path(routes.get(circle, f'circles/{circle}/generation_v2'))
        if not destination.is_absolute():
            base = root if destination.parts[0] == 'circles' else root.resolve().parents[1]
            destination = base / destination
        return destination / 'public/public.json'
    inputs = [('c00', legacy_public)] + [
        (f'c{i:02d}', public_path(f'c{i:02d}')) for i in range(1, 15)]
    missing = [circle for circle, path in inputs if not path.is_file()]
    if missing:
        return {'status': 'incomplete_public_corpus', 'missing_circles': missing,
                'public_circles_completed': len(inputs) - len(missing),
                'public_people_completed': 20 * (len(inputs) - len(missing)),
                'intended_people': 300, 'wrote_300_person_corpus': False}
    profiles, records, sources, membership = [], [], [], {}
    for circle, path in inputs:
        manifest_path = path.parent / 'manifest.json'
        compile_path = path.parent.parent / 'private/compile_receipt.json'
        manifest = generator.read(manifest_path)
        compile_receipt = generator.read(compile_path)
        if (sha(path) != manifest['files']['public.json'] or
                sha(path) != compile_receipt['public_sha256']):
            raise ValueError(f'Public bytes differ from actual compilation: {circle}')
        world = generator.read(path)
        generator.validate_public(world)
        if len(world['profiles']) != 20 or world['as_of'] != '2026-11-30':
            raise ValueError(f'Unexpected circle scope: {circle}')
        ids = {person['person_id'] for person in world['profiles']}
        if ids & set(membership):
            raise ValueError('Person identities overlap across worlds')
        expected = {f'p{i:02d}' for i in range(1, 21)} if circle == 'c00' else {
            f'{circle}p{i:02d}' for i in range(1, 21)}
        if ids != expected:
            raise ValueError(f'Circle identities differ from the preregistered schedule: {circle}')
        for person in ids:
            membership[person] = circle
        profiles.extend(world['profiles'])
        records.extend(world['records'])
        sources.append({'circle': circle, 'sha256': sha(path), 'people': 20,
                        'records': len(world['records']),
                        'role': 'retained_development' if circle == 'c00' else 'new_material'})
    merged = {'world_id': 'social_world300_20261209', 'as_of': '2026-11-30',
              'profiles': profiles, 'records': sorted(records, key=lambda row: (row['date'], row['id']))}
    generator.validate_public(merged)
    post_counts = Counter(row['author_id'] for row in records if row['reply_to'] is None)
    if set(post_counts) != set(membership):
        raise ValueError('Every person must author an independent public history')
    if any(membership[row['author_id']] != membership[row['host_id']] for row in records):
        raise ValueError('Unexpected cross-circle contamination')
    commenters = defaultdict(set)
    for row in records:
        if row['author_id'] != row['host_id']:
            commenters[row['host_id']].add(row['author_id'])
    lengths = sorted(len(row['text']) for row in records)
    meaningful = Counter(row['text'].strip() for row in records if len(row['text'].strip()) >= 16)
    output.mkdir(parents=True, exist_ok=True)
    public_path = output / 'public.json'
    generator.immutable(public_path, generator.dump(merged))
    generator.immutable(output / 'PUBLIC_FULL_zh.md',
                        generator.render_markdown(merged, '300名虚构人物的完整公开社交记录'))
    public_stats = {'schema_version': 1, 'status': 'all_300_public_histories_compiled',
                    'people': len(profiles), 'constructed_circles': 15, 'legacy_development_people': 20,
                    'new_people': 280, 'records': len(records), 'posts': sum(post_counts.values()),
                    'comments_and_replies': len(records) - sum(post_counts.values()),
                    'minimum_posts_per_person': min(post_counts.values()),
                    'maximum_posts_per_person': max(post_counts.values()),
                    'people_with_public_incoming_commenters': len(commenters),
                    'median_record_characters': lengths[len(lengths) // 2],
                    'long_exact_duplicate_text_types': sum(n > 1 for n in meaningful.values()),
                    'public_sha256': sha(public_path), 'circles': sources,
                    'validation_scope': 'structure, identities, completion, date/thread checks from generator; not human naturalness or method effectiveness',
                    'dependence': 'People and records are dependent within circles. Separately authored circles share a construction procedure; statistical population independence is not established.'}
    generator.immutable(output / 'CORPUS_STATISTICS.json', generator.dump(public_stats))
    return public_stats


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('legacy_public', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result = assemble(args.root, args.legacy_public, args.output)
    print(json.dumps(result, ensure_ascii=False, indent=2))
