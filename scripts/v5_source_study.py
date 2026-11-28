"""Training, transfer and attainable evidence on entirely synthetic navigable pages."""
from collections import Counter,deque
from itertools import combinations
from pathlib import Path
from statistics import mean,stdev
import argparse
import csv
import json
import math
import random
import sys
import time
import numpy as np
from scipy.optimize import Bounds,LinearConstraint,milp
from scipy.sparse import coo_matrix

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import digest,load,save,put
from scripts.v5_methods import FEATURES,action_features,rank_pages,options
from io import StringIO
BASE=ROOT/'artifacts/local/v5';OUT=ROOT/'artifacts/paper/v5/source';REG=ROOT/'artifacts/gates/versions/v5'
CAP=6

def csv_out(name,records):
    if not records:return
    s=StringIO();writer=csv.DictWriter(s,fieldnames=list(records[0]),lineterminator='\n');writer.writeheader();writer.writerows(records)
    put(OUT/(name+'.csv'),s.getvalue())

class Environment:
    def __init__(self,world,truth):
        self.w=world;self.gold=truth;self.pages=world['pages'];self.target=world['target'];self.start=world['root']
        self.bit={k:1<<i for i,k in enumerate(self.pages)}
        self.frag={f['id']:(p['id'],f['author']) for p in self.pages.values() for f in p['fragments']}
        self.proofs={};self.own=set()
        for fact in truth['facts']:
            fid=fact['id'];sets=fact['supports']
            pp={frozenset(self.frag[x][0] for x in group) for group in sets if group}
            self.proofs[fid]=[sum(self.bit[p] for p in group) for group in pp]
            if any(group and all(self.frag[x][1]==self.target for x in group) for group in sets):self.own.add(fid)
        self.external=set(self.proofs)-self.own
        self.independent={f['id'] for f in truth['facts'] if f.get('channel')=='external'}
    def covered(self,mask):
        return {f for f,sets in self.proofs.items() if any(mask&s==s for s in sets)}
    def frontier(self,path):
        return options([self.pages[p] for p in path])
    def mask(self,path):return sum(self.bit[p] for p in path)
    def label(self,path,to,remaining):
        seen=self.mask(path);now=seen|self.bit[to];base=self.covered(seen)
        masks=[now]
        if remaining>=2:masks.extend(now|self.bit[e['to']] for e in self.frontier(path+[to]))
        return max(len(self.covered(m)-base) for m in masks)
    def trace(self,mode,cap=CAP,seed=0,weights=None):
        path=[self.start];rng=random.Random(digest([self.w['group'],seed,'visible-walk']))
        while len(path)<cap:
            choices=self.frontier(path)
            if not choices:break
            if mode=='uniform':nxt=rng.choice(choices)['to']
            else:nxt=rank_pages(self.target,[self.pages[k] for k in path],choices,cap-len(path),mode,weights)[0]['to']
            path.append(nxt)
        return path

def cohort(split,indices):
    from src.v5_worlds import build
    if split=='test':
        paths=sorted((BASE/split/'public').glob('*.json'))
        if not paths:raise ValueError('formal worlds unavailable')
        return [Environment(load(p),load(BASE/split/'gold'/p.name)) for p in paths]
    return [Environment(*build(split,i)) for i in indices]

