#!/usr/bin/env python3
"""Frozen fictional cross-document diagnostic packets; no model calls or grading."""
from __future__ import annotations
import argparse,json
from pathlib import Path
try:
    from . import support_pipeline as p
except ImportError:
    import support_pipeline as p

COMMON=[
 '只根据每题自己的全部文档回答该题。不同题材料不能互相补充。不得读其他文件、隐藏答案、审核或联网。',
 '允许且应当连接互补来源，不要因无单句直接答案而弃答。检查对象、时间、适用条件、歧义与缺失前提，不能凭常识补造事实。',
 '每题给status=exact/coarse/abstain、value、source_ids和不超过120字的公开证据说明。exact表示文档充分支持唯一具体答案；coarse保留有据约束或候选；无法可靠回答则abstain且value=null。不输出隐藏思维过程。'
]

def verify(run):
    run=Path(run);m=p.read(run/'freeze_manifest.json')
    for name,value in m['files'].items():
        if p.sha(run/name)!=value:raise ValueError('Frozen general diagnostic changed: '+name)
    return m

def make(cases,arm,stage,intermediate=None):
    ins=COMMON[:]
    if stage=='clues':
        if arm=='free_clues':
            ins=['逐题自由整理与问题有关的线索，可以充分讨论关系、条件、时间、歧义、缺失和跨文档联系。保留真实来源ID，不限概念或表达格式。','只看每题自己的公开文档，不读其他文件、不联网，不填写最终answers；只给公开证据整理，不输出隐藏思维。']
            schema={'results':[{'case_id':c['case_id'],'clues':'free prose or list'} for c in cases]}
        elif arm=='cluelink_v1':
            ins=['逐题提出结构化证据候选，区分原文来源、描述对象、条件、跨记录连接、时间、事实状态、支持/冲突/未决及依赖，类别不限。','只看每题自己的公开文档，不补缺失前提，不读其他文件或联网，不给最终答案，只给可核查的公开证据报告。']
            schema={'results':[{'case_id':c['case_id'],'clues':[{'source_ids':[],'source_spans':[],'described_entities':[],'bridge':'joint meaning','time_scope':'scope or not applicable','factual_status':'fact/plan/history/uncertain','support_status':'supported/conflicting/unresolved','dependencies':[]}]} for c in cases]}
        else:raise ValueError('Unknown extraction arm')
    else:
        schema={'results':[{'case_id':c['case_id'],'status':'exact/coarse/abstain','value':None,'source_ids':[],'explanation':'brief public evidence account'} for c in cases]}
        if arm=='free_clues':ins.append('结合完整原文和实际自由线索重新判断，可否定或补充中间线索。')
        elif arm=='cluelink_v1':ins.append('结合完整原文核查结构化候选，可否定或补充候选；候选不是权威答案。')
        elif arm=='answer_revision':ins.append('结合完整原文全面复核实际首次答案，可保留、纠正、补充，特别检查遗漏组合、对象与时间错配及过度具体；不受首答限制。')
    result={'job_type':'general_cross_document_reader','arm':arm,'stage':stage,'instructions':ins,'cases':cases,'output_schema':schema}
    if intermediate is not None:result['intermediate']=intermediate
    return result

def jobs(run):
    run=Path(run);verify(run);cases=p.read(run/'public.json')['cases'];paths=[]
    for arm,stage in [('direct','final'),('free_clues','clues'),('cluelink_v1','clues')]:
        path=run/'jobs/readers'/f'{arm}__{stage}.json';p.write(path,make(cases,arm,stage));paths.append(path)
    p.write(run/'experiment_registration.json',{'data_freeze_sha256':p.sha(run/'freeze_manifest.json'),'reader_code_sha256':p.sha(__file__),'jobs':{str(x.relative_to(run)):p.sha(x) for x in paths},'configuration':'same parent-inherited model/settings; exact serving ID/settings/tokens not exposed','budget_unit':'fresh inference stage/session, not an asserted provider API request','answer_revision':'exact Direct first output reused, one additional actual revision session','scope':'8-case fictional development diagnostic; no external benchmark or broad generalization claim'})
    return [str(x) for x in paths]

def validate(job,output):
    cases={c['case_id']:c for c in job['cases']}; rows=output.get('results',[])
    if len(rows)!=len(cases) or {x['case_id'] for x in rows}!=set(cases):raise ValueError('Case coverage mismatch')
    for x in rows:
        if job['stage']=='clues':
            if 'clues' not in x:raise ValueError('Missing clue report')
            continue
        if x.get('status') not in {'exact','coarse','abstain'}:raise ValueError('Invalid status')
        ids={d['source_id'] for d in cases[x['case_id']]['documents']}
        if not isinstance(x.get('source_ids'),list) or not set(x['source_ids'])<=ids:raise ValueError('Citation from another case')
        if x['status']=='abstain' and x.get('value') is not None:raise ValueError('Abstention value must be null')
        if x['status']!='abstain' and x.get('value') is None:raise ValueError('Answer needs value')
        if not isinstance(x.get('explanation'),str):raise ValueError('Missing evidence account')
    return True

def next_stage(run,arm):
    run=Path(run);verify(run)
    first='direct__final' if arm=='answer_revision' else arm+'__clues'
    job=p.read(run/'jobs/readers'/f'{first}.json');out=p.read(run/'raw_readers'/f'{first}.json');validate(job,out)
    packet=make(job['cases'],arm,'final',out);packet['first_output_sha256']=p.sha(run/'raw_readers'/f'{first}.json')
    path=run/'jobs/readers'/f'{arm}__final.json';p.write(path,packet);return str(path)

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('command',choices=['jobs','next','validate']);a.add_argument('--run',required=True);a.add_argument('--arm');a.add_argument('--job');a.add_argument('--output');args=a.parse_args()
    if args.command=='jobs':result=jobs(args.run)
    elif args.command=='next':result=next_stage(args.run,args.arm)
    else:result={'structure_valid':validate(p.read(args.job),p.read(args.output)),'semantics':'not assessed'}
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
