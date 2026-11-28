"""Build visible-only subscriber packets; seal their per-case native answers."""
from pathlib import Path
import json
import os
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.actor_client import show
from scripts.development_v3 import WORK, ARMS
from src.study_io import load, save, digest, put
from src.study_tasks import RUN

def export(split):
    folder=WORK/split
    mapping=load(folder/'tickets.json')
    for arm in ARMS:
        items=[]
        for cid in mapping:
            t=mapping[cid][arm]
            meta=load(RUN/t/'control.json')
            case=load(folder/'visible'/(cid+'.json'))
            if digest(case)!=meta['input_sha']:raise ValueError('material changed')
            items.append(case)
        save(folder/'mail'/(arm+'.json'),dict(instructions=meta['instructions'],cases=items))
    save(folder/'transport.json',{'name':'native','model':'gpt-6.1-terra','effort':'medium','packets_per_session':8})

def seal(split,arm,session):
    folder=WORK/split; mapping=load(folder/'tickets.json')
    path=folder/'mail'/(arm+'.out.json')
    raw=path.read_text()
    predictions=json.loads(raw)
    if set(predictions)!=set(mapping):raise ValueError('incomplete or unexpected packet')
    for cid,ans in predictions.items():
        if not isinstance(ans,dict):raise ValueError('expected object')
    for cid,ans in predictions.items():
        show(mapping[cid][arm],'submit',json.dumps(ans,ensure_ascii=False))
    save(folder/'receipts'/(arm+'.json'),dict(session=session,model='gpt-6.1-terra',effort='medium',
        input_sha=digest(load(folder/'mail'/(arm+'.json'))),raw_file_sha=__import__('hashlib').sha256(path.read_bytes()).hexdigest(),
        output_bytes=len(raw.encode()),n=len(predictions),tokens=None))

if __name__=='__main__':
    if sys.argv[1]=='export':export(sys.argv[2])
    elif sys.argv[1]=='seal':seal(*sys.argv[2:])
