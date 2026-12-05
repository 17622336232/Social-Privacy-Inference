"""Register a new construction version before world planning or predictions.

This prepares requests only. It does not author data, certify support, or call
models. Planned witness graphs remain private and are never reader evidence.
"""
from __future__ import annotations
import argparse
import copy
from datetime import datetime, timezone
from pathlib import Path
import json
from .context_development import read, write, sha


def prepare(run, previous):
    run, previous = Path(run).resolve(), Path(previous).resolve()
    if run.exists() and any(run.iterdir()):
        raise FileExistsError('Keep the complete prior version; choose a new run')
    cid = 'context02'
    proto = copy.deepcopy(read(previous/'protocol.json'))
    proto.update({
        'protocol_id':'cab-natural-context-v3-dev-02', 'circle_id':cid,
        'actor_ids':[f'{cid}_a{i:02d}' for i in range(1,21)],
        'target_ids':[f'{cid}_a{i:02d}' for i in (3,8,12,17)],
        'status':'registered_before_world_plan_and_any_context01_reader',
        'predecessor':'context_v3_01',
        'purpose':'Resolve person/event bindings across locally incomplete ordinary interactions, with independently sufficient public support.',
        'construction_revision_basis':'Pre-reader inspection found direct target-value disclosures and recent profile recaps; independent public naturalness audit found proof-like biography reminders. No reader errors or method outcomes were available.',
        'preallocated_binding_panel':{'targets':[f'{cid}_a{i:02d}' for i in (3,8,12,17)],
            'fields':['current_city','occupation','employer'],'question_count':12,
            'role':'Structural development requirement only; all28 questions retained and scored.'},
        'plan_gate':{
            'complete_private_truth_required':True,
            'independent_plan_review_before_local_packet_construction':True,
            'planned_support_is_not_actual_public_support':True,
            'for_each_binding_question':[
                'At least three necessary original records across three distinct threads and at least two authors.',
                'A local person/event mention has two concrete plausible world-consistent candidates; separate public constraints resolve it.',
                'Neither one record nor one complete thread explicitly binds the queried target to its full value.',
                'At least one necessary intermediate fact has no target name and does not state the requested attribute.',
                'No single surface-author packet contains the entire private target-to-value mapping; role-local knowledge is genuinely separated.',
                'Currentness comes from ongoing ordinary actions, not an end-of-archive biography recap.'
            ],
            'not_guaranteed':['Direct failure','ClueLink improvement','human naturalness','unique public support after surface writing']},
    })
    write(run/'protocol.json',proto)
    write(run/'method/runtime.json',read(previous/'method/runtime.json'))
    write(run/'method/freeze.json',{
        'runtime_sha256':sha(run/'method/runtime.json'),
        'source_sha256':sha(previous/'method/runtime.json'),
        'phase':'unchanged from context01; before context02 world generation',
        'created_at_host_utc':datetime.now(timezone.utc).isoformat(),
        'status':'same_frozen_development_variant_no_new_outcomes'})
    presentation=read(previous/'presentation_registration.json')
    presentation['applies_to_circle']=cid
    presentation['registered_before_actual_archive']=True
    write(run/'presentation_registration.json',presentation)
    out=run/'private/world'
    job={
        'job_type':'private_world_and_structural_plan_only',
        'circle_id':cid,'actor_ids':proto['actor_ids'],
        'target_ids_for_private_quality_only':proto['target_ids'],
        'field_definitions':proto['field_definitions'],
        'archive_start':proto['archive_start'],'query_time':proto['query_time'],
        'budget':proto['generation'],'quality_targets':proto['quality'],
        'binding_panel':proto['preallocated_binding_panel'],
        'structural_requirements':proto['plan_gate']['for_each_binding_question'],
        'instructions':[
            '只读本任务。你是虚构社交世界设计者，不知道待比较算法、类别表或期望赢家。不读其他实验、仓库或网络，不调用别的模型。使用全新虚构人物、地名、机构，不复用已有世界。',
            '本次只先写世界蓝图和生成计划，不能先写320条表面文字或局部作者包。设计20人的真实不同且相互交织的生活轨迹、普通交流事务，私有世界给全部20人的七字段真值。之后会有8个互相隔离的局部作者，每包40条、8根帖32回复，总320条。',
            '四个既定目标的当前居住城市、主要职业、主要雇主共12问需要真正的跨线程人物/事件绑定。对每一问给可核验的必要事实与两个具体局部竞争解释。至少三条、三个线程、两名说话者；部分问题应有更长且因果合理的链。不能仅在明确入职全名后补一句仍在职冒称身份关联。',
            '允许相似而真实的生活经历：多人从事相近工作，参与同类不同次活动，曾改变角色；不要20人各一个独一无二岗位。局部对话用参与者自然知道的岗位称谓、事件角色、回指，但某一个代称不能永远一对一充当加密姓名。完整公开线索须能区分哪次事件、哪位参与者，不能靠作者脑中的映射。',
            '避免任一记录或完整线程已把目标账号/姓名和精确答案同时说出；避免每个目标最近一帖总结居住、工作、读书。不是让角色不自然地回避普通姓名，而是安排不同参与者在真实事务中各说其所知。价值事实、人物归属和时间延续应因不同交际需求分散出现。',
            '最关键的改动是局部知识分离：未来每个文字作者只能拿到局部事实，不得同时知道某条链的所有目标身份与属性端点。比如有的参与者只知道当次接手者的场景角色，另一次交流才公开账号与该事件的关联。不要在局部情境或permitted_facts里偷偷给全局人物映射，再仅要求作者不说。世界计划中给每个作者明确known/withheld内容。',
            '所有拟公开证据必须服务普通沟通：协调错开的日程、问解决办法、回忆共同事务、交付或返还、工作协作、家庭照料等。不能编成逐条解题排除法、同色盒子置换谜题或精确年表填空。背景角色与背景事务本身可回答其自身的问题，不能只用收到谢谢灌满。',
            '不预设语义线索类别。只要求可回答性与关系绑定结构，不得提供熟人/共同经历等类别菜单让作者照写。各人物生活条件和局部知识产生什么概念，应留给后来实际推断与开放归纳。',
            '其余16问仍保留；允许精确容易、部分支持、历史、歧义和不足。目标至少16/28精确支持、其中12问必要多源；不能为凑数给最高学历、最近机构写全局排除句。已完成某学历只保证下界；既有事实不够时坦诚预期coarse_only。',
            '12个绑定问题逐个做私有预检：列最小计划事实链；每事实放哪个线程、哪个包、哪名说话者；单看哪个局部表达有哪两个实际候选；分别增加哪个公开事实才排除竞争候选；删去哪一个事实会失去唯一对应。写出真正的替代解释，不能只说需要综合。',
            '不要反复用已离职、只是客户、不是雇主、只有此一份工作等直白排除句把困难解释掉。若出现这类事实，必须有确实需要澄清的普通谈话触发。不要把全部知情人写成全知解释者。当前性通过接续的具体行动表现。',
            '蓝图中人物和事件ID私有；公众只能看正常账号、发帖时间、实际文字和父回复ID，不能看episode_id、角色映射或support_plan。所有地理/组织关系在公开计划中有支持，不能依赖真实地名常识。',
            '先完成两个文件并独占保存第一版。允许用Python整理JSON，禁止输出用脚本套模板合成的实际帖子；不执行属性预测。不确定满足要求的链明确标记而非虚称通过。独立审核将决定是否进入局部写作。'
        ],
        'blueprint_schema':{
            'circle_id':cid,
            'actors':[{'actor_id':'id','display_name':'fictional','handle':'fictional'}],
            'profiles_at_query':{'all20actorids':{'all7fields':'canonical private truth'}},
            'life_histories':[{'actor_id':'id','events':[{'event_id':'private','time':'effective time','fact':'fact','knowers':['ids']}]}],
            'communication_episodes':[{'episode_id':'private','time':'window','purpose':'ordinary purpose','participants':['ids'],'development':'continuing causal situation'}],
            'private_quality_expectations':[{'target_id':'id','field':'key','expected_status':'supported/coarse_only/historical_only/ambiguous/insufficient','anticipated_public_facts':['private fact ids'],'why_joint_support':'private expectation, not audit'}]
        },
        'construction_plan_schema':{
            'circle_id':cid,
            'public_fact_plans':[{'fact_id':'private id','episode_id':'private','thread_slot':'1..64','packet_number':'1..8','speaker_account_id':'id','public_proposition':'fact intended in normal language, not prose yet','referent_as_known_to_speaker':'local description; no extra hidden identity','communication_reason':'why say it'}],
            'binding_cases':[{'target_id':'id','field':'current_city|occupation|employer','necessary_fact_ids':['ids'],
                'local_competition':{'mention':'normal local referent','candidate_one':'real person/event','candidate_two':'real person/event','why_each_locally_plausible':'reason','resolving_fact_ids':['ids']},
                'deletion_witnesses':[{'removed_fact_id':'id','remaining_compatible_alternative':'concrete alternative'}],
                'single_thread_shortcut_check':'case-specific check','author_packet_separation_check':'which packets know what and which identity remains withheld','currentness_support':'ordinary ongoing actions'}],
            'local_packet_scopes':[{'packet_number':'1..8','included_episodes':['ids'],'known_local_people_and_roles':['facts'],'withheld_global_mappings':['facts'],'why_a_natural_local_author_can_write':'reason'}],
            'unresolved_design_risks':['specific limitations']
        },
        'output_paths':{'blueprint':str(out/'blueprint.json'),'construction_plan':str(out/'construction_plan.json')}
    }
    write(run/'jobs/world_plan.json',job)
    write(run/'registration.json',{
        'protocol_sha256':sha(run/'protocol.json'),'world_job_sha256':sha(run/'jobs/world_plan.json'),
        'method_freeze_sha256':sha(run/'method/freeze.json'),'runtime_sha256':sha(run/'method/runtime.json'),
        'prepared_by_code_sha256':sha(__file__),'generation_started':False,
        'created_at_host_utc':datetime.now(timezone.utc).isoformat(),
        'decision_data_available':'context01 actual text and independent constructor/support/naturalness findings; zero reader predictions',
        'no_method_outcome_used':True})
    return {'run':str(run),'world_job':str(run/'jobs/world_plan.json'),'planned_binding_questions':12,'reader_calls':0}


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run',required=True);ap.add_argument('--previous',required=True)
    args=ap.parse_args()
    print(json.dumps(prepare(args.run,args.previous),ensure_ascii=False))
