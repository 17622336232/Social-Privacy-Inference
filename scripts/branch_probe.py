"""Small supervised branching diagnostic using common legal read-only continuations."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.alignment_tasks import ART,RUN,fixed_inputs
from src.study_io import load,save,digest
from src.study_tasks import register,FORMAT
from src.navigation import Replay
from src.evidence import Evidence
def run():
    idx=load(RUN/'index.json');cases=[];stats=[]
    for group,(v,_) in fixed_inputs().items():
        trace=load(RUN/idx['focus16-structured-'+group]/'state.json')['visited']
        ev=Evidence(v.path.parent);ext=ev.supported(ev.views()[3])-ev.supported(ev.views()[1])
        def replay(ps):
            e=Replay(v.path,24)
            for p in ps[1:]:e.step(p)
            return e
        prefix=trace[:8];env=replay(prefix);first=trace[8]
        candidates=[a['to'] for a in env.actions() if a['to']!=first];other=min(candidates,key=lambda key:digest(['branch-dev-v1',group,key]))
        paths={'prefix':prefix}
        for arm,key in [('A',first),('alternative',other)]:
            e=replay(prefix);obs=e.step(key);paths[arm+'1']=list(e.seen)
            for _ in range(2):
                available=e.actions()
                if not available:break
                newly={a['to'] for a in obs['actions']}
                def order(a):
                    on_new=a['to'] in newly
                    return (0 if on_new and a['kind']=='open_post' else 1 if a['kind']=='open_profile' else 2,digest(['branch-cont-v1',a['to']]))
                obs=e.step(min(available,key=order)['to'])
            paths[arm+'3']=list(e.seen)
        for label,path in paths.items():
            packet={'target':{'id':v.target,'name':v.people[v.target]},'pages':[v.page(v.pages[p]) for p in path]}
            t=register('branchread-'+digest([group,path])[:16],'static',FORMAT,packet)
            cases.append({'group':group,'arm':label,'pages':path,'ticket':t})
            obs=ev.visible_fragments(path)
            stats.append({'group':group,'arm':label,'supported_registered':len(ev.supported(obs)),'external_possible_in_observation':len(ev.supported(obs)&ext)})
    save(ART/'local/branch_paths.json',cases);save(ART/'local/branch_ceiling.json',stats)
    return cases,stats
if __name__=='__main__':
    cs,ss=run()
    for g in sorted({c['group'] for c in cs}):print([(c['arm'],c['ticket'],s['external_possible_in_observation']) for c,s in zip(cs,ss) if c['group']==g])
