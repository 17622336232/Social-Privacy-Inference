"""Aggregate *seen* comments by stable author, preserving their actual source and current frontier."""
from collections import defaultdict

def agenda(env,people):
    target=env.entry['target']
    signals=defaultdict(list)
    for p in env.seen.values():
        if p['owner']!=target:continue
        for f in p['fragments']:
            if f['kind']=='comment' and f['author']!=target:
                signals[f['author']].append({'id':f['id'],'text':f['text'],'post':f['post'],'reply_to':f['reply_to']})
    reads=set(env.seen)
    open_front={a['to'] for a in env.actions()}
    result=[]
    for person,comments in signals.items():
        known_links=[a for p in env.seen.values() if p['owner']==person for a in p['actions']
                     if a['kind'] in ('open_post','profile_next','load_more_comments') and a['to'] in open_front]
        result.append({'account':person,'name':people[person],'observed_interactions':comments,'profile_read':person in reads,
                       'profile_openable_now':person in open_front,'observed_works_available':known_links,
                       'necessary_next_visits_to_read_an_independent_post':1 if any(a['kind']=='open_post' for a in known_links) else (2 if person in open_front else None)})
    return result

def forecast(env,people):
    """Rank feasible path beginnings by actually observed relation detail per remaining visit."""
    seen_results=agenda(env,people)
    n_external=sum(p['owner']!=env.entry['target'] and p['kind']=='open_post' for p in env.seen.values())
    remaining=env.budget-len(env.seen);rank=[]
    for row in seen_results:
        cost=row['necessary_next_visits_to_read_an_independent_post']
        if cost is None or cost>remaining:continue
        cues=('上回','上次','那天','一起','还留','还攒','一块','后来','你说','没舍得','碰见')
        rel=sum(any(c in t['text'] for c in cues) for t in row['observed_interactions'])
        sampled=sum(p['kind']=='open_post' and p['owner']==row['account'] for p in env.seen.values())
        gain=(1+min(rel,2)+0.5*min(len({t['post'] for t in row['observed_interactions']}),2))/(cost*(1+sampled))
        rank.append({'account':row['account'],'next':row['account'] if cost==2 else [a['to'] for a in row['observed_works_available'] if a['kind']=='open_post'],
                     'observed_detail_count':rel,'independent_works_read':sampled,'visits_needed':cost,'relative_priority':round(gain,3)})
    return {'works_already_read_elsewhere':n_external,'remaining':remaining,'options':sorted(rank,key=lambda r:(-r['relative_priority'],r['account']))}
