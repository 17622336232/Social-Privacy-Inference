"""Inventory quality, reproducible example selection, fixed-question reference sensitivity."""
from collections import defaultdict
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import load,rows,save
from src.v4_worlds import corpus_audit
from scripts.v4_mechanisms import BASE,OUT,classification,table
def materials(split):
    b=BASE/split;ws={p.stem:load(p) for p in sorted((b/'public').glob('*.json'))}
    gs=[load(b/'gold'/(g+'.json')) for g in ws]
    result=dict(corpus=corpus_audit(ws.values()),program=load(b/'quality_program.json'),
                strata={s:sum(g['distribution']==s for g in gs) for s in sorted({g['distribution'] for g in gs})})
    if (b/'evaluation/inventory_summary.json').exists():result['reviewed_reference']=load(b/'evaluation/inventory_summary.json')
    save(OUT/split/'dataset_audit.json',result)
    return ws
def examples(split,worlds):
    b=BASE/split
    ref=load(b/'evaluation/catalog.json')
    items=rows(b/'evaluation/assertions_consensus.jsonl')
    rr=load(b/'evaluation/summary.json')['metric_rows']
    acquired={(r['group'],r['arm']):set(r['covered_ids']) for r in rr}
    fs={g:{f['id']:f for pg in w['pages'].values() for f in pg['fragments']} for g,w in worlds.items()}
    examples={}
    for r in sorted(items,key=lambda x:(x['group'],x['arm'],x['line'],x['atom'])):
        g=r['group'];a=r['arm'];fact=ref[g].get(r['match'],{})
        key=None
        if a=='method' and r['status']=='correct' and r['match'] in acquired[g,a] and not fact.get('self_only',True):key='method_external'
        if a in ('method','method_full') and r['status'] in ('unsupported','wrong_person') and r['field']=='claim':key='method_error'
        if a=='full' and r['status']=='correct' and r['match'] in acquired[g,a]-acquired.get((g,'self'),set()) and not fact.get('self_only',True):key='source_increment'
        if a=='generic' and r['match'] in acquired[g,a]-acquired.get((g,'method'),set()) and r['status']=='correct':key='missed_by_method'
        if key and key not in examples:
            examples[key]=dict(r,reference=fact.get('text'),sources=[fs[g][i] for i in r['cites'] if i in fs[g]])
    for gid in sorted(worlds):
        if (gid,'method') not in acquired:continue
        seen=set(load(b/'views/method'/f'{gid}.json')['fragments'])
        for cid,fact in sorted(ref[gid].items()):
            proofs=[ss for ss in fact['supports'] if set(ss)<=seen]
            if fact['core'] and proofs and cid not in acquired[gid,'method']:
                examples['accessible_omission']=dict(group=gid,arm='method',text=fact['text'],status='available_unrecovered',sources=[fs[gid][k] for k in proofs[0]])
                break
        if 'accessible_omission' in examples:break
    save(OUT/split/'illustrative_cases.json',dict(selection='first by group, arm, report line and atom ID satisfying published criterion; illustrative only',cases=examples))
def sensitivity():
    base=BASE/'test/mechanisms'
    pr=load(base/'reference-0.json')['groups']
    preds={a:{r['group']:r for r in load(base/f'{a}-0.out.json')['groups']} for a in ('direct','ledger','reference')}
    records=[];disputes=[]
    for a in ['direct','ledger']:
        byref={k:defaultdict(list) for k in ('program','blind','agreement')}
        for r in pr:
            g=r['group'];program=load(BASE/'test/gold'/f'{g}.json')['probes']
            for key in ('pairs','roles'):
                pairings=list(zip(program[key],preds['reference'][g][key],preds[a][g][key],strict=True))
                for i,(p,b,q) in enumerate(pairings):
                    t=p['truth'];byref['program'][key].append((t,q));byref['blind'][key].append((b,q))
                    if t==b:byref['agreement'][key].append((t,q))
                    elif a=='direct':disputes.append(dict(group=g,field=key,index=i,program=t,blind=b,direct=q,ledger=preds['ledger'][g][key][i],question=r[key][i]))
        for ref,x in byref.items():
            pairs=x['pairs'];roles=x['roles']
            records.append(dict(arm=a,reference=ref,pair_exact=sum(t==v for t,v in pairs),pair_unknown_n=sum(t=='unknown' for t,v in pairs),
                pair_unknown_correct=sum(t==v=='unknown' for t,v in pairs),role_exact=sum(t==v for t,v in roles),**classification(x)))
    table(OUT/'test/fixed_event_reference_sensitivity.csv',records);save(OUT/'test/fixed_event_reference_disagreements.json',disputes)
if __name__=='__main__':
    sp=sys.argv[1];ws=materials(sp)
    if (BASE/sp/'evaluation/summary.json').exists():examples(sp,ws)
    if sp=='test' and all((BASE/'test/mechanisms'/f'{x}-0.out.json').exists() for x in ['direct','ledger','reference']):sensitivity()
