"""Analyze alignment errors and shared-session sensitivity without changing predictions."""
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
import csv
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v5_corpus_audit import emit
from scripts.v6_alignment_study import ARMS, LABELS, PAPER, PREDICTORS, STORE, metric
from src.study_io import load, save
from src.v6_alignment import parse


def as_time(v):
    return datetime.fromisoformat(v)


def load_rows(path):
    with path.open() as file:
        return list(csv.DictReader(file))


def percentile_interval(samples,rng):
    draws=rng.choice(samples,(10000,len(samples))).mean(axis=1)
    return float(np.quantile(draws,.025)),float(np.quantile(draws,.975))


def review():
    rows=load_rows(STORE/'alignment_scored_rows.csv')
    batches={}
    contexts=set()
    native=[]
    extraction={}
    for arm in ARMS:
        for p in sorted((STORE/'mechanism'/arm).glob('batch_*/receipt.json')):
            receipt=load(p)
            session=load(p.with_name('session.json'))
            memo=load(p.with_name('reader_context.json'))
            assert memo['native_context'] not in contexts and memo['fork_turns']=='none'
            contexts.add(memo['native_context'])
            assert session['model']==memo['model']==receipt['model']
            assert session['effort']==memo['reasoning_effort']==receipt['effort']
            batch=memo['batch']
            for g in receipt['groups']:
                assert batches.setdefault(g,batch)==batch
            native.append(dict(arm=arm,batch=batch,groups=len(receipt['groups']),
                input_bytes=receipt['input_bytes'],output_bytes=receipt['output_bytes'],
                wall_seconds=(as_time(receipt['accepted_utc'])-as_time(session['first_read_utc'])).total_seconds(),
                input_sha256=receipt['input_sha'],reply_sha256=receipt['answer_sha']))
            if arm=='extract':
                answers={a['group']:a for a in load(p.with_name('answer.json'))['groups']}
                for case in load(p.with_name('request.json'))['groups']:
                    group=case['group']
                    extraction[group]=(case,parse(case,answers[group]))

    by_group=[]
    by_difficulty=[]
    for arm in PREDICTORS:
        for kind in LABELS:
            cases=[r for r in rows if r['arm']==arm and r['kind']==kind]
            for criterion in ('construction','blind_reference','agreement'):
                field='reference' if criterion=='blind_reference' else 'construction'
                review_cases=[r for r in cases if criterion!='agreement' or r['reference']==r['construction']]
                for g in sorted(batches):
                    group=[r for r in review_cases if r['group']==g]
                    stats=metric(group,kind,field,criterion)
                    if stats:
                        by_group.append(dict(arm=arm,criterion=criterion,kind=kind,group=g,
                            distribution=group[0]['distribution'],batch=batches[g],**stats))
                for level in sorted({r['difficulty'] for r in cases}):
                    stratum=[r for r in review_cases if r['difficulty']==level]
                    stats=metric(stratum,kind,field,criterion)
                    if stats:
                        by_difficulty.append(dict(arm=arm,criterion=criterion,kind=kind,difficulty=level,
                            groups=len({r['group'] for r in stratum}),**stats))

    intervals=[]
    lookup={(r['criterion'],r['arm'],r['kind'],r['group']):r for r in by_group}
    for criterion in ('construction','blind_reference','agreement'):
        for kind in LABELS:
            for metric_name in ('macro_f1','same_f1') if kind=='pairs' else ('macro_f1',):
                for comparator in ('direct','local','local_rule'):
                    grouped=defaultdict(list)
                    for group,batch in sorted(batches.items()):
                        meth=lookup.get((criterion,'global_constraint',kind,group),{})
                        comp=lookup.get((criterion,comparator,kind,group),{})
                        a,b=meth.get(metric_name),comp.get(metric_name)
                        if a is not None and b is not None:
                            grouped[batch].append(a-b)
                    if not grouped:
                        continue
                    delta=[d for block in grouped.values() for d in block]
                    rng=np.random.default_rng(6109)
                    gl,gu=percentile_interval(delta,rng)
                    bl,bu=percentile_interval([float(np.mean(b)) for b in grouped.values()],rng)
                    intervals.append(dict(criterion=criterion,kind=kind,metric=metric_name,
                        comparator=comparator,groups=len(delta),shared_session_blocks=len(grouped),
                        paired_difference=float(np.mean(delta)),group_95_lower=gl,group_95_upper=gu,
                        block_95_lower=bl,block_95_upper=bu))

    emit(PAPER/'alignment_dev_by_group.csv',by_group)
    emit(PAPER/'alignment_dev_difficulty.csv',by_difficulty)
    emit(PAPER/'alignment_dev_session_sensitivity.csv',intervals)
    emit(PAPER/'alignment_dev_observed_resources.csv',native)
    discrepancies=[]
    for r in rows:
        if r['arm']=='direct' and r['reference']!=r['construction']:
            discrepancies.append({k:r[k] for k in ('group','distribution','kind','index','difficulty','construction','reference')})
    save(STORE/'alignment_reference_discrepancies.json',discrepancies)
    mismatch=Counter()
    for row in rows:
        if row['arm']!='global_constraint' or row['construction']!=row['reference'] or row['prediction']==row['reference']:
            continue
        case,observations=extraction[row['group']]
        question=case[row['kind']][int(row['index'])]
        axes=()
        if row['kind']=='pairs':
            first=observations[question['a']]['coordinates']
            second=observations[question['b']]['coordinates']
            axes=tuple(sorted(k for k in set(first)&set(second) if first[k]!=second[k]))
        mismatch[row['kind'],row['difficulty'], row['reference'], row['prediction'], axes]+=1
    emit(PAPER/'alignment_dev_error_axes.csv',[
        dict(kind=k,difficulty=d,reference=r,prediction=p,conflicting_axes=' '.join(axes),count=count)
        for (k,d,r,p,axes),count in sorted(mismatch.items())])
    return {'contexts':len(contexts),'disagreements':len(discrepancies)}


if __name__=='__main__':
    print(review())
