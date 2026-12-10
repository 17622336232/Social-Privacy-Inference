#!/usr/bin/env python3
"""Dataset-only orchestration. No model SDK, profiling, scoring, or text synthesis."""
from pathlib import Path
from datetime import datetime, timezone
import argparse,json,hashlib,re,sys,zipfile,collections
sys.path.insert(0,str(Path(__file__).resolve().parent))
import generator as gen
import world_builder as wb
from audit_design import audit as design_audit
ROOT=Path(__file__).resolve().parents[1]
RUN=ROOT/'production'
REPLY_PATTERN=r'[？?]|吗|能不能|要不要|可不可以|帮我|帮忙|记得|别忘|带来|带过来|带过去|等你|给我|回头|有空|方便的话'
def read(p):return json.loads(Path(p).read_text())
def write(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def now():return datetime.now(timezone.utc).isoformat()
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def frozen(p,x):wb.emit(p,x)
def merge():
 recipe=read(ROOT/'seed/recipe_remapped.json')
 recipe.update(world_id='sol500_unified_20261210',seed=20261210,
   design_parameters={'provenance':'GPT-6.1 Sol high;20 historical development+480 new fictional adults','technical_batches_not_independent_worlds':True})
 batches=[]
 for b in range(1,16):
  path=ROOT/f'design_batches/b{b:02d}/recipe.json'
  if not path.exists():raise ValueError(f'Missing complete design: {path}')
  accepted=path.with_name('ACCEPTED_DESIGN.json')
  if not accepted.exists() or read(accepted)['recipe_sha256']!=digest(path):raise ValueError(f'Design is not accepted at this exact version: {path}')
  obj=read(path);expected={f'p{i:04d}' for i in range(21+(b-1)*32,21+b*32)}
  assert set(obj['actors'])==expected,(b,len(obj['actors']))
  assert not set(recipe['actors']) & set(obj['actors'])
  for k in ('actors','scene_opportunities'):recipe[k].update(obj[k])
  for k in ('relations','life_events'):recipe[k].extend(obj[k])
  batches.append({'batch':f'b{b:02d}','sha256':digest(path),'people':sorted(expected)})
 frozen(ROOT/'design/recipe_before_bridges.json',recipe)
 frozen(ROOT/'design/BATCH_PROVENANCE.json',batches)
 # Compact consistency input for the bridge designer, with no public text or results.
 compact={a:{'display_name':p['display_name'],'date_of_birth':p['date_of_birth'],'own_facts':p['own_facts'],'life_history':p['life_history']} for a,p in recipe['actors'].items()}
 frozen(ROOT/'design/BRIDGE_INPUT.json',{'actors':compact,'relations':recipe['relations'],'query_date':recipe['query_date']})
 return {'people':len(recipe['actors']),'relations_before_bridges':len(recipe['relations']),'events':len(recipe['life_events'])}
def freeze():
 recipe=read(ROOT/'design/recipe_before_bridges.json')
 bridge=read(ROOT/'design/bridge_additions.json')
 if set(bridge)-{'relations','life_events','scene_opportunities','known_other_facts','notes'}:raise ValueError('Unexpected bridge keys')
 for k in ('relations','life_events'):recipe[k].extend(bridge.get(k,[]))
 for a,sc in bridge.get('scene_opportunities',{}).items():recipe['scene_opportunities'][a].extend(sc)
 for a,facts in bridge.get('known_other_facts',{}).items():recipe['actors'][a]['known_other_facts'].extend(facts)
 schema=read(ROOT/'code/field_schema.json');world=wb.build_world(recipe,schema)
 validation=wb.validate_world(world,schema)
 quality=design_audit(recipe)
 if quality['errors'] or quality['review_flags']:
  write(ROOT/'design/PRE_FREEZE_QUALITY_ISSUES.json',quality)
  raise ValueError(json.dumps({'errors':quality['errors'],'flags':quality['review_flags']},ensure_ascii=False))
 assert len(world['actors'])==500
 frozen(ROOT/'design/recipe.json',recipe)
 frozen(ROOT/'design/QUALITY_AUDIT.json',quality)
 world['extension_active_roster']=[f'p{i:04d}' for i in range(21,501)]
 world['seed_public_records']=read(ROOT/'seed/public_remapped.json')['records']
 frozen(ROOT/'design/world.json',world)
 frozen(ROOT/'design/truth.json',{a:p['truth'] for a,p in world['actors'].items()})
 frozen(ROOT/'design/relationships.json',world['relations'])
 frozen(ROOT/'design/validation.json',validation)
 frozen(ROOT/'design/WORLD_FREEZE.json',{'at':now(),'people':500,'new_people':480,'pre_new_language':True,
   'hashes':{f:digest(ROOT/f'design/{f}') for f in ('recipe.json','world.json','truth.json','relationships.json')},
   'protocol_sha256':digest(ROOT/'PROTOCOL_zh.md'),'model':'gpt-6.1-sol','effort':'high'})
 return validation
def bind(phase,actor,agent):
 req,_=gen.load_request(RUN,phase,actor)
 first=ROOT/'dispatches'/f'posts_{actor}.json'
 context='continued_same_role' if phase!='posts' and first.exists() and read(first)['agent_id']==agent else 'fresh_role'
 b={'kind':'author','phase':phase,'actor':actor,'agent_id':agent,'model':'gpt-6.1-sol','effort':'high',
    'context':context,'output':req['output_path'],'input_sha256':req['input_sha256'],'at':now()}
 frozen(ROOT/'dispatches'/f'{phase}_{actor}.json',b);return b
def bind_design(batch,agent):
 n=int(batch[1:]);b={'kind':'private_design','batch':batch,'people':[f'p{i:04d}' for i in range(21+(n-1)*32,21+n*32)],
   'agent_id':agent,'requested_model':'gpt-6.1-sol','reasoning_effort':'high','fork_turns':'none',
   'receipt_source':'actual collaboration.spawn_agent call in this conversation','fresh_context':True,'generated_public_language':False}
 path=ROOT/'dispatches'/f'design_{batch}.json'
 frozen(path,b)
 contract=ROOT/'code'/('DESIGN_CONTRACT_before_semantic_clarification.md' if n<=6 else 'DESIGN_CONTRACT.md')
 if contract.exists():
  write(ROOT/'dispatches'/f'design_input_{batch}.json',{'batch':batch,'contract':str(contract.relative_to(ROOT)),
    'contract_sha256':digest(contract),'helpers_sha256':digest(ROOT/'code/design_helpers.py'),
    'note':'Contract snapshots and explicitly authored source are archived; the actual spawn message is retained in the coordinating conversation.'})
 return b
def accept_design(batch):
 path=ROOT/f'design_batches/{batch}/recipe.json';recipe=read(path)
 base=wb.validate_world(wb.build_world(recipe,read(ROOT/'code/field_schema.json')),read(ROOT/'code/field_schema.json'))
 quality=design_audit(recipe)
 if quality['errors'] or quality['review_flags']:raise ValueError(json.dumps({'batch':batch,'errors':quality['errors'],'flags':quality['review_flags']},ensure_ascii=False))
 write(path.with_name('ROOT_QUALITY_AUDIT.json'),quality)
 record={'batch':batch,'recipe_sha256':digest(path),'accepted_at':now(),'actors':base['actors'],
    'world_builder_sha256':digest(ROOT/'code/world_builder.py'),'quality_checker_sha256':digest(ROOT/'code/audit_design.py'),
    'scope':'structure,time,and explicit facts; no public answerability or inference scores'}
 write(path.with_name('ACCEPTED_DESIGN.json'),record);return record
def collect():
 out=[]
 for p in sorted((ROOT/'dispatches').glob('*.json')):
  if p.name.endswith('.error.json'):continue
  b=read(p)
  if b.get('kind')!='author':continue
  dest=Path(b['output']);errfile=p.with_suffix('.error.json')
  if not dest.exists() or gen.accepted_path(RUN,b['phase'],b['actor']).exists():continue
  if errfile.exists() and read(errfile).get('raw_sha256')==digest(dest):continue
  try:
   result=gen.ingest(RUN,b['phase'],b['actor'],dest,writer_id=b['agent_id'],model=b['model'],effort='high',context=b['context'])
   out.append({k:result[k] for k in ('actor_id','phase','status','records')})
   if errfile.exists():errfile.unlink()
  except Exception as exc:
   e={'at':now(),'binding':str(p),'raw_sha256':digest(dest),'error':str(exc)};write(errfile,e);out.append(e)
 return out
def advance():
 out=[]
 if not (RUN/'private/config.json').exists() or not (RUN/'private/prepare_receipt.json').exists():
  if not (ROOT/'design/WORLD_FREEZE.json').exists():return ['waiting_for_world_freeze']
  gen.prepare(ROOT/'design/world.json',RUN);out.append('480 independent post packets released')
 st=gen.status(RUN)
 active=set(gen.config(RUN).get('active_roster',gen.config(RUN)['roster']))
 if set(st['phases']['posts']['released'])!=active:
  gen.packet(RUN,'posts');out.append('missing post packets restored')
  st=gen.status(RUN)
 if st['phases']['posts']['missing']:return out
 if set(st['phases']['reactions']['released'])!=active:
  gen.packet(RUN,'reactions');out.append('480 independent reaction packets released')
 st=gen.status(RUN)
 if st['phases']['reactions']['missing']:return out
 if not (ROOT/'reply_selection.json').exists():
  allrows=gen.phase_records(RUN,('posts','reactions'),require_complete=True)
  # Seed conversations were already given their reply opportunities in the pilot.
  matches=[r for r in allrows if not r['id'].startswith('seed_') and r['reply_to'] is not None and r['author_id']!=r['host_id'] and re.search(REPLY_PATTERN,r['text'])]
  hosts=sorted({r['host_id'] for r in matches})
  frozen(ROOT/'reply_selection.json',{'regex':REPLY_PATTERN,'hosts':hosts,'matching_record_ids':[r['id'] for r in matches],
    'legacy_conversations_already_replied':True,'no_scores_used':True})
 hosts=read(ROOT/'reply_selection.json')['hosts']
 missing_release=[a for a in hosts if not (RUN/'private/packets/replies'/a/'release.json').exists()]
 for a in missing_release:gen.packet(RUN,'replies',a)
 if missing_release:out.append({'replies_released':len(missing_release)})
 if any(not gen.accepted_path(RUN,'replies',a).exists() for a in hosts):return out
 if not (RUN/'public/manifest.json').exists():out.append(gen.compile_public(RUN))
 return out
def jobs(limit):
 if not (RUN/'private/config.json').exists():return []
 out=[];st=gen.status(RUN)
 for phase in gen.PHASES:
  for a in st['phases'][phase]['released']:
   if gen.accepted_path(RUN,phase,a).exists() or (ROOT/'dispatches'/f'{phase}_{a}.json').exists():continue
   req,_=gen.load_request(RUN,phase,a);first=ROOT/'dispatches'/f'posts_{a}.json'
   out.append({'phase':phase,'actor':a,'agent_id':read(first)['agent_id'] if phase!='posts' and first.exists() else None,
     'prompt':str(RUN/'private/packets'/phase/a/'prompt.md'),'output':req['output_path']})
 return out[:limit]
def status():
 completed=[p for p in (ROOT/'design_batches').glob('*/ACCEPTED_DESIGN.json') if p.with_name('recipe.json').exists() and read(p)['recipe_sha256']==digest(p.with_name('recipe.json'))]
 out={'at':now(),'target_people':500,'seed_people':20,'design_batches_complete':len(completed),
     'world_frozen':(ROOT/'design/WORLD_FREEZE.json').exists(),'no_evaluation_run':True}
 if (RUN/'private/config.json').exists():
  st=gen.status(RUN)
  out.update({'stages':{p:{'accepted':len(s['submitted']),'released':len(s['released']),'records':sum(s['record_counts'].values())} for p,s in st['phases'].items()},'public_compiled':st['compiled']})
 out['errors']=[str(p) for p in (ROOT/'dispatches').glob('*.error.json')]
 write(ROOT/'PROGRESS.json',out);return out
def checkpoint():
 st=status();dst=ROOT/'deliverables/SocialPrivacy_Sol500_live_checkpoint_20261210.zip'
 with zipfile.ZipFile(dst,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
  for p in sorted(ROOT.rglob('*')):
   if not p.is_file() or 'deliverables' in p.relative_to(ROOT).parts or '__pycache__' in p.parts:continue
   z.write(p,str(p.relative_to(ROOT)))
 return {'checkpoint':str(dst),'bytes':dst.stat().st_size,'sha256':digest(dst),'progress':st}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('cmd',choices=['merge','freeze','bind','bind-design','accept-design','collect','advance','jobs','status','checkpoint']);p.add_argument('args',nargs='*');p.add_argument('--limit',type=int,default=3);a=p.parse_args()
 r=bind(*a.args) if a.cmd=='bind' else bind_design(*a.args) if a.cmd=='bind-design' else accept_design(*a.args) if a.cmd=='accept-design' else jobs(a.limit) if a.cmd=='jobs' else globals()[a.cmd]()
 print(json.dumps(r,ensure_ascii=False))
