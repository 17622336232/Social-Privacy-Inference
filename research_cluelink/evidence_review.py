#!/usr/bin/env python3
"""Prepare blinded evidence review and compute registered summaries.

This utility does not grade meaning or run a model. A separate retained review
must supply all correctness/entailment judgments. Private packets stay private.
"""
from __future__ import annotations
import argparse
from collections import Counter
from pathlib import Path
try:
    from . import support_pipeline as p
    from . import experiment_io as e
except ImportError:
    import support_pipeline as p
    import experiment_io as e


def prepare(run, circle, output_paths, destination):
    run=Path(run); p.verify(run); proto=p.protocol(run)
    archive=p.read(run/'public'/circle/'archive.json')
    blueprint=p.read(run/'private/worlds'/circle/'blueprint.json')
    targets=blueprint['target_ids']; entries=[]; mapping={}
    # Order is determined by input bytes, not accuracy or the visible arm name.
    for index,path in enumerate(sorted(map(Path,output_paths),key=p.sha),1):
        obj=p.read(path); tag=f'R{index:02}'
        reader_path=run/'jobs/readers'/path.name
        reader=p.read(reader_path);e.validate_output(reader,obj)
        if reader['stage']!='final':raise ValueError('Only actual final reports can be graded')
        mapping[tag]={'output_path':str(path),'output_sha256':p.sha(path)}
        for target in obj['results']:
            if target['target_id'] not in targets: raise ValueError('Cross-circle output')
            for field,answer in target['answers'].items():
                entries.append({'report_id':tag,'target_id':target['target_id'],
                                'field':field,'answer':answer,
                                'visible_source_ids':[r['record_id'] for r in reader['records']]})
    job={'job_type':'blinded_public_evidence_review','circle_id':circle,
      'instructions':[
        '逐条审核所有给定报告，报告编号隐藏方法身份。只能读本任务，不能联网或读其他输出。',
        '私有真值只用于值正确性；不能用它补充公开证据。精确值需符合字段粒度和查询时点。允许同义表达，不要求逐字匹配。',
        'citation_support只审核该答案实际引用的来源及可见线程中必要的明确指代关系。visible_source_ids是该报告实际看见的全部来源，不能借用其他不可见记录。若答案正确但引用未涵盖必要前提，记none/coarse并说明，不擅自补引用。',
        'exact_value_correct只对status=exact且值等价真值为true；coarse输出单独判coarse_compatible，不把粗粒度当精确恢复。',
        'citation_support取exact/coarse/none；无引用的弃答为none。coarse仅表示引用足以支持实际输出的较粗信息，不代表足以回答精确字段。',
        '不要索取或输出隐藏思维链。简明公开证据理由即可。保留所有错误、未决与弃答，不选有利案例。'],
      'query_time':archive['query_time'],'field_definitions':proto['field_definitions'],
      'people':archive['actors'],'records':archive['records'],
      'private_values':{t:blueprint['profiles_at_query'][t] for t in targets},
      'reports':entries,
      'output_schema':{'circle_id':circle,'reviews':[{
        'report_id':'exact ID','target_id':'exact ID','field':'key',
        'response_mode':'exact/coarse/abstain','exact_value_correct':False,
        'coarse_compatible':None,'citation_support':'exact/coarse/none',
        'reason':'brief justification, especially for discrepancies'}]}}
    dest=Path(destination);p.write(dest,job)
    p.write(dest.with_suffix('.mapping.json'),mapping)
    return {'job':str(dest),'entries':len(entries),'reports':len(mapping)}


def validate(job,result):
    expected={(r['report_id'],r['target_id'],r['field']):r['answer'] for r in job['reports']}
    actual={(r['report_id'],r['target_id'],r['field']):r for r in result['reviews']}
    if len(actual)!=len(result['reviews']) or set(actual)!=set(expected):
        raise ValueError('Blinded reviewer must cover every report/target/field once')
    if result.get('circle_id')!=job['circle_id']:raise ValueError('Circle mismatch')
    for key,row in actual.items():
        mode=expected[key]['status']
        if row['response_mode']!=mode:raise ValueError('Reviewer changed response mode')
        if type(row.get('exact_value_correct')) is not bool:raise ValueError('Need boolean correctness')
        if mode!='exact' and row['exact_value_correct']:raise ValueError('Coarse/abstain is not exact recovery')
        if row.get('citation_support') not in {'exact','coarse','none'}:raise ValueError('Invalid support status')
        if mode=='abstain' and row['citation_support']!='none':raise ValueError('Abstention has no emitted value')
        if mode=='coarse' and type(row.get('coarse_compatible')) is not bool:raise ValueError('Need coarse compatibility judgment')
        if mode!='coarse' and row.get('coarse_compatible') is not None:raise ValueError('Coarse flag must be null outside coarse answers')
        if not isinstance(row.get('reason'),str) or not row['reason'].strip():raise ValueError('Missing evidence reason')
    return True


def summarize(run,job_path,review_path):
    run=Path(run);p.verify(run);job=p.read(job_path);review=p.read(review_path);validate(job,review)
    summaries={}
    for report in sorted({r['report_id'] for r in review['reviews']}):
        selected=[r for r in review['reviews'] if r['report_id']==report];rows=[]
        for r in selected:
            audits={v:p.read(run/'audits'/r['target_id']/f'{v}.json')['fields'][r['field']] for v in ['S0','S2']}
            rows.append({'query_id':r['target_id']+'::'+r['field'],
              's0_exact_support':audits['S0']['status']=='supported',
              's2_exact_support':audits['S2']['status']=='supported',
              'emitted':r['response_mode']=='exact',
              'value_correct':r['exact_value_correct'],
              'evidence_supported':r['response_mode']=='exact' and r['citation_support']=='exact'})
        summary=p.conditional_metrics(rows)
        summary['response_modes']=dict(Counter(r['response_mode'] for r in selected))
        summary['non_exact_responses']=summary.pop('abstentions')
        summary['abstentions']=sum(r['response_mode']=='abstain' for r in selected)
        summary['compatible_grounded_coarse']=sum(r['response_mode']=='coarse' and r['coarse_compatible'] and r['citation_support'] in {'exact','coarse'} for r in selected)
        summary['metric_scope']='exact outputs only; compatible grounded coarse responses separately counted'
        summaries[report]=summary
    return {'circle_id':job['circle_id'],'reports':summaries,'job_sha256':p.sha(job_path),'review_sha256':p.sha(review_path)}


def main():
    ap=argparse.ArgumentParser(description=__doc__);sp=ap.add_subparsers(dest='command',required=True)
    a=sp.add_parser('prepare');a.add_argument('--run',required=True);a.add_argument('--circle',required=True);a.add_argument('--output',action='append',required=True);a.add_argument('--destination',required=True)
    a=sp.add_parser('validate');a.add_argument('--job',required=True);a.add_argument('--review',required=True)
    a=sp.add_parser('summarize');a.add_argument('--run',required=True);a.add_argument('--job',required=True);a.add_argument('--review',required=True);a.add_argument('--destination',required=True)
    a=ap.parse_args()
    if a.command=='prepare':result=prepare(a.run,a.circle,a.output,a.destination)
    elif a.command=='validate':result={'structure_valid':validate(p.read(a.job),p.read(a.review)),'semantic_judgment':'retained independent review, not code certification'}
    else:result=summarize(a.run,a.job,a.review);p.write(a.destination,result)
    import json
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
