"""Continue both scientific branches without treating an experiment exit as project exit."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import time
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from scripts import v6_alignment_study, v6_source_study, v6_temporal_retest
from scripts.v5_score import summary_current
from scripts.v5_queue import BASE as V5, REG as V5REG, sha
from scripts.v5_resource_review import review as v5_resource_review
from src.study_io import load, save
from src.v6_worlds import BASE

PAPER=ROOT/'artifacts/paper/v6'
RESUME='python scripts/run_pipeline.py --study v6 --phase all --resume'


def check_budget():
    cfg=load(V5REG/'design.json')['transport']
    v5=v5_resource_review()
    receipts=sorted(set(p for pattern in ('receipt.json','*.receipt.json','*.out.json')
                        for p in BASE.rglob(pattern) if p.is_file()))
    # A source answer and its receipt are one submission, not two.
    accepted=[p for p in receipts if (p.name.endswith('.receipt.json') or
              ('mechanism' in p.parts and p.name=='receipt.json') or
              ('evaluation' in p.parts and p.name.endswith('.out.json')))]
    ledger=dict(known_v5_logical_packets=v5['accepted_application_packets'], v6_logical_packets=len(accepted),
                additional_authorized_usd=0, actual_backend_tokens=None, review_windows={'accepted':200,'wall_seconds':7200})
    state=BASE/'resource_review.json'
    old=load(state) if state.exists() else {}
    now=datetime.now(timezone.utc).timestamp()
    last=old.get('last_checkpoint',now)
    checked=old.get('accepted_at_checkpoint',v5['accepted_application_packets'])
    total=ledger['known_v5_logical_packets']+ledger['v6_logical_packets']
    history=old.get('history',[])
    if total-checked>=cfg['review_model_submissions'] or now-last>=cfg['review_elapsed_seconds']:
        history.append(dict(accepted_since_checkpoint=total-checked,seconds_since_checkpoint=now-last,utc=datetime.fromtimestamp(now,timezone.utc).isoformat(),
                            assessment='Read-only synthetic packets; use existing subscription and study-register model. Continue only independent outstanding comparisons; no paid endpoint configured.'))
        checked=total
        last=now
    ledger.update(last_checkpoint=last,accepted_at_checkpoint=checked,history=history)
    save(state,ledger)
    return ledger


def stage():
    pause=BASE/'user_pause.json'
    if pause.exists() and load(pause).get('status')=='USER_PAUSED':
        return dict(status='USER_PAUSED',project_complete=False,resume=RESUME)
    legacy=load(V5REG/'dev3_review.json') if (V5REG/'dev3_review.json').exists() else {}
    if legacy.get('status')=='CANDIDATE_FAILED':
        assert summary_current('dev3') and sha(V5/'dev3/evaluation/summary.json')==legacy['summary_sha256']
    alignment=cache_result('original_alignment',v6_alignment_study.score)
    temporal=cache_result('temporal_retest',lambda:v6_temporal_retest.operate('score'))
    source=v6_source_study.prepare()
    if not source['reports_pending']:
        source['result']=v6_source_study.emit_scores()
    source_done=source.get('result',{}).get('kind')=='scored'
    alignment_done=alignment.get('status')=='DEVELOPMENT_COMPLETE'
    temporal_done=temporal.get('status')=='DEVELOPMENT_COMPLETE'
    state=dict(status='BATCH_COMPLETE' if source_done and alignment_done and temporal_done else 'MODEL_WORK_READY',project_complete=False,
               resume=RESUME,v5_previous_candidate=legacy.get('status'),
               alignment=alignment,temporal=temporal,source=source,
               next_action=('Review both observed branches and schedule the open-report alignment ablation and a fresh combined trial. '
                            'Formal release requires independent material and a frozen protocol.' if source_done and alignment_done and temporal_done
                            else 'Advance both independent development branches using their outstanding native packets.'),
               additional_authorized_usd=0)
    budget=check_budget()
    state['accepted_v6_logical_packets']=budget['v6_logical_packets']
    save(BASE/'queue.json',state)
    public=dict(state,source=dict(pending=len(source['reports_pending']),
                                 grading=source['grading'].get('kind'),native_grading_pending=len(source['grading'].get('pending',[]))))
    save(PAPER/'lifecycle.json',public)
    return state


def cache_result(name, operation):
    checkpoint=BASE/'completed'/f'{name}.json'
    if checkpoint.exists():
        return load(checkpoint)
    result=operation()
    if result.get('status')=='DEVELOPMENT_COMPLETE':
        save(checkpoint,result)
    return result


def watch():
    path=BASE/'supervisor.json'
    prev=None
    try:
        while True:
            receipts=tuple(sorted((str(p),p.stat().st_mtime_ns) for pattern in ('*.out.json','receipt.json')
                                  for p in BASE.rglob(pattern)))
            paused=(BASE/'user_pause.json').exists()
            if prev!=(receipts,paused):
                current=stage()
                print({k:current[k] for k in ('status','project_complete','resume')},flush=True)
                if current['status']=='USER_PAUSED':
                    break
                prev=receipts,paused
            save(path,dict(active=True,utc=datetime.now(timezone.utc).isoformat()))
            time.sleep(10)
    finally:
        save(path,dict(active=False,utc=datetime.now(timezone.utc).isoformat()))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--once',action='store_true')
    a=p.parse_args()
    if a.once:
        print(stage())
    else:
        watch()
