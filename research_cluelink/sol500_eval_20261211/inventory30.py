#!/usr/bin/env python3
"""Render actual frozen types and trace their reported applications."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def text(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def render(run, output, overlap_cases=None):
    raw = (run / "types/frozen_types.json").read_bytes()
    freeze = read(run / "types/freeze.json")
    if hashlib.sha256(raw).hexdigest() != freeze["types_sha256"]:
        raise ValueError("Frozen type catalogue changed")
    catalog = json.loads(raw)
    overlap_by_type = {r["type_id"]: r for r in read(overlap_cases)["type_evidence_overlap"]} if overlap_cases else {}
    scope = read(run / "registry/scope.json")
    covered_fields = sorted({f for t in catalog["types"] for f in t["target_fields"]})
    discovery_fields, discovery_links = Counter(), Counter()
    for target in scope["development_targets"]:
        graph = read(run / "sealed" / target / "Discovery/single/graph.json")
        clues = {c["id"]: c for c in graph["clues"]}
        for candidate in graph["candidates"]:
            discovery_fields[candidate["field"]] += 1
            linked = any(clues[c]["relation_ids"] for c in candidate["clue_ids"])
            discovery_links["with_explicit_relation" if linked else "without_explicit_relation"] += 1
    discovery_summary = {"candidate_counts_by_field": dict(discovery_fields),
        "candidate_relation_link_counts": dict(discovery_links),
        "type_covered_fields": covered_fields,
        "type_uncovered_fields": sorted(set(scope["fields"]) - set(covered_fields)),
        "single_case_types": [t["id"] for t in catalog["types"] if len({c["target_id"] for c in t["evidence_cases"]}) == 1]}
    applications = defaultdict(list)
    complete = []
    for path in sorted((run / "sealed").glob("p*/Relation30/single/receipt.json")):
        packet = path.parent
        receipt = read(path)
        graph_raw = (packet / "graph.json").read_bytes()
        if hashlib.sha256(graph_raw).hexdigest() != receipt["outputs"]["graph.json"]:
            raise ValueError("Sealed graph changed")
        graph = json.loads(graph_raw)
        complete.append(graph["target_id"])
        for app in graph["type_applications"]:
            applications[app["type_id"]].append({"target_id": graph["target_id"], **app})
    lines = ["# 关系条件线索类型：实际冻结目录与迁移记录", "",
             "本目录来自20名开发人物的实际公开发现与两批模型归纳。研究者具体规则种子为0，未使用隐藏真值、关系标签、评分或证据审核。类型数量是整理结果，不是正确性或novelty的证明。", "",
             "开发20人属于归纳内；其余80人已被旧方法评测过。下列边界是归纳时提出的适用约束，实际不适用/不确定记录另列。模型自报应用或采用不能单独证明因果贡献。", "",
             f"冻结类型：{len(catalog['types'])}。已有封存新版画像：{len(complete)}/100。", "",
             f"类型覆盖{len(covered_fields)}个字段；尚未覆盖：{', '.join(discovery_summary['type_uncovered_fields'])}。目录未覆盖不会禁止逐人开放发现。开发候选中有显式关系连接{discovery_links['with_explicit_relation']}项，无显式关系连接{discovery_links['without_explicit_relation']}项；不能把所有整理收益都归为关系机制。", "",
             "引用重叠组按实际被引用的公开记录连接。组数不是统计独立样本数；同一事件服务多个目标时仍可能是重复案例。", "",
             "| ID | 类型 | 支持字段 | 开发案例数 | 验证80应用人数 | 验证引用重叠组 | 与开发引用重叠人数 |", "|---|---|---|---:|---:|---:|---:|"]
    rows = []
    for typ in catalog["types"]:
        observed = applications[typ["id"]]
        applied = sorted({a["target_id"] for a in observed if int(a["target_id"][1:]) > 20 and a["status"] == "applied"})
        rows.append({"type_id": typ["id"], "name": typ["name"],
                     "development_examples": sorted({c["target_id"] for c in typ["evidence_cases"]}),
                     "validation_applied_targets": applied, "reported_applications": observed,
                     "citation_overlap": overlap_by_type.get(typ["id"])})
        overlap = overlap_by_type.get(typ["id"], {})
        grouped = overlap.get("within_validation_citation_overlap", {}).get("component_count", "未统计")
        dev_overlap = len(overlap["validation_targets_with_dev_case_citation_overlap"]) if overlap else "未统计"
        lines.append(f"| {typ['id']} | {typ['name'].replace('|', '/')} | {', '.join(typ['target_fields'])} | {len(rows[-1]['development_examples'])} | {len(applied)} | {grouped} | {dev_overlap} |")
    for typ in catalog["types"]:
        lines += ["", f"## {typ['id']} {typ['name']}", "",
                  f"**关系条件：** {typ['relation_condition']}", "",
                  f"**来源事实模式：** {typ['source_feature_pattern']}", "",
                  f"**支持字段：** {', '.join(typ['target_fields'])}", "",
                  f"**解释：** {typ['interpretation']}", "", "**归纳时提出的适用与失败边界：**", ""]
        lines += ["- " + x for x in typ["boundaries"]]
        if typ["distinguishes_from"]:
            lines += ["", "**与相邻类型的区分：**", ""] + ["- " + x for x in typ["distinguishes_from"]]
        lines += ["", "**开发材料中的实际例子（归纳来源，不是正确性认证）：**", ""]
        for case in typ["evidence_cases"][:3]:
            graph = read(run / "sealed" / case["target_id"] / "Discovery/single/graph.json")
            facts = [f for f in graph["source_facts"] if f["id"] in case["fact_ids"]]
            candidates = [k for k in graph["candidates"] if k["id"] in case["candidate_ids"]]
            lines += [f"- {case['target_id']}：关系 {','.join(case['relation_ids']) or '无'}；事实 {','.join(case['fact_ids'])}；线索 {','.join(case['clue_ids'])}；候选 {','.join(case['candidate_ids'])}。"]
            for fact in facts[:2]:
                quotations = "；".join(f"{e['record_id']}：“{e['quote']}”" for e in fact["evidence"][:2])
                lines += [f"  {fact['id']}（主体{fact['subject_id']}，时期{fact['time_scope']}）：{fact['feature']}。{quotations}"]
            if candidates:
                lines += ["  提出候选：" + "；".join(k["field"] + "=" + text(k["value"]) for k in candidates) + "。"]
        actual = [a for a in applications[typ["id"]] if int(a["target_id"][1:]) > 20 and a["status"] != "applied"]
        lines += ["", "**验证人物中实际记录的未适用或不确定例子：**", ""]
        lines += [f"- {a['target_id']} / {a['status']}：{a['reason']}" for a in actual[:3]] or ["当前已完成画像中尚无该类记录；未被考虑与不适用不同。"]
    lines += ["", "## 类型更新过程", ""]
    for path in sorted((run / "sealed/__types__/induce").glob("*/types.json")):
        batch = read(path)
        lines += [f"### {path.parent.name}", "", f"累计案例{len(batch['seen_target_ids'])}，类型{len(batch['types'])}。", ""]
        lines += [f"- {c['action']}：{','.join(c['from_ids']) or '空'} → {','.join(c['to_ids']) or '空'}。{c['reason']}" for c in batch["change_log"]]
        lines += ["", "未纳入模式：", ""]
        lines += [f"- {c['description']}：{c['reason']}（{','.join(c['case_target_ids'])}）" for c in batch["rejected_patterns"]]
    output.mkdir(parents=True, exist_ok=True)
    (output / "CLUE_TYPES_30_zh.md").write_text("\n".join(lines) + "\n")
    result = {"types_sha256": freeze["types_sha256"], "completed_profile_targets": complete, "type_count": len(catalog["types"]), "discovery_summary": discovery_summary, "types": rows}
    (output / "type_application_trace.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return {"output": str(output), "types": len(rows), "completed_profiles": len(complete)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path); parser.add_argument("output", type=Path)
    parser.add_argument("--overlap-cases", type=Path)
    args = parser.parse_args()
    print(json.dumps(render(args.run, args.output, args.overlap_cases), ensure_ascii=False))
