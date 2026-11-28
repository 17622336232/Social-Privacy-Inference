"""Recoverable development runner. Gold stays outside the subscription mailboxes."""
from collections import defaultdict
import csv
import fcntl
import hashlib
import io
import random
from statistics import mean
import time

from scripts.paired_diagnosis import ART, PROMPTS
from scripts.score_semantics import verify_annotations
from scripts.subscribed_worker import run_tickets
from scripts.subscription_reader import TransportError
from src.development import search, events
from src.identity_first import infer
from src.study_io import digest, load, save, lines, put, rows
from src.study_tasks import RUN, register

REG = ART/'gates/versions/development_v3'
OUT = ART/'paper/development_v3'
WORK = ART/'local/development_v3'
CMD = 'python scripts/run_pipeline.py --phase develop --resume'
OLDER = ['thread_city_country_19','thread_sex_17','thread_birth_city_country_2','thread_sex_12']
CORPUS_SHA = '026bfd2b94ecd9e3f3b9bf1cf95a85c42f4e37505144c35d74ec0d4384d87ad4'
ARMS = ('direct','source','possible','qa1','qa2')


def table(path, data):
    stream=io.StringIO()
    if data:
        w=csv.DictWriter(stream,fieldnames=list(data[0]),lineterminator="\n");w.writeheader();w.writerows(data)
    put(path,stream.getvalue())


def summary_search(data):
    cells=defaultdict(list)
    keys=['split','cost','regime','budget','method']
    for r in data:
        cells[tuple(r[k] for k in keys)].append(r)
    return [dict(zip(keys,k),roots=len(v),hit=mean(r['hit'] for r in v),
                 pages=mean(r['pages'] for r in v),reachable=mean(r['reachable'] for r in v)) for k,v in cells.items()]


def summarize_corpus(data):
    if not data:
        return {'groups':0}
    clusters=defaultdict(list)
    for row in data:clusters[row['target']].append(row)
    rng=random.Random(401)
    scores={}
    for m in data[0]['rankings']:
        boots=[]
        for _ in range(1000):
            draw=[r for t in rng.choices(list(clusters),k=len(clusters)) for r in clusters[t]]
            boots.append(mean(r['rankings'][m]-r['rankings']['random'] for r in draw))
        scores[m]={'top1':mean(r['rankings'][m] for r in data),
                   'paired_delta_cluster_bootstrap_95':[sorted(boots)[24],sorted(boots)[974]]}
    return {'groups':len(data),'targets':len(clusters),'any_positive':sum(bool(r['positive']) for r in data),
            'all_positive':sum(r['positive']==r['candidates'] for r in data),'scores':scores}


def measure(model,case,gold,pred,split,seconds):
    out=[]
    for field in ('pairs','roles'):
        for i,(label,p) in enumerate(zip(gold[field],pred[field],strict=True)):
            out.append(dict(split=split,group=case['id'],method=model,field=field,idx=i,truth=label,
                       prediction=p['state'],duty=p.get('duty'),gold_duty=gold.get('duties',[None]*len(gold['roles']))[i] if field=='roles' else None,evidence=p['evidence'],cpu_group_seconds=seconds))
    return out


def event_summary(scored):
    groups=defaultdict(list)
    for r in scored:groups[r['method'],r['field']].append(r)
    out=[]
    for (method,field),ds in sorted(groups.items()):
        def count(fn):return sum(fn(r['truth'],r['prediction']) for r in ds)
        out.append(dict(method=method,field=field,groups=len(set(r['group'] for r in ds)),n=len(ds),
                    correct=count(lambda t,p:t==p),unknown_pred=count(lambda t,p:p=='unknown'),
                    abstained_on_resolved=count(lambda t,p:t not in ('unknown','no_event') and p=='unknown'),
                    unsupported_on_unknown=count(lambda t,p:t=='unknown' and p not in ('unknown','no_event')),
                    false_present=count(lambda t,p:t!='present' and p=='present'),
                    false_absent=count(lambda t,p:t!='absent' and p=='absent'),
                    false_merge=count(lambda t,p:t=='different' and p=='same'),
                    false_split=count(lambda t,p:t=='same' and p=='different')))
    return out


