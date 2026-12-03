"""Seal the selected, narrower confirmation before any held-out prediction."""
from __future__ import annotations
import argparse
import datetime as dt
import json
import os
import subprocess
from pathlib import Path
from experiment_io import digest, write_new
from frozen_pipeline import check_freeze
from source_graph_revision import object_digest
from evaluation_metrics import prepare_truth

ROOT = Path(__file__).resolve().parents[1]
WORLDS = [f'w{i:02d}' for i in range(9, 25)]
OUT = ROOT / 'experiments/v82_confirmation'


def freeze():
    selection = ROOT / 'experiments/v82_selection/freeze_receipt.json'
    check_freeze(selection)
    assert not list((ROOT / 'experiments/v82_confirmation_first').glob('*/raw.json'))
    decision = json.loads((OUT / 'decision_receipt.json').read_text())
    assert decision['selected_component'] == 'source_graph'
    result = json.loads((ROOT / 'reports/V82_SELECTION_RESULTS.json').read_text())
    assert result['selected_relation_component'] == 'source_graph'
    assert not result['eligible_structured_profile_candidates']
    structure_path = ROOT / 'design/STRUCTURAL_GENERATION_FREEZE_V82_w09_w24.json'
    structure = json.loads(structure_path.read_text())
    original_worlds = {w['world_id']: w for w in structure['worlds']}
    assert structure['model_predictions_run'] == 0 and structure['natural_language_authored'] is False
    paths = {selection, OUT / 'decision_receipt.json', structure_path,
             ROOT / 'design/CONFIRMATION_SCOPE_DECISION_V82.txt',
             ROOT / 'reports/V82_SELECTION_RESULTS.json',
             ROOT / 'src/prepare_confirmation_v82.py', ROOT / 'src/report_confirmation_v82.py'}
    worlds = []
    for wid in WORLDS:
        packet = ROOT / f'data/public_packets/{wid}.json'
        ann = ROOT / f'annotations/v82_confirmation/{wid}'
        ref = ann / 'public_reference.json'; refseal = ann / 'public_reference.seal.json'
        valid = ann / 'private_validation.json'; vseal = ann / 'private_validation.seal.json'
        r = json.loads(refseal.read_text()); v = json.loads(vseal.read_text())
        assert r['output_sha256'] == digest(ref) and v['output_sha256'] == digest(valid)
        assert v['gate'] == 'ready' and v['input_hashes_unchanged']
        authored_input = json.loads((ann / 'public_annotation.input.json').read_text())['world']
        assert authored_input == json.loads(packet.read_text()), f'{wid}: public packet changed after reference input'
        latent = ROOT / f'data/private_base/{wid}/latent_world.json'
        assert digest(latent) == original_worlds[wid]['files']['latent_world.json']['sha256'], 'Latent truth differs from pre-language structural freeze'
        truth_path = ROOT / f'data/evaluation/{wid}.private_relations.json'
        truth = prepare_truth(authored_input, json.loads(latent.read_text()))
        if truth_path.exists():
            assert json.loads(truth_path.read_text()) == truth
        else:
            write_new(truth_path, truth)
        worlds.append({'world_id': wid, 'packet': str(packet), 'packet_sha256': digest(packet),
                       'reference_sha256': digest(ref), 'private_validation_sha256': digest(valid),
                       'prelanguage_latent_sha256': digest(latent), 'private_relation_truth_sha256': digest(truth_path)})
        paths.update([packet, ref, refseal, valid, vseal, latent, truth_path])
    protocol = {'protocol_version': 'v82_acquaintance_confirmation_1',
                'worlds': worlds, 'selected_component': 'source_graph',
                'arms': ['direct', 'graph_prompt', 'source_graph'],
                'model': 'gpt-6.1-sol', 'reasoning': 'low', 'fork_turns': 'none',
                'selection_freeze_sha256': digest(selection),
                'primary_endpoint': 'raw macro-world AP, truth-defined positive worlds only',
                'comparisons': ['source_graph minus direct', 'source_graph minus graph_prompt'],
                'tests': 'two-sided exact paired world sign-flip; paired bootstrap 20000 repetitions, seed 20261203',
                'holm_family_size': 4, 'unexecuted_profile_placeholder_value': 1,
                'profile_confirmation': 'not advanced; incidental outputs preserved but not selected or graded',
                'all_prespecified_worlds_retained': True, 'all_acquired_sources_retained': True,
                'scope_decision': 'design/CONFIRMATION_SCOPE_DECISION_V82.txt'}
    write_new(OUT / 'protocol.json', protocol); paths.add(OUT / 'protocol.json')
    record = {'protocol_version': protocol['protocol_version'], 'protocol_sha256': object_digest(protocol),
              'frozen_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
              'confirmation_predictions_at_freeze': 0,
              'artifacts': [{'path': os.path.relpath(p, OUT), 'sha256': digest(p), 'bytes': p.stat().st_size} for p in sorted(paths)],
              'scope': 'Outer selected-component, complete public/reference and pre-prediction private-validation freeze; original candidate code remains under the selection freeze.'}
    write_new(OUT / 'freeze_receipt.json', record)
    print(json.dumps({'freeze': str(OUT / 'freeze_receipt.json'), 'sha256': digest(OUT / 'freeze_receipt.json'), 'worlds': len(worlds)}))


def prepare():
    freeze_path = OUT / 'freeze_receipt.json'
    check_freeze(freeze_path); check_freeze(ROOT / 'experiments/v82_selection/freeze_receipt.json')
    for wid in WORLDS:
        packet = ROOT / f'data/public_packets/{wid}.json'
        subprocess.run(['python', str(ROOT / 'src/frozen_pipeline.py'), 'first', '--freeze', str(freeze_path),
                        '--packet', str(packet), '--stage', 'v82_confirmation_first'], check=True, stdout=subprocess.DEVNULL)
        truth = prepare_truth(json.loads(packet.read_text()), json.loads((ROOT / f'data/private_base/{wid}/latent_world.json').read_text()))
        assert json.loads((ROOT / f'data/evaluation/{wid}.private_relations.json').read_text()) == truth
    print(json.dumps({'worlds_prepared': 16, 'predictor_jobs': 48, 'model_calls': 0,
                      'private_truth': 'Written only to evaluation sidecar, never to predictor input.'}))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('action', choices=['freeze', 'prepare']); a = p.parse_args()
    (freeze if a.action == 'freeze' else prepare)()
