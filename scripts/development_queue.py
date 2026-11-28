"""Dispatch only the bounded batches of synthetic visible packets for this development cycle."""
from pathlib import Path
from scripts.development_v3 import WORK, OUT, REG
from scripts.subscription_reader import TransportError
from scripts.subscribed_worker import run_tickets
from src.study_tasks import RUN,register
from src.study_io import load,save,digest

def run_packets(directory,names,offline):
    pending=[]
    for name in names:
        source=directory/(name+'.json');dest=directory/(name+'.out.json')
        if not source.is_file():return 'visible_input_pending'
        if dest.is_file():continue
        if offline:pending.append(name);continue
        packet=load(source)
        ticket=register('v3-batch-'+digest([directory.name,name,packet])[:24],'static',packet['instructions'],packet['cases'])
        try:
            state=run_tickets([ticket],'v3-batch-'+directory.name+'-'+name,max_calls=2,max_seconds=360)
        except (OSError,TransportError) as exc:return 'subscription unavailable: '+str(exc)
        if state!='done':return state
        save(dest,load(RUN/ticket/'answer.json'))
    return 'waiting_for_responses' if pending else 'scored'

def additional(offline):
    from scripts import corpus_endpoint_audit as audit, frontier_development as frontier, frontier_rotation as rotation
    status={}
    for retest in [False,True]:
        directory=audit.folder(retest)
        if not (directory/'key.json').exists():
            if not all((WORK/s/'corpus_rows.jsonl').exists() for s in ('A','B')):
                status[directory.name]='synthetic_archive_required';continue
            if retest and not (audit.BASE/'choose.json').exists():
                status[directory.name]='first_sample_required';continue
            audit.prepare(retest)
        status[directory.name]=run_packets(directory,['choose','audit1','audit2'],offline)
        if status[directory.name]=='scored':
            summary=audit.score(retest)
            if any(summary[k]['review_required'] for k in ('contact','profile')):
                status[directory.name]='semantic_adjudication_pending'
    for equal in (False,True):
        directory=frontier.folder(equal)
        if not all((directory/f'writer{i}.json').exists() for i in (1,2)):
            status[directory.name]='registered_independent_author_packets_required';continue
        if not (directory/'key.json').exists():frontier.prepare(equal)
        state=run_packets(directory,frontier.ARMS+['audit1','audit2'],offline)
        if state=='scored':
            frontier.reader_input(equal)
            state=run_packets(directory,['reader'],offline)
        if state=='scored':frontier.score(equal)
        status[directory.name]=state
    if status.get('equal_spend')=='scored':
        if not (rotation.BASE/'key.json').exists():rotation.prepare()
        state=run_packets(rotation.BASE,['direct','value'],offline)
        if state=='scored':
            rotation.reader();state=run_packets(rotation.BASE,['reader'],offline)
        if state=='scored':rotation.score()
        status['cost_rotation']=state
    # Later registered development batches remain runnable after a negative result.
    # An input is eligible only when its digest matches a versioned registration.
    for spec in sorted((REG/'next_batches').glob('*.json')):
        job=load(spec);directory=WORK/'visible_batches'/spec.stem
        if job['scope']!='synthetic_development' or not 1<=len(job['jobs'])<=8:
            raise ValueError('invalid development scope or batch size')
        for name,sha in job['jobs'].items():
            if not name.isidentifier():raise ValueError('invalid packet name')
            path=directory/(name+'.json')
            if not path.is_file():status[spec.stem]='registered_visible_inputs_required';break
            if digest(load(path))!=sha:raise ValueError('changed frozen development input')
        else:status[spec.stem]=run_packets(directory,list(job['jobs']),offline)
    return status
