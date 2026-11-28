"""Record dispatched native evaluation sessions separately from grouped, sealed answers."""
from pathlib import Path
import argparse
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import load,save,digest
from scripts.v5_score import BASE,seal_packet
def record(name,files):
    if not name.replace('_','').isalnum():raise ValueError('invalid native session label')
    packets=[]
    for p in files:
        p=Path(p).resolve()
        if not p.is_file() or not p.is_relative_to(BASE) or p.name.endswith('.out.json'):raise ValueError('invalid assigned packet')
        packets.append(dict(path=str(p.relative_to(BASE)),sha=digest(load(p))))
    if not packets:raise ValueError('empty native job')
    seal_packet(BASE/'review_sessions'/(name+'.json'),dict(name=name,model='gpt-6.1-terra',effort='medium',historical_context='none',packets=packets,
        backend_invocations=None,backend_latency=None,backend_tokens=None,note='One native context; count context once over all assigned disjoint groups, independent of responses sealed.'))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('name');p.add_argument('files',nargs='+');a=p.parse_args();record(a.name,a.files)
