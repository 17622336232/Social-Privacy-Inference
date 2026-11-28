"""Materialize, seal and score same-source alignment packets for isolated native readers."""
import argparse
from itertools import chain
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from scripts.v5_trials import file_lock, locked, stamp, visible
from scripts.v5_corpus_audit import emit
from src.study_io import digest, load, put, save
from src.v6_alignment import infer
from src.v6_worlds import BASE, release

SPLIT = 'dev_alignment'
STORE = BASE / SPLIT
PAPER = ROOT / 'artifacts/paper/v6'
ARMS = ('direct','local','extract','reference')
PREDICTORS = ('direct','local','local_rule','global_constraint')
LABELS = {'pairs':('same','different','unknown','no_event'),
          'roles':('present','absent','unknown','no_event')}
INSTRUCTIONS = """This is a fictional collection. Use only these unchanged original pages. Assess the questioned anchors and the named target. A publication date can differ from the event's actual date. Do not conflate different times of day or scopes of a nickname. Planned, canceled, unclear, and absent are distinct. For event comparisons, return same, different, unknown, or no_event. Use unknown for vaguely described occurrences and no_event for generic hobbies or object descriptions. For participation, return present, absent, unknown, or no_event. Presence means actually present at this occurrence, with explicit matching across source descriptions where needed. Absence requires evidence. Cite original fragment IDs. Do not use any other file."""
DIRECT = """ Return one JSON object {"groups":[{"group":"id","pairs":[{"label":"...","evidence":["fragment ID"],"reason":"..."}],"roles":[{"label":"...","evidence":["fragment ID"],"reason":"..."}]}]}; preserve query order and report all items."""
EXTRACT = """ Independently read each questioned anchor, using other text to interpret local references while keeping local names scoped. Do not decide the requested pairs or resolve aliases/participants using evidence spanning different anchors. Your output will be consumed by a deterministic solver. Emit one observation for each DISTINCT queried anchor. Normalize unambiguous time paraphrases to 上午 or 下午/晚上 as appropriate, and retain an explicit numbered turn when the turn phases don't imply the same slot. Bare article publication dates are never event dates. Use an empty value for each coordinate that cannot be read from the anchor and its local context. Return {"groups":[{"group":"id","mentions":[{"anchor":"fragment ID","event":"actual|cancelled|uncertain|no_event","coordinates":{"series":"activity name","day":"month/day in Chinese","venue":"venue name","slot":"observed time of day or explicit turn"},"aliases":[{"alias":"local alias","person":"name confirmed by this source","evidence":["anchor ID"]}],"participants":[{"person":"literal person, author name for I, or scoped alias","state":"present|absent|planned|unknown","evidence":["anchor ID"]}]}]}]}. Include the queried anchor ID in any evidence list. Prefer episode coordinates and source witness precision to completeness."""
STRATEGY = {
    'direct':DIRECT, 'local':' First extract the local event and participant claims separately from each source, then compare their meanings and conflicts using the same sources. '+DIRECT,
    'extract':EXTRACT, 'reference':' Independently inventory the minimal sufficient visible witnesses, retain unknowns wherever the evidence leaves plausible alternatives. '+DIRECT,
}


def batches():
    return sorted(p.stem for p in (STORE/'public').glob('*.json'))


def case(g):
    w = load(STORE/'public'/(g+'.json'))
    queries = load(STORE/'gold'/(g+'.json'))['probes']
    return {'group':g,'target':w['target'],'pages':[visible(p) for p in w['pages'].values()],
            'pairs':[{k:r[k] for k in ('a','b')} for r in queries['pairs']],
            'roles':[{'anchor':r['anchor']} for r in queries['roles']]}


