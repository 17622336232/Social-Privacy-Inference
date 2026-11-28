"""Record the declared isolated experimental reader against its published batch."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_trials import BASE, MODEL, EFFORT, job_dir, locked
from src.study_io import load


def register(split, arm, batch, actor):
    if not actor.startswith('/root/') or '..' in actor:
        raise ValueError('need the actual isolated native actor name returned by dispatch')
    folder = job_dir(split,arm,batch)
    session_path = folder/'session.json'
    if session_path.exists():
        groups = load(session_path)['groups']
    else:
        from scripts.v5_trials import batch_groups
        groups = batch_groups(split)[batch]
    entry = dict(split=split,arm=arm,batch=batch,groups=groups,native_actor=actor,
                 selected_model=MODEL,selected_effort=EFFORT,conversation_fork='none',
                 provenance='operator record from successful native dispatch; provider request ID unavailable')
    locked(folder/'dispatch.json',entry)
    return entry


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('split'); p.add_argument('arm'); p.add_argument('batch',type=int); p.add_argument('actor')
    a=p.parse_args()
    register(a.split,a.arm,a.batch,a.actor)
