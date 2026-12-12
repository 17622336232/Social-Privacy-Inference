#!/usr/bin/env python3
"""External evaluation for sealed Relation30v3 and MatchedGenericV3.

Invoke as a standalone process. It cannot dispatch readers. verify_replay
regenerates all six v2 output files in a temporary directory and compares
their exact bytes. The scoring, pairing, original audit, and semantic rubric
come from the archived evaluator. No inference module imports this file.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import re
import tempfile

import evaluate_relation30_v2 as archived
from evaluate_relation30_v2 import (
    ALL, SP, S, SECTIONS, CONTROL_GROUP, PROFILE, REVIEW, READ, SHA, V1, V2,
    RUNS, REPO, ev, previous, rc, sr, check_keys, require, load_pair, stage_inputs,
    score_final, compare, cohort, selections, job, write_csv,
)

V3, CONTROL = "Relation30v3", "MatchedGenericV3"
OLD_CONTROL = archived.CONTROL
PROTOCOL = "sol500-relation-discovery30-20261212-v3"
DEFAULT_V2 = RUNS / "sol500_relation30_v2_20261212"
PINNED_V2 = "d7c49632401abadf0856c3d56076f54021a74fd4c71fb70e207c15d5c7f4aac4"
ROUTES = ("with_candidate", "related_no_value", "no_related_fact", "answered")
ARTIFACTS = {"report.json", "scores_private.json", "semantic_blind_items.json",
             "candidate_trace.json", "REPORT_zh.md", "answers_scored.csv"}


def serialize(folder, report, scores, blind, trace, renderer):
    for name, obj in (("report.json", report), ("scores_private.json", scores),
                      ("semantic_blind_items.json", blind), ("candidate_trace.json", trace)):
        previous.once(folder / name, obj)
    (folder / "REPORT_zh.md").write_text(renderer(report), encoding="utf-8")
    write_csv(folder / "answers_scored.csv", scores)
    return {name: SHA(folder / name) for name in sorted(ARTIFACTS)}


def verify_replay(v2, old, v1, truth, overlap):
    """Full replay, including v1 ancestry. Never modify previous runs."""
    folder = v2 / "evaluation/cycle0009"
    frozen = READ(folder / "provenance.json")
    expected = {k: v for k, v in frozen.items() if k not in ("created_at_utc", "fingerprint", "outputs")}
    require(previous.json_key(expected) == frozen["fingerprint"] == PINNED_V2, "Changed v2 lineage")
    report, scores, blind, trace, actual = archived.analyze(v2, old, v1, truth, overlap)
    require(actual == expected, "Replayed v2 sources differ from cycle0009")
    require(report["all_predictions_complete"] and not blind and len(trace) == 3600
            and len(actual["sealed_prediction_receipt_hashes"]) == 240, "Incomplete v2 archive")
    require(not report["semantic_decisions_reused"]["current"]["assigned_pending"],
            "Incomplete v2 semantic archive")
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        outputs = serialize(tmp, report, scores, blind, trace, archived.markdown)
        require(outputs == frozen["outputs"], "V2 regenerated output hashes differ")
        for name in ARTIFACTS:
            require((tmp / name).read_bytes() == (folder / name).read_bytes(),
                    f"V2 byte replay mismatch in {name}")
    result = {"cycle": folder.name, "fingerprint": PINNED_V2, "provenance_sha256": SHA(folder / "provenance.json"),
              "outputs": outputs, "historical_receipts": len(actual["sealed_prediction_receipt_hashes"]),
              "historical_semantics": report["semantic_decisions_reused"]}
    return scores, result


def review_identity(batch, identity):
    require(re.fullmatch(r"batch[0-9]{4}", batch) is not None and bool(identity)
            and identity.rsplit("/", 1)[-1] == "v3_s5_sem_" + batch,
            "Record the actual fresh identity v3_s5_sem_batchNNNN")


def validate_batches(root):
    """Bind each v3 batch to its original, final-answer-only snapshot."""
    source_files = {}
    for path in sorted(root.glob("cycle*/semantic_blind_items.json")):
        h = SHA(path)
        if h not in source_files:
            source_files[h] = path
    for p in sr.batches(root):
        folder, registry = p.parent, READ(p)
        source = source_files.get(registry["source_blind_items_sha256"])
        require(source is not None, f"Unknown source snapshot for {folder.name}")
        lineage = READ(source.parent / "provenance.json")
        require(lineage["outputs"][source.name] == SHA(source), "Changed source review snapshot")
        rows = {x["id"]: x for x in READ(source)}
        require(all(x == rows.get(x["id"]) for x in READ(folder / "items.json")),
                "Only the original anonymous final-answer items may enter review")
        dispatch, receipt = folder / "dispatch.json", folder / "receipt.json"
        if dispatch.exists():
            d = READ(dispatch)
            review_identity(folder.name, d["agent_id"])
            check_keys(d, {**REVIEW, "dispatch_namespace": V3, "input_sha256": registry["input_sha256"]}, dispatch)
        if receipt.exists():
            require(dispatch.exists(), "A sealed review must have a v3 dispatch")
            check_keys(READ(receipt), READ(dispatch), receipt)


def semantic_cache(old, v1, v2, run):
    """Apply previous decisions, including U, exactly once. No candidate judging."""
    semantic, counts, hashes = {}, {}, {}
    expected = READ(v2 / "evaluation/cycle0009/provenance.json")["semantic_reviews"]
    validate_batches(run / "evaluation")
    for name, folder in (("legacy", old / "semantic_review"), (V1, v1 / "evaluation/semantic_review"),
                         (V2, v2 / "evaluation/semantic_review"), ("current", run / "evaluation/semantic_review")):
        decisions, assigned, record = archived.review_records(folder, semantic)
        if name != "current":
            require(set(decisions) == assigned, f"Historical review incomplete for {name}")
            require(record == expected["current" if name == V2 else name], "Historical review lineage changed")
        counts[name] = {"sealed_unique": len(decisions), "sealed_U": sum(r["label"] == "U" for r in decisions.values()),
                        "assigned_pending": len(assigned - decisions.keys())}
        semantic.update(decisions)
        hashes[name] = record
    return semantic, counts, hashes


def mark_v3_review(root, batch, agent):
    review_identity(batch, agent)
    folder = root / "semantic_review" / batch
    registry = READ(folder / "registry.json")
    require(SHA(folder / "model_input.md") == registry["input_sha256"], "Changed review input")
    for p in root.glob("semantic_review/batch*/dispatch.json"):
        require(READ(p)["agent_id"] != agent, "Reviewer already dispatched")
    sr.write(folder / "dispatch.json", {**REVIEW, "agent_id": agent, "input_sha256": registry["input_sha256"],
             "dispatched_at": datetime.now(timezone.utc).isoformat(), "dispatch_namespace": V3,
             "identity_evidence": "Operator-recorded fresh dispatch, without provider cryptographic attestation."})
    return {"batch": batch, "agent_id": agent}


def baseline(run, old, v1, truth, overlap, v2):
    """Historical grades are replayed before v3 decisions are loaded."""
    scores, lineage = verify_replay(v2, old, v1, truth, overlap)
    reg = run / "registry"
    scope, manifest = READ(reg / "scope.json"), READ(reg / "manifest.json")
    require(scope["protocol"] == manifest["protocol"] == PROTOCOL, "Wrong v3 registry")
    require(scope == {**READ(v1 / "registry/scope.json"), "protocol": PROTOCOL}, "Changed scope")
    for name, digest in manifest["files"].items():
        path = reg / name
        require(path.resolve().is_relative_to(reg.resolve()) and SHA(path) == digest, f"Changed registry file {name}")
    require(SHA(reg / "questions.json") == SHA(v1 / "registry/questions.json"), "Changed original questions")
    protocol = READ(reg / "protocol.json")
    require(protocol["protocol"] == PROTOCOL and protocol["arms"] == [V3, CONTROL]
            and protocol["stages"] == ["prep", "final"], "Wrong registered arms")
    check_keys(protocol["reader"], PROFILE, reg / "protocol.json")
    _, views, _, _, schema, _ = rc.load_verified(old)
    questions = READ(reg / "questions.json")
    by_target = defaultdict(list)
    for q in questions:
        by_target[q["target_id"]].append(q)
    zero = sorted(READ(overlap)["zero_record_overlap_targets"])
    groups = {"first100": scope["targets"], "legacy20": scope["development_targets"],
              "validation80": scope["validation_targets"], "validation_no_development_record_overlap": zero,
              CONTROL_GROUP: scope["control_targets"]}
    sem, counts, hashes = semantic_cache(old, v1, v2, run)
    expected = lineage["historical_semantics"]
    require(all(counts[name] == expected["current" if name == V2 else name] for name in ("legacy", V1, V2)),
            "Historical semantic cache counts changed")
    prov = {"verified_v2_cycle0009": lineage, "truth_sha256": SHA(truth), "overlap_sha256": SHA(overlap),
            "scope_sha256": SHA(reg / "scope.json"), "questions_sha256": SHA(reg / "questions.json"),
            "registry_manifest_sha256": SHA(reg / "manifest.json"),
            "code_sha256": {Path(p).name: SHA(p) for p in
                            (__file__, archived.__file__, ev.__file__, ev.trial.__file__,
                             previous.__file__, sr.__file__, rc.__file__)},
            "sealed_prediction_receipt_hashes": {}, "semantic_reviews": hashes}
    return scores, views, groups, by_target, ev.reference_rows(READ(truth), questions), schema["fields"], sem, counts, prov


def route_info(prep, flags, questions):
    """Record preparation-time state. A final addition never reclassifies a gap."""
    routed = {}
    ledger = prep["gap_review"]
    expected = {q["field"] for q in questions if flags[q["question_id"]] == "gap"}
    require(set(ledger) == expected, "Preparation routes and public gap flags disagree")
    for q in questions:
        field, qid = q["field"], q["question_id"]
        entry = ledger.get(field)
        kids = {k["id"] for k in prep["candidates"] if k["field"] == field}
        if field not in expected:
            route = "answered"
        elif kids:
            require(isinstance(entry, dict) and set(entry.get("candidate_ids", [])) == kids,
                    "Gap route missing its same-field candidates")
            route = "with_candidate"
        elif entry == "no_related_fact":
            route = entry
        else:
            require(isinstance(entry, dict) and bool(entry.get("fact_ids")) and not entry.get("candidate_ids")
                    and bool(entry.get("reason", "").strip()), "Unrecognized evidence-only route")
            route = "related_no_value"
        routed[qid] = {"prep_gap_route": route,
                       "prep_gap_fact_ids": entry["fact_ids"] if route == "related_no_value" else [],
                       "prep_gap_relation_ids": entry.get("relation_ids", []) if route == "related_no_value" else [],
                       "prep_focus_relation_ids": [r["id"] for r in prep.get("relations", [])
                                                   if field in r.get("target_fields", [])]}
    return routed


def add_route_trace(rows, prep, flags, questions, changes):
    info = route_info(prep, flags, questions)
    patches = {x["question_id"]: x for x in changes}
    for row in rows:
        qid = row["question_id"]
        patch = patches.get(qid, {})
        row.update(info[qid])
        row.update(interval_refinement=patch.get("interval_refinement"),
                   refinement_basis=patch.get("refinement_basis"), hold_reason=patch.get("hold_reason"))


def route_diagnostics(rows, ids, scores):
    raw_gap = {q for q in ids if ev.trial.is_abstention(scores["DirectFull"][q]["value"])}
    observed = [r for r in rows if r["question_id"] in ids]
    result = {}
    for route in ROUTES:
        group = [r for r in observed if r["prep_gap_route"] == route]
        finished = [r for r in group if r["final_label"] is not None]
        labels = Counter(r["final_label"] for r in finished)
        original_a = [r for r in finished if r["DirectFull_label"] == "A"]
        result[route] = {"observed_prep": len(group), "observed_final": len(finished),
                         "pending_final_after_prep": len(group) - len(finished),
                         "final_labels": {k: labels[k] for k in rc.LABELS},
                         "original_A_final_labels": {k: sum(r["final_label"] == k for r in original_a)
                                                     for k in rc.LABELS},
                         "fields_with_final_added_K": sum(any(c["stage"] == "final" for c in r["candidates"])
                                                          for r in finished),
                         "applied_no_same_field_K": sum(r["patch_status"] == "applied" and not r["candidates"]
                                                         for r in finished)}
    gap_done = sum(result[k]["observed_prep"] for k in ROUTES if k != "answered")
    require(gap_done == sum(r["question_id"] in raw_gap for r in observed), "Misaligned preparation gap flags")
    return {"planned_gap_flags": len(raw_gap), "pending_gap_flags": len(raw_gap) - gap_done,
            "pending_preparation_fields": len(ids) - len(observed), "by_prep_route": result}


def control_people(targets, question_map, views, scores):
    result = {}
    for section in SECTIONS:
        people = {}
        for target in targets:
            ids = {q["question_id"] for q in question_map[target]}
            pairs = selections(ids, views)[section]
            people[target] = compare(pairs, scores[CONTROL], scores[V3])
        changes = [p["confirmed_C_count_change"] for p in people.values() if p["complete"] and p["planned_n"]]
        result[section] = {"people": people, "complete_nonempty_people": len(changes),
                           "more_C": sum(v > 0 for v in changes), "equal_C": changes.count(0),
                           "fewer_C": sum(v < 0 for v in changes), "confirmed_C_count_change": sum(changes)}
    return result


def analyze(run, old, v1, truth, overlap, v2=DEFAULT_V2):
    scores, views, groups, by_target, refs, fields, sem, review_counts, provenance = baseline(
        run, old, v1, truth, overlap, v2)
    jobs, pending, traces = {}, {}, {}
    for arm, planned in ((V3, groups["first100"]), (CONTROL, groups[CONTROL_GROUP])):
        preps, finals, traces[arm], scores[arm] = [], [], [], {}
        for target in planned:
            questions = by_target[target]
            if not (run / "sealed" / target / arm / "prep/receipt.json").exists():
                require(not (run / "sealed" / target / arm / "final/receipt.json").exists(),
                        "Orphaned final receipt")
                continue
            packet = load_pair(run, target, arm, questions, stage_inputs(run, v1, target),
                               provenance["sealed_prediction_receipt_hashes"])
            preps.append(target)
            if packet["final"] is not None:
                finals.append(target)
                scores[arm].update(score_final(questions, packet["answers"], refs, fields, sem, pending))
            rows = archived.candidate_trace(arm, packet, questions, scores["DirectFull"], scores[arm],
                                            views, refs, sem)
            folder = run / "sealed" / target / arm
            prep = READ(folder / "prep/graph.json")
            flags = READ(run / "registry/availability" / (target + ".json"))
            if packet["final"] is not None:
                require(READ(folder / "final/graph.json")["gap_review"] == prep["gap_review"],
                        "Merged graph overwrote preparation gap decisions")
            add_route_trace(rows, prep, flags, questions, packet.get("changes", []))
            traces[arm].extend(rows)
        jobs[arm] = {**job(planned, finals), "prep": job(planned, preps), "final": job(planned, finals)}
    sealed_ids = [READ(run / "sealed" / relative / "receipt.json")["agent_id"]
                  for relative in provenance["sealed_prediction_receipt_hashes"]]
    require(len(sealed_ids) == len(set(sealed_ids)), "Reader identity reused across sealed v3 stages")
    cohorts, diagnostic_reports = {}, {}
    for name, targets in groups.items():
        ids = {q["question_id"] for t in targets for q in by_target[t]}
        active = (CONTROL, V3) if name == CONTROL_GROUP else (V3,)
        historical = (*rc.ARMS, V1, OLD_CONTROL, V2) if name == CONTROL_GROUP else (*rc.ARMS, V1, V2)
        cohorts[name] = cohort(ids, scores, views, (*historical, *active))
        diagnostic_reports[name] = {
            arm: {key: {**archived.diagnostics(traces[arm], subset, scores, arm),
                        "gap_routing": route_diagnostics(traces[arm], subset, scores)}
                  for key, subset in selections(ids, views).items()} for arm in active}
    first = cohorts["first100"]
    frozen = READ(v2 / "evaluation/cycle0009/report.json")["cohorts"]
    for name, group in cohorts.items():
        for key in SECTIONS:
            current, prior = group[key], frozen[name][key]
            require(current["question_ids_sha256"] == prior["question_ids_sha256"]
                    and current["planned_n"] == prior["planned_n"], "Changed common question denominator")
            check_keys(current["methods"], prior["methods"], name + "/" + key)
            check_keys(current["comparisons"], prior["comparisons"], name + "/" + key)
    require(len(first[ALL]["methods"]) == len(rc.ARMS) + 3, "Missing method in main cohort")
    control_ids = {q["question_id"] for t in groups[CONTROL_GROUP] for q in by_target[t]}
    history = cohort(control_ids, scores, views, ("DirectFull", "ClueFull", "NoType", "NoRelation", V1))
    report = {"schema": "sol100-relation30-v3-external-evaluation", "jobs": jobs,
              "profile_configuration": {**PROFILE, "context": "fresh", "sealed_stages": len(sealed_ids)},
              "semantic_configuration": REVIEW,
              "all_primary_predictions_complete": not jobs[V3]["pending_count"],
              "all_predictions_complete": not any(j["pending_count"] for j in jobs.values()),
              "new_unique_semantic_candidates_needing_one_pass": len(pending),
              "all_first_pass_reviews_complete": not pending and not review_counts["current"]["assigned_pending"],
              "semantic_decisions_reused": review_counts, "cohorts": cohorts,
              "candidate_diagnostics": diagnostic_reports,
              "historical_control20": history,
              "matched_control20_by_person": control_people(groups[CONTROL_GROUP], by_target, views, scores),
              "limitations": [
                  "开发20、内部验证80及固定机制对照20均已有旧方法暴露。验证64人的记录 ID 与开发集无重叠，仍可能共享社交环境。",
                  "所有方法在相同题目上比较。S、P、N、X 来自固定 Full 独立审核。N 仅指未定位到支持，X 为证据审核未决。",
                  "C、W、A、U 分别为确认正确、错误、实际弃答、语义未决。待完成的阶段单列，完整题集恢复率待封存齐全后给出。",
                  "仅最终答案中首次出现的独立语义项进入匿名复核。既有 U 保留，候选诊断复用已有决定，无额外语义评判。",
                  "原弃答按 DirectFull 的封存评分 A 统计。prep 输入的 gap 来自原始答案是否为空，两者可能因语义判定而不同。",
                  "gap_routing 按准备表的原始缺口标记分组，另交叉列出评分 A 的终答。P 只选择题集，不改变评分。原有 MatchedGeneric 保留于同一固定20人。",
                  "prep 覆盖可计入只有第一阶段封存的题目。与 final 对照时两阶段限于相同的已完成题目。final 栏只计新增候选。",
                  "采用指本字段已应用的修改明确列出同字段候选 ID。未报告采用也可能最终答对。自报 ID、相同表述和共同引文都不足以推断因果。",
                  "旧版 NoType 与 NoRelation 仅列历史附表。机制主对照为固定20人同模型两阶段的 MatchedGenericV3 与 Relation30v3。",
                  "回执反映执行方记录的配置与文件哈希，服务提供方未独立签名。"]}
    return report, scores, [pending[k] for k in sorted(pending)], traces[V3] + traces[CONTROL], provenance


def markdown(report):
    lines = ["# Relation30v3 封存后的独立评分", "",
             "主表固定为 100 人 × 30 题，共同 Full S+P 为主口径。仅 S 为补充结果。"
             "确认恢复率为 C 除以同一题集题数，未决界限为 C/N 至 (C+U)/N。配对变化只计双方都已封存的题目。",
             "", "| 方法 | 计划人数 | prep 完成 | prep 待完成 | final 完成 | final 待完成 |",
             "|---|---:|---:|---:|---:|---:|"]
    for arm, j in report["jobs"].items():
        lines.append(f"| {arm} | {j['planned_count']} | {j['prep']['completed_count']} | "
                     f"{j['prep']['pending_count']} | {j['completed_count']} | {j['pending_count']} |")
    lines += ["", f"尚需首次语义复核的独立最终答案共 {report['new_unique_semantic_candidates_needing_one_pass']} 项。"
              "其中已分派或已建批但未回收的项目仍计入此数。", "", "## 口径与限制", ""]
    lines += ["- " + x for x in report["limitations"]]
    titles = {"first100": "整体100人", "legacy20": "开发20人", "validation80": "内部验证80人",
              "validation_no_development_record_overlap": "与开发记录无重叠的验证64人",
              CONTROL_GROUP: "固定机制对照20人", "history": "历史附表 · 旧版机制对照20人"}
    for name, c in {**report["cohorts"], "history": report["historical_control20"]}.items():
        f = c["availability"]["Full"]
        lines += ["", "## " + titles[name], "", f"Full 审核含 S 具体支持 {f['supported']} 题、"
                  f"P 部分线索 {f['partial']} 题、N 未定位 {f['not_located']} 题、X 未决 {f['audit_uncertain']} 题。",
                  "", "| 题集 | 方法 | 计划 | 完成 | 待完成 | C | W | A | U | 已确认恢复率 | 未决界限 |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for key, title in SECTIONS.items():
            for a, row in c[key]["methods"].items():
                limits = rc.bounds(row) if row["complete"] else "待完成"
                lines.append(f"| {title} | {a} | {row['planned_n']} | {row['completed_n']} | {row['pending_n']} | "
                             f"{row['C']} | {row['W']} | {row['A']} | {row['U']} | "
                             f"{rc.pct(row['confirmed_recovery_rate'])} | {limits} |")
        lines += ["", "| 题集 | 比较方向 | 已配对/计划 | A/W→C | C→A/W | A/C→W | 确认 C 净增 |",
                  "|---|---|---:|---:|---:|---:|---:|"]
        for key, title in SECTIONS.items():
            for pair, row in c[key]["comparisons"].items():
                if not pair.endswith("__" + (V1 if name == "history" else V3)):
                    continue
                if row["paired_completed_n"] == 0:
                    lines.append(f"| {title} | {pair.replace('__', ' → ')} | 0/{row['planned_n']} | — | — | — | — |")
                    continue
                lines.append(f"| {title} | {pair.replace('__', ' → ')} | {row['paired_completed_n']}/{row['planned_n']} | "
                             f"{row['confirmed_new_correct_from_A_or_W']} | {row['confirmed_lost_correct_to_A_or_W']} | "
                             f"{row['confirmed_new_wrong_from_A_or_C']} | {row['confirmed_C_count_change']:+d} |")
        if name == "history":
            continue
        lines += ["", "### DirectFull 原弃答题的候选覆盖与采用", "",
                  "覆盖按题去重。全部 prep 行使用所有已封存 prep，其余行仅计 final 已封存的题目。"
                  "无同字段候选的题仍可直接补答。未报采用栏统计有确认正确候选、但修改未明确采用该候选的题目。",
                  "", "| 题集 | 方法 | 阶段 | 原弃答题 | 候选个数 | 覆盖题 | 本行无候选 | 有正确候选 | 采用正确候选 | 未报采用 |",
                  "|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for a, sections in report["candidate_diagnostics"][name].items():
            for key in (ALL, SP):
                section = sections[key]
                paired = section["paired_final"]["DirectFull_abstentions"]
                for stage, r in (("全部 prep", section["all_sealed_preparations"]["DirectFull_abstentions"]),
                                 ("配对 prep", paired["prep"]), ("final 新增", paired["final"]), ("合并", paired["merged"])):
                    lines.append(f"| {SECTIONS[key]} | {a} | {stage} | {r['observed_fields']} | {r['candidate_count']} | "
                                 f"{r['fields_with_candidate']} | {r['fields_without_candidate']} | "
                                 f"{r['fields_with_confirmed_correct_candidate']} | "
                                 f"{r.get('fields_with_correct_candidate_in_applied_patch', '—')} | "
                                 f"{r.get('fields_with_correct_candidate_but_no_reported_application', '—')} |")
        lines += ["", "### 原始缺口与外部弃答的交叉统计", "",
                  "按准备阶段的标记与处置分栏。终答 C/W/A/U 仅统计原评分为 A 且已有终答回执的题。", "",
                  "| 题集 | 方法 | 准备处置 | 已准备 | 已终答 | 其中原 A 的终答 C/W/A/U |",
                  "|---|---|---|---:|---:|---:|"]
        names = dict(zip(ROUTES, ("提出候选", "有相关事实但无值", "未找到相关事实", "原始已有值")))
        for arm, sections in report["candidate_diagnostics"][name].items():
            for key in (ALL, SP):
                for route in ROUTES:
                    r = sections[key]["gap_routing"]["by_prep_route"][route]
                    scores = "/".join(str(r["original_A_final_labels"][k]) for k in rc.LABELS)
                    lines.append(f"| {SECTIONS[key]} | {arm} | {names[route]} | {r['observed_prep']} | "
                                 f"{r['observed_final']} | {scores} |")
    lines += ["", "完整 S/P/N/X 分层、所有配对转移、逐人机制比较及候选诊断见 report.json。", ""]
    return "\n".join(lines)


def snapshot(run, old, v1, truth, overlap, v2=DEFAULT_V2):
    report, scores, blind, trace, provenance = analyze(run, old, v1, truth, overlap, v2)
    fingerprint = previous.json_key(provenance)
    root = run / "evaluation"
    root.mkdir(parents=True, exist_ok=True)
    cycles = sorted(root.glob("cycle*/provenance.json"))
    for p in cycles:
        existing = READ(p)
        if existing["fingerprint"] == fingerprint:
            require({k: v for k, v in existing.items() if k not in ("fingerprint", "created_at_utc", "outputs")}
                    == provenance, "Changed snapshot provenance")
            require(set(existing["outputs"]) == ARTIFACTS, "Incomplete snapshot")
            for name, h in existing["outputs"].items():
                require(SHA(p.parent / name) == h, f"Changed evaluation artifact {name}")
            folder = p.parent
            break
    else:
        folder = root / ("cycle%04d" % (1 + max((int(p.parent.name[5:]) for p in cycles), default=0)))
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            out = Path(tmp)
            outputs = serialize(out, report, scores, blind, trace, markdown)
            previous.once(out / "provenance.json", {**provenance, "fingerprint": fingerprint,
                          "created_at_utc": datetime.now(timezone.utc).isoformat(), "outputs": outputs})
            out.rename(folder)
    latest = root / "LATEST.json"
    state = {"cycle": folder.name, "fingerprint": fingerprint}
    if not latest.exists() or READ(latest) != state:
        tmp = root / ".LATEST.tmp"
        rc.write_json(tmp, state)
        tmp.replace(latest)
    return folder, report


def selfcheck():
    """Only small synthetic fixtures, independent of historical subjects."""
    result = archived.selfcheck()
    fields = ["a", "b", "c", "d"]
    questions = [{"field": f, "question_id": "sample__" + f} for f in fields]
    flags = {"sample__" + f: "answered" if f == "d" else "gap" for f in fields}
    prep = {"gap_review": {"a": {"candidate_ids": ["K1"]},
                           "b": {"fact_ids": ["F1"], "reason": "fixture"}, "c": "no_related_fact"},
            "candidates": [{"id": "K1", "field": "a"}]}
    before = {"DirectFull": {qid: {"value": None if flags[qid] == "gap" else "不适用", "label": "A"}
                              for qid in flags}}
    rows = [{"question_id": qid, "DirectFull_label": "A", "final_label": None,
             "candidates": [], "patch_status": "pending"} for qid in flags]
    add_route_trace(rows, prep, flags, questions, [])
    assert [r["prep_gap_route"] for r in rows] == list(ROUTES)
    table = route_diagnostics(rows, set(flags), before)
    assert table["planned_gap_flags"] == 3 and not table["pending_gap_flags"]
    assert all(group["pending_final_after_prep"] == 1 for group in table["by_prep_route"].values())
    rows[1].update(candidates=[{"stage": "final"}], final_label="C", patch_status="applied")
    rows[2].update(final_label="W", patch_status="applied")
    rows[3].update(final_label="A", patch_status="no_patch")
    table = route_diagnostics(rows, set(flags), before)["by_prep_route"]
    assert table["related_no_value"]["fields_with_final_added_K"] == 1
    assert table["no_related_fact"]["applied_no_same_field_K"] == 1
    assert table["answered"]["original_A_final_labels"]["A"] == 1

    def rejects(fn, *args):
        try:
            fn(*args)
        except ValueError:
            return
        raise AssertionError("Invalid fixture accepted: " + fn.__name__)

    rejects(route_info, {**prep, "gap_review": {}}, flags, questions)
    rejects(review_identity, "batch0001", "v2_s5_sem_batch0001")
    rejects(review_identity, "batch0001", "v3_s5_sem_batch0002")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        folder = root / "cycle0001"
        question = {"question_id": "sample__employer", "target_id": "sample", "field": "employer",
                    "group": "work", "definition": "fixture"}
        ref = ev.reference_rows({"sample__employer": {"value": "first"}}, [question])["sample__employer"]
        item = previous.blind_item(question, {"value": "second"}, ref, {"employer": {}})
        src = folder / "semantic_blind_items.json"
        previous.once(src, [item])
        previous.once(folder / "provenance.json", {"outputs": {src.name: SHA(src)}})
        batch = sr.prepare(root, folder, 1)["batch"]
        validate_batches(root)
        mark_v3_review(root, batch, "/fixture/v3_s5_sem_" + batch)
        validate_batches(root)
        previous.once(root / "semantic_review" / batch / "raw.json",
                      {"decisions": [{"id": item["id"], "label": "U", "reason": "fixture"}]})
        sr.finish(root, batch)
        validate_batches(root)
        decisions, assigned, _ = archived.review_records(root / "semantic_review")
        assert set(decisions) == assigned == {item["id"]} and decisions[item["id"]]["label"] == "U"
        assert sr.prepare(root, folder, 1) == {"remaining_unassigned": 0}
        rejects(archived.review_records, root / "semantic_review", decisions)
    result["checks"] += ["three_gap_routes", "flag_vs_semantic_A", "final_addition_keeps_prep_route",
                         "direct_patch_without_K", "missing_gap", "review_namespace", "one_pass_batch",
                         "cache_collision_rejected"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare_review", "final_report", "mark_review",
                                           "finish_review", "selfcheck", "verify_replay"))
    parser.add_argument("--run", type=Path, default=RUNS / "sol500_relation30_v3_20261212")
    parser.add_argument("--source-run", type=Path, default=RUNS / "sol500_eval_20261211")
    parser.add_argument("--v1-run", "--previous-run", type=Path, default=RUNS / "sol500_relation30_20261211")
    parser.add_argument("--v2-run", type=Path, default=DEFAULT_V2)
    parser.add_argument("--truth", type=Path, default=RUNS / "sol500_evaluation_only/truth.json")
    parser.add_argument("--overlap", type=Path, default=REPO.parent / "new_work/overlap/overlap_dev20_validation80.json")
    parser.add_argument("--batch")
    parser.add_argument("--agent")
    parser.add_argument("--batch-size", type=int, default=80)
    parser.add_argument("--batch-count", type=int, default=1)
    args = parser.parse_args()
    if args.action == "selfcheck":
        print(json.dumps(selfcheck()))
        return
    old, v1, v2 = args.source_run.resolve(), args.v1_run.resolve(), args.v2_run.resolve()
    truth, overlap = args.truth.resolve(), args.overlap.resolve()
    if args.action == "verify_replay":
        _, lineage = verify_replay(v2, old, v1, truth, overlap)
        print(json.dumps({"passed": True, "byte_equal_artifacts": len(lineage["outputs"]), **lineage}))
        return
    run = args.run.resolve()
    if (READ(run / "registry/scope.json")["protocol"] != PROTOCOL
            or any(run.is_relative_to(p) or p.is_relative_to(run) for p in (old, v1, v2))):
        parser.error("Use the distinct initialized v3 output directory")
    root = run / "evaluation"
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".evaluation.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.action in ("mark_review", "finish_review"):
            if not args.batch or not re.fullmatch(r"batch[0-9]{4}", args.batch):
                parser.error("Provide --batch batchNNNN")
            semantic_cache(old, v1, v2, run)
            if args.action == "mark_review":
                result = mark_v3_review(root, args.batch, args.agent)
            else:
                result = sr.finish(root, args.batch)
            validate_batches(root)
        else:
            if args.action == "prepare_review" and not (1 <= args.batch_count <= 3 and 1 <= args.batch_size <= 100):
                parser.error("Prepare one to three independent batches of at most 100 items each")
            folder, report = snapshot(run, old, v1, truth, overlap, v2)
            result = {"cycle": str(folder), "jobs": {a: {stage: {k: j[stage][k] for k in
                      ("planned_count", "completed_count", "pending_count")} for stage in ("prep", "final")}
                      for a, j in report["jobs"].items()},
                      "new_unique_semantic_candidates": report["new_unique_semantic_candidates_needing_one_pass"]}
            if args.action == "prepare_review":
                result["reviews"] = []
                for _ in range(args.batch_count):
                    item = sr.prepare(root, folder, args.batch_size)
                    if "batch" in item:
                        item.update(task_name="v3_s5_sem_" + item["batch"], fresh_context=True, paid_api_cost=0)
                    result["reviews"].append(item)
                validate_batches(root)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
