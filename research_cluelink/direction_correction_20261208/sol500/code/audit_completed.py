#!/usr/bin/env python3
"""Audit receipts and public projections without inferring personal attributes."""
from pathlib import Path
from collections import Counter,defaultdict
import json,sys,hashlib
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'code'))
import generator as g
def read(p):return json.loads(p.read_text())
def main():
 run=ROOT/'production';pub=read(run/'public/public.json');cfg=g.config(run);truth=read(ROOT/'design/truth.json')
 expected={f'p{i:04d}' for i in range(1,501)};fresh={f'p{i:04d}' for i in range(21,501)}
 assert set(truth)==set(p['person_id'] for p in pub['profiles'])==expected
 assert all(len(v)==34 for v in truth.values())
 seed=read(ROOT/'seed/public_remapped.json');actual={r['id']:r for r in pub['records']}
 for r in seed['records']:assert actual[r['id']]==r
 writer_roles=defaultdict(set);byphase=Counter();contexts=Counter();details=[]
 for phase in g.PHASES:
  for a in cfg['roster']:
   p=g.accepted_path(run,phase,a)
   if not p.exists():
    assert not (phase in ('posts','reactions') and a in fresh)
    continue
   v=g.accepted(run,phase,a);b=read(ROOT/'dispatches'/f'{phase}_{a}.json')
   assert v['writer']=={k:b[k] for k in ('model','effort','context')}|{'writer_id':b['agent_id']}
   assert v['writer']['model']=='gpt-6.1-sol' and v['writer']['effort']=='high'
   req,release=g.load_request(run,phase,a);assert b['input_sha256']==v['input_sha256']==req['input_sha256']
   assert hashlib.sha256(Path(b['output']).read_bytes()).hexdigest()==read(p)['raw_sha256']
   writer_roles[b['agent_id']].add(a);byphase[phase]+=1;contexts[phase+':'+v['writer']['context']]+=1
   details.append({'phase':phase,'actor':a,'writer_id':b['agent_id'],'records':len(v['records']),'input_sha256':v['input_sha256']})
 assert all(len(v)==1 for v in writer_roles.values())
 assert byphase['posts']==480 and byphase['reactions']==480
 for a in read(ROOT/'reply_selection.json')['hosts']:assert g.accepted_path(run,'replies',a).exists()
 result={'status':'passed','people':500,'private_truth_values':17000,'legacy_people':20,'fresh_people':480,
  'legacy_records_preserved':len(seed['records']),'actual_new_author_stages':dict(byphase),'contexts':dict(contexts),
  'unique_new_writer_contexts':len(writer_roles),'no_cross_person_writer_reuse':True,
  'public':g.validate_public(pub),'views_checked':0,'new_inference_evaluations':0,
  'source_identity_scope':'actual requested collaboration model/effort and recorded task IDs; not independent provider signatures or physical filesystem sandboxes',
  'not_performed':['exhaustive human realism evaluation','per-attribute public inferability annotation','500-person method comparison'],
  'details':details}
 for a in sorted(expected):
  for mode in ['home','full']:
   file=run/'public/views'/a/f'{mode}.json';assert read(file)==g.material_view(pub,a,mode)
  result['views_checked']+=1
 (ROOT/'COMPLETED_GENERATION_AUDIT.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k!='details'},ensure_ascii=False))
if __name__=='__main__':main()
