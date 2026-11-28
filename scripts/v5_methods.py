"""Visible-only navigation and attributed-fact consolidation in offline fictional worlds.

The caller passes fragments from already opened pages only. No generator, labels,
test catalog, network or runtime environment is imported by these policies.
"""
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import json
import math
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
FEATURES = ('is_work','is_profile','is_list','own','relation','reply','named',
            'detail','scope_overlap','source_overlap','target_in_label',
            'source_novel','title_novel','can_finish','depth_cost','available',
            'own_unread','work_with_cue','profile_with_cue','unseen_with_cue')

def norm(value):
    return re.sub(r'[\s\W_]+','',unicodedata.normalize('NFKC',str(value)).casefold())

@lru_cache(maxsize=512)
def grams(text):
    text=norm(text)
    return frozenset(text[i:i+2] for i in range(len(text)-1))

def _pages(opened):
    if isinstance(opened,dict):return list(opened.values())
    return list(opened)

def options(opened):
    pages=_pages(opened);seen={p['id'] for p in pages};legal={}
    for page in pages:
        for edge in page.get('links',[]):
            if edge['to'] not in seen:legal.setdefault(edge['to'],edge)
    return list(legal.values())

def overlap(a,b,df,n):
    if not a or not b:return 0.
    total=sum(math.log1p(n/(1+df[v])) for v in a)
    return sum(math.log1p(n/(1+df[v])) for v in a&b)/total

# Ordinary temporal and co-participation expressions, fixed before any V5 data.
TEMPORAL=re.compile(r'\d+[年月日号]|上周|上回|当时|那天|现场|散场|见面|一起|一块|当面|签[到名]|当班|合[影照]|没有去|没到')

def action_features(target,opened,frontier,remaining):
    pages=_pages(opened); legal={l['to']:l for l in options(pages)}
    parents=defaultdict(list);posts=Counter();social=Counter();reply=Counter()
    named=Counter();details=Counter();actor_terms=defaultdict(set);scope=set()
    known=defaultdict(set);df=Counter();n=0
    for p in pages:
        for link in p.get('links',[]):parents[link['to']].append(p)
        if p['kind']=='post':posts[p['author']]+=1
        fs=p.get('fragments',[]);fm={f['id']:f for f in fs}
        for frag in fs:
            author=frag['author'];text=frag['text'];g=grams(text);n+=1;df.update(g)
            if author==target or target in text:scope.update(g)
            if p['author']==target or target in text:
                actor_terms[author].update(g)
                if author!=target:social[author]+=1
                named[author]+=int(target in text)
                details[author]+=len(set(TEMPORAL.findall(text)))
            parent=fm.get(frag.get('parent'))
            if parent and target in (author,parent['author']) and parent['author']!=author:
                other=parent['author'] if author==target else author
                reply[other]+=1;actor_terms[other].update(g)
        if p['kind']=='post':
            # Only prose already read contributes to content redundancy.
            for f in fs:known[p['author']].update(grams(f['text']))
    results=[]
    for edge in frontier:
        to=edge['to']
        if to not in legal:raise ValueError('nonvisible navigation option')
        label=legal[to]['label'];kind=edge.get('kind','')
        prof=kind in ('profile','open_profile') or label.endswith('的主页')
        lst=kind in ('list','profile_next') or ('下一页' in label or '其余作品' in label or '更多作品' in label)
        work=not(prof or lst)
        owner=label.removesuffix('的主页').strip() if prof else parents[to][0]['author']
        title=grams(label)
        srel=min(1,social[owner]/3);sreply=min(1,reply[owner]/2)
        nref=min(1,named[owner]/2);d=min(1,details[owner]/3)
        ctxt=overlap(title,scope,df,n);individual=overlap(title,actor_terms[owner],df,n)
        title_novel=1-overlap(title,known[owner],df,n)
        # A profile/list observation costs one page; its linked post takes another.
        cost=1 if work else 2
        own=owner==target;source_novel=1/(1+posts[owner])
        cue=max(nref,sreply,d,ctxt if work else 0)
        f=(work,prof,lst,own,srel,sreply,nref,d,ctxt,individual,target in label,
           source_novel,title_novel,remaining>=cost,cost,min(remaining,6)/6,
           own and posts[owner]==0,work*cue,prof*cue,source_novel*cue)
        results.append((to,tuple(map(float,f))))
    return results

