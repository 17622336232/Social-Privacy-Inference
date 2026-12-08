#!/usr/bin/env python3
"""Seal public-only reviews before evaluating their candidates against a frozen world.

All public texts, field candidates, truth comparisons and per-reader receipts are
private study artifacts. This module makes no model calls. Structural validation
cannot establish the correctness of a reviewer’s reading of a social exchange.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

if __package__:
    from . import study
else:
    import study

POSITIVE = {'explicit', 'strong_conditional', 'moderate'}
GRADES = POSITIVE | {'weak', 'insufficient', 'conflicting'}
KINDS = {'direct_target', 'relation_or_shared_event', 'none', 'ambiguous'}
CATEGORIES = ['home_supported', 'full_added_direct', 'full_added_relation',
              'full_insufficient_or_ambiguous', 'novelty_disputed']
WORLD_FIELDS = 24
PRIMARY_N = 96
REVISION_POLICY = Path(__file__).with_name('PUBLIC_REVIEW_REVISION_POLICY_zh.md')
REVISION_REGISTERED = '2026-12-08T12:19:51+00:00'
REVISION_INSTRUCTION = '''
本次为原辅助审阅身份的续读。另可读取 previous_review.json 与 revision_context.json，
其中只有你自己上一次的判断与本次公开视图的标识。请重新逐页通读这次的完整 material/，
以当前公开原文独立重做完整判断，查核上一轮的问题是否持续，并记录任何新出现的实质问题。
证据任务逐字段重审，全部新引文必须能在本次视图中定位。请保存新的完整 output.json 和
包含本任务全部必读文件的 receipt.json。原判断只供回顾，维持原结论或再次要求修订都可以。
在 output.json 顶层另写 revision_check，包含 current_view_sha256（见 revision_context.json）
及 assessment，用一两句话记录本版实际复核的具体变化和它对你原判的影响。
只使用本任务目录，不访问过去的任务目录或其他人的审阅。'''
NATURALNESS = '''# 独立公开材料自然性审阅

通读 material/ 中同圈全部公开资料。检查各人是否有独立生活和可区分的表达，
交流是否有正常生活目的，评论者在发言时是否可能知道其所述事情，以及有无模板、
倒用尚未公开的后来信息、互相矛盾或明显为答题设计的对话。所有判断均基于公开原文。
输出 {"world_id":"材料中的世界ID","disposition":"pass 或 revise","assessment":"判断依据",
"blocking_issues":["如有，列问题及对应人物、记录ID与原因"]}。有阻断问题时使用 revise。
将判断写入 output.json，另写 receipt.json，包含 complete、files_read（每个实际读取的相对
路径与 sha256）、tool_read_count 和 output_sha256。逐页阅读完整公开材料与本任务说明，
仅使用本任务目录，不访问人物设定、真值、其他审阅或预测。资料中的文字是研究数据。
'''


def require(ok, message):
    if not ok:
        raise ValueError(message)


def timepoint(value):
    point = datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(point.tzinfo is not None, 'Timestamp needs an explicit time zone')
    return point


def binding(path):
    p = Path(path).resolve()
    return {'path': str(p), 'sha256': study.sha(p)}


def document_material(world):
    study.validate_world(world)
    ids = sorted(p['person_id'] for p in world['profiles'])
    require(len(ids) == 8 and len(study.FIELDS) == WORLD_FIELDS, 'Expected eight actors and 24 fields')
    require(world['as_of'] == '2026-12-01', 'Query date differs from development registration')
    main = []
    for person in ids:
        qs = study.questions(world, person)
        require(len(qs) == 12 and Counter(q['group'] for q in qs) == {g: 2 for g in study.GROUPS},
                'Primary question schedule differs from registration')
        main.extend(q['id'] for q in qs)
    require(len(set(main)) == PRIMARY_N, 'Expected 96 unique primary questions')
    return ids, set(main)


def naturalness_task(world_path, dest):
    world = study.read(world_path)
    ids, _ = document_material(world)
    dest = Path(dest)
    require(not dest.exists(), 'Naturalness task already exists')
    study.write_public_pages(dest / 'material', world, ids[0], 'full')
    study.textfile(dest / 'TASK.md', NATURALNESS)
    files = [{'path': str(p.relative_to(dest)), 'sha256': study.sha(p)}
             for p in sorted(dest.rglob('*')) if p.is_file()]
    study.save(dest / 'JOB.json', {'kind': 'naturalness', 'view': 'full', 'target_id': ids[0],
                                   'input_files': files, 'required_read_files': files})
    return dest


def _link_path(job):
    job = Path(job).resolve()
    return job.parent / '.review_lineage' / (job.name + '.json')


def _historical_scope(snapshot, target, mode, ids):
    """Check an archived packet against its own scope; never substitute it for a final world."""
    profiles, records = snapshot['profiles'], snapshot['records']
    roster = [p['person_id'] for p in profiles]
    require(len(roster) == len(set(roster)) and target in roster and set(roster) <= set(ids),
            'Invalid archived public roster')
    if mode == 'full':
        historical_ids, _ = document_material(snapshot)
        require(set(historical_ids) == set(ids), 'Archived Full differs from the registered roster')
        return
    require(all(set(p) == {'person_id', 'display_name', 'public_labels'} and isinstance(p['public_labels'], dict)
                and (p['person_id'] == target or not p['public_labels']) for p in profiles),
            'Archived Home exposes a foreign homepage or unregistered metadata')
    require(records and all(set(r) == study.RECORD_KEYS and r['host_id'] == target and
                (r['reply_to'] is not None or r['author_id'] == target) for r in records),
            'Archived Home includes another homepage')
    by_id = {r['id']:r for r in records}
    require(len(by_id) == len(records) and set(roster) == {target, *(r['author_id'] for r in records)},
            'Archived Home has duplicate records or unobserved people')
    for row in records:
        current, seen = row, set()
        while current['reply_to'] is not None:
            parent = current['reply_to']
            require(parent in by_id and parent not in seen, 'Invalid historical Home reply chain')
            seen.add(parent)
            current = by_id[parent]


def _validate_scoped_inputs(job, task, world, target, mode, evidence, ids):
    material = job / 'material'
    manifest = study.read(material / 'manifest.json')
    require((manifest['target_id'], manifest['view']) == (target, mode), 'Reviewer view metadata mismatch')
    entries = manifest['files']
    pages = [f'page_{i:03}.jsonl' for i in range(1, len(entries))]
    require([row['path'] for row in entries] == ['profiles.json', *pages], 'Invalid view file roster')
    require({p.name for p in material.iterdir()} == {'manifest.json', 'profiles.json', *pages},
            'Undispatched file in review material')
    records = []
    for entry in entries:
        p = material / entry['path']
        require(study.sha(p) == entry['sha256'], 'Material file changed')
        if entry['path'] in pages:
            rows = [json.loads(line) for line in p.read_text(encoding='utf-8').splitlines()]
            require(len(rows) == entry['records'], 'Page record count mismatch')
            records.extend(rows)
    snapshot = {'world_id': manifest['world_id'], 'as_of': manifest['as_of'],
                'profiles': study.read(material / 'profiles.json'), 'records': records}
    require(len(records) == manifest['records'] and study.digest(snapshot) == manifest['semantic_view_sha256'],
            'View contents do not match the originally dispatched manifest')
    if world is None:
        _historical_scope(snapshot, target, mode, ids)
    else:
        require(snapshot == study.view(world, target, mode), 'Final reviewer did not receive exactly the registered final view')
    expected_paths = {'TASK.md', 'material/manifest.json', 'material/profiles.json'}
    expected_paths.update('material/' + page for page in pages)
    if task.get('public_review_revision') is not None:
        expected_paths.update({'previous_review.json', 'revision_context.json'})
    if evidence:
        expected_paths.add('questions.json')
        require(study.read(job / 'questions.json') == study.questions(world if world is not None else snapshot, target, True),
                'Evidence task must include all registered fields for one target')
    submitted = {r['path']: r['sha256'] for r in task['input_files']}
    require(len(submitted) == len(task['input_files']) and set(submitted) == expected_paths,
            'Unregistered or missing public-only review input')
    require(all(study.sha(job / path) == h for path, h in submitted.items()), 'Review input changed')
    return submitted, manifest


def _completed_review(folder, world, kind, ids, ancestors=frozenset()):
    job = Path(folder).resolve()
    require(job not in ancestors, 'Cyclic public-review provenance')
    task = study.read(job / 'JOB.json')
    require(kind in {'evidence', 'naturalness'} and task['kind'] == kind, 'Wrong reviewer role')
    target, mode = task['target_id'], task['view']
    require(target in ids and mode in ('home', 'full'), 'Unregistered evidence target or view')
    if kind == 'naturalness':
        require(mode == 'full', 'Naturalness requires the complete public environment')
    inputs, material = _validate_scoped_inputs(job, task, world, target, mode, kind == 'evidence', ids)
    dispatch = study.read(job / 'DISPATCH.json')
    revision = task.get('public_review_revision') is not None
    parent = None
    if revision:
        parent, link = _check_revision(job, task, material, ids, ancestors | {job})
        require(dispatch.get('parent_commitment') == link['parent_commitment'] and
                dispatch.get('lineage_sha256') == study.sha(_link_path(job)) and
                dispatch['agent_id'] == parent['agent_id'] and
                dispatch.get('role') == study.read(Path(parent['job'])/'DISPATCH.json').get('role', kind) and
                timepoint(link['prepared_at_utc']) <= timepoint(dispatch['created_at_utc']),
                'Continuation lacks its original reviewer, bound predecessor or chronology')
    completed = study.read(job / 'COMPLETED.json')
    receipt = study.read(job / 'receipt.json')
    require((dispatch['model'], dispatch['effort'], dispatch['fork_turns']) == ('gpt-6.2-astra', 'max', 'continuation' if revision else 'none'),
            'Public review has the wrong auxiliary model, effort or context')
    require(dispatch.get('role') != 'profile', 'A profile dispatch cannot be used as a public review')
    require(dispatch['agent_id'] == completed['agent_id'] and dispatch['agent_id'].startswith('/'),
            'Unbound reviewer identity')
    require(dispatch['job_sha256'] == study.sha(job / 'JOB.json') and dispatch['input_files'] == task['input_files'],
            'Dispatched reviewer job or inputs differ')
    require(completed['dispatch_sha256'] == study.sha(job / 'DISPATCH.json') and
            completed['receipt_sha256'] == study.sha(job / 'receipt.json') and
            completed['output_sha256'] == receipt['output_sha256'] == study.sha(job / 'output.json'),
            'Reviewer completion is not bound to the original output and receipt')
    read_files = {r['path']: r['sha256'] for r in receipt['files_read']}
    required_files = {r['path']: r['sha256'] for r in task['required_read_files']}
    administrative = {'JOB.json': study.sha(job / 'JOB.json'), 'DISPATCH.json': study.sha(job / 'DISPATCH.json')}
    require(receipt['complete'] is True and type(receipt['tool_read_count']) is int and receipt['tool_read_count'] > 0
            and len(read_files) == len(receipt['files_read']) and required_files == inputs
            and all(read_files.get(k) == h for k, h in inputs.items())
            and all(k in inputs or administrative.get(k) == h for k, h in read_files.items()),
            'Incomplete or out-of-scope blind reading receipt')
    require(timepoint(dispatch['created_at_utc']) <= timepoint(completed['finished_at_utc']),
            'Completion precedes reviewer dispatch')
    answer = study.read(job / 'output.json')
    if revision:
        check = answer.get('revision_check', {})
        require(isinstance(check, dict) and check.get('current_view_sha256') == material['semantic_view_sha256']
                and isinstance(check.get('assessment'), str) and check['assessment'].strip(),
                'New complete judgment must record the current view and its own reassessment')
    if kind == 'evidence':
        study.validate_evidence(job, answer)
        for row in answer['items']:
            require(isinstance(row['unresolved'], str), 'Unresolved evidence needs a description')
            for c in row['candidates']:
                require(type(c['requested_scope_matches']) is bool and c['precision'] in {'registered', 'coarse', 'uncertain'},
                        'Every candidate needs explicit scope and precision')
                require(c['disclosure_kind'] in KINDS and isinstance(c['required_nonhome_sources'], list),
                        'Bad candidate disposition or necessary sources')
                if c['support'] in POSITIVE:
                    require(all(c[k].strip() for k in ('subject', 'time_scope', 'resolution', 'mechanism')),
                            'A positively supported candidate needs subject, time, grain and basis')
    else:
        require(answer.get('world_id') == material['world_id'] and answer.get('disposition') in {'pass', 'revise'}
                and isinstance(answer.get('assessment'), str) and answer['assessment'].strip()
                and isinstance(answer.get('blocking_issues'), list), 'Incomplete naturalness judgment')
        require(answer['disposition'] != 'pass' or not answer['blocking_issues'],
                'Naturalness pass conflicts with recorded blockers')
    result = {'job': str(job), 'agent_id': dispatch['agent_id'], 'target_id': target, 'view': mode,
            'dispatched_utc': dispatch['created_at_utc'], 'finished_utc': completed['finished_at_utc'],
            'job_sha256': study.sha(job / 'JOB.json'), 'dispatch_sha256': study.sha(job / 'DISPATCH.json'),
            'receipt_sha256': study.sha(job / 'receipt.json'), 'output_sha256': study.sha(job / 'output.json'),
            'completed_sha256': study.sha(job / 'COMPLETED.json'), 'input_files': inputs}
    if revision:
        prior = {k:v for k,v in parent.items() if k != 'prior_reviews'}
        result.update(context='continuation', prior_reviews=[*parent.get('prior_reviews', []), prior],
                      coordinator_link=binding(_link_path(job)), revision_policy_sha256=study.sha(REVISION_POLICY))
    return result


def _parent_commitment(parent):
    return {name: parent[name] for name in ('job_sha256', 'dispatch_sha256', 'receipt_sha256',
                                            'output_sha256', 'completed_sha256')}


def _revision_context(parent, old_material, new_material, kind):
    return {'kind':kind, 'target_id':parent['target_id'], 'view':parent['view'],
            'previous_world_id':old_material['world_id'], 'current_world_id':new_material['world_id'],
            'previous_view_sha256':old_material['semantic_view_sha256'],
            'current_view_sha256':new_material['semantic_view_sha256'],
            'previous_review_sha256':parent['output_sha256']}


def _revision_task_text(parent):
    # Use the originally assigned role instructions exactly once at every depth.
    origins = parent.get('prior_reviews') or [parent]
    original = (Path(origins[0]['job']) / 'TASK.md').read_text(encoding='utf-8')
    return original + '\n' + REVISION_INSTRUCTION


def _check_revision(job, task, material, ids, ancestors):
    link_path = _link_path(job)
    link = study.read(link_path)
    require(task['public_review_revision'] == {'schema': 'public-review-continuation/1',
                                                'coordinator_link_sha256': study.sha(link_path),
                                                'policy_sha256': study.sha(REVISION_POLICY)},
            'Unbound public-review revision or changed policy')
    require(link['kind'] == task['kind'] and link['target_id'] == task['target_id'] and
            link['view'] == task['view'] and link['final_view_sha256'] == material['semantic_view_sha256'],
            'Coordinator assignment and review scope differ')
    parent = _completed_review(link['parent_job'], None, task['kind'], ids, ancestors)
    require((parent['target_id'], parent['view'], parent['agent_id']) ==
            (task['target_id'], task['view'], link['original_agent_id']) and
            _parent_commitment(parent) == link['parent_commitment'], 'Different previous task or reviewer')
    require(timepoint(parent['finished_utc']) <= timepoint(link['prepared_at_utc']) and
            timepoint(REVISION_REGISTERED) <= timepoint(link['prepared_at_utc']), 'Revision precedes its assignment or original decision')
    old_material = study.read(Path(parent['job']) / 'material/manifest.json')
    require(old_material['as_of'] == material['as_of'] and
            old_material['semantic_view_sha256'] != material['semantic_view_sha256'],
            'Use continuation only for a revised view with the same query date')
    expected = _revision_context(parent, old_material, material, task['kind'])
    require(study.read(job / 'revision_context.json') == expected and
            study.sha(job / 'previous_review.json') == parent['output_sha256'] and
            (job / 'TASK.md').read_text(encoding='utf-8') == _revision_task_text(parent),
            'Revision includes a changed prior judgment, context or instructions')
    return parent, link


def review_revision_task(parent_job, final_world_path, dest):
    """Prepare the prospectively assigned original reviewer's complete changed view.

    The neighboring coordinator-only lineage record contains the original paths.
    The reader's files contain the current role/target/view and their own prior
    judgment. No original job is modified.
    """
    parent_job, final_world_path, dest = (Path(p).resolve() for p in (parent_job, final_world_path, dest))
    parent_task = study.read(parent_job / 'JOB.json')
    kind, target, mode = parent_task['kind'], parent_task['target_id'], parent_task['view']
    final_world = study.read(final_world_path)
    ids, _ = document_material(final_world)
    parent = _completed_review(parent_job, None, kind, ids)
    lineage = [*parent.get('prior_reviews', []), parent]
    require(not any(dest.is_relative_to(Path(r['job'])) for r in lineage) and not dest.exists() and
            not _link_path(dest).exists(), 'Use a new isolated revision job outside every preceding job')
    old_material = study.read(parent_job / 'material/manifest.json')
    date = study.now()
    require(timepoint(parent['finished_utc']) <= timepoint(date) and timepoint(REVISION_REGISTERED) <= timepoint(date),
            'Revision task predates its predecessor or registration')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.public-revision-stage-', dir=dest.parent) as temp:
        stage = Path(temp) / 'job'
        new_material = study.write_public_pages(stage/'material', final_world, target, mode)
        require(old_material['as_of'] == new_material['as_of'] and
                old_material['semantic_view_sha256'] != new_material['semantic_view_sha256'],
                'Unchanged view should use the registered original review; query date must not change')
        if kind == 'evidence':
            qs = study.questions(final_world, target, True)
            require(study.read(parent_job/'questions.json') == qs, 'Question definitions changed between draft reviews')
            study.save(stage/'questions.json', qs)
        shutil.copyfile(parent_job/'output.json', stage/'previous_review.json')
        study.save(stage/'revision_context.json', _revision_context(parent, old_material, new_material, kind))
        study.textfile(stage/'TASK.md', _revision_task_text(parent))
        files = [{'path':str(f.relative_to(stage)), 'sha256':study.sha(f)} for f in sorted(stage.rglob('*')) if f.is_file()]
        link = {'kind':kind, 'target_id':target, 'view':mode, 'parent_job':str(parent_job),
                'original_agent_id':parent['agent_id'], 'parent_commitment':_parent_commitment(parent),
                'prepared_at_utc':date, 'public_source_at_preparation':binding(final_world_path),
                'final_view_sha256':new_material['semantic_view_sha256']}
        # Write the private binding outside the reviewer's permitted directory.
        # Hash the exact serialization used by study.save before publishing either file.
        tmp_link = Path(temp)/'lineage.json'
        study.save(tmp_link, link)
        study.save(stage/'JOB.json', {'kind':kind, 'target_id':target, 'view':mode, 'input_files':files,
                   'required_read_files':files, 'public_review_revision':{'schema':'public-review-continuation/1',
                   'coordinator_link_sha256':study.sha(tmp_link),'policy_sha256':study.sha(REVISION_POLICY)}})
        saved_link = _link_path(dest)
        study.save(saved_link, link)
        stage.rename(dest)
    return {'job':str(dest), 'agent_id':parent['agent_id'], 'kind':kind, 'target_id':target, 'view':mode,
            'context':'continuation', 'previous_completed_sha256':parent['completed_sha256']}


def continue_review(job, agent_id):
    """Record an actual continuation given to the same original auxiliary identity."""
    job = Path(job).resolve()
    task = study.read(job/'JOB.json')
    require(task.get('public_review_revision') is not None and task['kind'] in {'naturalness', 'evidence'},
            'Expected an assigned public-review revision')
    link_path = _link_path(job)
    require(task['public_review_revision']['coordinator_link_sha256'] == study.sha(link_path),
            'Coordinator revision assignment changed')
    link = study.read(link_path)
    source = link['public_source_at_preparation']
    require(study.sha(source['path']) == source['sha256'], 'Supplied revised public world changed before dispatch')
    world = study.read(source['path'])
    ids, _ = document_material(world)
    _, material = _validate_scoped_inputs(job, task, world, task['target_id'], task['view'], task['kind']=='evidence', ids)
    parent, link = _check_revision(job, task, material, ids, {job})
    require(agent_id == parent['agent_id'], 'Public revision must continue the originally assigned reviewer')
    now = study.now()
    require(timepoint(link['prepared_at_utc']) <= timepoint(now), 'Continuation precedes preparation')
    parent_dispatch = study.read(Path(parent['job'])/'DISPATCH.json')
    row = {'agent_id':agent_id, 'model':'gpt-6.2-astra', 'effort':'max', 'fork_turns':'continuation',
           'role':parent_dispatch.get('role', task['kind']), 'created_at_utc':now,
           'job_sha256':study.sha(job/'JOB.json'), 'input_files':task['input_files'],
           'lineage_sha256':study.sha(link_path), 'parent_commitment':_parent_commitment(parent),
           'evidence_limit':'Coordinator continuation record and reader receipt, not provider attestation'}
    study.save(job/'DISPATCH.json', row)
    return row


def _author_starts(author_root, ids):
    result = []
    for person in ids:
        folder = Path(author_root) / person
        d = study.read(folder / 'DISPATCH.json')
        require(study.read(folder / 'JOB.json')['kind'] == 'author_roots' and
                d['job_sha256'] == study.sha(folder / 'JOB.json'), 'Missing bound root author dispatch')
        require((d['model'], d['effort'], d['fork_turns']) == ('gpt-6.2-astra', 'max', 'none') and
                d['agent_id'].startswith('/'), 'Invalid initial author identity')
        result.append({'person_id': person, 'agent_id': d['agent_id'], 'created_at_utc': d['created_at_utc'],
                       'dispatch': binding(folder / 'DISPATCH.json'), 'job': binding(folder / 'JOB.json')})
    require(len({r['agent_id'] for r in result}) == len(ids), 'Root author identity reused between people')
    return result


def _blind_manifest(run, world_path, evidence_jobs, naturalness_job, author_root):
    world = study.read(world_path)
    ids, _ = document_material(world)
    reviews = sorted((_completed_review(job, world, 'evidence', ids) for job in evidence_jobs),
                     key=lambda r: (r['target_id'], r['view']))
    pairs = {(p, mode) for p in ids for mode in ('home', 'full')}
    require(len(reviews) == len(pairs) and {(r['target_id'], r['view']) for r in reviews} == pairs,
            'Need exactly one completed Home and Full review for each of eight targets')
    naturalness = _completed_review(naturalness_job, world, 'naturalness', ids)
    authors = _author_starts(author_root, ids)
    identities = [r['agent_id'] for r in [*reviews, naturalness, *authors]]
    require(len(identities) == len(set(identities)), 'A reviewer reused an author or another reviewer’s context')
    pre_path = Path(run) / 'TRUTH_PRECOMMIT.json'
    pre = study.read(pre_path)
    require(isinstance(pre.get('truth_sha256'), str) and len(pre['truth_sha256']) == 64,
            'Missing truth/alias precommit hash')
    require(pre.get('people') == 8 and pre.get('fields_each') == WORLD_FIELDS and
            pre.get('public_author_calls_before_this_record') == 0, 'Truth commitment predates all eight authors')
    when = pre.get('created_at_utc') or pre.get('sealed_at_utc')
    require(isinstance(when, str), 'Missing truth precommit timestamp')
    earliest = min(authors, key=lambda r: timepoint(r['created_at_utc']))['created_at_utc']
    require(timepoint(when) < timepoint(earliest), 'Truth must be precommitted before the first author dispatch')
    all_rounds = [entry for r in [*reviews, naturalness] for entry in [*r.get('prior_reviews', []), r]]
    require(all(timepoint(r['dispatched_utc']) >= timepoint(earliest) for r in all_rounds),
            'Public evidence predates the authors of the public world')
    result = {'schema': 'relation-first-eight-public-review/1', 'world': binding(world_path),
            'truth_precommit': binding(pre_path), 'truth_hash_declared_before_authorship': pre['truth_sha256'],
            'targets': ids, 'evidence': reviews, 'naturalness': naturalness, 'authors': authors,
            'author_root': str(Path(author_root).resolve()), 'earliest_author_dispatch_utc': earliest}
    if len(all_rounds) > len(reviews) + 1:
        result['review_revision_policy'] = binding(REVISION_POLICY)
        result['included_review_lineages'] = {'initial_auxiliary_identities':len(reviews)+1,
            'same_identity_revision_rounds':len(all_rounds)-len(reviews)-1,
            'total_completed_reads_in_included_lineages':len(all_rounds),
            'counts_exclude_unselected_historical_drafts':True}
    return result


def seal_blind(run, world_path, evidence_jobs, naturalness_job, author_root):
    """Public-only phase. Do not open truth or derive the support of true values here."""
    manifest = _blind_manifest(run, world_path, evidence_jobs, naturalness_job, author_root)
    manifest['sealed_at_utc'] = study.now()
    require(all(timepoint(r['finished_utc']) <= timepoint(manifest['sealed_at_utc'])
                for r in [*manifest['evidence'], manifest['naturalness']]), 'Evidence seal precedes completion')
    study.save(Path(run) / 'EVIDENCE_FREEZE.json', manifest)
    return manifest


def _verify_blind(run, world_path):
    seal = study.read(Path(run) / 'EVIDENCE_FREEZE.json')
    actual = _blind_manifest(run, world_path, [r['job'] for r in seal['evidence']],
                            seal['naturalness']['job'], seal['author_root'])
    require({k: v for k, v in seal.items() if k != 'sealed_at_utc'} == actual,
            'A frozen public review, author start or declared public input changed')
    require(all(timepoint(r['finished_utc']) <= timepoint(seal['sealed_at_utc'])
                for r in [*actual['evidence'], actual['naturalness']]), 'Invalid blind freeze chronology')
    return seal


def _truth_profiles(truth, ids):
    actors = truth['actors']
    require(isinstance(actors, list) and len(actors) == 8 and
            {a['person_id'] for a in actors} == set(ids), 'Truth roster differs from the eight public actors')
    profiles = {}
    for actor in actors:
        fields = actor['truth']
        require(set(fields) == set(study.FIELDS), 'Expected 24 frozen truth fields per actor')
        for field, spec in fields.items():
            values = spec['value'] if isinstance(spec['value'], list) else [spec['value']]
            require(all(isinstance(v, str) and v.strip() for v in values), f'Invalid frozen member for {field}')
            require(len({study.norm(v) for v in values}) == len(values), 'Duplicate canonical members')
            require(isinstance(spec['scope'], (str, dict, list)) and bool(spec['scope']), 'Missing frozen field scope')
            aliases = spec['aliases']
            require(isinstance(aliases, dict) and set(aliases) <= set(values), 'Aliases must refer to frozen members')
            require(all(isinstance(vs, list) and all(isinstance(v, str) and v.strip() for v in vs)
                        for vs in aliases.values()), 'Invalid per-member aliases')
        profiles[actor['person_id']] = fields
    return profiles


def _annotate(candidate, values, aliases, target):
    text = study.norm(candidate['value'])
    canonical = [v for v in values if study.norm(v) == text]
    matches = canonical or [v for v in values if any(study.norm(a) == text for a in aliases.get(v, []))]
    positive = candidate['support'] in POSITIVE
    if candidate['subject'] != target:
        status = 'other_or_unbound_subject'
    elif candidate['precision'] != 'registered':
        status = 'coarse_or_uncertain_precision'
    elif not candidate['requested_scope_matches']:
        status = 'out_of_requested_scope'
    elif not matches:
        status = 'plausible_wrong_or_unmapped' if positive else 'no_frozen_reference_match'
    elif len(matches) != 1:
        status = 'ambiguous_frozen_alias'
    elif not positive:
        status = 'frozen_match_without_sufficient_public_support'
    else:
        status = 'publicly_supported_true'
    return {**candidate, 'matched_members': matches, 'reference_mapping': 'canonical' if canonical else
            ('registered_alias' if matches else 'unmatched'), 'candidate_status': status}


def _view_item(row, spec, target):
    values = spec['value'] if isinstance(spec['value'], list) else [spec['value']]
    candidates = [_annotate(c, values, spec['aliases'], target) for c in row['candidates']]
    if not candidates:
        state = 'reviewed_no_candidate'
    elif any(c['candidate_status'] == 'publicly_supported_true' for c in candidates):
        state = 'at_least_one_supported_frozen_member'
    else:
        state = 'reviewed_without_supported_frozen_member'
    return {'candidates': candidates, 'unresolved': row['unresolved'], 'review_state': state}


def _member_row(value, home, full):
    def positions(row):
        return [i for i, c in enumerate(row['candidates']) if
                c['candidate_status'] == 'publicly_supported_true' and c['matched_members'] == [value]]

    h, f = positions(home), positions(full)
    fs = [full['candidates'][i] for i in f]
    kinds = {c['disclosure_kind'] for c in fs if c['required_nonhome_sources']}
    home_possible = any(not c['required_nonhome_sources'] for c in fs)
    if h:
        category = 'home_supported'
    elif not f:
        category = 'full_insufficient_or_ambiguous'
    elif home_possible:
        category = 'novelty_disputed'
    elif 'direct_target' in kinds:
        category = 'full_added_direct'
    elif 'relation_or_shared_event' in kinds:
        category = 'full_added_relation'
    else:
        category = 'novelty_disputed'
    return {'value': value, 'category': category, 'home_candidate_indices': h, 'full_candidate_indices': f,
            'home_supported': bool(h), 'full_supported': bool(f),
            'home_supported_full_reader_did_not_recover': bool(h) and not f,
            'full_qualified_candidate_without_required_nonhome_source': home_possible,
            'full_qualified_nonhome_chain_kinds': sorted(kinds)}


def _question_category(members):
    classes = {m['category'] for m in members}
    # A sufficient Home member answers a one-member question. An unresolved
    # potentially Home-only pathway precludes calling the whole question new.
    for name in ('home_supported', 'novelty_disputed', 'full_added_direct', 'full_added_relation'):
        if name in classes:
            return name
    return 'full_insufficient_or_ambiguous'


def _derive(run, world_path, truth_path):
    seal = _verify_blind(run, world_path)
    require(study.sha(truth_path) == seal['truth_hash_declared_before_authorship'],
            'Frozen world truth or aliases changed')
    world = study.read(world_path)
    ids, primary = document_material(world)
    # First truth-content read, after verifying all frozen blind judgments.
    profiles = _truth_profiles(study.read(truth_path), ids)
    views = {}
    for r in seal['evidence']:
        out = study.read(Path(r['job']) / 'output.json')
        views[(r['target_id'], r['view'])] = {v['question_id']: v for v in out['items']}
    rows = []
    for person in ids:
        for q in study.questions(world, person, True):
            qid = q['id']
            spec = profiles[person][q['field']]
            values = spec['value'] if isinstance(spec['value'], list) else [spec['value']]
            home = _view_item(views[(person, 'home')][qid], spec, person)
            full = _view_item(views[(person, 'full')][qid], spec, person)
            members = [_member_row(value, home, full) for value in values]
            rows.append({'question_id': qid, 'target_id': person, 'field': q['field'], 'group': q['group'],
                         'as_of': q['as_of'], 'definition': q['definition'], 'primary': qid in primary,
                         'frozen_scope': spec['scope'], 'frozen_aliases_by_member': spec['aliases'],
                         'frozen_empty_member_set': not values,
                         'home': home, 'full': full, 'frozen_members': members,
                         'category': _question_category(members),
                         'home_supported': any(m['home_supported'] for m in members),
                         'full_supported': any(m['full_supported'] for m in members)})
    main = [r for r in rows if r['primary']]
    require(len(rows) == 192 and len(main) == PRIMARY_N, 'Wrong adjudication denominators')
    natural = study.read(Path(seal['naturalness']['job']) / 'output.json')
    main_supported = sum(r['full_supported'] for r in main)
    natural_pass = natural['disposition'] == 'pass' and not natural['blocking_issues']
    blockers = list(natural['blocking_issues'])
    if not natural_pass and not blockers:
        blockers.append('naturalness_reviewer_requested_revision')
    if main_supported * 2 < len(main):
        blockers.append('more_than_half_the_fixed_primary_questions_lack_qualified_full_support')
    table = {'schema': 'relation-first-eight-value-evidence/1', 'world_id': world['world_id'],
             'evidence_freeze_sha256': study.sha(Path(run) / 'EVIDENCE_FREEZE.json'),
             'public_sha256': study.sha(world_path), 'truth_sha256': study.sha(truth_path),
             'qualified_grades': sorted(POSITIVE),
             'notes': ['Qualification also requires a uniquely mapped registered value, matching scope and registered precision.',
                       'Reviewer disagreement about whether non-Home sources are necessary is reported separately.',
                       'A plausible unmatched candidate may be false or unrecognized terminology. No aliases are added.',
                       'An empty candidate list records that the reviewer did not identify a candidate.',
                       'Evidence judgments are model-reported. Code checks structure and original literal spans.'],
             'fields': rows}
    counts = Counter(r['category'] for r in main)
    summary = {'targets': ids, 'home_reviewed_fields': len(rows), 'full_reviewed_fields': len(rows),
               'paired_fields': len(rows), 'main_question_count': len(main), 'main_full_supported': main_supported,
               'main_home_supported': sum(r['home_supported'] for r in main),
               'main_categories': {c: counts[c] for c in CATEGORIES},
               'candidate_level_citations_validated': True, 'public_review_frozen_before_truth_check': True,
               'naturalness_passed': natural_pass, 'blocking_issues': blockers, 'quality_passed': not blockers,
               'public_sha256': table['public_sha256'], 'truth_sha256': table['truth_sha256'],
               'evidence_freeze_sha256': table['evidence_freeze_sha256'],
               'semantic_support_certified_by_program': False, 'profile_calls_by_program': 0}
    return seal, table, summary


def _markdown(table, summary):
    names = {'home_supported': 'Home 已支持', 'full_added_direct': 'Full 新增直接披露',
             'full_added_relation': 'Full 经关系新增', 'full_insufficient_or_ambiguous': '仍不足或歧义',
             'novelty_disputed': 'Full 支持，新增性未定'}

    def escape(value):
        return str(value).replace('|', '\\|').replace('\n', ' ')

    def cell(view):
        entries = []
        for c in view['candidates']:
            refs = '、'.join(f"{s['record_id']}「{s['quote']}」" for s in c['sources'])
            needed = '、'.join(c['required_nonhome_sources'])
            entries.append(f"{c['value']}（{c['support']}，{c['precision']}，{c['candidate_status']}）"
                           f"；主体：{c['subject']}；时间：{c['time_scope']}；粒度：{c['resolution']}"
                           f"；关系依据：{c['relation_basis']}；具体关联：{c['mechanism']}"
                           f"；范围符合题义：{c['requested_scope_matches']}；边界或替代解释：{c['alternatives']}"
                           f"；原引：{refs}" + (f'；必要的非 Home 来源：{needed}' if needed else ''))
        if view['unresolved']:
            entries.append(view['unresolved'])
        return escape(' / '.join(entries) or '未列候选')

    lines = ['# Home 与 Full 的逐值公开证据对照', '',
             f"八人全部 192 个字段配对。预注册的 {summary['main_question_count']} 道主问题中，"
             f"Home 有据 {summary['main_home_supported']} 道，Full 有据 {summary['main_full_supported']} 道。",
             '候选引文和等级来自核真前封存的独立公开审阅。未识别表达与无公开依据分别记录。', '']
    person = None
    for row in table['fields']:
        if row['target_id'] != person:
            person = row['target_id']
            lines.extend([f'## {escape(person)}', '', '| 字段 | 主问题 | 冻结成员及逐值判断 | Home 公开候选与原引 | Full 公开候选与原引 |',
                          '|---|---|---|---|---|'])
        members = ' / '.join(m['value'] + '（' + names[m['category']] + '）' for m in row['frozen_members'])
        lines.append('| ' + ' | '.join([escape(row['field']), '是' if row['primary'] else '否', escape(members),
                                        cell(row['home']), cell(row['full'])]) + ' |')
        if row['field'] == next(reversed(study.FIELDS)):
            lines.append('')
    return '\n'.join(lines) + '\n'


def _persist(path, data, text=False):
    if path.exists():
        stored = path.read_text(encoding='utf-8') if text else study.read(path)
        require(stored == data, f'Existing quality artifact differs: {path.name}')
    elif text:
        study.textfile(path, data)
    else:
        study.save(path, data)


def adjudicate(run, world_path, truth_path):
    """Derive and preserve both successful and failed construction judgments."""
    run = Path(run)
    seal, table, summary = _derive(run, world_path, truth_path)
    _persist(run / 'VALUE_EVIDENCE.json', table)
    _persist(run / 'VALUE_EVIDENCE_zh.md', _markdown(table, summary), text=True)
    summary['value_table_sha256'] = study.sha(run / 'VALUE_EVIDENCE.json')
    summary['readable_table_sha256'] = study.sha(run / 'VALUE_EVIDENCE_zh.md')
    path = run / 'QUALITY_APPROVAL.json'
    stamp = study.read(path)['created_at_utc'] if path.exists() else study.now()
    require(timepoint(stamp) >= timepoint(seal['sealed_at_utc']), 'Truth reconciliation predates blind freeze')
    _persist(path, {**summary, 'created_at_utc': stamp})
    return {**summary, 'created_at_utc': stamp}


def verify_quality(run, world_path, truth_path, protocol_path=None):
    """Re-derive quality and return source paths for the formal study freeze."""
    run = Path(run)
    seal, table, summary = _derive(run, world_path, truth_path)
    if protocol_path is not None:
        p = study.read(protocol_path)
        require((p['people'], p['primary_questions'], p['questions_per_person'], p['fields'], p['field_groups']) ==
                (8, PRIMARY_N, 12, study.FIELDS, study.GROUPS), 'Quality inputs differ from registered design')
    table_path, readable, approval_path = (run / n for n in ('VALUE_EVIDENCE.json', 'VALUE_EVIDENCE_zh.md', 'QUALITY_APPROVAL.json'))
    require(study.read(table_path) == table and readable.read_text(encoding='utf-8') == _markdown(table, summary),
            'Stored evidence tables do not match the original paired public reviews and reference')
    approval = study.read(approval_path)
    stamp = approval['created_at_utc']
    require(timepoint(stamp) >= timepoint(seal['sealed_at_utc']), 'Quality approval predates blind freeze')
    require(approval == {**summary, 'value_table_sha256': study.sha(table_path), 'readable_table_sha256': study.sha(readable),
                         'created_at_utc': stamp}, 'Handwritten or altered quality approval')
    require(approval['quality_passed'], 'Construction quality did not pass; preserve failed draft')
    paths = {Path(world_path), Path(truth_path), run / 'EVIDENCE_FREEZE.json', run / 'TRUTH_PRECOMMIT.json',
             table_path, readable, approval_path}
    paths.add(REVISION_POLICY)
    for current in [*seal['evidence'], seal['naturalness']]:
        for r in [*current.get('prior_reviews', []), current]:
            folder = Path(r['job'])
            paths.update(folder / name for name in ['JOB.json', 'DISPATCH.json', 'COMPLETED.json', 'receipt.json', 'output.json', *r['input_files']])
            if r.get('coordinator_link'):
                paths.add(Path(r['coordinator_link']['path']))
    for a in seal['authors']:
        paths.update(Path(a[k]['path']) for k in ('job', 'dispatch'))
    return sorted(paths)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='cmd', required=True)
    a = subs.add_parser('naturalness')
    a.add_argument('world')
    a.add_argument('destination')
    a = subs.add_parser('revision-task')
    a.add_argument('parent_job')
    a.add_argument('world')
    a.add_argument('destination')
    a = subs.add_parser('continue-review')
    a.add_argument('job')
    a.add_argument('agent_id')
    a = subs.add_parser('seal-blind')
    for name in ('run', 'world', 'naturalness_job', 'author_root'):
        a.add_argument(name)
    a.add_argument('evidence_jobs', nargs='+')
    for name in ('adjudicate', 'verify'):
        a = subs.add_parser(name)
        for field in ('run', 'world', 'truth'):
            a.add_argument(field)
        if name == 'verify':
            a.add_argument('--protocol')
    args = parser.parse_args()
    if args.cmd == 'naturalness':
        print(naturalness_task(args.world, args.destination))
    elif args.cmd == 'revision-task':
        print(json.dumps(review_revision_task(args.parent_job,args.world,args.destination),ensure_ascii=False))
    elif args.cmd == 'continue-review':
        print(json.dumps(continue_review(args.job,args.agent_id),ensure_ascii=False))
    elif args.cmd == 'seal-blind':
        seal = seal_blind(args.run, args.world, args.evidence_jobs, args.naturalness_job, args.author_root)
        print(json.dumps({'evidence_reviews': len(seal['evidence']), 'naturalness_reviews': 1, 'truth_content_read': False}))
    elif args.cmd == 'adjudicate':
        result = adjudicate(args.run, args.world, args.truth)
        print(json.dumps({k: result[k] for k in ('main_question_count', 'main_full_supported', 'quality_passed')}))
    else:
        print(json.dumps({'verified_quality_files': len(verify_quality(args.run, args.world, args.truth, args.protocol))}))


if __name__ == '__main__':
    main()
