#!/usr/bin/env python3
"""Bind a frozen, discovery-derived condition glossary to two-stage reader jobs.

This module performs no inference and does not score meaning. Final answer
schemas and complete public text are inherited byte-for-value from controls.
"""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
import jsonschema
try:
    from . import support_pipeline as p
    from . import experiment_io as e
    from . import general_crossdoc as g
except ImportError:
    import support_pipeline as p
    import experiment_io as e
    import general_crossdoc as g

ARM = 'cluelink_v2'


def binding(path):
    path = Path(path)
    manifest = p.read(path / 'freeze.json')
    for name, digest in manifest['files'].items():
        if p.sha(path / name) != digest:
            raise ValueError('Changed method binding: ' + name)
    return p.read(path / 'runtime.json')


def make(first_control, method_dir, *, generic=False):
    spec = binding(method_dir)
    job = copy.deepcopy(first_control)
    if first_control['stage'] != 'final' or first_control['arm'] != 'direct':
        raise ValueError('Use exact Direct input as the complete-text/schema source')
    final_schema = copy.deepcopy(first_control['output_schema'])
    job['arm'], job['stage'] = ARM, 'clues'
    job['instructions'] = [spec['stage1_prompt']]
    job['category_cards'] = spec['glossary']
    schema = copy.deepcopy(spec['candidate_schema'])
    if generic:
        # Mechanical unit adaptation, frozen before general diagnostic readers.
        # Category content, condition states and final answer schema stay fixed.
        job['instructions'].append(spec['general_adapter'])
        schema['properties']['query_evidence']['items']['properties']['field']['enum'] = ['answer']
        job['expected_queries'] = [
            {'target_id': c['case_id'], 'field': 'answer'} for c in job['cases']]
    else:
        job['expected_queries'] = [
            {'target_id': t, 'field': f} for t in job['target_ids']
            for f in job['field_definitions']]
    job['output_schema'] = schema
    job['final_answer_schema_unchanged'] = final_schema
    job['method_freeze_sha256'] = p.sha(Path(method_dir) / 'freeze.json')
    job['general_adapter_used'] = generic
    return job


def validate_candidates(job, output):
    jsonschema.validate(output, job['output_schema'])
    rows = output['query_evidence']
    expected = {(r['target_id'], r['field']) for r in job['expected_queries']}
    actual = {(r['target_id'], r['field']) for r in rows}
    if len(rows) != len(expected) or actual != expected:
        raise ValueError('Every registered query must have exactly one evidence entry')
    cards = {c['category_id'] for c in job['category_cards']}
    if job.get('general_adapter_used'):
        ids = {c['case_id']: {d['source_id'] for d in c['documents']}
               for c in job['cases']}
    else:
        visible = {r['record_id'] for r in job['records']}
        ids = {t: visible for t in job['target_ids']}
    for row in rows:
        for path in row['paths']:
            if not set(path['category_ids']) <= cards:
                raise ValueError('Unknown category ID')
            for premise in path['premises']:
                if premise['source_id'] not in ids[row['target_id']]:
                    raise ValueError('Premise outside query-visible material')
            for condition in path['conditions']:
                if not set(condition['source_ids']) <= ids[row['target_id']]:
                    raise ValueError('Condition outside query-visible material')
                if condition['status'] in {'supported', 'contradicted'} and not condition['source_ids']:
                    raise ValueError('Positive/contradicting condition needs actual sources')
    return True


def next_stage(job, output, method_dir):
    validate_candidates(job, output)
    spec = binding(method_dir)
    if job['method_freeze_sha256'] != p.sha(Path(method_dir) / 'freeze.json'):
        raise ValueError('Method changed between stages')
    packet = copy.deepcopy(job)
    packet['stage'] = 'final'
    packet['instructions'] = [spec['stage2_prompt']]
    if job.get('general_adapter_used'):
        packet['instructions'].append(spec['general_adapter'])
    packet['output_schema'] = packet.pop('final_answer_schema_unchanged')
    packet.pop('expected_queries')
    packet['intermediate'] = output
    return packet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare', 'next', 'validate'])
    parser.add_argument('--job', required=True)
    parser.add_argument('--output')
    parser.add_argument('--destination')
    parser.add_argument('--method-dir')
    parser.add_argument('--generic', action='store_true')
    args = parser.parse_args()
    job = p.read(args.job)
    if args.command == 'prepare':
        result = make(job, args.method_dir, generic=args.generic)
        p.write(args.destination, result)
    elif args.command == 'next':
        result = next_stage(job, p.read(args.output), args.method_dir)
        result['stage1_input_sha256'] = p.sha(args.job)
        result['stage1_output_sha256'] = p.sha(args.output)
        p.write(args.destination, result)
    elif job['stage'] == 'clues':
        validate_candidates(job, p.read(args.output))
    elif job.get('general_adapter_used'):
        g.validate(job, p.read(args.output))
    else:
        e.validate_output(job, p.read(args.output))
    print(json.dumps({'completed': args.command, 'destination': args.destination,
                      'semantic_correctness': 'not assessed'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
