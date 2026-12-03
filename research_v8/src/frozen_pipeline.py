"""Public-only execution preparation for the finite V8.2 selection pipeline.

No model calls and no gold/score inputs. Fixed first-session prompts are reused
verbatim from development; second sessions differ only in prior representation.
"""
from __future__ import annotations
import argparse
import copy
import datetime as dt
import json
import os
import shlex
import subprocess
from pathlib import Path
import experiment_io as io
from prepare_development_revision import direct_schema, _write_compact_new, _components
from prepare_prediction_jobs import COMMON, TYPED
from prepare_graph_guided_synthesis import GUIDANCE
from public_relation_features import extract_features
from source_graph_revision import object_digest
from evidence_output_policies import postprocess_prediction
import source_graph_compiler_v2 as v2
import source_graph_compiler_v3 as v3

ROOT=Path(__file__).resolve().parents[1]
FIRST_ARMS=('direct','graph_prompt','source_graph')
SECOND_ARMS={'direct_refinement':'direct','graph_refinement':'graph_prompt','graph_synthesis':'source_graph'}

def check_freeze(path):
    path=Path(path).resolve();record=json.loads(path.read_text())
    for entry in record['artifacts']:
        p=(path.parent/entry['path']).resolve()
        if not p.is_file() or io.digest(p)!=entry['sha256']:
            raise ValueError('Changed frozen artifact: '+entry['path'])
    return record

def freeze_selection(args):
    out=Path(args.output_dir).resolve()
    protocol=json.loads(Path(args.protocol).read_text())
    if (out/'freeze_receipt.json').exists():raise FileExistsError(out/'freeze_receipt.json')
    out.mkdir(parents=True,exist_ok=True)
    io.write_new(out/'protocol.json',protocol)
    frozen={Path(args.protocol).resolve(),out/'protocol.json'}
    frozen.update((ROOT/'src').glob('*.py'))
    frozen.update((ROOT/'design').glob('SOURCE_GRAPH*.json'))
    frozen.update((ROOT/'design').glob('SOURCE_GRAPH*.txt'))
    frozen.update((ROOT/'design').glob('DEVELOPMENT_REVISION_V1*.txt'))
    frozen.update({ROOT/'design/EVALUATION_ENDPOINTS_V1.txt',ROOT/'design/ZERO_POSITIVE_WORLD_METRICS.txt',ROOT/'design/ANONYMOUS_CLAIM_AUDIT.txt'})
    for entry in protocol['worlds']:
        frozen.update(Path(entry[k]).resolve() for k in ['packet','public_reference'])
    for f in protocol.get('development_fitted_artifacts',[]):frozen.add(Path(f).resolve())
    record={'protocol_version':protocol['protocol_version'],'protocol_sha256':object_digest(protocol),
            'frozen_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'selection_predictions_at_freeze':0,
            'artifacts':[{'path':os.path.relpath(p,out),'sha256':io.digest(p),'bytes':p.stat().st_size} for p in sorted(frozen)],
            'scope':'Finite candidate code, all public inputs/references and selection rule frozen before selection predictions. No confirmation tuning.'}
    io.write_new(out/'freeze_receipt.json',record)
    print(json.dumps({'freeze':str(out/'freeze_receipt.json'),'sha256':io.digest(out/'freeze_receipt.json'),'artifacts':len(record['artifacts'])}))

def first(args):
    check_freeze(args.freeze)
    # The existing preparer contains the exact development prompts and schema.
    subprocess.run(['python',str(ROOT/'src/prepare_prediction_jobs.py'),'--packet',args.packet,'--stage',args.stage,'--arms',*FIRST_ARMS],check=True)

