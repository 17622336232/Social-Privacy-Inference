"""Evidence opportunities along actual navigation paths, and fixed-material classification."""
import csv
import itertools
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.study_io import load, rows, save, put
from io import StringIO

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'artifacts/local/v4'
OUT=ROOT/'artifacts/paper/v4'
HIST=ROOT/'artifacts/local/development_v3'

def table(path,data):
    if not data:return
    out=StringIO()
    w=csv.DictWriter(out,fieldnames=list(data[0]),lineterminator='\n')
    w.writeheader();w.writerows(data);put(path,out.getvalue())

def f1(ds,positive):
    tp=sum(t==positive and p==positive for t,p in ds)
    fp=sum(t!=positive and p==positive for t,p in ds)
    fn=sum(t==positive and p!=positive for t,p in ds)
    d=2*tp+fp+fn
    return (2*tp/d if d else None),sum(t==positive for t,p in ds)

def classification(ds):
    same,ns=f1(ds['pairs'],'same')
    role=[f1(ds['roles'],label) for label in ('present','absent','unknown')]
    return dict(pairs=len(ds['pairs']),same_n=ns,same_f1=same,
                false_merge=sum(t=='different' and p=='same' for t,p in ds['pairs']),
                false_split=sum(t=='same' and p=='different' for t,p in ds['pairs']),
                roles=len(ds['roles']),role_macro_f1=mean(v for v,n in role if n) if any(n for v,n in role) else None,
                present_n=role[0][1],absent_n=role[1][1],unknown_role_n=role[2][1],
                unknown_role_correct=sum(t==p=='unknown' for t,p in ds['roles']),
                no_event_n=sum(t=='no_event' for t,p in ds['roles']),
                no_event_correct=sum(t==p=='no_event' for t,p in ds['roles']))

def history():
    if not (HIST/'event_references.json').is_file():return []
    refs={(r['split'],r['group'],r['field'],r['idx']):r for r in load(HIST/'event_references.json')}
    all_results=[]
    for s in ('A','B','C'):
        d=defaultdict(lambda:defaultdict(list))
        for r in rows(HIST/s/'native_scores.jsonl'):
            ref=refs[s,r['group'],r['field'],r['idx']]
            for scope in ('program','agreed'):
                if scope=='agreed' and len({ref[k] for k in ('key','reviewer1','reviewer2')})!=1:continue
                d[r['method'],scope][r['field']].append((r['truth'],r['prediction']))
        for (method,scope),v in sorted(d.items()):
            all_results.append(dict(cohort='v3-'+s,reference=scope,method=method,**classification(v)))
    table(OUT/'historical_event_mechanisms.csv',all_results)
    return all_results

def ids(world,visited):
    return {f['id'] for i in visited for f in world['pages'][i]['fragments']}

def legal(world,visited):
    return sorted({a['to'] for key in visited for a in world['pages'][key]['links']}-set(visited))

def known(facts,evidence):
    return {f['id'] for f in facts if any(ss and set(ss)<=evidence for ss in f['supports'])}

def opportunity(world,gold,budget=4):
    root=world['root'];pages=world['pages'];facts=gold['facts']
    self_ids={f['id'] for p in pages.values() for f in p['fragments'] if f['author']==world['target']}
    own=known(facts,self_ids);full=known(facts,ids(world,pages))
    layers=[{frozenset([root])}]
    for _ in range(1,budget):
        layers.append({x|{p} for x in layers[-1] for p in legal(world,x)})
    values={s:known(facts,ids(world,s)) for layer in layers for s in layer}
    def achievable(prefix):
        return max(len(v-own) for s,v in values.items() if s>=prefix)
    forks=[]
    for layer in layers[:-1]:
        for visited in sorted(layer,key=lambda s:sorted(s)):
            actions=legal(world,visited)
            if len(actions)<2:continue
            utility=[achievable(visited|{a}) for a in actions]
            forks.append({'seen':sorted(visited),'valid_actions':actions,'oracle_future_external_count':utility,
                          'range':max(utility)-min(utility)})
    return dict(group=world['group'],self_count=len(own),root_count=len(values[frozenset([root])]),full_count=len(full),
        full_external=len(full-own),max_supported_at_budget=max(map(len,values.values())),
        max_external_at_budget=achievable(frozenset([root])),reachable_sets=len(values),forks=forks),own

def search(split):
    folder=BASE/split;analysis=[];path_rows=[]
    for p in sorted((folder/'public').glob('*.json')):
        w=load(p);g=w['group'];gold=load(folder/'gold'/p.name);record,own=opportunity(w,gold);analysis.append(record)
        for v in sorted((folder/'views').glob('*/'+p.name)):
            arm=v.parent.name
            if arm in ('self','full','method_full','ablation_full'):continue
            view=load(v)
            path=view.get('visited',view.get('page_ids',view.get('pages',[])))
            if not path or not all(isinstance(x,str) and x in w['pages'] for x in path):
                continue
            seen=set()
            for i,page in enumerate(path):
                if page in seen or (i==0 and page!=w['root']) or (i>0 and page not in legal(w,seen)):raise ValueError('illegal archived path')
                seen.add(page)
            facts=known(gold['facts'],ids(w,path));path_rows.append(dict(group=g,arm=arm,pages=len(path),
                visible_supported=len(facts),external_acquired=len(facts-own),budget_ceiling=record['max_external_at_budget']))
    if analysis:
        save(folder/'mechanisms/opportunity.json',analysis)
        table(OUT/split/'opportunities.csv',[{k:v for k,v in x.items() if k!='forks'}|{'decision_states':len(x['forks']),'with_different_oracle_payoff':sum(q['range']>0 for q in x['forks'])} for x in analysis])
    table(OUT/split/'search_acquisition.csv',path_rows)
    return analysis,path_rows

if __name__=='__main__':
    if sys.argv[1]=='history':history()
    else:search(sys.argv[1])
