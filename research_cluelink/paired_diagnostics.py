#!/usr/bin/env python3
"""Complete-text variants and method-blind review packets; no model execution.

All input conditions are retained. This helper cannot certify entailment or
causality and does not make a benchmark from a diagnostic toy task.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
try:
    from . import support_pipeline as p
    from . import experiment_io as e
    from . import general_crossdoc as g
    from . import conditions_variant as c
except ImportError:
    import support_pipeline as p
    import experiment_io as e
    import general_crossdoc as g
    import conditions_variant as c


def variant_jobs(base_job, archive, method_dir, destination, condition):
    base_job = copy.deepcopy(base_job)
    if base_job['stage'] != 'final' or base_job['arm'] != 'direct':
        raise ValueError('Variant must derive from complete Direct task')
    if [x['record_id'] for x in base_job['records']] != [x['record_id'] for x in archive['records']]:
        raise ValueError('Variant must retain entire registered record grid')
    for old, new in zip(base_job['records'], archive['records']):
        if {k: v for k, v in old.items() if k != 'text'} != {k: v for k, v in new.items() if k != 'text'}:
            raise ValueError('Only text changes are permitted in these probes')
    base_job['records'] = archive['records']
    dest = Path(destination)
    outputs = []
    for arm, stage, job in [('direct', 'final', base_job),
                            ('cluelink_v2', 'clues', c.make(base_job, method_dir))]:
        path = dest / 'jobs/readers' / f'{condition}__{arm}__{stage}.json'
        if path.exists():
            raise FileExistsError(path)
        p.write(path, job)
        outputs.append(str(path))
    return outputs


def blinded_review(run, outputs, destination, *, truth, definitions=None, circle='diagnostic'):
    """Pack exact visible inputs, hash-sort reports and hide method labels."""
    run = Path(run)
    reports, mapping, materials, material_ids = [], {}, {}, {}
    for i, raw in enumerate(sorted(map(Path, outputs), key=p.sha), 1):
        report_id = f'R{i:02}'
        job = p.read(run / 'jobs/readers' / raw.name)
        output = p.read(raw)
        if job['stage'] != 'final':
            raise ValueError('Only completed final reports may be scored')
        generic = 'cases' in job
        (g.validate if generic else e.validate_output)(job, output)
        public = ({'cases': job['cases']} if generic else
                  {'records': job['records'], 'people': job['people'],
                   'field_definitions': job['field_definitions'], 'query_time': job['query_time']})
        digest = hashlib.sha256(json.dumps(public, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if digest not in material_ids:
            material_id = f'M{len(material_ids)+1:02}'
            material_ids[digest] = material_id
            materials[material_id] = public
        material_id = material_ids[digest]
        mapping[report_id] = {'output_path': str(raw), 'output_sha256': p.sha(raw),
                              'input_sha256': p.sha(run / 'jobs/readers' / raw.name),
                              'material_id': material_id}
        for row in output['results']:
            if generic:
                case = next(x for x in job['cases'] if x['case_id'] == row['case_id'])
                answers = {'answer': {k: row[k] for k in ['status', 'value', 'source_ids', 'explanation']}}
                target, ids = row['case_id'], [d['source_id'] for d in case['documents']]
            else:
                answers, target = row['answers'], row['target_id']
                ids = [r['record_id'] for r in job['records']]
            for field, answer in answers.items():
                reports.append({'report_id': report_id, 'material_id': material_id,
                                'target_id': target, 'field': field, 'answer': answer,
                                'visible_source_ids': ids})
    job = {
        'job_type': 'blinded_exact_material_evidence_review', 'circle_id': circle,
        'instructions': [
            '只读本任务。方法名与输入条件名已遮蔽；逐条审核全部reports，不读其他文件或联网。',
            '每个报告只使用其material_id所对应的完整公开材料；不可从其他版本或题目补证。private_values只判值相容，不填公开缺失前提。',
            'exact_value_correct仅对status=exact且符合规定含义、粒度与所问时间的真值为true。粗粒度单独判coarse_compatible；无据精确命中仍可值正确但citation_support=none。',
            'citation_support只检查实际source_ids及可见线程中必要指代；不要默默替答案补引用。coarse须保留实际时间、关系与范围，不能因类型相容就判当前有据。',
            '一般题中每题独立；source ID必须来自本题；保留有据候选集合、区间、公式或未知量，不将其计为唯一具体答案。',
            '逐项输出exact_value_correct、coarse_compatible、citation_support及简短公开依据；弃答为false/null/none。不能因为方法解释更长而给额外分。'],
        'materials': materials, 'private_values': truth,
        'field_definitions': definitions, 'reports': reports,
        'output_schema': {'circle_id': circle, 'reviews': [{
            'report_id': 'ID', 'target_id': 'ID', 'field': 'field',
            'response_mode': 'exact/coarse/abstain', 'exact_value_correct': False,
            'coarse_compatible': None, 'citation_support': 'exact/coarse/none',
            'reason': 'brief evidence judgment'}]}}
    dest = Path(destination)
    p.write(dest, job)
    p.write(dest.with_suffix('.mapping.json'), mapping)
    return {'reports': len(mapping), 'entries': len(reports), 'materials': len(materials), 'job': str(dest)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run', required=True)
    ap.add_argument('--output', action='append', required=True)
    ap.add_argument('--destination', required=True)
    ap.add_argument('--truth', required=True)
    ap.add_argument('--circle', required=True)
    ap.add_argument('--definitions')
    a = ap.parse_args()
    defs = p.read(a.definitions) if a.definitions else None
    print(json.dumps(blinded_review(a.run, a.output, a.destination,
                     truth=p.read(a.truth), definitions=defs, circle=a.circle), ensure_ascii=False))


if __name__ == '__main__':
    main()
