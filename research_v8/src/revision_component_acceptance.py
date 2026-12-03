"""Development revision: accept independent valid patch components.

Raw predictions and the frozen all-or-nothing V1 checker remain unchanged.
Only literal publication dates in posting_only time metadata are admitted as
metadata; they never become evidence of an event's actual date or completion.
No model, label, reference, score or semantic rewrite is used here.
"""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
import source_graph_revision as edit_v1
import source_graph_compiler as strict
import source_graph_compiler_v2 as v2
import source_graph_compiler_v3 as v3
from experiment_io import write_new


def apply_with_posting_metadata(base, patch, packet):
    world = strict.unwrap(packet)
    schema = packet['base_graph_contract']
    errors = edit_v1.schema_errors(edit_v1.patch_schema(schema), patch)
    if errors:
        raise ValueError('; '.join(errors))
    clean = copy.deepcopy(patch)
    restore = {}
    sources = {s['id']: s for s in world['sources']}
    for edit in clean['edits']:
        if edit['op'] == 'remove':
            continue
        item = edit['value']
        time = item.get('time', {})
        keep, dates = [], []
        for anchor in time.get('anchors', []):
            if anchor['field'] != 'date':
                keep.append(anchor)
                continue
            source = sources.get(anchor['source_id'])
            if (time.get('basis') != 'posting_only' or source is None
                    or anchor['quote'] != source.get('date')
                    or not isinstance(anchor['quote'], str)):
                raise ValueError(f"{edit['id']}: invalid posting-only date metadata")
            # Enforce provenance scope BEFORE removing metadata for the V1
            # content-only projection. V1 cannot inspect a stripped date anchor,
            # and the older final graph check does not cover time locality.
            if edit['collection'] == 'episodes':
                origin = sources.get(item.get('source_id'))
                if origin is None or strict.thread_id(source) != strict.thread_id(origin):
                    raise ValueError(f"{edit['id']}: posting-only episode date must stay in its originating public thread")
            elif edit['collection'] == 'facts':
                content_anchors = item.get('anchors', []) + item.get('binding', {}).get('anchors', [])
                content_source_ids = {a['source_id'] for a in content_anchors
                                      if a.get('field') in edit_v1.CONTENT_FIELDS}
                if anchor['source_id'] not in content_source_ids:
                    raise ValueError(f"{edit['id']}: posting-only fact date must cite a content or subject-binding source")
            else:
                raise ValueError(f"{edit['id']}: posting-only date compatibility is limited to facts and episodes")
            dates.append(anchor)
        if dates:
            restore[(edit['collection'], edit['id'])] = copy.deepcopy(time['anchors'])
            time['anchors'] = keep
    revised, receipt = edit_v1.apply_patch(base, clean, packet, schema)
    for (collection, ident), anchors in restore.items():
        item = next(x for x in revised[collection] if x['id'] == ident)
        item['time']['anchors'] = anchors
    errors = edit_v1.schema_errors(schema, revised)
    errors += v2.validate_graph(revised, world, require_relation_coverage=True)
    if errors:
        raise ValueError('; '.join(sorted(set(errors))))
    receipt.update({'raw_patch_sha256': edit_v1.object_digest(patch),
                    'validation_projection_patch_sha256': edit_v1.object_digest(clean),
                    'revised_sha256': edit_v1.object_digest(revised),
                    'posting_metadata_records': len(restore),
                    'scope': 'Same primitive semantics; literal posting-only time metadata scoped before validation projection (episode: same thread; fact: content/binding source); no event-date promotion'})
    return revised, receipt


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for x in value.values():
            yield from strings(x)
    elif isinstance(value, list):
        for x in value:
            yield from strings(x)


