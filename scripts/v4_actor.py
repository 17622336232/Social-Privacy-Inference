"""Open or submit a single registered visible packet. Output is actor-visible only."""
import argparse
import json
from pathlib import Path
import re
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v4_trials import ARMS, paths, run_stage, authorize
from src.study_io import load, put, save
from datetime import datetime, timezone

def read_packet(split,arm,batch):
    from scripts.v4_trials import public_groups
    groups=list(public_groups(split))[batch*8:(batch+1)*8]
    if not groups:raise ValueError('out-of-range batch')
    authorize(split,groups)
    run_stage(split,groups,arms=[arm])
    directory=paths(split)/'trials'/'mail'
    # Group list, stage and packet digest determine its name. Only an exact batch/index
    # registered by the host can be read or sealed, not an arbitrary filesystem path.
    files=sorted(directory.glob(arm+'-*.json')) if directory.is_dir() else []
    eligible=[]
    for p in files:
        if p.name.endswith(('.out.json','.receipt.json')):continue
        value=load(p)
        if [g['group'] for g in value['groups']]!=groups:continue
        if not p.with_suffix('.out.json').exists():eligible.append(p)
    if not eligible:
        return None
    if len(eligible)!=1:raise ValueError('ambiguous pending stage')
    return eligible[0]

def actor(split,arm,batch,op,file=None):
    if not re.fullmatch(r'dev(?:[1-9][0-9]*)?|test',split):raise ValueError('unregistered split')
    if batch<0:raise ValueError('invalid batch')
    p=read_packet(split,arm,batch)
    if p is None:return {'status':'sealed'}
    clock=paths(split)/'trials'/'session_clocks'/f'{arm}-{batch}.json'
    if op=='read' and not clock.exists() and split=='test':
        save(clock,dict(first_read_utc=datetime.now(timezone.utc).isoformat()))
    if op=='submit':
        if file is None:raise ValueError('missing output')
        val=load(file)
        # Validate before sealing. A malformed answer remains correctable.
        packet=load(p);gs={g['group']:g for g in packet['groups']}
        if 'opened' in packet['groups'][0]:
            arr=val['actions']
            if not isinstance(arr,list) or len(arr)!=len(gs) or {x.get('group') for x in arr}!=set(gs):
                raise ValueError('expected one legal decision per active group')
            for x in arr:
                if x['to'] is not None and x['to'] not in {l['to'] for l in gs[x['group']]['frontier']}:
                    raise ValueError('unavailable action')
        else:
            from scripts.v4_trials import validate_reports
            validate_reports(val,{}, {g:r['material'] for g,r in gs.items()},list(gs))
        put(p.with_suffix('.out.json'),Path(file).read_text(encoding='utf-8'))
        p=read_packet(split,arm,batch)
        if p is None:
            if clock.exists() and 'last_submit_utc' not in load(clock):
                stamp=load(clock);stamp['last_submit_utc']=datetime.now(timezone.utc).isoformat();save(clock,stamp)
            return {'status':'sealed'}
    return {'status':'pending','packet':load(p)}

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('split');a.add_argument('arm',choices=ARMS);a.add_argument('batch',type=int)
    a.add_argument('op',choices=('read','submit'));a.add_argument('file',nargs='?')
    x=a.parse_args()
    print(json.dumps(actor(x.split,x.arm,x.batch,x.op,x.file),ensure_ascii=False))
