"""Allocate one registered fixed-material reader to one immutable two-group batch."""
import argparse
import json
from pathlib import Path
import re
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.v5_trials import BASE,batch_groups,expected_arms,file_lock,actor,job_dir,locked
from scripts.v5_native_runlog import register
from src.study_io import load
STATIC=('self','immediate','full','method_full','relation')
def select(split,reader):
    if not re.fullmatch('[a-zA-Z0-9_]{1,45}',reader):raise ValueError('invalid reader id')
    loc=BASE/split/'static_assignments'
    with file_lock(loc):
        dest=loc/(reader+'.json')
        if dest.exists():return load(dest)
        arms=expected_arms(split)
        reserved={(load(p)['arm'],load(p)['batch']) for p in loc.glob('*.json')}
        for i,_ in enumerate(batch_groups(split)):
            for a in STATIC:
                if a not in arms or (a,i) in reserved:continue
                d=job_dir(split,a,i)
                if (d/'session.json').exists() or (d/'dispatch.json').exists():continue
                claim=dict(arm=a,batch=i,reader='/root/'+reader)
                locked(dest,claim)
                register(split,a,i,claim['reader'])
                return claim
        return None
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('split');p.add_argument('reader');p.add_argument('op',choices=['read','submit']);p.add_argument('file',nargs='?')
    args=p.parse_args();job=select(args.split,args.reader)
    print(json.dumps({'status':'empty'} if job is None else actor(args.split,job['arm'],job['batch'],args.op,args.file),ensure_ascii=False,separators=(',',':')))