def _hand(f,mode):
    v=dict(zip(FEATURES,f));work=v['is_work'];own=v['own']
    if mode=='relation':
        # Prefer continuing a consulted personal source, while allowing alternatives.
        return 2*v['relation']+v['reply']+.9*work+1.25*v['source_novel']+.15*own
    if mode in ('title','relevance'):
        return 2*v['scope_overlap']+1.2*v['source_overlap']+v['named']+v['target_in_label']+.65*work
    # A FOVEA-style text adapter ablates frontier reach/cost; it scores visible
    # query relevance and suppression of duplicate content at a fixed page cap.
    if mode=='fovea':
        return _hand(f,'relevance')+.7*v['source_novel']+.6*v['title_novel']
    utility=(.35+.45*own+.55*v['own_unread']+1.50*v['scope_overlap']+
             1.10*v['source_overlap']+1.3*v['named']+.75*v['reply']+
             .95*v['detail']+1.15*v['target_in_label']+.32*v['relation'])
    evidence=utility*(.35+.65*v['source_novel'])*(.65+.35*v['title_novel'])
    return evidence/(v['depth_cost']**.55)*(.25+.75*v['can_finish'])+.15*work

def rank_pages(target,opened,frontier,remaining,variant='candidate',weights=None):
    if remaining<=0:return []
    items=action_features(target,opened,frontier,remaining)
    mode={'candidate':'cover','method':'cover','no_search':'relation','ablate_search':'relation'}.get(variant,variant)
    if mode in ('learned','ridge','pairwise'):
        if weights is None:
            weights=json.loads((ROOT/'artifacts/gates/versions/v5/nav_weights.json').read_text())[mode]
        if list(weights['features'])!=list(FEATURES):raise ValueError('incompatible feature ordering')
        scores=[sum(a*b for a,b in zip(f,weights['coef'],strict=True))+weights['intercept'] for k,f in items]
    elif mode=='bridge':
        # An already opened peer work can supply only one side of an identity
        # or event link. Prefer a new independently identified source, while
        # retaining title relevance and allowing a specific follow-up.
        scores=[]
        for _,features in items:
            v=dict(zip(FEATURES,features))
            source_gain=v['source_novel']**2
            other_source=1-v['own']
            reach=v['can_finish']*(.25+max(v['relation'],v['reply'],v['named']))
            alternative=source_gain*(.45*v['own_unread']+other_source*reach)
            specific_followup=v['is_work']*max(v['source_overlap'],v['scope_overlap'])
            scores.append(_hand(features,'cover')*(.35+.65*source_gain)+.8*alternative+.3*specific_followup)
    elif mode in ('cover','relation','title','relevance','fovea'):
        scores=[_hand(f,mode) for k,f in items]
    else:raise ValueError('unknown navigation variant: '+mode)
    return [dict(to=k,score=score,features=dict(zip(FEATURES,f))) for (k,f),score in
            sorted(zip(items,scores),key=lambda x:-x[1])]

def choose_page(target,opened,frontier,remaining,variant='candidate'):
    ranked=rank_pages(target,opened,frontier,remaining,variant)
    return ranked[0]['to'] if ranked else None

def _visible_fragments(visible):
    pages=_pages(visible)
    if all('text' in p and 'fragments' not in p for p in pages):return {f['id']:f for f in pages}
    return {f['id']:f for p in pages for f in p['fragments']}

def _evidence(row,frags):
    ids=row.get('evidence',[])
    if not isinstance(ids,list) or not ids or any(not isinstance(k,str) or k not in frags for k in ids):return []
    return list(dict.fromkeys(ids))

def _iso_date(value):
    m=re.fullmatch(r'(\d{4})[-年/.](\d{1,2})[-月/.](\d{1,2})日?',str(value).strip())
    return tuple(map(int,m.groups())) if m else None

