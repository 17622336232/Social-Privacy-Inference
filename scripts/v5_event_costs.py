"""Measured resource table for fixed-material event experiments."""
import sys
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v5_trial_costs import write_csv
from src.study_io import load


def export(split):
    base=ROOT/'artifacts/local/v5'/split
    rows=[]
    for arm in ('direct','local','structured','reference'):
        packets=base/'fixed_events'/arm
        for path in sorted((base/'event_trials'/arm).glob('batch_*/receipt.json')):
            folder=path.parent; rec=load(path); start=load(folder/'session.json')
            accepted = rec.get('accepted_utc') or rec['last_submit_utc']
            rows.append(dict(split=split,arm=arm,batch=start['batch'],
                             groups=' '.join(rec['groups']),group_count=len(rec['groups']),
                             shared_material_downloads=0,sealed_native_submissions=1,
                             input_bytes=rec['input_bytes'],output_bytes=rec['output_bytes'],
                             first_read_utc=start['first_read_utc'],accepted_utc=accepted,
                             elapsed_wall_s=(datetime.fromisoformat(accepted)-
                                             datetime.fromisoformat(start['first_read_utc'])).total_seconds(),
                             backend_tokens=None,backend_only_latency=None,
                             size_scope='serialized four-group native transaction'))
        # Development transport wrote original input and actual answer files but
        # did not instrument its wall clock. Do not infer timings from mtimes.
        if split=='dev' and not list((base/'event_trials'/arm).glob('batch_*/receipt.json')):
            files=sorted(packets.glob('*.out.json'))
            if files:
                ids=[p.name.removesuffix('.out.json') for p in files]
                rows.append(dict(split=split,arm=arm,batch=0,groups=' '.join(ids),group_count=len(ids),
                                 shared_material_downloads=0,sealed_native_submissions=1,
                                 input_bytes=sum((packets/(g+'.json')).stat().st_size for g in ids),
                                 output_bytes=sum(p.stat().st_size for p in files),
                                 first_read_utc=None,accepted_utc=None,elapsed_wall_s=None,
                                 backend_tokens=None,backend_only_latency=None,
                                 size_scope='aggregate distinct assigned fixture files; native session byte count unavailable'))
    write_csv(ROOT/'artifacts/paper/v5'/split/'fixed_event_costs.csv',rows)
    return rows


if __name__=='__main__':
    for split in sys.argv[1:]:
        print(split,'native batches:',len(export(split)))
