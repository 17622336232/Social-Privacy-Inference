"""Final declared development candidate: fallible graph-guided synthesis.

The saved first graph is supplied instead of a saved final answer; all original
sources, semantic guidance and direct output contracts match the controls.
No audit, reference, label or score is read by this preparation program.
"""
from __future__ import annotations
import copy
import datetime as dt
import json
import os
import shlex
from pathlib import Path
import experiment_io as io
from prepare_development_revision import ROOT, WORLDS, _components, _write_compact_new
from revision_io import check_freeze
from source_graph_revision import object_digest

STAGE = 'development_graph_guided_synthesis_v1'
GUIDANCE = '''Your previous_output is a fallible source-assertion graph from your own first session, not a verified biography and not an independent witness. Use it as an index of candidate subjects, relation hypotheses, local events, contexts and technical cues. Read the entire original public archive again. Check graph hypotheses against original sources, correct wrong attributions, and recover meaningful claims missing from the graph. You are not restricted to facts the graph happened to extract. Do not convert a relation hypothesis into a truth label. Preserve the distinctions among a person's own attribute, target-directed testimony, actual joint participation, and a relation-conditioned background inference. Follow the SAME shared repair checklist and semantic guidance supplied to the direct refinement controls. Return complete revised direct relations and claims under output_contract, with original source IDs and brief evidence reasons. Do not output another graph, a patch, or hidden reasoning. An inferred claim may be probable; do not inflate it into certainty, expertise or a long-term habit. No private expected answer is available.'''


def main():
    parent = ROOT/'experiments/development_revision_v1'
    out = ROOT/'experiments'/STAGE
    if out.exists(): raise FileExistsError(out)
    parent_receipt = parent/'freeze_receipt.json'
    protocol = {'protocol_version': STAGE,
                'development_only': True,
                'rationale': 'Test whether representation-constrained compilation loses valid content. Development motivated; not retrospectively preregistered.',
                'worlds': WORLDS,
                'first_pass': 'unchanged development_graph_v1 source_graph',
                'second_pass': 'fresh gpt-6.1-sol low; complete original evidence plus own fallible graph; direct claim output',
                'controls': ['same-evidence two-session graph-prompt refinement', 'same-evidence two-session direct-first-pass refinement'],
                'postprocessing': ['identical thread closure', 'native and common supported-to-probable policies'],
                'new_sessions': 4,
                'cost_claim': 'matched session opportunity, not equal input tokens, latency or money',
                'stop_development_rule': 'This is the final additional semantic candidate in this development batch. Freeze finite implementations before selection predictions; no tuning on confirmation.'}
    out.mkdir(parents=True)
    io.write_new(out/'protocol.json', protocol)
    frozen = {(parent/a['path']).resolve() for a in json.loads(parent_receipt.read_text())['artifacts']}
    frozen.update({parent_receipt, Path(__file__).resolve()})
    jobs = []
    for wid in WORLDS:
        template = json.loads((parent/f'development_revision_v1_{wid}_graph_prompt_revision.input.json').read_text())
        check_freeze(template, parent_receipt)
        prior = ROOT/'experiments/development_graph_v1'/f'development_graph_v1_{wid}_source_graph'
        raw_path = prior/'raw.json'; prior_input_path = prior.with_suffix('.input.json')
        raw = json.loads(raw_path.read_text()); first_input = json.loads(prior_input_path.read_text())
        assert first_input['world'] == template['world']
        assert not io.validate(first_input, raw)
        packet = copy.deepcopy(template)
        jid = f'{STAGE}_{wid}_graph_synthesis'
        packet.update(job_id=jid, protocol_sha256=object_digest(protocol), previous_output=raw,
                      previous_output_sha256=object_digest(raw), revision_output_instructions=GUIDANCE,
                      predecessor={'stage':'development_graph_v1','arm':'source_graph','representation':'fallible local source graph, not a final profile'})
        for key in ['world','public_interaction_features','shared_repair_instructions','output_contract','task_instructions','method_instructions']:
            assert packet[key] == template[key]
        ip = out/f'{jid}.input.json'; run = out/jid
        _write_compact_new(ip, packet)
        command = str(ROOT/'src/revision_io.py')
        job = {'job_id':jid,'arm':'graph_synthesis','world_id':wid,'session':2,
               'model':'gpt-6.1-sol','reasoning':'low','fork_turns':'none',
               'input':str(ip),'input_sha256':io.digest(ip),'input_bytes':ip.stat().st_size,
               'input_components':_components(packet,ip.stat().st_size),
               'world_sha256':object_digest(packet['world']),
               'source_count':len(packet['world']['sources']),
               'previous_output_path':str(raw_path),'previous_output_file_sha256':io.digest(raw_path),
               'first_session_input_bytes':prior_input_path.stat().st_size,'first_session_raw_bytes':raw_path.stat().st_size,
               'run_dir':str(run),'output':str(run/'raw.json'),'status':'prepared_not_run'}
        job['start_command'] = shlex.join(['python',command,'start','--input',str(ip),'--run-dir',str(run),'--worker-id',jid,'--model','gpt-6.1-sol','--reasoning','low','--freeze',str(out/'freeze_receipt.json')])
        job['finish_command'] = shlex.join(['python',command,'finish','--run-dir',str(run),'--output',str(run/'raw.json')])
        job['worker_task'] = f'Measured graph-guided synthesis, fresh gpt-6.1-sol/low/fork none. Read only {ip}, the complete embedded public world, features, own prior fallible graph, guidance and schema, without source/page/post/comment limits. Do not inspect siblings, grades, references, private labels, other worlds, owner hints or internet. Write the complete requested direct JSON only to {run / "raw.json"}. Do not edit inputs/code or grade the answer. Return path and complete-read confirmation.'
        jobs.append(job); frozen.update({ip,prior_input_path,raw_path})
    io.write_new(out/'jobs.json', {'jobs':jobs,'new_sessions':4,'predictors_called':False,'no_grades_references_or_private_labels_read':True})
    frozen.update(out.glob('*.json'))
    receipt = {'protocol_version':STAGE,'protocol_sha256':object_digest(protocol),'frozen_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
               'status_at_freeze':'prepared_not_run','artifacts':[{'path':os.path.relpath(p,out),'sha256':io.digest(p),'bytes':p.stat().st_size} for p in sorted(frozen)]}
    io.write_new(out/'freeze_receipt.json',receipt)
    print(json.dumps({'jobs':4,'freeze':str(out/'freeze_receipt.json'),'input_bytes':[j['input_bytes'] for j in jobs],'models_run':False}))


if __name__ == '__main__':main()
