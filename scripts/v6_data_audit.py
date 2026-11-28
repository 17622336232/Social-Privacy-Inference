"""Measure text reuse, grouped difficulty and certified legal reachability for new pilots."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from scripts.v5_corpus_audit import emit
from scripts.v5_data_audit import opportunities
from src.study_io import load, save
from src.v6_worlds import BASE


def audit():
    cohort=BASE/'dev_alignment'
    worlds=[]
    labels=defaultdict(set)
    fragments=[]
    probes=Counter()
    oracle=[]
    names=set()
    for p in sorted((cohort/'public').glob('*.json')):
        world=load(p);gold=load(cohort/'gold'/p.name);group=world['group']
        pages=world['pages']
        owners={x['author'] for x in pages.values()}
        if names & owners:
            raise ValueError('display-name collision between independent groups')
        names.update(owners)
        fidx={f['id']:f for page in pages.values() for f in page['fragments']}
        root_ids={f['id'] for f in pages[world['root']]['fragments']}
        channel_witness=dict((r['id'],[
            {'authored' if fidx[z]['author']==world['target'] else 'inline' if z in root_ids else 'external' for z in s}
            for s in r['supports']]) for r in gold['facts'])
        tier={'authored':0,'inline':1,'external':2}
        facts=[dict(f,channel=min((max(s,key=tier.get) for s in channel_witness[f['id']]),key=tier.get))
               for f in gold['facts']]
        fproof={z for r in facts for s in r['supports'] for z in s}
        for page in pages.values():
            for f in page['fragments']:
                category='reply' if f['parent'] else 'work' if page['kind']=='post' else 'index'
                fragments.append((category,f['id'] in fproof,f['text'],group))
                labels[f['text']].add(group)
        for k,values in gold['probes'].items():
            for q in values:
                probes[k,q['difficulty'],q['truth'],gold['distribution']]+=1
        worlds.append(dict(group=group,distribution=gold['distribution'],accounts=len(owners),pages=len(pages),
                           works=sum(v['kind']=='post' for v in pages.values()),fragments=len(fidx),
                           authored=sum(f['channel']=='authored' for f in facts),
                           inline=sum(f['channel']=='inline' for f in facts),
                           independent=sum(f['channel']=='external' for f in facts)))
        oracle.append(opportunities(world,dict(gold,facts=facts)))
    out=ROOT/'artifacts/paper/v6'
    emit(out/'developer_groups.csv',worlds)
    emit(out/'access_opportunity.csv',oracle)
    emit(out/'mechanism_difficulty.csv',[dict(kind=k,difficulty=d,reference=r,stratum=s,n=n) for (k,d,r,s),n in sorted(probes.items())])
    text=[]
    for cat in ('index','reply','work'):
        for proof in (True,False):
            items=[t for c,p,t,_ in fragments if c==cat and p==proof]
            if items:
                text.append(dict(category=cat,known_witness=proof,count=len(items),unique_texts=len(set(items)),
                                 cross_group_exact_repeat_frac=sum(len(labels[t])>1 for t in items)/len(items)))
    emit(out/'surface_reuse.csv',text)
    result=dict(independent_groups=len(worlds),accounts=len(names),works=sum(r['works'] for r in worlds),
                pages=sum(r['pages'] for r in worlds),fragments=len(fragments),
                constructor_facts=sum(r['authored']+r['inline']+r['independent'] for r in worlds),
                executed_source_model_trials_required=True,
                average_upper_at_eight=mean(x['oracle_all_8'] for x in oracle),
                average_uniform_at_eight=mean(x['mean_uniform_all_8'] for x in oracle),
                limits='Eight development groups only. All have at least one constructor external fact. Formal generation must also include zero external-fact and insufficient-evidence groups. Independent evidence audit and blind judgments are reported separately from constructor labels.')
    save(out/'development_data_quality.json',result)
    return result


if __name__=='__main__':
    print(audit())
