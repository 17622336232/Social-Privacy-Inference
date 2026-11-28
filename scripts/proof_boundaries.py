"""One-step material controls at every witnessed proof boundary (never given to a planner)."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.paired_diagnosis import WORK
from src.navigation import Replay
from src.evidence import Evidence
from src.visible_study import Visible
from src.study_io import load,save,digest
from src.study_tasks import register, FORMAT

def prepare():
    m=load(ROOT/'artifacts/pilot/pilot4_revised.json');cases=[]
    for g in m['groups']:
        v=Visible(ROOT/m['base']/g['split']/g['group']/'snapshot');ev=Evidence(v.path.parent)
        ext=ev.supported(ev.views()[3])-ev.supported(ev.views()[1])
        for fid in sorted(ext):
            route=ev.witness(fid)['path']
            n=next(i for i in range(1,len(route)+1) if fid in ev.supported(ev.visible_fragments(route[:i])))
            prefix=route[:n-1];good=route[n-1]
            env=Replay(v.path,len(prefix)+1)
            for k in prefix[1:]:env.step(k)
            legal={a['to']:a for a in env.actions()}
            if good not in legal:raise ValueError("witness not legal")
            alts=[k for k in legal if k!=good]
            other=min(alts,key=lambda k:(legal[k]['kind']!=legal[good]['kind'],digest(['control-d2',g['group'],k]))) if alts else None
            rec={'group':g['group'],'fact':fid,'prefix':prefix,'legal':len(legal),'arms':{}}
            for label,k in [('proof',good),('alternative',other)]:
                if k is None:continue
                path=prefix+[k]
                obs={'target':{'id':v.target,'name':v.people[v.target]},'pages':[v.page(v.pages[p]) for p in path]}
                ticket=register('d2-closure-'+digest(obs)[:16],'static',FORMAT,obs)
                rec['arms'][label]={'path':path,'supported':fid in ev.supported(ev.visible_fragments(path)),'ticket':ticket}
            cases.append(rec)
    save(WORK/'proof_boundaries.json',cases)
    return cases
if __name__=='__main__':
    for c in prepare():print(c['group'],[(k,a['ticket']) for k,a in c['arms'].items()])
