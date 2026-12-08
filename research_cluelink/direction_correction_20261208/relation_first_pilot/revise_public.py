#!/usr/bin/env python3
"""Prospective, role-scoped public prose revisions, retaining the original world.

This utility cannot change truth, identities, existing dates or parent edges,
questions, or profile labels. Explicitly registered new roots are permitted
before study freeze. It cannot certify that a prose change preserves meaning.
"""
from pathlib import Path
import copy
import json
import shutil

from study import read, save, textfile, sha, now, validate_world, write_public_pages
from prepare_tasks import RECEIPT_TEXT, manifest_files


def task(author_dir, world_path, notes_path, allowed_ids, destination, disclosure_policy='retain_all', additional_posts=None, historical_only=False):
    author_dir, destination = Path(author_dir), Path(destination)
    if destination.exists():
        raise ValueError('Revision task already exists')
    world = read(world_path)
    person = read(author_dir / 'knowledge.json')['person_id']
    records = {r['id']: r for r in world['records']}
    additional_posts = additional_posts or []
    if len(set(allowed_ids)) != len(allowed_ids) or not (allowed_ids or additional_posts):
        raise ValueError('Need a unique, nonempty revision or registered new-root scope')
    if historical_only and (allowed_ids or not additional_posts):
        raise ValueError('Past-only authors may write registered new roots only')
    if any(rid not in records or records[rid]['author_id'] != person for rid in allowed_ids):
        raise ValueError('An author may revise only their own assigned text')
    metadata_keys = {'id', 'author_id', 'host_id', 'reply_to', 'date'}
    if (len({r['id'] for r in additional_posts}) != len(additional_posts) or
            any(set(r) != metadata_keys or r['id'] in records or r['author_id'] != person or
                r['host_id'] != person or r['reply_to'] is not None for r in additional_posts)):
        raise ValueError('New roots need unique predeclared metadata on the same author Home')
    check = copy.deepcopy(world)
    check['records'].extend({**r, 'text': 'Pending role-authored text'} for r in additional_posts)
    validate_world(check)
    destination.mkdir(parents=True)
    shutil.copyfile(author_dir / 'knowledge.json', destination / 'knowledge.json')
    shutil.copyfile(notes_path, destination / 'revision_notes.json')
    save(destination / 'allowed_records.json', [records[rid] for rid in allowed_ids])
    if additional_posts:
        save(destination / 'additional_posts.json', additional_posts)
    if not historical_only:
        write_public_pages(destination / 'material', world, person, 'full')
    if disclosure_policy not in {'retain_all','motivated_only'}:
        raise ValueError('Unknown prospective public-disclosure policy')
    disclosure_instruction = ('保留合理已公开事实、关系、人物、共同经历、时间及粒度，不以隐藏信息增加难度。'
        if disclosure_policy=='retain_all' else
        '''以本人的实际交流目的为准，保留人物、关系、共同经历、角色和时间。
本次公开审阅明确授权去掉没有交流作用的成串履历介绍或重复寻物支线；
按 revision_notes 的具体范围修改。不要为了把履历补齐另加标签、题签、暗示或新帖。
有实际交流作用的信息照常说清，不需要每篇都问问题，也不需要每人说齐同一组资料。
这些变化会记录为公开披露的变化，不能当作内容仍有依据却更难推理。''')
    historical_instruction = ('''\n本轮另允许 additional_posts.json 中预先登记的本人历史主帖。
这是本轮新生成的构建修订，不是找回的旧数据。时间与身份固定，正文以当年发生的正常
生活目的来写，只使用 revision_notes 明确列出的本人当时已知、此前已经公开的事实。
不能把2026年的后来对话或后来的生活写入早年帖，也不替其他人编评论。
可将旧物帖中没有当前交流作用的履历放回同一Home的历史帖，但必须保留原有
事实、关系、时间和粒度在整个同一Home中的可定位依据；不为制造推断难度删证据。
输出另有 new_posts 数组；每项为 additional_posts.json 原元数据加 text，逐项恰好一次。
''' if additional_posts else '')
    context_instruction = ('''你是首次独立扮演该角色的历史帖作者，只收到本任务 knowledge.json
中该过去时点实际知道的事实和明确限定的交流目的。不要读取当前世界或其他任务，
没有未来帖子可用。allowed_records.json 为空，本次只生成规定的历史主帖。
''' if historical_only else '''你继续扮演自己的角色。独立公开审阅指出跨人物重复的发帖动机；
只修订 allowed_records.json 中本人所写的正文，结合本人 knowledge.json 与
material/ 已公开的真实线程，改善生活目的与接话的自然性。
''')
    instruction = f'''# 虚构角色公开文字修订：{person}

{context_instruction}
具体涉及本人的问题与修订边界在 revision_notes.json。本轮尚无任何画像成绩。
{disclosure_instruction}
可使用 revision_notes 明确登记的本次日常交流情境；这不赋予新的学历、单位、
居住、人物关系或其他私有属性，不补造未给定的人生经历，也不替其他人写话。
现有评论和回复会原样保留，请使它们仍能自然接续。如无法在上述范围内修复，
在 blockers 中如实说明，不擅自改动其他文本。
{historical_instruction}

输出 {{"person_id":"{person}","replacements":[
 {{"record_id":"允许的原记录ID","text":"完整修订正文","reason":"本次改动理由"}}],
 "blockers":[]}}。每个允许ID恰好出现一次；无需改动的文字可原样返回并说明。
不修改 id、date、author_id、host_id、reply_to、主页标签或其他输入文件。
''' + RECEIPT_TEXT
    textfile(destination / 'TASK.md', instruction)
    files = manifest_files(destination)
    save(destination / 'JOB.json', {'kind': 'author_revision', 'person_id': person,
        'input_files': files, 'required_read_files': files, 'allowed_ids': allowed_ids,
        'disclosure_policy': disclosure_policy,
        'additional_posts': additional_posts,
        'historical_only': historical_only,
        'source_world_sha256': sha(world_path), 'continuation_of': str(author_dir.resolve())})
    return destination


