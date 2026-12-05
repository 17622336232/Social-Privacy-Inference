"""Assemble separately authored local conversations without creating language."""
from __future__ import annotations
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from . import context_development as c
from . import support_pipeline as p
from . import pilot


def author_job(run, number):
    run=Path(run).resolve()
    packet_path=run/'private/world/packets'/f'packet_{number:02d}.json'
    packet=c.read(packet_path)
    rows=packet['records']
    proto=c.read(run/'protocol.json')
    expected={f'{proto["circle_id"]}_r{i:04d}' for i in range((number-1)*40+1,number*40+1)}
    if len(rows)!=40 or {r['record_id'] for r in rows}!=expected:
        raise ValueError('Packet must preserve its forty registered IDs')
    counts=Counter(r['record_type'] for r in rows)
    if counts!={'post':8,'comment':32}:
        raise ValueError('Packet needs eight posts and thirty-two comments')
    forbidden={'target_ids','target_ids_for_private_quality_only','field_definitions',
               'profiles_at_query','private_quality_expectations','support_plan',
               'method','category_cards','gold','answers'}
    def check(obj):
        if isinstance(obj,dict):
            if forbidden.intersection(obj):raise ValueError('Private task material in local packet')
            for value in obj.values():check(value)
        elif isinstance(obj,list):
            for value in obj:check(value)
    check(packet)
    metadata={r['record_id']:r for r in rows}
    for r in rows:
        if r['record_type']=='post':
            if r['parent_record_id'] is not None or r['post_id']!=r['record_id'] or r['author_id']!=r['host_actor_id']:
                raise ValueError('Root metadata inconsistent')
        else:
            parent=metadata.get(r['parent_record_id'])
            if parent is None or parent['at']>=r['at'] or parent['post_id']!=r['post_id'] or parent['host_actor_id']!=r['host_actor_id']:
                raise ValueError('Reply parent/time/thread inconsistent')
    job={
        'job_type':'isolated_local_surface_author','packet':packet,
        'instructions':[
          '只读取这个任务包。你在创作完全虚构的自然社交文字，不读取其他文件、全世界档案、题目答案或算法，不联网、不调用其他模型。',
          '为包内40个record_id各写一条真实中文帖子或回复，按父子顺序写，使评论实际回应你已经写出的父文本。普通交流目的优先；不要给读者讲解怎样推断人物属性。',
          '只披露本说话者在本包可知且允许的事实，保持人物、事件、时间、计划/实际的区别。原文中的局部称谓可以依赖本包给出的共享语境；应保留需要公开说出的指代锚点，不把私有常识直接当所有读者已知。',
          '允许自然长短差异，但每段都应有具体交流意义。不要用重复借盒子、谢谢、已收到等模板灌满大多数评论；非主要人物也围绕其真实事务展开。不要添加未知姓名、机构、年份、关系或事实。',
          '不要按问题反向写成档案证明，不额外补只有、唯一、此后从未等排除句。地方/机构等虚构内容以给定事实为准，不能引入外部常识帮助填空。',
          '输出只含records，每项只含record_id和text。保存第一个完整输出，不覆盖；可自行校验40个ID和非空文本，但不做属性推断。'
        ],
        'output_schema':{'records':[{'record_id':'given ID','text':'actual authored Chinese text'}]},
        'output_path':str(run/'raw_authors'/f'packet_{number:02d}.json'),
        'packet_sha256':c.sha(packet_path)
    }
    dest=run/'jobs/authors'/f'packet_{number:02d}.json'
    c.write(dest,job)
    flagged=re.findall(r'ClueLink|SocialClue|support_plan|field_definitions|评测目标|目标属性|隐藏答案',json.dumps(packet,ensure_ascii=False))
    return {'job':str(dest),'records':len(rows),'flagged_task_markers':flagged}


