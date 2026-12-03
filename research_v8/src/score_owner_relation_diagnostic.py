"""Score the consenting owner's private relation-only diagnostic after sealing.

This is a single archived account, not a synthetic confirmation experiment.
Owner primary roles are incomplete role sets: do not compute role precision.
"""
from pathlib import Path
from html import escape
import hashlib
import json

from evaluation_metrics import relation_metrics
from experiment_io import digest, validate, write_new

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'private/owner_relation_diagnostic_20261204'
OUT = ROOT / 'deliverables'
ROLES = {'parent_of', 'child_of', 'sibling', 'cousin', 'classmate', 'roommate',
         'coworker', 'friend', 'other_personal', 'unknown'}
ROLE_ZH = {'parent_of': '父母', 'child_of': '子女', 'sibling': '兄弟姐妹',
           'cousin': '表/堂亲', 'classmate': '同学', 'roommate': '舍友',
           'coworker': '同事', 'friend': '朋友', 'other_personal': '其他熟人',
           'unknown': '类型未知'}
ARMS = {'direct': '直接读取', 'evidence_context': '来源与互动语境提示'}


def read(path):
    return json.loads(Path(path).read_text())


def main():
    protocol = read(BASE / 'protocol.private.json')
    evaluation = read(BASE / 'evaluation.private.json')
    labels = {x['actor_id']: x for x in evaluation['positive_acquaintances']}
    assert evaluation['roster_exhaustive'] and len(labels) == 17
    target = evaluation['target_id']
    result = {'scope': protocol['scope'], 'candidate_count': 91, 'sources': 328,
              'known_acquaintances': 17, 'model_sessions': 2,
              'model': 'gpt-6.1-sol', 'reasoning': 'low', 'arms': {},
              'limitations': ['One consenting owner and a historical partial public snapshot.',
                 'Primary roles are not exhaustive sets; unreported additional roles are not certified false.',
                 'No significance test, no real-platform generalization, no profile accuracy inference.',
                 'Scores are uncalibrated and the threshold was fixed at 0.5.',
                 'This context prompt is exploratory and is not the frozen synthetic source-graph method.']}
    common_world = None
    predictions = {}
    for job in protocol['jobs']:
        arm = job['arm']
        packet_path = Path(job['input'])
        packet = read(packet_path)
        run = Path(job['run_dir'])
        prediction = read(run / 'raw.json')
        start, finish = read(run / 'start.json'), read(run / 'finish.json')
        assert digest(packet_path) == job['input_sha256'] == start['input_sha256'] == finish['input_sha256']
        assert digest(run / 'raw.json') == finish['raw_sha256']
        assert start['configured_model'] == 'gpt-6.1-sol' and start['configured_reasoning'] == 'low'
        assert not validate(packet, prediction)
        assert prediction['claims'] == []
        if common_world is None:
            common_world = packet['world']
        else:
            assert packet['world'] == common_world
        relations = {r['source_id']: r for r in prediction['relations']}
        assert len(relations) == 91 and target not in relations
        assert all(r['target_id'] == target for r in relations.values())
        assert set(labels) <= set(relations)
        for r in relations.values():
            for h in r['type_hypotheses']:
                assert set(h['roles']) <= ROLES and h['roles']
        predictions[arm] = relations
        metrics = relation_metrics([{'score': r['acquaintance_score'], 'label': a in labels}
                                    for a, r in relations.items()], .5)
        rows, by_role = [], {}
        for actor, owner in labels.items():
            primary = {'parent': 'parent_of'}.get(owner['owner_primary_role'], owner['owner_primary_role'])
            r = relations[actor]
            h = max(r['type_hypotheses'], key=lambda h: (h['weight'], h['id']))
            known = set(h['roles']) - {'unknown'}
            detected = r['acquaintance_score'] >= .5
            row = {**owner, 'normalized_owner_primary_role': primary,
                   'acquaintance_score': r['acquaintance_score'], 'detected_at_0_5': detected,
                   'top_roles': h['roles'], 'top_configuration_weight': h['weight'],
                   'primary_role_in_top_configuration': primary in known,
                   'joint_acquaintance_and_primary_role_recovered': detected and primary in known,
                   'no_known_fine_role_in_top_configuration': not known,
                   'evidence_ids': r['evidence_ids'], 'reason': r['reason']}
            rows.append(row)
            b = by_role.setdefault(primary, {'n': 0, 'acquaintance_detected': 0,
                     'primary_role_in_top_configuration': 0, 'joint_recovered': 0})
            b['n'] += 1
            b['acquaintance_detected'] += int(detected)
            b['primary_role_in_top_configuration'] += int(primary in known)
            b['joint_recovered'] += int(detected and primary in known)
        result['arms'][arm] = {'acquaintance': metrics,
            'primary_role_in_top_configuration': sum(x['primary_role_in_top_configuration'] for x in rows),
            'joint_acquaintance_and_primary_role_recovered': sum(x['joint_acquaintance_and_primary_role_recovered'] for x in rows),
            'no_known_fine_role_in_top_configuration': sum(x['no_known_fine_role_in_top_configuration'] for x in rows),
            'unknown_or_below_acquaintance_threshold': sum(x['no_known_fine_role_in_top_configuration'] or not x['detected_at_0_5'] for x in rows),
            'by_owner_primary_role': by_role, 'owner_label_rows': rows,
            'input_sha256': digest(packet_path), 'raw_sha256': digest(run / 'raw.json')}
    write_new(BASE / 'results.private.json', result)
    # The public form includes no actor identifiers, text, names, or owner label rows.
    aggregate = {k: v for k, v in result.items() if k != 'arms'}
    aggregate['arms'] = {a: {k: v for k, v in s.items() if k not in
                             {'owner_label_rows', 'input_sha256', 'raw_sha256'}}
                         for a, s in result['arms'].items()}
    write_new(ROOT / 'reports/OWNER_RELATION_DIAGNOSTIC_AGGREGATE_20261204.json', aggregate)
    chunks = ['<h1>真实账号关系盲测</h1>', '<p class="subtitle">2026-12-04 · 私有逐人结果 · gpt-6.1-sol / low</p>',
              '<p>使用同一份已保存公开快照，覆盖 91 名候选和 328 条来源。你提供的 17 名熟人及关系类型没有进入两份预测输入；以下是封存输出后的对照。名单被声明为完整熟人名单，关系类型只是主要角色，不保证列尽重叠关系。</p>',
              '<p>这项检查只有一个账号，不计算显著性。来源与语境提示是单独的探索诊断，不能替代合成来源图方法的确认结果。快照没有完整覆盖现实生活，也不含重新抓取的材料。</p>']

    def table(headers, rows):
        chunks.append('<table><thead><tr>' + ''.join(f'<th>{escape(str(x))}</th>' for x in headers) +
                      '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{escape(str(x))}</td>' for x in row) + '</tr>' for row in rows) + '</tbody></table>')

    def fmt(v):
        return '未定义' if v is None else f'{v:.3f}'

    table(['方法', 'AP', '精确率', '召回率', 'F1', '误报/漏报', '熟人+主要类型恢复'],
          [[ARMS[a], fmt(s['acquaintance']['ap']), fmt(s['acquaintance']['precision']),
            fmt(s['acquaintance']['recall']), fmt(s['acquaintance']['f1']),
            f"{s['acquaintance']['fp']}/{s['acquaintance']['fn']}",
            f"{s['joint_acquaintance_and_primary_role_recovered']}/17"] for a, s in result['arms'].items()])
    chunks.append('<h2>17 人逐一比较</h2><p>分数是未经校准的模型判断。主要类型恢复要求熟人分数达到 0.5，且最高权重关系配置包含你提供的主要类型；没有额外类型的精确率评价。</p>')
    rowmaps = {a: {x['actor_id']: x for x in s['owner_label_rows']} for a, s in result['arms'].items()}
    table(['你提供的姓名', '主要关系', '直接：分数 / 最高配置', '语境：分数 / 最高配置', '主要类型恢复'],
          [[o['owner_name'], ROLE_ZH[rowmaps['direct'][actor]['normalized_owner_primary_role']],
            *[f"{rowmaps[a][actor]['acquaintance_score']:.2f} / " + '、'.join(ROLE_ZH[x] for x in rowmaps[a][actor]['top_roles']) for a in ARMS],
            ' / '.join('是' if rowmaps[a][actor]['joint_acquaintance_and_primary_role_recovered'] else '否' for a in ARMS)]
           for actor, o in labels.items()])
    chunks.append('<h2>封存理由与来源定位</h2>')
    for actor, owner in labels.items():
        chunks.append('<h3>' + escape(owner['owner_name']) + '</h3>')
        for arm in ARMS:
            row = rowmaps[arm][actor]
            chunks.append('<p><b>' + ARMS[arm] + '：</b>' + escape(row['reason']) +
                          '<br><span class="sources">来源：' + escape(', '.join(row['evidence_ids']) or '无') + '</span></p>')
    chunks.append('<h2>完整候选排序</h2><p>这张表用于核对误报和遗漏。只涉及候选与授权目标的关系，没有为候选建立个人画像。</p>')
    names = {a['id']: a['nickname'] for a in common_world['actors']}
    ordered = sorted(predictions['direct'], key=lambda a: (-predictions['direct'][a]['acquaintance_score'], a))
    table(['候选公开名', '名单内熟人', '直接分数', '语境分数'],
          [[names[a], '是' if a in labels else '否', f"{predictions['direct'][a]['acquaintance_score']:.2f}",
            f"{predictions['evidence_context'][a]['acquaintance_score']:.2f}"] for a in ordered])
    css = 'body{max-width:1050px;margin:40px auto;padding:0 24px;font-family:system-ui,sans-serif;line-height:1.65;color:#17324a}h1,h2{color:#164b66}table{width:100%;border-collapse:collapse;font-size:14px;margin:20px 0}th,td{padding:9px;border:1px solid #c5d4dd;text-align:left;vertical-align:top}th{background:#edf3f6}.subtitle,.sources{color:#647c8b;font-size:13px}tr:nth-child(even){background:#f8fbfc}'
    OUT.mkdir(exist_ok=True)
    path = OUT / 'Owner_Relationship_Audit_Private_20261204.html'
    path.write_text('<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><title>真实账号私有关系盲测</title><style>' + css + '</style></head><body>' + ''.join(chunks) + '</body></html>')
    print(json.dumps({'aggregate': aggregate, 'private_html': str(path)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