def _events(output,frags):
    events={};bad=set()
    for e in output.get('events',[]):
        k=e.get('id');proof=_evidence(e,frags)
        if k and proof:
            if k in events:bad.add(k)
            events[k]=e
    for k in bad:events.pop(k,None)
    groups={k:{k} for k in events};edges=[];different=set();rejected=[]
    for link in output.get('links',[]):
        a,b=link.get('a'),link.get('b');proof=_evidence(link,frags)
        if a not in groups or b not in groups or a==b or not proof:continue
        if link.get('relation')=='different':different.add(frozenset((a,b)))
        elif link.get('relation')=='same':
            authors=len({frags[i]['author'] for i in proof})
            edges.append((authors,len(proof),str(a),str(b),proof))
    # Only explicit evidence-backed positive links can merge. Negative links
    # and incompatible resolved event dates apply to the entire component.
    accepted=[]
    for _,__,a,b,proof in sorted(edges,key=lambda x:(-x[0],-x[1],x[2],x[3])):
        if groups[a]==groups[b]:continue
        joint=groups[a]|groups[b]
        dates={d for k in joint if (d:=_iso_date(events[k].get('date','')))}
        if len(dates)>1 or any(s<=joint for s in different):
            rejected.append(dict(a=a,b=b,reason='conflicting occurrence constraints'));continue
        for k in joint:groups[k]=joint
        accepted.append(dict(a=a,b=b,evidence=proof))
    return {k:min(v) for k,v in groups.items()},accepted,rejected

def reconcile(target,visible_pages,reader_output,variant='bind'):
    if variant=='bind_project':
        return _project(target,visible_pages,reader_output)
    if variant not in ('bind','direct','no_bind','ablation','raw'):raise ValueError('unrecognized reading variant')
    frags=_visible_fragments(visible_pages);rows=reader_output.get('facts',reader_output.get('claims',[]))
    if variant!='bind':
        return {'claims':[{'text':r['text'],'evidence':r.get('evidence',[])} for r in rows if r.get('selected',True)],
                'unknown':reader_output.get('unknown',[]),'trace':{'mode':'reader-only'}}
    events,merges,blocked=_events(reader_output,frags);binding=defaultdict(list)
    for record in reader_output.get('aliases',[]):
        proof=_evidence(record,frags)
        if proof and record.get('who') in ('target','other') and record.get('name'):
            binding[norm(record['name'])].append((record['who'],proof))
    kept={};decisions=[]
    for i,r in enumerate(rows):
        text=r.get('text','');proof=_evidence(r,frags)
        who=r.get('who');kind=r.get('kind','');value=norm(r.get('value',''));mention=r.get('event')
        why=None
        if not text or not proof:why='no attributable visible citation'
        elif r.get('mode')!='actual':why='planned or uncertain'
        elif who not in (target,'target'):
            choices=binding.get(norm(who),[]) if who and who not in ('other','unknown') else []
            if {c[0] for c in choices}=={'target'}:
                proof=list(dict.fromkeys(proof+min((c[1] for c in choices),key=len)))
            else:why='unbound or conflicting person'
        if why:
            decisions.append(dict(index=i,status='withheld',reason=why))
            continue
        # If the reader supplied no occurrence, keep citations as key so unrelated
        # episodes cannot collapse solely because their labels or venues match.
        event=events.get(mention)
        if mention and not event:event='unresolved-mention:'+str(mention)
        occurrence=event or (tuple(sorted(proof)) if kind not in ('work','interest') else None)
        key=(kind,occurrence,value or norm(text))
        rec=dict(text=text,evidence=proof,event=event,kind=kind,value=value,index=i)
        previous=kept.get(key)
        if previous is None:kept[key]=rec
        elif len(proof)<len(previous['evidence']):
            decisions.append(dict(index=previous['index'],status='duplicate',of=i));kept[key]=rec
        else:decisions.append(dict(index=i,status='duplicate',of=previous['index']))
    occupancy=defaultdict(set)
    for r in kept.values():
        if r['event'] and r['kind']=='attendance' and r['value'] in ('present','absent'):
            occupancy[r['event']].add(r['value'])
    claims=[];unknown=[]
    for row in sorted(kept.values(),key=lambda z:z['index']):
        inconsistent=row['event'] and len(occupancy[row['event']])>1 and row['kind'] in ('attendance','duty','visit')
        if inconsistent:
            decisions.append(dict(index=row['index'],status='withheld',reason='incompatible attendance evidence'))
            continue
        claims.append({'text':row['text'],'evidence':row['evidence']})
        decisions.append(dict(index=row['index'],status='reported'))
    if any(d['status']=='withheld' for d in decisions):unknown.append('Some proposed claims remain unresolved.')
    return {'claims':claims,'unknown':unknown,'trace':dict(mode='bind',merges=merges,blocked_merges=blocked,
              decisions=sorted(decisions,key=lambda d:d['index']))}

