"""Certify co-reference independently of conflicting attendance witness statements."""
from collections import defaultdict,deque
from .study_io import digest
from .joint_model import Joint,link,role,ROLES

def regroup(rows,left,right):
    buckets=defaultdict(dict)
    for row in rows:
        refs=tuple(sorted(set(row['evidence']))); val=row['state']
        if not refs or val not in (left,right):continue
        old=buckets[refs].get(val)
        if old is None or old['strength']<row['strength']:buckets[refs][val]=row
    kept=[]
    for refs,values in buckets.items():
        delta=values.get(left,{}).get('strength',0)-values.get(right,{}).get('strength',0)
        if delta:
            win=left if delta>0 else right
            kept.append(dict(values[win],strength=abs(delta),evidence=list(refs)))
    return kept

def evidence_factor(var,domain,winner,n,refs):
    return {'source':digest([var,refs])[:20],'readings':[[{'var':var,'scores':{x:n if x==winner else 0 if x=='unknown' else -n for x in domain}}]]}

def infer(case, factors):
    nodes=sorted({v for pair in case['pairs'] for v in pair}|set(case['anchors']));people=case['target']
    edges=[];support=defaultdict(lambda:defaultdict(list))
    for (a,b),q in zip(case['pairs'],factors['pairs'],strict=True):
        if q['no_event']:continue
        for x in regroup(q['observations'],'same','different'):
            var=link(a,b); val='yes' if x['state']=='same' else 'no'
            atom=evidence_factor(var,('yes','no'),val,x['strength'],x['evidence'])
            edges.append(atom);support[var][val].append((atom['source'],x['evidence']))
    model=Joint(nodes,[],{},edges);opt=model.solve(seconds=1)
    if not opt['certified_optimum']:raise ValueError('event optimum uncertified')
    graph=defaultdict(list);pairs=[]
    for (a,b),q in zip(case['pairs'],factors['pairs'],strict=True):
        var=link(a,b); val=opt['solution'][var]; votes=support[var][val]
        r={'state':'no_event' if q['no_event'] else 'unknown','confidence':3 if q['no_event'] else 0,'evidence':[]}
        if not q['no_event'] and votes:
            cert=model.assess(var,val,[k for k,_ in votes],delta=2,seconds=1)
            if cert.get('asserted'):
                r.update(state='same' if val=='yes' else 'different',confidence=min(3,cert['support']['lower']-cert['alternative']['upper']),evidence=sorted({i for _,refs in votes for i in refs}))
                if val=='yes':
                    graph[a].append((b,r['evidence']));graph[b].append((a,r['evidence']))
        pairs.append(r)
    reports=dict(zip(case['anchors'],factors['roles'],strict=True));roles=[]
    for anchor,q in reports.items():
        if q['no_event']:
            roles.append({'state':'no_event','confidence':3,'evidence':[],'duty':None});continue
        queue=deque([anchor]);chain={anchor:set()}
        while queue:
            cur=queue.popleft()
            for other,refs in graph[cur]:
                if other not in chain:
                    chain[other]=chain[cur]|set(refs);queue.append(other)
        obs=[];grounds=defaultdict(set)
        for n,extra in chain.items():
            for x in reports.get(n,{}).get('observations',[]):
                obs.append(x);grounds[tuple(sorted(set(x['evidence'])))].update(extra)
        reduced=regroup(obs,'present','absent')
        v=role(people,anchor)
        inputs=[evidence_factor(v,ROLES,x['state'],x['strength'],x['evidence']) for x in reduced]
        rm=Joint([anchor],[people],{},inputs);ro=rm.solve(seconds=1)
        if not ro['certified_optimum']:raise ValueError('role optimum uncertified')
        val=ro['solution'][v]
        win=[(x,atom) for x,atom in zip(reduced,inputs) if x['state']==val]
        cert=rm.assess(v,val,[at['source'] for _,at in win],delta=1,seconds=1)
        state={'state':'unknown','confidence':0,'evidence':[],'duty':None}
        if cert.get('asserted'):
            refs=set();duties=set()
            for x,_ in win:
                refs.update(x['evidence']);refs.update(grounds[tuple(sorted(set(x['evidence'])))])
                if x['strength']==2 and x.get('duty'):duties.add(x['duty'])
            state.update(state=val,confidence=min(3,cert['support']['lower']-cert['alternative']['upper']),evidence=sorted(refs),duty=next(iter(duties)) if val=='present' and len(duties)==1 else None)
        roles.append(state)
    return {'pairs':pairs,'roles':roles}
