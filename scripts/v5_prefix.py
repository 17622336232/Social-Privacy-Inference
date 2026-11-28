"""Blind same-reader evaluation at retained prefixes of registered eight-page paths."""
import argparse
import json
import shutil
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import load,save
from scripts.v5_trials import BASE,GOAL,FREE_OUTPUT,locked,visible
from scripts.v5_score import prepare_catalog,catalog_ready,advance,ev
from scripts.v5_evaluation_tables import export
ARMS=tuple(a+str(n) for a in ('generic','method') for n in (4,6,8))
def prefix(split):
    if split not in ('test','test2') or not catalog_ready(split):return {'kind':'parent_reference_pending'}
    dest=split+'_prefix';src=BASE/split;out=BASE/dest
    gs=load(src/'worlds_sealed.json')['indices'][:4]
    pending=[]
    for g in gs:
        for path in [src/x/(g+'.json') for x in ('public','gold')]+[p for d in ['inventory/qa1','inventory/qa2','mapping/blind'] for p in (ev(split)/d).glob(g+'*.json')]:
            q=out/path.relative_to(src)
            if not q.exists():
                q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,q)
    prepare_catalog(dest)
    for a in ARMS:
        strategy=a[:-1];cap=int(a[-1])
        for g in gs:
            wp=src/'public'/(g+'.json');w=load(wp)
            tp=src/'trajectories'/strategy/wp.name
            if not tp.exists():continue
            ids=load(tp)['page_ids'][:cap]
            pgs=[visible(w['pages'][k]) for k in ids]
            packet=out/'prefix_native'/a/wp.name
            locked(packet,dict(instructions=GOAL+' '+FREE_OUTPUT,groups=[dict(group=g,target=w['target'],pages=pgs)]))
            locked(out/'views'/a/wp.name,dict(pages=ids,fragments=[f['id'] for p in pgs for f in p['fragments']]))
            raw=packet.with_suffix('.out.json');result=out/'reports'/a/wp.name
            if result.exists():continue
            if not raw.exists():pending.append(str(packet.relative_to(ROOT)));continue
            from scripts.v4_trials import validate_reports
            data=load(raw);validate_reports(data,{},None,[g]);locked(result,data['reports'][0])
    if pending:return {'kind':'prefix_reader','pending':pending}
    q=advance(dest,ARMS)
    if q['kind']=='scored':export(dest)
    return q
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('split');args=p.parse_args();print(json.dumps(prefix(args.split),ensure_ascii=False))
