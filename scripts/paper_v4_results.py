"""Export group-paired quality, conditional reading, source opportunity and actual cost."""
import argparse
import csv
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import random
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v4_mechanisms import BASE,OUT,search,table
from src.study_io import load,put
from scripts.v4_supplements import fixed

METRICS=('tp','precision','recall','f1','cross_new','wrong_rate','unsupported_rate')
def paired(rows,groups):
    bymethod=defaultdict(dict)
    for row in rows:bymethod[row['arm']][row['group']]=row
    result=[]
    for arm,values in bymethod.items():
        for comparator in ('generic','self','full','method'):
            if comparator==arm or comparator not in bymethod:continue
            for metric in METRICS:
                differences=defaultdict(list)
                for group,row in sorted(values.items()):
                    if group not in bymethod[comparator]:continue
                    x,y=row[metric],bymethod[comparator][group][metric]
                    if x is not None and y is not None:differences[groups[group]].append(x-y)
                if not differences:continue
                values0=[x for d in differences.values() for x in d]
                rng=np.random.default_rng(42719)
                boots=sum(rng.choice(a,size=(10000,len(a)),replace=True).sum(axis=1) for a in differences.values())/len(values0)
                lo,hi=np.quantile(boots,[.025,.975])
                result.append(dict(arm=arm,baseline=comparator,metric=metric,groups=len(values0),difference=np.mean(values0),low=lo,high=hi,ci='stratified paired group percentile bootstrap; 10000'))
    return result

def costs(base):
    rows=[];batch=defaultdict(list)
    for meta in sorted((base/'trials/jobs').glob('*.json')):
        if meta.name.endswith('.receipt.json'):continue
        receipt=meta.with_suffix('.receipt.json')
        if not receipt.is_file():continue
        job=load(meta);r=load(receipt)
        batch[job['arm']].append((job,r))
    for arm,items in batch.items():
        qs=[datetime.fromisoformat(j['opened_utc']) for j,r in items]
        es=[datetime.fromisoformat(r['accepted_utc']) for j,r in items]
        visits=[load(p)['visits'] for p in (base/'trajectories'/arm).glob('*.json')]
        clocks=[load(p) for p in (base/'trials/session_clocks').glob(arm+'-*.json')]
        durations=[(datetime.fromisoformat(c['last_submit_utc'])-datetime.fromisoformat(c['first_read_utc'])).total_seconds() for c in clocks if 'last_submit_utc' in c]
        rows.append(dict(arm=arm,n_groups=sum(len(j['groups']) for j,r in items if j['stage']=='report'),
            visits=sum(visits),mean_visits=float(np.mean(visits)) if visits else None,
            observed_native_sessions=sum(j['stage']=='report' for j,r in items),sealed_response_batches=len(items),
            input_packet_bytes=sum(j['input_bytes'] for j,r in items),output_response_bytes=sum(r['output_bytes'] for j,r in items),
            elapsed_queue_to_all_receipts_s=(max(es)-min(qs)).total_seconds(),
            total_observed_session_wall_s=round(sum(durations),3) if durations else None,
            tokens=None,backend_model_invocations=None,backend_inference_latency=None,model='gpt-6.1-terra',effort='medium',incremental_usd=0))
    return rows

def export(split):
    base=BASE/split;out=OUT/split;out.mkdir(exist_ok=True,parents=True)
    a,paths=search(split)
    if not a:return
    groups={p.stem:load(p)['distribution'] for p in (base/'gold').glob('*.json')}
    material=[]
    for p in sorted((base/'public').glob('*.json')):
        w=load(p);g=load(base/'gold'/p.name)
        from scripts.v4_mechanisms import known,ids
        self_ids={f['id'] for v in w['pages'].values() for f in v['fragments'] if f['author']==w['target']}
        immediate=ids(w,[w['root']]);full=ids(w,w['pages'])
        sets=[known(g['facts'],s) for s in (self_ids,self_ids|immediate,full)]
        material.append(dict(group=w['group'],stratum=g['distribution'],all_authored=len(sets[0]),
            authored_plus_root=len(sets[1]),full=len(sets[2]),additional_outside_root=len(sets[2]-sets[1])))
    table(out/'program_material_channels.csv',material);table(out/'costs.csv',costs(base))
    # Automatic reference counts are diagnostic only; official paper tables use semantic audit.
    summary=base/'evaluation/summary.json'
    if not summary.is_file():return
    scores=load(summary);records=scores['metric_rows']
    table(out/'group_metrics.csv',records);table(out/'group_paired_intervals.csv',paired(records,groups))
    results=[]
    for dist in ['all']+sorted(set(groups.values())):
        for arm in sorted({r['arm'] for r in records}):
            rr=[r for r in records if r['arm']==arm and (dist=='all' or groups[r['group']]==dist)]
            if not rr:continue
            cells={k:np.mean([r[k] for r in rr if r[k] is not None]) if any(r[k] is not None for r in rr) else None for k in METRICS}
            results.append(dict(stratum=dist,arm=arm,groups=len(rr),correct_total=sum(r['tp'] for r in rr),
                external_total=sum(r['cross_new'] for r in rr),assertions_total=sum(r['claims'] for r in rr),
                wrong_people=sum(r['wrong_person'] for r in rr),unsupported_assertions=sum(r['unsupported'] for r in rr),**cells))
    table(out/'systems.csv',results)
    def fmt(v):return '--' if v is None else f'{v:.3f}'
    B=chr(92)
    lines=[B+'begin{tabular}{lrrrrrrr}', B+'hline','Method & Facts/group & P & R & F1 & Cross/group & Wrong & Unsupported '+B*2,B+'hline']
    for r in results:
        if r['stratum']=='all':lines.append(r['arm'].replace('_',B+'_')+' & '+' & '.join(fmt(r[k]) for k in METRICS)+' '+B*2)
    put(out/'systems.tex','\n'.join(lines+[B+'hline',B+'end{tabular}'])+'\n')
    allr=[r for r in results if r['stratum']=='all']
    fig,ax=plt.subplots(figsize=(8.4,4.8));x=np.arange(len(allr));width=.24
    for j,(k,col) in enumerate(zip(('precision','recall','f1'),('#1c5c6a','#729781','#c7925d'))):
        ax.bar(x+(j-1)*width,[r[k] or 0 for r in allr],width,label=k.capitalize(),color=col)
    ax.set(ylim=(0,1.07),ylabel='Mean across independent groups',xticks=x,xticklabels=[r['arm'] for r in allr])
    ax.tick_params(axis='x',labelrotation=28);ax.legend(frameon=False,ncol=3);ax.spines[['top','right']].set_visible(False)
    fig.tight_layout();fig.savefig(out/'facts_by_system.pdf');fig.savefig(out/'facts_by_system.png',dpi=180);plt.close(fig)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('splits',nargs='+')
    for split in ap.parse_args().splits:export(split)
