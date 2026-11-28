"""Match each completed subscription response to its input, dispatch and visible trace."""
from datetime import datetime
from collections import defaultdict
from pathlib import Path
from hashlib import sha256
import sys,json
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import load,save,rows,lines,digest,canonical
from src.study_tasks import RUN
from scripts.paired_diagnosis import WORK

def record():
    jobs={}
    def bind(t,session,batch):
        if t in jobs and jobs[t]!=(session,batch):raise ValueError('receipt assigned twice')
        jobs[t]=(session,batch)
    for method,cs in load(WORK/'alignment_tickets.json').items():
        for case,t in cs.items():
            p={'direct':'readglobal','source':'readfactors'}.get(method,'sem'+method)
            bind(t,p+case[0].lower(),'alignment')
    for m,ts in load(WORK/'rank_bfs.json').items():
        name={'general-full':'choicefullg','general-masked':'choicemaskg','source-full':'choicefulls','source-masked':'choicemasks'}[m]
        for t in ts.values():bind(t,name,'source_diagnosis')
    for fs in load(WORK/'pathread_bfs.json').values():
        for t in fs.values():bind(t,'closurecontrols','source_diagnosis')
    cases=load(WORK/'proof_boundaries.json')
    assignment=['ab','cd','ba','dc','ab','cd']
    for c,key in zip(cases,assignment,strict=True):
        for j,w in zip(('proof','alternative'),key):bind(c['arms'][j]['ticket'],'wread_'+w,'proof_boundary')
    manifest=load(ROOT/'artifacts/pilot/pilot4_revised.json')
    group_order=[r['group'] for r in manifest['groups']]
    for mode,ts in load(WORK/'nav_tickets.json').items():
        for g,t in ts.items():bind(t,'nav'+('g' if mode=='general' else 'p')+str(group_order.index(g)),'navigation')
    # Session assignments are dispatch provenance, independent of a prediction's outcome.
    one={('general',2),('priority',0),('general',3),('priority',1)}
    for mode,ts in load(WORK/'nav_readers.json').items():
        for g,t in ts.items():bind(t,'endreader_'+('one' if (mode,group_order.index(g)) in one else 'two'),'navigation')
    for mode,ts in load(WORK/'free_tickets.json').items():
        for case,t in ts.items():bind(t,('freeglobal' if mode=='direct' else 'freefactors')+case[0].lower(),'unprompted')
    for m,ts in load(WORK/'card_tickets.json').items():
        for t in ts.values():bind(t,{'full':'cards_a','no_comment':'cards_b','no_card_title':'cards_c'}[m],'profile_cards')
    for m,ts in load(WORK/'control_tickets.json').items():
        for t in ts.values():bind(t,{'qa1':'control_qaone','qa2':'control_qatwo','direct':'control_read','source':'control_source'}[m],'repair_control')
    ledger=[]
    for t,(session,batch) in sorted(jobs.items()):
        f=RUN/t;ctl=load(f/'control.json');original=(f/'raw.txt').read_text()
        if json.loads(original)!=load(f/'answer.json'):raise ValueError('raw response differs from parsed answer')
        trace=rows(f/'trace.jsonl');assert trace[-1]['op']=='submit' and trace[-1]['raw_sha']==digest(original)
        assert ctl['model']=='gpt-6.1-terra' and ctl['effort']=='medium'
        visits=sum(x['op']=='visit' for x in trace)
        if ctl['kind']=='navigation':
            ib=sum(len(canonical(x['observation']).encode()) for x in trace if 'observation' in x)
        else:
            inp=(f/'input.txt').read_text()
            assert all(x['input_sha']==digest(inp) for x in trace if x['op']=='read')
            ib=len(inp.encode())
        hashes={p.name:sha256(p.read_bytes()).hexdigest() for p in f.iterdir() if p.name in ('input.txt','raw.txt','trace.jsonl','control.json','state.json','answer.json')}
        ledger.append(dict(ticket=t,session=session,batch=batch,model=ctl['model'],effort=ctl['effort'],phase=ctl['kind'],visits=visits,returned_input_bytes=ib,answer_bytes=len(original.encode()),action_bytes=sum(len((x.get('raw_action') or '').encode()) for x in trace),start=trace[0]['utc'],finish=trace[-1]['utc'],files=hashes))
    lines(WORK/'new_receipts.jsonl',ledger)
    result={}
    for batch in sorted({x['batch'] for x in ledger}):
        g=[r for r in ledger if r['batch']==batch]
        seconds=(max(datetime.fromisoformat(r['finish']) for r in g)-min(datetime.fromisoformat(r['start']) for r in g)).total_seconds()
        logical=len(g)+sum(r['visits'] for r in g)
        if logical>200 or seconds>7200:raise ValueError('batch resource checkpoint required')
        result[batch]={'responses':len(g),'contexts':len({r['session'] for r in g}),'chosen_visits':sum(r['visits'] for r in g),'logical_boundaries':logical,'elapsed_window_s':seconds,'input_bytes':sum(r['returned_input_bytes'] for r in g),'completed_answer_bytes':sum(r['answer_bytes'] for r in g),'action_json_bytes':sum(r['action_bytes'] for r in g)}
    return {'responses':len(ledger),'native_contexts':len({r['session'] for r in ledger}),'chosen_visits':sum(r['visits'] for r in ledger),'batches':result,'model':'gpt-6.1-terra','effort':'medium','provider_tokens':None,'provider_backend_revision':None,'actual_backend_invocations':None,'new_paid_api_usd':0,'independent_author_contexts_separate':3,'author_cases_separate':6,'structural_author_repairs_before_score':1}
if __name__=='__main__':print(record())
