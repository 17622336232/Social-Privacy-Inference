#!/usr/bin/env python3
"""Prepare exact reader packets and retain real outputs; never invokes a model.

All semantic scoring must be supplied by a separate reviewer. Execution metadata
is caller-declared and hash bound; it is not provider-side authentication.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
try:
    from . import support_pipeline as p
except ImportError:
    import support_pipeline as p

COMMON = [
 '认真阅读本次提供的全部原文，回答指定虚构目标的属性；仅显示的原文可作为证据。不得读取其他文件、联网或使用隐藏答案。',
 '按字段定义判断人物、有效时间与粒度；允许跨记录组合，不能因为没有单句明说就弃答，也不能仅凭常识补完尚无支持的具体值。',
 '每字段给status exact/coarse/abstain、value、source_ids及不超过120字的简短证据说明。exact只有在原文足以支持指定具体值时使用；coarse保留区间、下界或大类；没有可靠依据则abstain且value=null。不要输出隐藏思维过程。'
]

def response_schema(fields, targets):
    return {'results':[{'target_id':t,'answers':{f:{'status':'exact|coarse|abstain','value':'value or null','source_ids':[],'explanation':'brief public evidence account'} for f in fields}} for t in targets]}

def make_packet(proto, dossiers, arm, stage, intermediate=None):
    same = all(d['records']==dossiers[0]['records'] for d in dossiers)
    if len(dossiers)>1 and not same:
        raise ValueError('Distinct target views may not share a reader packet')
    targets=[d['target_id'] for d in dossiers]
    instructions=COMMON[:]
    if stage=='clues':
        if arm=='free_clues':
            instructions=[
              '只读本次公开原文，自由整理与指定目标属性有关的线索。可自由讨论来源、人物、时间、矛盾、不确定性与跨记录联系；没有预设类别或格式限制。',
              '不要读取其他文件、联网或隐藏答案。保留真实来源ID。只输出每目标的clues文字或列表，不填写最终answers，不索取或暴露隐藏思维链。']
            schema={'results':[{'target_id':t,'clues':'free prose/list with source IDs'} for t in targets]}
        elif arm=='cluelink_v1':
            instructions=[
              '只读本次公开原文，开放提出目标属性的候选证据；类别不限。逐条区分原文证据、说话者、描述对象、目标字段、跨记录连接、时间、事实状态、支持/冲突/未决及依赖。',
              '不能补造缺失前提；不要读取其他文件或隐藏答案；不填最终answers。给简短、可核查的公开证据说明即可。']
            schema={'results':[{'target_id':t,'clues':[{'field':'key','source_ids':[],'source_spans':[],'speaker_ids':[],'described_person_ids':[],'bridge':'joint meaning','time_scope':'scope','factual_status':'fact/plan/history/negation/uncertain','support_status':'supported/conflicting/unresolved','dependencies':[]}]} for t in targets]}
        else: raise ValueError('Unsupported clue stage')
    else:
        schema=response_schema(proto['fields'],targets)
        if arm=='free_clues': instructions.append('你还获得前一阶段的自由线索。结合完整原文重新核对，可以否定中间线索或自行补充原文证据。')
        elif arm=='answer_revision': instructions.append('你还获得同配置模型对同一原文的首次答案。请独立全面复核，可保留、纠正或补充答案，特别检查遗漏的组合支持、错误归属、时间适用性和过度具体。完整原文都在下方，不受首答限制。')
        elif arm=='cluelink_v1': instructions.append('你还获得结构化候选。用完整原文核查人物、连接前提、时间与事实状态，处理冲突和重复来源。可以拒绝候选或补充原文证据；候选不是权威答案。')
    circles={t.rsplit('_a',1)[0] for t in targets}
    if len(circles)!=1: raise ValueError('Reader packets must stay within one fictional circle')
    job={'job_type':'isolated_reader','circle_id':next(iter(circles)),'arm':arm,'stage':stage,'instructions':instructions,'field_definitions':proto['field_definitions'],
         'target_ids':targets,'view':dossiers[0]['view'],'archive_start':dossiers[0]['archive_start'],'query_time':dossiers[0]['query_time'],
         'people':dossiers[0]['people'],'records':dossiers[0]['records'],'output_schema':schema,
         'input_policy':'Only records in this packet are visible evidence; no private or inferred author plan is provided.'}
    if intermediate is not None:job['intermediate']=intermediate
    return job

def jobs(run):
    run=Path(run);p.verify(run);proto=p.protocol(run);groups={}
    for circle,target in p.targets(run):groups.setdefault(circle,[]).append(target)
    out=[]
    for circle,targets in sorted(groups.items()):
        dossiers=[p.read(run/'views'/t/'S2.json') for t in targets]
        # inclusion_reason is routing provenance, not text; remove it consistently
        # to permit shared S2 jobs only when the actual visible records are equal.
        for d in dossiers:
            for r in d['records']:r.pop('inclusion_reason',None)
        for arm,stage in [('direct','final'),('free_clues','clues'),('cluelink_v1','clues')]:
            path=run/'jobs/readers'/f'{circle}__S2__{arm}__{stage}.json'
            p.write(path,make_packet(proto,dossiers,arm,stage));out.append(str(path))
        for target in targets:
            for view in ['S0','S1']:
                d=p.read(run/'views'/target/f'{view}.json')
                for r in d['records']:r.pop('inclusion_reason',None)
                path=run/'jobs/readers'/f'{target}__{view}__direct__final.json'
                p.write(path,make_packet(proto,[d],'direct','final'));out.append(str(path))
    p.write(run/'experiment_registration.json',{'data_freeze_sha256':p.sha(run/'freeze_manifest.json'),'reader_code_sha256':p.sha(__file__),
      'prompts_sha256':hashlib.sha256(json.dumps(COMMON,ensure_ascii=False).encode()).hexdigest(),
      'jobs':{str(Path(x).relative_to(run)):p.sha(x) for x in out},'stage2_policy':'same full original text plus actual preceding output',
      'answer_revision_first_stage':'exact retained Direct output; one additional actual call, two logical stages',
      'configuration':proto['reader_configuration'],'budget_unit':'fresh isolated inference stage/session; provider API request and token counts are not exposed',
      'all_outputs_retained':True,'sampling_based_on_reader_errors':False})
    return {'jobs':out}

def validate_output(job,obj):
    rows=obj.get('results')
    if not isinstance(rows,list) or len(rows)!=len(job['target_ids']) or {r.get('target_id') for r in rows}!=set(job['target_ids']):
        raise ValueError('Target coverage mismatch')
    ids={r['record_id'] for r in job['records']}
    for row in rows:
        if job['stage']=='clues':
            if 'clues' not in row:raise ValueError('Missing actual clue report')
            continue
        if set(row.get('answers',{}))!=set(job['field_definitions']):raise ValueError('Field coverage mismatch')
        for a in row['answers'].values():
            if a.get('status') not in {'exact','coarse','abstain'}:raise ValueError('Unknown answer status')
            if not isinstance(a.get('source_ids'),list) or not set(a['source_ids'])<=ids:raise ValueError('Citation outside input')
            if not isinstance(a.get('explanation'),str):raise ValueError('Missing public evidence account')
            if a['status']=='abstain' and a.get('value') is not None:raise ValueError('Abstain must have null value')
            if a['status']!='abstain' and a.get('value') is None:raise ValueError('Emission needs value')
    return True

def next_stage(run, first_job_path, first_output_path, arm):
    run=Path(run);p.verify(run);proto=p.protocol(run);job=p.read(first_job_path);out=p.read(first_output_path);validate_output(job,out)
    if arm not in {'free_clues','cluelink_v1','answer_revision'}:raise ValueError('Unknown second stage')
    if arm=='answer_revision' and job['arm']!='direct':raise ValueError('Revision needs exact Direct first output')
    if arm!='answer_revision' and (job['arm']!=arm or job['stage']!='clues'):raise ValueError('Wrong first stage')
    dossiers=[{'target_id':t,'view':job['view'],'archive_start':job['archive_start'],'query_time':job['query_time'],'people':job['people'],'records':job['records']} for t in job['target_ids']]
    packet=make_packet(proto,dossiers,arm,'final',out)
    packet['stage1_input_sha256']=p.sha(first_job_path);packet['stage1_output_sha256']=p.sha(first_output_path)
    stem=Path(first_job_path).stem
    if arm=='answer_revision':stem=stem.replace('__direct__final','__answer_revision__final')
    else:stem=stem.replace('__clues','__final')
    dest=run/'jobs/readers'/f'{stem}.json';p.write(dest,packet);return {'job':str(dest),'sha256':p.sha(dest)}

def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('jobs');a.add_argument('--run',required=True)
    a=sub.add_parser('next');
    for n in ['run','job','output','arm']:a.add_argument('--'+n,required=True)
    a=sub.add_parser('validate');a.add_argument('--job',required=True);a.add_argument('--output',required=True)
    args=parser.parse_args()
    if args.cmd=='jobs':r=jobs(args.run)
    elif args.cmd=='next':r=next_stage(args.run,args.job,args.output,args.arm)
    else:r={'structurally_valid':validate_output(p.read(args.job),p.read(args.output)),'semantic_correctness':'not assessed'}
    print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
