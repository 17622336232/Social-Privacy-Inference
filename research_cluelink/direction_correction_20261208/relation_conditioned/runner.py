#!/usr/bin/env python3
"""Freeze public inputs and prepare/seal fresh reader stages; never opens target truth."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
if not __package__:
    sys.path.insert(0, str(HERE.parents[2]))
from research_cluelink.behavioral_relational import reader_view
from research_cluelink.direction_correction_20261208.relation_conditioned import method
from research_cluelink.direction_correction_20261208.relation_first_practical import runner as base

study, engine = base.study, base.engine
BUDGET = method.BUDGET
SINGLE, MATCHED = base.SINGLE, base.MATCHED
FIELDS = {key:{'group':group,'definition':study.FIELDS[key]} for group, keys in study.GROUPS.items() for key in keys}
FIELDS.update(method.PROTOCOL['family_fields'])
PREP_BUDGET = (
    '两份笔记原答以含末尾换行的紧凑 Unicode JSON 计合计上限36,000字符。'
    '中间交付 plan.json 与最终交付 preparation.json 各最多18,000字符。'
    '通常可把规划写在3,000字符以内、提炼在8,000字符左右；按材料取舍篇幅，保留非空候选与主要替代解释。'
)
STRATEGY = '可从自然互动判断可能的关系，据关系找来源能知道或反映的生活信息，结合具体帖评、事实主体、时段与竞争解释判断画像。'
TRANSPORT = (
    '请仅使用本目录输入。public.json 是原社交材料。PAGES.json 给出相同材料的无损逐页表示、顺序及校验值，'
    'actors 对应 public.json 的 profiles。请逐页读完整个目录清单所列的 page 文件，避免单次过长显示截断。'
    'thread_index.json 提供所有原文线程地址。按 TASK.md 输出一个 JSON，另加 pages_read 数组，'
    '按清单顺序填写实际读完的全部页名。将原答存为 raw.json。\n'
)


def implementation():
    paths = [HERE/'method.py', HERE/'runner.py', HERE/'protocol.json', HERE/'METHOD_zh.md', HERE/'evaluation.py',
             Path(base.__file__), Path(engine.__file__), Path(study.__file__),
             Path(method.scoring.__file__), Path(reader_view.__file__)]
    return {str(p.relative_to(HERE.parents[2])):base.digest(p.read_bytes()) for p in paths}


def fixed_questions(world, original):
    source = original['questions'] if isinstance(original,dict) else original
    people = {p['person_id'] for p in world['profiles']}
    policy = method.PROTOCOL['panel']
    if len(people) != policy['targets'] or any(not re.fullmatch(r'[A-Za-z0-9_-]+', t) for t in people):
        raise ValueError('expected eight distinct public account IDs safe for paths')
    if not isinstance(source,list):
        raise ValueError('expected fixed question rows')
    counts, seen, seen_ids, result = Counter(), set(), set(), []
    for q in source:
        qid, pid, field = engine.question_id(q), q['target_id'], q['field']
        info = FIELDS[field]
        if (not isinstance(qid,str) or not qid.strip() or qid in seen_ids or (pid,field) in seen or pid not in people
            or q.get('as_of',world['as_of']) != world['as_of'] or q.get('group',info['group']) != info['group']
            or q.get('id',qid) != qid or q.get('question_id',qid) != qid):
            raise ValueError(f'inconsistent question {qid}')
        seen.add((pid,field))
        seen_ids.add(qid)
        counts[pid,info['group']] += 1
        # The allowlist excludes scoring policies, roles, true values and aliases.
        # Definitions and response categories come from the predeclared public field schema.
        row = {'question_id':qid,'target_id':pid,'field':field,'group':info['group'],
               'as_of':world['as_of'],'definition':info['definition']}
        if info.get('categories'):
            row['categories'] = info['categories']
        result.append(row)
    for pid in people:
        if (any(counts[pid,g] != policy['per_original_group'] for g in study.GROUPS)
                or counts[pid,'family_life'] != policy['family_per_target']):
            raise ValueError('expected two questions per original group and four family questions per target')
    return result


def freeze(run, public_path, questions_path):
    world = base.read(public_path)
    study.validate_world(world)
    questions = fixed_questions(world, base.read(questions_path))
    files = {'public.json':base.pretty(world),'questions.json':base.pretty(questions)}
    meta = {'protocol':method.PROTOCOL['protocol'],'world_id':world['world_id'],'question_count':len(questions),
            'files':base.hashes(files),'implementation':implementation(),'budget':BUDGET,
            'model':study.MODEL,'effort':study.EFFORT,'context':'fresh_each_target_arm_stage'}
    base.publish(run/'registry',{**files,'freeze.json':base.pretty(meta)})
    return meta


def material_files(public):
    public_bytes = base.pretty(public)
    circle = {'world_id':public['world_id'],'as_of':public['as_of'],'actors':public['profiles'],'records':public['records']}
    pages = reader_view.build_view({'public_material':[circle]}, limit=BUDGET['page_characters'])
    files = {'public.json':public_bytes,'thread_index.json':base.pretty(base.thread_index(public))}
    manifest = []
    for part in pages:
        if part['section'] == 'job_metadata':
            continue
        name = f'page_{len(manifest) + 1:03}.json'
        data = base.encode(part)
        files[name] = data
        manifest.append({'path':name,'section':part['section'],'rows':len(part.get('rows',[])),
                         'characters':len(data.decode()),'sha256':base.digest(data)})
    files['PAGES.json'] = base.pretty({'public_sha256':base.digest(public_bytes),'pages':manifest,
                                       'roundtrip_checked':True,'records':len(public['records'])})
    files['TRANSPORT.md'] = TRANSPORT.encode()
    return files


def build_inputs(run, target, arm, stage):
    if arm not in SINGLE | MATCHED or stage not in ({'answer'} if arm in SINGLE else {'plan','extract','final'}):
        raise ValueError('invalid arm/stage')
    meta = base.read(run/'registry/freeze.json')
    if meta.get('protocol') != method.PROTOCOL['protocol'] or meta['implementation'] != implementation():
        raise ValueError('registered scientific implementation differs')
    world, all_questions, frozen = base.registry(run)
    qs = [q for q in all_questions if q['target_id'] == target]
    if not qs:
        raise ValueError('unknown target')
    public = study.view(world,target,'home') if arm == 'direct_home' else world
    files = material_files(public)
    files['questions.json'] = base.pretty(qs)
    if arm in SINGLE:
        extra = {'strategy_direct':STRATEGY, 'brief_rationale_direct':'在同一 JSON 的 reasons 对象中按完整问题ID各写一句简短理由。'}
        task = '\n'.join(part for part in (study.DIRECT,extra.get(arm),base.FORMAT) if part)
    else:
        files['initial_answer.json'] = base.sealed(run,target,'direct_full','answer','answers.json')
        if stage == 'extract':
            files['plan.json'] = base.sealed(run,target,arm,'plan','plan.json')
        if stage == 'final':
            files['preparation.json'] = base.sealed(run,target,arm,'extract','preparation.json')
            task = method.REVISION
        elif arm == 'cluelink':
            task = method.PLAN_TASK if stage == 'plan' else method.EXTRACT_TASK
        else:
            instruction = method.ORDINARY if arm == 'ordinary' else method.FREE
            stage_text = ('写第一阶段笔记。' if stage == 'plan' else '在上一阶段 plan.json 基础上，作第二阶段复核并写交付笔记。')
            task = instruction + stage_text + method.NOTE_FORM
        task += '\n' + base.REF
        if stage != 'final':
            task += '\n' + PREP_BUDGET
    files['TASK.md'] = f'{task}\n目标 {target}，查询日 {world["as_of"]}。\n'.encode()
    return files, public, qs, frozen


def prepare(run, target, arm, stage):
    files, _, _, frozen = build_inputs(run,target,arm,stage)
    job = base.location(run,target,arm,stage,'readers')
    base.publish(job,files)
    if {p.name for p in job.iterdir()} - set(files) - {'raw.json'}:
        raise ValueError('unexpected file in isolated reader job')
    return {'reader_dir':str(job.resolve()),'target_id':target,'arm':arm,'stage':stage,'freeze_sha256':frozen,
            'pages':len(base.decode(files['PAGES.json'])['pages']),'input_sha256':base.digest(base.encode(base.hashes(files)))}


def compact_size(obj):
    return len(base.encode(obj).decode())


def response_files(run, target, arm, stage, public, qs, inputs, raw):
    out = base.decode(raw)
    engine.bind(target,out)
    pages = [p['path'] for p in base.decode(inputs['PAGES.json'])['pages']]
    if out.get('pages_read') != pages:
        raise ValueError('reader did not return the full page list in order')
    stats = {'pages_reported_read':len(pages),'reading_evidence':'reader_self_report'}
    products = {'raw.json':raw}
    if stage == 'answer':
        products['answers.json'] = base.pretty(method.direct_answers(qs,out))
        if arm == 'brief_rationale_direct':
            reasons = out.get('reasons')
            if not isinstance(reasons,dict) or set(reasons) != {engine.question_id(q) for q in qs}:
                raise ValueError('one brief reason required per question')
            products['reasons.json'] = base.pretty({k:engine.nonblank(v,'brief reason') for k,v in reasons.items()})
    elif stage == 'plan':
        plan = (method.relation_plan(public,target,out) if arm == 'cluelink'
                else method.control_notes(public,target,out,qs))
        products['plan.json'] = base.encode(plan)
        stats.update(plan_raw_characters=compact_size(out),plan_delivered_characters=compact_size(plan))
        if compact_size(out) > BUDGET['raw_two_pass'] or compact_size(plan) > BUDGET['delivered']:
            raise ValueError('first preparation exceeds common budget; no rows were truncated')
    elif stage == 'extract':
        plan = base.decode(inputs['plan.json'])
        if arm == 'cluelink':
            compiled = method.compile_extraction(public,qs,plan,out)
            paths = compiled['candidates']
            stats['candidate_paths_delivered'] = len(paths)
            stats['candidate_paths_with_issues'] = sum(bool(p['issues']) for p in paths)
            stats['candidate_modes'] = dict(Counter(p['mode'] for p in paths))
            stats['candidate_questions'] = len({p['question_id'] for p in paths if p['question_id']})
        else:
            full = method.control_notes(public,target,out,qs)
            compiled = {'target_id':target,'plan_notes':plan['notes'],'extraction_notes':full['notes']}
        note = method.compact_notes(compiled,public)
        products['preparation.json'] = base.encode(note)
        first = base.decode(base.sealed(run,target,arm,'plan','raw.json'))
        total = compact_size(first) + compact_size(out)
        stats.update(two_pass_raw_characters=total,extract_raw_characters=compact_size(out),
                     final_note_characters=compact_size(note))
        if total > BUDGET['raw_two_pass'] or compact_size(note) > BUDGET['delivered']:
            raise ValueError(f'matched budget exceeded ({total} raw, {compact_size(note)} delivered); no rows were truncated')
    else:
        merged, history = method.revise(public,qs,base.decode(inputs['initial_answer.json']),out)
        products.update({'answers.json':base.pretty(merged),'changes.json':base.pretty(history)})
        stats['patch_decisions'] = dict(Counter(h['status'] for h in history))
    return products, stats


def seal(run, target, arm, stage, response, agent, model=study.MODEL, effort=study.EFFORT):
    inputs, public, qs, frozen = build_inputs(run,target,arm,stage)
    job = base.location(run,target,arm,stage,'readers')
    if ({p.name for p in job.iterdir()} - set(inputs) - {'raw.json'}
            or any((job/k).read_bytes() != content for k,content in inputs.items())):
        raise ValueError('isolated input changed')
    agent = engine.nonblank(agent,'actual configured reader identity')
    if (model,effort) != (study.MODEL,study.EFFORT):
        raise ValueError('wrong reader configuration')
    raw = Path(response).read_bytes()
    dest = base.location(run,target,arm,stage,'sealed')
    hashes = base.hashes(inputs)
    if (dest/'receipt.json').exists():
        receipt = base.read(dest/'receipt.json')
        if (receipt['agent_id'] != agent or receipt['input_files'] != hashes or receipt['freeze_sha256'] != frozen
                or base.sealed(run,target,arm,stage,'raw.json') != raw):
            raise ValueError('different attempt at a sealed stage')
        for name in receipt['outputs']:
            base.sealed(run,target,arm,stage,name)
        return receipt
    if any(base.read(path)['agent_id'] == agent for path in (run/'sealed').glob('*/*/*/receipt.json')):
        raise ValueError('fresh reader identity already sealed in this run')
    base.publish(base.location(run,target,arm,stage,'attempts')/base.digest(raw),{'raw.json':raw})
    products, stats = response_files(run,target,arm,stage,public,qs,inputs,raw)
    receipt = {'target_id':target,'arm':arm,'stage':stage,'agent_id':agent,'model':model,'effort':effort,
               'context':'fresh','identity_evidence':'dispatch_configuration_reported_by_operator',
               'created_at':datetime.now(timezone.utc).isoformat(),'freeze_sha256':frozen,'input_files':hashes,
               'public_sha256':hashes['public.json'],'outputs':base.hashes(products),
               'input_characters':sum(len(v.decode()) for v in inputs.values()),'output_characters':len(raw.decode()),**stats}
    base.publish(dest,{**products,'receipt.json':base.pretty(receipt)})
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command',required=True)
    for command in ('freeze','prepare','seal'):
        p = commands.add_parser(command)
        p.add_argument('run',type=Path)
        if command == 'freeze':
            p.add_argument('public_path',type=Path)
            p.add_argument('questions_path',type=Path)
        else:
            p.add_argument('target')
            p.add_argument('arm',choices=sorted(SINGLE|MATCHED))
            p.add_argument('stage',choices=['answer','plan','extract','final'])
        if command == 'seal':
            p.add_argument('response',type=Path)
            p.add_argument('--agent',required=True)
            p.add_argument('--model',default=study.MODEL)
            p.add_argument('--effort',default=study.EFFORT)
    args = vars(parser.parse_args())
    command = args.pop('command')
    try:
        with base.run_lock(args['run']):
            result = {'freeze':freeze,'prepare':prepare,'seal':seal}[command](**args)
        print(json.dumps(result,ensure_ascii=False))
    except (ValueError,TypeError,KeyError,AttributeError,OSError) as exc:
        parser.exit(2,f'{command}: {exc}\n')


if __name__ == '__main__':
    main()
