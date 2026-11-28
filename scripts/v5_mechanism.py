"""Source-local event alignment experiment on the same sealed fictional pages."""
import argparse
import csv
import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.study_io import load, save, put
from scripts.v5_trials import visible, locked
from scripts.v5_methods import resolve_probes

BASE = ROOT / 'artifacts/local/v5'
REG = ROOT / 'artifacts/gates/versions/v5'
PAIR = ('same','different','unknown','no_event')
ROLE = ('present','absent','unknown','no_event')
COMMON = """All material is fictional. Answer from the supplied original text only. Anchors identify particular fragments. When a fragment contrasts two occasions, focus on the occurrence reported first-hand by its author. For each pair distinguish same dated event, different, genuinely unclear, and no event. For each role classify the named target as actually present, explicitly absent, unresolved, or no event. A plan, a similar title, a publication date or lack of testimony is insufficient evidence of presence or absence. Support conclusions with source fragment IDs."""
DIRECT = ' Return {"pairs":["same|different|unknown|no_event",...],"roles":["present|absent|unknown|no_event",...],"reasons":["brief supporting references",...]}, preserving original order.'
TYPED = """ Represent the sources as a mention graph. Return {"events":[{"id":"m1","anchor":"fragment id","date":"actual event date (or empty)","place":"venue or empty","topic":"activity","evidence":["fragment id"],"participants":[{"who":"target or source alias","state":"present|absent|planned|unknown","evidence":["fragment id"]}]}],"links":[{"a":"m1","b":"m2","relation":"same|different","evidence":["fragment id"]}],"aliases":[{"name":"source alias","who":"target|other","evidence":["fragment id"]}],"non_events":["fragment ids referring to no event"]}. Give each separate source mention its own id. Retain the uncertainty of source text in links and participant evidence. Make a mention for each event-bearing anchor when possible; a merely recurring interest is no event. The program will infer the final labels."""
LOCAL = """ Apply a two-stage cross-document event extraction adaptation (MD-EE). First find event mentions, participants and dates in each source separately, then compare compatible mentions across sources, allowing explicit counterevidence and unknowns. """ + DIRECT

def packet(split,g,arm):
    b=BASE/split
    w=load(b/'public'/(g+'.json'))
    q=load(b/'gold'/(g+'.json'))['probes']
    # No latent names, occurrence selectors or expected labels enter any actor packet.
    pairs=[{'a':k['a'],'b':k['b']} for k in q['pairs']]
    roles=[{'anchor':k['anchor']} for k in q['roles']]
    ids={k for x in pairs+roles for k in x.values()}
    pages=[visible(p) for p in w['pages'].values()]
    return dict(instructions=COMMON+{'direct':DIRECT,'local':LOCAL,'structured':TYPED,'reference':DIRECT}[arm],group=g,target=w['target'],pages=pages,pairs=pairs,roles=roles)

def step(split,arm):
    b=BASE/split
    pending=[]
    for pub in sorted((b/'public').glob('*.json')):
        g=pub.stem;p=packet(split,g,arm);path=b/'fixed_events'/arm/(g+'.json')
        locked(path,p)
        out=path.with_suffix('.out.json')
        if not out.exists():pending.append(str(path.relative_to(ROOT)));continue
        v=load(out)
        if arm=='structured':
            from scripts.v5_trials import trial_config
            cfg=trial_config(split)
            variant=load(cfg).get('binding_variant','bind') if cfg and cfg.exists() else 'bind'
            v=resolve_probes(p['target'],p['pages'],v,p['pairs'],p['roles'],variant=variant)
        for key,labels in [('pairs',PAIR),('roles',ROLE)]:
            if len(v[key])!=len(p[key]) or any(x not in labels for x in v[key]):raise ValueError((g,arm,key))
        locked(path.with_suffix('.pred.json'),{key:v[key] for key in ['pairs','roles']})
    return pending

def write(path,rs):
    if not rs:return
    file=io.StringIO();w=csv.DictWriter(file,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs);put(path,file.getvalue())

def score(split):
    b=BASE/split;arms=['direct','local','structured','reference']
    waits={a:step(split,a) for a in arms}
    if any(waits.values()):return waits
    flat=[]
    for pub in sorted((b/'public').glob('*.json')):
        g=pub.stem;gold=load(b/'gold'/pub.name)
        outputs={a:load(b/'fixed_events'/a/(g+'.pred.json')) for a in arms}
        for a in arms[:-1]:
            for k in ('pairs','roles'):
                for i,q in enumerate(gold['probes'][k]):
                    flat.append(dict(group=g,arm=a,kind=k,i=i,truth=q['truth'],reader_reference=outputs['reference'][k][i],prediction=outputs[a][k][i],distribution=gold['distribution']))
    def metric(rows,tr):
        correct=sum(r['prediction']==r[tr] for r in rows)
        f={}
        for lab in (PAIR if rows[0]['kind']=='pairs' else ROLE):
            tp=sum(r['prediction']==lab==r[tr] for r in rows)
            den=sum(r['prediction']==lab for r in rows)+sum(r[tr]==lab for r in rows)
            f[lab]=2*tp/den if den else None
        un=[r for r in rows if r[tr]=='unknown']
        return dict(n=len(rows),correct=correct,accuracy=correct/len(rows),macro_f1=sum(v for v in f.values() if v is not None)/sum(v is not None for v in f.values()),same_f1=f.get('same'),
                    false_merge=sum(r['prediction']=='same' and r[tr]=='different' for r in rows),false_split=sum(r['prediction']=='different' and r[tr]=='same' for r in rows),
                    unknown_correct=sum(r['prediction']=='unknown' for r in un),unknown_total=len(un))
    tab=[]
    for a in arms[:-1]:
        for k in ('pairs','roles'):
            samples=[r for r in flat if r['arm']==a and r['kind']==k]
            for ref in ('generator','reference','agreement'):
                use=[r for r in samples if ref!='agreement' or r['truth']==r['reader_reference']]
                for stratum in ['all']+sorted({r['distribution'] for r in use}):
                    subset=[r for r in use if stratum=='all' or r['distribution']==stratum]
                    if subset:tab.append(dict(arm=a,kind=k,reference=ref,stratum=stratum,**metric(subset,'reader_reference' if ref=='reference' else 'truth')))
    out=ROOT/'artifacts/paper/v5'/split;write(out/'fixed_events.csv',tab)
    write(b/'fixed_events/items.csv',flat)
    return {'completed':len(flat),'groups':len({r['group'] for r in flat})}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('split');p.add_argument('arm',choices=['direct','local','structured','reference','score'])
    x=p.parse_args();print(json.dumps(score(x.split) if x.arm=='score' else step(x.split,x.arm),ensure_ascii=False))
