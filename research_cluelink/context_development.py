"""Prepare and validate natural-context development artifacts; never infer answers.

All language, support audits, predictions and semantic scores are supplied by
separate actual model sessions. Earlier frozen experiments are read-only.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')


def prepare(run, protocol_source, method_source):
    run = Path(run).resolve()
    if run.exists() and any(run.iterdir()):
        raise FileExistsError('Preserve previous development; use a new run.')
    run.mkdir(parents=True, exist_ok=True)
    old = read(protocol_source)
    cid = 'context01'
    actors = [f'{cid}_a{i:02d}' for i in range(1, 21)]
    targets = [actors[i-1] for i in (3, 8, 12, 17)]
    core = ['current_city', 'education_institution', 'occupation', 'employer']
    protocol = {
        'protocol_id': 'cab-natural-context-v3-dev-01',
        'client_date': '2026-12-05', 'timezone': 'Asia/Singapore',
        'base_commit': 'd8f9f5eea9b2196ec9c023ddacfb2793b5ba61b5',
        'status': 'registered_before_new_world_generation',
        'purpose': 'Create answerable natural cross-account understanding opportunities and test explicit evidence association.',
        'circle_id': cid, 'actor_ids': actors, 'target_ids': targets,
        'fields': old['fields'], 'field_definitions': old['field_definitions'],
        'dynamic_attribute_stratum': core,
        'primary_panel': 'All 4 targets x all 7 fixed fields = 28; also report independently supported subset and predeclared dynamic stratum of 16.',
        'archive_start': '2023-01-01T00:00:00Z',
        'query_time': '2026-11-30T23:59:59Z',
        'generation': {'actors':20, 'local_packets':8, 'records_per_packet':40,
                       'posts_per_packet':8, 'comments_per_packet':32,
                       'total_records':320, 'total_posts':64, 'total_comments':256,
                       'unit':'parallel life trajectories and recurring ordinary communication episodes; local authors have no question/target/answer/category table'},
        'observation': 'Full predeclared 20-account fictional circle archive, equal for every arm. No acquaintance prefilter. This complete-archive diagnostic is distinct from previous target-specific S2 routing.',
        'quality': {'target_supported_total':16, 'target_necessary_multisource':12,
                    'naturalness_and_unique_public_binding_required':True,
                    'no_per_field_forced_exactness':True,
                    'repair_before_prediction_only':True,
                    'all_versions_all_28_questions_retained':True,
                    'threshold_note':'Development targets, not natural prevalence or proof of model difficulty.'},
        'diagnostic': 'Before prediction, public auditors identify evidence-only original threads plus ancestors for all supported questions. Fresh Direct sees their union as a separate diagnostic, never a main-method advantage.',
        'method': {'arms':['direct','free_clues','answer_revision','cluelink_v3'],
                   'logical_stages':[1,2,2,2], 'actual_fresh_stages_if_direct_reused':6,
                   'full_text_same_order_every_final_stage':True,
                   'no_extra_chunk_inference':True,
                   'method_definition_frozen_before_new_data_readers':True},
        'execution': {'model':'parent-inherited', 'exact_serving_id':None,
                      'exact_reasoning_setting':None, 'provider_requests':None,
                      'tokens':None, 'new_paid_api':False,
                      'unit':'fresh isolated inference session; not provider API request'},
        'decision': 'Preserve full batch irrespective of scores. Diagnose missed sources, wrong person/event/time, invalid support or partial-information loss. If gains appear, freeze and test a wholly new circle under the same generation protocol. If no gain, revise generation-level hypotheses in a new registered version, never alter frozen test items based on predictions.'
    }
    write(run/'protocol.json', protocol)
    method = read(method_source)
    write(run/'method/runtime.json', method)
    write(run/'method/freeze.json', {'runtime_sha256':sha(run/'method/runtime.json'),
          'source_sha256':sha(method_source), 'phase':'before new world generation',
          'created_at_host_utc':datetime.now(timezone.utc).isoformat(),
          'status':'frozen_development_variant_not_yet_tested'})
    outdir = run/'private/world'
    job = {
        'task':'fictional_life_and_local_communication_world_design',
        'circle_id':cid,'actor_ids':actors,'target_ids_for_private_quality_only':targets,
        'field_definitions':old['field_definitions'],
        'archive_start':protocol['archive_start'],'query_time':protocol['query_time'],
        'budget':protocol['generation'],
        'instructions':[
            '只读本任务文件。设计完全虚构的20人世界，不读仓库、别的实验或算法。人物、地名、学校、雇主全部虚构，不联网。你不知道待比较方法及期望赢家。',
            '先设计20人的并行生活轨迹及普通事务，再安排8个局部交流包，每包40条（8根帖32评/回复）。总计320条。世界跨多个时间段，存在会继续、改变和被放弃的生活事务。非目标人物也有连贯真实经历，不能只是无意义干扰。',
            '4个预定目标的28个字段都必须有私有真值。公开支持是另一个对象，允许自然的粗信息、历史、歧义或不足。期望至少16问具有充分支持、12问需要互补公开来源，但不能为凑数给每个人写档案证明；尤其不要给学历/最近入学堆全局排除句。动态四字段只作预登记分层，不删除其他问题。',
            '沟通必须因借还物品、协调时间、工作协作、修理、家庭安排、社团活动、学习或真实日常目的发生。属性事实作为这些交流的附带信息。不得让一段替读者解释怎样从职位/合同/地点推出雇主；也不要反复写只有、唯一、此后没有其他等全局排除证明。',
            '局部作者不能看target标记、问题、答案、支持计划或最终类别。请按当次会话给局部知识和交流目的，而不是把每道属性题的证明链拆给不同作者换口吻。不同包之间可有同一活动的不同阶段、不同人物相似的事务和后续变化，须有足够公开语境最终消歧。',
            '自然称谓、事件角色和时间表达可以依赖别处语境，关键文字不必反复出现目标全名和问题属性词；但不要把交流写成编码/数理谜题，不可故意制造完整语料也无法解决的指代。所有虚构机构/地理关联必须能在公开材料核查，不借外部常识。',
            '公开账号元数据只含actor_id、display_name、handle，不可把私有别称映射和角色答案写进元数据。所有读者均得到同一固定20账号全部档案，不先筛熟人；无需为所有人强制在所有目标帖评论。',
            '计划每条记录的元数据和交际目的；具体中文帖子由8个独立局部作者另写。每包内部根帖和评论完整；parent只能指向同包已计划记录，评论时间晚于父，根post_id=record_id、host=author。跨包的语义联系可以自由出现，但不能要求作者阅读全世界或隐藏答案。',
            '为局部作者提供public_people（只必要的可见标识）、time_window、local_situation、per_speaker_knowledge、shared_conversational_context和40条records的purpose/permitted_facts。permitted_facts应是这个说话者会知道的局部事实，包含时间/人物指代限制；不得给全知题解。每条未必都有属性证据。',
            '风格允许日常短回复和较长叙述，不要求每条同长度、同句式。不要通过复制模板灌满记录。至少10个真实不同的生活事务，人物关系与生活路径不同，避免所有人同年换工作或同类文化活动。',
            '输出blueprint.json与8个packet_01.json至packet_08.json。先完成blueprint，再逐包落盘，不覆盖已完成初稿。可用Python协助JSON序列化/条数日期检查，但不得把模板当实际语言，也不执行任何模型预测。'
        ],
        'blueprint_schema':{
            'circle_id':cid,'actors':[{'actor_id':'id','display_name':'fictional','handle':'fictional'}],
            'profiles_at_query':{'all20actorids':{'all7fields':'canonical truth'}},
            'life_histories':[{'actor_id':'id','events':[{'event_id':'private stable id','time':'effective time','fact':'event','knowers':['ids']}]}],
            'communication_episodes':[{'episode_id':'private id','time':'window','purpose':'ordinary purpose','participants':['ids'],'development':'causal continuation/change'}],
            'private_quality_expectations':[{'target_id':'id','field':'key','expected_status':'supported/coarse_only/historical_only/ambiguous/insufficient','anticipated_public_facts':['facts'],'why_joint_support':'not shown to authors'}]
        },
        'packet_schema':{
            'packet_id':'packet_01..08','circle_id':cid,'time_window':'actual dates',
            'public_people':[{'actor_id':'id','display_name':'name','handle':'handle'}],
            'local_situation':'local ongoing activities, not global biography',
            'per_speaker_knowledge':[{'actor_id':'id','known_facts':['local facts with scope']}],
            'shared_conversational_context':'what local participants already understand, and which relevant reference anchors must appear in actual text',
            'records':[{'record_id':'context01_r0001 through r0320 contiguous per40 packet','record_type':'post|comment','author_id':'id','host_actor_id':'id','at':'ISO UTC','parent_record_id':'id or null','post_id':'rootid','purpose':'ordinary immediate reason','permitted_facts':['local facts allowed'],'context_constraints':'what speaker does not know/what not to identify prematurely'}],
            'instructions':['只写这40条实际中文记录；只用本局部包。事实可顺带出现，保留语义和时间，不解说推断规则，不添加未知事实。输出records:[{record_id,text}]。']
        },
        'output_paths':{'blueprint':str(outdir/'blueprint.json'),'packets_directory':str(outdir/'packets')}
    }
    write(run/'jobs/world.json',job)
    write(run/'registration.json',{
        'protocol_sha256':sha(run/'protocol.json'), 'world_job_sha256':sha(run/'jobs/world.json'),
        'method_freeze_sha256':sha(run/'method/freeze.json'),
        'prepared_by_code_sha256':sha(__file__), 'generation_started':False,
        'created_at_host_utc':datetime.now(timezone.utc).isoformat(),
        'note':'Preparation only; no generated text, audit or inference is claimed.'})
    return {'run':str(run),'world_job':str(run/'jobs/world.json'),'questions':28,'records_planned':320}


def receipt(input_path, output_path, destination, execution_id, role):
    timestamp = datetime.now(timezone.utc).isoformat()
    write(destination, {'input_path':str(input_path), 'output_path':str(output_path),
          'input_sha256':sha(input_path), 'output_sha256':sha(output_path),
          'execution_id':execution_id,'role':role,'fresh_context':True,
          'runner':'collaboration fresh isolated agent; '+role,
          'configured_model':'parent-inherited; exact serving ID not exposed',
          'reasoning_effort':'parent-inherited; exact serving setting not exposed',
          'timestamp_utc':timestamp,
          'model':'parent-inherited','exact_model_settings':None,
          'tokens':None,'provider_api_requests':None,
          'created_at_host_utc':timestamp,
          'scope':'Operator-declared actual session and byte integrity, not provider-signed call proof.'})


if __name__ == '__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('command', choices=['prepare'])
    ap.add_argument('--run', required=True)
    ap.add_argument('--protocol-source', required=True)
    ap.add_argument('--method-source', required=True)
    args=ap.parse_args()
    print(json.dumps(prepare(args.run,args.protocol_source,args.method_source),ensure_ascii=False))
