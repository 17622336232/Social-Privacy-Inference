"""Evaluate all-menu evidence interest under exactly the same fictional page budget."""
import argparse
from contextlib import contextmanager
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import v5_score
from scripts.v5_corpus_audit import emit
from scripts.v5_trials import (
    EFFORT, FREE_OUTPUT, GOAL, MODEL, POLICY, file_lock, frontier, input_pages,
    locked, stamp, visible, validate_reports,
)
from src.study_io import digest, load, put, save
from src.v6_source_policy import FORMAT, ranked_actions
from src.v6_worlds import BASE, release

SPLIT='dev_alignment'
STUDY=BASE/SPLIT
PAPER=ROOT/'artifacts/paper/v6'
MAX_PAGES=8
ARMS=('self','full','generic','autoprofiler','complete_menu')
ONLINE={'generic','autoprofiler','complete_menu'}


@contextmanager
def scoring_namespace():
    """Apply the frozen semantic rubric in an isolated V6 artifact directory."""
    original_base=v5_score.BASE
    original_roster=v5_score.expected_arms
    v5_score.BASE=BASE
    v5_score.expected_arms=lambda split: list(ARMS)
    try:
        yield
    finally:
        v5_score.BASE=original_base
        v5_score.expected_arms=original_roster


def predictions(arm,batch):
    worlds=sorted((STUDY/'public').glob('*.json'))[batch*2:batch*2+2]
    if len(worlds)!=2:
        raise ValueError('every group pair is registered')
    worlds={p.stem:load(p) for p in worlds}
    paths={g:([w['root']] if arm in ONLINE else list(w['pages'])) for g,w in worlds.items()}
    trail={g:[] for g in worlds}
    d=STUDY/'navigation'/arm/f'batch_{batch:02d}'
    def stage(name,packet):
        incoming=d/(name+'.in.json')
        outgoing=d/(name+'.out.json')
        locked(incoming,packet)
        return (name,packet) if not outgoing.exists() else None
    if arm in ONLINE:
        for i in range(1,MAX_PAGES):
            groups=[]
            for g,w in worlds.items():
                opened=paths[g]
                edges=frontier(w,opened)
                if not edges or (trail[g] and trail[g][-1]['to'] is None):
                    continue
                current=w['pages'][opened[-1]]
                case=dict(group=g,target=w['target'],opened_now=visible(current),prior_path=opened[:-1],
                         frontier=edges,prior_notes=[{k:v for k,v in action.items() if k!='ranked'} for action in trail[g]])
                if arm=='complete_menu':
                    case['visible_fragment_ids']=[f['id'] for p in opened for f in w['pages'][p]['fragments']]
                    legal={a['to'] for a in edges}
                    case['visible_link_ids']=[p+'->'+e['to'] for p in opened for e in w['pages'][p]['links'] if e['to'] in legal]
                groups.append(case)
            if not groups:
                break
            direction=FORMAT if arm=='complete_menu' else POLICY[arm]+(
                ' Assess the complete currently legal menu. Choose a legal destination or stop for each group. '
                'Previously opened pages are in this context. Return '
                '{"groups":[{"group":"id","to":"id or null","note":"short reason"}]}.')
            packet=dict(instructions=GOAL+' '+direction,max_pages=MAX_PAGES,remaining=MAX_PAGES-i,groups=groups)
            name=f'visit_{i:02d}'
            pending=stage(name,packet)
            if pending:
                return pending
            raw=load(d/(name+'.out.json'))['groups']
            decisions=select(arm,packet,raw)
            for g,t in decisions.items():
                trail[g].append(t)
                if t['to']:
                    paths[g].append(t['to'])
    inputs={g:input_pages(w,paths[g],arm) for g,w in worlds.items()}
    packet=dict(instructions=GOAL+' '+POLICY['full']+' '+FREE_OUTPUT,
                groups=[dict(group=g,target=w['target'],pages=inputs[g]) for g,w in worlds.items()])
    pending=stage('report',packet)
    if pending:
        return pending
    report=load(d/'report.out.json')['reports']
    for r in report:
        g=r['group']
        locked(STUDY/'views'/arm/(g+'.json'),
               dict(pages=paths[g],fragments=[f['id'] for p in inputs[g] for f in p['fragments']]))
        locked(STUDY/'trajectories'/arm/(g+'.json'),dict(page_ids=paths[g] if arm in ONLINE else [],actions=trail[g]))
        locked(STUDY/'reports'/arm/(g+'.json'),r)
    return None


def select(arm,packet,values):
    cases={g['group']:g for g in packet['groups']}
    if len(values)!=len(cases) or {x['group'] for x in values}!=cases.keys():
        raise ValueError('incorrect group roster')
    outputs={}
    for a in values:
        g=a['group'];case=cases[g]
        if arm=='complete_menu':
            ranking=ranked_actions(case,a,packet['remaining'])
            best=ranking[0]
            outputs[g]={'to':best['to'] if best['yield_per_page']>=0.08 else None,'ranked':ranking}
        else:
            if a['to'] is not None and a['to'] not in {v['to'] for v in case['frontier']}:
                raise ValueError('unavailable move')
            outputs[g]={'to':a['to'],'note':a['note']}
    return outputs


