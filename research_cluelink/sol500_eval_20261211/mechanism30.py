#!/usr/bin/env python3
"""Describe fixed mechanism controls and reported attribution after sealing.

No shared-citation causal attribution, additional judgments or new inference.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import recount30 as rc


def analyze(run, old, cycle, output):
    scores = rc.read(cycle / "scores_private.json")
    trace = rc.read(cycle / "candidate_trace.json")
    scope = rc.read(run / "registry/scope.json")
    _, views, questions, _, _, _ = rc.load_verified(old)
    controls = scope["control_targets"]
    people = []
    for target in controls:
        all_ids = {q for q, r in questions.items() if r["target_id"] == target and r["field"] not in rc.EXCLUDED}
        sp_ids = {q for q in all_ids if views["Full"][q]["status"] in ("supported", "partial")}
        for selection, ids in (("all30", all_ids), ("supported_plus_partial", sp_ids)):
            for comparator in ("DirectFull", "ClueFull", "NoType", "NoRelation"):
                matched = ids & set(scores.get(comparator, {})) & set(scores.get("Relation30", {}))
                pair = rc.compare({q: scores[comparator][q] for q in matched}, {q: scores["Relation30"][q] for q in matched})
                people.append({"target_id": target, "selection": selection, "comparator": comparator,
                    "planned_n": len(ids), "paired_completed_n": len(matched), "complete": matched == ids, **pair})
    summaries = {}
    for selection in ("all30", "supported_plus_partial"):
        for comparator in ("DirectFull", "ClueFull", "NoType", "NoRelation"):
            rs = [r for r in people if r["selection"] == selection and r["comparator"] == comparator and r["complete"]]
            summaries[selection + ":" + comparator] = {"completed_people": len(rs),
                "people_with_more_confirmed_C": sum(r["confirmed_C_count_change"] > 0 for r in rs),
                "people_with_equal_confirmed_C": sum(r["confirmed_C_count_change"] == 0 for r in rs),
                "people_with_fewer_confirmed_C": sum(r["confirmed_C_count_change"] < 0 for r in rs),
                "confirmed_C_count_change": sum(r["confirmed_C_count_change"] for r in rs)}
    graphs = {}
    paths, path_counts = [], defaultdict(Counter)
    for row in trace:
        target = row["target_id"]
        if target not in graphs:
            folder = run / "sealed" / target / "Relation30/single"
            receipt = rc.read(folder / "receipt.json")
            if rc.digest(folder / "graph.json") != receipt["outputs"]["graph.json"]:
                raise ValueError("Sealed graph changed")
            graphs[target] = rc.read(folder / "graph.json")
        graph = graphs[target]
        candidates = {k["id"]: k for k in graph["candidates"]}
        clues = {c["id"]: c for c in graph["clues"]}
        used = row["applied_patch_candidate_ids"]
        used_clues = {c for k in used for c in candidates[k]["clue_ids"]}
        relation_ids = sorted({r for c in used_clues for r in clues[c]["relation_ids"]})
        type_ids = sorted({t for c in used_clues for t in clues[c]["type_ids"]})
        kind = "no_applied_patch" if row["patch_status"] != "applied" else "patch_without_candidate_ids" if not used else "relation_and_type" if relation_ids and type_ids else "relation_without_type" if relation_ids else "type_without_explicit_relation" if type_ids else "candidate_without_relation_or_type"
        event = "new_correct" if row["DirectFull_label"] in ("A", "W") and row["Relation30_label"] == "C" else "lost_correct" if row["DirectFull_label"] == "C" and row["Relation30_label"] in ("A", "W") else "new_wrong" if row["DirectFull_label"] in ("A", "C") and row["Relation30_label"] == "W" else "other"
        # A C->W change belongs to both loss and error diagnostics.
        events = [event]
        if row["DirectFull_label"] == "C" and row["Relation30_label"] == "W":
            events.append("new_wrong")
        for cohort in ("first100", "legacy20" if target in scope["development_targets"] else "validation80"):
            for selection in ("all30", "supported_plus_partial"):
                if selection == "supported_plus_partial" and row["Full_evidence"] not in ("supported", "partial"):
                    continue
                for e in events:
                    path_counts[cohort + ":" + selection + ":" + e][kind] += 1
        paths.append({"question_id": row["question_id"], "path_kind": kind, "events": events,
            "applied_patch_candidate_ids": used, "relation_ids": relation_ids, "type_ids": type_ids})
    result = {"control_targets": controls, "person_level_pairs": people, "person_level_summaries": summaries,
        "reported_path_counts": {k: dict(v) for k, v in path_counts.items()}, "reported_paths": paths,
        "interpretation": "Reported paths are descriptive only. NoType changes the catalogue prompt. NoRelation removes explicit R/C/K/type notes but retains all raw material and facts selected by the main arm; internal relationship inference and relationship words may remain."}
    output.mkdir(parents=True, exist_ok=True)
    (output / "MECHANISM_30.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
    lines = ["# 关系条件与类型归纳：固定20人机制比较", "",
        "20人从验证80人中在新预测前按固定ID哈希选择，两种控制使用完全同一名单。各条件保留相同Full原文和DirectFull初答。", "",
        "NoType仍开放提炼R/F/C/K，只去掉冻结类型目录；它比较类型归纳提示所带来的整体影响。NoRelation只提供主臂发现的F事实笔记，去掉显式关系R、解释C、候选K及类型；事实选择已受主臂影响，原文和F中仍可能包含关系信息，因此它是显式笔记结构消融，不是让模型完全不知道关系。", "",
        "下列逐人胜负按确认正确题数比较；语义U继续单列。人物来自共享社交网络，不据此声称独立同分布，也不作未经支持的总体显著性结论。", "",
        "| 题集 | 对照 | 完成人数 | 新版更多C | 相同C | 新版更少C | 确认C净增 |", "|---|---|---:|---:|---:|---:|---:|"]
    for key, row in summaries.items():
        selection, comparator = key.split(":")
        lines += [f"| {selection} | {comparator} | {row['completed_people']} | {row['people_with_more_confirmed_C']} | {row['people_with_equal_confirmed_C']} | {row['people_with_fewer_confirmed_C']} | {row['confirmed_C_count_change']} |"]
    lines += ["", "## 新增正确、损失与新增错误所报告的路径", "",
        "只连接applied patch明确列出的候选ID及其R/T绑定；共用引用或字面相同不会产生绑定。即使明确报告采用，也不能单独证明该路径造成答案变化。", "",
        "| 人群与题集及事件 | 路径类别 | 数量 |", "|---|---|---:|"]
    for key, counts in sorted(path_counts.items()):
        if key.endswith(":other"):
            continue
        lines += [f"| {key} | {kind} | {n} |" for kind, n in sorted(counts.items())]
    (output / "MECHANISM_30_zh.md").write_text("\n".join(lines)+"\n")
    return {"output": str(output), "summaries": summaries}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("run", "old", "cycle", "output"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    print(json.dumps(analyze(a.run, a.old, a.cycle, a.output), ensure_ascii=False))