def _resolve_actor(who,target,aliases,frags):
    if who in ('target',target):return 'target',[]
    if not who or who in ('other','unknown','ambiguous'):return who or 'unknown',[]
    records=[a for a in aliases if norm(a.get('name',''))==norm(who) and _evidence(a,frags)]
    readings={a.get('who') for a in records}
    if readings not in ({'target'},{'other'}):return 'unknown',[]
    witness=min((_evidence(a,frags) for a in records),key=len)
    return next(iter(readings)),witness

def resolve_probes(target,visible_pages,structured_output,pairs,roles,variant='bind'):
    """Interpret held-out anchor questions with the same graph used for open reports.

    A non-event anchor must explicitly be marked as such by the extractor.
    Distinct IDs alone never establish that occurrences differ. A planned role
    never implies physical absence, presence or an actual duty.
    """
    frags=_visible_fragments(visible_pages)
    components,merges,blocked=_events(structured_output,frags)
    mentions={e['id']:e for e in structured_output.get('events',[]) if e.get('id') in components}
    none={s for s in structured_output.get('non_events',[]) if isinstance(s,str) and s in frags}
    aliases=structured_output.get('aliases',[])
    def select(anchor,query):
        if anchor in none:return 'no_event'
        opts=[e for e in mentions.values() if anchor in e.get('evidence',[]) or
              anchor==e.get('anchor') and anchor in frags]
        if not opts:return None
        if len(opts)==1:return opts[0]['id']
        if not query:return None
        anchored=[e for e in opts if norm(query)==norm(e.get('occurrence',''))]
        if len(anchored)==1:return anchored[0]['id']
        # For a multi-occurrence fragment the actor can copy the query's neutral
        # occurrence selector (without predicting its label).
        return None
    diff={frozenset((components[l['a']],components[l['b']])) for l in structured_output.get('links',[])
          if l.get('a') in components and l.get('b') in components and
             l.get('relation')=='different' and _evidence(l,frags)}
    def pair(a,b):
        if a=='no_event' or b=='no_event':return 'no_event'
        if a is None or b is None:return 'unknown'
        if components[a]==components[b]:return 'same'
        dates=[_iso_date(mentions[z].get('date','')) for z in (a,b)]
        if frozenset((components[a],components[b])) in diff or all(dates) and dates[0]!=dates[1]:return 'different'
        return 'unknown'
    def role(k):
        if k=='no_event':return 'no_event'
        if not k:return 'unknown'
        observed=set()
        for eid,e in mentions.items():
            if components[eid]!=components[k]:continue
            for r in e.get('participants',[]):
                if variant=='bind_project':
                    subj,_=_scoped_actor(r.get('who'),target,e,aliases,frags,components)
                else:
                    subj,_=_resolve_actor(r.get('who'),target,aliases,frags)
                if subj=='target' and _evidence(r,frags) and r.get('state') in ('present','absent'):
                    observed.add(r['state'])
        return next(iter(observed)) if len(observed)==1 else 'unknown'
    return dict(pairs=[pair(select(q['a'],q.get('occurrence_a')),select(q['b'],q.get('occurrence_b'))) for q in pairs],
                roles=[role(select(q['anchor'],q.get('occurrence'))) for q in roles],
                trace=dict(components=components,merges=merges,blocked=blocked))


def _occasion(event, frags):
    """Render extracted qualifiers only when attested in an original fragment."""
    date = str(event.get('date', '')).strip()
    match = re.fullmatch(r'(?:(\d{4})[-/.年])?(\d{1,2})[-/.月](\d{1,2})日?', date)
    if not match:
        return None
    year, month, day = match.groups()
    if not (1 <= int(month) <= 12 and 1 <= int(day) <= 31):
        return None
    month_day = f'{int(month)}月{int(day)}日'
    date_options = [date, f'{year}年{month_day}'] if year else [month_day, date]
    place, topic = (str(event.get(k, '')).strip() for k in ('place', 'topic'))
    if not place or not topic:
        return None
    for fid in _evidence(event, frags):
        source = frags[fid]['text']
        surface = next((d for d in date_options if d in source), None)
        if surface and place in source and topic in source:
            return surface, place, topic, fid
    return None


