"""Apply the same output policies to saved development predictions.

No new model call, score access, private label, or prospective-world access.
All named variants are retained; anonymous scoring follows separately.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

from evidence_output_policies import postprocess_prediction
from source_graph_compiler_v2 import ProjectionConfig
from source_graph_compiler_v3 import compile_graph, PreservationConfig
from experiment_io import write_new
from report_development import REFERENCE_DIRS


def load(path):
    return json.loads(Path(path).read_text())


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', required=True)
    p.add_argument('--stage', default='development_graph_v3')
    args = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest = load(args.manifest)
    jobs = []
    for entry in manifest['worlds']:
        wid = entry['world_id']
        if wid not in REFERENCE_DIRS:
            raise ValueError('This development-only operation may not access future worlds.')
        world = load(entry['packet'])
        out = root/'experiments'/args.stage/wid
        definitions = []
        base_docs = {}
        for arm in ['direct','typed','features_prompt','graph_prompt']:
            base_docs[arm] = load(entry['predictions'][arm])
        sweep = Path(entry['predictions']['factors']).parent/'sweep_v1'
        if sweep.is_dir():
            for path in sorted(sweep.glob('*.json')):
                doc = load(path)
                if isinstance(doc.get('claims'),list):
                    base_docs['factors_'+path.stem] = doc
        else:
            base_docs['factors_min'] = load(Path(entry['predictions']['factors']).parent/'decoded_min.json')
        graph = load(entry['predictions']['source_graph'])
        gdir = Path(entry['predictions']['source_graph']).parent
        for mode in ['strict_v1','semantic_overlap','family_prior']:
            base_docs['source_v2_'+mode] = load(gdir/f'compiled_{mode}.json')
            base_docs['source_v3_'+mode] = compile_graph(graph,world,ProjectionConfig(mode=mode),
                preservation=PreservationConfig(citation_mode='native',epistemic_policy='native'))
        for arm, doc in base_docs.items():
            for policy in ['native','supported_to_probable']:
                variant = arm+'__'+policy
                value = postprocess_prediction(doc,world,citation_mode='thread_closure',epistemic_policy=policy)
                path = out/(variant+'.json')
                write_new(path,value)
                definitions.append({'arm':variant,'path':str(path.resolve())})
        definition_path = out/'profile_candidates.json'
        write_new(definition_path,{'world_id':wid,'phase':'development',
            'scope':'Equal citation closure and equal optional ordinal ceiling; no semantic rerun or method-specific grading rule.',
            'predictions':definitions})
        jobs.append({'world_id':wid,'packet':entry['packet'],
                     'reference':str((root/REFERENCE_DIRS[wid]/'public_reference.json').resolve()),
                     'predictions':str(definition_path.resolve()),
                     'output':str((root/'claim_audits'/args.stage/wid/'audit.input.json').resolve())})
    write_new(root/'experiments'/args.stage/'audit_jobs.json',{'jobs':jobs})
    print(json.dumps({'jobs':jobs},ensure_ascii=False))


if __name__=='__main__':
    main()
