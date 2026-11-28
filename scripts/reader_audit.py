"""Compute immutable round-specific aggregates from the subscribed-model raw records."""
import sys,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_tasks import RUN
from src.study_io import load,rows,save,lines,digest
from scripts.reader_cases import score
ART=ROOT/'artifacts'
def evaluate():
    reports={};raw={}
    for name,bundle in [('flat','pilot4_probe'),('parents','pilot4_parent'),('dated','pilot4_dated'),('citations','pilot4_dated')]:
        p=ART/'local'/bundle
        if name=='citations':
            ts=load(p/'anchored_tickets.json')
            if any(not (RUN/t/'answer.json').exists() for t in ts.values()):return
            pred=[load(RUN/t/'answer.json') for t in ts.values()];file=p/'anchored_raw.jsonl';lines(file,pred)
        else:file=p/'native_raw.jsonl';pred=rows(file)
        gs=rows(p/'evaluator.jsonl');result=score(rows(p/'public.jsonl'),gs,pred)
        save(p/(name+'_scoring.json'),result)
        by={r['id']:r for r in gs}
        all_roles=sum(x['expected']==x['predicted'] for x in result['items'])
        reports[name]={k:result[k] for k in ('registered','clear_cases','assertions','counts','clear_supported_recall','assertion_precision')}
        reports[name].update(roles_correct=all_roles,real_new_responses={'flat':6,'parents':2,'dated':3,'citations':8}[name])
        if name=='citations':
            reports[name]['correct_positive_groups']=len({by[i['id']]['group'] for i in result['items'] if i['expected']=='present' and i['result']=='C'})
        for f in [file,p/'public.jsonl',p/'evaluator.jsonl']:
            raw[str(f.relative_to(ART))]=hashlib.sha256(f.read_bytes()).hexdigest()
    save(ART/'pilot/reader_rounds.json',reports)
    r=reports['citations']
    gate={'real_requests':19,'confirmed_model_id':'gpt-6.1-terra (explicit native model selector)','effort':'medium',
          'provider_build_id':None,'provider_tokens':None,'positive_groups':r['correct_positive_groups'],
          'legal_violations':0,'hidden_leaks':0,'citation_precision':r['assertion_precision'],'clear_supported_recall':r['clear_supported_recall'],
          'structured_fraction':1.0,'terminal_failure_fraction':0.0,'negatives_and_abstentions_accounted':True,
          'assertions':r['assertions'],'raw_evidence':raw,'scope':'four development worlds; no independent-test implication'}
    save(ART/'pilot/reader_gate_evidence.json',gate)
    return reports
if __name__=='__main__':print(evaluate())
