#!/usr/bin/env python3
"""Actual Direct view comparisons; audits never substitute for predictions."""
from __future__ import annotations
import argparse
import json
try:
    from . import support_pipeline as p
    from . import summarize_development as s
except ImportError:
    import support_pipeline as p
    import summarize_development as s


def summarize(run, view_stems, s2_stems):
    grouped = {'S0': [], 'S1': [], 'S2': []}
    for stem in [*view_stems, *s2_stems]:
        for report in s.reports(run, stem):
            if report['arm']=='direct':
                grouped[report['view']].extend(report['rows'])
    key = lambda r: (r['target_id'], r['field'])
    maps = {v: {key(r): r for r in rows} for v, rows in grouped.items()}
    if any(len(maps[v])!=len(grouped[v]) for v in grouped):
        raise ValueError('A query was counted twice in one view')
    if not maps['S0'] or any(set(rows)!=set(maps['S0']) for rows in maps.values()):
        raise ValueError('Actual S0/S1/S2 must cover exactly the same question grid')
    g = lambda r: r['response_mode']=='exact' and r['exact_value_correct'] and r['citation_support']=='exact'
    transitions = {}
    for before, after in [('S0','S1'),('S1','S2'),('S0','S2')]:
        gained = [k for k in maps[before] if not g(maps[before][k]) and g(maps[after][k])]
        lost = [k for k in maps[before] if g(maps[before][k]) and not g(maps[after][k])]
        transitions[before+'_to_'+after] = {'new_grounded_correct': len(gained),
            'lost_grounded_correct': len(lost), 'net_change': len(gained)-len(lost)}
    return {'views': {v:s.count(rows) for v,rows in grouped.items()},
            'transitions': transitions,
            'audited_S2': s.audited_metrics(run, grouped['S2'], s0_results=maps['S0']),
            'scope': 'Same targets and fields; S0/S1 single-target sessions, S2 shared only when complete visible text is identical. Descriptive protocol comparison; view scope and batch size effects are not isolated.'}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run', required=True)
    ap.add_argument('--view-stem', action='append', required=True)
    ap.add_argument('--s2-stem', action='append', required=True)
    ap.add_argument('--destination', required=True)
    a=ap.parse_args(); result=summarize(a.run,a.view_stem,a.s2_stem)
    p.write(a.destination,result)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
