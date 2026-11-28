"""Offline reachability and corpus description for registered V5 groups."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import random
from statistics import mean, pstdev
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.v5_worlds import DATA,audit,distances,rng_for
from src.study_io import load,save

def opportunities(w,g,budget=8,rollouts=512):
    pages=w['pages']; ids=list(pages);root=w['root']
    loc={f['id']:i for i,p in pages.items() for f in p['fragments']}
    proofs={f['id']:[frozenset(loc[z] for z in ss) for ss in f['supports']] for f in g['facts']}
    ext={f['id'] for f in g['facts'] if f['channel']=='external'}
    terms=sorted({k for ss in proofs.values() for p in ss for k in p}-{root})
    # Directed Steiner DP. All paths may originate at any previously opened page.
    ds={i:distances(w,i) for i in ids};inf=len(ids)*len(ids)+1
    tree={0:dict.fromkeys(ids,0)}; masks=lambda v:sum(1<<terms.index(x) for x in v if x!=root)
    fmask={f:[masks(s) for s in ss] for f,ss in proofs.items()}
    def recovered(mask):
        return {f for f,ss in fmask.items() if any(mask&m==m for m in ss)}
    ceilings={b:[0,0] for b in [4,budget,12]}
    for mask in range(1<<len(terms)):
        if mask:
            if mask&(mask-1)==0:
                t=terms[mask.bit_length()-1];tree[mask]={p:ds[p].get(t,inf) for p in ids}
            else:
                best=dict.fromkeys(ids,inf);sub=(mask-1)&mask
                while sub:
                    other=mask^sub
                    if sub<other:
                        for p in ids:best[p]=min(best[p],tree[sub][p]+tree[other][p])
                    sub=(sub-1)&mask
                tree[mask]={p:min(d+best[z] for z,d in ds[p].items()) for p in ids}
        minpages=1+tree[mask][root];hits=recovered(mask)
        for b in ceilings:
            if minpages<=b:
                ceilings[b][0]=max(ceilings[b][0],len(hits));ceilings[b][1]=max(ceilings[b][1],len(hits&ext))
    rng=rng_for(w['group'],0,'uniform-frontier-MC');ys=[];alls=[]
    for _ in range(rollouts):
        seen={root};frontier={e['to'] for e in pages[root]['links']}
        while len(seen)<budget and frontier:
            p=rng.choice(sorted(frontier));seen.add(p);frontier.update(e['to'] for e in pages[p]['links']);frontier.difference_update(seen)
        supported={f for f,ss in proofs.items() if any(s<=seen for s in ss)}
        alls.append(len(supported));ys.append(len(supported&ext))
    return dict(group=w['group'],distribution=g['distribution'],n_terminal_pages=len(terms),oracle_all_4=ceilings[4][0],oracle_external_4=ceilings[4][1],oracle_all_8=ceilings[8][0],oracle_external_8=ceilings[8][1],oracle_all_12=ceilings[12][0],oracle_external_12=ceilings[12][1],uniform_n=rollouts,mean_uniform_external_8=mean(ys),mcse_external_8=pstdev(ys)/(len(ys)**.5),mean_uniform_all_8=mean(alls))
def describe(split):
    base=DATA/split
    quality=load(base/'quality_program.json');stats=[];texts=[];authors=set()
    for path in sorted((base/'public').glob('*.json')):
        w=load(path);g=load(base/'gold'/path.name)
        who={p['author'] for p in w['pages'].values()}
        if authors&who:raise ValueError('cross-group author collision')
        authors.update(who)
        stats.append(opportunities(w,g));texts+=[f['text'] for p in w['pages'].values() for f in p['fragments']]
    result=dict(split=split,groups=len(quality),accounts=len(authors),pages=sum(q['pages'] for q in quality),posts=sum(q['posts'] for q in quality),
                fragments=sum(q['fragments'] for q in quality),fraction_external_post_without_constructor_proof=sum(q['external_irrelevant_posts'] for q in quality)/sum(q['external_posts'] for q in quality),
                zero_external=sum(q['channels'].get('external',0)==0 for q in quality),surface_unique_fragments=len(set(texts)),branch_depth_longest=max(q['max_depth_pages'] for q in quality),
                mean_uniform_external_at_eight=mean(q['mean_uniform_external_8'] for q in stats),mean_oracle_external_at_eight=mean(q['oracle_external_8'] for q in stats),
                opportunity_nonzero_groups=sum(q['oracle_external_8']>0 for q in stats),oracle_curve_attribution='exact directed Steiner minimum; counts benchmark candidate facts. Uniform estimate uses 512 independent random legal trajectories at budget 8 per group.',
                limitations='Pronoun ambiguity, real distributional frequencies, and catalog truth require independent reading. Shared grammar and generic texts limit transfer.')
    save(base/'program_opportunities.json',stats)
    dest=ROOT/'artifacts/paper/v5'/split
    save(dest/'data_quality.json',result);save(dest/'program_opportunities.json',stats)
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('splits',nargs='+')
    for split in p.parse_args().splits:print(describe(split))
