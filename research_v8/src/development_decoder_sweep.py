"""Saved-extractor mechanistic variants. No new LLM calls or label access."""
from __future__ import annotations
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from relation_evidence_decoder import DecoderConfig,decode
from experiment_io import write_new

def main():
    p=argparse.ArgumentParser();p.add_argument('--worker',required=True);p.add_argument('--packet',required=True);p.add_argument('--output-dir',required=True)
    args=p.parse_args();worker=json.loads(Path(args.worker).read_text());packet=json.loads(Path(args.packet).read_text());out=Path(args.output_dir)
    # These alternatives are exploratory development conditions. Confirmation
    # uses only the later frozen selected configuration and named ablations.
    configs={'min':{},'product':{'conjunction':'product'},'soft_min':{'conjunction':'soft_min'},
             'hard_type':{'relation_marginalization':False},'no_dependence':{'dependency_grouping':False},
             'no_time':{'temporal_weighting':False},'no_subject':{'subject_weighting':False},
             'no_consistency':{'conflict_decoding':False},
             'min_lower_035':{'probable_threshold':.35},'min_higher_055':{'probable_threshold':.55}}
    outputs=[]
    for name,settings in configs.items():
        config=DecoderConfig(**settings);result=decode(worker,packet,config);path=out/(name+'.json');write_new(path,result)
        outputs.append({'variant':name,'path':str(path.resolve()),'selected':sum(c['selected'] for c in result['claims']),
                        'statuses':dict(Counter(c['epistemic'] for c in result['claims'])),
                        'multi_claim_conflict_components':sum(len(c['claim_ids'])>1 for c in result['conflict_components']),
                        'source_overlap_groups':sum(len(g['atom_ids'])>1 for c in result['claims'] for g in c['decoder']['dependency_groups'])})
    atoms=[e for c in worker['claims'] for e in c.get('evidence',[])]
    record={'world_id':packet['world_id'],'worker_sha256':hashlib.sha256(Path(args.worker).read_bytes()).hexdigest(),
            'packet_sha256':hashlib.sha256(Path(args.packet).read_bytes()).hexdigest(),
            'raw_claims':len(worker['claims']),'raw_atoms':len(atoms),'routes':dict(Counter(e['route'] for e in atoms)),
            'relation_dependent_evidence_atoms':sum(e.get('relation_id') is not None for e in atoms),
            'relations_with_multiple_configurations':sum(len(r['type_hypotheses'])>1 for r in worker['relations']),
            'explicit_conflicts':len(worker.get('conflicts',[])),'variants':outputs,
            'scope':'Mechanism activation and deterministic development alternatives from one saved extractor; no labels or new model calls. Empty mechanisms cannot substantiate a claimed benefit.'}
    write_new(out/'activation.json',record)
    print(json.dumps(record,ensure_ascii=False))

if __name__=='__main__':main()
