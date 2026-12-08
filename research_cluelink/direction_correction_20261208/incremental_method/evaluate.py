#!/usr/bin/env python3
"""Offline evaluator. This module is never imported by the reader runtime.

The strict rule exactly reproduces the frozen V6 scorer: Unicode NFKC and outer
whitespace trim against the frozen canonical value, valid values and aliases.
It does not add semantic aliases. Support mapping retains conditional ambiguity.
"""
from __future__ import annotations

import argparse
import collections
import copy
import hashlib
import json
import unicodedata
from pathlib import Path

from patch_engine import canonical, require, validate_predictions
from diagnostic_runtime import require_sealed


def normalized(value):
    return unicodedata.normalize("NFKC", value).strip()


def value_support(value, truth, support):
    """Frozen-rule mirror of exposure_confirmation16/score.py:value_support."""
    empty = {"mapping_status": "not_an_exact_hit", "value": None, "support_grade": None,
             "source_ids": [], "basis": None, "gap": None, "candidates": [], "conditions": []}
    if value is None:
        return {**empty, "mapping_status": "null"}
    val = normalized(value)
    legal = {normalized(v) for v in [truth["value"], *truth["valid_values"], *truth["aliases"]]}
    if val not in legal:
        return empty
    by_value = {r["value"]: r for r in support["value_support"]}
    exact = [v for v in by_value if normalized(v) == val]
    conditions, candidates = [], []
    if exact:
        candidates = exact
        status = "exact_value" if len(exact) == 1 else "ambiguous_normalized_values"
    else:
        mappings = [r for r in support["alias_support_mapping"] if normalized(r["alias"]) == val]
        for row in mappings:
            candidates.extend(row.get("registered_candidate_values", []))
            if row.get("mapped_value") is not None:
                candidates.append(row["mapped_value"])
            conditions.extend(row.get("conditions", []))
        candidates = sorted(set(candidates)); conditions = list(dict.fromkeys(conditions))
        unresolved = any(row.get("mapped_value") is None or "ambiguous" in row.get("mapping_status", "") for row in mappings)
        conditional = bool(conditions) or any("context_required" in row.get("mapping_status", "") for row in mappings)
        status = ("ambiguous_or_unmapped_alias" if unresolved or len(candidates) != 1 else
                  "conditional_alias_requires_review" if conditional else "one_registered_value_alias")
    candidate_rows = [{"value": v, "support_grade": by_value[v]["support_grade"],
                       "source_ids": copy.deepcopy(by_value[v]["source_ids"]), "basis": by_value[v]["basis"],
                       "gap": by_value[v]["gap"]} for v in candidates]
    result = {**empty, "mapping_status": status, "candidates": candidate_rows, "conditions": conditions}
    if status in {"exact_value", "one_registered_value_alias"}:
        result.update(copy.deepcopy(candidate_rows[0]))
    return result


def score_rows(predictions, truth, support=None):
    rows = {}
    for pred in predictions["predictions"]:
        qid = pred["question_id"]
        answer = truth[qid]
        accepted = {normalized(v) for v in [answer["value"], *answer.get("valid_values", []), *answer.get("aliases", [])]}
        answered = pred["value"] is not None
        correct = answered and normalized(pred["value"]) in accepted
        info = value_support(pred["value"], answer, support[qid]) if support else {"mapping_status": "unreviewed", "support_grade": None}
        rows[qid] = {"state": "C" if correct else "W" if answered else "A", "correct": correct,
                     "answered": answered, "confidence": pred["confidence"], "value": pred["value"],
                     "high_confidence_wrong": answered and not correct and pred["confidence"] >= .8,
                     "value_specific_support": info}
    require(set(rows) == set(truth), "Score rows do not cover the full truth panel")
    return rows


