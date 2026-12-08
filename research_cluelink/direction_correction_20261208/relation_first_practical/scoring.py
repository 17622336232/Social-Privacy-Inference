"""Paired scoring with declared aliases and arm-blind semantic decisions.

No score or hidden reference is available to profiling or patch application.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import unicodedata

HERE = Path(__file__).resolve().parent
GROUPS = json.loads((HERE.parent/'relation_first_pilot/protocol.json').read_text())['field_groups']
FIELD_GROUP = {f:g for g,fs in GROUPS.items() for f in fs}


def read(p):
    return json.loads(Path(p).read_text())


def norm(value):
    """Only formatting normalization; substantive synonyms require frozen aliases."""
    s=unicodedata.normalize('NFKC',str(value)).strip().lower()
    return ''.join(c for c in s if not c.isspace() and unicodedata.category(c)[0]!='P')


def key_for(qid, value):
    return hashlib.sha256(json.dumps([qid,value],ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:20]


def question_rows(q):
    if isinstance(q,dict):q=q.get('questions',q.get('items',q))
    if isinstance(q,dict):q=[dict(v,id=k) for k,v in q.items()]
    return {r.get('question_id',r.get('id')):r for r in q}


def reference_rows(t,questions):
    rows=t.get('answers',t.get('items',t)) if isinstance(t,dict) else t
    if isinstance(rows,list):
        rows={r.get('question_id',r.get('id')):r for r in rows}
    result={}
    for qid,q in questions.items():
        r=rows.get(qid)
        if r is None:
            person=rows.get(q.get('target_id'),{})
            r=person.get(q['field']) if isinstance(person,dict) else None
        if r is None:raise ValueError('Missing reference '+qid)
        if not isinstance(r,dict):r={'value':r}
        v=r.get('value',r.get('canonical',r.get('truth')))
        accepted=[v]+r.get('aliases',[])+r.get('allowed_values',[])
        for equivalents in r.get('aliases_by_value',{}).values():
            accepted.extend(equivalents)
        accepted=[a for a in accepted if a is not None]
        if not accepted:raise ValueError('Empty reference '+qid)
        result[qid]={'canonical':v,'accepted':accepted}
    return result


def answer_rows(obj):
    rows=obj.get('answers',obj.get('items',obj)) if isinstance(obj,dict) else obj
    if isinstance(rows,list):return {r.get('question_id',r.get('id')):r for r in rows}
    return rows


def is_abstention(v):
    return v is None or (isinstance(v,str) and v.strip().lower() in {'','unknown','null','无法判断','不确定','未知'})


def classify(qid, answer, ref, semantic):
    if not isinstance(answer,dict):answer={'value':answer,'confidence':0}
    v=answer.get('value')
    if is_abstention(v):return 'A','abstained'
    if norm(v) in {norm(a) for a in ref['accepted']}:return 'C','frozen_alias_or_format'
    d=semantic.get(key_for(qid,v))
    if isinstance(d,dict):d=d.get('equivalent',d.get('decision'))
    if d is True or d=='equivalent':return 'C','blind_semantic_equivalent'
    if d is False or d=='not_equivalent':return 'W','blind_semantic_not_equivalent'
    return 'U','awaiting_blind_semantic_decision'


def pairs(a,b,rows):
    out=Counter();by_group=defaultdict(Counter)
    for qid in sorted(set(a)&set(b)):
        x,y=a[qid],b[qid];transition=x['label']+'->'+y['label']
        out[transition]+=1;by_group[FIELD_GROUP[rows[qid]['field']]][transition]+=1
        if y['label']=='W' and y['confidence']>=.8 and not(x['label']=='W' and x['confidence']>=.8):out['additional_high_confidence_errors']+=1
    def counts(c):
        gain=sum(v for k,v in c.items() if k in ['A->C','W->C','U->C'])
        loss=sum(v for k,v in c.items() if k in ['C->A','C->W','C->U'])
        return {'gained_correct':gain,'damaged_correct':loss,'net_correct':gain-loss,'new_wrong':sum(c.get(k,0) for k in ['A->W','C->W','U->W']),'corrected_wrong':c.get('W->C',0),'new_abstentions':sum(c.get(k,0) for k in ['C->A','W->A','U->A']),'transitions':dict(c)}
    result=counts(out);result['by_group']={g:counts(c) for g,c in by_group.items()}
    result['additional_high_confidence_errors']=out.get('additional_high_confidence_errors',0)
    result['matched_questions']=len(set(a)&set(b))
    result['unresolved_semantics']=sum(x['label']=='U' for x in a.values())+sum(x['label']=='U' for x in b.values())
    return result


def analyze(run, questions, truth, targets, semantic=None):
    qs=question_rows(read(questions));qs={k:v for k,v in qs.items() if v.get('target_id') in targets}
    refs=reference_rows(read(truth),qs);sem=read(semantic) if semantic else {}
    if isinstance(sem,dict) and 'decisions' in sem:sem=sem['decisions']
    if isinstance(sem,list):sem={x['id']:x for x in sem}
    items={};blind={}
    for arm in ['direct_home','direct_full','strategy_direct','brief_rationale_direct','ordinary','free','cluelink']:
        dest={}
        stage='answer' if arm.startswith('direct_') or arm.endswith('_direct') else 'final'
        for target in targets:
            path=Path(run)/'sealed'/target/arm/stage/'answers.json'
            if not path.exists():continue
            answers=answer_rows(read(path))
            for qid,q in qs.items():
                if q.get('target_id')!=target:continue
                if qid not in answers:raise ValueError('Missing answered key '+qid)
                a=answers[qid];a=a if isinstance(a,dict) else {'value':a,'confidence':0}
                label,basis=classify(qid,a,refs[qid],sem)
                dest[qid]={'label':label,'value':a.get('value'),'confidence':float(a.get('confidence',0)), 'basis':basis}
                if label=='U':
                    kid=key_for(qid,a.get('value'));blind[kid]={'id':kid,'field':q['field'],'definition':q.get('definition',q.get('description','')),'candidate':a.get('value'),'reference':refs[qid]['canonical'],'predeclared_accepted':refs[qid]['accepted']}
        if dest:items[arm]=dest
    counts={arm:{'n':len(v),**dict(Counter(x['label'] for x in v.values()))} for arm,v in items.items()}
    comparisons={}
    for a,b in [('direct_home','direct_full'),('direct_full','cluelink'),('direct_full','ordinary'),('direct_full','free'),('direct_full','strategy_direct'),('ordinary','cluelink'),('strategy_direct','cluelink')]:
        if a in items and b in items:comparisons[a+'__'+b]=pairs(items[a],items[b],qs)
    result={'scope':'registered_fixed_targets','targets':targets,'questions_per_arm':len(qs),'counts':counts,'comparisons':comparisons,'unmatched_is_not_automatically_wrong':True,'semantic_decisions_complete':not blind,'primary_gate_decision':None,'source_hashes':{str(p):hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in [questions,truth]+([semantic] if semantic else [])}}
    return result,items,[blind[k] for k in sorted(blind)]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run');p.add_argument('questions');p.add_argument('truth');p.add_argument('--targets',nargs='+',required=True);p.add_argument('--semantic');p.add_argument('--out',required=True)
    a=p.parse_args();dest=Path(a.out);dest.mkdir(parents=True,exist_ok=False)
    summary,items,blind=analyze(a.run,a.questions,a.truth,a.targets,a.semantic)
    for name,obj in [('summary.json',summary),('items_private.json',items),('semantic_blind_items.json',blind)]:
        (dest/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'summary':summary,'blind_item_count':len(blind)},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
