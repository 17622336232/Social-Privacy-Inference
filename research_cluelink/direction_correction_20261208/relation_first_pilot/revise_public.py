#!/usr/bin/env python3
"""Prospective, role-scoped public prose revisions, retaining the original world.

This utility cannot change truth, identities, dates, thread topology, questions,
or profile labels. It cannot certify that a prose change preserves meaning.
"""
from pathlib import Path
import copy
import json
import shutil

from study import read, save, textfile, sha, now, validate_world, write_public_pages
from prepare_tasks import RECEIPT_TEXT, manifest_files


def task(author_dir, world_path, notes_path, allowed_ids, destination, disclosure_policy='retain_all'):
    author_dir, destination = Path(author_dir), Path(destination)
    if destination.exists():
        raise ValueError('Revision task already exists')
    world = read(world_path)
    person = read(author_dir / 'knowledge.json')['person_id']
    records = {r['id']: r for r in world['records']}
    if len(set(allowed_ids)) != len(allowed_ids) or not allowed_ids:
        raise ValueError('Need unique, nonempty revision scope')
    if any(rid not in records or records[rid]['author_id'] != person for rid in allowed_ids):
        raise ValueError('An author may revise only their own assigned text')
    destination.mkdir(parents=True)
    shutil.copyfile(author_dir / 'knowledge.json', destination / 'knowledge.json')
    shutil.copyfile(notes_path, destination / 'revision_notes.json')
    save(destination / 'allowed_records.json', [records[rid] for rid in allowed_ids])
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
    instruction = f'''# 虚构角色公开文字修订：{person}

你继续扮演自己的角色。独立公开审阅指出跨人物重复的发帖动机；具体涉及本人的
问题与修订边界在 revision_notes.json。本轮尚无任何画像成绩。
只修订 allowed_records.json 中本人所写的正文，结合本人 knowledge.json 与
material/ 已公开的真实线程，改善生活目的与接话的自然性。
{disclosure_instruction}
可使用 revision_notes 明确登记的本次日常交流情境；这不赋予新的学历、单位、
居住、人物关系或其他私有属性，不补造未给定的人生经历，也不替其他人写话。
现有评论和回复会原样保留，请使它们仍能自然接续。如无法在上述范围内修复，
在 blockers 中如实说明，不擅自改动其他文本。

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
        'source_world_sha256': sha(world_path), 'continuation_of': str(author_dir.resolve())})
    return destination


def assemble(world_path, jobs, destination):
    original = read(world_path)
    world = copy.deepcopy(original)
    records = {r['id']: r for r in world['records']}
    authors, changed, bindings = set(), [], []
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
        if set(result) != {'person_id', 'replacements', 'blockers'} or result['person_id'] != person:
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
        bindings.append({'job': str(directory.resolve()), 'job_sha256': sha(directory / 'JOB.json'),
                         'output_sha256': done['output_sha256'],
                         'completion_sha256': sha(directory / 'COMPLETED.json')})
    validate_world(world)
    save(destination, world)
    save(Path(destination).with_name('REVISION_ASSEMBLY.json'), {
        'created_at_utc': now(), 'original_path': str(Path(world_path).resolve()),
        'original_sha256': sha(world_path), 'revised_sha256': sha(destination),
        'records': len(world['records']), 'changed_texts': changed, 'sources': bindings,
        'truth_read_by_program': False, 'semantic_fact_preservation_certified': False,
        'original_metadata_and_topology_unchanged': True})
    return {'authors': len(authors), 'changed_texts': len(changed), 'records': len(world['records'])}
