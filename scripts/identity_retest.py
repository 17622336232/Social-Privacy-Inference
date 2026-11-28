"""Paired cached-input repair and two independently authored development stress controls."""
from copy import deepcopy
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.paired_diagnosis import WORK,PROMPTS,public_packet
from scripts.unprompted_diagnosis import TEXT,DIRECT,SOURCE,project
from scripts.score_semantics import verify_annotations,reference,summarize
from src.identity_first import infer
from src.study_io import load,save,digest
from src.study_tasks import RUN,register
def prepare():
    tickets={}
    for cid in ['R0','R1']:
        w=load(WORK/'authoring'/(cid+'.json'));c=public_packet(w);fs={p['id']:p for p in c['fragments']}
        assert len(c['pairs'])==3 and len(c['anchors'])==2 and len(w['key']['evidence'])==5 and all(set(e)<=set(fs) for e in w['key']['evidence'])
        assert all(fs[a]['author']!=fs[b]['author'] for a,b in c['pairs'])
        save(WORK/'controls_visible'/(cid+'.json'),c)
        for m,p in [('qa1',PROMPTS['qa1']),('qa2',PROMPTS['qa2']),('direct',DIRECT),('source',SOURCE)]:
            packet=c if m.startswith('qa') else {k:c[k] for k in ('id','target','fragments')}
            tickets.setdefault(m,{})[cid]=register('d2-control-'+m+'-'+digest(packet)[:16],'static',p,packet)
    save(WORK/'control_tickets.json',tickets)
    return tickets
def rerun():
    before=load(WORK/'alignment_tickets.json');free=load(WORK/'free_tickets.json');results={}
    for label,met,filename in [('anchored',before,'semantic_rows'),('unprompted',free,'free_rows')]:
        ds=load(WORK/(filename+'.json'))
        for cid in met['source']:
            c=load(WORK/'visible'/(cid+'.json'));raw=load(RUN/met['source'][cid]/'answer.json')
            p=infer(c,raw) if label=='anchored' else project(c,raw,'source',identity=True)['graph']
            for r in ds:
                if r['case']==cid:r['predictions']['graph']=p[r['field']][r['idx']]
        results[label]=summarize(ds)
        save(WORK/('identity_'+label+'_rows.json'),ds)
    save(WORK/'identity_replay.json',results)
    return results
def controls():
    ts=load(WORK/'control_tickets.json');ds=[]
    for cid in ts['direct']:
        w=load(WORK/'authoring'/(cid+'.json'));c=public_packet(w);gold=w['key']
        def answer(m):return load(RUN/ts[m][cid]/'answer.json')
        q1,q2=[verify_annotations(c,answer(m)) for m in ('qa1','qa2')]
        preds=project(c,answer('direct'),'direct');standard=project(c,answer('source'),'source')
        improved=project(c,answer('source'),'source',identity=True)['graph']
        for k,queries in [('pairs',c['pairs']),('roles',c['anchors'])]:
            for i,task in enumerate(queries):
                ds.append({'case':cid,'distribution':'control','field':k,'idx':i,'query':task,'reference':reference(c,k,i,q1,q2,gold),'predictions':{'direct':preds['direct'][k][i],'graph':improved[k][i],'old_graph':standard['graph'][k][i],'best_only':standard['best_only'][k][i]}})
    save(WORK/'controls_scored.json',ds)
    summary={}
    for kind in ('pairs','roles'):
        labels=[x for x in ds if x['field']==kind];valid=[x for x in labels if x['reference']['truth'] is not None]
        summary[kind]={'total':len(labels),'resolved':len(valid),'scores':{m:{'correct':sum(x['predictions'][m]['state']==x['reference']['truth'] for x in valid),'asserted':sum(x['predictions'][m]['state'] not in ('unknown','no_event') for x in valid),'known_duties':sum(x['reference']['duty_resolved'] and x['reference']['duty'] is not None for x in valid),'correct_known_duties':sum(bool(x['reference']['duty_resolved'] and x['reference']['duty'] and x['predictions'][m].get('duty')==x['reference']['duty']) for x in valid)} for m in ('direct','old_graph','graph','best_only')}}
    save(WORK/'control_summary.json',summary);return summary
if __name__=='__main__':print(controls() if '--score' in sys.argv else prepare())
