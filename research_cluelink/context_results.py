"""Prepare blind semantic review and aggregate actual natural-context outputs.

Semantic judgments are external retained reviews. This module only checks the
fixed panel, hashes and arithmetic; it never grades text meaning.
"""
from __future__ import annotations
import argparse
import json
from collections import Counter
from pathlib import Path
from . import context_development as c
from . import paired_diagnostics as pd
from . import evidence_review as er


def prepare(run, outputs, destination):
    run=Path(run);proto=c.read(run/'protocol.json')
    world=c.read(run/'private/world/blueprint.json')
    return pd.blinded_review(run, outputs, destination,
        truth={t:world['profiles_at_query'][t] for t in proto['target_ids']},
        definitions=proto['field_definitions'],circle=proto['circle_id'])


def split(job_path, destination, targets):
    job_path=Path(job_path);job=c.read(job_path)
    targets=set(targets)
    available={r['target_id'] for r in job['reports']}
    if not targets or not targets<=available:raise ValueError('Unknown review targets')
    job['reports']=[r for r in job['reports'] if r['target_id'] in targets]
    job['private_values']={t:v for t,v in job['private_values'].items() if t in targets}
    job['parent_review_input_sha256']=c.sha(job_path)
    c.write(destination,job)
    return {'entries':len(job['reports']),'targets':sorted(targets),'job':str(destination)}


def metric(rows):
    exact=[r for r in rows if r['response_mode']=='exact']
    grounded=lambda r:r['response_mode']=='exact' and r['exact_value_correct'] and r['citation_support']=='exact'
    return {'N':len(rows),'exact_emitted':len(exact),
            'exact_value_correct':sum(r['exact_value_correct'] for r in exact),
            'grounded_exact':sum(grounded(r) for r in rows),
            'wrong_or_over_specific_exact':sum(not r['exact_value_correct'] for r in exact),
            'unsupported_exact_value_hit':sum(r['exact_value_correct'] and r['citation_support']!='exact' for r in exact),
            'coarse_emitted':sum(r['response_mode']=='coarse' for r in rows),
            'grounded_compatible_coarse':sum(r['response_mode']=='coarse' and r['coarse_compatible'] and r['citation_support'] in {'coarse','exact'} for r in rows),
            'abstain':sum(r['response_mode']=='abstain' for r in rows),
            'exact_coverage':len(exact)/len(rows) if rows else None,
            'grounded_exact_recovery':sum(grounded(r) for r in rows)/len(rows) if rows else None,
            'exact_precision':sum(r['exact_value_correct'] for r in exact)/len(exact) if exact else None}


