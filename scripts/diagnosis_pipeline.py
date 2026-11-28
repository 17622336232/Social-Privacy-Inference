"""Checkpoint-aware runner for the bounded synthetic development study."""
import hashlib,json,time
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.paired_diagnosis import WORK,ART,REG
from src.study_io import load,save,put,canonical,rows,digest
from src.study_tasks import RUN,register
from src.launch_review import review
PUBLIC=ART/'paper/diagnosis_v2'
def checksums():
    files=[p for p in PUBLIC.glob('*') if p.is_file() and p.name!='SHA256SUMS']
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}
def verify_public():
    expected=load(PUBLIC/'SHA256SUMS') if (PUBLIC/'SHA256SUMS').is_file() else {}
    if not expected or expected!=checksums():raise ValueError('Public development outputs missing or changed')
    return {'status':'VERIFIED_PUBLIC_CHECKPOINT','files':len(expected),'independent_tests':load(PUBLIC/'results.json')['gates']['formal_jobs']}
def required_tickets():
    expected={'alignment_tickets.json':32,'rank_bfs.json':16,'pathread_bfs.json':4,'nav_tickets.json':8,'nav_readers.json':8,'free_tickets.json':16,'card_tickets.json':12,'control_tickets.json':8}
    refs=set()
    for name,n in expected.items():
        if not (WORK/name).is_file():return None
        m=load(WORK/name);ts=[t for x in m.values() for t in x.values()]
        # Identical material is reusable, e.g. if two methods reach the same endpoint.
        if len(ts)!=n:raise ValueError('Registered task list incomplete: '+name)
        refs.update(ts)
    if not (WORK/'proof_boundaries.json').is_file():return None
    for case in load(WORK/'proof_boundaries.json'):refs.update(a['ticket'] for a in case['arms'].values())
    return refs
def execute(offline=True):
    refs=required_tickets()
    if refs is None:
        state={'status':'PRIVATE_REPLAY_INPUTS_REQUIRED','human_status':'HUMAN_VALIDATION_PENDING','details':'Use the complete development reproduction bundle or materialize the listed inputs and registered independent output receipts. Public integrity can be checked with --phase verify.'}
        if (PUBLIC/'SHA256SUMS').exists():state['public']=verify_public()
        return 75,state
    missing=[t for t in sorted(refs) if not (RUN/t/'raw.txt').is_file()]
    if missing:
        if not offline:
            from scripts.subscribed_worker import run_tickets
            result=run_tickets(missing,'development-restore-'+digest(missing)[:16])
            missing=[t for t in missing if not (RUN/t/'raw.txt').is_file()]
        if missing:return 75,{'status':'PENDING_NATIVE_RECEIPTS','pending_count':len(missing),'offline':offline,'human_action_for_synthetic':False}
    from scripts.score_semantics import score,summarize
    from scripts.unprompted_diagnosis import calculate
    from scripts.score_search_diagnosis import run
    from scripts.identity_retest import rerun,controls
    from scripts.card_diagnosis import score as cards
    from scripts.diagnosis_outputs import output
    from scripts.diagnosis_report import write
    from scripts.recover_diagnosis import run as recover
    # Do not overwrite historical probe outputs. New native answers are always distinct tickets.
    recover()
    cpu=time.process_time();sem=summarize(score());save(WORK/'semantic_summary.json',sem)
    free=calculate();repair=rerun();c=controls();n=run();card=cards()
    cpu_analytic=time.process_time()-cpu
    s=output(n,sem,free,repair,c,card);write(s);save(PUBLIC/'SHA256SUMS',checksums())
    save(WORK/'cpu_replay.json',{'cpu_seconds_deterministic_scoring':cpu_analytic,'excludes_native_model':True})
    gs=load(ART/'gates/gate_status.json')
    for gate,status,scope,evid in [
        ('G1','PARTIAL','程序真值检查与双会话盲核已执行。正式双分布导航样本量未达到。','paper/diagnosis_v2/quality.csv'),
        ('G2','PASS','公共读者在关键页与合法替代页的成对控制上有原文支持。','paper/diagnosis_v2/branches.csv'),
        ('G3','PARTIAL','强 GPT 同页、同档模型比较已执行。冻结方案已登记，实际后端 token 未回传。','paper/diagnosis_v2/systems.csv'),
        ('G4','SCIENTIFIC_NO_SIGNAL','配对复测和独立机制控制均未验证优于强 GPT 的完整主张。','paper/diagnosis_v2/results.json'),
        ('G5','PARTIAL','缺少正式规模的机制覆盖与有竞争力的开发证据。','gates/formal_launch_review.json')]:
        gs[gate]={'status':status,'scope':scope,'evidence':evid}
    save(ART/'gates/gate_status.json',gs)
    st=load(ART/'status.json')
    st.update(stages=gs,overall='BOUNDED_DEVELOPMENT_NEGATIVE',formal_test_runs=0,submission_ready=False,
              checkpoint='paper/diagnosis_v2/results.json',resume='python scripts/run_pipeline.py --phase all --resume --offline',
              public_recovery_command='python scripts/run_pipeline.py --phase verify --resume --offline',
              human_review='HUMAN_VALIDATION_PENDING',human_blocks_synthetic=False,raw_replay_available_in_public_checkout=False,scientific_no_signal=True)
    save(ART/'status.json',st)
    return 0,{'status':st['overall'],'new_experimental_receipts':s['cost']['responses'],'formal_allowed':s['gates']['formal_allowed'],'formal_jobs':0,'human_blocks_synthetic':False}
