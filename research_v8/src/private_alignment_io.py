"""Prepare/seal separate private validation, with no model calls or semantic repair."""
from __future__ import annotations
import argparse
import datetime as dt
import json
from pathlib import Path
from experiment_io import digest, write_new
from prepare_development_revision import _write_compact_new

ROOT = Path(__file__).resolve().parents[1]
CANONICAL = {'w15': 'data/authored/w15/revisions/receipt_completion',
             'w19': 'data/authored/w19/revisions/language_repair_01'}


def prepare(wid):
    assert wid in {f'w{i:02d}' for i in range(9, 25)}
    out = ROOT / 'annotations/v82_confirmation' / wid
    canonical = ROOT / CANONICAL.get(wid, f'data/authored/{wid}')
    paths = {
        'world': ROOT / f'data/public_packets/{wid}.json',
        'frozen_public_reference': out / 'public_reference.json',
        'public_reference_seal': out / 'public_reference.seal.json',
        'canonical_private_author_record': canonical / 'private.json',
        'frozen_life_agenda': ROOT / f'data/private_agenda/{wid}/private_life_agenda.json',
        'scene_bindings': ROOT / f'data/private_agenda/{wid}/private_scene_bindings.json',
        'original_schedule': ROOT / f'data/private_base/{wid}/schedule.json',
        'agenda_freeze': ROOT / f'data/private_agenda/{wid}/agenda_freeze.json',
        'author_plan_freeze': ROOT / f'data/authored/{wid}/plan.receipt.json',
        'canonical_compile_receipt': canonical / 'compile.receipt.json',
    }
    values = {k: json.loads(p.read_text()) for k, p in paths.items()}
    assert values['public_reference_seal']['output_sha256'] == digest(paths['frozen_public_reference'])
    packet = {'job_id': f'v82_private_alignment_{wid}', 'world_id': wid,
              'task_instructions': (ROOT / 'design/PRIVATE_ALIGNMENT_PROTOCOL_V82.txt').read_text(),
              'configured_model': 'gpt-6.1-sol', 'configured_reasoning': 'high',
              'input_provenance': {k: {'path': str(p.relative_to(ROOT)), 'sha256': digest(p)} for k, p in paths.items()},
              **values}
    path = out / 'alignment.private.input.json'; _write_compact_new(path, packet)
    write_new(out / 'alignment.prepared.private.json', {
        'prepared_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'input_sha256': digest(path), 'canonical_directory': str(canonical.relative_to(ROOT)),
        'scope': 'Private validation only; never a predictor, public annotator, or public release input.'})
    print(json.dumps({'input': str(path), 'bytes': path.stat().st_size,
                      'public_sources': len(values['world']['sources']),
                      'references': len(values['frozen_public_reference']['reference_atoms'])}))


def finish(wid):
    out = ROOT / 'annotations/v82_confirmation' / wid
    inp = out / 'alignment.private.input.json'; path = out / 'private_validation.json'
    packet = json.loads(inp.read_text()); result = json.loads(path.read_text())
    assert result['world_id'] == wid
    assert result['complete_public_packet_read'] and result['complete_private_packet_read']
    assert result['gate'] in {'ready', 'blocked'}
    expected = {r['id'] for r in packet['frozen_public_reference']['reference_atoms']}
    rows = result['reference_atom_alignment']
    assert len(rows) == len(expected) and {x['reference_id'] for x in rows} == expected
    assert all(x['alignment'] in {'confirmed', 'contradicted', 'undetermined'} for x in rows)
    assert result['gate'] != 'ready' or not any(i['severity'] == 'blocking' for i in result['issues'])
    for meta in packet['input_provenance'].values():
        assert digest(ROOT / meta['path']) == meta['sha256'], 'Changed input during validation'
    receipt = {'sealed_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
               'input_sha256': digest(inp), 'output_sha256': digest(path), 'world_id': wid,
               'reference_count': len(rows), 'gate': result['gate'],
               'alignment_counts': {k: sum(x['alignment'] == k for x in rows) for k in ['confirmed', 'contradicted', 'undetermined']},
               'schema_validated': True, 'input_hashes_unchanged': True,
               'scope': 'Coverage/schema/hash validation of independent model judgments, not human semantic validation.'}
    write_new(out / 'private_validation.seal.json', receipt)
    print(json.dumps(receipt))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('action', choices=['prepare', 'finish']); p.add_argument('world_id')
    a = p.parse_args(); (prepare if a.action == 'prepare' else finish)(a.world_id)
