"""Execute sealed jobs through the supported ChatGPT subscription transport when available."""
import fcntl,json,time,tempfile
from pathlib import Path
from datetime import datetime,timezone
from scripts.subscription_reader import Session,TransportError
from scripts.actor_client import show
from src.study_tasks import RUN
from src.study_io import load,rows,save,lines,canonical,digest

def run_tickets(tickets, batch, max_calls=200, max_seconds=7200):
    ledger=RUN/'worker_batches'/batch;ledger.mkdir(parents=True,exist_ok=True)
    with (ledger/'lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        calls=rows(ledger/'calls.jsonl') if (ledger/'calls.jsonl').exists() else []
        wall=time.monotonic()
        used=load(ledger/'clock.json')['used'] if (ledger/'clock.json').exists() else 0.0
        pending=[t for t in tickets if not (RUN/t/'answer.json').exists()]
        if not pending:return 'done'
        start=time.monotonic()
        try:
            with tempfile.TemporaryDirectory(prefix='subscribed-reader-') as empty:
                model=Session(empty)
                try:
                    model.initialize()
                    for t in pending:
                        folder=RUN/t;meta=load(folder/'control.json');is_nav=meta['kind']=='navigation'
                        while not (folder/'answer.json').exists():
                            if len(calls)>=min(max_calls,200) or used+time.monotonic()-wall>=min(max_seconds,7200):return 'batch_checkpoint'
                            model.check_quota()
                            if is_nav:
                                if not (folder/'trace.jsonl').exists():show(t,'read')
                                observations=[r['observation'] for r in rows(folder/'trace.jsonl') if 'observation' in r]
                                finished=load(folder/'state.json')['done']
                                prompt=meta['instructions']+(' 现在提交最终JSON报告。' if finished else ' 现在只返回下一步合法动作的JSON。')
                                packet={'visible_observations':observations}
                            else:
                                prompt='Return only the JSON requested by this visible material. No tools or external sources.'
                                packet={'task':show(t,'read')};finished=True
                            attempt_key=digest([t,packet]);recent=[r for r in calls if r['key']==attempt_key]
                            if len(recent)>=2:return 'repair_needed'
                            rec={'key':attempt_key,'ticket':t,'utc':datetime.now(timezone.utc).isoformat(),'input':packet,'instructions':prompt}
                            def dispatch(data):
                                calls.append(dict(data));lines(ledger/'calls.jsonl',calls)
                            try:
                                model.read(packet,rec,dispatch,prompt=prompt,schema=None,check_id=False)
                                show(t,'submit' if finished else 'visit',rec['raw_output'])
                                calls[-1]=rec;lines(ledger/'calls.jsonl',calls)
                            except (TransportError,ValueError,KeyError) as exc:
                                if rec.get('dispatch_attempted'):
                                    rec['failure']=str(exc);calls[-1]=rec;lines(ledger/'calls.jsonl',calls)
                                if not rec.get('dispatch_attempted') or 'reroute' in str(exc) or 'approval' in str(exc):raise
                finally:model.close()
        finally:save(ledger/'clock.json',{'used':used+time.monotonic()-start})
        return 'done'