def second(args):
    frozen=check_freeze(args.freeze)
    out=ROOT/'experiments'/args.stage
    wid=args.world_id; arm=args.arm; prior_arm=SECOND_ARMS[arm]
    prior=ROOT/'experiments'/args.first_stage/f'{args.first_stage}_{wid}_{prior_arm}'
    prior_input=prior.with_suffix('.input.json');old=json.loads(prior_input.read_text())
    raw_path=prior/'raw.json';raw=json.loads(raw_path.read_text())
    if io.validate(old,raw):raise ValueError('Invalid first output: preserve failure, do not silently repair semantic fields')
    features=extract_features(old['world'],permutations=64,seed=20261203)
    graph_contract=json.loads((ROOT/'design/SOURCE_GRAPH_V2.schema.json').read_text())
    # Same strong semantic guidance for all second readers, including direct.
    method=TYPED+'\n'+(ROOT/'design/SOURCE_GRAPH_STRONG_PROMPT_CONTROL.txt').read_text()+'\n'+(ROOT/'design/SOURCE_GRAPH_V2_STRONG_PROMPT_CONTROL.txt').read_text()
    jid=f'{args.stage}_{wid}_{arm}'
    packet={'job_id':jid,'output_kind':'direct','actual_model_required':'gpt-6.1-sol','reasoning_required':'low',
        'session':2,'protocol_sha256':frozen['protocol_sha256'],
        'session_instructions':'Fresh fork_turns=none session. Read this complete input only. Current shared_repair_instructions and revision_output_instructions override one-pass wording. No truncation, other runs, grades, private labels or external evidence.',
        'task_instructions':COMMON,'method_instructions':method,
        'shared_repair_instructions':(ROOT/'design/DEVELOPMENT_REVISION_V1_SHARED_REPAIR.txt').read_text(),
        'revision_output_instructions':GUIDANCE if arm=='graph_synthesis' else (ROOT/'design/DEVELOPMENT_REVISION_V1_DIRECT_REPAIR.txt').read_text(),
        'world':copy.deepcopy(old['world']),'public_interaction_features':features,
        'previous_output':raw,'previous_output_sha256':object_digest(raw),
        'predecessor':{'arm':prior_arm,'representation':'fallible source graph' if prior_arm=='source_graph' else 'fallible prior answer'},
        'output_contract':direct_schema(graph_contract)}
    ip=out/f'{jid}.input.json';run=out/jid;_write_compact_new(ip,packet)
    record={'job_id':jid,'world_id':wid,'arm':arm,'model':'gpt-6.1-sol','reasoning':'low','fork_turns':'none',
            'input':str(ip),'input_sha256':io.digest(ip),'input_bytes':ip.stat().st_size,
            'input_components':_components(packet,ip.stat().st_size),'source_count':len(packet['world']['sources']),
            'run_dir':str(run),'output':str(run/'raw.json'),'previous_output_sha256':io.digest(raw_path),
            'first_session_input_bytes':prior_input.stat().st_size,'first_session_raw_bytes':raw_path.stat().st_size,
            'freeze_path':str(Path(args.freeze).resolve()),'sessions':2,'status':'prepared_not_run'}
    record['start_command']=shlex.join(['python',str(ROOT/'src/revision_io.py'),'start','--input',str(ip),'--run-dir',str(run),'--worker-id',jid,'--model','gpt-6.1-sol','--reasoning','low','--freeze',str(Path(args.freeze).resolve())])
    record['finish_command']=shlex.join(['python',str(ROOT/'src/revision_io.py'),'finish','--run-dir',str(run),'--output',str(run/'raw.json')])
    io.write_new(out/f'{jid}.job.json',record)
    print(json.dumps(record,ensure_ascii=False))

def postprocess_first(args):
    check_freeze(args.freeze)
    run=Path(args.run_dir);started=json.loads((run/'start.json').read_text())
    packet=json.loads(Path(started['input_path']).read_text());raw=json.loads((run/'raw.json').read_text())
    errors=io.validate(packet,raw)
    if errors:raise ValueError('; '.join(errors))
    for policy in ['native','supported_to_probable']:
        if packet['output_kind']=='source_graph':
            for mode in ['strict_v1','semantic_overlap','family_prior']:
                output=v3.compile_graph(raw,packet,v2.ProjectionConfig(mode=mode),v3.PreservationConfig(True,True,'thread_closure',policy))
                io.write_new(run/f'compiled_{mode}__{policy}.json',output)
        else:
            direct=copy.deepcopy(raw)
            direct['claims']=[c for c in raw['claims'] if c['epistemic']!='possible']
            direct['possible_claims']=raw.get('possible_claims',[])+[c for c in raw['claims'] if c['epistemic']=='possible']
            io.write_new(run/f'processed__{policy}.json',postprocess_prediction(direct,packet,'thread_closure',policy))
    print(json.dumps({'run':str(run),'postprocessed':True,'model_calls':0}))

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    a=s.add_parser('freeze-selection');a.add_argument('--protocol',required=True);a.add_argument('--output-dir',required=True)
    a=s.add_parser('first');a.add_argument('--freeze',required=True);a.add_argument('--packet',required=True);a.add_argument('--stage',required=True)
    a=s.add_parser('second');a.add_argument('--freeze',required=True);a.add_argument('--world-id',required=True);a.add_argument('--arm',choices=SECOND_ARMS,required=True);a.add_argument('--first-stage',required=True);a.add_argument('--stage',required=True)
    a=s.add_parser('postprocess-first');a.add_argument('--freeze',required=True);a.add_argument('--run-dir',required=True)
    a=p.parse_args();{'freeze-selection':freeze_selection,'first':first,'second':second,'postprocess-first':postprocess_first}[a.action](a)

if __name__=='__main__':main()
