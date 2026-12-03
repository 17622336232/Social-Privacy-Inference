"""Receipt-only orchestration for frozen first-session confirmation jobs."""
import argparse
import datetime as dt
import json
import subprocess
from pathlib import Path
from experiment_io import digest, write_new
from frozen_pipeline import check_freeze

ROOT=Path(__file__).resolve().parents[1]
FREEZE=ROOT/'experiments/v82_confirmation/freeze_receipt.json'
STAGE=ROOT/'experiments/v82_confirmation_first'


def job(wid,arm):
    rows=json.loads((STAGE/f'{wid}.jobs.json').read_text())['jobs']
    return next(j for j in rows if j['arm']==arm)


def start(wid,arm):
    check_freeze(FREEZE);check_freeze(ROOT/'experiments/v82_selection/freeze_receipt.json')
    j=job(wid,arm);inp=Path(j['input']);run=Path(j['run_dir'])
    assert digest(inp)==j['input_sha256']
    packet=json.loads(inp.read_text());world=json.loads((ROOT/f'data/public_packets/{wid}.json').read_text())
    world['task_scope']='relations_and_profile'
    assert packet['world']==world and len(world['sources'])==j['source_count']
    assert not (run/'start.json').exists() and not (run/'raw.json').exists(), 'No hidden reruns'
    subprocess.run(['python',str(ROOT/'src/experiment_io.py'),'start','--input',str(inp),'--run-dir',str(run),
        '--worker-id',j['job_id'],'--model','gpt-6.1-sol','--reasoning','low'],check=True,stdout=subprocess.DEVNULL)
    write_new(run/'confirmation.preflight.json',{'recorded_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'freeze_sha256':digest(FREEZE),'selection_freeze_sha256':digest(ROOT/'experiments/v82_selection/freeze_receipt.json'),
        'job_id':j['job_id'],'input_sha256':digest(inp),'all_public_sources_retained':True,'sources':j['source_count'],
        'configured_model':'gpt-6.1-sol','reasoning':'low','fresh_context_required':True,
        'scope':'Configuration/hash receipt, not provider attestation or isolated model timing.'})
    print(json.dumps({'job_id':j['job_id'],'input':str(inp),'output':str(run/'raw.json'),'sources':j['source_count']}))


def finish(wid,arm):
    check_freeze(FREEZE);check_freeze(ROOT/'experiments/v82_selection/freeze_receipt.json')
    j=job(wid,arm);run=Path(j['run_dir'])
    p=subprocess.run(['python',str(ROOT/'src/experiment_io.py'),'finish','--run-dir',str(run),'--output',str(run/'raw.json')],capture_output=True,text=True)
    if not (run/'finish.json').exists():raise RuntimeError(p.stdout+p.stderr)
    receipt=json.loads((run/'finish.json').read_text())
    derived={'scope':'Incidental profile output is not a confirmatory profile evaluation.','status':'not_run_due_to_invalid_output'}
    if receipt['status']=='schema_validated':
        p=subprocess.run(['python',str(ROOT/'src/frozen_pipeline.py'),'postprocess-first','--freeze',str(FREEZE),'--run-dir',str(run)],capture_output=True,text=True)
        derived={'scope':derived['scope'],'status':'completed' if p.returncode==0 else 'failed_preserved','stdout':p.stdout,'stderr':p.stderr}
    write_new(run/'confirmation.derived_receipt.json',derived)
    print(json.dumps({'job_id':j['job_id'],'status':receipt['status'],'errors':receipt.get('errors',[]),
                      'derived_status':derived['status'],'raw_bytes':receipt['raw_bytes']}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['start','finish']);p.add_argument('world_id');p.add_argument('arm',choices=['direct','graph_prompt','source_graph'])
    a=p.parse_args();(start if a.action=='start' else finish)(a.world_id,a.arm)
