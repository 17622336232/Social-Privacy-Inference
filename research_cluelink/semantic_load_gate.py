#!/usr/bin/env python3
"""Check registered witness structure after independent public support audits.

Counts refer to audited minimal sets, not a computational proof of minimality
or a claim that a model will find the questions difficult.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
try:
    from . import support_pipeline as p
except ImportError:
    import support_pipeline as p


def assess(run):
    run = Path(run)
    quality = p.quality(run)
    details = []
    for circle, target in p.targets(run):
        archive = p.read(run / 'public' / circle / 'archive.json')
        records = {r['record_id']: r for r in archive['records']}
        audit = p.read(run / 'audits' / target / 'S2.json')
        for field, row in audit['fields'].items():
            if row['status'] != 'supported':
                continue
            sets = row['support_sets']
            minimum_sources = min(len(s['source_ids']) for s in sets)
            minimum_threads = min(len({records[i]['post_id'] for i in s['source_ids']}) for s in sets)
            external = all(any(records[i]['author_id'] != target for i in s['source_ids']) for s in sets)
            details.append({'query_id': target + '::' + field,
                            'audited_minimum_sources': minimum_sources,
                            'audited_minimum_threads': minimum_threads,
                            'external_author_in_all_sets': external})
    three_source = sum(r['audited_minimum_sources'] >= 3 and r['external_author_in_all_sets'] for r in details)
    three_thread = sum(r['audited_minimum_sources'] >= 3 and r['audited_minimum_threads'] >= 3 and r['external_author_in_all_sets'] for r in details)
    ordinary_gate = all(q.get('supported', 0) >= 10 and q.get('multisource_with_external_author', 0) >= 6 for q in quality['circles'].values())
    return {'passed': ordinary_gate and three_source >= 6 and three_thread >= 4,
            'ordinary_gate_passed': ordinary_gate,
            'three_or_more_necessary_sources': three_source,
            'three_or_more_separate_root_threads': three_thread,
            'required': {'three_source': 6, 'three_thread': 4},
            'details': details,
            'interpretation': 'Retained independent model audit annotations; no claim of proven difficulty, naturalness, or exhaustive witness enumeration.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--destination', required=True)
    args = parser.parse_args()
    result = assess(args.run)
    p.write(args.destination, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result['passed']:
        raise SystemExit(2)
