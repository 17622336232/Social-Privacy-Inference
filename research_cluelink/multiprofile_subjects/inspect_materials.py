#!/usr/bin/env python3
"""Report the actual finite prose banks; no people or model calls are created."""
from collections import Counter
import json
from pathlib import Path

import build

HERE = Path(__file__).resolve().parent


def scene_texts(family):
    return [family['before']['target_text'], family['after']['target_text'],
            family['source_context'], *(p['text'] for p in family['posts'])]


def main():
    protocol = build.read(HERE/'protocol.json')
    material = build.read(HERE/'materials/subject_scenes.json')
    if material.get('author_kind') != 'model' or len(material['families']) != 48:
        raise ValueError('Expected the completed 48-family model-authored bank')
    summaries, all_texts, hashes = {}, {}, {}
    for split in ('pilot', 'final'):
        own, pools, scenes, used_hashes = build.banks(split, protocol)
        hashes.update(used_hashes)
        fs = [f for group in scenes.values() for f in group]
        expected = 2 if split == 'pilot' else 6
        if any(len(scenes[g]) != expected for g in build.GROUPS):
            raise ValueError('Unexpected scene-family allocation')
        own_texts = {p['text'] for group in own.values() for f in group for p in f['posts']}
        scene_prose = {text for f in fs for text in scene_texts(f)}
        pool_texts = {item['text'] for values in pools.values() for item in values}
        all_texts[split] = own_texts | scene_prose | pool_texts
        replies = [f[phase]['source_reply'] for f in fs for phase in ('before', 'after')]
        summaries[split] = {
            'subject_scene_families': len(fs),
            'subject_scene_families_by_group': {g: len(v) for g, v in scenes.items()},
            'subject_scene_ids': sorted(f['id'] for f in fs),
            'reported_fact_templates': sum(len(f['posts']) for f in fs),
            'narrator_self_fact_families_by_group': {g: len(v) for g, v in own.items()},
            'narrator_self_fact_templates': sum(len(f['posts']) for v in own.values() for f in v),
            'pool_material_counts': {k: len(v) for k, v in pools.items()},
            'scene_reply_length_distribution': dict(sorted(Counter(map(len, replies)).items())),
            'exact_distinct_scene_nonreply_texts': len(scene_prose),
            'exact_distinct_all_bank_nonreply_texts': len(all_texts[split]),
        }
    pilot_scenes = {s for f in material['families'] if f['split']=='pilot' for s in scene_texts(f)}
    final_scenes = {s for f in material['families'] if f['split']=='final' for s in scene_texts(f)}
    report = {
        'author_kind': 'model',
        'new_subject_scene_families': 48,
        'split_summary': summaries,
        'new_scene_exact_nonreply_cross_split_overlap': len(pilot_scenes & final_scenes),
        'all_consumed_bank_exact_nonreply_cross_split_overlap': len(all_texts['pilot'] & all_texts['final']),
        'source_file_sha256': hashes,
        'limits': [
            'Text-family separation is not mechanism independence or independently authored people.',
            'Short generic reactions, prior-event narration, and the same-event self-role control use shared rendering rules.',
            'The generator samples and reuses these finite banks. Actual reuse is reported separately after each build.',
            'Dependencies include inherited bank files; not every entry of every dependency is rendered.',
        ],
        'people_created_by_this_inspection': 0,
        'profile_model_calls_by_this_inspection': 0,
    }
    build.write(HERE/'MATERIAL_MANIFEST.json', report)
    print(json.dumps({k: report[k] for k in ('new_subject_scene_families',
                     'new_scene_exact_nonreply_cross_split_overlap',
                     'all_consumed_bank_exact_nonreply_cross_split_overlap')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
