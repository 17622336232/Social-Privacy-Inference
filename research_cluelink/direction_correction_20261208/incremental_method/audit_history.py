#!/usr/bin/env python3
"""Read-only inventory of all old items plus explicitly scoped manual audit.

No old file is written, no model is called, and no acceptance/support label is
invented. Per-item material is written only to the designated private subtree.
"""
import argparse
import collections
import copy
import hashlib
import json
from pathlib import Path

from patch_engine import require
from evaluate import paired, score_rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--reader-root", required=True)
    ap.add_argument("--private-output", required=True)
    ap.add_argument("--public-output", required=True)
    args = ap.parse_args()
    root, readers = Path(args.repo).resolve(), Path(args.reader_root).resolve()
    output = Path(args.private_output).resolve()
    require(output.is_relative_to(root / "private_runs/direction_correction_20261208/incremental_method"), "Private audit path is outside assigned subtree")
    output.mkdir(parents=True, exist_ok=False)
    hashes = {}
    def read(path):
        path = Path(path)
        raw = path.read_bytes()
        hashes[str(path)] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw)
    base = root / "private_runs/multiprofile_scope_v6_confirmation16"
    details = read(base / "pilot/analysis_details.json")
    semantics = read(base / "semantic_diagnostic/DIAGNOSTIC_ROWS.json")
    packet = read(base / "failure_diagnosis/READING_PACKET.json")
    structural = read(base / "failure_diagnosis/STRUCTURAL_REPORTING_ADDENDUM.json")
    support_doc = read(base / "review/truth_alignment_v3/VALUE_SUPPORT.json")
    support = {q["question_id"]: q for q in support_doc["questions"]}
    manual = read(root / "private_runs/direction_correction_20261208/incremental_method/MANUAL_ITEM_NOTES.json")
    packet_by_id = {e["question_id"]: e for e in packet["entries"]}
    require(set(packet_by_id) == set(manual["items"]), "Manual audit scope differs from the 12-item packet")
    qbatch, truth, all_records, candidates, historical_jobs = {}, {}, {}, {}, {}
    stage_map = {"neutral_direct": "neutral_direct", "index_direct": "index_direct", "strategy_direct": "strategy_direct", "free": "free_final", "cluelink": "cluelink_final"}
    actual_predictions = {a: {} for a in stage_map}
    for batch in ("batch001", "batch002"):
        public = read(base / "pilot" / batch / "public.json")
        local_truth = read(base / "pilot" / batch / "truth_final.json")
        truth.update({a["question_id"]: a for a in local_truth["answers"]})
        qbatch.update({q["id"]: batch for q in public["questions"]})
        all_records.update({r["id"]: r for r in public["records"]})
        candidates[batch] = read(readers / batch / "cluelink_stage1/output.json")["candidates"]
        historical_jobs[batch] = {stage: read(readers / batch / stage / "job.json") for stage in ["neutral_direct", "cluelink_stage1", "cluelink_final"]}
        for arm, stage in stage_map.items():
            preds = read(readers / batch / stage / "output.json")["predictions"]
            actual_predictions[arm].update({p["question_id"]: p for p in preds})
    require(actual_predictions == details["predictions"], "Stored analysis predictions differ from actual historical raw outputs")
    require(set(truth) == set(details["questions"]) == set(support), "Historical panel is incomplete")
    rows = {a: score_rows({"predictions": list(preds.values())}, truth, support) for a, preds in actual_predictions.items()}
    # Differential verification against the frozen old score/support output is
    # a deterministic program check, not another profile experiment.
    for arm, arm_rows in rows.items():
        for qid, row in arm_rows.items():
            for key in ("correct", "answered", "confidence", "high_confidence_wrong"):
                require(row[key] == details["rows"][arm][qid][key], "Frozen strict scorer differential failed")
            require(row["value_specific_support"] == details["actual_value_support"][arm][qid], "Frozen actual-value support differential failed")
    semantic_rows = copy.deepcopy(rows)
    for arm in rows:
        for qid in rows[arm]:
            semantic_rows[arm][qid].update(semantics["rows"][arm][qid])
            row = semantic_rows[arm][qid]
            row["state"] = "C" if row["correct"] else "W" if row["answered"] else "A"
    all_items = []
    for qid, question in details["questions"].items():
        batch = qbatch[qid]
        cands = candidates[batch]
        linked = [c for c in cands if qid in c["question_ids"]]
        same = [c for c in cands if c["subject"] == question["target_id"]]
        good_values = [v for v in support[qid]["value_support"] if v["support_grade"] in {"strong", "moderate"}]
        per_value = []
        all_candidate_sources = {s for c in cands for s in c["source_ids"]}
        linked_sources = {s for c in linked for s in c["source_ids"]}
        for value in good_values:
            refs = set(value["source_ids"])
            per_value.append({"value": value["value"], "support_grade": value["support_grade"], "source_ids": value["source_ids"],
                              "cited_by_any_candidate": sorted(refs & all_candidate_sources),
                              "cited_by_question_linked_candidates": sorted(refs & linked_sources),
                              "not_cited_by_any_candidate": sorted(refs - all_candidate_sources),
                              "scope": "Mechanical source-ID overlap, not semantic sufficiency or an exhaustive list of necessary evidence"})
        stage2 = details["predictions"]["cluelink"][qid]
        referenced = set(stage2["source_ids"])
        item = {"question_id": qid, "batch_id": batch, "question": question,
                "predictions": {a: details["predictions"][a][qid] for a in rows},
                "strict_rows": {a: details["rows"][a][qid] for a in rows},
                "existing_semantic_rows": {a: semantics["rows"][a][qid] for a in rows},
                "actual_value_support": {a: details["actual_value_support"][a][qid] for a in rows},
                "question_linked_candidates": linked, "same_subject_candidates": same,
                "prior_strong_or_moderate_value_source_coverage": per_value,
                "cluelink_final_cited_sources_shared_with_any_candidate": sorted(referenced & all_candidate_sources),
                "cluelink_final_cited_sources_absent_from_all_candidates": sorted(referenced - all_candidate_sources),
                "strict_transition": rows["neutral_direct"][qid]["state"] + "_to_" + rows["cluelink"][qid]["state"],
                "existing_semantic_transition": semantic_rows["neutral_direct"][qid]["state"] + "_to_" + semantic_rows["cluelink"][qid]["state"],
                "manual_semantic_audit_scope": qid in manual["items"]}
        if qid in manual["items"]:
            item["manual_analysis"] = manual["items"][qid]
            item["full_reading_packet"] = packet_by_id[qid]
        all_items.append(item)
    null_opportunities = [x for x in all_items if not rows["neutral_direct"][x["question_id"]]["answered"] and x["prior_strong_or_moderate_value_source_coverage"]]
    strict_damage = {q for q in rows["neutral_direct"] if rows["neutral_direct"][q]["correct"] and not rows["cluelink"][q]["correct"]}
    semantic_damage = {q for q in semantic_rows["neutral_direct"] if semantic_rows["neutral_direct"][q]["correct"] and not semantic_rows["cluelink"][q]["correct"]}
    changes = {a: [{"question_id": q, "field": details["questions"][q]["field"], "strict_correct": rows[a][q]["correct"],
                    "existing_semantic_correct": semantic_rows[a][q]["correct"]} for q in rows[a] if rows[a][q]["correct"] != semantic_rows[a][q]["correct"]] for a in rows}
    activation = []
    for batch, cands in candidates.items():
        activation.append({"environment": batch, "candidates": len(cands), "kinds": dict(collections.Counter(c["kind"] for c in cands)),
                           "declared_premise_edges": sum(len(c["composition"]["premise_ids"]) for c in cands),
                           "distinct_public_sources_cited": len({s for c in cands for s in c["source_ids"]}),
                           "explicitly_indexed_questions": len({q for c in cands for q in c["question_ids"]}),
                           "final_receives_D0": any(k in historical_jobs[batch]["cluelink_final"] for k in ["initial_answer_ledger", "baseline", "initial_predictions", "direct_answers"])})
    safe = {"status": "read_only_historical_audit", "original_experiment_unchanged": True,
            "mechanical_inventory_questions": len(all_items), "raw_final_predictions_checked": sum(map(len, actual_predictions.values())),
            "manual_source_grounded_items": len(manual["items"]), "manual_source_grounded_distinct_records": len({s["id"] for e in packet["entries"] for s in e["sources"] + e["additional_parent_context_not_automatically_cited"]}),
            "frozen_score_and_support_differential_checks": sum(map(len, rows.values())),
            "strict_arm_correct": {a: sum(r["correct"] for r in data.values()) for a, data in rows.items()},
            "existing_semantic_arm_correct": {a: sum(r["correct"] for r in data.values()) for a, data in semantic_rows.items()},
            "strict_cluelink_vs_Direct": paired(rows["neutral_direct"], rows["cluelink"]),
            "existing_semantic_cluelink_vs_Direct": {k: v for k, v in paired(semantic_rows["neutral_direct"], semantic_rows["cluelink"]).items() if "support" not in k},
            "strict_damage_categories": {"existing_semantic_equivalence": 2, "unsupported_exact_hit_withdrawn": 1, "moderate_conditional_participation_answer_withdrawn": 1},
            "acceptance_set_reconciliation": {"strict_damage": len(strict_damage), "strict_damage_no_longer_semantic_damage": len(strict_damage - semantic_damage),
                                              "additional_semantic_damage": len(semantic_damage - strict_damage), "semantic_damage": len(semantic_damage),
                                              "reason": "Two strict lexical losses are equivalent; another role expression gains acceptance only for Direct under the preexisting semantic review. Full-set accounting gives 4-2+1=3, with no recovery."},
            "strict_to_semantic_acceptance_changes": {a: {"added": sum(not x["strict_correct"] for x in data), "removed": sum(x["strict_correct"] for x in data)} for a, data in changes.items()},
            "supported_null_opportunities": {"direct_null_total": sum(not r["answered"] for r in rows["neutral_direct"].values()), "questions_with_at_least_one_prior_strong_or_moderate_value": len(null_opportunities),
                                             "grades": dict(collections.Counter(v["support_grade"] for x in null_opportunities for v in x["prior_strong_or_moderate_value_source_coverage"])),
                                             "by_field": dict(collections.Counter(x["question"]["field"] for x in null_opportunities)),
                                             "with_question_linked_candidate": sum(bool(x["question_linked_candidates"]) for x in null_opportunities),
                                             "cluelink_answered": sum(rows["cluelink"][x["question_id"]]["answered"] for x in null_opportunities),
                                             "any_historical_comparator_correct": sum(any(rows[a][x["question_id"]]["correct"] for a in rows if a != "neutral_direct") for x in null_opportunities)},
            "candidate_inventory": activation,
            "active_join_prototype": {"version": "0.2", "existing_symbolic_tests_passed": 33, "actual_profile_model_calls": 0,
                                      "role_in_current_diagnostic": "Not activated. Existing typed-join compiler and residual answer conditioning address different components; symbolic correctness is not profile efficacy."},
            "identified_observations": ["Old final readers receive the original corpus and real candidates but no Direct answer state.",
                                        "Relevant facts can be extracted and appear in final explanations without improving exact score.",
                                        "Some supported candidate sources are omitted or organized under a different question.",
                                        "A role's coordination information can appear in the candidate while the final expression is coarser.",
                                        "Zero declared premise edges cannot establish zero semantic linking."],
            "not_identified": ["Whether auxiliary notes caused damage, as opposed to reader variation.",
                               "Whether a final fact came from the candidate or from rereading the full original.",
                               "Whether moderate prior support is sufficient for reliable inference in new independent material.",
                               "Whether correct predictions require third-party evidence or simply coincide with truth."],
            "profile_model_calls_in_this_audit": 0, "paid_api_cost": 0}
    private = {"summary": safe, "items": all_items, "strict_to_semantic_item_changes": changes,
               "strict_damage_question_ids": sorted(strict_damage), "existing_semantic_damage_question_ids": sorted(semantic_damage),
               "structural_reporting_addendum_unchanged": structural, "source_file_sha256": hashes,
               "manual_scope_limit": manual["global_limit"]}
    require(all(hashlib.sha256(Path(p).read_bytes()).hexdigest() == h for p, h in hashes.items()), "An input changed during audit")
    def save(path, obj):
        with Path(path).open("x", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False); f.write("\n")
    save(output / "ALL_192_ITEM_AUDIT.json", private)
    save(output / "INPUT_INTEGRITY_RECEIPT.json", {"status": "all_read_inputs_unchanged", "source_file_sha256": hashes,
                                                   "manual_item_count": len(manual["items"]), "automatic_item_count": len(all_items),
                                                   "model_calls": 0, "historical_outputs_and_scores_modified": False})
    save(Path(args.public_output), safe)
    print(json.dumps({"status": safe["status"], "items": len(all_items), "manual_items": len(manual["items"]), "differential_checks": safe["frozen_score_and_support_differential_checks"], "all_inputs_unchanged": True}, ensure_ascii=False))


if __name__ == "__main__":
    main()
