#!/usr/bin/env python3
"""Create one-pass arm-blind semantic batches from both candidate inventories.

The inputs are the immutable initial formal and public-reader score directories.
Candidate identities are deduplicated, sorted, and partitioned into at most 100
items per fresh reader, independent of which arm proposed an answer. This file
does not call a model or resolve any semantic item itself.
"""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import sys


def read(p):
    return json.loads(p.read_text())


def dump(p, value):
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')


def prepare(base):
    sys.path.insert(0,str(base/'code'))
    import evaluate
    unique = {}
    for folder in ('score_initial','evidence_score_initial'):
        for row in read(base/folder/'semantic_blind_items.json'):
            if row['id'] in unique and unique[row['id']] != row:
                raise ValueError('Shared semantic identity has inconsistent inputs')
            unique[row['id']] = row
    rows = [unique[k] for k in sorted(unique)]
    out = base/'semantic_review'
    out.mkdir(exist_ok=False)
    batches = []
    for start in range(0,len(rows),100):
        batch = f'b{start//100+1:02d}'
        path = out/batch
        path.mkdir()
        subset = rows[start:start+100]
        prompt = evaluate.semantic_prompt(subset)
        (path/'model_input.md').write_text(prompt)
        meta = {'batch_id':batch,'count':len(subset),'ids':[r['id'] for r in subset],
                'input_sha256':hashlib.sha256(prompt.encode()).hexdigest(),
                'model':'gpt-6-astra','effort':'max','fresh_context':True,
                'paid_api_cost':0}
        dump(path/'manifest.json',meta)
        batches.append(meta)
    result = {'unique_candidates':len(rows),'partition_rule':'sorted semantic IDs, contiguous batches of at most 100; each candidate once',
              'batches':batches,'model_calls_at_preparation':0}
    dump(out/'BATCHES.json',result)
    return {'unique_candidates':len(rows),'batches':[{k:r[k] for k in ('batch_id','count')} for r in batches]}


def assemble(base):
    root=base/'semantic_review'
    manifest=read(root/'BATCHES.json')
    decisions=[]
    sources={}
    for batch in manifest['batches']:
        d=root/batch['batch_id']
        raw=d/'raw.json'
        prompt=d/'model_input.md'
        if hashlib.sha256(prompt.read_bytes()).hexdigest()!=batch['input_sha256']:
            raise ValueError('Semantic input changed')
        receipt=read(d/'dispatch.json')
        if (receipt['model'],receipt['effort'],receipt['fresh_context'])!=('gpt-6-astra','max',True):
            raise ValueError('Semantic reader configuration differs')
        if receipt['input_sha256']!=batch['input_sha256']:
            raise ValueError('Dispatched semantic input mismatch')
        obj=read(raw)
        got=obj['decisions']
        if len(got)!=batch['count'] or {r['id'] for r in got}!=set(batch['ids']):
            raise ValueError('Semantic response omitted or duplicated items')
        if any(r['label'] not in {'C','W','A','U'} for r in got):
            raise ValueError('Unknown semantic label')
        decisions.extend(got)
        sources[batch['batch_id']]={'raw_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),'dispatch':receipt}
    if len({r['id'] for r in decisions})!=manifest['unique_candidates']:
        raise ValueError('Semantic union incomplete')
    target=base/'semantic_decisions.json'
    if target.exists():
        raise ValueError('Do not overwrite a previous semantic reading')
    dump(target,{'decisions':sorted(decisions,key=lambda r:r['id'])})
    dump(root/'ASSEMBLY.json',{'count':len(decisions),'sources':sources,'output_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),
                             'model_calls_at_assembly':0,'unresolved_retained':sum(r['label']=='U' for r in decisions)})
    return {'count':len(decisions),'output':str(target),'unresolved_retained':sum(r['label']=='U' for r in decisions)}


def compatibility(base):
    """Represent an unknown optional diagnostic as absent, never as zero.

    Some frozen scorers accept an omitted multi-value diagnostic but reject an
    explicit JSON null precision. Raw semantic decisions remain authoritative.
    This adapter changes no label, reason, candidate, reference, or score rule.
    """
    source=base/'semantic_decisions.json'
    original=source.read_bytes()
    data=json.loads(original)
    changes=[]
    for row in data['decisions']:
        if row['label']=='U':
            for field in ('member_precision','any_true'):
                if field in row and row[field] is None:
                    changes.append({'id':row['id'],'field':field,'old':None,
                                    'new':'omitted_optional_diagnostic'})
                    del row[field]
    output=base/'semantic_decisions_compatible.json'
    encoded=(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
    if output.exists() and output.read_bytes()!=encoded:
        raise ValueError('Preserve a different prior compatibility output')
    if not output.exists():
        output.write_bytes(encoded)
    result={'source_sha256':hashlib.sha256(original).hexdigest(),
            'output_sha256':hashlib.sha256(encoded).hexdigest(),
            'changes':changes,'raw_decisions_preserved':True,
            'scoring_code_changed':False,'model_calls_performed':0,
            'unresolved_retained':sum(r['label']=='U' for r in data['decisions'])}
    manifest=base/'SEMANTIC_COMPATIBILITY_REPRODUCTION.json'
    dump(manifest,result)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['prepare','assemble','compatibility'])
    p.add_argument('trial_base',type=Path)
    a=p.parse_args()
    action={'prepare':prepare,'assemble':assemble,'compatibility':compatibility}[a.action]
    print(json.dumps(action(a.trial_base.resolve()),ensure_ascii=False))
