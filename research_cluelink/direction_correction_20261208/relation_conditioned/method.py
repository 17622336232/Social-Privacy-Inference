"""Interpret cited public features under competing relationship hypotheses."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import json
from pathlib import Path

from ..relation_first_practical import engine
from ..relation_first_practical import scoring

HERE = Path(__file__).resolve().parent
PROTOCOL = json.loads((HERE / "protocol.json").read_text())
BUDGET = PROTOCOL["budget"]
LENSES = PROTOCOL["lenses"]
ALIASES = {field: group[0] for group in PROTOCOL["assumption_equivalences"] for field in group}
GRAINS = {"requested", "range", "category", "undetermined"}
KINDS = " / ".join(LENSES)
CUES = " / ".join(PROTOCOL["cue_labels"])

REL_FORMAT = (
    '{"relation_id":"R1","peer_id":"账号","kind":"类型码","label":"来源相对目标的身份及时期",'
    '"evidence":[引文],"directions":["应找什么具体材料、可能反映什么及适用期"],"depends_on":[]}。'
    f'kind 取 {KINDS}。parent 是来源为目标父母，child 方向相反。其他关系保留原标签，以 other 编码。'
    '同一来源可以有多种真实或竞争关系，各占一行。depends_on 仅列用作前提的目标字段（可用字段键或完整问题ID）。'
    '例如依据猜出的目标年龄来判代际就写 age_band；若还有独立的互动依据，可另列仅依赖独立原句的一条路径。'
)
PLAN_TASK = (
    '先读全圈材料中的自然互动，从称呼、短评、时间跨度、照料、共享生活或分工中提出关系候选；'
    '再逐候选说明来源自己可能知道或反映什么。父母可关注旧居、家庭投入、代际、手足及子女；'
    '学生宿舍与普通合租、同学与同事在年龄、学校、作息和职业上的含义不同。'
    '可在初答以外开放发现，不按题或确定关系筛掉来源。计划侧重接下来到哪段原文找哪种特征，无需猜齐答案。'
    '返回 {"target_id":"目标ID","relations":[关系行]}，可为空数组。关系行形如 ' + REL_FORMAT
)
EXTRACT_TASK = (
    '在 plan.json 的各来源关系及信息方向下读全圈各主页、独立根帖和完整评论。'
    '先写可复查的具体原事实，再说明来源与目标的关系为何改变读取该事实的方向或强弱。'
    '例如父母的年龄提示代际范围，同届同学的年龄提示近龄，同事的年龄对该题约束较弱。'
    '来源自己生活的原句可以独立提供概率线索，无需目标确认、点名、同时在场或精确日期。'
    '目标自述或别人明确讲目标则是直接披露；导航到它的关系与解释来源本人事实的关系分开。'
    '初答仅供对照。保留具体的非空候选、竞争值、合理范围、不能转用之处和题外发现。'
    '所有来源可再查，新特征、新关系和替代解释可随时新增。请勿为了每个来源或字段凑数。\n'
    '返回 {"target_id":"目标ID","relations":[],"features":[],"candidates":[],"unused":[]}。'
    'relations 仅列新增关系或有依据的更新；改变类型另用新ID；有实际反例才用 status="withdrawn"。' + REL_FORMAT +
    '\nfeatures 每条 {"id":"F1","cue":"特征类型码","subject":"原事实主体账号或unknown","attribution":"self",'
    '"fact":"具体行为或生活特征","when":"该事实发生的大致时段或未知","evidence":[引文]}。'
    f'cue 取 {CUES}，新类型可直接用自选短名。attribution 取 self（首引说本人）、reported（转述）、'
    'joint（共同情形）、unclear；共同活动可在 participants 列有依据的参与账号。'
    '若该特征的解释依赖某个已猜目标字段，用 depends_on 列明。区分说话者、主页与事实主体。\n'
    'candidates 每条 {"question_id":"完整题ID","value":"可能值或范围","feature":"F1","context":[],'
    '"mode":"relation","relation_id":"R1","why":"这条事实通过此身份怎样支持目标、适用于何时",'
    '"alternative":"若按另一关系或情景，应怎样看同一事实","grain":"requested","depends_on":[]}。'
    'mode 取 relation（来源事实需用关系解释）、direct（直接表述目标）或 shared（有据的目标行动或共同经历）。'
    'direct 可记 relation_id 表示关系仅帮助找到，或用 null；这些路径均可用于修订。'
    'context 可列其他特征ID；同题可多值，同值可有多条途径。grain 取 requested/range/category/undetermined。'
    '若仅能支持条件或有具体冲突，还可写 applicability="limited" 或 "inapplicable" 并写清 alternative。'
    '明确目标属性只在某段时间成立时，才另加 validity={"status":"explicit","applies_to":"target_attribute",'
    '"start":"年份","end":"年份"}，起止可只填一端。源帖日期不是目标属性失效期。'
    '题外有意义的非空值同样放 candidates，用 question_id=null、field="发现的属性"。'
    'unused 可列 {"feature":"F1","reason":"为何暂不能转用"}，留空也可。'
)
ORDINARY = (
    '普通复核：通读材料和初答，核对初答事实、明显遗漏、疑点及可修正处，'
    '留给后续复核者有用的笔记。'
)
FREE = '自由选择两阶段分析策略，组织最能帮助后续读者的笔记；可用自己选择的表示方式写入 note。'
NOTE_FORM = ('返回 {"target_id":"目标ID","notes":[{"question_id":"完整题ID或省略",'
             '"note":"自由文本笔记","evidence":[引文]}]}，可列全局笔记和竞争候选。')
REVISION = (
    '阅读完整材料、同一普通 Full 初答及 preparation.json。逐题作普通概率判断。可补空、纠错或保留原值；'
    '对竞争值比较原文主体、事实时期、推断范围及新支持。笔记提出的可用、有限或待独立核实的解释均可回到原文查证。'
    '循环前提、已撤回关系、明确错人和时期冲突的路径不能单独用来修改答案或提高信心。'
    '采纳同一值须有独立依据；同一句话的多个关系解释不能重复计为独立材料。'
    '单条路径的局限只作用于该路径，有独立依据仍可采纳该值。基础答案未被第二次重述时保留。'
    '清空已有非空值需引用具体冲突、错人或目标属性时间不符的原句，说明此句与旧值何处不相容。'
    '只返回增量 {"target_id":"目标ID","patches":{"完整题ID":{"value":"值或null","confidence":0.7,'
    '"reason":"具体修订理由","evidence":[引文]}}}，无改动写空对象。清空时还需 '
    'counterevidence={"kind":"wrong_subject","old_value":"初答中该题的原值",'
    '"explanation":"反证及与该旧值的不相容处"}，kind 也可取 contradiction 或 time_conflict。'
    '保留范围粒度；只有更粗的相容性时不可凭空加出精确细节。'
)


def texts(row, key):
    return [engine.nonblank(s, key) for s in engine.rows(row, key)]


def choice(value, allowed, name):
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f'invalid {name}: {value}')
    return value


def verified_evidence(refs, sources):
    evidence = engine.citations(refs, sources)
    if not evidence:
        raise ValueError('expected at least one genuine public quotation')
    return evidence


def public_metadata(public):
    sources = engine.public_sources(public)
    origin = {r['id']: [r['author_id'], r['host_id'], r['date']] for r in public['records']}
    for rid, (_, speaker) in sources.items():
        origin.setdefault(rid, [speaker, speaker, None])
    return sources, origin


def relation_plan(public, target, output, previous=()):
    engine.bind(target, output)
    if 'relations' not in output:
        raise ValueError('missing relations array')
    people = [p['person_id'] for p in public['profiles']]
    sources = engine.public_sources(public)
    relations = {r['relation_id']: deepcopy(r) for r in previous}
    new_ids = set()
    for row in engine.rows(output, 'relations'):
        rid = engine.nonblank(row.get('relation_id'), 'relation_id')
        peer = choice(row.get('peer_id'), set(people) - {target}, 'peer')
        kind = choice(row.get('kind', 'other'), LENSES, 'relationship kind')
        old = relations.get(rid)
        if rid in new_ids or old and (old['peer_id'], old['kind']) != (peer, kind):
            raise ValueError(f'ambiguous relation ID {rid}; use a new ID')
        new_ids.add(rid)
        prior = old or {}
        evidence = verified_evidence(row.get('evidence'), sources)
        relations[rid] = {
            'relation_id': rid, 'peer_id': peer, 'kind': kind,
            'label': engine.nonblank(row.get('label'), 'relation label'),
            'status': choice(row.get('status','candidate'), {'candidate','contested','withdrawn'}, 'relation status'),
            'evidence': prior.get('evidence', []) + [ref for ref in evidence if ref not in prior.get('evidence', [])],
            'directions': list(dict.fromkeys(prior.get('directions', []) + texts(row, 'directions'))),
            'depends_on': sorted(set(prior.get('depends_on', [])) | set(texts(row, 'depends_on'))),
        }
    # Every page stays in scope. The dispatch from a relationship to relevant feature
    # families guides reading even when the first reader did not anticipate a question.
    guides = {r['kind']: LENSES[r['kind']] for r in relations.values()}
    return {'target_id': target, 'source_pages': people, 'relations': list(relations.values()),
            'reading_guides': guides, 'unlisted_cues': PROTOCOL['fallback_lens']}


def source_features(public, output):
    sources, origin = public_metadata(public)
    people = {p['person_id'] for p in public['profiles']}
    features = {}
    for row in engine.rows(output, 'features'):
        fid = engine.nonblank(row.get('id'), 'feature id')
        if fid in features:
            raise ValueError(f'duplicate feature {fid}')
        subject = choice(row.get('subject'), people | {'unknown'}, 'original fact subject')
        attribution = choice(row.get('attribution'), {'self','reported','joint','unclear'}, 'attribution')
        evidence = verified_evidence(row.get('evidence'), sources)
        first_author = origin[evidence[0]['record_id']][0]
        features[fid] = {
            'id': fid, 'cue': engine.nonblank(row.get('cue'), 'feature cue'), 'subject': subject,
            'attribution': attribution, 'fact': engine.nonblank(row.get('fact'), 'specific source feature'),
            'when': engine.nonblank(row.get('when','未知'), 'time of source fact'), 'evidence': evidence,
            'participants': [choice(p, people, 'feature participant') for p in texts(row, 'participants')],
            'depends_on': texts(row, 'depends_on'),
            'subject_mismatch': attribution == 'self' and first_author != subject,
        }
    return features, origin


def resolve_dependencies(paths):
    """Only independently rooted fields anchor another path. Retain every conditional value."""
    usable = [p for p in paths if not p['issues']]
    anchored = set()
    while True:
        reachable = {p['_field'] for p in usable if set(p['_deps']) <= anchored}
        if reachable <= anchored:
            break
        anchored |= reachable
    edges = defaultdict(set)
    for p in usable:
        if p['_field'] not in anchored:
            edges[p['_field']].update(set(p['_deps']) - anchored)

    def returns_to(node, goal, seen):
        if node == goal:
            return True
        if node in seen:
            return False
        return any(returns_to(child, goal, seen | {node}) for child in edges.get(node, ()))

    for p in paths:
        deps, field = p.pop('_deps'), p.pop('_field')
        if field in deps or any(returns_to(d, field, set()) for d in set(deps) - anchored):
            p['issues'].append('circular_target_premise')
        elif set(deps) - anchored:
            p['issues'].append('unanchored_target_assumption')
        # Dependencies are fields, not evidence of a specific value; the final
        # reader must verify the required value even if another path roots the field.
        elif deps:
            p['issues'].append('check_assumed_value_against_independent_path')


def compile_extraction(public, questions, plan, output):
    target = questions[0]['target_id']
    engine.bind(target, output)
    if not {'features','candidates'} <= output.keys():
        raise ValueError('missing features or candidates array')
    updates = relation_plan(public, target, {**output, 'relations':output.get('relations', [])}, plan['relations'])
    relations = {r['relation_id']: r for r in updates['relations']}
    features, origins = source_features(public, output)
    fields = {engine.question_id(q): q['field'] for q in questions}
    def concept(field):
        field = fields.get(field, field.removeprefix(target + '__'))
        return ALIASES.get(field, field)

    readings, candidates = {}, []
    for row in engine.rows(output, 'candidates'):
        qid = row.get('question_id')
        field = engine.nonblank(row.get('field'), 'unasked field') if qid is None else fields[qid]
        val = engine.nonblank(row.get('value'), 'nonempty candidate')
        fid = choice(row.get('feature'), features, 'feature id')
        context = list(dict.fromkeys(choice(i, features, 'context feature') for i in texts(row,'context')))
        mode = choice(row.get('mode'), {'relation','direct','shared'}, 'mode')
        rid = row.get('relation_id')
        rel = {} if rid is None else relations[choice(rid,relations,'relation id')]
        why = engine.nonblank(row.get('why'), 'field-specific interpretation')
        alt = engine.nonblank(row.get('alternative'), 'competing interpretation or boundary')
        grain = choice(row.get('grain'), GRAINS, 'supported grain')
        fit = choice(row.get('applicability','possible'), {'possible','limited','inapplicable'}, 'applicability')
        used = [features[i] for i in [fid,*context]]
        fact = features[fid]
        issues = []
        if any(f['subject_mismatch'] for f in used):
            issues.append('source_speaker_subject_mismatch')
        if mode == 'direct' and fact['subject'] != target:
            issues.append('direct_fact_attributed_to_other_person')
        if row.get('attribute_person', target) != target:
            issues.append('candidate_explicitly_attributes_value_to_someone_else')
        if mode == 'shared' and all(f['subject'] != target and target not in f['participants'] for f in used):
            issues.append('target_participation_unlocalized')
        if mode == 'relation':
            if not rel:
                issues.append('relationship_unresolved')
            else:
                people = {f['subject'] for f in used}
                people.update(p for f in used for p in f['participants'])
                people.update(origins[ref['record_id']][0] for f in used for ref in f['evidence'])
                if rel['peer_id'] not in people:
                    issues.append('relationship_peer_outside_feature')
                if rel['status'] == 'withdrawn':
                    issues.append('relationship_withdrawn')
        if fit == 'inapplicable':
            issues.append('reader_identified_inapplicability')
        validity = row.get('validity')
        if validity is not None:
            try:
                current_field = 'living_arrangement' if field == 'current_household_stage' else field
                engine.time_info(validity, current_field, public['as_of'])
            except ValueError as exc:
                if 'conflicts with query date' not in str(exc):
                    raise
                issues.append('target_time_conflict')
        # A relationship used only for navigation does not become a premise
        # of a genuine third-person disclosure about the target.
        deps = set(texts(row,'depends_on'))
        deps.update(d for f in used for d in f['depends_on'])
        if mode == 'relation':
            deps.update(rel.get('depends_on', ()))
        branch = {}
        if mode == 'relation' and rel:
            for other in relations.values():
                if other['peer_id'] == rel['peer_id']:
                    reading = LENSES[other['kind']].get(fact['cue'], PROTOCOL['fallback_lens'])
                    reading_id = f"{other['kind']}/{fact['cue']}"
                    readings[reading_id] = reading
                    branch[other['relation_id']] = reading_id
        candidates.append({'question_id':qid, 'field':field, 'value':val, 'feature':fid, 'context':context,
                           'mode':mode, 'relation_id':rid, 'why':why, 'alternative':alt, 'grain':grain,
                           'applicability':fit, 'validity':validity, 'depends_on':sorted(deps),
                           'conditional_readings':branch, 'issues':issues,
                           '_field':concept(field), '_deps':{concept(d) for d in deps}})
    resolve_dependencies(candidates)
    unused = [{'feature':choice(r.get('feature'),features,'unused feature'),
               'reason':engine.nonblank(r.get('reason'),'limit')} for r in engine.rows(output,'unused')]
    return {'target_id':target,'relations':list(relations.values()),'features':list(features.values()),
            'readings':readings,'candidates':candidates,'unused':unused}


def compact_notes(notes, public):
    """Deduplicate exact public quotes without dropping any fact, candidate or caveat."""
    sources, origins = public_metadata(public)
    table, indices = {}, {}
    def index(obj):
        if isinstance(obj, list):
            return [index(item) for item in obj]
        if isinstance(obj, dict):
            if set(obj) == {'record_id','quote'}:
                ref = engine.quote_ref(obj, sources)
                key = (ref['record_id'], ref['quote'])
                if key not in indices:
                    n = str(len(table)+1)
                    indices[key] = n
                    table[n] = [key[0], *origins[key[0]], key[1]]
                return indices[key]
            return {key:index(val) for key,val in obj.items()}
        return obj
    body = index(notes)
    return {**body,'quote_columns':['record_id','speaker','homepage','date','quote'],'quotes':table}


def control_notes(public, target, output, questions):
    engine.bind(target, output)
    if 'notes' not in output:
        raise ValueError('missing notes array')
    sources = engine.public_sources(public)
    ids = {engine.question_id(q) for q in questions}
    notes = []
    for r in engine.rows(output, 'notes'):
        if r.get('question_id') is not None and r['question_id'] not in ids:
            raise ValueError('unknown note question_id')
        notes.append({'question_id':r.get('question_id'), 'note':engine.nonblank(r.get('note'),'note'),
                      'evidence':engine.citations(r.get('evidence', []), sources)})
    return {'target_id':target,'notes':notes}


def normalize_answer(item):
    out = dict(item)
    value = out.get('value')
    textual_withdrawal = isinstance(value, str) and value.strip() in {
        '无法确定', '无法推断', '无法推测', '信息不足', '材料不足', '不详', '弃答',
    }
    if 'value' in out and (scoring.is_abstention(value) or textual_withdrawal):
        out['value'] = None
    return out


def direct_answers(questions, raw):
    normalized = {**raw, 'answers':{q:normalize_answer(a) for q,a in raw['answers'].items()}}
    return engine.answers_for(questions, normalized)


def revise(public, questions, initial, raw):
    patches = {}
    for qid, p in raw['patches'].items():
        patch = normalize_answer(p)
        counter = patch.get('counterevidence')
        old = initial['answers'].get(qid,{}).get('value')
        if old is not None and patch.get('value') is None and isinstance(counter,dict):
            if counter.get('old_value') != old:
                patch.pop('counterevidence')
        patches[qid] = patch
    return engine.apply_patch(public, questions, initial, {**raw,'patches':patches})