def components(base, patch):
    operations = [('edits', e) for e in patch['edits']]
    operations += [('relation_updates', e) for e in patch['relation_updates']]
    by_id = {}
    for i, (_, op) in enumerate(operations):
        by_id.setdefault(op['id'], []).append(i)
    original = {x['id']: x for k in (*edit_v1.COLLECTIONS, 'relations') for x in base[k]}
    adjacency = {i: set() for i in range(len(operations))}
    for i, (_, op) in enumerate(operations):
        refs = set(strings(op.get('value', {}))) | set(strings(original.get(op['id'], {}))) | {op['id']}
        for key in refs:
            for j in by_id.get(key, []):
                adjacency[i].add(j)
                adjacency[j].add(i)
    groups, visited = [], set()
    for i in range(len(operations)):
        if i in visited:
            continue
        stack, group = [i], []
        while stack:
            j = stack.pop()
            if j in visited:
                continue
            visited.add(j)
            group.append(j)
            stack.extend(sorted(adjacency[j]-visited, reverse=True))
        groups.append(sorted(group))
    return operations, groups


def accept_components(base, patch, packet):
    # A malformed outer patch or wrong base is not recoverable by deleting data.
    schema = packet['base_graph_contract']
    errors = edit_v1.schema_errors(edit_v1.patch_schema(schema), patch)
    if errors:
        raise ValueError('; '.join(errors))
    if patch['base_sha256'] != edit_v1.object_digest(base) or patch['world_id'] != base['world_id']:
        raise ValueError('base/world identity mismatch')
    original_bytes = edit_v1.canonical_bytes(base)
    empty = {**patch, 'edits': [], 'relation_updates': []}
    revised, _ = apply_with_posting_metadata(base, empty, packet)
    ops, groups = components(base, patch)
    accepted = copy.deepcopy(empty)
    decisions = []
    for group in groups:
        trial = copy.deepcopy(accepted)
        for i in group:
            collection, operation = ops[i]
            trial[collection].append(copy.deepcopy(operation))
        try:
            candidate, _ = apply_with_posting_metadata(base, trial, packet)
        except (ValueError, KeyError, TypeError) as exc:
            decisions.append({'ids': [ops[i][1]['id'] for i in group], 'accepted': False, 'reason': str(exc)})
        else:
            accepted, revised = trial, candidate
            decisions.append({'ids': [ops[i][1]['id'] for i in group], 'accepted': True})
    assert edit_v1.canonical_bytes(base) == original_bytes
    report = {'raw_patch_sha256': edit_v1.object_digest(patch),
              'accepted_patch_sha256': edit_v1.object_digest(accepted),
              'base_sha256': edit_v1.object_digest(base),
              'revised_sha256': edit_v1.object_digest(revised),
              'components': decisions, 'accepted_components': sum(x['accepted'] for x in decisions),
              'rejected_components': sum(not x['accepted'] for x in decisions),
              'original_unchanged': True,
              'scope': 'Deterministic dependency-component acceptance, no semantic correction or grading feedback; fallback retains original component'}
    return revised, accepted, report


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--input', required=True)
    p.add_argument('--patch', required=True)
    p.add_argument('--output-dir', required=True)
    args = p.parse_args()
    packet = json.loads(Path(args.input).read_text())
    patch = json.loads(Path(args.patch).read_text())
    revised, accepted, report = accept_components(packet['previous_output'], patch, packet)
    out = Path(args.output_dir)
    for name, value in [('repaired_graph.json', revised), ('accepted_patch.json', accepted), ('acceptance_receipt.json', report)]:
        write_new(out/name, value)
    for mode in ['strict_v1', 'semantic_overlap', 'family_prior']:
        for policy in ['native', 'supported_to_probable']:
            value = v3.compile_graph(revised, packet, v2.ProjectionConfig(mode=mode),
                                     v3.PreservationConfig(True, True, 'thread_closure', policy))
            write_new(out/f'{mode}__{policy}.json', value)
    print(json.dumps({k: v for k, v in report.items() if k != 'components'}))


if __name__ == '__main__':
    main()
