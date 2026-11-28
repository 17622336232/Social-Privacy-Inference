"""Versioned semantic repair of the four-group development corpus; retain originals."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load,save,lines,rows,put,digest
from src.snapshot_builder import build
from src.evidence import Evidence
from src.study_tasks import register
from scripts.reader_cases import prepare,packet
ART=ROOT/'artifacts'
def run(inputs_only=False):
    original=load(ART/'pilot/pilot4_manifest.json')
    render=load(ROOT/'data/pilot4/disclosures.json')
    render[original['groups'][1]['group']]['reply']='我说7月10日那回呀。临时有事，到头来没去。倒是想问你，票根还有没有留着？'
    base=ART/'generated'/('pilot4-revised-'+digest([render,'background-v1'])[:16])
    seed=load(ART/'gates/development_protocol.json')['seed']
    gs=[]
    for g in original['groups']:
        gs.append(build(base,'pilot',g['index'],seed,render[g['group']],varied=True))
    m={'base':str(base.relative_to(ROOT)),'groups':gs,'distribution':'balanced_mechanism','ancestor':original['base'],'independent_test':False}
    save(ART/'pilot/pilot4_revised.json',m)
    for g in gs:
        ev=Evidence(base/'pilot'/g['group'])
        assert ev.target and len(ev.routes)==g['pages']
    old=ART/'local/pilot4_parent';out=ART/'local/pilot4_dated'
    oldq=rows(old/'public.jsonl')
    oldgold={x['id']:x for x in rows(old/'evaluator.jsonl')};newgold=[]
    oldanswers={} if inputs_only else {x['id']:x for x in rows(old/'native_raw.jsonl')}
    lookup={}; evals={}
    for g in gs:
        ev=Evidence(base/'pilot'/g['group']);evals[ev.target]=ev;lookup.update(ev.fragments)
    qs=[];cached=[];tasks={}
    for q in oldq:
        prior=digest(q)
        for f in q['fragments']:f['text']=lookup[f['id']]['text']
        gold=oldgold[q['id']]
        for group in gold['necessary_sets']:
            for span in group:
                f=lookup[span['fragment']];span.update(quote=f['text'],end=len(f['text']))
        gold['input_sha']=digest(q)
        if not inputs_only and prior==digest(q):cached.append(oldanswers[q['id']])
        qs.append(q);newgold.append(gold)
    # New paired read of a different dated source. Same wording, only the asked date differs.
    alt=next(q for q in qs if q['id']=='973e33dc95f32347');old_fragment=next(f for f in alt['fragments'] if f['id']=='5d9f4dc21b90571b67d9')
    from copy import deepcopy
    for day,expected in [('2026-06-14','present'),('2026-06-20','unknown')]:
        q=deepcopy(alt);q['fragments']=[old_fragment];q['event_date']=day;q['id']=digest([old_fragment,day,'day-control'])[:16]
        ev=evals[q['target']['id']]
        qs.append(q)
        newgold.append({'id':q['id'],'expected':expected,'input_sha':digest(q),'group':oldgold[alt['id']]['group'],
            'necessary_sets':[[{'fragment':old_fragment['id'],'quote':old_fragment['text']}]] if expected=='present' else []})
    lines(out/'public.jsonl',qs);lines(out/'evaluator.jsonl',newgold)
    if inputs_only:return qs
    prompt=load(ART/'local/pilot4_probe/native_batch_start.json')['prompt']
    lines(out/'cache.jsonl',cached)
    for q in qs:
        if q['id'] not in {a['id'] for a in cached}:tasks[q['id']]=register('dated-'+q['id'],'static',prompt,q)
    save(out/'tickets.json',tasks)
    logs=[Evidence(base/'pilot'/g['group']).audit('pilot',g['group']) for g in gs]
    lines(ART/'local/pilot4_revised_opportunity.jsonl',logs)
    return tasks
if __name__=='__main__':print(run())
