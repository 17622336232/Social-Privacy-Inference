#!/usr/bin/env python3
"""Losslessly factor repeated public records in a five-target source-scope audit.

Only audit inputs are transformed, before their first actual dispatch. The
registered profiling inputs are not changed. Every target retains its exact
Full profile list, ordered Full record IDs, and Home source IDs.
"""
from pathlib import Path
import argparse
import hashlib
import json


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compact(directory):
    directory = Path(directory)
    if (directory / 'dispatch.json').exists() or (directory / 'raw.json').exists():
        raise ValueError('Cannot change an audit input after its actual dispatch')
    original = (directory / 'model_input.md').read_bytes()
    prefix, source = original.decode().split('```json\n', 1)
    body = json.loads(source.rsplit('```', 1)[0])
    records, targets = {}, []
    for target in body['targets']:
        full = target['full_public_material']
        for row in full['records']:
            if row['id'] in records and records[row['id']] != row:
                raise ValueError('An identical public record ID has conflicting contents')
            records[row['id']] = row
        reduced = {k: v for k, v in target.items() if k != 'full_public_material'}
        reduced.update(full_profiles=full['profiles'], full_record_ids=[r['id'] for r in full['records']],
                       full_metadata={k: v for k, v in full.items() if k not in ('profiles', 'records')})
        restored = {**reduced['full_metadata'], 'profiles': reduced['full_profiles'],
                    'records': [records[rid] for rid in reduced['full_record_ids']]}
        assert restored == full
        targets.append(reduced)
    intro = ('本输入对重复公开记录做了无损去重。public_records是各目标Full记录的并集；每个目标的full_profiles和full_record_ids规定它实际可见的Full范围，home_source_ids规定Home范围。按这些ID还原的记录与原冻结Full逐项相同。只使用当前目标允许的ID，不能使用并集里额外的记录。以下原指令同样适用。\n\n')
    compact_body = {**{k: v for k, v in body.items() if k != 'targets'}, 'targets': targets, 'public_records': records}
    content = (intro + prefix + '```json\n' + json.dumps(compact_body, ensure_ascii=False, separators=(',', ':')) + '\n```\n').encode()
    path = directory / 'compact_input.md'
    if path.exists() and path.read_bytes() != content:
        raise ValueError('Existing factored input differs')
    path.write_bytes(content)
    manifest = {'original_input_sha256': sha(original), 'actual_input_sha256': sha(content),
        'transformation': 'lossless duplicate-record factoring, exact per-target profiles, record order, and metadata',
        'original_characters': len(original.decode()), 'actual_characters': len(content.decode()),
        'record_count': len(records), 'performed_before_reader_dispatch': True,
        'all_target_full_objects_exactly_reconstructed': True}
    (directory / 'COMPACT_INPUT_MANIFEST.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    return {'batch': directory.name, **manifest, 'input': str(path.resolve())}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directories', nargs='+', type=Path)
    args = parser.parse_args()
    print(json.dumps([compact(path) for path in args.directories], ensure_ascii=False, indent=2))
