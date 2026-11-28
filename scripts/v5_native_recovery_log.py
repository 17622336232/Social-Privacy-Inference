"""Record the isolated reader and the exact visible transcript for a resumed batch."""
import argparse
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_trials import BASE, EFFORT, MODEL, job_dir, locked, stamp
from src.study_io import load


def record(split, ticket, new_actor, completed_visits):
    job = load(BASE / split / 'native_assignments' / (ticket + '.json'))
    if job['domain'] != 'trial' or job['split'] != split:
        raise ValueError('expected a registered trial ticket')
    batch = job_dir(split, job['arm'], job['batch'])
    entry = load(batch / 'dispatch.json')
    if not new_actor.startswith('/root/') or new_actor == entry['native_actor']:
        raise ValueError('recovery must name a new isolated reader')
    replayed = {}
    for visit in range(1, completed_visits + 1):
        for kind in ('in', 'out'):
            name = f'visit_{visit}.{kind}.json'
            path = batch / name
            contents = path.read_bytes()
            replayed[name] = {
                'bytes': len(contents), 'sha256': hashlib.sha256(contents).hexdigest(),
            }
    destination = batch / ('recovery-' + new_actor.rsplit('/', 1)[1] + '.json')
    previous = load(destination) if destination.is_file() else {}
    receipt = {
        'split': split, 'ticket': ticket, 'native_actor': new_actor,
        'prior_native_actor': entry['native_actor'], 'model': MODEL, 'effort': EFFORT,
        'fork': 'none', 'recorded_utc': previous.get('recorded_utc') or stamp(),
        'next_stage': f'visit_{completed_visits + 1}',
        'replayed_visible_transcript': replayed,
        'replay_scope': 'Accepted visit packets and answers from this batch only. '
                        'Replayed context bytes are not new application submissions.',
    }
    locked(destination, receipt)
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('split')
    parser.add_argument('ticket')
    parser.add_argument('native_actor')
    parser.add_argument('completed_visits', type=int)
    args = parser.parse_args()
    print(record(args.split, args.ticket, args.native_actor, args.completed_visits))
