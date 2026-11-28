"""Independent inventory and legacy off-slot assertion sensitivity for the results."""
from collections import Counter
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v4_mechanisms import BASE,OUT,table
from src.study_io import load
def legacy():
    from scripts.score_search_diagnosis import WORK, RUN, worlds, match_facts
    folder=BASE/'historical'
    pkt=load(folder/'packet.json')['cases']
    cases={r['id']:r for r in pkt}
    votes={}
    for key in ('a','b'):
        votes[key]={r['id']:r['atoms'] for r in load(folder/f'review-{key}.json')['cases']}
        if set(votes[key])!=set(cases):raise ValueError('incomplete legacy review')
    # Relate each grouped pair to all original (untouched) readouts including off-slot outcomes.
    from src.study_io import digest,save
    import json
    endpoints={r['reader']:r for r in load(WORK/'nav_scores.json')}
    evs=worlds();rows=[]
    for file in sorted(RUN.glob('*/answer.json')):
        record=load(file)
        if 'facts' not in record:continue
        pid=file.parent.name; packet=json.loads((file.parent/'input.txt').read_text().split('\n',1)[1]);frags={f['id']:f for p in packet['pages'] for f in p['fragments']}
        x=endpoints.get(pid)
        extras=[]
        if x is not None:
            ev=evs[x['group']]
            _,extras=match_facts(ev,record['facts'],ev.visible_fragments(x['observed_path']))
        for i,c in enumerate(record['facts']):
            cited=[frags.get(k,{'id':k,'text':'[citation unavailable]'}) for k in c['evidence']]
            cid=digest(dict(target=packet['target'],claim=c,cited=cited))[:14]
            extra=c in extras if x is not None else None
            def outcome(atoms):
                vals={a['status'] for a in atoms}
                return next((v for v in ('wrong_person','unsupported','disputed','correct') if v in vals),'unresolved')
            rows.append(dict(ticket=pid,index=i,id=cid,primary_endpoint=bool(x),outside_old_slots=extra,a=outcome(votes['a'][cid]),b=outcome(votes['b'][cid])))
    table(OUT/'historical_claim_audit.csv',rows)
    return rows
def catalog(split):
    base=BASE/split
    ref=base/'evaluation/catalog.json'
    if not ref.is_file():return
    catalogs=load(ref)
    rows=[]
    for g,facts in load(ref).items():
        w=load(base/'public'/(g+'.json'));gold=load(base/'gold'/(g+'.json'))
        root=w['pages'][w['root']];own={f['id'] for p in w['pages'].values() for f in p['fragments'] if f['author']==w['target']}
        inline=own|{f['id'] for f in root['fragments']};all_ids={f['id'] for p in w['pages'].values() for f in p['fragments']}
        def known(view,kind):
            return {k for k,v in facts.items() if v[kind] and any(set(s)<=view for s in v['supports'])}
        d=dict(group=g,stratum=gold['distribution'],generator_candidates=len(gold['facts']))
        for kind in ('core','possible'):
            sets=[known(v,kind) for v in (own,inline,all_ids)]
            for key,value in zip(('self','self_plus_comments','all','added_inline','added_external'),(len(sets[0]),len(sets[1]),len(sets[2]),len(sets[1]-sets[0]),len(sets[2]-sets[1]))):d[f'{kind}_{key}']=value
        rows.append(d)
    table(OUT/split/'audited_material_channels.csv',rows)
    from scripts.v4_mechanisms import opportunity, known, ids
    opportunities=[]; acquired=[]
    for path in sorted((base/'public').glob('*.json')):
        w=load(path);g=w['group']; facts=[v for v in catalogs[g].values() if v['core']]
        oracle,own=opportunity(w,{'facts':facts}); forks=oracle.pop('forks')
        opportunities.append(dict(**oracle,decision_states=len(forks),unequal_actions=sum(x['range']>0 for x in forks)))
        for view in (base/'views').glob('*/'+path.name):
            arm=view.parent.name
            if arm in ('self','full','method_full','ablation_full'):continue
            v=load(view);seen=known(facts,set(v['fragments']))
            acquired.append(dict(group=g,arm=arm,pages=len(v['pages']),recoverable=len(seen),external=len(seen-own),
                best_at_budget=oracle['max_external_at_budget'],missed_reachable=oracle['max_external_at_budget']-len(seen-own)))
    table(OUT/split/'audited_opportunity.csv',opportunities)
    table(OUT/split/'audited_acquired.csv',acquired)
if __name__=='__main__':
    if sys.argv[1]=='history':legacy()
    else:catalog(sys.argv[1])
