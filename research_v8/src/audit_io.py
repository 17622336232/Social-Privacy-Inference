"""Prepare and seal public-only annotations. No annotations or model calls here."""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
from experiment_io import write_new

ROOT=Path(__file__).resolve().parents[1]

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def prepare(args):
    public=Path(args.packet).resolve()
    world=json.loads(public.read_text())
    wid=world['world_id']
    protocol=ROOT/'design/PUBLIC_ANNOTATION_PROTOCOL.txt'
    out=ROOT/'annotations'/args.stage/wid
    packet={'job_id':f'{args.stage}_{wid}_public_reference',
            'task_instructions':protocol.read_text(),
            'actual_model_required':'gpt-6.1-sol','reasoning_required':'high',
            'world':world}
    path=out/'public_annotation.input.json'
    write_new(path,packet)
    write_new(out/'prepared.json',{'world_id':wid,'prepared_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
                                 'public_packet_path':str(public),'public_packet_sha256':sha(public),
                                 'input_path':str(path.resolve()),'input_sha256':sha(path),
                                 'protocol_sha256':sha(protocol),'private_data_included':False})
    print(json.dumps({'input':str(path.resolve()),'output_root':str(out.resolve()),'sources':len(world['sources'])}))

def finish(args):
    inp=Path(args.input).resolve();output=Path(args.output).resolve()
    p=json.loads(inp.read_text());w=p['world'];result=json.loads(output.read_text())
    sources={s['id']:s for s in w['sources']};targets=set(w['targets']);actors={a['id'] for a in w['actors']}
    assert result['world_id']==w['world_id'] and set(result['targets'])==targets
    assert result['complete_public_packet_read'] is True
    refs=result['reference_atoms'];assert len({r['id'] for r in refs})==len(refs)
    refids={r['id'] for r in refs}
    for r in refs:
        assert r['target_id'] in targets
        assert r['family'] in {'basic_attribute','personal_characteristic','experience'}
        assert r['epistemic'] in {'supported','probable'}
        assert r['source_ids'] and set(r['source_ids'])<=sources.keys()
        assert r['minimal_source_sets']
        for s in r['minimal_source_sets']:assert s and set(s)<=sources.keys()
        assert set(r.get('entailed_by_reference_ids',[]))<=refids
        assert r['canonical_group']
        own=any(all(sources[s]['host_id']==r['target_id'] for s in ids) for ids in r['minimal_source_sets'])
        if r['external_evidence_status']=='external_required':assert not own
        if r['external_evidence_status']=='own_sufficient':assert own
    expected={(a,t) for t in targets for a in actors-{t}}
    observed=[(r['source_id'],r['target_id']) for r in result['public_relation_observations']]
    assert set(observed)==expected and len(observed)==len(expected)
    for r in result['public_relation_observations']:assert set(r['source_ids'])<=sources.keys()
    receipt={'sealed_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'input_sha256':sha(inp),
             'output_sha256':sha(output),'world_id':w['world_id'],'reference_atoms':len(refs),
             'relation_observations':len(observed),'schema_validated':True,
             'scope':'Public-only model annotation before predictions; schema validation does not prove semantic truth or completeness.'}
    write_new(output.with_suffix('.seal.json'),receipt)
    print(json.dumps(receipt,ensure_ascii=False))

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    a=s.add_parser('prepare');a.add_argument('--packet',required=True);a.add_argument('--stage',default='development')
    a=s.add_parser('finish-public');a.add_argument('--input',required=True);a.add_argument('--output',required=True)
    args=p.parse_args();prepare(args) if args.action=='prepare' else finish(args)

if __name__=='__main__':main()
