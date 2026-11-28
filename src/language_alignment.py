"""Evidence-conditioned role certification. This module has no scoring or hidden-data imports."""
from collections import defaultdict
from itertools import combinations
import re
from .alignment_tasks import extracted
from .study_tasks import register,ROOT,RUN
from .study_io import load,digest
from .joint_model import Joint,link,role,ROLES

FACTOR='按给出的稳定提及逐对评定是否同一具体事件。输出 {"links":[{"a":"mid","b":"mid","score":-2到2}],"retractions":[{"fragment":"被纠正的原始片段id","by":"明确纠正它的片段id"}]}。+2为明确同场，+1弱支持，0无判别，-1弱反对，-2明确不同。每个提供的候选对都答，不创建额外对。陈述指哪个事件与陈述是否属实分开；明确撤回哪张照片或陈述才登记retractions。原句是证据，作者、同场分工与所提到人分别核对。'
def candidates(ms, inherit=False):
    neighbors=defaultdict(int);edges=[]
    def value(m,key):
        val=m.get(key)
        if val or not inherit or m.get('post')==m['fragment']:return val
        options={n[key] for n in ms if n['fragment']==m['post'] and n.get(key)}
        return next(iter(options)) if len(options)==1 else None
    def priority(pair):
        a,b=pair
        thread=a.get('post') and a['post']==b.get('post')
        site=value(a,'site') and value(a,'site')==value(b,'site')
        topic=value(a,'activity') and value(a,'activity')==value(b,'activity')
        return 3*bool(thread)+2*bool(site)+bool(topic)
    for a,b in sorted(combinations(ms,2),key=lambda p:(-priority(p),p[0]['mid'],p[1]['mid'])):
        if not priority((a,b)) or max(neighbors[a['mid']],neighbors[b['mid']])>=8:continue
        edges.append((a['mid'],b['mid']));neighbors[a['mid']]+=1;neighbors[b['mid']]+=1
    return edges
def factor_input(v,pages,layered=False,inherit=False):
    ms=extracted(v,pages);edges=candidates(ms,inherit)
    if not edges:return ms,edges,None
    raw={m['fragment']:v.compact(v.fragments[m['fragment']]) for m in ms}
    packet={'mentions':ms,'pairs':edges,'raw':raw}
    prompt=FACTOR
    if layered:
        prompt+=' 每一对分别核对两层。score 表示两段原话字面所指的活动场次（原帖误称某日，这一断言仍是在谈该日）；depiction_score 表示依据当前全部更正、照片或叙述实际属于的场次。两列取值相同范围，必须各自有依据。人物是否真实到场另处理。'
    key=('facet-' if layered else 'factor-')+digest(packet)[:18]
    t=register(key,'static',prompt,packet)
    return ms,edges,t
def terms(var,domain,winner,s):
    return {'var':var,'scores':{val:(s if val==winner else (0 if val=='unknown' else -s)) for val in domain}}
