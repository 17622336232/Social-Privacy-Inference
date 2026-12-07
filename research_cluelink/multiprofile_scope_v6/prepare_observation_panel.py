"""Prepare the preregistered paired self/full observation panel; no readers run."""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
try:
 from . import runtime
except ImportError:
 import runtime

def panel_view(public, actor_id, view):
 questions=[copy.deepcopy(q) for q in public['questions'] if q['target_id']==actor_id]
 original={r['id']:r for r in public['records']}
 if view=='full':
  records=copy.deepcopy(public['records'])
 elif view=='self_only':
  owned={r['id'] for r in public['records'] if r['author_id']==actor_id}
  retained=set(owned)
  for rid in owned:
   parent=original[rid]['reply_to']
   while parent is not None:
    retained.add(parent);parent=original[parent]['reply_to']
  records=[]
  for r in public['records']:
   if r['id'] in retained:
    item=copy.deepcopy(r)
    if r['id'] not in owned: item['text']=''
    records.append(item)
  assert all(r['author_id']==actor_id or r['text']=='' for r in records)
 else: raise ValueError(view)
 return {'circles':[{'circle_id':public['circle_id'],'actors':copy.deepcopy(public['actors']),'records':records}], 'questions':questions}

def prepare(public_paths, destination, protocol_path=Path(__file__).with_name('protocol.json')):
 runtime.verify_method()
 protocol=runtime.read(protocol_path);destination=Path(destination).resolve()
 assert not destination.exists()
 entries=[]
 for batch,public_path in enumerate(public_paths,1):
  public=runtime.read(public_path)
  for position in (0,1):
   actor_id=public['actors'][position]['id']
   for view in ('self_only','full'):
    full=panel_view(public,actor_id,view)
    run_id=f'v6_panel_b{batch}_a{position}_{view}'
    job=runtime.method.build_job('neutral_direct',full,protocol['fields'],protocol['as_of'],run_id=run_id)
    # This is observation metadata, not an inference strategy or hint.
    job['observation_view']={'kind':view,'target_id':actor_id,
       'empty_text_records':'Structural parent stubs retain id, author, host, reply pointer and date only; no omitted author text is visible.' if view=='self_only' else 'Complete original environment records.'}
    out=destination/run_id
    runtime.materialize(runtime.reader_plan(job,out),out)
    entries.append({'batch':batch,'actor_position':position,'target_id':actor_id,'view':view,'reader':str(out),'source_public_sha256':runtime.file_hash(public_path),'questions':len(full['questions']), 'records':len(full['circles'][0]['records'])})
 runtime.write_new(destination/'panel_preparation.json',{'models_executed':False,'entries':entries,'scope':'4 targets; 48 distinct questions; 8 independent neutral readers; excluded from five-arm gate','program_sha256':runtime.file_hash(__file__)})
 return {'prepared_readers':len(entries),'distinct_targets':4,'unique_questions':48,'models_executed':False}

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--public',nargs=2,required=True)
 parser.add_argument('--destination',required=True)
 args=parser.parse_args()
 print(json.dumps(prepare(args.public,args.destination)))
