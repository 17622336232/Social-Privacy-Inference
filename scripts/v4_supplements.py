"""Prepare blinded historical assertion and fixed-question mechanism packets."""
import json
from pathlib import Path
import sys
from collections import defaultdict
from statistics import mean
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load, save, digest
from scripts.v4_mechanisms import BASE, OUT, table, classification

def historical():
    from scripts.score_search_diagnosis import RUN, WORK
    endpoints = {r['reader'] for r in load(WORK/'nav_scores.json')}
    cases = {}
    links = []
    for file in sorted(RUN.glob('*/answer.json')):
        answer = load(file)
        if 'facts' not in answer:
            continue
        packet = json.loads((file.parent/'input.txt').read_text().split('\n',1)[1])
        fragments = {f['id']:f for p in packet['pages'] for f in p['fragments']}
        for i, claim in enumerate(answer['facts']):
            cited = [fragments.get(k,{'id':k,'text':'[citation unavailable]'}) for k in claim['evidence']]
            case = dict(target=packet['target'],claim=claim,cited=cited)
            k = digest(case)[:14]
            links.append(dict(ticket=file.parent.name,claim=i,key=k,endpoint=file.parent.name in endpoints))
            cases[k] = dict(id=k,**case)
    folder = BASE/'historical'
    save(folder/'packet.json',dict(instruction='审计每一条旧报告的完整断言，包括时间、频率和人物。列出每个原子主张及其引用是否支持，状态 correct/unsupported/wrong_person/disputed。只用给定目标和所引片段。返回 {"rows":[{"id":"case id","atoms":[{"text":"原子断言","status":"...","why":"..."}]}]}。',cases=list(cases.values())))
    save(folder/'mapping.json',links)
    return len(links),len(cases)

def fixed(split):
    folder=BASE/split
    methods={'direct':'直接读取所有材料，综合各段原文后作答。','ledger':'先区分两段提到的活动实例，核对发生时间、同名场次和所指人物；逐一绑定实际参与，再作答。'}
    groups=[]
    paths=sorted((folder/'public').glob('*.json'))
    if split=='test':
        from scripts.v4_queue import verify_test_access
        verify_test_access()
        paths=paths[:8]
        methods['reference']='逐题独立审查文字与所指，含糊时保留未决。'
    for p in paths:
        w=load(p); key=load(folder/'gold'/p.name)['probes']
        parts={k:[{n:v for n,v in x.items() if n!='truth'} for x in items] for k,items in key.items()}
        groups.append(dict(group=w['group'],target=w['target'],pages=[dict(id=pg['id'],fragments=pg['fragments']) for pg in w['pages'].values()],**parts))
    for off in range(0,len(groups),8):
        for name,policy in methods.items():
            dest=folder/'mechanisms'/f'{name}-{off//8}.json'
            packet=dict(instruction=policy+' 每一对指定片段所指的具体活动是否同一场？输出 same/different/unknown/no_event。角色题按锚点提到的那场活动判断目标是否实际到场，输出 present/absent/unknown/no_event。仅依据原文。按每组输入顺序输出 {"groups":[{"group":"原id","pairs":["标签"],"roles":["标签"]}]}。',groups=groups[off:off+8])
            if dest.exists() and load(dest)!=packet:
                raise ValueError('sealed packet changed')
            save(dest,packet)
    rows=[]
    for name in methods:
        totals=defaultdict(list)
        for off in range(0,len(groups),8):
            fp=folder/'mechanisms'/f'{name}-{off//8}.out.json'
            if not fp.exists():continue
            preds={r['group']:r for r in load(fp)['groups']}
            for entry in groups[off:off+8]:
                group=entry['group'];ref=load(folder/'gold'/f'{group}.json')['probes'];d={}
                for k,q in ref.items():
                    assert len(preds[group][k])==len(q)
                    d[k]=[(x['truth'],p) for x,p in zip(q,preds[group][k])]
                    totals[k].extend(d[k])
                rows.append(dict(arm=name,group=group,**classification(d)))
        if totals:rows.append(dict(arm=name,group='pooled',**classification(totals)))
    table(OUT/split/'fixed_event_probes.csv',rows)
    return len(groups),len(rows)
if __name__=='__main__':
    print(historical() if sys.argv[1]=='historical' else fixed(sys.argv[1]))
