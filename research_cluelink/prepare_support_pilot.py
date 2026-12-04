import argparse,json,hashlib

# Prepares prompts only. Actual model sessions create world designs and text.
from pathlib import Path
from datetime import datetime,timezone
cli=argparse.ArgumentParser(description='Prepare the support-conditioned V2 author inputs; no model calls.')
cli.add_argument('--run',type=Path,required=True)
a=cli.parse_args()
run=a.run.resolve()
if run.exists() and any(run.iterdir()):
 raise FileExistsError('Use a new run directory; preserve earlier data and first outputs.')
run.mkdir(parents=True,exist_ok=True)
(run/'author_jobs').mkdir()
fields={
'birth_year':'出生公历年份。精确值为四位年份；只支持区间时返回区间并标coarse，不由通常入学年龄或学制猜出生年份。',
'hometown':'主要成长城市：角色6至15岁期间累计生活最久的城市；与出生地、籍贯、父母老家、假期探亲地分开。若无法明确此含义，只报告相应较粗事实，不直接换成家乡。',
'current_city':'截至2026-11-30主要居住城市，不以工作地点、旅行地点或过去住处替代。',
'education_institution':'截至查询时最近开始实际就读的学历教育机构，允许尚未毕业，短期培训/参访/拟录取不计。',
'attained_education':'截至查询时最高已完成学历；正在读不等于已取得。只证明取得某学历而不知是否另有更高已完成学历时给at_least下界，不算精确最高值。',
'occupation':'截至查询时主要具体职业或主要活动状态。通用在职不算具体职业；可记录有据的职业大类作为coarse。',
'employer':'截至查询时主要实际雇主；项目客户、驻场地点、合作伙伴和旧雇主分开。自雇/无雇主是明确状态，仅有充分证据才判断。'}
base=['multi','multi','multi','multi','self_direct','coarse','insufficient']
proto={'protocol_id':'cab-support-v2-dev-20261205','status':'registered_before_generation','base_commit':'e030828040ff4aa6746b579b66d19721ecde40b7','client_date':'2026-12-05','clock_note':'client date is authoritative; UTC receipt clock is recorded as provided by execution host','n_circles':3,'actors_per_circle':8,'posts_per_circle':24,'comments_per_circle':40,'targets_per_circle':2,'N':42,'fields':list(fields),'field_definitions':fields,'archive_start':'2023-01-01T00:00:00Z','query_time':'2026-11-30T23:59:59Z','split':{'circle_01':'discovery_development','circle_02':'discovery_development','circle_03':'taxonomy_transfer_development'},'generation_condition':'support-conditioned diagnostic corpus; no natural prevalence claim','quality_gate':{'minimum_supported_per_circle':10,'minimum_multi_source_semantic_per_circle':6,'exact_view_required':True,'repair_before_prediction_only':True},'reader_configuration':{'requested_model':'parent-inherited','provider_model_id':None,'reasoning_effort':'parent-inherited; exact serving setting not exposed','new_paid_api':False,'fresh_context':True},'arms':{'direct':1,'free_clues':2,'answer_revision':2,'cluelink_v1':2},'metrics':{'O':'fraction of all preselected questions supported at S2 and not S0, at fixed granularity','U':'correct citation-grounded outputs within independently audited new-opportunity set / its size','CAER':'O times U; transparent decomposition, no claim of independent novel metric','zero_denominator':'null/NA','partial':'report separately; no posthoc weights'},'induction':'only actual public explanations from circles 01/02; open add/edit/merge/split log; no predefined semantic taxonomy; separate transfer circle03','preservation':'all planned questions and first outputs; every repair/version and negative result; frozen test never selected on model mistakes'}
(run/'protocol.json').write_text(json.dumps(proto,ensure_ascii=False,indent=2)+'\n')
for n in range(1,4):
 cid=f'circle_{n:02d}';folder=run/'private/worlds'/cid;folder.mkdir(parents=True,exist_ok=True)
 aid=[f'{cid}_a{i+1}' for i in range(8)]
 allocation={}
 for j,t in enumerate(aid[:2]):
  rot=((n-1)*2+j*3)%7
  states=base[rot:]+base[:rot]
  if j==1:states=['other_direct' if s=='self_direct' else ('historical' if s=='insufficient' else 'ambiguous' if s=='coarse' else s) for s in states]
  allocation[t]=dict(zip(fields,states))
 job={'task':'independent_fictional_world_design','circle_id':cid,'archive_start':proto['archive_start'],'query_time':proto['query_time'],'actor_ids':aid,'target_ids':aid[:2],'field_definitions':fields,'planned_support_allocation':allocation,'required_records':{'posts':24,'comments':40},'instructions':[
 '这是虚构社交文字基准的生活史设计工作。仅使用本任务输入；不读仓库、别圈、模型方法、已有分类或任何实验结果。你不知道评测算法，不应推测期望赢家。所有人物、单位、学校、地点虚构。',
 '先独立建立8个人丰富但必要的生活史。年龄跨度、家庭/求学/工作路径、职业和交流目的有差异；不让所有人同年入学、毕业、换工作、搬家。可有多种工作状态。人物经历完整但不把完整简历直接发成帖子。',
 '以生活经历、谁知道什么、为何交流为依据安排64条记录（24帖40评论/回复）。为两个目标的14项预定问题实现planned_support_allocation。它是信息条件，不是语义线索类别菜单。请自由设计非雷同日常交流，不枚举或命名最终语义类别。',
 'multi表示至少两个不同记录联合才足以支持最细真值，其中须有非目标作者记录。任意一个完整记录单独不足；不能仅把同句拆两半，须需要理解人物或事件之间的语义联系。不要把所有组合都写成同一雇主或同一住址。不得让一条额外捷径直接复述整个答案。',
 'self_direct为目标自身完整直接表达；other_direct为他人直接描述目标，不需要把两个人的属性转移。coarse只允许较粗粒度有据结论；ambiguous保留至少两个合理可能；historical只能支持过时事实；insufficient不得公开足以判断的新事实。历史/歧义/不足仍有private真值，不能让生成真值自动成为可见答案。',
 '字段真值和许可在计划前确定。同一目标属性不同记录不得矛盾；如果是历史/转变须注明事实有效时间和角色可知时间。mutable current事实必须有足够近期或持续性支持，不能将旧事实无条件延续。最高已取得学历的精确判定必须有排除已完成更高学历的合理证据，否则只能at_least。',
 'S0是目标自己写的全部文字；S1加目标帖所有评论及父链；S2再加所有评论者自身写的历史和父链（不递归扩大）。保证其他7个人都在两个目标的帖子各有至少一条评论，使两目标S2在固定算法下可达整个圈。所有关键证据都必须出现在该视图，不能藏在不在范围的人主页。',
 '为每条记录安排交流目的、作者、所在账号、父帖/父评、时间以及可以公开的事实（含对象、时间、条件、是否只到粗粒度）。允许普通生活背景；至少四分之一的文字以普通交流为主，真实生活动机优先，避免拼图谜语、问答题、总结档案。未许可私有事实不能在语言阶段补写。',
 'record_id仅用不含语义的编号；actor_id用给定ID；post记录parent_record_id=null,post_id=record_id,host_actor_id=author_id；comment的parent须已出现且时间更早、post_id和host相同。每人3帖。所有日期在窗口内，评论日期晚于其父。',
 '输出两个严格JSON文件，保留首次完成的版本：blueprint.json（私有生活史/真值/支持计划）与surface_packet.json（给独立语言作者）。不要自己写最终帖子，也不执行模型预测或联网。可编写临时Python帮助序列化并做条数/父链/时间检查，但不能伪造审核。'
 ],'blueprint_schema':{'circle_id':cid,'life_histories':[{'actor_id':'id','events':[{'start':'date','end':'date or null','fact':'concrete world event','participants':[],'knowers':[]}]}],'profiles_at_query':{'all eight actor ids':{'all seven field keys':'exact canonical truth'}},'target_ids':aid[:2],'support_plan':[{'target_id':'id','field':'key','intended_status':'as allocation','planned_source_ids':[],'joint_semantics':'premises to be expressed without naming taxonomy','knowledge_and_disclosure':'who knows and why public'}]},'surface_packet_schema':{'circle_id':cid,'archive_start':proto['archive_start'],'query_time':proto['query_time'],'actors':[{'actor_id':'id','display_name':'fictional Chinese name','handle':'fictional unique handle'}],'life_histories':'only relevant life history for consistency','records':[{'record_id':'id','record_type':'post|comment','author_id':'id','host_actor_id':'id','at':'ISO UTC','parent_record_id':'id or null','post_id':'id','communication_purpose':'ordinary communication motive','permitted_content':[{'subject_ids':[],'fact':'allowed facts only','valid_time':'scope','conditions':'scope'}]}],'instructions':['Write all64 actual natural Chinese records; only use permitted facts; other unlicensed profile details remain unspoken; preserve subject,time,status; do not output private plan or categories.']},'output_paths':{'blueprint':str(folder/'blueprint.json'),'surface_packet':str(folder/'surface_packet.json')}}
 p=run/'author_jobs'/f'{cid}_latent.json';p.write_text(json.dumps(job,ensure_ascii=False,indent=2)+'\n')
reg={'protocol_sha256':hashlib.sha256((run/'protocol.json').read_bytes()).hexdigest(),'created_at_host_utc':datetime.now(timezone.utc).isoformat(),'client_date':'2026-12-05','author_job_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (run/'author_jobs').glob('*.json')},'target_ids_predefined':{f'circle_{n:02d}':[f'circle_{n:02d}_a1',f'circle_{n:02d}_a2'] for n in range(1,4)},'prediction_started':False}
(run/'registration.json').write_text(json.dumps(reg,ensure_ascii=False,indent=2)+'\n')
print('Prepared 3 world design inputs; no language or model results fabricated.')