def formal(offline=True):
    state=review(ART)
    if not state['launch_allowed']:return 3,{'status':'FORMAL_NOT_AUTHORIZED','checks':state['checks'],'dispatched':0}
    # Frozen study provides its own locked job manifest. Transport never receives scoring keys.
    frozen=load(ART/'freeze_manifest.json');ref=frozen.get('visible_jobs')
    if not ref:return 3,{'status':'MISSING_FROZEN_VISIBLE_JOB_MANIFEST','dispatched':0}
    root=(ART/'local/formal').resolve();spec=(ART/ref['path']).resolve()
    if not spec.is_relative_to(root) or hashlib.sha256(spec.read_bytes()).hexdigest()!=ref['sha256']:raise ValueError('unfrozen formal job manifest')
    permitted=set(load(ART/'test_manifest.json')['groups']); jobs=[]
    for j in load(spec):
        if j['group'] not in permitted or j['model']!='gpt-6.1-terra' or j['effort']!='medium':raise ValueError('frozen group/model mismatch')
        path=(root/j['public_path']).resolve()
        if not path.is_relative_to(root) or not ('snapshot' in path.parts or 'visible' in path.parts) or {'private','hidden'}&set(path.parts):raise ValueError('non-public source in formal input')
        if j['kind']=='static':
            if hashlib.sha256(path.read_bytes()).hexdigest()!=j['input_sha256']:raise ValueError('changed input')
            jobs.append(register('formal-'+digest(j)[:22],'static',j['instructions'],load(path)))
        elif j['kind']=='navigation':
            from src.navigation import Replay
            if Replay(path,j['budget']).version!=j['snapshot_digest']:raise ValueError('changed graph')
            jobs.append(register('formal-'+digest(j)[:22],'navigation',j['instructions'],snapshot=path,budget=j['budget']))
        else:raise ValueError('unknown formal method')
    pending=[t for t in jobs if not (RUN/t/'raw.txt').exists()]
    if pending and not offline:
        from scripts.subscribed_worker import run_tickets
        run_tickets(pending,'formal-'+digest([ref['sha256'],pending])[:18])
    pending=[t for t in jobs if not (RUN/t/'raw.txt').exists()]
    return (75 if pending else 0),{'status':'FORMAL_VISIBLE_QUEUE_PENDING' if pending else 'FORMAL_PREDICTIONS_SEALED','pending':len(pending),'sealed':len(jobs)-len(pending)}
