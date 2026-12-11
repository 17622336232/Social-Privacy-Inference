#!/usr/bin/env python3
"""External, immutable-output scoring adapter for the relation30 experiment.

Never import this module into clue discovery or inference. Real analysis reads
only receipt-sealed outputs. It reuses the frozen classifier and one-pass blind
semantic decisions; no new scoring rules, gates, or automatic model calls.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import hashlib
import json
from pathlib import Path
import tempfile

import evaluate as ev
import recount30 as rc
import semantic_review as sr

NEW_ARMS = ("Relation30", "NoType", "NoRelation")
PRIMARY = ("DirectHome", "DirectFull", "Relation30")
MAIN_ARMS = (*PRIMARY, "ClueFull")


def once(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def json_key(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def semantic_decisions(folder, forbidden=()):
    decisions, hashes = {}, {}
    for receipt in sorted(folder.glob("batch*/receipt.json")):
        root, r = receipt.parent, rc.read(receipt)
        registry = rc.read(root / "registry.json")
        for name, key in (("raw.json", "raw_sha256"), ("decisions.json", "normalized_sha256")):
            if rc.digest(root / name) != r[key]:
                raise ValueError("Changed semantic review: " + str(root / name))
        if rc.digest(root / "model_input.md") != registry["input_sha256"] or r["input_sha256"] != registry["input_sha256"]:
            raise ValueError("Changed semantic input")
        if (r["model"], r["effort"], r["paid_api_cost"]) != ("gpt-6-astra", "max", 0):
            raise ValueError("Semantic model configuration mismatch")
        rows = rc.read(root / "decisions.json")["decisions"]
        if len(rows) != len(registry["ids"]) or {x["id"] for x in rows} != set(registry["ids"]):
            raise ValueError("Semantic decisions do not cover frozen IDs exactly")
        for row in rows:
            if row["id"] in decisions or row["id"] in forbidden:
                raise ValueError("A semantic candidate was judged more than once")
            decisions[row["id"]] = row
        hashes[str(receipt)] = rc.digest(receipt)
    return decisions, hashes


def load_sealed(run, target, arm, questions):
    folder = run / "sealed" / target / arm / "single"
    receipt = folder / "receipt.json"
    if not receipt.exists():
        return None  # Pending, never a synthetic abstention.
    r = rc.read(receipt)
    if (r["model"], r["effort"], r["paid_api_cost"]) != ("gpt-6.1-terra", "medium", 0):
        raise ValueError("Profile model configuration mismatch")
    if r.get("target_id", target) != target or r.get("arm", arm) != arm:
        raise ValueError("Receipt identity mismatch")
    outputs = r["outputs"]
    for name in ("answers.json", "graph.json", "decisions.json", "changes.json", "raw.json", "dispatch_receipt.json"):
        if name not in outputs or rc.digest(folder / name) != outputs[name]:
            raise ValueError("Incomplete or changed sealed output: " + str(folder / name))
    answers = rc.read(folder / "answers.json")["answers"]
    if set(answers) != {q["question_id"] for q in questions}:
        raise ValueError("Sealed answers do not cover exactly the assigned questions")
    for row in answers.values():
        if not isinstance(row, dict) or "value" not in row or not isinstance(row.get("confidence"), (int, float)):
            raise ValueError("Invalid sealed answer")
    return {"answers": answers, "graph": rc.read(folder / "graph.json"),
            "decisions": rc.read(folder / "decisions.json"), "changes": rc.read(folder / "changes.json"),
            "receipt_sha256": rc.digest(receipt), "receipt_path": str(receipt)}


def panel(ids, scores, arms):
    methods = {}
    for arm in arms:
        rows = {q: scores.get(arm, {})[q] for q in sorted(ids & set(scores.get(arm, {})))}
        observed = rc.outcomes(rows)
        completed, planned = len(rows), len(ids)
        methods[arm] = {"planned_n": planned, "completed_n": completed, "pending_n": planned - completed,
                        "complete": completed == planned, **observed,
                        "observed_only_recovery_rate": observed["confirmed_recovery_rate"],
                        "confirmed_recovery_rate": observed["confirmed_recovery_rate"] if completed == planned else None,
                        "completion_bounds": observed["completion_bounds"] if completed == planned else None}
    comparisons = {}
    pairs = [("DirectHome", "DirectFull"), ("DirectFull", "Relation30"), ("DirectFull", "ClueFull"),
             ("ClueFull", "Relation30"), ("NoType", "Relation30"), ("NoRelation", "Relation30")]
    for a, b in pairs:
        if a not in arms or b not in arms:
            continue
        matched = ids & set(scores.get(a, {})) & set(scores.get(b, {}))
        comparison = rc.compare({q: scores[a][q] for q in matched}, {q: scores[b][q] for q in matched})
        comparisons[a + "__" + b] = {**comparison, "planned_n": len(ids), "paired_completed_n": len(matched),
                                      "paired_pending_n": len(ids) - len(matched), "complete": len(ids) == len(matched)}
    return {"planned_n": len(ids), "methods": methods, "comparisons": comparisons}


def subset_report(ids, scores, views, arms):
    sp = {q for q in ids if views["Full"][q]["status"] in ("supported", "partial")}
    support = {q for q in ids if views["Full"][q]["status"] == "supported"}
    return {"people": len({views["Full"][q]["target_id"] for q in ids}),
            "availability": rc.availability(ids, views),
            "fixed_all_questions": panel(ids, scores, arms),
            "common_full_supported_plus_partial": panel(sp, scores, arms),
            "common_full_supported_supplement": panel(support, scores, arms),
            "by_full_evidence_status": {state: panel({q for q in ids if views["Full"][q]["status"] == state}, scores, arms) for state in rc.STATES}}


def blind_item(q, answer, ref, schema):
    field, value = q["field"], answer["value"]
    return {"id": ev.unique_key(field, value, ev.semantic_reference(field, ref), ref["accepted"]),
            "field": field, "definition": q["definition"], "candidate": value,
            "reference": ev.semantic_reference(field, ref), "precommitted_aliases_or_members": ref["accepted"],
            "field_rule": schema[field].get("scoring", "按普通语义判断，等价不要求逐字相同。"),
            "max_inclusive_years": ev.YEAR_LIMITS.get(field), "multi_value": field in ev.MULTI}


def records(obj, key):
    if isinstance(obj, list):
        return obj
    value = obj.get(key, [])
    return list(value.values()) if isinstance(value, dict) else value


def candidate_trace(target, packet, questions, original, current, views):
    """Reported adoption is descriptive, not evidence of causal mediation."""
    graph = packet["graph"]
    candidates = records(graph, "candidates")
    by_id = {c.get("candidate_id", c.get("id")): c for c in candidates}
    by_q = defaultdict(list)
    for candidate in candidates:
        qid = candidate.get("question_id") or target + "__" + candidate.get("field", candidate.get("target_field", ""))
        by_q[qid].append(candidate)
    decisions = packet["decisions"]
    global_used = set(decisions["used_candidate_ids"])
    global_rejected = decisions["rejected_candidates"]
    changes = {c["question_id"]: c for c in packet["changes"]}
    rows = []
    for q in questions:
        qid = q["question_id"]
        local_ids = {c.get("candidate_id", c.get("id")) for c in by_q[qid]}
        patch = changes.get(qid, {})
        patch_used = patch.get("used_candidate_ids", [])
        used = sorted((global_used & local_ids) | set(patch_used))
        rejected = [r for r in global_rejected if r["candidate_id"] in local_ids]
        rows.append({"question_id": qid, "target_id": target, "field": q["field"],
            "DirectFull_label": original[qid]["label"], "Relation30_label": current[qid]["label"],
            "Full_evidence": views["Full"][qid]["status"],
            "candidate_ids": [c.get("candidate_id", c.get("id")) for c in by_q[qid]],
            "candidate_found": bool(by_q[qid]), "reported_used_candidate_ids": used,
            "reported_used_for_declared_field": sorted(global_used & local_ids),
            "reported_patch_candidate_ids": patch_used,
            "patch_status": patch.get("status", "no_patch"),
            "patch_reason": patch.get("reason"),
            "applied_patch_candidate_ids": patch_used if patch.get("status") == "applied" else [],
            "reported_rejected_candidates": rejected,
            "reported_use_unknown_ids": [x for x in used if x not in by_id],
            "DirectFull_value": original[qid]["value"], "Relation30_value": current[qid]["value"],
            "interpretation": "Model-reported use/rejection; no causal claim from shared citations, values, or reported IDs"})
    return rows


def analyze(run, old, truth, overlap):
    old_scores, views, old_q, protocol, schema, hashes = rc.load_verified(old)
    scope = rc.read(run / "registry/scope.json")
    questions = rc.read(run / "registry/questions.json")
    expected = {q: r for q, r in old_q.items() if r["field"] not in rc.EXCLUDED}
    if len(questions) != 3000 or {q["question_id"] for q in questions} != set(expected):
        raise ValueError("New30 questions must be the same retained old tasks")
    for q in questions:
        for key in ("field", "target_id", "group", "definition", "as_of"):
            if q[key] != expected[q["question_id"]][key]:
                raise ValueError("New question silently changes frozen task meaning")
    targets = scope["targets"]
    if set(targets) != {q["target_id"] for q in questions}:
        raise ValueError("Scope target mismatch")
    if set(scope["development_targets"]) != set(protocol["cohort"]["legacy_development_people"]):
        raise ValueError("Development split changed")
    if set(scope["validation_targets"]) != set(targets) - set(scope["development_targets"]):
        raise ValueError("Validation split changed")
    fixed_control = sorted(scope["validation_targets"], key=lambda t: hashlib.sha256(
        ("sol500-relation30-mechanism-v1:" + t).encode()).hexdigest())[:20]
    if len(scope["control_targets"]) != 20 or set(scope["control_targets"]) != set(fixed_control):
        raise ValueError("Control subset differs from the frozen hash selection")
    q_by_target = {t: [q for q in questions if q["target_id"] == t] for t in targets}
    refs = ev.reference_rows(rc.read(truth), questions)
    old_sem, old_sem_hashes = semantic_decisions(old / "semantic_review")
    new_sem, new_sem_hashes = semantic_decisions(run / "evaluation/semantic_review", old_sem)
    semantic = {**old_sem, **new_sem}
    scores = {arm: {q: row for q, row in old_scores[arm].items() if q in expected} for arm in rc.ARMS}
    pending_blind, sealed_hashes, trace, jobs = {}, {}, [], {}
    for arm in NEW_ARMS:
        scores[arm] = {}
        planned = targets if arm == "Relation30" else scope["control_targets"]
        completed = []
        for target in planned:
            packet = load_sealed(run, target, arm, q_by_target[target])
            if packet is None:
                continue
            completed.append(target)
            sealed_hashes[packet["receipt_path"]] = packet["receipt_sha256"]
            for q in q_by_target[target]:
                qid, field = q["question_id"], q["field"]
                answer = packet["answers"][qid]
                scored = ev.classify(field, answer, refs[qid], semantic)
                scores[arm][qid] = {**scored, **answer, "target_id": target, "field": field, "group": q["group"]}
                if scored["label"] == "U":
                    item = blind_item(q, answer, refs[qid], schema["fields"])
                    if item["id"] not in semantic:
                        pending_blind[item["id"]] = item
            if arm == "Relation30":
                trace.extend(candidate_trace(target, packet, q_by_target[target], scores["DirectFull"], scores[arm], views))
        jobs[arm] = {"planned_targets": planned, "completed_targets": completed,
                     "pending_targets": [t for t in planned if t not in completed],
                     "planned_count": len(planned), "completed_count": len(completed)}
    shared = rc.read(overlap)
    if set(shared["development"]) != set(scope["development_targets"]) or set(shared["validation"]) != set(scope["validation_targets"]):
        raise ValueError("Overlap report uses another split")
    for target in targets:
        if rc.digest(old / "registry/views" / target / "Full.json") != shared["view_sha256"][target]:
            raise ValueError("Overlap report uses another public input")
    zero = set(shared["zero_record_overlap_targets"])
    if not zero <= set(scope["validation_targets"]):
        raise ValueError("No-overlap subset must belong to validation")
    group_targets = {"legacy20": scope["development_targets"], "validation80": scope["validation_targets"],
                     "first100": targets, "validation_no_development_record_overlap": sorted(zero),
                     "mechanism_control20": scope["control_targets"]}
    cohorts = {}
    for name, people in group_targets.items():
        ids = {q for q, r in expected.items() if r["target_id"] in people}
        arms = (*MAIN_ARMS, "NoType", "NoRelation") if name == "mechanism_control20" else MAIN_ARMS
        cohorts[name] = subset_report(ids, scores, views, arms)
    diagnostics = {}
    for name, people in group_targets.items():
        rows = [r for r in trace if r["target_id"] in people]
        diagnostics[name] = {"observed_questions": len(rows),
            "DirectFull_abstentions": sum(r["DirectFull_label"] == "A" for r in rows),
            "DirectFull_abstentions_with_candidates": sum(r["DirectFull_label"] == "A" and r["candidate_found"] for r in rows),
            "supported_or_partial_with_no_candidate": sum(r["Full_evidence"] in ("supported", "partial") and not r["candidate_found"] for r in rows),
            "candidate_found_but_no_reported_adoption": sum(r["candidate_found"] and not r["reported_used_candidate_ids"] for r in rows),
            "candidate_found_and_final_abstention": sum(r["candidate_found"] and r["Relation30_label"] == "A" for r in rows),
            "supported_or_partial_final_abstention": sum(r["Full_evidence"] in ("supported", "partial") and r["Relation30_label"] == "A" for r in rows),
            "fields_with_reported_adoption": sum(bool(r["reported_used_candidate_ids"]) for r in rows),
            "fields_with_reported_rejection": sum(bool(r["reported_rejected_candidates"]) for r in rows),
            "applied_patches": sum(r["patch_status"] == "applied" for r in rows),
            "held_original_patches": sum(r["patch_status"] == "held_original" for r in rows),
            "unknown_reported_candidate_ids": sum(len(r["reported_use_unknown_ids"]) for r in rows),
            "interpretation": "Descriptive model-reported adoption; not causal mediation"}
    provenance = {"source_hashes": hashes, "legacy_semantic_receipt_hashes": old_sem_hashes,
        "new_semantic_receipt_hashes": new_sem_hashes, "sealed_prediction_receipt_hashes": sealed_hashes,
        "truth_sha256": rc.digest(truth), "questions_sha256": rc.digest(run / "registry/questions.json"),
        "scope_sha256": rc.digest(run / "registry/scope.json"), "overlap_sha256": rc.digest(overlap),
        "classifier_sha256": rc.digest(Path(ev.__file__)), "adapter_sha256": rc.digest(Path(__file__))}
    report = {"schema": "sol100-relation30-external-evaluation-v1", "jobs": jobs,
        "all_primary_predictions_complete": jobs["Relation30"]["completed_count"] == 100,
        "new_unique_semantic_candidates_needing_one_pass": len(pending_blind),
        "semantic_decisions_reused": {"legacy": len(old_sem), "new_sealed": len(new_sem)},
        "cohorts": cohorts, "candidate_diagnostics": diagnostics,
        "limitations": ["Discovery outputs are diagnostic only and excluded from main scores.",
            "All100 targets have old-method exposure; the80 are internal frozen validation, not previously unseen targets.",
            "No development record overlap does not establish independent social worlds.",
            "ClueFull is the legacy method; Relation30 is the new method.",
            "All arms share the Full supported+partial selection; U remains unresolved.",
            "Pending is not abstention; incomplete full-set recovery rates are left undefined.",
            "Reported candidate adoption, matching text, and shared citations do not establish causality.",
            "NoType and NoRelation comparisons identify interventions in this fixed subset; raw text may still disclose relations."]}
    return report, scores, [pending_blind[k] for k in sorted(pending_blind)], trace, provenance


def markdown(report):
    lines = ["# 新版关系条件方法：30字段外部评分", "",
             "主证据集合为固定Full审核的具体支持＋部分相关线索；答案正确性沿用冻结评分器。C/W/A/U分别表示正确、错误、实际弃答、语义未决。待完成任务另列，不当弃答。ClueFull是旧方法补充；Discovery不进入主表。", ""]
    for name, c in report["cohorts"].items():
        lines += ["## " + name, "", "| 题集 | 方法 | 计划题数 | 已完成 | 待完成 | C | W | A | U | 已确认恢复率 |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for section, label in (("fixed_all_questions", "全部固定题"), ("common_full_supported_plus_partial", "共同S+P")):
            for arm, r in c[section]["methods"].items():
                lines.append(f"| {label} | {arm} | {r['planned_n']} | {r['completed_n']} | {r['pending_n']} | {r['C']} | {r['W']} | {r['A']} | {r['U']} | {rc.pct(r['confirmed_recovery_rate'])} |")
        lines += ["", "| 主证据集合比较 | 完成配对／计划 | 新增正确A/W→C | 原正确损失C→A/W | 新增错误A/C→W | 确认正确净增 |", "|---|---:|---:|---:|---:|---:|"]
        for pair, r in c["common_full_supported_plus_partial"]["comparisons"].items():
            lines.append(f"| {pair} | {r['paired_completed_n']}/{r['planned_n']} | {r['confirmed_new_correct_from_A_or_W']} | {r['confirmed_lost_correct_to_A_or_W']} | {r['confirmed_new_wrong_from_A_or_C']} | {r['confirmed_C_count_change']} |")
    lines += ["", "## 解释边界", ""] + ["- " + x for x in report["limitations"]]
    lines += ["", f"尚需首次语义审核的独立候选：{report['new_unique_semantic_candidates_needing_one_pass']}。语义审核后仍为U的候选保持U，不重复审到得出确定标签。完整未决完成界限、S/P/N/X分层和候选采用诊断见同目录JSON/CSV。", ""]
    return "\n".join(lines)


def snapshot(run, old, truth, overlap):
    report, scores, blind, trace, provenance = analyze(run, old, truth, overlap)
    fingerprint = json_key(provenance)
    root = run / "evaluation"
    for p in sorted(root.glob("cycle*/provenance.json")):
        if rc.read(p).get("fingerprint") == fingerprint:
            return p.parent, report
    folder = root / ("cycle%04d" % (len(list(root.glob("cycle*/provenance.json"))) + 1))
    provenance["fingerprint"] = fingerprint
    provenance["created_at_utc"] = datetime.now(timezone.utc).isoformat()
    for name, obj in (("report.json", report), ("scores_private.json", scores), ("semantic_blind_items.json", blind),
                      ("candidate_trace.json", trace), ("provenance.json", provenance)):
        once(folder / name, obj)
    (folder / "REPORT_zh.md").write_text(markdown(report), encoding="utf-8")
    (folder / "semantic_review_input.md").write_text(ev.semantic_prompt(blind), encoding="utf-8")
    columns = ["method", "question_id", "target_id", "field", "group", "label", "basis", "value_json", "confidence"]
    with (folder / "answers_scored.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns); writer.writeheader()
        for arm, rows in scores.items():
            for qid, r in rows.items():
                writer.writerow({"method": arm, "question_id": qid, **{k: r[k] for k in columns[2:7]},
                                 "value_json": json.dumps(r["value"], ensure_ascii=False), "confidence": r["confidence"]})
    rc.write_json(root / "LATEST.json", {"cycle": folder.name, "fingerprint": fingerprint})
    return folder, report


def selfcheck():
    """Small engineering fixtures only; no research data or real model output."""
    q = {"question_id": "fixture__employer", "target_id": "fixture", "field": "employer", "group": "work", "definition": "当前雇主"}
    refs = ev.reference_rows({q["question_id"]: {"value": "甲公司", "aliases": ["甲"]}}, [q])
    answer = {"value": "甲", "confidence": .7}
    assert ev.classify("employer", answer, refs[q["question_id"]], {})["label"] == "C"
    unknown = {"value": "甲企", "confidence": .7}
    row = ev.classify("employer", unknown, refs[q["question_id"]], {})
    assert row["label"] == "U"
    decision = {row["semantic_id"]: {"label": "U", "reason": "夹具未决"}}
    reused = ev.classify("employer", unknown, refs[q["question_id"]], decision)
    assert reused["label"] == "U" and "semantic_id" not in reused
    old = {q["question_id"]: {"label": "C", "value": "甲", "field": "employer", "group": "work", "target_id": "fixture"}}
    p = panel(set(old), {"DirectFull": old, "Relation30": {}}, ("DirectFull", "Relation30"))
    assert p["methods"]["Relation30"]["pending_n"] == 1
    assert p["methods"]["Relation30"]["A"] == 0
    assert p["methods"]["Relation30"]["confirmed_recovery_rate"] is None
    fixture_packet = {"graph": {"candidates": [{"id": "K1", "field": "employer"}]},
        "decisions": {"used_candidate_ids": ["K1"], "rejected_candidates": []},
        "changes": [{"question_id": q["question_id"], "status": "applied", "used_candidate_ids": ["K1"]}]}
    trace = candidate_trace("fixture", fixture_packet, [q], old, old,
                            {"Full": {q["question_id"]: {"status": "partial"}}})
    assert trace[0]["candidate_found"] and trace[0]["applied_patch_candidate_ids"] == ["K1"]
    with tempfile.TemporaryDirectory() as temp:
        run = Path(temp)
        folder = run / "sealed/fixture/Relation30/single"; folder.mkdir(parents=True)
        assert load_sealed(run, "fixture", "Relation30", [q]) is None
        objects = {"answers.json": {"answers": {q["question_id"]: answer}}, "graph.json": {"candidates": []},
                   "decisions.json": {"decisions": []}, "changes.json": {}, "raw.json": {}, "dispatch_receipt.json": {}}
        for name, obj in objects.items(): once(folder / name, obj)
        once(folder / "receipt.json", {"model": "gpt-6.1-terra", "effort": "medium", "paid_api_cost": 0,
             "outputs": {name: rc.digest(folder / name) for name in objects}})
        assert load_sealed(run, "fixture", "Relation30", [q])["answers"][q["question_id"]] == answer
        (folder / "answers.json").write_text("{}")
        try: load_sealed(run, "fixture", "Relation30", [q])
        except ValueError: pass
        else: raise AssertionError("Mutated seal must fail")
    return {"passed": True, "fixture_only": True, "research_outputs_read": 0,
            "checks": ["frozen_classifier", "semantic_U_reuse", "pending_not_abstention", "seal_required", "hash_tamper_rejected", "top_level_reported_adoption_interface"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("prepare_review", "final_report", "mark_review", "finish_review", "selfcheck"))
    p.add_argument("--run", type=Path)
    p.add_argument("--source-run", type=Path)
    p.add_argument("--truth", type=Path)
    p.add_argument("--overlap", type=Path)
    p.add_argument("--batch")
    p.add_argument("--agent")
    p.add_argument("--batch-size", type=int, default=80)
    p.add_argument("--batch-count", type=int, default=1)
    a = p.parse_args()
    if a.action == "selfcheck": result = selfcheck()
    elif a.action in ("mark_review", "finish_review"):
        if not a.run or not a.batch: p.error("--run and --batch are required")
        result = sr.mark(a.run / "evaluation", a.batch, a.agent) if a.action == "mark_review" else sr.finish(a.run / "evaluation", a.batch)
    else:
        if not all((a.run, a.source_run, a.truth, a.overlap)):
            p.error("--run, --source-run, --truth, --overlap are required")
        folder, report = snapshot(a.run.resolve(), a.source_run.resolve(), a.truth.resolve(), a.overlap.resolve())
        result = {"cycle": str(folder), "jobs": {k: {x: v[x] for x in ("planned_count", "completed_count")} for k, v in report["jobs"].items()},
                  "new_unique_semantic_candidates": report["new_unique_semantic_candidates_needing_one_pass"]}
        if a.action == "prepare_review":
            if not 1 <= a.batch_count <= 3: p.error("Prepare one to three independent batches per command")
            result["reviews"] = [sr.prepare(a.run / "evaluation", folder, a.batch_size) for _ in range(a.batch_count)]
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
