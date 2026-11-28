"""Review timestamped research transactions at each 200 sealed packets or 2 hours."""
from datetime import datetime,timezone
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import save,load
from scripts.v5_trials import BASE,REG

def review():
    plan=load(REG/'design.json')['transport']
    original=[];cached=0
    for p in BASE.rglob('*.out.json'):
        rel=p.relative_to(BASE)
        if not p.is_file() or 'rejected' in rel.parts:continue
        if rel.parts[0].endswith('_prefix') and len(rel.parts)>2 and rel.parts[1]=='evaluation' and rel.parts[2] in ('inventory','mapping'):
            cached+=1
            continue
        original.append((p.stat().st_mtime,rel.as_posix()))
    rows=sorted(original)
    target=ROOT/'artifacts/paper/v5/resource_review.json';reports=[]
    if rows:
        last=rows[0][0];start=0
        for j,(clock,name) in enumerate(rows,1):
            if j-start<plan['review_model_submissions'] and clock-last<plan['review_elapsed_seconds']:continue
            reports.append(dict(through=j,window_accepted_packets=j-start,wall_interval_s=round(clock-last,3),
                                checkpoint=datetime.fromtimestamp(clock,timezone.utc).isoformat()))
            start=j;last=clock
    raw_types={}
    for ts,name in rows:
        s=Path(name);phase=next((k for k in ('trials','evaluation','fixed_events','prefix_native') if k in s.parts),'other')
        raw_types[phase]=raw_types.get(phase,0)+1
    receipts=[load(p) for p in BASE.glob('*/trials/*/batch_*/*.receipt.json')]
    accepted_models=sorted({(x['model'],x['effort']) for x in receipts})
    if accepted_models and accepted_models!=[(plan['model'],plan['effort'])]:raise ValueError('wrong execution model or effort')
    failures=len(list(BASE.glob('*/trials/*/batch_*/rejected/*')))
    result=dict(accepted_application_packets=len(rows),copied_parent_reference_outputs_excluded=cached,native_answer_receipts=len(receipts),reader_contexts_with_first_read=len(list(BASE.glob('*/trials/*/batch_*/session.json'))),
        packet_types=raw_types,serialization_rejections=failures,observed_models=accepted_models,incremental_authorized_usd=0,checkpoints=reports,
        scope='Counts accepted logical application packets, excluding copied parent inventories. One native submission may contain several packet answers. Primary answer-stage receipts, distinct model contexts, and backend inference turns are separate counters. Evaluator and structured-output packets include multi-group and single-group transactions. Elapsed wall interval includes scheduling. Backend token counts and service-only latency not exposed.')
    save(target,result);return result
if __name__=='__main__':print(review())