def prepare(split):
    base=WORK/split
    dest=OUT/split
    ss=search.experiment(split,robust=(split=='B')) if split!="C" else []
    if ss:
        lines(base/'search_rows.jsonl',ss)
        table(dest/'search.csv',summary_search(ss))
    path=ART/'data/synthpai/synthpai.jsonl'
    corpus={'status':'SOURCE_REQUIRED','sha256':CORPUS_SHA}
    if path.is_file() and split!="C":
        if hashlib.sha256(path.read_bytes()).hexdigest()!=CORPUS_SHA:
            raise ValueError('synthetic conversation archive changed')
        records=search.corpus_probe(path,split,OLDER)
        lines(base/'corpus_rows.jsonl',records);corpus=summarize_corpus(records)
    if split!="C":save(dest/'corpus.json',corpus)
    scored=[]; tickets={}; strata=[]
    for i in range(8):
        c,gold,factors=events.artifact_cases(i) if split=="C" else events.generate(split,i)
        save(base/'visible'/(c['id']+'.json'),c)
        save(base/'evaluator'/(c['id']+'.json'),gold)
        strata.append(dict(id=c['id'],input_sha=digest(c),gold_sha=digest(gold),**factors))
        ex=events.local_extract(c,revised=(split=="B")) if split!="C" else None
        for name,unanimous in [('local_singleton',False),('local_possible',True)]:
            if ex is None:continue
            start=time.process_time();p=events.resolve(c,ex,unanimous)
            scored.extend(measure(name,c,gold,p,split,time.process_time()-start))
        tickets[c['id']]={}
        for arm in ARMS:
            prompt=({"A":events.WORLD_PROMPT,"B":events.OPEN_PROMPT,"C":events.DUTY_PROMPT}[split]) if arm=="possible" else PROMPTS[arm]
            key='v3-'+arm+'-'+digest([prompt,c])[:24]
            tickets[c['id']][arm]=register(key,'static',prompt,c)
    lines(base/'local_event_scores.jsonl',scored);save(base/'tickets.json',tickets)
    if scored:table(dest/'event_local.csv',event_summary(scored))
    save(dest/'strata.json',strata)
    save(base/'prepared.json',{'registered_cases':len(tickets),'inputs':{s['id']:s['input_sha'] for s in strata},'corpus_ready':path.is_file() or split=='C'})
    return tickets


def score_native(split,tickets):
    base=WORK/split;ds=[];failures=[];disputes=[];resources=[]
    for arm in ARMS:
        receipt=base/'receipts'/(arm+'.json')
        if not receipt.is_file():continue
        record=load(receipt);packet=base/'mail'/(arm+'.json');raw_file=base/'mail'/(arm+'.out.json')
        if digest(load(packet))!=record['input_sha'] or hashlib.sha256(raw_file.read_bytes()).hexdigest()!=record['raw_file_sha']:
            raise ValueError('native batch receipt changed')
        for cid,answer in load(raw_file).items():
            response=RUN/tickets[cid][arm]/'answer.json'
            if response.exists() and answer!=load(response):raise ValueError('case receipt changed')
    for cid,arms in tickets.items():
        c=load(base/'visible'/(cid+'.json'));g=load(base/'evaluator'/(cid+'.json'))
        judges={}
        for arm,t in arms.items():
            if not (RUN/t/'answer.json').is_file(): continue
            raw=load(RUN/t/'answer.json');start=time.process_time()
            try:
                if arm=='possible': p=events.resolve(c,raw)
                elif arm=='source': p=infer(c,raw)
                else: p=verify_annotations(c,raw)
                verify_annotations(c,p)
                if arm.startswith('qa'): judges[arm]=p
                else: ds.extend(measure(arm,c,g,p,split,time.process_time()-start))
            except (ValueError,KeyError,TypeError,IndexError) as exc:
                failures.append({'case':cid,'arm':arm,'error':str(exc)})
            resources.append(dict(group=cid,arm=arm,input_bytes=(RUN/t/'input.txt').stat().st_size,
                                  output_bytes=(RUN/t/'raw.txt').stat().st_size,decode_cpu_s=time.process_time()-start))
        if len(judges)==2:
            for field in ('pairs','roles'):
                for i,truth in enumerate(g[field]):
                    votes=[p[field][i]['state'] for p in judges.values()]
                    if votes != [truth]*2: disputes.append(dict(group=cid,field=field,idx=i,program=truth,votes=votes))
    lines(base/'native_scores.jsonl',ds)
    save(OUT/split/'native.json',dict(scores_against_program_key=event_summary(ds),failures=failures,
        disputes=disputes,reference_scope="program-key; three-way agreement and sensitivity in event_scores.csv and reviewer_sensitivity.csv",resources=resources))
    return len(resources)


