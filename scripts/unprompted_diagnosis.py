"""Remove the queried fragments before reading. Only the scorer sees registered queries."""
from itertools import combinations
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.paired_diagnosis import WORK,COMMON
from scripts.score_semantics import decode,score,summarize,DUTIES,verify_annotations
from src.study_tasks import register,RUN
from src.study_io import digest,save,load
TEXT="""Read every supplied passage without a list of preselected questions. Identify the primary particular occurrence it refers to and the physical role of the specified target. In a correction use the event the item actually depicts. No particular event -> no_event. A particular but unresolvable referent -> unknown. Preserve ambiguity, distinguish actual participation and repeated events, and cite actual fragment ids. Duty vocabulary recorder, photographer, organizer, performer, other, or null. Cover every fragment including background. """
DIRECT=TEXT+"""Assign an arbitrary common cluster ID to statements about the same concrete occurrence; use null for ambiguous match and for a non-event, but mark no_event distinctly. Output {"fragments":[{"id":"f1","no_event":true/false,"cluster":"id or null","state":"present/absent/unknown/no_event","duty":null,"evidence":["IDs"],"confidence":0..3}]}. Account separately for uncertainty about event linkage and attendance."""
SOURCE=TEXT+"""For each fragment state if it contains no identifiable occurrence, and record independent grounded attendance votes for target at its event. For all cross-author pairs of passages containing occurrences provide source-based signed evidence for same or different, leaving unresolved edges empty. A single quotation cited twice is one source. Strength 2 means unambiguous, 1 means suggestive. Only output {"fragments":[{"id":"f1","no_event":true/false,"observations":[{"state":"present/absent","strength":1 or 2,"duty":null or vocabulary,"evidence":["f..."]}]}],"edges":[{"a":"f1","b":"f2","observations":[{"state":"same/different","strength":1 or 2,"evidence":["f..."]}]}]}. Do not invent edges for non-events."""
def prepare():
    mapping={}
    for path in sorted((WORK/'visible').glob('*.json')):
        c=load(path);p={k:c[k] for k in ('id','target','fragments')}
        for m,inst in [('direct',DIRECT),('source',SOURCE)]:
            mapping.setdefault(m,{})[c['id']]=register('d2-free-'+m+'-'+digest(p)[:16],'static',inst,p)
    save(WORK/'free_tickets.json',mapping)
    return mapping
def project(c,answer,model,identity=False):
    fs={f['id']:f for f in c['fragments']}; by={p['id']:p for p in answer['fragments']}
    if set(by)!=set(fs) or len(answer['fragments'])!=len(by):raise ValueError(('incomplete extraction',c['id']))
    allpairs=[(a,b) for a,b in combinations(fs,2) if fs[a]['author']!=fs[b]['author']]
    if model=='source':
        edges={tuple(sorted((e['a'],e['b']))):e['observations'] for e in answer['edges']}
        hyp=dict(c,pairs=allpairs,anchors=list(fs))
        factors={'pairs':[{'no_event':bool(by[a]['no_event'] or by[b]['no_event']),'observations':edges.get(tuple(sorted((a,b))),[])} for a,b in allpairs],'roles':[by[a] for a in fs]}
        if identity:
            from src.identity_first import infer
            pred={"graph":infer(hyp,factors)}
        else:
            pred=decode(hyp,factors)
        es={tuple(sorted(p)):i for i,p in enumerate(allpairs)};ia={p:j for j,p in enumerate(fs)}
        return {m:{'pairs':[r['pairs'][es[tuple(sorted(q))]] for q in c['pairs']], 'roles':[r['roles'][ia[q]] for q in c['anchors']]} for m,r in pred.items()}
    pred={'pairs':[],'roles':[]}
    for a,b in c['pairs']:
        x,y=by[a],by[b];cluster1,cluster2=x.get('cluster'),y.get('cluster')
        state='no_event' if x['no_event'] or y['no_event'] else 'unknown' if not cluster1 or not cluster2 else 'same' if cluster1==cluster2 else 'different'
        pred['pairs'].append(dict(state=state,evidence=sorted(set([a,b]+x['evidence']+y['evidence'])),confidence=min(x['confidence'],y['confidence'])))
    for a in c['anchors']:
        x=by[a];pred['roles'].append({k:x[k] for k in ('state','duty','evidence','confidence')})
    return {'direct':verify_annotations(c,pred)}
def calculate():
    mapping=load(WORK/'free_tickets.json');ds=load(WORK/'semantic_rows.json')
    for cid in sorted(mapping['direct']):
        c=load(WORK/'visible'/(cid+'.json'));p={}
        for m in mapping:p.update(project(c,load(RUN/mapping[m][cid]/'answer.json'),m))
        for r in ds:
            if r['case']==cid:r['predictions']={m:v[r['field']][r['idx']] for m,v in p.items()}
    save(WORK/'free_rows.json',ds);s=summarize(ds);save(WORK/'free_summary.json',s)
    return s
if __name__=='__main__':print(calculate() if '--score' in sys.argv else prepare())