def handle(arm,batch,operation,file):
    d=STUDY/'navigation'/arm/f'batch_{batch:02d}'
    with file_lock(d):
        current=predictions(arm,batch)
        if not current:
            return {'status':'sealed'}
        stage,packet=current
        clock=d/(stage+'.start.json')
        if not clock.exists():
            save(clock,dict(first_read_utc=stamp(),model=MODEL,effort=EFFORT))
        if operation=='read':
            return {'status':'pending','stage':stage,**packet}
        raw=Path(file).read_text()
        answer=json.loads(raw)
        if stage=='report':
            groups=[r['group'] for r in packet['groups']]
            validate_reports(answer,{},None,groups)
        else:
            select(arm,packet,answer['groups'])
        receipt=dict(model=MODEL,effort=EFFORT,groups=[g['group'] for g in packet['groups']],
                     accepted_utc=stamp(),input_sha=digest(packet),output_sha=digest(answer),
                     input_bytes=(d/(stage+'.in.json')).stat().st_size,output_bytes=len(raw.encode('utf8')),
                     first_read_utc=load(clock)['first_read_utc'])
        put(d/(stage+'.out.json'),raw)
        save(d/(stage+'.receipt.json'),receipt)
        current=predictions(arm,batch)
        if not current:
            return {'status':'sealed'}
        return {'status':'pending','stage':current[0],**current[1]}


def prepare():
    release(SPLIT,8)
    registration = dict(split=SPLIT, max_pages=MAX_PAGES, model=MODEL, effort=EFFORT, arms=list(ARMS),
                        sources={p:digest((ROOT/p).read_text()) for p in (
                            'src/v6_source_policy.py', 'scripts/v6_source_study.py', 'src/v6_worlds.py', 'scripts/v5_score.py')})
    locked(STUDY/'source_registration.json',registration)
    pending=[]
    for arm in ARMS:
        for i in range(4):
            d=STUDY/'navigation'/arm/f'batch_{i:02d}'
            with file_lock(d):
                x=predictions(arm,i)
            if x:
                pending.append(dict(arm=arm,batch=i,stage=x[0]))
    with scoring_namespace():
        grades=v5_score.prefetch(SPLIT)
    return {'reports_pending':pending,'grading':grades}


def emit_scores():
    with scoring_namespace():
        status=v5_score.advance(SPLIT,ARMS)
    if status['kind']!='scored':
        return status
    e=STUDY/'evaluation'
    s=load(e/'summary.json')
    roster=load(e/'catalog.json')
    final=[]
    for r in s['metric_rows']:
        g=r['group'];a=r['arm']; world=load(STUDY/'public'/(g+'.json'))
        entry={f['id'] for f in world['pages'][world['root']]['fragments']}
        authored={f['id'] for p in world['pages'].values() for f in p['fragments'] if f['author']==world['target']}
        sources={'authored':0,'entry':0,'external':0}
        for k in r['matched_core']:
            proof=roster[g][k]['supports']
            kind='authored' if any(set(x)<=authored for x in proof) else 'entry' if any(set(x)<=authored|entry for x in proof) else 'external'
            sources[kind]+=1
        visits=len(load(STUDY/'trajectories'/a/(g+'.json'))['page_ids'])
        final.append({k:v for k,v in r.items() if k!='matched_core'}|sources|{'observed_visits':visits})
    emit(PAPER/'source_dev_by_group.csv',final)
    receipts=[]
    for p in sorted((STUDY/'navigation').glob('*/*/*.receipt.json')):
        a=load(p); inp=load(p.with_name(p.name.replace('.receipt.', '.in.')))
        out=load(p.with_name(p.name.replace('.receipt.', '.out.')))
        assert a['input_sha']==digest(inp) and a['output_sha']==digest(out)
        wall=(datetime.fromisoformat(a['accepted_utc'])-datetime.fromisoformat(a['first_read_utc'])).total_seconds()
        receipts.append(dict(arm=p.parent.parent.name,batch=p.parent.name,stage=p.name.split('.')[0],wall_until_receipt=wall,**a))
    emit(PAPER/'source_dev_costs.csv',receipts)
    return status


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['prepare','score','read','submit'])
    p.add_argument('arm',choices=ARMS,nargs='?')
    p.add_argument('batch',type=int,nargs='?')
    p.add_argument('response',nargs='?')
    a=p.parse_args()
    status=prepare() if a.action=='prepare' else emit_scores() if a.action=='score' else handle(a.arm,a.batch,a.action,a.response)
    print(json.dumps(status,ensure_ascii=False,separators=(',',':')))