def summary(rows):
    values = list(rows.values())
    counts = collections.Counter(r["state"] for r in values)
    correct = [r for r in values if r["correct"]]
    answered = [r for r in values if r["answered"]]
    return {"questions": len(values), "correct": counts["C"], "answered_wrong": counts["W"], "abstained": counts["A"],
            "accuracy": counts["C"] / len(values) if values else None,
            "coverage": len(answered) / len(values) if values else None,
            "answered_accuracy": counts["C"] / len(answered) if answered else None,
            "high_confidence_wrong": sum(r["high_confidence_wrong"] for r in values),
            "answered_only_brier": sum((r["confidence"] - r["correct"])**2 for r in answered) / len(answered) if answered else None,
            "correct_actual_value_support": dict(collections.Counter(r["value_specific_support"].get("support_grade") or r["value_specific_support"]["mapping_status"] for r in correct))}


def paired(before, after, qids=None):
    qids = list(before) if qids is None else list(qids)
    require(set(qids) <= set(before) and set(qids) <= set(after), "Paired question set differs")
    matrix = {a + "_to_" + b: 0 for a in "CWA" for b in "CWA"}
    for q in qids:
        matrix[before[q]["state"] + "_to_" + after[q]["state"]] += 1
    gain = matrix["W_to_C"] + matrix["A_to_C"]
    damage = matrix["C_to_W"] + matrix["C_to_A"]
    correct_new = [after[q] for q in qids if not before[q]["correct"] and after[q]["correct"]]
    correct_lost = [before[q] for q in qids if before[q]["correct"] and not after[q]["correct"]]
    count_support = lambda rs: dict(collections.Counter(r["value_specific_support"].get("support_grade") or r["value_specific_support"]["mapping_status"] for r in rs))
    result = {"questions": len(qids), "transitions": matrix, "new_correct": gain, "damaged_correct": damage,
              "new_error": matrix["C_to_W"] + matrix["A_to_W"], "net_correct_gain": gain - damage,
              "net_accuracy_change": (gain - damage) / len(qids) if qids else None,
              "new_abstentions": matrix["C_to_A"] + matrix["W_to_A"],
              "filled_abstentions": matrix["A_to_C"] + matrix["A_to_W"],
              "wrong_to_different_wrong": sum(before[q]["state"] == after[q]["state"] == "W" and normalized(before[q]["value"]) != normalized(after[q]["value"]) for q in qids),
              "changed_value": sum(before[q]["value"] != after[q]["value"] for q in qids),
              "changed_confidence": sum(before[q]["confidence"] != after[q]["confidence"] for q in qids),
              "introduced_high_confidence_wrong": sum(after[q]["high_confidence_wrong"] and not before[q]["high_confidence_wrong"] for q in qids),
              "removed_high_confidence_wrong": sum(before[q]["high_confidence_wrong"] and not after[q]["high_confidence_wrong"] for q in qids),
              "new_correct_actual_value_support": count_support(correct_new), "lost_correct_actual_value_support": count_support(correct_lost)}
    require(result["net_correct_gain"] == sum(after[q]["correct"] - before[q]["correct"] for q in qids), "Transition identity failed")
    return result


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def evaluate(args):
    run = Path(args.run).resolve()
    protocol = load(run / "protocol.json")
    require_sealed(run)
    # Check completeness before opening a truth file; no result-dependent stopping.
    completions, ids, outputs = {}, set(), {}
    for arm in protocol["arms"]:
        aid = arm["id"]; directory = run / "readers" / aid
        completion = load(directory / "COMPLETED.json")
        require(completion["agent_id"] not in ids, "Initial identity reused")
        ids.add(completion["agent_id"])
        require(completion["output_file_sha256"] == sha(directory / "output.json"), "Completed raw output changed")
        require(completion["receipt_file_sha256"] == sha(directory / "read_receipt.json"), "Completed receipt changed")
        for derived in completion["derived_files"]:
            require(sha(directory / derived["path"]) == derived["sha256"], "Derived predictions or versions changed")
        completions[aid] = completion
        if arm["kind"] != "preparation":
            outputs[aid] = load(directory / "predictions.json")
    require(len(ids) == protocol["new_reader_identity_cap"], "Registered identity count incomplete")
    public = load(run / "public.json")
    manifest_path = Path(args.frozen_score_manifest).resolve()
    manifest = load(manifest_path)
    batch = next(b for b in manifest["batches"] if b["batch_id"] == protocol["selection"]["selected_batch_id"])
    truth_path = (manifest_path.parent / batch["truth"]).resolve()
    require(batch["truth_sha256"] == sha(truth_path), "Historical frozen truth changed")
    original_public = (manifest_path.parent / batch["public"]).resolve()
    require(load(original_public) == public, "Scoring panel differs from selected frozen batch")
    truth_doc = load(truth_path)
    require(truth_doc["value_specific_support_sha256"] == sha(args.support), "Frozen support artifact changed")
    support = {q["question_id"]: q for q in load(args.support)["questions"]}
    truth = {a["question_id"]: a for a in truth_doc["answers"]}
    questions = {q["id"]: q for q in public["questions"]}
    require(set(questions) == set(truth) and set(questions) <= set(support), "Question/truth/support coverage differs")
    outputs["D0"] = load(run / "D0.json")
    rows = {}
    for arm, output in outputs.items():
        validate_predictions(output, public, limit=10**9)
        rows[arm] = score_rows(output, truth, support)
    pairs = {arm + "_vs_D0": paired(rows["D0"], data) for arm, data in rows.items() if arm != "D0"}
    special = [("direct_repeat_2", "direct_repeat_1"), ("residual_patch", "ordinary_patch"),
               ("residual_patch", "free_patch"), ("legacy_clue_patch", "legacy_clue_full")]
    for after, before in special:
        pairs[after + "_vs_" + before] = paired(rows[before], rows[after])
    private = {"study_id": protocol["study_id"], "questions": questions, "rows": rows, "predictions": outputs,
               "by_target_pairs_vs_D0": {target: {arm: paired(rows["D0"], data, [q for q in questions if questions[q]["target_id"] == target]) for arm, data in rows.items() if arm != "D0"} for target in sorted({q["target_id"] for q in questions.values()})},
               "truth_file_sha256": sha(truth_path), "support_file_sha256": sha(args.support)}
    safe = {"study_id": protocol["study_id"], "stage": "historical_material_reliability_diagnostic_not_independent_confirmation",
            "questions": len(questions), "actors": len(public["actors"]), "environments": 1,
            "arms": {arm: summary(data) for arm, data in rows.items()}, "paired_comparisons": pairs,
            "by_field_pairs_vs_D0": {field: {arm: paired(rows["D0"], data, [q for q in questions if questions[q]["field"] == field]) for arm, data in rows.items() if arm != "D0"} for field in sorted({q["field"] for q in questions.values()})},
            "cost": {"new_initial_reader_identities": len(ids), "paid_api_cost": 0,
                     "provider_tokens": None, "provider_tokens_available": False,
                     "per_arm": {a: {k: v for k, v in c.items() if k in {"kind", "input_canonical_characters", "output_canonical_characters", "continuations", "provider_usage_available", "provider_usage", "paid_api_cost"}} for a, c in completions.items()},
                     "historical_setup": "D0=one historical identity; old clue extraction=one historical identity. Each new ordinary/free/residual revision uses D0 plus two new identities. Legacy full uses old extraction plus one new identity; legacy patch additionally sees D0."},
            "strict_matching": "Unchanged NFKC + trim against frozen canonical/valid_values/aliases; no new semantic aliases.",
            "limitations": ["Only one historical environment, inspected during development; cannot establish independent generalization or expansion gate.",
                            "Direct pairs share draws and targets; no iid item significance claim.",
                            "Literal source membership is not semantic support or proof of model reasoning.",
                            "Matched call/character caps do not establish exact compute equality.",
                            "All prior results, support labels and expansion gates remain unchanged."]}
    save(Path(args.output) / "PRIVATE_RESULTS.json", private)
    save(Path(args.output) / "AGGREGATE_RESULTS.json", safe)
    if args.public_output:
        save(args.public_output, safe)
    print(json.dumps({"status": "scored_complete_fixed_panel", "arms": len(rows), "questions": len(questions), "new_identities": len(ids)}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("run", "frozen-score-manifest", "support", "output"):
        parser.add_argument("--" + k, required=True)
    parser.add_argument("--public-output")
    evaluate(parser.parse_args())


if __name__ == "__main__":
    main()
