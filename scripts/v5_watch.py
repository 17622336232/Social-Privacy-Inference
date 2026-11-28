"""Supervise advancing native research receipts without replaying unchanged stages."""
from pathlib import Path
import json
import time
from src.study_io import save,load
from scripts.v5_trials import BASE, REG
from scripts.v5_queue import lifecycle

def inputs():
    # Only external receipts and scientific decisions can unblock a waiting stage.
    files=[p for pattern in ('*.out.json','**/reports/*/*.json') for p in BASE.rglob(pattern)]
    files+=list(REG.glob('*.json'))
    return tuple(sorted((str(p.relative_to(BASE.parent.parent.parent)),p.stat().st_mtime_ns,p.stat().st_size) for p in files))
def supervise(phase,resume=True):
    marker=BASE/'supervisor.json';before=None
    try:
        while True:
            current=inputs()
            if current!=before:
                code,state=lifecycle(phase,False,resume)
                print(json.dumps(state,ensure_ascii=False),flush=True)
                before=current
                if state.get('synthetic_finished') or state.get('project_complete') or phase=='develop' and state['status']=='DEVELOPMENT_COMPLETE':
                    return code
            save(marker,dict(active=True,pid=__import__('os').getpid(),updated_epoch=time.time(),phase=phase,receipt_files=len(current)))
            time.sleep(10)
    finally:
        save(marker,dict(active=False,pid=__import__('os').getpid(),updated_epoch=time.time(),phase=phase))
