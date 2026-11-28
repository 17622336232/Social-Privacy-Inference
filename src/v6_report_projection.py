"""Write auditable open-report facts from source-local, compatible observations."""
from src import v6_alignment
from scripts.v6_temporal_retest import extracted, relation


def component_roster(obs):
    def strong(a,b):
        return v6_alignment.pair_strength(obs[a],obs[b]) not in (None,0)
    untouched=set(obs)
    while untouched:
        reached={min(untouched)}
        radius=reached
        while radius:
            adjacent={b for a in radius for b in untouched-reached if strong(a,b)}
            reached|=adjacent
            radius=adjacent
        untouched-=reached
        yield reached


def cluster_anchors(obs):
    by_anchor={}
    with relation():
        for component in component_roster(obs):
            if len(component)>10:
                # Outside the development bound retain local observation only.
                # The omission is recorded and no event is silently assigned.
                for i in component:
                    by_anchor[i]={i}
                continue
            optimized=v6_alignment.solve_partitions({i:obs[i] for i in component})
            for i in component:
                possible=[set(next(c for c in p if i in c)) for p in optimized]
                by_anchor[i]=set.intersection(*possible)
    return by_anchor


def attributes(component,obs):
    result={}
    sources=set()
    for key in ('series','day','venue','slot'):
        vals={obs[i]['coordinates'][key] for i in component if key in obs[i]['coordinates']}
        if not vals:
            continue
        if key!='slot' and len(vals)>1:
            return {},set()
        result[key]=max(vals,key=lambda x:(len(x),x))
        sources.add(min(i for i in component if obs[i]['coordinates'].get(key)==result[key]))
    return result,sources


def alias_witness(person,target,cluster,index):
    if v6_alignment.clean(person)==v6_alignment.clean(target):
        return []
    matches=[]
    for anchor in sorted(cluster):
        for binding in index[anchor].get('aliases',[]):
            if v6_alignment.clean(binding['alias'])==v6_alignment.clean(person):
                matches.append(binding)
    identities={v6_alignment.clean(b['person']) for b in matches}
    if identities!={v6_alignment.clean(target)}:
        return None
    return min((b['evidence'] for b in matches),key=lambda x:(len(x),tuple(x)))


def project(group,extraction,enabled=True):
    """Project open candidates and preserve identical extractor-only ablation."""
    fragments={f['id']:f for p in group['pages'] for f in p['fragments']}
    raw=extraction['claims']
    for claim in raw:
        if not claim.get('evidence') or set(claim['evidence'])-fragments.keys():
            raise ValueError('factual claims must cite what was actually read')
    if not enabled or not extraction['mentions']:
        return dict(group=group['group'],claims=raw,unknown=extraction['unknown'])
    index={x['anchor']:x for x in extraction['mentions']}
    parsed=extracted({**group,'pairs':[],'roles':[{'anchor':k} for k in index]},extraction)
    actual={k:q for k,q in parsed.items() if q['status']=='actual'}
    clusters=cluster_anchors(actual)
    projected={}
    for anchor,cl in clusters.items():
        if v6_alignment.participation(cl,actual,group['target'])!='present':
            continue
        coordinates,qualifier_witness=attributes(cl,actual)
        if not {'day','series','venue'}<=coordinates.keys():
            continue
        descriptor=f"{coordinates['day']}在{coordinates['venue']}的{coordinates['series']}"
        if coordinates.get('slot'):
            descriptor+=f"（{coordinates['slot']}）"
        for other in sorted(cl):
            event=index[other]
            for testimony in event.get('duties',[]):
                if testimony['state']!='performed':
                    continue
                ids=testimony['evidence']
                if not ids or other not in ids or set(ids)-fragments.keys():
                    raise ValueError('performed duty lacks its local visible source')
                binding=alias_witness(testimony['person'],group['target'],cl,index)
                if binding is None:
                    continue
                proof=sorted(set(ids)|set(binding)|qualifier_witness)
                if not testimony['duty'].strip():
                    continue
                for key,text in (
                    ('attendance',f"{group['target']}参加了{descriptor}。"),
                    (testimony['duty'],f"{group['target']}在{descriptor}{testimony['duty']}。")):
                    fkey=(descriptor,key)
                    if fkey not in projected or len(proof)<len(projected[fkey]['evidence']):
                        projected[fkey]=dict(text=text,evidence=proof)
    # The common reference and scorer perform independent proposition-level
    # deduplication, while our exact-text filter suppresses duplicates at output.
    seen={c['text'] for c in raw}
    claims=raw+[x for x in projected.values() if x['text'] not in seen]
    return dict(group=group['group'],claims=claims,unknown=extraction['unknown'])
