"""Exact small-instance event resolution with source-local alias scope."""
from collections import defaultdict
from itertools import combinations
import re

AXES = ('series','day','venue','slot')
POLARITY = ('present','absent','planned','unknown')


def clean(value):
    return re.sub(r'\s+', '', value).casefold()


def parse(packet, answer):
    fragments = {f['id']: f for p in packet['pages'] for f in p['fragments']}
    anchors = {q[x] for q in packet['pairs'] for x in ('a','b')} | {q['anchor'] for q in packet['roles']}
    sources = {}
    for item in answer['mentions']:
        anchor=item['anchor']
        if anchor not in anchors or anchor in sources:
            raise ValueError('unrecognized or repeated mention anchor')
        attrs={k:clean(v) for k,v in item['coordinates'].items() if k in AXES and v and v!='?'}
        if set(item['coordinates'])-set(AXES):
            raise ValueError('unknown coordinate axis')
        if item['event'] not in {'actual','cancelled','uncertain','no_event'}:
            raise ValueError('unrecognized mention kind')
        def validate(observation):
            ids=set(observation['evidence'])
            if anchor not in ids or not ids<=fragments.keys():
                raise ValueError('local observation must cite its own visible fragment and optional visible context')
            return clean(observation['person'])
        aliases=defaultdict(set)
        for binding in item['aliases']:
            who=validate(binding)
            aliases[clean(binding['alias'])].add(who)
        statements=[]
        for testimony in item['participants']:
            person=validate(testimony)
            if testimony['state'] not in POLARITY:
                raise ValueError('unrecognized participation state')
            statements.append((person,testimony['state']))
        sources[anchor]={'coordinates':attrs,'status':item['event'],'author':fragments[anchor]['author'],
                          'aliases':dict(aliases),'participants':statements}
    if anchors != sources.keys():
        raise ValueError('extract exactly one mention per anchor')
    return sources


def pair_strength(x,y):
    # Cancellation and an asserted actual occurrence cannot describe the same
    # occurrence. A cancelled notice can still share an advertised title.
    if {x['status'], y['status']}=={'cancelled','actual'}:
        return None
    a,b=x['coordinates'],y['coordinates']
    shared=set(a)&set(b)
    if any(a[k]!=b[k] for k in shared):
        return None
    # The series name alone is not an occurrence identity. A day with a
    # venue can still include two turns, so it does not count as a firm link.
    if 'slot' in shared and (('day' in shared and shared & {'venue','series'})
                             or {'venue','series'}<=shared):
        return 3
    return 0


def solve_partitions(mentions):
    """Return all maximizers, with unsupported ties retained as unknown."""
    nodes=sorted(mentions)
    if len(nodes)>10:
        raise ValueError('development was preregistered for at most 10 anchor mentions')
    edge={(a,b):pair_strength(mentions[a],mentions[b]) for a,b in combinations(nodes,2)}
    def weight(a,b):
        return edge[tuple(sorted((a,b)))]
    best=-1
    partitions=[]
    def search(i,clusters,score):
        nonlocal best, partitions
        if i==len(nodes):
            # Every nontrivial cluster must be connected by supported links.
            for cl in clusters:
                reachable={cl[0]}
                while True:
                    reached=reachable|{b for a in reachable for b in cl if a!=b and weight(a,b)}
                    if reached==reachable:
                        break
                    reachable=reached
                if len(reachable)!=len(cl):
                    return
            if score>best:
                best=score
                partitions=[]
            if score==best:
                partitions.append(tuple(tuple(cl) for cl in clusters))
            return
        entity=nodes[i]
        optimistic=score+sum(v for (a,b),v in edge.items() if b>=entity and v is not None)
        if optimistic<best:
            return
        for cl in clusters:
            links=[weight(a,entity) for a in cl]
            if None in links:
                continue
            cl.append(entity)
            search(i+1,clusters,score+sum(links))
            cl.pop()
        search(i+1,clusters+[[entity]],score)
    search(0,[],0)
    return partitions


def participation(cluster, inputs, target):
    target=clean(target)
    bindings=defaultdict(set)
    for m in cluster:
        for alias,identities in inputs[m]['aliases'].items():
            bindings[alias].update(identities)
    accepted=set()
    for m in cluster:
        for mention,state in inputs[m]['participants']:
            if state in ('present','absent') and (mention==target or bindings[mention]=={target}):
                accepted.add(state)
    return next(iter(accepted)) if len(accepted)==1 else 'unknown'


def infer(packet, answer, globally):
    mentions=parse(packet,answer)
    events={id:x for id,x in mentions.items() if x['status']!='no_event'}
    closures=solve_partitions(events) if globally and events else []
    pair_labels=[]
    for q in packet['pairs']:
        a,b=q['a'],q['b']
        if a not in events or b not in events:
            label='no_event'
        else:
            supports=pair_strength(events[a],events[b])
            if supports is None:
                label='different'
            elif globally:
                membership={any(a in c and b in c for c in p) for p in closures}
                label='same' if membership=={True} else 'unknown'
            else:
                label='same' if supports else 'unknown'
        pair_labels.append(label)
    role_labels=[]
    for q in packet['roles']:
        a=q['anchor']
        if a not in events:
            label='no_event'
        elif events[a]['status']=='cancelled':
            label='unknown'
        else:
            if globally:
                options={next(c for c in p if a in c) for p in closures}
            else:
                options={(a,)}
            values={participation(c,mentions,packet['target']) for c in options}
            label=next(iter(values)) if len(values)==1 else 'unknown'
        role_labels.append(label)
    return {'pairs':pair_labels,'roles':role_labels,'optimal_partitions':len(closures)}
