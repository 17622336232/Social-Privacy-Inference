"""Reproduce deterministic development metrics from the published archive.

No model is called. Public-support judgments are explicitly saved inputs.
"""
from __future__ import annotations
import argparse
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
from claim_audit_io import score
from evaluation_metrics import match_relations


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('release_dir', type=Path)
    args = parser.parse_args()
    root = args.release_dir
    manifest = json.loads((root/'manifest.json').read_text())
    for entry in manifest['files']:
        actual = hashlib.sha256((root/entry['path']).read_bytes()).hexdigest()
        assert actual == entry['sha256'], entry['path']
    relationships = {}
    profiles = {}
    for wid in manifest['worlds']:
        truth = json.loads((root/wid/'released_relation_labels.json').read_text())
        for path in sorted((root/wid/'first_pass').glob('*.json')):
            metrics = match_relations(json.loads(path.read_text()), truth)
            relationships.setdefault(path.stem, []).append(metrics['relationship'])
        aud = root/wid/'shared_policy_audit'
        with tempfile.TemporaryDirectory() as td:
            output = Path(td)/'scored.json'
            with contextlib.redirect_stdout(io.StringIO()):
                score(SimpleNamespace(input=aud/'audit.input.json', mapping=aud/'released_method_mapping.json',
                                      audit=aud/'audit.json', output=output))
            actual = json.loads(output.read_text())
            expected = json.loads((aud/'scores.json').read_text())
            assert actual == expected, f'{wid}: saved-audit scoring changed'
        for arm, result in actual['arms'].items():
            profiles.setdefault(arm, []).append(result)
    result = {'manifest_hashes_verified': len(manifest['files']),
              'saved_audit_scores_reproduced': len(manifest['worlds']),
              'relation_macro_world_ap': {arm: sum(x['ap'] for x in rows)/len(rows) for arm, rows in relationships.items()},
              'profiles': {arm: {'C': sum(x['C'] for x in rows), 'E': sum(x['E'] for x in rows),
                                 'mean_U': sum(x['utility'] for x in rows)/len(rows),
                                 'reference_covered': sum(x['reference_covered'] for x in rows)}
                           for arm, rows in profiles.items()},
              'scope': 'Exact deterministic rescoring of saved development predictions and model judgments; no fresh inference'}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