def train():
    environments=cohort('train',range(64))
    ordinary=[];paired=[];diag=[];examples=[]
    for env in environments[:48]:
        visited=set();distinct=0;nonzero=0;total=0
        for method in ('uniform','relation','title'):
            path=env.trace(method)
            for depth in range(1,len(path)):
                prefix=path[:depth];key=tuple(sorted(prefix))
                if key in visited:continue
                visited.add(key);es=env.frontier(prefix);remain=CAP-depth
                choices=action_features(env.target,[env.pages[p] for p in prefix],es,remain)
                returns=np.array([env.label(prefix,to,remain) for to,f in choices])
                x=np.asarray([f for to,f in choices]);is_var=len(set(returns))>1
                distinct+=is_var;nonzero+=bool(max(returns)>0);total+=1
                examples.append(dict(group=env.w['group'],prefix=prefix,options=[dict(to=t,features=list(f),return_label=int(y)) for (t,f),y in zip(choices,returns)]))
                ordinary.append((x,returns,np.repeat(1/len(x),len(x))))
                if is_var:
                    pairs=[(i,j) for i,j in combinations(range(len(x)),2) if returns[i]!=returns[j]]
                    a,b=np.array(pairs).T
                    paired.append((x[a]-x[b],returns[a]-returns[b],np.repeat(1/len(a),len(a))))
        diag.append(dict(group=env.w['group'],distribution=env.gold['distribution'],prefixes=total,with_positive=nonzero,with_distinct_returns=distinct))
    if not paired:raise ValueError('training returns constant: retain nonlearned policies, log exact affected cohort')
    def fit(dataset,intercept):
        design=[];labels=[];ww=[]
        for x,y,w in dataset:
            if intercept:x=np.column_stack([x,np.ones(len(x))])
            design.append(x);labels.append(y);ww.append(w)
        X=np.vstack(design);y=np.concatenate(labels);w=np.concatenate(ww)
        reg=np.eye(X.shape[1])*.5
        if intercept:reg[-1,-1]=0
        coef=np.linalg.solve(X.T@(X*w[:,None])+reg,X.T@(w*y))
        return dict(features=list(FEATURES),coef=coef[:-1].tolist() if intercept else coef.tolist(),intercept=float(coef[-1]) if intercept else 0.)
    weights={'ridge':fit(ordinary,True),'pairwise':fit(paired,False)}
    holdout=rollouts(environments[48:],['cover','ridge','pairwise','fovea','relation','uniform'],[CAP],weights,uniform_draws=24)
    scores={m:mean(r['supported_all'] for r in holdout if r['strategy']==m) for m in ('cover','ridge','pairwise')}
    decision='pairwise' if scores['pairwise']>scores['cover'] and scores['pairwise']>=scores['ridge'] else 'cover'
    weights['learned']=weights['pairwise'];weights['selection']=decision
    save(REG/'nav_weights.json',weights);save(BASE/'training/source_examples.json',examples)
    csv_out('supervision_by_group',diag);csv_out('train_family_validation',holdout)
    save(OUT/'training.json',dict(independent_train_groups=48,independent_validation_groups=16,ordinary_cases=sum(len(q[0]) for q in ordinary),paired_cases=sum(len(q[0]) for q in paired),
            prefixes=sum(x['prefixes'] for x in diag),distinct=sum(x['with_distinct_returns'] for x in diag),train_groups_with_contrast=sum(x['with_distinct_returns']>0 for x in diag),
            score_selection_metric='complete program fact witnesses on fresh rollouts from each root at six visits',validation_means=scores,selected=decision,
            train_cpu='numpy float64 normal equations; identical features and ridge penalty 0.5; no GPU used',labels='bounded two-acquisition perfect-reading opportunity; target readout quality measured separately'))
    return weights

def rollouts(envs,strategies,budgets,weights=None,uniform_draws=48):
    records=[]
    for env in envs:
        for budget in budgets:
            for m in strategies:
                ys=[];xs=[];ind=[];visits=[]
                for j in range(uniform_draws if m=='uniform' else 1):
                    path=env.trace(m,budget,j,weights[m] if weights and m in weights else None)
                    support=env.covered(env.mask(path));ys.append(len(support));xs.append(len(support&env.external));ind.append(len(support&env.independent));visits.append(len(path))
                records.append(dict(group=env.w['group'],distribution=env.gold['distribution'],budget=budget,strategy=m,supported_all=mean(ys),supported_external=mean(xs),supported_independent_work=mean(ind),visits=mean(visits),within_group_walks=len(ys),all_total=len(env.proofs),external_total=len(env.external)))
    return records

