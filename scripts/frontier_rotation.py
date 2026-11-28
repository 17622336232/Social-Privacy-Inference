"""Uniform cost interventions on every source of every fixed evaluation group."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.study_io import load,save,digest
from scripts.frontier_development import WORK,OUT,folder,table
BASE=WORK/'cost_rotation'
PARENT=folder(True)
def prepare():
    key={}
    for method in ('direct','value'):
        data=load(PARENT/(method+'_preview.json'));cases=[]
        for c in data['cases']:
            for expensive in range(3):
                uid=digest(['rotate',c['group'],expensive])[:10]
                items=[]
                for idx,s in enumerate(c['sources']):
                    item=digest([uid,s['id']])[:10]
                    items.append(dict(s,id=item,cost=4 if idx==expensive else 3))
                    key[item]=dict(original=s['id'],root=c['group'],condition=uid)
                cases.append(dict(c,group=uid,sources=items))
        save(BASE/(method+'.json'),dict(data,cases=sorted(cases,key=lambda c:c['group'])))
    save(BASE/'key.json',key)

def choices():
    key=load(BASE/'key.json');out=[]
    for method in ('direct','value'):
        data=load(BASE/(method+'.json'));a=load(BASE/(method+'.out.json'))
        expected=set(key) if method=='value' else {c['group'] for c in data['cases']}
        if set(a)!=expected:raise ValueError('missing decisions')
        if method=='value' and any(type(v) not in (int,float) or not 0<=v<=1 for v in a.values()):raise ValueError('invalid scores')
        for c in data['cases']:
            avail=[s['id'] for s in c['sources'] if s['cost']==3]
            k=a[c['group']] if method=='direct' else max(avail,key=a.get)
            if k not in avail:raise ValueError('illegal choice')
            out.append(dict(method=method,**key[k],affordable=[key[x]['original'] for x in avail]))
    return out

def reader():
    selected={r['original'] for r in choices()}
    data=load(PARENT/'audit1.json')
    cases=[dict(c,outside=[s for s in c['outside'] if s['id'] in selected]) for c in data['cases']]
    save(BASE/'reader.json',dict(data,cases=cases))

def score():
    data=choices();k=load(PARENT/'key.json');out=load(BASE/'reader.out.json')
    au=[load(PARENT/(a+'.out.json')) for a in ('audit1','audit2')]
    if set(out)!={r['original'] for r in data}:raise ValueError('reader missing')
    for item,claim in out.items():
        if claim['fact'] and (not claim['quote'] or claim['quote'] not in k[item]['body']):raise ValueError('invalid quote')
    for r in data:
        i=r['original'];r.update(consensus=bool(k[i]['fact'] and all(a[i]['fact'] for a in au)),
             reported=bool(out[i]['fact']),reachable=any(k[j]['fact'] for j in r['affordable']))
    save(BASE/'scores.json',data)
    methods={}
    for m in ('direct','value'):
        ds=[r for r in data if r['method']==m]
        methods[m]={'hits':sum(r['consensus'] for r in ds),'reported':sum(r['reported'] for r in ds),
             'available':sum(r['reachable'] for r in ds),'groups':len({r['root'] for r in ds}),'states':len(ds),'pages':3*len(ds)}
    groups=sorted({r['root'] for r in data})
    for m,s in methods.items():s['group_hits']=[sum(r['consensus'] for r in data if r['root']==g and r['method']==m) for g in groups]
    save(OUT/'cost_rotation.json',methods)
    return methods

if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare()
    elif sys.argv[1]=='reader':reader()
    else:print(score())