def _scoped_actor(who, target, event, aliases, frags, components):
    if who in ('target', target):
        return 'target', []
    if not who or who in ('unknown', 'other', 'ambiguous') or not event:
        return 'unknown', []
    scope = _occasion(event, frags)
    event_ids = set(_evidence(event, frags))
    matches = []
    for alias in aliases:
        if norm(alias.get('name', '')) != norm(who) or alias.get('who') not in ('other', 'target'):
            continue
        evidence = _evidence(alias, frags)
        if not evidence or not any(norm(who) in norm(frags[f]['text']) for f in evidence):
            continue
        component = components.get(alias.get('event'))
        same = component is not None and component == components.get(event['id'])
        # Match the occurrence in the alias witness, not in a different source
        # selected merely because it repeats an alias somewhere in the corpus.
        same |= any(fid in event_ids for fid in evidence)
        if scope:
            same |= any(all(item in frags[fid]['text'] for item in scope[:3]) for fid in evidence)
        if same:
            matches.append((alias['who'], evidence))
    if len({person for person, _ in matches}) != 1:
        return 'unknown', []
    return min(matches, key=lambda item:len(item[1]))


def _project(target, visible_pages, raw):
    frags = _visible_fragments(visible_pages)
    components, _, _ = _events(raw, frags)
    events = {e['id']:e for e in raw.get('events', []) if e.get('id') in components}
    aliases = raw.get('aliases', [])
    facts, decisions, seen_roles = [], [], set()
    for index, original in enumerate(raw.get('facts', [])):
        row = dict(original)
        event = events.get(row.get('event'))
        proof = _evidence(row, frags)
        person, binding = _scoped_actor(row.get('who'), target, event, aliases, frags, components)
        if proof and row.get('mode') == 'actual' and person == 'target':
            row['who'] = 'target'
            scope = _occasion(event, frags) if event else None
            if binding:
                proof.extend(binding)
                # The explicitly resolved identity must survive rendering as well.
                row['text'] = f"在该场次中“{original['who']}”指{target}。{original['text']}"
                decisions.append(dict(proposal=index, action='scoped alias witness', evidence=binding))
            if scope and row.get('kind') in ('duty', 'activity', 'visit', 'attendance'):
                date, place, topic, evidence = scope
                if not all(v in row['text'] for v in (date, place, topic)):
                    row['text'] = f"{row['text']}（所指场次为{date}在{place}的{topic}。）"
                    proof.append(evidence)
                    decisions.append(dict(proposal=index, action='resolve occurrence reference', evidence=[evidence]))
            if event and row.get('kind') == 'attendance':
                seen_roles.add((components[event['id']], row.get('value')))
            row['evidence'] = list(dict.fromkeys(proof))
        elif row.get('who') not in ('other', 'unknown'):
            row['who'] = 'unknown'
        facts.append(row)
    for eid, event in events.items():
        scope = _occasion(event, frags)
        if not scope:
            continue
        date, place, topic, anchor = scope
        for p in event.get('participants', []):
            state, proof = p.get('state'), _evidence(p, frags)
            person, binding = _scoped_actor(p.get('who'), target, event, aliases, frags, components)
            key = components[eid], state
            if person != 'target' or state not in ('present', 'absent') or not proof or key in seen_roles:
                continue
            verb = '到场参加了' if state == 'present' else '未到场参加'
            evidence = list(dict.fromkeys(proof + binding + [anchor]))
            facts.append(dict(text=f'{target}{verb}{date}在{place}的{topic}。', who='target',
                              kind='attendance', value=state, event=eid, evidence=evidence, mode='actual', selected=True))
            seen_roles.add(key)
            decisions.append(dict(proposal=len(facts)-1, action='project participant witness', evidence=evidence))
    result = reconcile(target, visible_pages, {**raw, 'facts':facts, 'aliases':[]}, 'bind')
    result['unknown'] = list(dict.fromkeys(s for s in raw.get('unknown', []) if isinstance(s, str) and s))
    result['trace'].update(mode='bind_project', projections=decisions)
    return result
