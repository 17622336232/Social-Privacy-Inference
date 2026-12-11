#!/usr/bin/env python3
"""Post-seal diagnostics. This module must never be used for model inputs."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import evaluate as ev
import new_evaluate30 as adapter
import recount30 as rc


def value_text(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def diagnose(run, old, truth, cycle, output):
    scores = rc.read(cycle / "scores_private.json")
    rows = rc.read(cycle / "candidate_trace.json")
    old_scores, views, old_questions, _, _, _ = rc.load_verified(old)
    questions = rc.read(run / "registry/questions.json")
    refs = ev.reference_rows(rc.read(truth), questions)
    legacy_sem, _ = adapter.semantic_decisions(old / "semantic_review")
    new_sem, _ = adapter.semantic_decisions(run / "evaluation/semantic_review", legacy_sem)
    semantic = {**legacy_sem, **new_sem}
    graph_cache = {}
    packets, totals = [], Counter()
    buckets = defaultdict(list)
    for row in rows:
        target, qid = row["target_id"], row["question_id"]
        if target not in graph_cache:
            folder = run / "sealed" / target / "Relation30/single"
            receipt = rc.read(folder / "receipt.json")
            if rc.digest(folder / "graph.json") != receipt["outputs"]["graph.json"]:
                raise ValueError("Changed sealed graph")
            graph_cache[target] = rc.read(folder / "graph.json")
        graph = graph_cache[target]
        candidates = [c for c in graph["candidates"] if c["field"] == row["field"]]
        candidate_scores = {c["id"]: ev.classify(row["field"], {"value": c["value"], "confidence": c["confidence"]}, refs[qid], semantic) for c in candidates}
        clue_ids = {cid for c in candidates for cid in c["clue_ids"]}
        clues = [c for c in graph["clues"] if c["id"] in clue_ids]
        rids = {i for c in clues for i in c["relation_ids"]}
        fids = {i for c in clues for i in c["fact_ids"]}
        tids = sorted({i for c in clues for i in c["type_ids"]})
        applied_kids = set(row["applied_patch_candidate_ids"])
        applied_clue_ids = {cid for c in graph["candidates"] if c["id"] in applied_kids for cid in c["clue_ids"]}
        applied_tids = sorted({tid for c in graph["clues"] if c["id"] in applied_clue_ids for tid in c["type_ids"]})
        supported = row["Full_evidence"] in ("supported", "partial")
        old_label, new_label = row["DirectFull_label"], row["Relation30_label"]
        correct_candidates = [i for i, s in candidate_scores.items() if s["label"] == "C"]
        totals["completed_fields"] += 1
        if old_label == "A":
            totals["original_abstention"] += 1
            totals["original_abstention_with_candidate"] += bool(candidates)
            totals["original_abstention_with_confirmed_correct_candidate"] += bool(correct_candidates)
            if supported:
                totals["supported_original_abstention"] += 1
                totals["supported_original_abstention_with_candidate"] += bool(candidates)
                totals["supported_original_abstention_with_confirmed_correct_candidate"] += bool(correct_candidates)
        if supported and new_label == "A":
            totals["supported_final_abstention"] += 1
            totals["supported_final_abstention_without_candidate"] += not bool(candidates)
            totals["supported_final_abstention_with_candidate"] += bool(candidates)
            totals["supported_final_abstention_with_confirmed_correct_candidate"] += bool(correct_candidates)
            if not candidates:
                totals["final_abstention_without_candidate_evidence_" + row["Full_evidence"]] += 1
        packet = {"trace": row, "reference": refs[qid], "direct_score": scores["DirectFull"][qid],
                  "new_score": scores["Relation30"][qid], "candidates": candidates,
                  "control_scores": {a: scores[a][qid] for a in ("NoType", "NoRelation") if qid in scores.get(a, {})},
                  "candidate_score_without_new_review": candidate_scores,
                  "confirmed_correct_candidate_ids": correct_candidates, "clues": clues,
                  "relations": [r for r in graph["relations"] if r["id"] in rids],
                  "source_facts": [f for f in graph["source_facts"] if f["id"] in fids],
                  "type_ids": tids, "applied_patch_type_ids": applied_tids, "existing_full_audit": views["Full"][qid]}
        packets.append(packet)
        if supported and old_label in ("A", "W") and new_label == "C":
            buckets["有据新增正确"].append(packet)
        if supported and new_label == "W" and old_label in ("A", "C") and applied_tids:
            if scores["Relation30"][qid].get("coarse_compatible") is not True:
                buckets["迁移候选采用后错误"].append(packet)
            else:
                buckets["答案兼容但粒度不合"].append(packet)
        if supported and old_label == "A" and new_label == "A" and not candidates:
            buckets["有相关依据但未找到候选"].append(packet)
        if supported and old_label == "A" and new_label == "A" and correct_candidates:
            buckets["找到正确候选后仍未作答"].append(packet)
        if supported and old_label == "A" and new_label == "A" and candidates and not row["reported_used_candidate_ids"] and not correct_candidates:
            buckets["找到候选后未采用（未确认正确）"].append(packet)
        if old_label == "C" and new_label in ("W", "A"):
            buckets["原正确损失"].append(packet)
    selected = {}
    for name, items in buckets.items():
        # Descriptive case selection is not a sampling or scoring gate.
        # For missing candidates, show a concrete existing relational path
        # before weak background-only partial evidence.
        def case_order(packet):
            audit = packet["existing_full_audit"]
            relational_supported = audit["status"] == "supported" and any(
                p.get("route") == "relational" for p in audit.get("paths", []))
            priority = not relational_supported if name == "有相关依据但未找到候选" else not bool(packet["type_ids"])
            return (int(packet["trace"]["target_id"][1:]) <= 20, priority, packet["trace"]["question_id"])
        selected[name] = sorted(items, key=case_order)[:2]
    output.mkdir(parents=True, exist_ok=True)
    (output / "candidate_diagnostics_detailed.json").write_text(json.dumps({"counts": totals, "rows": packets}, ensure_ascii=False, indent=2) + "\n")
    (output / "representative_cases.json").write_text(json.dumps(selected, ensure_ascii=False, indent=2) + "\n")
    lines = ["# 新版关系条件方法：逐字段使用诊断与代表案例", "",
             "本报告只在画像封存后连接真值、旧证据审核及评分。未采用候选沿同一分类器和已封存语义决定做离线诊断，不新增语义模型调用；未确定候选继续标U。这些诊断不会反馈到类型或画像。", "",
             "代表案例在事后描述分析中选取，每类至多两项：优先验证人物；漏找类再优先旧审核中已有具体关系路径的S项，其余类优先已关联类型；最后按题ID排序。它们用于解释过程，不代表类型的总体正确率。模型自报采用不单独证明因果。", "",
             "有相关依据且未形成候选不等于该题必然可恢复：P可能只支持背景语境而没有具体答案；S也来自独立证据审核，不保证其候选等同预先登记真值。下列数量用于定位覆盖缺口，不作为可达到正确率的上限。", "",
             "## 全部已完成字段的诊断", "", "| 项目 | 数量 |", "|---|---:|"]
    lines += [f"| {k} | {v} |" for k, v in totals.items()]
    for name in ("有据新增正确", "迁移候选采用后错误", "答案兼容但粒度不合", "有相关依据但未找到候选", "找到正确候选后仍未作答", "找到候选后未采用（未确认正确）", "原正确损失"):
        lines += ["", "## " + name, "", f"符合上述描述条件的字段共{len(buckets[name])}项。", ""]
        for p in selected.get(name, []):
            r = p["trace"]
            lines += [f"### {r['question_id']}", "",
                      f"证据标签：{r['Full_evidence']}。DirectFull：{r['DirectFull_label']} / {value_text(r['DirectFull_value'])}；新版：{r['Relation30_label']} / {value_text(r['Relation30_value'])}。", "",
                      f"预定参考：{value_text(p['reference']['canonical'])}。类型：{', '.join(p['type_ids']) or '无显式类型绑定'}。", "",
                      f"实际应用patch所报告的类型ID：{', '.join(p['applied_patch_type_ids']) or '无'}。", "",
                      f"patch状态：{r['patch_status']}。报告采用：{', '.join(r['reported_used_candidate_ids']) or '无'}。", ""]
            if r["patch_reason"]:
                lines += ["模型修改说明：" + r["patch_reason"], ""]
            if p["control_scores"]:
                lines += ["同人物的机制对照：" + "；".join(a + "=" + s["label"] + " / " + value_text(s["value"]) for a, s in p["control_scores"].items()) + "。单个答案差异仍不证明内部因果中介。", ""]
            for c in p["candidates"]:
                label = p["candidate_score_without_new_review"][c["id"]]["label"]
                lines += [f"- 候选{c['id']}：{value_text(c['value'])}；离线标签{label}。{c['rationale']}"]
            for rejected in r["reported_rejected_candidates"]:
                lines += [f"- 拒绝{rejected['candidate_id']}：{rejected['reason']}"]
            lines += ["", "原文和归属记录：", ""]
            for f in p["source_facts"][:4]:
                quotes = "；".join(f"{e['record_id']}：“{e['quote']}”" for e in f["evidence"][:2])
                lines += [f"- {f['id']}，主体{f['subject_id']}，时期{f['time_scope']}。{f['feature']}。{quotes}"]
            if not p["source_facts"]:
                lines += ["既有独立Full审核记录（未经本轮改写）：", "", "```json", json.dumps(p["existing_full_audit"], ensure_ascii=False, indent=2), "```"]
    (output / "CASEBOOK_30_zh.md").write_text("\n".join(lines) + "\n")
    return {"output": str(output), "counts": totals, "case_counts": {k: len(v) for k, v in buckets.items()}}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("run", "old", "truth", "cycle", "output"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    print(json.dumps(diagnose(a.run, a.old, a.truth, a.cycle, a.output), ensure_ascii=False))