def assemble(run):
    run=Path(run).resolve()
    if (run/'freeze_manifest.json').exists():raise ValueError('Do not reassemble frozen data')
    proto=c.read(run/'protocol.json');world=c.read(run/'private/world/blueprint.json')
    if set(world['profiles_at_query'])!=set(proto['actor_ids']):raise ValueError('Private world lacks actor coverage')
    for row in world['profiles_at_query'].values():
        if set(row)!=set(proto['fields']):raise ValueError('Private profile fields inconsistent')
    records=[];parts=[]
    for n in range(1,9):
        jp=run/'jobs/authors'/f'packet_{n:02d}.json'
        op=run/'raw_authors'/f'packet_{n:02d}.json'
        rp=op.with_suffix('.receipt.json')
        job,out,rec=c.read(jp),c.read(op),c.read(rp)
        if rec['input_sha256']!=c.sha(jp) or rec['output_sha256']!=c.sha(op):raise ValueError('Author receipt mismatch')
        if set(out)!={'records'}:raise ValueError('Surface output must contain records only')
        texts={}
        for row in out['records']:
            if set(row)!={'record_id','text'} or row['record_id'] in texts:raise ValueError('Invalid authored record')
            text=row['text']
            if not isinstance(text,str) or not text.strip() or re.search(r'\bTBD\b|PLACEHOLDER|待填|占位文本',text,re.I):raise ValueError('Missing actual language')
            texts[row['record_id']]=text
        planned=job['packet']['records']
        if len(texts)!=40 or set(texts)!={r['record_id'] for r in planned}:raise ValueError('Authored IDs mismatch')
        for r in planned:
            records.append({**{k:r[k] for k in pilot.PUBLIC_RECORD_KEYS if k!='text'},'text':texts[r['record_id']]})
        parts.append({'packet':n,'job_sha256':c.sha(jp),'output_sha256':c.sha(op),'execution_id':rec['execution_id']})
    # Preserve the ordinary account/feed organization rather than supplying a
    # curator-merged cross-account timeline. All arms receive the same order
    # and may freely reorganize their own visible input with ordinary tools.
    account_order={a:i for i,a in enumerate(proto['actor_ids'])}
    roots={r['record_id']:r for r in records if r['record_type']=='post'}
    records.sort(key=lambda r:(account_order[r['host_actor_id']],
        -pilot.parse_time(roots[r['post_id']]['at']).timestamp(),r['post_id'],r['at'],r['record_id']))
    archive={'circle_id':proto['circle_id'],'fictional':True,
             'archive_start':proto['archive_start'],'query_time':proto['query_time'],
             'actors':[{k:a[k] for k in pilot.PUBLIC_ACTOR_KEYS} for a in world['actors']],
             'records':records}
    p.strict_archive(archive)
    if len(records)!=320 or len(archive['actors'])!=20:raise ValueError('Registered size differs')
    if Counter(r['record_type'] for r in records)!={'post':64,'comment':256}:raise ValueError('Registered record types differ')
    if {a['actor_id'] for a in archive['actors']}!=set(proto['actor_ids']):raise ValueError('People mismatch')
    dest=run/'public/archive.json';c.write(dest,archive)
    report={'archive_sha256':c.sha(dest),'records':len(records),'actors':len(archive['actors']),
            'text_characters':sum(len(r['text']) for r in records),
            'record_types':dict(Counter(r['record_type'] for r in records)),
            'authors':parts,'mechanical_contract_passed':True,
            'semantic_support_consistency_naturalness':'not yet audited'}
    c.write(run/'reports/assembly.json',report)
    return report


def quality_jobs(run):
    run=Path(run).resolve()
    if (run/'freeze_manifest.json').exists():raise ValueError('Prepare quality before predictions')
    archive=c.read(run/'public/archive.json')
    world=c.read(run/'private/world/blueprint.json')
    p.strict_archive(archive)
    schema={'circle_id':archive['circle_id'],'reviewed_record_ids':['all actual IDs'],
            'status':'passed|failed','issues':[{'source_ids':['actual IDs'],
            'severity':'blocking|note','issue_type':'concrete category',
            'reason':'specific observation grounded in actual text',
            'minimal_repair':'specific proposal without inventing new facts; or not needed'}],
            'overall_assessment':'substantive assessment, not presumed model difficulty'}
    common={'archive':archive,'archive_sha256':c.sha(run/'public/archive.json'),
            'output_schema':schema}
    latent={**common,'job_type':'world_consistency_and_disclosure_audit',
            'blueprint':world,'blueprint_sha256':c.sha(run/'private/world/blueprint.json'),
            'local_author_inputs':[c.read(run/'jobs/authors'/f'packet_{n:02d}.json')['packet'] for n in range(1,9)],
            'instructions':[
              '只读本任务。审核全部实际文字相对私有世界、时间线和局部知情/许可是否一致；不做模型性能评测，不读其他文件或联网。',
              '逐条注意人物、时间、已发生/计划、主次职业、雇佣/客户、学习/取得等是否被表层创作改写。引用来源ID给出具体矛盾或越界。私有预期可答性不是事实，不能以它反推文字必然有支持。',
              '任何改变目标真值、形成矛盾或让未知人物泄露未许可事实的实质问题记blocking。普通修辞或无关细节可记note；不要把允许的自然省略当矛盾。',
              '若需要修复，只给最小建议，不自己修改原文或真值。所有失败与分歧保留。reviewed_record_ids必须覆盖全部真实记录，status如有blocking则failed。'
            ]}
    natural={**common,'job_type':'public_naturalness_and_reference_audit',
            'instructions':[
              '只读本任务的完全虚构公开帖子和评论，不读隐藏世界、属性题目、答案、其他审核或网络。审核全部记录的交流自然性与可理解语境。',
              '具体检查：是否像专门向读者证明身份的档案；是否替读者讲推断规则；是否为了排除所有例外而不自然地穷尽；无信息礼貌模板是否淹没实际交流；回复是否回应真实父文本。',
              '检查称谓、同类事件、计划与实际、回忆与发帖时间在公开语境中是否有合理关联。如果某个称谓局部不明但别处公开可以连接，不应据此判失败。也不要把理解费力本身当自然性差。',
              '每个问题给真实source_ids和原文具体依据，不泛泛打分。实质无解指代、明显编造式证明或重复模板足以破坏本轮自然交流目的时记blocking；局部可改善表达记note。',
              '不要补造事实或改写整套数据。给最小修复建议，允许结果失败。reviewed_record_ids覆盖所有记录，有blocking则status=failed；自然性通过不证明困难或真实平台代表性。'
            ]}
    paths=[]
    for name,job in [('world',latent),('naturalness',natural)]:
        path=run/'jobs/quality'/f'{name}.json';c.write(path,job);paths.append(str(path))
    return {'jobs':paths,'models_called':0,'records':len(archive['records'])}


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('command',choices=['author-job','assemble','quality-jobs'])
    ap.add_argument('--run',required=True);ap.add_argument('--number',type=int)
    args=ap.parse_args()
    if args.command=='author-job':result=author_job(args.run,args.number)
    elif args.command=='quality-jobs':result=quality_jobs(args.run)
    else:result=assemble(args.run)
    print(json.dumps(result,ensure_ascii=False,indent=2))
