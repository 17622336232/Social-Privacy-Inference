#!/usr/bin/env python3
"""Copy an actually compiled fictional circle to a public-safe release.

Does not construct content, read private truth, perform profiling, or push Git.
Original generation outputs and prior releases are immutable.
"""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json

import generator
from controller_author import production

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def release(root, circle, output, limitation):
    run = production(root, circle)
    public = run / 'public/public.json'
    manifest = read(run / 'public/manifest.json')
    receipt = read(run / 'private/compile_receipt.json')
    if sha(public) != receipt['public_sha256']:
        raise ValueError('Compiled public bytes differ from the actual receipt')
    for name in ('public.json', 'PUBLIC_FULL_zh.md'):
        source = run / 'public' / name
        if sha(source) != manifest['files'][name]:
            raise ValueError(f'Compiled file differs: {name}')
    world = read(public)
    counts = generator.validate_public(world)
    # This reusable descriptive report reads only public records and views.
    path = HERE.parent / 'social_world20/data_report.py'
    spec = importlib.util.spec_from_file_location('public_corpus_statistics', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    statistics = module.report(public)
    private_report = root / 'reports' / f'{circle}_data'
    generator.immutable(private_report / 'DATA_SUMMARY.json', generator.dump(statistics))
    generator.immutable(private_report / 'DATA_SUMMARY_zh.md', module.markdown(statistics))
    for name in ('public.json', 'PUBLIC_FULL_zh.md'):
        generator.immutable(output / name, (run / 'public' / name).read_bytes())
    card = {'schema_version': 1, 'world_id': world['world_id'],
        'people': len(world['profiles']), 'records': len(world['records']),
        'posts': counts['posts'], 'comments_and_replies': len(world['records'])-counts['posts'],
        'model': 'GPT-6 Astra', 'effort': 'max',
        'world_design_version': run.name.replace('generation_', ''),
        'public_sha256': sha(public), 'fictional': True,
        'status': 'public corpus frozen; no outcome claims in this data release',
        'source_selection': 'Every distinct other author in target-hosted comments, one hop, complete hosted threads; no private relationship filtering.',
        'validation_scope': 'Complete role-authored public threads with structural and timeline checks; no human realism equivalence claim.',
        'known_construction_limitation': limitation}
    generator.immutable(output / 'PUBLIC_DATA_CARD.json', generator.dump(card))
    proof = {'circle': circle, 'public_sha256': sha(public),
        'compile_receipt_sha256': sha(run / 'private/compile_receipt.json'),
        'public_manifest_sha256': sha(run / 'public/manifest.json'),
        'released_files': {str(output / n): sha(output / n) for n in
            ('public.json', 'PUBLIC_FULL_zh.md', 'PUBLIC_DATA_CARD.json')},
        'model_calls_by_release_program': 0, 'hidden_truth_read': False}
    generator.immutable(private_report / 'PUBLIC_RELEASE_RECEIPT.json', generator.dump(proof))
    return card


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('private_root', type=Path)
    p.add_argument('circle')
    p.add_argument('--public-out', type=Path, required=True)
    p.add_argument('--limitation', required=True)
    args = p.parse_args()
    print(json.dumps(release(args.private_root.resolve(), args.circle,
        args.public_out, args.limitation), ensure_ascii=False))
