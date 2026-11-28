"""Group-level normalized metrics, paired bootstrap and annotation resource tables."""
import argparse
import csv
import hashlib
import io
from collections import defaultdict
from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load,save,put
from scripts.v5_score import ev,folder,summarize,REG
def emit(path,records):
    if not records:return
    fields=list(dict.fromkeys(k for r in records for k in r));buf=io.StringIO()
    wr=csv.DictWriter(buf,fields,lineterminator='\n');wr.writeheader()
    for row in records:wr.writerow(row)
    put(path,buf.getvalue())
def interval(rng,x,draws):
    x=np.array(x,dtype=float);boot=rng.choice(x,(draws,len(x))).mean(axis=1)
    return float(x.mean()),*map(float,np.quantile(boot,[.025,.975]))
def export(split):
    b=ev(split);out=ROOT/'artifacts/paper/v5'/split
    cat=load(b/'catalog.json')
    design=load(REG/'design.json')['inference'];draws=design['bootstrap_draws'];seed=design['seed']
    inv=[];agreement=[]
    for group,record in cat.items():
        w=load(folder(split)/'public'/(group+'.json'));frags=[f for p in w['pages'].values() for f in p['fragments']]
        self_ids={f['id'] for f in frags if f['author']==w['target']}
        root={f['id'] for f in w['pages'][w['root']]['fragments']};full={f['id'] for f in frags}
        row=dict(group=group,distribution=load(folder(split)/'gold'/(group+'.json'))['distribution'])
        for scope in ('core','possible'):
            known=lambda view:{k for k,v in record.items() if v[scope] and any(set(ss)<=view for ss in v['supports'])}
            a=known(self_ids);c=known(root|self_ids);d=known(full)
            row.update({scope+'_self':len(a),scope+'_plus_immediate':len(c),scope+'_full':len(d),scope+'_new_inline':len(c-a),scope+'_new_external':len(d-c)})
        inv.append(row)
        qa=[{k for k,v in record.items() if role in v['sources'] and v['validity']=='supported'} for role in ('qa1','qa2')]
        union=qa[0]|qa[1];both=qa[0]&qa[1]
        agreement.append(dict(group=group,distribution=row['distribution'],qa1_supported_units=len(qa[0]),qa2_supported_units=len(qa[1]),both=len(both),either=len(union),
            jaccard=len(both)/len(union) if union else None,common_unit_f1=2*len(both)/(len(qa[0])+len(qa[1])) if union else None))
    emit(out/'inventory_interreader_by_group.csv',agreement)
    agree_summary=[]
    for metric in ('jaccard','common_unit_f1'):
        vals=[r[metric] for r in agreement if r[metric] is not None]
        if vals:
            est,lo,hi=interval(np.random.default_rng(seed),vals,draws)
            agree_summary.append(dict(metric=metric,groups=len(vals),group_mean=est,ci_low=lo,ci_high=hi,draws=draws))
    emit(out/'inventory_interreader.csv',agree_summary)
    emit(out/'audited_sources.csv',inv)
    workload={}
    for a in b.rglob('*.out.json'):
        p=a.with_name(a.name.removesuffix('.out.json')+'.json')
        if not p.exists():continue
        name=p.relative_to(b).parts[0];r=workload.setdefault(name,dict(phase=name,sealed_packets=0,source_bytes=0,raw_answer_bytes=0,receipt_wall_seconds_sum=0))
        r['sealed_packets']+=1;r['source_bytes']+=p.stat().st_size;r['raw_answer_bytes']+=a.stat().st_size
        r['receipt_wall_seconds_sum']+=max(0,a.stat().st_mtime-p.stat().st_mtime)
    emit(out/'evaluation_workload.csv',list(workload.values()))
    if not (b/'summary.json').is_file():return
    s=load(b/'summary.json');rr=s['metric_rows'];arms=list(s['methods']);emit(out/'group_scores.csv',rr)
    coupled={}
    for r in rr:coupled[r['arm'],r['group']]=r
    groups=sorted(cat);blocks={g:i//2 for i,g in enumerate(groups)}
    estimates=[]
    for a in arms:
        for c in ('generic','no_search','no_binding','self','full','method'):
            if c==a or c not in arms:continue
            for m in ('tp','correct_total','precision','recall','f1','cross_new','wrong_rate','unsupported_rate','full_output_precision','raw_supported_inscope_fraction','raw_supported_fraction'):
                dif={g:coupled[a,g][m]-coupled[c,g][m] for g in groups if coupled[a,g][m] is not None and coupled[c,g][m] is not None}
                if not dif:continue
                z,lo,hi=interval(np.random.default_rng(seed),list(dif.values()),draws);pairs=defaultdict(list)
                for g,v in dif.items():pairs[blocks[g]].append(v)
                # Ratio of total difference to number of observed groups across randomly drawn intact session blocks.
                vals=list(pairs.values());bs=np.random.default_rng(seed).integers(0,len(vals),(draws,len(vals)))
                sums=np.array([sum(b) for b in vals]);ns=np.array([len(b) for b in vals])
                b_lo,b_hi=np.quantile(sums[bs].sum(axis=1)/ns[bs].sum(axis=1),[.025,.975])
                estimates.append(dict(arm=a,comparator=c,metric=m,groups=len(dif),blocking_units=len(vals),delta=z,group_ci_low=lo,group_ci_high=hi,
                                      batch_ci_low=float(b_lo),batch_ci_high=float(b_hi),bootstrap_draws=draws))
    emit(out/'paired_intervals.csv',estimates)
    audits=load(b/'votes.json')
    # Specificity sensitivity stays conditional on the unchanged majority support verdict.
    votes={(r['group'],r['line'],r['atom']):r for r in audits}
    strict={(r['arm'],r['group']):set(r['matched_core']) for r in rr}
    candidates={k:set(ids) for k,ids in strict.items()}
    import json
    for line in (b/'assertions.jsonl').read_text().splitlines():
        atom=json.loads(line)
        if atom['status']!='correct':continue
        g=atom['group'];v=votes[(g,atom['line'],atom['atom_id'])]
        nominated={x['match'] for x in v['votes'].values() if x.get('match') and x['status']=='correct'}
        if len(nominated)==1 and cat[g][next(iter(nominated))]['core']:
            candidates[atom['arm'],g].update(nominated)
    sens=[]
    for row in rr:
        a=row['arm'];g=row['group'];tp=len(candidates[a,g]);fp=row['fp'];n=row['core_gold']
        sens.append(dict(group=g,distribution=row['distribution'],arm=a,strict_tp=row['tp'],strict_f1=row['f1'],
                    reader_union_tp=tp,reader_union_f1=2*tp/(tp+fp+n) if n else None,additional_units=tp-row['tp']))
    emit(out/'canonical_match_sensitivity.csv',sens)
    reader=[]
    from scripts.v5_score import same
    for g in groups:
        items=[r for r in audits if r['group']==g];agreed=sum(same(r['votes']['qa1'])==same(r['votes']['qa2']) for r in items)
        reader.append(dict(group=g,unique_atoms=len(items),agree_status_and_match=agreed,agreement=agreed/len(items) if items else None,
                           third_read_atoms=sum('third' in r['votes'] for r in items),
                           unresolved_after_third=sum(r['status']=='ambiguous' and 'third' in r['votes'] for r in items)))
    emit(out/'claim_interreader_by_group.csv',reader)
    observed=[r['agreement'] for r in reader if r['agreement'] is not None]
    if observed:
        z,lo,hi=interval(np.random.default_rng(seed),observed,draws)
        emit(out/'claim_interreader.csv',[dict(groups=len(observed),macro_agreement=z,group_ci_low=lo,group_ci_high=hi,
            unique_atoms=len(audits),third_read_atoms=sum(r['third_read_atoms'] for r in reader),
            unresolved_after_third=sum(r['unresolved_after_third'] for r in reader),bootstrap_draws=draws)])
    aggregate=[]
    for stratum in ['all']+sorted({r['distribution'] for r in rr}):
        rs=[x for x in rr if stratum=='all' or x['distribution']==stratum]
        for arm,v in summarize(rs,arms).items():
            sums={k:v[k] for k in v if k not in ('macro','micro')}
            aggregate.append(dict(distribution=stratum,arm=arm,**sums,**{'macro_'+k:val for k,val in v['macro'].items()},**{'micro_'+k:val for k,val in v['micro'].items()}))
    emit(out/'end_to_end.csv',aggregate)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('splits',nargs='+')
    for split in p.parse_args().splits:export(split)
