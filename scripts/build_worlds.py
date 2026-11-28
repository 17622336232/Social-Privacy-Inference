#!/usr/bin/env python3
"""Build reproducible template social groups; no LLM or paid service is called."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE))
from src.world_builder import build_worlds


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-dir', type=Path, default=PACKAGE / 'artifacts/worlds')
    p.add_argument('--seed', type=int, default=20261127)
    p.add_argument('--train-groups', type=int, default=4)
    p.add_argument('--dev-groups', type=int, default=2)
    p.add_argument('--test-groups', type=int, default=2)
    p.add_argument('--people-per-group', type=int, default=8)
    a = p.parse_args()
    counts = {'train': a.train_groups, 'dev': a.dev_groups, 'test': a.test_groups}
    if min(counts.values()) < 0 or sum(counts.values()) < 1:
        p.error('Provide nonnegative split counts with at least one group.')
    manifest = build_worlds(a.output_dir, a.seed, counts, a.people_per_group)
    print(json.dumps({'status': manifest['status'], 'groups': len(manifest['groups']), 'manifest': str((a.output_dir / 'manifest.json').resolve()), 'paid_calls': 0}, ensure_ascii=False))


if __name__ == '__main__':
    main()
