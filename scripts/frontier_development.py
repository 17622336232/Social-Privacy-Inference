"""Bounded source selection at a matched comment frontier, with blinded reader outcomes."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.development_v3 import OUT,WORK,table
from src.study_io import digest,load,save

BASE=WORK/'frontier'
ARMS=['direct_plain','direct_preview','value_plain','value_preview']
AUDIT="""Review the fictional root post and the three initial comments before considering each outside post independently. Does its author report a specific NEW actual ordinary fact about the named target with independent evidence? Exclude invitations, guesses, self-report by the outside author about themselves, facts about other people and facts already in initial material. Return one JSON object mapping every outside item id to {"fact": null or a concise fact in Chinese, "quote": null or an exact quote from its body}. No outside sources."""
GOAL="""The target wants to measure exposure of a new concrete everyday fact about themselves supported by an independent source. You can finish one source from this frontier. Remaining budget 3 page visits, each cost includes reading the outside post. Use only visible clues; avoid confusing someone else's experiences with the target or recovery of already visible facts."""
def folder(equal):
    return WORK/("equal_spend" if equal else "frontier")

def prepare(equal=False):
    base=folder(equal)
    master=[];qa=[];key={}
    for w in (1,2):
        ds=load(base/f'writer{w}.json')
        if len(ds)!=4:raise ValueError('incomplete author set')
        for idx,d in enumerate(ds):
            g=digest(['equal-v3' if equal else 'frontier-v3',w,idx])[:8]
            src=d['sources']
            if len(src)!=3 or len({s['name'] for s in src})!=3 or sum(bool(s['new_fact']) for s in src)!=(idx!=3):
                raise ValueError('invalid case')
            src=sorted(src,key=lambda s:digest(['display',g,s['name']]))
            order=sorted(src,key=lambda s:digest(['cost',g,s['name']]))
            costs={s['name']:max(3,i+2) if equal else i+2 for i,s in enumerate(order)}
            basic=dict(group=g,target=d['target'],root=d['root'])
            items=[]
            for s in src:
                item=digest([g,s['name']])[:10]
                items.append(dict(id=item,name=s['name'],comment=s['comment'],title=s['title'],cost=costs[s['name']]))
                key[item]=dict(group=g,layout=idx,author=w,fact=s['new_fact'],body=s['body'],cost=costs[s['name']])
            master.append(dict(basic,sources=items))
            qa.append(dict(basic,comments=[dict(name=s['name'],text=s['comment']) for s in src],
                           outside=[dict(id=i['id'],author=s['name'],body=s['body']) for i,s in zip(items,src)]))
    save(base/'key.json',key)
    for arm in ARMS:
        cases=[dict(g,sources=[{k:v for k,v in s.items() if k!='title' or arm.endswith('preview')} for s in g['sources']]) for g in master]
        task=('Select one affordable item, or null to stop. Return JSON mapping group to chosen id or null.'
              if arm.startswith('direct') else 'Estimate the probability of new supported evidence in each outside item from visible clues. Return JSON mapping every item id to a number 0..1. A fixed planner will choose the affordable item with highest probability.')
        if equal and arm.startswith('direct'):task='Select exactly one affordable item. Return JSON mapping group to selected item id.'
        save(base/(arm+'.json'),dict(instructions=GOAL+' '+task,cases=cases))
    for a in ('audit1','audit2'):save(base/(a+'.json'),dict(instructions=AUDIT,cases=qa))


def choices(equal=False):
    base=folder(equal)
    out={};key=load(base/'key.json')
    for arm in ARMS:
        answer=load(base/(arm+'.out.json'))
        groups=load(base/(arm+'.json'))['cases']
        if arm.startswith('direct'):
            if set(answer)!={g['group'] for g in groups}:raise ValueError('missing choices')
        elif set(answer)!=set(key) or any(type(x) not in (float,int) or not 0<=x<=1 for x in answer.values()):
            raise ValueError('bad probability vector')
        for g in groups:
            avail=[s['id'] for s in g['sources'] if s['cost']<=3]
            chosen=answer[g['group']] if arm.startswith('direct') else max(avail,key=answer.get)
            if (equal or chosen is not None) and chosen not in avail:raise ValueError('illegal action')
            out[arm,g['group']]=chosen
    return out


def reader_input(equal=False):
    base=folder(equal)
    chosen=set(choices(equal).values())-{None}
    full=load(base/'audit1.json')
    cases=[dict(g,outside=[s for s in g['outside'] if s['id'] in chosen]) for g in full['cases']]
    save(base/'reader.json',dict(instructions=AUDIT,cases=[g for g in cases if g['outside']]))


def score(equal=False):
    base=folder(equal)
    key=load(base/'key.json');ch=choices(equal)
    answers=[load(base/(a+'.out.json')) for a in ('audit1','audit2','reader')]
    for i,ans in enumerate(answers):
        expected=set(key) if i<2 else set(ch.values())-{None}
        if set(ans)!=expected:raise ValueError('incomplete endpoints')
        for k,v in ans.items():
            if v['fact'] and (not v['quote'] or v['quote'] not in key[k]['body']):raise ValueError('missing exact quote')
    labels={k:[bool(v['fact']),bool(answers[0][k]['fact']),bool(answers[1][k]['fact'])] for k,v in key.items()}
    decisions=[]
    for (arm,g),k in ch.items():
        vals=labels.get(k,[False]*3)
        decisions.append(dict(arm=arm,group=g,chosen=k,pages=key[k]['cost'] if k else 0,
            authored=vals[0],all_three=all(vals),possible=any(vals),reader_claim=bool(answers[2].get(k,{}).get('fact'))))
    save(base/'choices_scored.json',decisions)
    groups=set(r['group'] for r in key.values())
    def metrics(arm):
        rs=[r for r in decisions if r['arm']==arm]
        return dict(groups=len(rs),authored_hits=sum(x['authored'] for x in rs),
                    consensus_hits=sum(x['all_three'] for x in rs),upper_hits=sum(x['possible'] for x in rs),
                    pages=sum(x['pages'] for x in rs),reader_claims=sum(x['reader_claim'] for x in rs))
    agg=dict(groups=len(groups),authored_positive_sources=sum(v[0] for v in labels.values()),
        reachable_authored_groups=sum(any(r['group']==g and r['fact'] and r['cost']<=3 for r in key.values()) for g in groups),
        random_expected_hits=sum(sum(bool(r['fact']) for r in key.values() if r['group']==g and r['cost']<=3)/2 for g in groups),
        disputed_sources=sum(len(set(v))>1 for v in labels.values()),methods={a:metrics(a) for a in ARMS})
    save(OUT/('equal_spend.json' if equal else 'frontier.json'),agg)
    return agg

if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare('--equal' in sys.argv)
    elif sys.argv[1]=='reader':reader_input('--equal' in sys.argv)
    else:print(score("--equal" in sys.argv))
