"""Read-only appendix exports of the frozen, independently adjudicated evaluation."""
import argparse
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.study_io import load
from scripts.v4_mechanisms import OUT, table
from scripts.v4_score import (
    checked_entries, evdir, read_worlds, root, summary_current,
)


def export(split):
    if not summary_current(split):
        raise ValueError('No current, completed audit for ' + split)
    base = evdir(split)
    out = OUT / split
    summary = load(base / 'summary.json')
    worlds = read_worlds(split)
    phase = load(base / 'active_round.json')['phase']
    readers = [checked_entries(split, phase, name) for name in ('qa1', 'qa2')]
    grades = []
    bounds = []
    for gid in worlds:
        label = load(root(split) / 'gold' / (gid + '.json'))['distribution']
        votes = [
            {(r['id'], a['id']): a for r in reader[gid]['judgments'] for a in r['atoms']}
            for reader in readers
        ]
        if set(votes[0]) != set(votes[1]):
            raise ValueError('Unpaired atomic judgments')
        equal = Counter()
        for key, a in votes[0].items():
            b = votes[1][key]
            equal['status'] += a['status'] == b['status']
            equal['scope'] += a['scope'] == b['scope']
            equal['match'] += a['match'] == b['match']
            equal['all'] += all(a[k] == b[k] for k in ('status', 'scope', 'match'))
        grades.append(dict(
            group=gid, stratum=label, unique_assertions=len(votes[0]),
            raw_unique_lines=len(readers[0][gid]['judgments']),
            agree_status=equal['status'], agree_scope=equal['scope'],
            agree_reference_match=equal['match'], agree_all=equal['all'],
        ))
    for row in summary['metric_rows']:
        for metric in ('tp', 'precision', 'recall', 'f1', 'wrong_rate', 'unsupported_rate', 'cross_new'):
            low, high = row[metric + '_bounds']
            bounds.append(dict(group=row['group'], arm=row['arm'], metric=metric,
                               estimate=row[metric], low=low, high=high))
    table(out / 'blind_reader_agreement.csv', grades)
    table(out / 'adjudication_bounds_by_group.csv', bounds)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('splits', nargs='+')
    for split in parser.parse_args().splits:
        export(split)