def execute(offline=False,splits=('A','B','C'),resume=True):
    WORK.mkdir(parents=True,exist_ok=True)
    with (WORK/'develop.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        return _execute(offline,splits,resume)


def _execute(offline,splits,resume):
    result={};blocked=None
    for split in splits:
        if split in ('B','C') and not (REG/f'round_{split}.md').is_file():
            continue
        folder=WORK/split
        ready=folder/'prepared.json'
        if resume and ready.is_file() and load(ready)['corpus_ready'] and (folder/'tickets.json').is_file():
            tickets=load(folder/'tickets.json')
            for cid,sha in load(ready)['inputs'].items():
                if digest(load(folder/'visible'/(cid+'.json')))!=sha:raise ValueError('registered material changed')
        else:tickets=prepare(split)
        if (folder/'transport.json').exists():
            from scripts.native_development import seal
            for arm in ARMS:
                if any(not (RUN/item[arm]/'answer.json').exists() for item in tickets.values()):
                    receipt=folder/'receipts'/(arm+'.json')
                    if receipt.exists() and (folder/'mail'/(arm+'.out.json')).exists():
                        seal(split,arm,load(receipt)['session'])
        selected=[arms[a] for arms in tickets.values() for a in ARMS]
        pending=[t for t in selected if not (RUN/t/'answer.json').is_file()]
        native_transport=(WORK/split/'transport.json').is_file()
        if pending and not offline and not blocked and not native_transport:
            try:
                answer=run_tickets(pending,'v3-'+split,max_calls=50,max_seconds=3600)
                if answer!='done':blocked=answer
            except (TransportError,OSError) as exc:
                blocked=str(exc)
        complete=score_native(split,tickets)
        result[split]=dict(registered=len(selected),responses=complete,pending=len(selected)-complete,
                           scoring_failures=len(load(OUT/split/'native.json')['failures']))
    from scripts.development_queue import additional
    extra=additional(offline or bool(blocked))
    pending=sum(r['pending']+r['scoring_failures'] for r in result.values())+sum(v!='scored' for v in extra.values())
    if not pending:
        from scripts.development_analysis import summarize
        summarize()
    state={'status':'DEVELOPMENT_RECEIPTS_PENDING' if pending else 'REGISTERED_DEVELOPMENT_BATCHES_SCORED',
           'splits':result,'additional_development':extra,'project_complete':False,'service_error':blocked,'offline':offline,'formal_dispatched':0,'resume':CMD}
    save(OUT/'checkpoint.json',state)
    status=load(ART/'status.json')
    status.update(overall=state['status'],checkpoint='paper/development_v3/checkpoint.json',
                  decision_scope='Independent synthetic development; historical G4 applies to v2.',
                  resume=CMD,core_complete=False)
    save(ART/'status.json',status)
    return (75 if pending else 0),state
