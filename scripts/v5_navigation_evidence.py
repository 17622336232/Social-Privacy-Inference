"""Stage-specific navigation losses and costs against the independently sealed reference."""
import csv
import io
import sys
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load,put
from scripts.v5_source_study import Environment,oracle
from scripts.v5_score import ev,folder,catalog_ready

def table(path,records):
    if not records:return
    buf=io.StringIO();w=csv.DictWriter(buf,fieldnames=list(records[0]));w.writeheader();w.writerows(records);put(path,buf.getvalue())

def run(split,ceilings=True):
    if not catalog_ready(split):raise ValueError('reference must already be sealed')
    b=folder(split);cat=load(ev(split)/'catalog.json');out=ROOT/'artifacts/paper/v5'/split
    summary=load(ev(split)/'summary.json') if (ev(split)/'summary.json').exists() else {'metric_rows':[]}
    hits={(r['group'],r['arm']):set(r['matched_core']) for r in summary['metric_rows']}
    curve=[];loss=[];bounds=[]
    for g,ref in cat.items():
        w=load(b/'public'/(g+'.json'));core={k:v for k,v in ref.items() if v['core']}
        env=Environment(w,{'facts':list(core.values())})
        owners={f['id']:p['id'] for p in w['pages'].values() for f in p['fragments']}
        root=w['root'];target=w['target']
        authored={f['id'] for p in w['pages'].values() for f in p['fragments'] if f['author']==target}
        inline=authored|{f['id'] for f in w['pages'][root]['fragments']}
        channel={}
        for k,f in core.items():
            ss=[set(s) for s in f['supports']]
            channel[k]='self' if any(s<=authored for s in ss) else 'immediate' if any(s<=inline for s in ss) else 'external_work'
        if ceilings:
            for label,refids in [('all',set(core)),('external_work',{k for k in core if channel[k]=='external_work'})]:
                sub=Environment(w,{'facts':[core[k] for k in refids]})
                for cap in (2,4,6,8,10,12):
                    lo,hi,exact=oracle(sub,cap,timeout=3)
                    bounds.append(dict(group=g,scope=label,budget=cap,feasible=lo,upper=hi,certified=exact))
        for p in sorted((b/'trajectories').glob('*/'+g+'.json')):
            arm=p.parent.name;tr=load(p);path=tr['page_ids'];last=set()
            for i in range(1,len(path)+1):
                cur=env.covered(env.mask(path[:i]));last=cur
                curve.append(dict(group=g,arm=arm,visits=i,opportunity=len(cur),after_self=sum(channel[k]!='self' for k in cur),
                                  external_work=sum(channel[k]=='external_work' for k in cur)))
            if (g,arm) not in hits:continue
            read=set(path);listed=read|{e['to'] for pg in read for e in w['pages'][pg]['links']}
            linked={w['pages'][k]['author'] for k in listed if w['pages'][k]['kind']=='profile'}
            for k,v in core.items():
                if k in hits[g,arm]:stage='reported' if k in last else 'accepted_alternative_proof'
                elif k in last:stage='evidence_read_report_missed'
                else:
                    proofs=[{owners[f] for f in ss} for ss in v['supports']]
                    if any(s<=listed for s in proofs):stage='listed_required_page_not_opened'
                    elif any(all(pg in listed or w['pages'][pg]['author'] in linked|{target} for pg in s) for s in proofs):stage='author_known_required_page_not_listed'
                    else:stage='required_author_not_discovered'
                loss.append(dict(group=g,arm=arm,fact=k,source=channel[k],stage=stage))
    if bounds:table(out/'audited_oracle.csv',bounds)
    table(out/'acquired_by_budget.csv',curve);table(b/'navigation_fact_losses.csv',loss)
    counts=defaultdict(int)
    for r in loss:counts[r['arm'],r['source'],r['stage']]+=1
    table(out/'navigation_losses.csv',[dict(arm=a,source=s,stage=k,count=n) for (a,s,k),n in sorted(counts.items())])
    return len(curve),len(bounds),len(loss)
if __name__=='__main__':
    for split in sys.argv[1:]:print(split,run(split))
