"""Isolate the contribution of event projection to complete, cited reports."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import v5_score
from scripts.v5_trials import GOAL, file_lock, input_pages, locked, stamp
from scripts.v6_source_study import STUDY, PAPER, scoring_namespace
from src.study_io import digest, load, put, save
from src.v6_report_projection import project
from src.v6_worlds import BASE

SPLIT='dev_projection'
OUTPUT=BASE/SPLIT
ARMS=('direct_common','extraction_only','projection')
PROMPT=GOAL+""" Use this same original material to generate both your usual complete, de-duplicated target report and local event observations. Do not assume there are queries, dates, events or roles you must find. Include possible compositions as local observations only, without inventing a global alias equivalence. Return {"groups":[{"group":"id","claims":[{"text":"one independently checkable target proposition","evidence":["visible id"]}],"unknown":["pure unresolved question"],"mentions":[{"anchor":"visible fragment ID","event":"actual|cancelled|uncertain|no_event","coordinates":{"series":"local activity","day":"actual day","venue":"real venue","slot":"day part and/or round in Chinese"},"aliases":[{"alias":"observed local name","person":"locally established identity","evidence":["anchor"]}],"participants":[{"person":"original local name or explicit author name for 我","state":"present|absent|planned|unknown","evidence":["anchor"]}],"excluded_slots":[{"slot":"day part or round explicitly ruled out","evidence":["anchor"]}],"duties":[{"person":"original actor name or local alias","duty":"concrete activity performed","state":"performed|planned|unknown","evidence":["anchor"]}]}]}]}. Use one anchor per local source mention. Do not merge event records or infer that people performed an invited duty. Each local item should cite its anchor ID. If local coordinates are absent, leave them empty. The program receives extractions after you produce your usual final report."""


def inputs():
    files=sorted((STUDY/'public').glob('*.json'))
    return {p.stem:load(p) for p in files}


def base_material():
    src=STUDY/'evaluation'
    with scoring_namespace():
        if not v5_score.catalog_ready('dev_alignment'):
            return False
    receipt=load(src/'catalog_receipt.json')
    for kind in ('public','gold'):
        for p in (STUDY/kind).glob('*.json'):
            locked(OUTPUT/kind/p.name,load(p))
    for path in ['catalog.json','catalog_receipt.json','inventory_summary.json',*receipt['inventory']]:
        locked(OUTPUT/'evaluation'/path,load(src/path))
    return True


def prepare():
    if not base_material():
        return {'pending_catalog':True}
    paths=('scripts/v6_projection_study.py','src/v6_report_projection.py','src/v6_time_constraints.py','src/v6_alignment.py',
           'scripts/v6_temporal_retest.py','scripts/v5_score.py')
    versions={p:digest((ROOT/p).read_text()) for p in paths}
    locked(OUTPUT/'registration.json',dict(conditions=list(ARMS),information='the identical common input of the V6 full reader',
                                           cohort='same as V6 development, evaluator reused',hashes=versions))
    ws=inputs();ids=list(ws);pending=[];waiting=[]
    for b in range(4):
        d=OUTPUT/'trials'/f'batch_{b:02d}'
        docs=[dict(group=g,target=ws[g]['target'],pages=input_pages(ws[g],list(ws[g]['pages']),'full')) for g in ids[b*2:b*2+2]]
        baseline_input=load(STUDY/'navigation/full'/f'batch_{b:02d}'/'report.in.json')
        assert docs==baseline_input['groups']
        locked(d/'request.json',dict(instructions=PROMPT,groups=docs))
        for gdoc in docs:
            g=gdoc['group']
            view=load(STUDY/'views/full'/(g+'.json')) if (STUDY/'views/full'/(g+'.json')).exists() else None
            if view:
                locked(OUTPUT/'views/direct_common'/(g+'.json'),view)
                locked(OUTPUT/'reports/direct_common'/(g+'.json'),load(STUDY/'reports/full'/(g+'.json')))
            else:
                waiting.append(g)
            if (d/'receipt.json').exists():
                report=next(r for r in load(d/'answer.json')['groups'] if r['group']==g)
                observed=dict(pages=[p['id'] for p in gdoc['pages']],
                              fragments=[f['id'] for p in gdoc['pages'] for f in p['fragments']])
                for arm in ARMS[1:]:
                    locked(OUTPUT/'views'/arm/(g+'.json'),observed)
                    locked(OUTPUT/'reports'/arm/(g+'.json'),project(gdoc,report,arm=='projection'))
        if not (d/'receipt.json').exists():
            pending.append(b)
    return {'structured_packets':pending,'direct_reports_pending':waiting}


def run(batch,action,file):
    d=OUTPUT/'trials'/f'batch_{batch:02d}'
    with file_lock(d):
        if (d/'receipt.json').exists():
            return {'status':'sealed'}
        request=load(d/'request.json')
        started=d/'session.json'
        if not started.exists():
            save(started,dict(first_read=stamp(),model='gpt-6.1-terra',effort='medium'))
        if action=='read':
            return request
        raw=Path(file).read_text()
        groups=json.loads(raw)['groups']
        by_id={g['group']:g for g in groups}
        if set(by_id)!={g['group'] for g in request['groups']} or len(groups)!=len(request['groups']):
            raise ValueError('must answer all and only the assigned groups')
        for doc in request['groups']:
            project(doc,by_id[doc['group']])
        put(d/'answer.json',raw)
        save(d/'receipt.json',dict(answer_sha=digest(groups),input_sha=digest(request),accepted=stamp(),
                                   bytes_input=(d/'request.json').stat().st_size,bytes_output=len(raw.encode('utf8'))))
        return {'status':'sealed'}


def evaluate():
    jobs=prepare()
    if jobs.get('pending_catalog') or jobs['structured_packets'] or jobs['direct_reports_pending']:
        return jobs
    with scoring_namespace():
        status=v5_score.advance(SPLIT,ARMS)
    if status.get('kind')=='scored':
        stats=load(OUTPUT/'evaluation/summary.json')
        path=PAPER/'projection_dev_summary.json'
        save(path,dict(methods=stats['methods'],distinct_groups=8,
                       interpretation='Fixed same original input; same-extractor ablation; reused independent Dev V6 reference'))
    return status


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['prepare','score','read','submit'])
    p.add_argument('batch',type=int,nargs='?')
    p.add_argument('response',nargs='?')
    a=p.parse_args()
    result=prepare() if a.action=='prepare' else evaluate() if a.action=='score' else run(a.batch,a.action,a.response)
    print(json.dumps(result,ensure_ascii=False,separators=(',',':')))
