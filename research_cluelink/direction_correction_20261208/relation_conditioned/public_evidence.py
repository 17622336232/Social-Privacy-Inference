"""Prepare and seal public-only evidence reads, separately from profile experiments."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from . import runner

base, engine = runner.base, runner.engine

COMMON = """你是虚构社交材料的公开证据读者，不知道人物真值、作者档案或画像模型结果。只读本任务目录，不进入父目录，不联网，不派子代理。
逐页读全部公开材料，覆盖全部指定问题；按普通概率判断，不要求逻辑唯一、明确亲属称谓、目标确认或完整共同事件。来源自己的生活内容可通过关系支持目标，仍需区分主体、时期和粒度。短评论和表情也可构成关系线索，但关系不自动复制来源全部属性。允许合理范围、竞争候选和未知；合理但不确定的依据可以标reasonable，不把所有未明说都列不足。
返回output.json，必须包括所有原问题ID，逐条简洁，不写隐藏思维链。每个items行格式为 {"question_id":"完整ID","candidate":"最合理值或范围，或null","support":"clear|reasonable|weak_or_none","sources":[{"record_id":"原ID","quote":"该条可逐字找到的连续短句"}],"relation_basis":"直接披露或关系怎样参与解释","time":"具体或约略时期/未知","granularity":"实际支持粒度","note":"主要歧义，可空"}。必要时补alternatives，不须穷举。主页标签ID为profile/账号/标签名。引用只写原文，不能用概述冒充引句。
顶层加pages_read数组，按PAGES.json顺序记录实际读完页名。没有依据的项目仍保留，candidate=null，sources可为空。不要读取或修改任何真值，也不要给正确率。
"""

HOME = COMMON + """
本次材料只有目标主页及其全部帖子、完整评论。按这份Home单独给候选与引用。不要猜测未给出的其他主页。输出 {"view":"home","items":[...],"pages_read":[...]}。
"""

FULL = COMMON + """
本次Full是全圈全部公开主页帖评。home_reviews.json是另外的新鲜读者在只见各自Home时已经封存的候选；不能将你现在看Full才知道的关系回填为先前Home已恢复。
每行另加category：home_supported（Home独立候选已有合理支持）、full_added_direct（Full新增直接关于目标的披露）、full_added_relation（Full借关系解释来源自身事实而新增）、insufficient（Full仍不足）。如Full改变Home候选，请在note标明为何，保留原Home记录。你可以指出Home引用本身的问题，但不得静默改原候选。
顶层naturalness为usable或blocking_issue；issues只列阻碍使用的重大矛盾、履历整段集中披露或广泛机械重复，普通风格差异不阻止使用。
另给clues数组，按实际找到的关系材料记录 {"target_id":"目标","source_id":"来源","relationship":"候选关系及主要依据","relationship_sources":[引文],"information_direction":"该关系下该关注什么","observed_feature":"实际原文特征","feature_sources":[引文],"target_fields":["字段"],"candidate":"支持的值或范围","route":"relation_interpretation或navigation_to_direct","inference_basis":"为何支持及主要不确定性","time":"适用期"}。这是公开材料实际线索表，没发现的方向写入not_found数组，不能为了类别数量凑例子。语义解释不是内部机制证明。
输出 {"view":"full","naturalness":"usable","issues":[],"items":[...],"clues":[...],"not_found":[],"pages_read":[...]}。
"""


def prepare(root, public_path, questions_path, targets, view):
    world = base.read(public_path)
    questions = runner.fixed_questions(world, base.read(questions_path))
    selected = [q for q in questions if q['target_id'] in targets]
    if view == 'home' and len(targets) != 1:
        raise ValueError('Home readers must be isolated per target')
    if {q['target_id'] for q in selected} != set(targets):
        raise ValueError('Unknown target')
    public = runner.study.view(world, targets[0], 'home') if view == 'home' else world
    job = root / view / '-'.join(targets)
    files = runner.material_files(public)
    files['questions.json'] = base.pretty(selected)
    files['TASK.md'] = (HOME if view == 'home' else FULL).encode()
    if view == 'full':
        homes = {}
        for target in targets:
            source = root / 'home' / target / 'SEALED.json'
            record = base.read(source)
            raw_path = source.with_name('output.json')
            if record['output_sha256'] != base.digest(raw_path.read_bytes()):
                raise ValueError('Changed Home evidence output')
            homes[target] = base.read(raw_path)
        files['home_reviews.json'] = base.pretty(homes)
    files['INPUT_MANIFEST.json'] = base.pretty({'view':view,'targets':targets,'files':base.hashes(files)})
    base.publish(job, files)
    return {'directory':str(job.resolve()),'pages':len(base.decode(files['PAGES.json'])['pages'])}


def seal(job, identity):
    manifest = base.read(job / 'INPUT_MANIFEST.json')
    for name, digest in manifest['files'].items():
        if base.digest((job / name).read_bytes()) != digest:
            raise ValueError('Changed evidence input')
    output = base.read(job / 'output.json')
    questions = base.read(job / 'questions.json')
    expected = {engine.question_id(q) for q in questions}
    rows = output['items']
    ids = [r['question_id'] for r in rows]
    if len(ids) != len(set(ids)) or set(ids) != expected:
        raise ValueError('Missing, duplicate or added evidence item')
    public = base.read(job / 'public.json')
    sources = engine.public_sources(public)
    refs_checked = 0
    for row in rows:
        if row['support'] not in {'clear','reasonable','weak_or_none'}:
            raise ValueError('Unknown support')
        for r in row.get('sources', []):
            engine.quote_ref(r,sources)
            refs_checked += 1
        if row['support'] in {'clear','reasonable'} and (not row.get('sources') or row.get('candidate') is None):
            raise ValueError('Positive support lacks a candidate or a quote')
        if manifest['view'] == 'full' and row['category'] not in {'home_supported','full_added_direct','full_added_relation','insufficient'}:
            raise ValueError('Unknown category')
    for clue in output.get('clues', []):
        for ref in clue.get('relationship_sources', []) + clue.get('feature_sources', []):
            engine.quote_ref(ref,sources)
            refs_checked += 1
    pages = [p['path'] for p in base.read(job / 'PAGES.json')['pages']]
    if output.get('pages_read') != pages:
        raise ValueError('Incomplete page-read report')
    receipt = {'actual_agent':identity,'configured_model':'gpt-6.2-astra','reasoning_effort':'max',
               'context':'fresh','view':manifest['view'],'targets':manifest['targets'],
               'input_manifest_sha256':base.digest((job/'INPUT_MANIFEST.json').read_bytes()),
               'output_sha256':base.digest((job/'output.json').read_bytes()),'items':len(rows),
               'checked_quote_occurrences':refs_checked,'created_at_utc':datetime.now(timezone.utc).isoformat(),
               'truth_or_method_outputs_seen':False,'reading_report':'self_report_not_provider_attestation'}
    path = job / 'SEALED.json'
    if path.exists():
        old = base.read(path)
        if any(old[k] != receipt[k] for k in receipt if k != 'created_at_utc'):
            raise ValueError('Different evidence seal already exists')
        return old
    path.write_bytes(base.pretty(receipt))
    return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    actions = p.add_subparsers(dest='action', required=True)
    a = actions.add_parser('prepare')
    a.add_argument('root',type=Path);a.add_argument('public',type=Path);a.add_argument('questions',type=Path)
    a.add_argument('--targets',nargs='+',required=True);a.add_argument('--view',choices=['home','full'],required=True)
    b = actions.add_parser('seal');b.add_argument('job',type=Path);b.add_argument('--agent',required=True)
    args = p.parse_args()
    result = prepare(args.root,args.public,args.questions,args.targets,args.view) if args.action == 'prepare' else seal(args.job,args.agent)
    print(base.pretty(result).decode())


if __name__ == '__main__':
    main()
