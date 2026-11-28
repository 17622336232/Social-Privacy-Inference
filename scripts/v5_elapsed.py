"""Observed wall-clock envelopes for finished main trials versus annotation workloads."""
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.v5_trials import BASE
from scripts.v5_navigation_evidence import table
from src.study_io import load
def iso(t):return datetime.fromtimestamp(t,timezone.utc).isoformat()
def elapsed(split):
    b=BASE/split;stages=defaultdict(list)
    for f in b.glob('trials/*/batch_*/session.json'):
        s=load(f)
        if not s.get('last_submit_utc'):continue
        t0=datetime.fromisoformat(s['first_read_utc']).timestamp();t1=datetime.fromisoformat(s['last_submit_utc']).timestamp()
        stages['principal_trials'].append((t0,t1))
        stages['method_'+s['arm']].append((t0,t1))
    for f in (b/'evaluation').rglob('*.out.json'):
        p=f.with_name(f.name.replace('.out.json','.json'))
        if not p.exists():continue
        if split.endswith('_prefix') and f.relative_to(b).parts[1] in ('inventory','mapping'):continue
        stages['catalog_and_claim_review'].append((p.stat().st_mtime,f.stat().st_mtime))
    for f in b.glob('event_trials/*/*/receipt.json'):
        j=load(f);start=load(f.parent/'session.json')
        stages['fixed_event'].append((datetime.fromisoformat(start['first_read_utc']).timestamp(),datetime.fromisoformat(j['last_submit_utc']).timestamp()))
    for f in b.glob('transport/*/*/receipt.json'):
        j=load(f);start=load(f.parent/'session.json')
        stages['prefix_reading'].append((datetime.fromisoformat(start['first_read_utc']).timestamp(),datetime.fromisoformat(j['accepted']).timestamp()))
    stages['all_observed']=[v for k,arr in stages.items() if not k.startswith('method_') for v in arr]
    out=[]
    for name,rec in sorted(stages.items()):
        if not rec:continue
        t0=min(a for a,z in rec);t1=max(z for a,z in rec)
        out.append(dict(scope=name,registered_intervals=len(rec),first_utc=iso(t0),last_utc=iso(t1),wall_s=t1-t0,
            summed_interval_s=sum(z-a for a,z in rec),interpretation='actual wall includes scheduling. Annotation timing uses native request-file creation through response-file receipt. Intervals can overlap; sum is not elapsed total.'))
    table(ROOT/'artifacts/paper/v5'/split/'observed_elapsed.csv',out);return out
if __name__=='__main__':
    for split in sys.argv[1:]:elapsed(split)
