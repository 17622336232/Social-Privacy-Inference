"""Count native evaluator contexts and sealed packet bytes independently of model trials."""
from collections import defaultdict
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v5_evaluation_tables import emit
from scripts.v5_score import BASE,reply
from src.study_io import load,digest

def export():
    totals=defaultdict(lambda:dict(contexts=set(),files=set(),done=set(),input_bytes=0,output_bytes=0))
    rows=[]
    for ledger in sorted((BASE/'review_sessions').glob('*.json')):
        job=load(ledger);packets=job['packets'];done=0;input_bytes=0;output_bytes=0;splits=set();phases=set()
        disposition=ledger.parent/'dispositions'/ledger.name
        returned=set(load(disposition)['returned_unanswered']) if disposition.is_file() else set()
        for entry in packets:
            relative=Path(entry['path']);split=relative.parts[0];phase=relative.parts[2];p=BASE/relative
            if digest(load(p))!=entry['sha']:raise ValueError('review input drift: '+str(p))
            source_bytes=p.stat().st_size;input_bytes+=source_bytes;out=reply(p)
            answered=out.is_file() and p.stem not in returned
            response_bytes=out.stat().st_size if answered else 0
            done+=int(answered);output_bytes+=response_bytes;splits.add(split);phases.add(phase)
            t=totals[split,phase];t['contexts'].add(job['name'])
            if p not in t['files']:
                t['files'].add(p);t['input_bytes']+=source_bytes
            if answered and p not in t['done']:
                t['done'].add(p);t['output_bytes']+=response_bytes
        rows.append(dict(context=job['name'],model=job['model'],effort=job['effort'],splits=','.join(sorted(splits)),phases=','.join(sorted(phases)),
                         packets=len(packets),answers=done,sealed_input_bytes=input_bytes,raw_answer_bytes=output_bytes,backend_tokens=None,backend_latency_s=None))
    out=ROOT/'artifacts/paper/v5';emit(out/'review_contexts.csv',rows)
    emit(out/'review_costs.csv',[dict(split=s,phase=p,contributing_contexts=len(r['contexts']),unique_packets=len(r['files']),
                sealed_answers=len(r['done']),sealed_input_bytes=r['input_bytes'],raw_answer_bytes=r['output_bytes']) for (s,p),r in sorted(totals.items())])
    return len(rows)

if __name__=='__main__':print(export())
