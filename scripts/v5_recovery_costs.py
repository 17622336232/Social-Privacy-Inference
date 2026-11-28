"""Separate pause-spanning latency from continuously measured trial latency."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_trial_costs import session_stages, write_csv
from scripts.v5_trials import BASE, expected_arms
from src.study_io import load


def export(split):
    rows = []
    for arm in expected_arms(split):
        for job in sorted((BASE / split / 'trials' / arm).glob('batch_*')):
            session, stages = session_stages(job)
            if not session or not session.get('last_submit_utc'):
                continue
            resumed = [load(p) for p in sorted(job.glob('recovery-*.json'))]
            breaks = {r['next_stage'] for r in resumed}
            expected_breaks = [r for r in stages if r['stage'] in breaks]
            if len(breaks) != len(expected_breaks):
                raise ValueError('a recovery has no accepted answer at its recorded stage')
            uninterrupted = [r for r in stages if r['stage'] not in breaks]
            rows.append({
                'split': split, 'arm': arm, 'batch': session['batch'],
                'two_group_blocks': 1, 'reader_contexts': 1 + len(resumed),
                'pause_boundaries': len(breaks), 'answer_turns': len(stages),
                'replayed_transcript_bytes': sum(
                    n['bytes'] for r in resumed for n in r['replayed_visible_transcript'].values()
                ),
                'whole_observed_wall_s': sum(r['elapsed_wall_s'] for r in stages),
                'continuous_stage_wall_s': sum(r['elapsed_wall_s'] for r in uninterrupted),
                'omitted_pause_spanning_stage_wall_s': sum(
                    r['elapsed_wall_s'] for r in expected_breaks
                ),
                'timing_scope': 'Continuous first-read/reply receipt intervals; a recovery boundary '
                                'excludes both the idle pause and an unmeasured part of work.',
            })
    output = ROOT / 'artifacts' / 'paper' / 'v5' / split / 'recovery_costs.csv'
    write_csv(output, rows)
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('split')
    export(parser.parse_args().split)
