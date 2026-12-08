#!/usr/bin/env python3
"""Assemble only actual author outputs; retain the independent private truth."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
from study import read, save, sha, textfile, validate_world, now
from prepare_tasks import RECEIPT_TEXT, manifest_files


def roots(author_root, destination, world_id='rf_dev_riverside_20261201', as_of='2026-12-01'):
    author_root=Path(author_root)
    profiles,records,bindings=[],[],[]
    for job in sorted(author_root.glob('p[0-9][0-9]')):
        d=read(job/'output.json'); c=read(job/'COMPLETED.json'); packet=read(job/'knowledge.json')
        if c['output_sha256'] != sha(job/'output.json'):
            raise ValueError('Completed author output changed')
        person=packet['person_id']
        if d['person_id'] != person or not isinstance(d['public_labels'],dict):
            raise ValueError('Author/profile identity mismatch')
        expected={p['record_id']:p['post_at'] for p in packet['own_posts']}
        if len(d['posts'])!=len(expected) or {p['id'] for p in d['posts']} != set(expected):
            raise ValueError('Missing/extra planned authored posts')
        for post in d['posts']:
            if post['author_id']!=person or post['host_id']!=person or post['reply_to'] is not None or post['date']!=expected[post['id']]:
                raise ValueError('Planned author/ID/date binding mismatch')
        profiles.append({'person_id':person,'display_name':packet['display_name'],
                         'public_labels':d['public_labels']})
        records+=d['posts']
        bindings.append({'person_id':person,'output_sha256':sha(job/'output.json'),
                         'knowledge_sha256':sha(job/'knowledge.json'),'completion_sha256':sha(job/'COMPLETED.json')})
    if len(profiles)!=8:
        raise ValueError('Must assemble all eight registered people')
    records.sort(key=lambda r:(r['host_id'],r['date'],r['id']))
    world={'world_id':world_id,'as_of':as_of,'profiles':profiles,'records':records}
    validate_world(world)
    save(destination,world)
    save(Path(destination).with_name('ROOT_ASSEMBLY.json'),{'created_at_utc':now(),'sources':bindings,
                                                         'public_sha256':sha(destination),'roots':len(records)})
    return {'people':len(profiles),'roots':len(records)}


def comment_task(author_dir, public_roots, phase='comments'):
    author_dir=Path(author_dir); dest=author_dir/phase
    if dest.exists(): raise ValueError('Comment task already exists')
    dest.mkdir(parents=True)
    shutil.copyfile(author_dir/'knowledge.json',dest/'knowledge.json')
    world=read(public_roots)
    # All records in this phase are public. Root-only, then actual comments.
    save(dest/'public_profiles.json',world['profiles'])
    lines=[];size=0;pages=[]
    for record in world['records']:
        line=json.dumps(record,ensure_ascii=False,separators=(',',':'))+'\n'
        if lines and size+len(line)>6500:
            pages.append(lines);lines=[];size=0
        lines.append(line);size+=len(line)
    if lines:pages.append(lines)
    for i,page in enumerate(pages,1):textfile(dest/f'public_{i:03}.jsonl',''.join(page))
    person=read(author_dir/'knowledge.json')['person_id']
    if phase=='comments':
        purpose='''请阅读真实写成的公开主帖，按 knowledge.json 中本人实际知道的事情自然评论。
可以参与 comment_opportunities 中适合的线程，也可对可见主帖作不需要私下知识的普通回应。
不需要每帖都评论；对熟人可以短评、表情，也可以聊一两句具体的旧事或安排。
不要替其他人写话，不补造未给定的他人私事，不把每条评论都写成解释关系或资料的句子。
自然提到人名、具体地点、年代或事情是允许的，不必刻意隐藏信息。
本轮每条回复指向已提供的真实帖子ID；不要预写不存在的别人的评论。
'''
    elif phase=='replies':
        purpose='''现在看到主帖及各人真实写出的评论。请以本人身份接着回复值得回应的留言，
也可回复自己之前留过话的线程。日常交流即可，保留短回应、表情和个人差异。
你不必每条都回复，但有具体提问、记忆校对、借还物品或活动安排时自然回应。
只说本人已知的事和现在公开可见的事，不能借机添加未给定的隐私事实。
所有reply_to必须是本轮公开输入中已存在的ID；不得代写别人。
'''
    else:raise ValueError('Unknown author interaction phase')
    text=f'''# 虚构社交角色继续交流：{person}

你仍是 knowledge.json 中同一个角色，只能使用本人知识包和现在可见的公开材料。
{purpose}
输出 {{"person_id":"{person}","comments":[
 {{"id":"{person}_{phase}_01（顺序编号且不与旧ID重复）","author_id":"{person}",
 "host_id":"原帖主页所属人物ID","reply_to":"实际回复对象ID",
 "date":"不早于回复对象的自然时间且不晚于2026-12-01","text":"评论原文"}}]}}。
日期跟随该线程发生的时间，不是给所有旧帖都在查询日统一回评。
'''+RECEIPT_TEXT
    textfile(dest/'TASK.md',text)
    files=manifest_files(dest)
    save(dest/'JOB.json',{'kind':'author_'+phase,'person_id':person,'input_files':files,
                         'required_read_files':files,'continuation_of':str(author_dir)})
    return {'destination':str(dest),'public_pages':len(pages)}


def add_comments(world_path, author_root, phase, destination):
    world=read(world_path); original={r['id']:r for r in world['records']};new=[];bindings=[]
    jobs=sorted(Path(author_root).glob('p[0-9][0-9]'))
    if {j.name for j in jobs}!={p['person_id'] for p in world['profiles']}:
        raise ValueError('Every public actor must have an explicitly completed interaction phase')
    for job in jobs:
        person=job.name;out=job/phase/'output.json';done=read(job/phase/'COMPLETED.json')
        d=read(out)
        if d['person_id']!=person or done['output_sha256']!=sha(out):raise ValueError('Comment identity/output mismatch')
        for r in d['comments']:
            if r['author_id']!=person or r['reply_to'] not in original:raise ValueError('Unknown author/parent')
        new+=d['comments'];bindings.append({'person_id':person,'output_sha256':sha(out)})
    world['records']+=new
    validate_world(world)
    # Keep each entire thread together in platform order, with all parent edges.
    byid={r['id']:r for r in world['records']}
    def root_of(r):
        while r['reply_to'] is not None:r=byid[r['reply_to']]
        return r
    world['records'].sort(key=lambda r:(r['host_id'],root_of(r)['date'],root_of(r)['id'],r['date'],r['id']))
    save(destination,world)
    save(Path(destination).with_name(phase.upper()+'_ASSEMBLY.json'),{'created_at_utc':now(),
         'parent_public_sha256':sha(world_path),'new_records':len(new),'sources':bindings,
         'public_sha256':sha(destination)})
    return {'new_records':len(new),'total_records':len(world['records'])}


def casebook(world_path, destination):
    w=read(world_path);validate_world(w);names={p['person_id']:p['display_name'] for p in w['profiles']}
    s=[f"# 小型共享社交环境全文\n\n虚构环境：{w['world_id']}；查询日期：{w['as_of']}。\n",
       "所有账号都同时是可评估人物与其他人的来源。以下是完整公开帖子及评论，没有隐藏人物档案。\n"]
    for p in w['profiles']:
        person=p['person_id'];s.append(f"\n## {person} · {p['display_name']}\n")
        if p['public_labels']:s.append("\n主页标签："+'；'.join(k+'：'+v for k,v in p['public_labels'].items())+'\n')
        for r in w['records']:
            if r['host_id']!=person:continue
            if r['reply_to'] is None:s.append(f"\n### {r['id']} · {r['date']}\n\n{r['text']}\n")
            else:s.append(f"\n- **{names[r['author_id']]}（{r['author_id']}）** · {r['date']} · {r['id']} → {r['reply_to']}：{r['text']}\n")
    textfile(destination,''.join(s))
    return {'people':len(w['profiles']),'records':len(w['records']),'characters':len(''.join(s))}


def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='command',required=True)
    a=s.add_parser('roots');a.add_argument('author_root',type=Path);a.add_argument('destination',type=Path)
    a=s.add_parser('comments-task');a.add_argument('author_dir',type=Path);a.add_argument('world',type=Path);a.add_argument('--phase',default='comments',choices=['comments','replies'])
    a=s.add_parser('add-comments');a.add_argument('world',type=Path);a.add_argument('author_root',type=Path);a.add_argument('phase',choices=['comments','replies']);a.add_argument('destination',type=Path)
    a=s.add_parser('casebook');a.add_argument('world',type=Path);a.add_argument('destination',type=Path)
    a=p.parse_args()
    if a.command=='roots':r=roots(a.author_root,a.destination)
    elif a.command=='comments-task':r=comment_task(a.author_dir,a.world,a.phase)
    elif a.command=='add-comments':r=add_comments(a.world,a.author_root,a.phase,a.destination)
    else:r=casebook(a.world,a.destination)
    print(json.dumps(r,ensure_ascii=False))


if __name__=='__main__':main()
