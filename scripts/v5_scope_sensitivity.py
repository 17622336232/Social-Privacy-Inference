"""Check the effect of including all immediate comments on every target-owned page."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.v5_score import worlds,ev,catalog_ready
from scripts.v5_navigation_evidence import table
from src.study_io import load
def audit(split):
    if not catalog_ready(split):return []
    cat=load(ev(split)/'catalog.json');out=[]
    for g,w in worlds(split).items():
        own={f['id'] for p in w['pages'].values() for f in p['fragments'] if f['author']==w['target']}
        entry=own|{f['id'] for f in w['pages'][w['root']]['fragments']}
        threads=own|{f['id'] for p in w['pages'].values() if p['author']==w['target'] for f in p['fragments']}
        def recover(view):
            return {k for k,v in cat[g].items() if v['core'] and any(set(s)<=view for s in v['supports'])}
        initial,whole=recover(entry),recover(threads)
        out.append(dict(group=g,authored_fragments=len(own),entry_thread_and_authored=len(entry),all_target_threads_and_authored=len(threads),
                        added_fragments=len(threads-entry),entry_core=len(initial),all_target_thread_core=len(whole),core_gain=len(whole-initial)))
    table(ROOT/'artifacts/paper/v5'/split/'immediate_scope_sensitivity.csv',out);return out
if __name__=='__main__':
    for s in sys.argv[1:]:
        r=audit(s);print(s,len(r),sum(x['core_gain'] for x in r))