def prepare():
    release(SPLIT,8)
    r = ROOT/'artifacts/gates/versions/v6/development_protocol.md'
    registration = {'split':SPLIT,'protocol_sha256':digest(r.read_text()),'groups':batches(),
                    'model':'gpt-6.1-terra','reasoning_effort':'medium','arms':ARMS,
                    'source_code_digests':{name:digest((ROOT/name).read_text()) for name in
                     ('scripts/v6_alignment_study.py','src/v6_alignment.py','src/v6_worlds.py')}}
    # JSON turns tuples into lists. Equality uses the wire representation.
    locked(STORE/'alignment_registration.json',json.loads(json.dumps(registration)))
    active=[]
    ids = batches()
    for arm in ARMS:
        for b in range(len(ids)//2):
            d = STORE/'mechanism'/arm/f'batch_{b:02d}'
            packet={'instructions':INSTRUCTIONS+STRATEGY[arm],'groups':[case(g) for g in ids[2*b:2*b+2]]}
            locked(d/'request.json',packet)
            if not (d/'receipt.json').exists():
                active.append({'arm':arm,'batch':b})
    return active


def labels(p, q, arm):
    if arm=='extract':
        return None
    valid = {f['id'] for page in p['pages'] for f in page['fragments']}
    out={}
    for k, whitelist in LABELS.items():
        rows=q[k]
        if len(rows)!=len(p[k]) or any(v['label'] not in whitelist or not v['evidence'] or set(v['evidence'])-valid for v in rows):
            raise ValueError('invalid '+k)
        out[k]=[v['label'] for v in rows]
    return out


def serve(arm, batch, op, path):
    d = STORE/'mechanism'/arm/f'batch_{batch:02d}'
    with file_lock(d):
        if (d/'receipt.json').exists():
            return {'status':'sealed'}
        packet=load(d/'request.json')
        session=d/'session.json'
        if not session.exists():
            save(session,{'first_read_utc':stamp(),'model':'gpt-6.1-terra','effort':'medium'})
        if op=='read':
            return packet
        raw=Path(path).read_text()
        answer=json.loads(raw)['groups']
        cases={r['group']:r for r in packet['groups']}
        if len(answer)!=len(cases) or {v['group'] for v in answer}!=cases.keys():
            raise ValueError('must supply all and only assigned groups')
        for q in answer:
            p=cases[q['group']]
            if arm=='extract':
                infer(p,q,True)
            else:
                labels(p,q,arm)
        put(d/'answer.json',raw)
        receipt={'accepted_utc':stamp(),'groups':sorted(cases),'model':'gpt-6.1-terra','effort':'medium',
                 'input_sha':digest(packet),'answer_sha':digest(answer),'input_bytes':(d/'request.json').stat().st_size,
                 'output_bytes':len(raw.encode('utf8'))}
        save(d/'receipt.json',receipt)
        return {'status':'sealed'}


def metric(rows, kind, field, mode):
    zs=[r for r in rows if r['kind']==kind]
    if not zs:
        return {}
    classes=LABELS[kind]
    fs={}
    for c in classes:
        den=sum(r['prediction']==c for r in zs)+sum(r[field]==c for r in zs)
        if den:
            fs[c]=2*sum(r['prediction']==r[field]==c for r in zs)/den
    counter=lambda t,p:sum(r[field]==t and r['prediction']==p for r in zs)
    return dict(n=len(zs),correct=sum(r['prediction']==r[field] for r in zs),
                macro_f1=sum(fs.values())/len(fs),
                same_f1=fs.get('same'),
                false_merge=counter('different','same') if kind=='pairs' else 0,
                false_split=counter('same','different') if kind=='pairs' else 0,
                same_withheld=counter('same','unknown') if kind=='pairs' else 0,
                wrong_attribution=counter('absent','present')+counter('no_event','present') if kind=='roles' else 0,
                unsupported_attribution=counter('unknown','present') if kind=='roles' else 0,
                unknown_correct=counter('unknown','unknown'),unknown_total=sum(r[field]=='unknown' for r in zs))


def score():
    todo=prepare()
    if todo:
        return {'pending':todo}
    results={}
    costs=[]
    for arm in ARMS:
        for path in sorted((STORE/'mechanism'/arm).glob('batch_*/receipt.json')):
            receipt=load(path)
            payload=load(path.with_name('request.json'));answer=load(path.with_name('answer.json'))['groups']
            assert receipt['input_sha']==digest(payload) and receipt['answer_sha']==digest(answer)
            start=load(path.with_name('session.json'))
            costs.append(dict(arm=arm,batch=path.parent.name,**start,**{k:v for k,v in receipt.items() if k!='model' and k!='effort'}))
            for p,q in zip(payload['groups'],[next(a for a in answer if a['group']==p['group']) for p in payload['groups']]):
                if arm=='extract':
                    results['local_rule',p['group']]=infer(p,q,False)
                    results['global_constraint',p['group']]=infer(p,q,True)
                else:
                    results[arm,p['group']]=labels(p,q,arm)
    rows=[]
    for g in batches():
        truth=load(STORE/'gold'/(g+'.json'))
        for arm in PREDICTORS:
            for k in LABELS:
                for i,q in enumerate(truth['probes'][k]):
                    rows.append(dict(group=g,arm=arm,distribution=truth['distribution'],kind=k,index=i,
                                     construction=q['truth'],difficulty=q['difficulty'],
                                     reference=results['reference',g][k][i],prediction=results[arm,g][k][i]))
    summary=[]
    for a in PREDICTORS:
        for dist in ('all','controlled','usage'):
            for m in ('all','agreement','blind_reference'):
                scope=[r for r in rows if r['arm']==a and (dist=='all' or r['distribution']==dist)
                                      and (m!='agreement' or r['reference']==r['construction'])]
                for k in LABELS:
                    row=metric(scope,k,'reference' if m=='blind_reference' else 'construction',m)
                    if row:
                        summary.append(dict(arm=a,stratum=dist,truth=m,kind=k,**row))
    rng=np.random.default_rng(6109)
    intervals=[]
    for strata in ('all','agreement','blind_reference'):
        for other in ('direct','local','local_rule'):
            for k in LABELS:
                for col in (('same_f1','accuracy') if k=='pairs' else ('macro_f1','accuracy')):
                    estimates=[]
                    roster=[]
                    for g in batches():
                        vs=[]
                        for a in ('global_constraint',other):
                            scope=[r for r in rows if r['group']==g and r['arm']==a and r['kind']==k and
                                   (strata!='agreement' or r['reference']==r['construction'])]
                            mr=metric(scope,k,'reference' if strata=='blind_reference' else 'construction',strata)
                            vs.append((mr['correct']/mr['n'] if col=='accuracy' else mr.get(col)) if mr else None)
                        if None not in vs:
                            estimates.append(vs[0]-vs[1]);roster.append(g)
                    if not estimates:
                        continue
                    samples=rng.choice(estimates,(10000,len(estimates))).mean(axis=1)
                    intervals.append(dict(truth=strata,arm='global_constraint',comparator=other,kind=k,metric=col,
                                          groups=len(roster),difference=float(np.mean(estimates)),
                                          lower=float(np.quantile(samples,.025)),upper=float(np.quantile(samples,.975))))
    emit(PAPER/'alignment_dev.csv',summary)
    emit(PAPER/'alignment_dev_paired.csv',intervals)
    emit(PAPER/'alignment_dev_resources.csv',costs)
    emit(STORE/'alignment_scored_rows.csv',rows)
    return {'status':'DEVELOPMENT_COMPLETE','responses':len(costs),'scored_predictions':len(rows)}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['prepare','score','read','submit'])
    p.add_argument('arm',choices=ARMS,nargs='?')
    p.add_argument('batch',type=int,nargs='?')
    p.add_argument('response',nargs='?')
    a=p.parse_args()
    val=prepare() if a.action=='prepare' else score() if a.action=='score' else serve(a.arm,a.batch,a.action,a.response)
    print(json.dumps(val,ensure_ascii=False,separators=(',',':')))