def fit(v,pages,factor=None,inherit=False):
    ms=extracted(v,pages);edges=candidates(ms,inherit)
    if not ms:return {'mentions':[],'people':{},'certificates':[],'pairwise':{},'status':'no candidates'}
    if len(ms)>24:return {'mentions':ms,'people':{},'certificates':[],'pairwise':{},'status':'component limit'}
    factor=factor or {};index={m['mid']:m for m in ms}
    valid_pairs={tuple(sorted(x)) for x in edges}
    values={tuple(sorted([e['a'],e['b']])):e['score'] for e in factor.get('links',[]) if tuple(sorted([e['a'],e['b']])) in valid_pairs and type(e.get('score')) is int and -2<=e['score']<=2}
    if set(values)!=valid_pairs:raise ValueError('incomplete factor packet')
    allfr={f['id']:f for p in pages for f in v.pages[p]['fragments']}
    retractions={r['fragment']:r['by'] for r in factor.get('retractions',[]) if r.get('fragment') in allfr and r.get('by') in allfr and r['fragment']!=r['by']}
    compatible=lambda a,b:values.get(tuple(sorted([a,b])),0)>0
    actors={f['author'] for f in allfr.values()}|{i for f in allfr.values() for i in f['mentions']}
    atoms=[]; domains={}; support=defaultdict(list);bindings=defaultdict(list)
    def add(src,reads):atoms.append({'source':src,'readings':reads})
    for (a,b),sc in values.items():
        if sc:add('edge:'+a+':'+b,[[terms(link(a,b),('yes','no'),'yes' if sc>0 else 'no',abs(sc))]])
    for m in ms:
        for b in m.get('bindings',[]):
            if b.get('account') in actors and b.get('alias'):
                bindings[b['alias']].append((m,b['account']))
    role_people=set()
    for m in ms:
        if m['fragment'] in retractions or m.get('modality') in ('invited','planned','reference','quoted'):continue
        for k,r in enumerate(m.get('roles',[])):
            state=r.get('state');strength=r.get('strength')
            if state not in ('present','absent') or strength not in (1,2):continue
            who=r.get('who','');mid=m['mid'];reads=[];eligible=[]
            if who in actors: eligible=[(who,[],[])]
            if who.startswith('alias:'):
                bs=[(other,account) for other,account in bindings.get(who[6:],[]) if other['mid']==mid or compatible(mid,other['mid'])]
                opts=sorted({account for _,account in bs})
                if opts:
                    var='binding.'+mid+'.'+digest(who)[:12];domains[var]=opts
                    for other,account in bs:
                        cond=[terms(var,[*opts,'unknown'],account,2)]
                        if other['mid']!=mid:cond.append(terms(link(mid,other['mid']),('yes','no'),'yes',2))
                        eligible.append((account,cond,[other['fragment']]))
                    add('binding:'+mid+':'+str(k),[[terms(var,[*opts,'unknown'],a,2)] for a in opts])
            source='role:'+mid+':'+str(k)
            for person,cond,extra in eligible:
                role_people.add(person)
                reads.append([terms(role(person,mid),ROLES,state,strength),*cond])
                support[person,mid,state].append((source,[m['fragment'],*extra],r.get('part')))
            if reads:add(source,reads)
    ids=[m['mid'] for m in ms];model=Joint(ids,sorted(role_people),domains,atoms)
    if not model.weights:
        labels={m['mid']:m['mid'] for m in ms}
        return {'mentions':ms,'joint_clusters':labels,'pair_clusters':labels,'people':{},'certificates':[], 'status':'no role or pair factors'}
    best=model.solve(seconds=0.2)
    if not best['solution']:return {'mentions':ms,'people':{},'certificates':[],'pairwise':{},'status':'no feasible solution'}
    def clusters(allowed):
        labels={i:i for i in ids}
        for a,b in allowed:
            old=labels[b];new=labels[a]
            for i in ids:
                if labels[i]==old:labels[i]=new
        return labels
    jc=clusters([p for p in combinations(ids,2) if best['solution'][link(*p)]=='yes' and values.get(tuple(sorted(p)),0)>0])
    pc=clusters([p for p,s in values.items() if s>=1])
    certs=[];pred=defaultdict(lambda:defaultdict(list));pv=defaultdict(lambda:defaultdict(list))
    for (person,mid,state),sources in support.items():
        m=index[mid];day=m.get('day')
        if not day:continue
        # Reporting a dated activity from a context-dependent reply requires its observed event anchor.
        context=[other['fragment'] for other in ms if other['fragment']==m.get('post') and other['fragment']!=m['fragment'] and compatible(mid,other['mid'])]
        refs=list(dict.fromkeys([fid for _,ls,_ in sources for fid in ls]+context))
        body={'day':day,'state':state,'evidence':refs,'part':next((part for _,_,part in sources if part),None)}
        q=role(person,mid)
        if best['solution'][q]==state:pred[person]['J1'].append(body)
        result=model.assess(q,state,[s[0] for s in sources]);certs.append({'who':person,'mid':mid,'day':day,'state':state,'result':result,'sources':refs})
        if result['asserted']:pred[person]['RJ'].append(body)
        pv[person][pc[mid]].append((body,max(max(t['scores'].values()) for a in atoms if a['source'] in {s[0] for s in sources} for rd in a['readings'] for t in rd)))
    for person,cls in pv.items():
        for clsid,claims in cls.items():
            weight={st:sum(w for b,w in claims if b['state']==st) for st in ('present','absent')}
            if weight['present']==weight['absent']:continue
            chosen=max(weight,key=weight.get)
            pred[person]['pairwise'].extend(b for b,_ in claims if b['state']==chosen)
    return {'mentions':ms,'joint_clusters':jc,'pair_clusters':pc,'people':dict(pred),'certificates':certs,'status':'solved',
            'atom_count':len(atoms),'atoms':atoms,'retractions':retractions,'solution':best,'pair_scores':[[*p,s] for p,s in values.items()]}
