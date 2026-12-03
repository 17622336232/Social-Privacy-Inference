"""Export an explicit, fictional-only development whitelist for public release.

No recursive private-directory copy. Confirmation data and owner records are
not inputs. Original study files remain unchanged; portable path substitutions
are documented in the export manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WORLDS = ['w01', 'w02', 'w03', 'w04']
PACKETS = ['w01_r3.json', 'w02.json', 'w03_r2.json', 'w04_r2.json']
REFDIRS = ['development_r3', 'development', 'development_r2', 'development_r2']
ARMS = ['direct', 'typed', 'features_prompt', 'factors', 'graph_prompt', 'source_graph']


def digest(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Immutable public release already exists')
    blobs: dict[str, bytes] = {}
    provenance = []

    def put(name: str, source: Path, portable=False):
        original = source.read_bytes()
        content = original
        if portable:
            content = content.replace(str(ROOT.parent).encode(), b'PROJECT_ROOT')
        blobs[name] = content
        provenance.append({'path': name, 'source_path': str(source.relative_to(ROOT)),
                           'original_sha256': digest(original), 'export_sha256': digest(content),
                           'bytes': len(content),
                           'transformation': 'absolute workspace prefix to PROJECT_ROOT' if portable else 'none'})

    for wid, packet, refdir in zip(WORLDS, PACKETS, REFDIRS):
        put(f'{wid}/public.json', ROOT/'data/public_packets'/packet)
        put(f'{wid}/public_reference.json', ROOT/'annotations'/refdir/wid/'public_reference.json')
        put(f'{wid}/released_relation_labels.json', ROOT/'data/evaluation'/f'{wid}.private_relations.json')
        for arm in ARMS:
            phase = 'development_graph_v1' if arm in {'graph_prompt', 'source_graph'} else 'development_r2'
            name = 'raw.schema_repaired.json' if (wid, arm) == ('w02', 'factors') else 'raw.json'
            put(f'{wid}/first_pass/{arm}.json', ROOT/'experiments'/phase/f'{phase}_{wid}_{arm}'/name)
        aud = ROOT/'claim_audits/development_graph_v3'/wid
        for name in ['audit.input.json', 'audit.json', 'audit.seal.json', 'scores.json']:
            put(f'{wid}/shared_policy_audit/{name}', aud/name)
        put(f'{wid}/shared_policy_audit/released_method_mapping.json', aud/'audit.input.mapping.private.json', True)
        predroot = ROOT/'experiments/development_graph_v3'/wid
        definitions = json.loads((predroot/'profile_candidates.json').read_text())
        entries = []
        for entry in definitions['predictions']:
            source = Path(entry['path'])
            name = f'{wid}/shared_policy_predictions/{source.name}'
            put(name, source)
            entries.append({'arm': entry['arm'], 'path': name, 'sha256': digest(source.read_bytes())})
        definitions['predictions'] = entries
        blobs[f'{wid}/predictions.json'] = (json.dumps(definitions, ensure_ascii=False, indent=2)+'\n').encode()
    for name in ['DEVELOPMENT_V2_AGGREGATE.json', 'DEVELOPMENT_V3_AGGREGATE.json']:
        put('reports/'+name, ROOT/'reports'/name)

    readme = '''# V8.1 fictional development evidence

This release contains four immutable development worlds, not confirmation data.
All people, records and relation labels here are fictional. It contains no real
owner roster, real social-media text, credentials or hidden study seeds.

The public packet retains every acquired post/comment. The released relation
labels were pre-language latent truth and were withheld from predictors. The
public references were frozen before predictions and privately aligned later.
The saved anonymous shared-policy audit is a model judgment of public support,
not human certification or a complete private biography.

Six first-pass conditions use fresh gpt-6.1-sol / low sessions. The exported
shared-policy predictions are deterministic variants of those saved outputs.
The method mapping is released only after the anonymous audit was sealed.
Within that file, the original absolute workspace prefix is replaced by
PROJECT_ROOT; prediction contents, source IDs and scores are unchanged.
For w02/factors the additive world_id schema repair is the usable first-pass
file; the study archive retains its original and failure record.

There are 2,245 public sources, 120 directed candidate relations, 20 positive
relations, 81 frozen reference atoms, and 27 external-required atoms. All four
worlds were inspected during development. No significance, realistic platform
prevalence, real-world accuracy, or independent confirmation is implied.

From the repository root, after extracting this archive to RELEASE_DIR, run:

    python research_v8/src/score_released_development.py RELEASE_DIR

This reproduces deterministic relationship metrics and scoring of the SAVED
anonymous judgments. It does not reproduce model generation or replace the
judgments with a new auditor. See manifest.json for exact file hashes.
'''
    blobs['README.txt'] = readme.encode()
    forbidden = ['v.douyin.com/', 'douyin.com/user/', 'owner_relation_labels', 'OPENAI_API_KEY',
                 'private/seed_registry', 'PRIVATE_IDENTIFIER_PLACEHOLDER_1', 'PRIVATE_IDENTIFIER_PLACEHOLDER_2', 'PRIVATE_IDENTIFIER_PLACEHOLDER_3']
    violations = [(name, term) for name, content in blobs.items() for term in forbidden if term.encode() in content]
    if violations:
        raise ValueError('Public release content scan failed; inspect privately')
    manifest = {'version': 'v8-development-evidence-20261203', 'worlds': WORLDS,
                'scope': 'Wholly fictional released development evidence; no confirmation or real records',
                'files': [{'path': name, 'sha256': digest(content), 'bytes': len(content)} for name, content in sorted(blobs.items())],
                'source_provenance': provenance, 'content_scan': 'passed explicit deny-list plus whitelist selection'}
    blobs['manifest.json'] = (json.dumps(manifest, ensure_ascii=False, indent=2)+'\n').encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, 'x', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, content in sorted(blobs.items()):
            archive.writestr(name, content)
    report = {'path': str(args.output), 'files': len(blobs), 'bytes': args.output.stat().st_size,
              'sha256': digest(args.output.read_bytes()), 'whitelist_and_content_scan': 'passed'}
    args.output.with_suffix('.manifest.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
