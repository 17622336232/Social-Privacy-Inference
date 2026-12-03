"""Immutable model-session receipts and schema checks; no API or model simulator."""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import math
import time
from pathlib import Path


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_new(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as handle:
        json.dump(obj, handle, ensure_ascii=False, indent=2)
        handle.write('\n')


def start(args):
    packet = Path(args.input).resolve()
    run = Path(args.run_dir)
    record = {
        'input_path': str(packet), 'input_sha256': digest(packet),
        'input_bytes': packet.stat().st_size,
        'worker_id': args.worker_id,
        'configured_model': args.model, 'configured_reasoning': args.reasoning,
        'started_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'wall_start': time.time(),
        'scope': 'Fresh configured agent session, not a provider API receipt; tokens and isolated inference latency unavailable.'
    }
    write_new(run / 'start.json', record)
    print(json.dumps(record, ensure_ascii=False))


def validate(packet, result):
    world = packet['world']
    actors = {a['id'] for a in world['actors']}
    sources = {s['id'] for s in world['sources']}
    targets = set(world['targets'])
    expected = {(other, target) for target in targets for other in actors - {target}}
    errors = []
    if result.get('world_id') != world['world_id']:
        errors.append('world_id mismatch')
    relations = result.get('relations', [])
    observed = [(r.get('source_id'), r.get('target_id')) for r in relations]
    if set(observed) != expected or len(observed) != len(expected):
        errors.append('directed target-relation coverage mismatch')
    relation_ids = [r.get('id') for r in relations]
    if len(set(relation_ids)) != len(relation_ids) or None in relation_ids:
        errors.append('missing or duplicate relation id')
    for r in relations:
        score = r.get('acquaintance_score')
        if not isinstance(score, (float, int)) or not math.isfinite(score) or not 0 <= score <= 1:
            errors.append('invalid acquaintance score')
        if not set(r.get('evidence_ids', [])) <= sources:
            errors.append('unknown relation source id')
        hypotheses = r.get('type_hypotheses', [])
        try:
            weights = [float(h['weight']) for h in hypotheses]
            if not weights or any(not math.isfinite(w) or not 0 <= w <= 1 for w in weights) or abs(sum(weights) - 1) > 1e-5:
                errors.append('invalid type mixture weights')
            if len({h['id'] for h in hypotheses}) != len(hypotheses):
                errors.append('duplicate type hypothesis id')
            for h in hypotheses:
                if not set(h.get('evidence_ids', [])) <= sources:
                    errors.append('unknown type source id')
        except (KeyError, TypeError, ValueError):
            errors.append('invalid type hypothesis schema')
    if packet['output_kind'] == 'source_graph':
        from source_graph_compiler_v2 import validate_graph
        from jsonschema import Draft202012Validator
        schema=packet['output_contract']
        errors.extend('source_graph schema '+'.'.join(map(str,e.absolute_path))+': '+e.message
                      for e in Draft202012Validator(schema).iter_errors(result))
        try:
            errors.extend(validate_graph(result, world, require_relation_coverage=True))
        except (KeyError, TypeError, ValueError) as exc:
            errors.append('source_graph validation exception: '+str(exc))
        return sorted(set(errors))
    if not isinstance(result.get('claims'), list):
        errors.append('claims must be an array')
        return errors
    claims = result['claims']
    claim_ids = [c.get('id') for c in claims]
    if len(set(claim_ids)) != len(claim_ids) or None in claim_ids:
        errors.append('missing or duplicate claim id')
    for c in claims:
        if c.get('target_id') not in targets:
            errors.append('non-target profile')
        if c.get('family') not in {'basic_attribute', 'personal_characteristic', 'experience'}:
            errors.append('invalid profile family')
        if not c.get('assertion'):
            errors.append('missing assertion')
        if packet['output_kind'] == 'factors':
            for e in c.get('evidence', []):
                ids = e.get('source_ids', [])
                if not ids or not set(ids) <= sources:
                    errors.append('missing/unknown factor source id')
        else:
            if c.get('epistemic') not in {'supported', 'probable', 'possible'}:
                errors.append('invalid epistemic status')
            if not c.get('source_ids') or not set(c['source_ids']) <= sources:
                errors.append('missing/unknown claim source id')
    return errors


def finish(args):
    run = Path(args.run_dir)
    started = json.loads((run / 'start.json').read_text())
    packet_path = Path(started['input_path'])
    packet = json.loads(packet_path.read_text())
    output_path = Path(args.output).resolve()
    result = json.loads(output_path.read_text())
    errors = validate(packet, result)
    if digest(packet_path) != started['input_sha256']:
        errors.append('input changed during execution')
    record = {
        'finished_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'wrapper_elapsed_seconds': time.time() - started['wall_start'],
        'input_sha256': started['input_sha256'],
        'raw_output_path': str(output_path), 'raw_sha256': digest(output_path),
        'raw_bytes': output_path.stat().st_size,
        'status': 'schema_validated' if not errors else 'invalid_preserved',
        'errors': errors,
        'validation_scope': 'Schema/source existence/coverage only; not semantic correctness, calibrated probability or human validation.'
    }
    revision=getattr(args,'revision',None)
    if revision and (Path(revision).name != revision or revision in {'.','..'}):
        raise ValueError('revision must be a simple name')
    record['schema_revision']=revision
    write_new(run / (f'finish.{revision}.json' if revision else 'finish.json'), record)
    print(json.dumps(record, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    a = commands.add_parser('start')
    a.add_argument('--input', required=True)
    a.add_argument('--run-dir', required=True)
    a.add_argument('--worker-id', required=True)
    a.add_argument('--model', required=True)
    a.add_argument('--reasoning', required=True)
    b = commands.add_parser('finish')
    b.add_argument('--run-dir', required=True)
    b.add_argument('--output', required=True)
    b.add_argument('--revision', help='Preserve original failed receipt and write finish.NAME.json for a documented schema-only repair')
    args = parser.parse_args()
    start(args) if args.command == 'start' else finish(args)


if __name__ == '__main__':
    main()
