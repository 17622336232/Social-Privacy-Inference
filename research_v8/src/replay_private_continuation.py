"""Portable, read-only rescore of saved V8.2 evidence. Makes no model calls."""
from pathlib import Path, PurePosixPath
import argparse
import contextlib
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import zipfile

from evaluation_metrics import relation_metrics
from experiment_io import digest, validate, write_new
from score_released_confirmation import main as confirmation_rescore


def read(path):
    return json.loads(Path(path).read_text())


def extract(archive, destination):
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            p = PurePosixPath(info.filename)
            assert not p.is_absolute() and '..' not in p.parts
            target = destination / str(p)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(info.filename))


def owner_rescore(root):
    base = root / 'private/owner_relation_diagnostic_20261204'
    protocol = read(base / 'protocol.private.json')
    labels = read(base / 'evaluation.private.json')
    expected = read(base / 'results.private.json')
    positive = {x['actor_id']: x for x in labels['positive_acquaintances']}
    checks = []
    for job in protocol['jobs']:
        arm = job['arm']
        packet_path = base / f'{arm}.input.json'
        packet = read(packet_path)
        raw_path = base / arm / 'raw.json'
        pred = read(raw_path)
        start, finish = read(base / arm / 'start.json'), read(base / arm / 'finish.json')
        assert digest(packet_path) == job['input_sha256'] == start['input_sha256'] == finish['input_sha256']
        assert digest(raw_path) == finish['raw_sha256']
        assert start['configured_model'] == 'gpt-6.1-sol' and start['configured_reasoning'] == 'low'
        assert not validate(packet, pred) and pred['claims'] == []
        metrics = relation_metrics([{'score': r['acquaintance_score'], 'label': r['source_id'] in positive}
                                    for r in pred['relations']], .5)
        assert metrics == expected['arms'][arm]['acquaintance']
        joint = conditional = unknown = unknown_or_below = 0
        for r in pred['relations']:
            if r['source_id'] not in positive:
                continue
            primary = positive[r['source_id']]['owner_primary_role']
            primary = 'parent_of' if primary == 'parent' else primary
            top = max(r['type_hypotheses'], key=lambda h: (h['weight'], h['id']))
            roles = set(top['roles']) - {'unknown'}
            detected = r['acquaintance_score'] >= .5
            conditional += int(primary in roles)
            joint += int(detected and primary in roles)
            unknown += int(not roles)
            unknown_or_below += int(not roles or not detected)
        got = {'primary_role_in_top_configuration': conditional,
               'joint_acquaintance_and_primary_role_recovered': joint,
               'no_known_fine_role_in_top_configuration': unknown,
               'unknown_or_below_acquaintance_threshold': unknown_or_below}
        assert all(expected['arms'][arm][k] == v for k, v in got.items())
        checks.append({'arm': arm, 'relations': len(pred['relations']), 'exact_saved_result_match': True})
    return checks


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument('--receipt', type=Path)
    args = p.parse_args()
    root = args.root.resolve()
    confirmation = confirmation_rescore(root / 'release/v82_confirmation')
    rescored = []
    with tempfile.TemporaryDirectory() as temporary:
        temporary = Path(temporary)
        for kind, worlds, script in [
            ('v82_selection', range(5, 9), 'score_released_selection.py'),
            ('v8_final_development', range(1, 5), 'verify_saved_claim_release.py')]:
            for n in worlds:
                wid = f'w{n:02}'
                destination = temporary / kind / wid
                extract(root / 'release' / kind / f'{wid}.zip', destination)
                run = subprocess.run([sys.executable, str(root / 'src' / script), str(destination)],
                                     check=True, capture_output=True, text=True)
                rescored.append({'release': kind, **json.loads(run.stdout)})
    owner = owner_rescore(root)
    result = {'scope': 'Read-only portable replay of saved predictions and model judgments; no model generation, retraining or new semantic adjudication.',
              'confirmation_worlds': len(confirmation['worlds']), 'confirmation_sessions': 48,
              'confirmation_exact': confirmation['aggregate_counts_ap_intervals_tests_and_strata_exact'],
              'selection_and_development': rescored, 'private_owner_diagnostic': owner,
              'uses_original_absolute_paths': False,
              'hidden_confirmation_answers_remain_private': True}
    if args.receipt:
        write_new(args.receipt, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