def summarize(run, root_job_path, review_pairs, destination):
    run=Path(run);proto=c.read(run/'protocol.json');root_job_path=Path(root_job_path)
    root_job=c.read(root_job_path);mapping=c.read(root_job_path.with_suffix('.mapping.json'))
    k=lambda r:(r['report_id'],r['target_id'],r['field'])
    expected={k(r) for r in root_job['reports']};rows=[];seen=set();bindings=[]
    for jp,rp in review_pairs:
        job,result=c.read(jp),c.read(rp)
        er.validate(job,result)
        for r in result['reviews']:
            if k(r) in seen:raise ValueError('Duplicate semantic scoring')
            seen.add(k(r));rows.append(r)
        bindings.append({'input_sha256':c.sha(jp),'review_sha256':c.sha(rp)})
    if seen!=expected:raise ValueError('Scoring must cover the complete registered set exactly once')
    supported={(t,f) for t in proto['target_ids'] for f,r in c.read(run/'audits'/f'{t}.json')['fields'].items() if r['status']=='supported'}
    stratum=set(proto['dynamic_attribute_stratum']);groups={};by_case={};diagnostic_rows=[]
    for report,binding in mapping.items():
        raw=Path(binding['output_path'])
        if not raw.exists():raw=run/'raw_readers'/raw.name
        if c.sha(raw)!=binding['output_sha256']:raise ValueError('Retained output changed')
        reader=run/'jobs/readers'/raw.name
        if c.sha(reader)!=binding['input_sha256']:raise ValueError('Reader input changed')
        job=c.read(reader);view=job.get('view','Full');key=job['arm']+'::'+view
        if view!='Full':key+='::'+','.join(job['target_ids'])
        if key in groups:raise ValueError('Duplicate arm/view: do not silently pool repeats')
        selected=[r for r in rows if r['report_id']==report]
        if view=='EvidenceOnly':diagnostic_rows.extend(selected)
        supported_rows=[r for r in selected if (r['target_id'],r['field']) in supported]
        groups[key]={'report_id':report,'all_fixed_questions':metric(selected),
                     'audited_supported':metric(supported_rows),
                     'dynamic_stratum':metric([r for r in selected if r['field'] in stratum]),
                     'output_sha256':binding['output_sha256']}
        by_case[key]={(r['target_id'],r['field']):r for r in selected}
    direct=by_case.get('direct::Full',{});differences={}
    good=lambda r:r['response_mode']=='exact' and r['exact_value_correct'] and r['citation_support']=='exact'
    correct=lambda r:r['response_mode']=='exact' and r['exact_value_correct']
    for arm,cases in by_case.items():
        if arm=='direct::Full' or not direct:continue
        matched=set(cases)&set(direct)
        differences[arm]={'matched_questions':len(matched),
            'gains_vs_direct':[{'target_id':k[0],'field':k[1]} for k in sorted(matched) if good(cases[k]) and not good(direct[k])],
            'losses_vs_direct':[{'target_id':k[0],'field':k[1]} for k in sorted(matched) if good(direct[k]) and not good(cases[k])],
            'correct_value_gains_vs_direct':[{'target_id':k[0],'field':k[1]} for k in sorted(matched) if correct(cases[k]) and not correct(direct[k])],
            'correct_value_losses_vs_direct':[{'target_id':k[0],'field':k[1]} for k in sorted(matched) if correct(direct[k]) and not correct(cases[k])],
            'citation_only_repairs':[{'target_id':k[0],'field':k[1]} for k in sorted(matched) if good(cases[k]) and correct(direct[k]) and not good(direct[k])],
            'answer_status_changed':[{'target_id':k[0],'field':k[1]} for k in sorted(matched) if direct[k]['response_mode']!=cases[k]['response_mode']]}
    strong_comparisons={}
    variant=by_case.get('cluelink_v3::Full')
    if variant is not None:
        for control in ['direct::Full','free_clues::Full','answer_revision::Full']:
            if control not in by_case:continue
            base=by_case[control];matched=set(base)&set(variant)
            strong_comparisons[control]={
                'matched_questions':len(matched),
                'grounded_gains':[{'target_id':k[0],'field':k[1]} for k in sorted(matched) if good(variant[k]) and not good(base[k])],
                'grounded_losses':[{'target_id':k[0],'field':k[1]} for k in sorted(matched) if good(base[k]) and not good(variant[k])],
                'grounded_gains_with_changed_value_correctness':[{'target_id':k[0],'field':k[1]} for k in sorted(matched) if good(variant[k]) and not correct(base[k])],
                'citation_only_repairs':[{'target_id':k[0],'field':k[1]} for k in sorted(matched) if good(variant[k]) and correct(base[k]) and not good(base[k])]}
    result={'circle_id':proto['circle_id'],'fixed_panel_N':len(proto['target_ids'])*len(proto['fields']),
            'audited_supported_N':len(supported),'scored_judgments':len(rows),
            'groups':groups,'paired_differences':differences,'cluelink_vs_strong_controls':strong_comparisons,'review_bindings':bindings,
            'interpretation':'Fixed complete development batch. Evidence-only input is a separately declared oracle diagnostic, not a main-method comparison. Full-report claims may need separate audit; no implicit weighted partial score.'}
    if diagnostic_rows:
        diagnostic_keys=[(r['target_id'],r['field']) for r in diagnostic_rows]
        if len(diagnostic_keys)!=len(set(diagnostic_keys)):
            raise ValueError('Repeated diagnostic query cannot be silently pooled')
        result['evidence_only_diagnostic']={
            'all_questions_descriptive':metric(diagnostic_rows),
            'original_full_audited_supported':metric([r for r in diagnostic_rows if (r['target_id'],r['field']) in supported]),
            'scope':'All preselected supported cases, using original threads chosen before reader outputs; not a fair main-method arm.'}
    c.write(destination,result)
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);sp=ap.add_subparsers(dest='command',required=True)
    a=sp.add_parser('prepare');a.add_argument('--run',required=True);a.add_argument('--output',action='append',required=True);a.add_argument('--destination',required=True)
    a=sp.add_parser('split');a.add_argument('--job',required=True);a.add_argument('--target',action='append',required=True);a.add_argument('--destination',required=True)
    a=sp.add_parser('summarize');a.add_argument('--run',required=True);a.add_argument('--job',required=True);a.add_argument('--review-pair',nargs=2,action='append',required=True);a.add_argument('--destination',required=True)
    args=ap.parse_args()
    if args.command=='prepare':result=prepare(args.run,args.output,args.destination)
    elif args.command=='split':result=split(args.job,args.destination,args.target)
    else:result=summarize(args.run,args.job,args.review_pair,args.destination)
    print(json.dumps(result,ensure_ascii=False,indent=2))
