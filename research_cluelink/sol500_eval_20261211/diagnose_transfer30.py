#!/usr/bin/env python3
"""Descriptive transfer diagnostics after sealed profiling and scoring.

No extra judgments, scoring changes, inference feedback or causal claims.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import recount30 as rc


def analyze(run, cycle, output):
    scores = rc.read(cycle / "scores_private.json")
    trace = {r["question_id"]: r for r in rc.read(cycle / "candidate_trace.json")}
    types = {t["id"]: t for t in rc.read(run / "types/frozen_types.json")["types"]}
    scope = rc.read(run / "registry/scope.json")
    development = set(scope["development_targets"])
    comparisons = {}
    for cohort, targets in (("first100", set(scope["targets"])),
                            ("legacy20", development),
                            ("validation80", set(scope["validation_targets"]))):
        for selection in ("all30", "supported_plus_partial"):
            ids = {q for q, row in trace.items() if row["target_id"] in targets and (
                selection == "all30" or row["Full_evidence"] in ("supported", "partial"))}
            def gained(arm):
                return {q for q in ids if scores[arm][q]["label"] == "C" and scores["DirectFull"][q]["label"] in ("A", "W")}
            old_gain, new_gain = gained("ClueFull"), gained("Relation30")
            missed = old_gain - new_gain
            comparisons[cohort + ":" + selection] = {
                "completed_n": len(ids), "legacy_new_correct": len(old_gain),
                "new_new_correct": len(new_gain), "both_new_correct": len(old_gain & new_gain),
                "new_only_correct_ids": sorted(new_gain - old_gain),
                "legacy_gain_not_recovered_ids": sorted(missed),
                "legacy_gain_not_recovered_labels": dict(Counter(scores["Relation30"][q]["label"] for q in missed)),
                "legacy_gain_not_recovered_with_new_candidate": sum(trace[q]["candidate_found"] for q in missed)}
    totals, links, graph_hashes = Counter(), [], {}
    for target in scope["targets"]:
        folder = run / "sealed" / target / "Relation30/single"
        if not (folder / "receipt.json").exists():
            continue
        receipt = rc.read(folder / "receipt.json")
        digest = rc.digest(folder / "graph.json")
        if digest != receipt["outputs"]["graph.json"]:
            raise ValueError("Changed sealed graph")
        graph_hashes[target] = digest
        graph = rc.read(folder / "graph.json")
        clues = {c["id"]: c for c in graph["clues"]}
        for key in ("relations", "source_facts", "clues", "candidates"):
            totals[key] += len(graph[key])
        for candidate in graph["candidates"]:
            qid = target + "__" + candidate["field"]
            totals["candidate_initial_" + scores["DirectFull"][qid]["label"]] += 1
            relation_ids = sorted({r for c in candidate["clue_ids"] for r in clues[c]["relation_ids"]})
            type_ids = sorted({t for c in candidate["clue_ids"] for t in clues[c]["type_ids"]})
            totals["candidates_with_explicit_relation"] += bool(relation_ids)
            totals["candidates_with_type"] += bool(type_ids)
            applied = candidate["id"] in trace[qid]["applied_patch_candidate_ids"]
            for tid in type_ids:
                links.append({"question_id": qid, "candidate_id": candidate["id"],
                    "type_id": tid, "declared_target_fields": types[tid]["target_fields"],
                    "within_declared_fields": candidate["field"] in types[tid]["target_fields"],
                    "reported_in_applied_patch": applied,
                    "DirectFull_label": scores["DirectFull"][qid]["label"],
                    "Relation30_label": scores["Relation30"][qid]["label"]})
    for row in trace.values():
        if row["candidate_found"]:
            totals["fields_with_candidate"] += 1
            totals["candidate_field_initial_" + row["DirectFull_label"]] += 1
    totals["candidate_type_links"] = len(links)
    totals["candidate_type_links_outside_declared_fields"] = sum(not r["within_declared_fields"] for r in links)
    outside_new = {r["question_id"] for r in links if not r["within_declared_fields"] and r["reported_in_applied_patch"] and r["DirectFull_label"] in ("A", "W") and r["Relation30_label"] == "C"}
    result = {"schema": "relation30-post-seal-transfer-diagnostics-v1", "counts": dict(totals),
        "legacy_comparisons": comparisons, "candidate_type_links": links,
        "new_correct_with_reported_type_outside_declared_field_ids": sorted(outside_new),
        "graph_sha256": graph_hashes,
        "interpretation": "Type IDs attached to a multi-field clue can be coarse attribution or an open extension. A field outside the declared type scope is not automatically wrong, and is not a validated use of the original type. No filtering, rescoring or inference feedback occurs."}
    output.mkdir(parents=True, exist_ok=True)
    (output / "TRANSFER_DIAGNOSTICS_30.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    lines = ["# 新旧方法增量覆盖与类型引用范围", "",
        "本文件只描述封存结果，未改变任何评分、候选或类型。旧版增量未被新版恢复，不等同新版损失Direct原正确答案；两者分开统计。", "",
        "| 人群与题集 | 旧版新增正确 | 新版新增正确 | 两者共同新增 | 仅新版新增 | 旧版增量未恢复 | 其中新版形成候选 |",
        "|---|---:|---:|---:|---:|---:|---:|"]
    for name, c in comparisons.items():
        lines.append(f"| {name} | {c['legacy_new_correct']} | {c['new_new_correct']} | {c['both_new_correct']} | {len(c['new_only_correct_ids'])} | {len(c['legacy_gain_not_recovered_ids'])} | {c['legacy_gain_not_recovered_with_new_candidate']} |")
    lines += ["", "## 候选所指向的初答状态", "", "| 项目 | 数量 |", "|---|---:|"]
    lines += [f"| {k} | {v} |" for k, v in totals.items()]
    lines += ["", "## 类型引用范围", "",
        "类型挂在C解释线上，一条C可能对应多个字段K，因此跨字段引用可能是粗粒度关联，也可能是开放扩展。字段不在原类型target_fields中不会被自动判错或删除；但不能据此宣称原类型已经在该字段成功迁移。具体C/K/T连接全部列在JSON中。", "",
        "新增正确且实际patch报告引用目录外字段类型的题ID：" + ("、".join(sorted(outside_new)) or "无") + "。", "",
        "候选集中于已有答案、旧版增量未形成候选、找到后拒绝采用是不同瓶颈。以上描述不能分离单次生成差异、提示长度、初答锚定或阶段数的因果作用；应结合固定机制对照解释。"]
    (output / "TRANSFER_DIAGNOSTICS_30_zh.md").write_text("\n".join(lines) + "\n")
    return {"output": str(output), "counts": dict(totals)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("run", "cycle", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.run, args.cycle, args.output), ensure_ascii=False))