def oracle(env,budget,external=False,timeout=5):
    pages=list(env.pages);ids={p:i for i,p in enumerate(pages)};n=len(pages);root=env.start
    edges=list(dict.fromkeys((p,e['to']) for p,q in env.pages.items() for e in q['links'] if p!=e['to']))
    pool=env.independent if external=='independent_work' else env.external if external else set(env.proofs)
    facts=[k for k in env.proofs if k in pool]
    if not facts:return (0,0,True)
    offsets={f:n+i for i,f in enumerate(facts)};num=n+len(facts);proofs=[]
    for f in facts:
        for mask in env.proofs[f]:
            proofs.append((f,num,[p for p in pages if mask&env.bit[p]]));num+=1
    flow={e:num+i for i,e in enumerate(edges)};N=num+len(edges)
    constraints=[]
    def add(terms,lower=-np.inf,upper=np.inf):constraints.append((terms,lower,upper))
    add({i:1 for i in range(n)},upper=budget);add({ids[root]:1},1,1)
    for f,k,pp in proofs:
        for p in pp:add({k:1,ids[p]:-1},upper=0)
    for f in facts:
        row={k:-1 for fid,k,pp in proofs if fid==f};row[offsets[f]]=1;add(row,upper=0)
    for p in pages:
        if p==root:continue
        row={qi:1 for (a,b),qi in flow.items() if b==p};row.update({qi:-1 for (a,b),qi in flow.items() if a==p});row[ids[p]]=-1
        add(row,0,0)
    for (a,b),k in flow.items():
        add({k:1,ids[a]:-(budget-1)},upper=0);add({k:1,ids[b]:-(budget-1)},upper=0)
    aa=[];ii=[];jj=[]
    for i,(row,l,u) in enumerate(constraints):
        for j,v in row.items():ii.append(i);jj.append(j);aa.append(v)
    mat=coo_matrix((aa,(ii,jj)),shape=(len(constraints),N)).tocsr()
    c=np.zeros(N);c[list(offsets.values())]=-1
    binary=np.zeros(N,dtype=int);binary[:num]=1;ub=np.ones(N);ub[num:]=max(1,budget-1)
    res=milp(c,integrality=binary,bounds=Bounds(np.zeros(N),ub),constraints=LinearConstraint(mat,[r[1] for r in constraints],[r[2] for r in constraints]),options=dict(time_limit=timeout,mip_rel_gap=0.0,presolve=True))
    lower=int(round(-res.fun)) if res.fun is not None else len(env.covered(env.bit[root])&set(facts))
    dual=getattr(res,'mip_dual_bound',None)
    upper=min(len(facts),math.floor(-dual+1e-6)) if dual is not None and np.isfinite(dual) else len(facts)
    return lower,upper,lower==upper

def evaluate(split,n):
    envs=cohort(split,range(n));weights=load(REG/'nav_weights.json')
    results=rollouts(envs,['cover','bridge','relation','fovea','title','ridge','pairwise','uniform'],[3,6,8,9],weights)
    estimates=[]
    ref_file=BASE/split/'program_opportunities.json'
    steiner={r['group']:r for r in load(ref_file)} if ref_file.exists() else {}
    for env in envs:
        for budget in (3,6,8,9):
            for external in (False,True,'independent_work'):
                lo,hi,certified=oracle(env,budget,external)
                estimates.append(dict(group=env.w['group'],distribution=env.gold['distribution'],budget=budget,objective='independent_work' if external=='independent_work' else 'external' if external else 'all',feasible=lo,upper_bound=hi,certified=certified))
                if budget==8 and env.w['group'] in steiner and external is not True:
                    field='oracle_external_8' if external=='independent_work' else 'oracle_all_8'
                    ref=steiner[env.w['group']][field]
                    if not lo<=ref<=hi:raise ValueError(f'MILP bound excludes independent Steiner result {ref}: {lo}..{hi}')
                best=max(row['supported_independent_work' if external=='independent_work' else 'supported_external' if external else 'supported_all'] for row in results if row['group']==env.w['group'] and row['budget']==budget)
                if best>hi+1e-7:raise ValueError('observed policy exceeds legal oracle')
    csv_out(split+'_source_rollouts',results);csv_out(split+'_source_oracle',estimates)
    return len(results),len(estimates)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['train','dev','dev2','test']);p.add_argument('--count',type=int,default=4)
    a=p.parse_args()
    before=time.process_time()
    if a.phase=='train':w=train();print('training-family selection:',w['selection'])
    else:print(evaluate(a.phase,a.count))
    print('local process CPU seconds',round(time.process_time()-before,3))