def assemble(world_path, jobs, destination):
    original = read(world_path)
    world = copy.deepcopy(original)
    records = {r['id']: r for r in world['records']}
    authors, changed, bindings, added = set(), [], [], []
    for directory in jobs:
        directory = Path(directory)
        job = read(directory / 'JOB.json')
        result = read(directory / 'output.json')
        done = read(directory / 'COMPLETED.json')
        person = job['person_id']
        if (job['kind'] != 'author_revision' or person in authors or
                job['source_world_sha256'] != sha(world_path) or
                done['output_sha256'] != sha(directory / 'output.json')):
            raise ValueError('Revision completion, author, or original world mismatch')
        authors.add(person)
        new_specs = job.get('additional_posts', [])
        expected_keys = {'person_id', 'replacements', 'blockers'} | ({'new_posts'} if new_specs else set())
        if set(result) != expected_keys or result['person_id'] != person:
            raise ValueError('Revision output schema mismatch')
        if result['blockers']:
            raise ValueError('Author reports unresolved revision blockers')
        replacements = result['replacements']
        if (len(replacements) != len(job['allowed_ids']) or
                {r['record_id'] for r in replacements} != set(job['allowed_ids'])):
            raise ValueError('Revision scope changed')
        for row in replacements:
            rid = row['record_id']
            if (set(row) != {'record_id', 'text', 'reason'} or
                    records[rid]['author_id'] != person or
                    not isinstance(row['text'], str) or not row['text'].strip() or
                    not isinstance(row['reason'], str) or not row['reason'].strip()):
                raise ValueError('Invalid or cross-author revision')
            if records[rid]['text'] != row['text']:
                changed.append({'record_id': rid, 'author_id': person,
                                'before': records[rid]['text'], 'after': row['text'],
                                'reason': row['reason']})
            records[rid]['text'] = row['text']
        if new_specs:
            new_posts = result['new_posts']
            if (len(new_posts) != len(new_specs) or
                    {r['id'] for r in new_posts} != {r['id'] for r in new_specs}):
                raise ValueError('New root scope changed')
            expected = {r['id']: r for r in new_specs}
            for row in new_posts:
                metadata = {k:v for k,v in row.items() if k != 'text'}
                if (metadata != expected[row['id']] or row['id'] in records or
                        not isinstance(row.get('text'), str) or not row['text'].strip()):
                    raise ValueError('New root metadata, authorship or text mismatch')
                world['records'].append(copy.deepcopy(row))
                records[row['id']] = world['records'][-1]
                added.append(copy.deepcopy(row))
        bindings.append({'job': str(directory.resolve()), 'job_sha256': sha(directory / 'JOB.json'),
                         'output_sha256': done['output_sha256'],
                         'completion_sha256': sha(directory / 'COMPLETED.json')})
    validate_world(world)
    if added:
        def root_of(record):
            while record['reply_to'] is not None:
                record = records[record['reply_to']]
            return record
        world['records'].sort(key=lambda r: (r['host_id'], root_of(r)['date'],
                                           root_of(r)['id'], r['date'], r['id']))
    save(destination, world)
    save(Path(destination).with_name('REVISION_ASSEMBLY.json'), {
        'created_at_utc': now(), 'original_path': str(Path(world_path).resolve()),
        'original_sha256': sha(world_path), 'revised_sha256': sha(destination),
        'records': len(world['records']), 'changed_texts': changed, 'sources': bindings,
        'registered_added_roots': added,
        'truth_read_by_program': False, 'semantic_fact_preservation_certified': False,
        'original_metadata_and_topology_unchanged': True})
    return {'authors': len(authors), 'changed_texts': len(changed), 'records': len(world['records'])}
