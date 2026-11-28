"""Check logical implications of locked author keys; never read predictions or edit labels."""
from collections import defaultdict
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.paired_diagnosis import WORK
from src.study_io import load,save

def run():
    results=[]
    for cid in ('M0','M1','M2','M3','R0','R1'):
        v=load(WORK/'authoring'/(cid+'.json'));gold=v['key']
        ids={r['id'] for r in v['fragments']};parent={k:k for k in ids}
        def root(k):
            while parent[k]!=k:k=parent[k]
            return k
        for (a,b),s in zip(v['pairs'],gold['pairs'],strict=True):
            if s=='same':parent[root(a)]=root(b)
        conflicts=[]
        for i,((a,b),s) in enumerate(zip(v['pairs'],gold['pairs'],strict=True)):
            if s=='different' and root(a)==root(b):conflicts.append(['pairs',i,'same/different closure conflict'])
        for j,(a,state,duty) in enumerate(zip(v['anchors'],gold['roles'],gold['duties'],strict=True)):
            if duty and state!='present':conflicts.append(['roles',j,'onsite duty without established attendance'])
            for k in range(j):
                if root(v['anchors'][k])==root(a) and {gold['roles'][k],state}=={'present','absent'}:
                    conflicts += [['roles',i,'opposed attendance for the same established event'] for i in [k,j]]
        for i,s in enumerate(gold['evidence']):
            if not set(s)<=ids:raise ValueError('dangling source')
        results.append({'case':cid,'structural_checks':'complete','logical_conflicts':conflicts})
    save(WORK/'truth_consistency.json',results);return results
if __name__=='__main__':print(run())
