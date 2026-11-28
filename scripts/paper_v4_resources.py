"""Summarize study-level elapsed time and audit workload separately from reader costs."""
from datetime import datetime,timezone
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.v4_mechanisms import BASE,OUT,table
from src.study_io import load,save
import hashlib
def run():
    rec=[]
    for split in ('dev','dev2','test'):
        b=BASE/split;ev=b/'evaluation'
        phasefiles={}
        for path in ev.iterdir():
            if path.is_dir() and (path.name in ('inventory','mapping','segmentation','claims') or 'repair' in path.name):
                packets=[];answers=[]
                for out in sorted(path.glob('*.out.json')):
                    p=out.with_name(out.name.replace('.out.json','.json'))
                    if p.exists():
                        packets.append(p);answers.append(out)
                phasefiles[path.name]=(packets,answers)
        for k,(ps,rs) in sorted(phasefiles.items()):
            rec.append(dict(split=split,phase=k,final_packets=len(ps),input_bytes=sum(p.stat().st_size for p in ps),
                accepted_answer_bytes=sum(p.stat().st_size for p in rs),partial_or_rejected_files_excluded=True))
    table(OUT/'evaluator_workload.csv',rec)
    # Rescoring may update summary files, so the final bound uses sealed raw trial and QA replies.
    b=BASE/'test'
    t0=datetime.fromisoformat(load(ROOT/'artifacts/gates/versions/v4/freeze.json')['created_at'])
    valid=[p for p in (b/'evaluation').glob('*/*.out.json') if p.parent.name in ('inventory','mapping','segmentation','claims') or 'repair' in p.parent.name]
    valid+=list((b/'trials/jobs').glob('*.receipt.json'))+list((b/'mechanisms').glob('*.out.json'))
    fingerprints={str(p.relative_to(b)):hashlib.sha256(p.read_bytes()).hexdigest() for p in valid}
    existing=OUT/'test/wallclock.json'
    if existing.exists() and load(existing).get('receipt_hashes')==fingerprints:return
    end=datetime.fromtimestamp(max(p.stat().st_mtime for p in valid),tz=timezone.utc)
    save(OUT/'test/wallclock.json',dict(receipt_hashes=fingerprints,first_event='protocol freeze on this run host',start_utc=t0.isoformat(),last_event='last accepted reader, reference, mechanism or claim-grading reply (original on-host mtime)',end_utc=end.isoformat(),elapsed_seconds=(end-t0).total_seconds(),note='Includes scheduling, operator/orchestration, model and local evaluation waiting. Re-extraction of the release can change mtimes; retain this original measurement. Backend latency, tokens and compute hardware unavailable.'))
if __name__=='__main__':run()
