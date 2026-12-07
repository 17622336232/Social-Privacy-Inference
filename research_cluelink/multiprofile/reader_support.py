#!/usr/bin/env python3
"""Offline reader copies and provenance bookkeeping; never dispatches a model.

`dispatch` records the actual identity returned by the collaboration service.
It is supplied by the operator after that call, never synthesized as a result.
`collect` binds an existing actual output and complete-reading self-report.
"""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil

HERE=Path(__file__).resolve().parent
def load_module(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
pipeline=load_module('mp_pipeline_reader_support',HERE/'pipeline.py')
view=load_module('mp_lossless_view',HERE.parent/'behavioral_relational/reader_view.py')
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')

def prepare(run,stage,destination):
    run,destination=Path(run).resolve(),Path(destination).resolve()
    if destination.exists() and any(destination.iterdir()):raise ValueError('Reader destination not empty')
    jobpath=pipeline.job_path(run,stage);job=read(jobpath)
    destination.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(jobpath,destination/'job.json')
    parts=view.build_view(job,5500);pages=[]
    for i,part in enumerate(parts,1):
        p=destination/f'part_{i:03d}.json';p.write_text(view.encode(part)+'\n',encoding='utf-8')
        pages.append({'path':p.name,'sha256':sha(p),'characters':len(p.read_text()),'section':part['section'],
                      'rows':len(part.get('rows',[]))})
    manifest={'job_sha256':sha(jobpath),'stage':stage,'roundtrip_equal':True,'representation_only':True,
              'original_ids_and_order_preserved':True,'accounts':sum(len(c['actors']) for c in job['public_material']),
              'records':sum(len(c['records']) for c in job['public_material']),'questions':len(job['questions']),'parts':pages}
    write(destination/'manifest.json',manifest)
    return {'reader_directory':str(destination),'stage':stage,'parts':len(pages),'records':manifest['records'],
            'questions':manifest['questions'],'job_sha256':manifest['job_sha256']}

def dispatch(run,stage,destination,agent_id):
    run,destination=Path(run).resolve(),Path(destination).resolve();m=read(destination/'manifest.json')
    if sha(pipeline.job_path(run,stage))!=m['job_sha256']:raise ValueError('Reader job mismatch')
    obj={'agent_id':agent_id,'actual_spawn_return':{'task_name':agent_id},'configured_model':'gpt-6.1-terra',
         'reasoning_effort':'low','fresh_context':True,'fork_turns':'none','stage':stage,'job_sha256':m['job_sha256'],
         'isolated_reader_folder':str(destination),'view_manifest_sha256':sha(destination/'manifest.json'),
         'expected_pages':len(m['parts']),'accounts':m['accounts'],'records':m['records'],'questions':m['questions'],
         'recorded_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
         'provenance_limit':'Operator records actual dispatch configuration; not a cryptographic provider attestation.'}
    write(run/'dispatches'/f'{stage}.json',obj);return obj

def collect(run,stage):
    run=Path(run).resolve();d=read(run/'dispatches'/f'{stage}.json');folder=Path(d['isolated_reader_folder'])
    m=read(folder/'manifest.json');output=folder/'output.json';coverage=read(folder/'read_receipt.json')
    if sha(folder/'manifest.json')!=d['view_manifest_sha256']:raise ValueError('Manifest changed')
    if sha(folder/'job.json')!=d['job_sha256']:raise ValueError('Reader input changed')
    for p in m['parts']:
        if sha(folder/p['path'])!=p['sha256']:raise ValueError('Reader page changed')
    expected=[p['path'] for p in m['parts']]
    if coverage.get('pages_read')!=expected:raise ValueError('Incomplete or unordered page coverage')
    if coverage.get('input_task_sha256')!=m['job_sha256']:raise ValueError('Coverage input mismatch')
    if coverage.get('output_sha256')!=sha(output):raise ValueError('Coverage output mismatch')
    if coverage.get('accounts_read')!=m['accounts'] or coverage.get('records_read')!=m['records']:raise ValueError('Coverage counts mismatch')
    if coverage.get('other_inputs_read') is not False:raise ValueError('Reader used unexpected inputs')
    pipeline.validate_response(read(folder/'job.json'),read(output))
    outdest=run/'outputs'/f'{stage}.json';outdest.parent.mkdir(parents=True,exist_ok=True)
    if outdest.exists():raise ValueError('Output already collected')
    shutil.copyfile(output,outdest)
    receipt={**d,'output_sha256':sha(outdest),'read_coverage_complete':True,'read_coverage_metadata':coverage,
             'coverage_semantics':'Reader self-report and page/hash consistency, not operating-system access isolation.'}
    write(run/'receipts'/f'{stage}.json',receipt)
    return {'stage':stage,'output':str(outdest),'output_sha256':sha(outdest),'receipt':str(run/'receipts'/f'{stage}.json')}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['prepare','dispatch','collect'])
    p.add_argument('--run',required=True);p.add_argument('--stage',required=True);p.add_argument('--destination');p.add_argument('--agent-id')
    a=p.parse_args()
    if a.command=='prepare':r=prepare(a.run,a.stage,a.destination)
    elif a.command=='dispatch':r=dispatch(a.run,a.stage,a.destination,a.agent_id)
    else:r=collect(a.run,a.stage)
    print(json.dumps(r,ensure_ascii=False))
if __name__=='__main__':main()
