#!/usr/bin/env python3
"""Collect actual development preparation records without inventing cue labels.

The output is private analysis input. No hidden reference values are exported;
observed final states are attached only to the actual final candidate. A later
induction model may organize these records, but this utility performs no model
call and does not change the frozen inference algorithm or its results.
"""
from pathlib import Path
from hashlib import sha256
from datetime import datetime, timezone
import argparse
import json


def read(path):
    return json.loads(path.read_text())


def main(development, destination):
    destination.mkdir(parents=True, exist_ok=True)
    trial = development / 'trial/sealed'
    scores_path = development / 'score_final/scores_private.json'
    scores = read(scores_path)
    rows, changes, relations, inputs = [], [], [], [scores_path]
    counts = {'targets': 0, 'relations': 0, 'clues': 0,
              'relation_bound_clues': 0, 'unbound_clues': 0, 'field_candidates': 0}
    for target_dir in sorted(trial.iterdir()):
        if not target_dir.is_dir():
            continue
        path = target_dir / 'ClueFull/prepare/preparation.json'
        if not path.exists():
            continue
        target = target_dir.name
        preparation = read(path)
        inputs.append(path)
        relation_map = {item['id']: item for item in preparation['relations']}
        relations.extend({'target_id': target, 'relation': item} for item in preparation['relations'])
        counts['targets'] += 1
        counts['relations'] += len(relation_map)
        for index, clue in enumerate(preparation['clues'], 1):
            relation = relation_map.get(clue.get('relation_id'))
            rows.append({'unit_id': f'{target}_clue_{index:03d}',
                         'target_id': target, 'relation': relation, 'clue': clue})
            counts['clues'] += 1
            counts['relation_bound_clues' if relation else 'unbound_clues'] += 1
            counts['field_candidates'] += len(clue.get('candidates', []))
        patch_path = target_dir / 'ClueFull/final/changes.json'
        inputs.append(patch_path)
        for patch in read(patch_path):
            qid = patch['question_id']
            before, after = scores['DirectFull'][qid], scores['ClueFull'][qid]
            changes.append({'question_id': qid, 'patch': patch,
                            'observed_before_label': before['label'],
                            'observed_after_label': after['label'],
                            'observed_after_exact': after['exact']})
    public = development / 'production/public/public.json'
    inputs.append(public)
    (destination / 'PUBLIC_DEVELOPMENT.json').write_bytes(public.read_bytes())
    packet = {
        'schema_version': 1,
        'scope': 'Actual 20-person development preparation and final changes only; not new inference or causal mechanism evidence.',
        'purpose': 'Open induction of relation-conditioned cue directions and observed failure boundaries; no preset category count.',
        'counts': counts,
        'important_distinction': 'An evaluated final label is not a label for every earlier clue candidate. Evidence overlap and narrated reasons do not reveal internal model mechanisms.',
        'clue_units': rows,
        'actual_final_changes': changes,
    }
    target_path = destination / 'ACTUAL_DEVELOPMENT_CUES.json'
    target_path.write_text(json.dumps(packet, ensure_ascii=False, separators=(',', ':')) + '\n')
    relation_path = destination / 'ACTUAL_RELATIONS.json'
    relation_path.write_text(json.dumps({'scope': 'All actual relation candidates, including candidates with no attached extracted clue',
                                        'relations': relations}, ensure_ascii=False, indent=2) + '\n')
    manifest = {'created_at_utc': datetime.now(timezone.utc).isoformat(),
                'source_files': {str(p.relative_to(development)): sha256(p.read_bytes()).hexdigest() for p in inputs},
                'output_sha256': sha256(target_path.read_bytes()).hexdigest(),
                'complete_relation_list_sha256': sha256(relation_path.read_bytes()).hexdigest(),
                'counts': counts, 'new_model_calls': 0,
                'frozen_inference_implementation_changed': False}
    (destination / 'INPUT_MANIFEST.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'output': str(target_path), 'bytes': target_path.stat().st_size, **counts}, ensure_ascii=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('development', type=Path)
    p.add_argument('destination', type=Path)
    a = p.parse_args()
    main(a.development, a.destination)
