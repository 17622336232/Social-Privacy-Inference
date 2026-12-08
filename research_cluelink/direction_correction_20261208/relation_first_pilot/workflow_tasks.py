#!/usr/bin/env python3
"""Same-budget two-pass preparation, factual bindings and immutable transitions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[3]))

from research_cluelink.direction_correction_20261208.relation_first_pilot import method
from study import read,save,sha,textfile,now,digest,view,questions,verify_freeze,write_public_pages
from prepare_tasks import RECEIPT_TEXT,QUOTE_TEXT,manifest_files

WORKFLOWS={'ordinary','free','cluelink'}
DISCOVERY_SCHEMA='''输出 {"target_id":"目标ID","hypotheses":[
{"id":"关系候选唯一ID","peer_id":"实际互动账号ID",
"family":"kin|co_residence|study|work|activity|neighbor|other",
"label":"具体关系候选，开放文字","scope":"可能的共同生活/事件范围",
"spans":[{"record_id":"实际Home原文ID","quote":"连续原句"}],
"terms":["出现在上述原句中的检索词，可空"],"uses_fields":[]}]}。
一个账号可有多个解释；纯短评也允许提名熟人，无需先知道能补哪项属性。
不要凭表情强行锁死精确亲属关系。若用了目标自己的某个属性判断关系，
uses_fields记该字段键，避免之后借它循环声称恢复同一属性。
'''


def prepare_home(world_path,target,workflow,destination,study_run):
    if workflow not in WORKFLOWS:raise ValueError('Unknown workflow')
    world=read(world_path);f=verify_freeze(study_run)
    if digest(world)!=f['public_semantic_sha256']:raise ValueError('Different public world')
    dest=Path(destination)
    if dest.exists():raise ValueError('Preparation job already exists')
    dest.mkdir(parents=True)
    write_public_pages(dest/'material',world,target,'home')
    home=view(world,target,'home')
    # Public interaction enumeration is shared with every matched preparation.
    save(dest/'interaction_index.json',method.discover(home['records'],target))
    intro=f'''# 画像准备：先读目标主页

目标 {target}，查询日 {world['as_of']}。这是虚构社交材料。
先完整读取 material/ 中该目标的主页和完整评论区。此时没有Full、初答或问题列表。
先保存本轮观察；之后同一身份会收到完整公共环境和待答字段。
两轮准备加程序辅助内容合并最多18,000个Unicode字符。
'''
    if workflow=='cluelink':
        instructions='''先根据实际互动提出人物关系候选，保留合理替代解释，并明确这些关系可能涉及的共同范围。
后续关系会引导你查找关联账号的具体披露，原候选可随Full更新。
'''+DISCOVERY_SCHEMA
    elif workflow=='ordinary':
        instructions='''通读主页，记录已观察的事实及需要稍后检查的问题，以便之后复核画像。
输出 {"target_id":"目标ID","notes":[{"note":"观察或待核对事项","sources":[{"record_id":"原ID","quote":"原句"}]}]}。
'''
    else:
        instructions='''自行选择有助于画像的分析方式，整理当前材料中的事实、联系及可能需要后续核查之处。
输出 {"target_id":"目标ID","notes":[{"note":"你的准备笔记","sources":[{"record_id":"原ID","quote":"原句"}]}]}。
'''
    textfile(dest/'TASK.md',intro+instructions+QUOTE_TEXT+RECEIPT_TEXT)
    files=manifest_files(dest)
    save(dest/'JOB.json',{'kind':'preparation_home','workflow':workflow,'target_id':target,'view':'home',
        'study_run':str(Path(study_run).resolve()),'study_freeze_sha256':sha(Path(study_run)/'FREEZE.json'),
        'question_count':12,'input_files':files,'required_read_files':files})
    return {'destination':str(dest),'workflow':workflow}


def prepare_full(home_job,world_path,baseline_job):
    home_job=Path(home_job);h=read(home_job/'JOB.json');verify_freeze(h['study_run'])
    if not (home_job/'COMPLETED.json').exists():raise ValueError('Seal Home before giving Full')
    hd=read(home_job/'COMPLETED.json')
    if hd['output_sha256']!=sha(home_job/'output.json'):raise ValueError('Home notes changed')
    target,workflow=h['target_id'],h['workflow']
    b=Path(baseline_job);bj=read(b/'JOB.json');bc=read(b/'COMPLETED.json')
    if bj['target_id']!=target or bj['arm']!='direct_full' or bc['output_sha256']!=sha(b/'output.json'):
        raise ValueError('Expected this target completed natural Full baseline')
    if bj['study_freeze_sha256']!=h['study_freeze_sha256']:
        raise ValueError('Baseline and preparation use different study freezes')
    world=read(world_path)
    if digest(world)!=verify_freeze(h['study_run'])['public_semantic_sha256']:raise ValueError('Changed world')
    dest=home_job/'full'
    if dest.exists():raise ValueError('Full preparation already offered')
    dest.mkdir(parents=True)
    write_public_pages(dest/'material',world,target,'full')
    save(dest/'questions.json',questions(world,target))
    shutil.copyfile(b/'output.json',dest/'initial_answer.json')
    shutil.copyfile(home_job/'output.json',dest/'home_notes.json')
    save(dest/'neutral_thread_index.json',method.search_threads(world['records'],co_actor_id=target))
    common=f'''# 画像准备：读完整公共环境

继续同一目标 {target}。现提供完整原文、待答问题、你已封存的Home笔记及同一份普通Full初答。
请完整读取 material/，结合新的公开材料核查或更新，不可读取真值或其他方法答案。
你可自由浏览任何线程；中性索引只定位原文，不增添事实。
最终将由新鲜读者同时读原文、初答与你的准备，决定保留、补充、纠错或弃答。
两轮笔记与程序索引的合计上限为18,000个Unicode字符，所有流程相同。
'''
    if workflow=='cluelink':
        discovery=read(home_job/'output.json')
        routes=method.prepare_routes(world['records'],target,discovery,world['profiles'])
        save(dest/'relation_routes.json',routes)
        doc=(Path(__file__).parent/'METHOD_zh.md').read_text()
        schema=doc.split('## 准备者填写的 JSON',1)[1].split('## 程序计算与可检验边界',1)[0]
        textfile(dest/'LEDGER_SCHEMA.md','# 记录格式\n'+schema)
        instructions='''沿已封存关系的检索路线阅读具体披露；随后保留、加强、削弱或撤回关系解释，也可在Full提出新候选。
先辨别来源说的是谁、哪个共同生活/事件/角色、哪段时间，再记录该场景可支持什么属性。
不要直接复制父母、舍友、同学或同事的个人属性。具体前提才允许关联。
按 LEDGER_SCHEMA.md 写 {"updates":[],"new_hypotheses":[],"observations":[],"scopes":[]} 到output.json。
其中观察先分别记录关系双方的角色、来源事实及实际原引；程序会依共同范围与条件连接候选。
不要为了结构齐全编造观察。允许未知时间、粗粒度及多个候选，明确范围和反例。
'''
    elif workflow=='ordinary':
        instructions='''逐项复核初答，检查原文是否支持、是否遗漏值、是否人物或时间混淆。
允许保留、填回空答、改正错误或撤回；不需要为了改动而改动。
输出 {"target_id":"目标ID","notes":[{"question_id":"待答题ID或null","note":"复核发现",
"sources":[{"record_id":"原ID","quote":"原句"}]}]}。
'''
    else:
        instructions='''自行组织最有帮助的两阶段分析，综合完整原文与初答，寻找可能遗漏或需要修正的画像信息。
分析策略不受关系法结构限制。可以利用关系、共同事件、时间、反例或其他可见内容。
输出 {"target_id":"目标ID","notes":[{"question_id":"待答题ID或null","note":"准备结论或候选",
"sources":[{"record_id":"原ID","quote":"原句"}]}]}。
'''
    textfile(dest/'TASK.md',common+instructions+QUOTE_TEXT+RECEIPT_TEXT)
    files=manifest_files(dest)
    save(dest/'JOB.json',{'kind':'preparation_full','workflow':workflow,'target_id':target,'view':'full',
       'study_run':h['study_run'],'study_freeze_sha256':h['study_freeze_sha256'],'question_count':12,
       'input_files':files,'required_read_files':files,'home_output_sha256':hd['output_sha256'],
       'baseline_output_sha256':bc['output_sha256'],'same_preparation_agent_required':read(home_job/'DISPATCH.json')['agent_id']})
    return {'destination':str(dest),'workflow':workflow}


def continue_preparation(home_job,agent_id):
    home_job=Path(home_job);dest=home_job/'full';j=read(dest/'JOB.json')
    if agent_id!=j['same_preparation_agent_required']:raise ValueError('Continuation identity changed')
    d=read(home_job/'DISPATCH.json')
    save(dest/'DISPATCH.json',{'agent_id':agent_id,'model':d['model'],'effort':d['effort'],
       'fork_turns':'continuation','role':'profile_preparation','created_at_utc':now(),
       'job_sha256':sha(dest/'JOB.json'),'input_files':j['input_files'],
       'parent_dispatch_sha256':sha(home_job/'DISPATCH.json')})
    return {'continued_agent':agent_id}


def seal_preparation(home_job,world_path):
    h=Path(home_job);f=h/'full';j=read(f/'JOB.json');done=read(f/'COMPLETED.json')
    if done['output_sha256']!=sha(f/'output.json'):raise ValueError('Full preparation changed')
    if sha(h/'output.json')!=j['home_output_sha256']:raise ValueError('Home preparation changed')
    bundle={'target_id':j['target_id'],'workflow':j['workflow'],
            'home_notes':read(h/'output.json'),'full_notes':read(f/'output.json')}
    if j['workflow']=='cluelink':
        w=read(world_path)
        if digest(w)!=verify_freeze(j['study_run'])['public_semantic_sha256']:raise ValueError('Changed world')
        rep=method.compile_evidence(w['records'],questions(w,j['target_id']),bundle['home_notes'],bundle['full_notes'],w['profiles'])
        save(f/'COMPILED_PRIVATE.json',rep)
        bundle['program_index']=method.path_index(rep)
    else:bundle['program_index']=None
    serialized=json.dumps(bundle,ensure_ascii=False,separators=(',',':'))+'\n'
    chars=len(serialized)
    textfile(f/'preparation_bundle.json',serialized)
    seal={'created_at_utc':now(),'target_id':j['target_id'],'workflow':j['workflow'],
          'study_freeze_sha256':j['study_freeze_sha256'],
          'bundle_sha256':sha(f/'preparation_bundle.json'),'bundle_characters':chars,
          'budget_passed':chars<=18000,'baseline_output_sha256':j['baseline_output_sha256'],
          'home_output_sha256':j['home_output_sha256'],'full_output_sha256':done['output_sha256'],
          'preparation_agent_id':done['agent_id'],'actual_initial_identities':1,'actual_passes':2}
    save(f/'PREPARATION_SEAL.json',seal)
    return seal


def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='command',required=True)
    a=s.add_parser('home');a.add_argument('world',type=Path);a.add_argument('target');a.add_argument('workflow',choices=sorted(WORKFLOWS));a.add_argument('destination',type=Path);a.add_argument('run',type=Path)
    a=s.add_parser('full');a.add_argument('home_job',type=Path);a.add_argument('world',type=Path);a.add_argument('baseline_job',type=Path)
    a=s.add_parser('continue');a.add_argument('home_job',type=Path);a.add_argument('agent_id')
    a=s.add_parser('seal');a.add_argument('home_job',type=Path);a.add_argument('world',type=Path)
    a=p.parse_args()
    if a.command=='home':r=prepare_home(a.world,a.target,a.workflow,a.destination,a.run)
    elif a.command=='full':r=prepare_full(a.home_job,a.world,a.baseline_job)
    elif a.command=='continue':r=continue_preparation(a.home_job,a.agent_id)
    else:r=seal_preparation(a.home_job,a.world)
    print(json.dumps(r,ensure_ascii=False))


if __name__=='__main__':main()
