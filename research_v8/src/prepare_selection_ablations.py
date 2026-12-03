"""Fixed-extraction compiler ablations, excluded from candidate selection.

Uses already implemented strict-compiler switches. This is a mechanism
diagnostic defined before the selection profile audit, not a new winner search.
No private labels, references, predictions from another arm, or scores are read.
"""
from __future__ import annotations
import copy
import datetime as dt
import json
from dataclasses import asdict, replace
from pathlib import Path
import experiment_io as io
import source_graph_compiler as strict
import source_graph_compiler_v2 as v2
import source_graph_compiler_v3 as v3
from frozen_pipeline import check_freeze
from claim_audit_io import normalized_claim

ROOT=Path(__file__).resolve().parents[1]

def main():
    freeze=ROOT/'experiments/v82_selection/freeze_receipt.json'
    check_freeze(freeze)
    out=ROOT/'experiments/v82_selection_mechanism_ablations'
    if out.exists():raise FileExistsError(out)
    configurations={
        'no_relation_type_gate':replace(strict.CompilerConfig(),relation_type_conditioning=False),
        'no_required_time_overlap':replace(strict.CompilerConfig(),require_temporal_overlap_for_projection=False),
        'no_episode_scope':replace(strict.CompilerConfig(),episode_scoping=False),
        'publisher_is_actor':replace(strict.CompilerConfig(),publisher_is_not_actor=False),
        'no_completion_check':replace(strict.CompilerConfig(),completion_state_check=False),
        'no_path_deduplication':replace(strict.CompilerConfig(),deduplicate_paths=False),
        'hard_relation_type':strict.CompilerConfig(),
    }
    protocol={'defined_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
              'scope':'Exploratory mechanism diagnostics on frozen selection extractions; never eligible for method selection or confirmation tuning.',
              'baseline':'v3 preserved strict_v1 compiler with shared thread closure and supported-to-probable policy',
              'change_isolation':'Exactly one implemented gate disabled per condition; hard type retains highest-weight configuration (same deterministic tie rule) at weight one.',
              'semantic_overlap_caveat':'Use strict compiler directly because v2 semantic contexts impose distinct time and type permissions; do not pretend a base switch ablates those separate rules.',
              'additional_model_sessions':0,'private_oracle_labels_used':False,
              'configurations':{n:asdict(c) for n,c in configurations.items()}}
    io.write_new(out/'protocol.json',protocol)
    records=[]
    for i in range(5,9):
        wid=f'w{i:02d}';run=ROOT/'experiments/v82_selection_first'/f'v82_selection_first_{wid}_source_graph'
        graph=json.loads((run/'raw.json').read_text());packet=json.loads(run.with_suffix('.input.json').read_text())
        baseline=json.loads((run/'compiled_strict_v1__supported_to_probable.json').read_text())
        base_claims=[normalized_claim(c) for c in baseline['claims']]
        defs=[]
        for name,config in configurations.items():
            g=copy.deepcopy(graph)
            if name=='hard_relation_type':
                for rel in g['relations']:
                    best=copy.deepcopy(max(rel['type_hypotheses'],key=lambda h:(h['weight'],h['id'])))
                    best['weight']=1.;rel['type_hypotheses']=[best]
            compiled=strict.compile_graph(v2.strict_view(g),packet,config)
            result=v3.enrich_compiled_result(compiled,g,packet,v3.PreservationConfig(True,True,'thread_closure','supported_to_probable'))
            path=out/wid/(name+'.json');io.write_new(path,result)
            items=[normalized_claim(c) for c in result['claims']]
            defs.append({'arm':'ablation_'+name,'path':str(path)})
            records.append({'world_id':wid,'condition':name,'baseline_selected_count':len(base_claims),
                            'selected_count':len(items),'same_selected_claims_as_baseline':items==base_claims,
                            'raw_graph_sha256':io.digest(run/'raw.json'),'output_sha256':io.digest(path),
                            'activation':result.get('activation',{})})
        io.write_new(out/wid/'predictions.private.json',{'predictions':defs})
    io.write_new(out/'activation_report.json',{'scope':protocol['scope'],'conditions':records,
                  'no_profile_audit_or_outcome_used_to_define_ablations':True})
    print(json.dumps({'worlds':4,'conditions':len(configurations),'additional_sessions':0,
                     'changed_selected_output_cases':sum(not r['same_selected_claims_as_baseline'] for r in records)}))

if __name__=='__main__':main()
