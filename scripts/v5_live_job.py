"""Assign a single masked, non-overlapping native trial to an isolated actor."""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v5_trials import BASE, actor, batch_groups, expected_arms, file_lock, job_dir, result_path, trace_path
from scripts.v5_native_runlog import register
from scripts.v5_events_actor import execute as event_actor
from src.study_io import load, save

ORDER=('generic','method','autoprofiler','argus','fovea','no_search')
EVENT_ORDER=('direct','local','structured','reference')


def assignment(split,ticket,native_actor=None):
    if not re.fullmatch(r'[a-z][a-z0-9_]{0,32}',ticket):
        raise ValueError('invalid native ticket name')
    b=BASE/split
    base=b/'native_assignments'
    with file_lock(base):
        path=base/(ticket+'.json')
        if path.exists():
            return load(path)
        batches=batch_groups(split)
        arms=expected_arms(split)
        for idx,groups in enumerate(batches):
            for arm in ORDER:
                if arm not in arms or all(result_path(split,arm,g).exists() for g in groups):
                    continue
                d=job_dir(split,arm,idx)
                if (d/'dispatch.json').exists() or (d/'session.json').exists():
                    continue
                if arm=='no_search' and not all(trace_path(split,'generic',g).exists() for g in groups):
                    continue
                job=dict(split=split,arm=arm,batch=idx,domain='trial')
                save(path,job)
                register(split,arm,idx,native_actor or '/root/runner5/'+ticket)
                return job
        groups=sorted(g for chunk in batches for g in chunk)
        for offset in range(0,len(groups),4):
            cases=groups[offset:offset+4]; batch=offset//4
            for arm in EVENT_ORDER:
                official=b/'fixed_events'/arm
                if all((official/(g+'.out.json')).exists() for g in cases):
                    continue
                d=b/'event_trials'/arm/f'batch_{batch:03d}'
                if (d/'dispatch.json').exists() or (d/'session.json').exists():
                    continue
                if not all((official/(g+'.json')).exists() for g in cases):
                    continue
                job=dict(split=split,arm=arm,batch=batch,domain='event')
                save(path,job)
                save(d/'dispatch.json',dict(native_actor=native_actor or '/root/runner5/'+ticket,selected_model='gpt-6.1-terra',
                     selected_effort='medium',fork='none',groups=cases,**job))
                return job
        return None


def operate(split,ticket,op,answer,native_actor=None):
    job=assignment(split,ticket,native_actor)
    if job is None:
        return dict(status='all eligible jobs assigned')
    a=job['arm'];i=job['batch']
    if job['domain']=='event':
        return event_actor(split,a,i,op,answer)
    return actor(split,a,i,op,answer)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('split');p.add_argument('ticket');p.add_argument('op',choices=['read','submit'])
    p.add_argument('file',nargs='?');p.add_argument('--native-actor');args=p.parse_args()
    print(json.dumps(operate(args.split,args.ticket,args.op,args.file,args.native_actor),ensure_ascii=False,separators=(',',':')))
