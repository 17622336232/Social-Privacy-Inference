"""Summarize completed model audits without releasing private truth records.

This is descriptive reporting only. It does not edit public data, references,
predictor inputs, labels, or either frozen experimental protocol.
"""
from __future__ import annotations
import collections
import datetime as dt
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    inventory = json.loads((ROOT / 'reports/COMPLETE_CORPUS_V82_INVENTORY.json').read_text())
    refs = json.loads((ROOT / 'reports/COMPLETE_PUBLIC_REFERENCE_INVENTORY_V82.json').read_text())
    worlds = []
    total = collections.Counter()
    for i in range(1, 25):
        wid = f'w{i:02d}'
        stage = {1: 'development_r3', 2: 'development', 3: 'development_r2', 4: 'development_r2'}.get(
            i, 'v82_selection' if i <= 8 else 'v82_confirmation')
        folder = ROOT / 'annotations' / stage / wid
        path = folder / 'private_validation.json'
        d = json.loads(path.read_text())
        gate = d.get('gate', d.get('prediction_gate', d.get('predictive_gate',
                    d.get('overall_verdict', d.get('status')))))
        if isinstance(gate, dict):
            gate = gate['status']
        assert gate in ('ready', 'ready_with_disclosed_development_deviation',
                        'pass_with_reference_uncertainties'), (wid, gate)
        atoms = next((d[k] for k in ('reference_atom_alignment', 'reference_atom_alignments',
                     'reference_alignment', 'atomic_alignment_inherited', 'atom_alignments') if k in d), None)
        if atoms is None:
            atoms = d['inherited_atom_alignment']['entries']
        counts = collections.Counter()
        for a in atoms:
            state = next(a[k] for k in ('alignment', 'private_truth_status', 'latent_truth', 'status') if k in a)
            if state is True:
                state = 'confirmed'
            elif state is False:
                state = 'contradicted'
            elif state is None:
                state = 'undetermined'
            state = {'supported_by_private_record': 'confirmed', 'undetermined_not_false': 'undetermined'}.get(state, state)
            assert state in ('confirmed', 'contradicted', 'undetermined'), (wid, state)
            counts[state] += 1
        assert len({a['reference_id'] for a in atoms}) == len(atoms)
        total.update(counts)
        block = d.get('blocking_issue_count', len(d.get('blocking_issues', d.get('blocking_problems', d.get('blocking_data_issues', [])))))
        assert block == 0, (wid, block)
        notes = next((d[k] for k in ('issues', 'quality_issues', 'current_quality_issues',
                      'author_semantic_issues', 'nonblocking_notes', 'nonblocking_observations',
                      'public_annotation_notes') if isinstance(d.get(k), list)), [])
        # Counts of notes are not interchangeable with counts of data defects.
        note_categories = collections.Counter(str(x.get('kind', x.get('category', 'uncategorized_note')))
                                               for x in notes if isinstance(x, dict))
        worlds.append({'world_id': wid, 'stage': stage, 'audit_gate': gate,
            'reference_atoms': len(atoms),
            'private_alignment_counts': {k: counts[k] for k in ('confirmed', 'contradicted', 'undetermined')},
            'blocking_issues': block, 'retained_note_count': len(notes),
            'retained_note_categories': dict(note_categories),
            'validation_sha256': sha(path),
            'validation_is_model_audit_not_human_verification': True,
            'source_validation_path_private': str(path.relative_to(ROOT))})
    assert sum(x['reference_atoms'] for x in worlds) == refs['total_atoms'] == 370
    out = {'recorded_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'scope': 'All 24 finite synthetic archives, frozen public references, and separate private semantic audits are complete. This is not a statement that all sources on any real platform were acquired, nor that every plausible claim has independent private truth.',
        'worlds': worlds, 'total_worlds': len(worlds),
        'total_fictional_actors': inventory['total_fictional_actors'],
        'total_targets': inventory['total_targets'], 'total_sources': inventory['total_sources'],
        'total_source_kinds': inventory['total_source_kinds'],
        'total_public_reference_atoms': refs['total_atoms'],
        'total_external_required_references': refs['total_external_required'],
        'total_private_alignment_counts': {k: total[k] for k in ('confirmed', 'contradicted', 'undetermined')},
        'all_worlds_model_audit_gate_passed': True, 'unresolved_blocking_data_issues': 0,
        'data_disposition': {
            'blocking_contradictions': 'Repaired before the affected canonical packet entered prediction; archived predecessors and repair receipts are preserved.',
            'minor_ambiguities': 'Retained and recorded. Ambiguous public evidence is not automatically a corpus contradiction or a confirmed private fact.',
            'unknown_private_truth': 'Undetermined is not false and is not counted as independently verified personal accuracy.',
            'post_freeze_changes': 'No confirmation packet, reference, truth sidecar, or candidate was changed after confirmation freezing.',
            'w01_process_deviation': 'A development draft preceded its full authoring-plan freeze. Disclosed; never counted as once-only confirmation.',
        },
        'remaining_scientific_limits': [
            'Language authors and evidence/semantic auditors are models, without a completed independent human realism or truth audit.',
            'Measured caption/comment style still differs from the nonrepresentative real convenience sample; matching length is insufficient to establish realism.',
            'The 24 worlds are a controlled synthetic benchmark, not a representative Douyin sample.',
            'The private biography is deliberately nonexhaustive, so many publicly supportable narrow preferences and incidental acts remain privately undetermined.',
            'Actual main-method evaluation uses a common complete acquired archive, not an online account-acquisition policy.',
        ],
        'input_reports': {str(p.relative_to(ROOT)): sha(p) for p in (
            ROOT/'reports/COMPLETE_CORPUS_V82_INVENTORY.json',
            ROOT/'reports/COMPLETE_PUBLIC_REFERENCE_INVENTORY_V82.json')},
        'privacy': 'This aggregate releases no owner identifiers, private biographies, event agendas, or generation seeds.'}
    output = ROOT / 'reports/DATASET_REBUILD_CLOSEOUT_V82.json'
    output.write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: out[k] for k in ('total_worlds','total_sources','total_public_reference_atoms',
          'total_external_required_references','total_private_alignment_counts','unresolved_blocking_data_issues')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
