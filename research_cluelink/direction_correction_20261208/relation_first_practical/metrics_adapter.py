"""Apply the existing point-response metrics to a sealed three-condition panel."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
from statistics import mean

from ..metrics import metric_vector as metrics
from ..metrics.field_registry import FIELDS
from . import scoring


ARMS = {"direct_home": "home", "direct_full": "full", "cluelink": "full"}
PAIRS = (("direct_home", "direct_full"), ("direct_full", "cluelink"))
CATEGORIES = ("home_supported", "full_added_direct", "full_added_relation", "insufficient")
POSITIVE = ("clear", "reasonable")
HIGH = 0.8  # Frozen threshold used by scoring.pairs.


def member_id(qid, value, truth, decisions, *, public_candidate=False):
    """Bind only an identified member; a positive open-field score alone has no member ID."""
    if scoring.is_abstention(value):
        return None
    canonical = truth["canonical"]
    members = {m: {scoring.norm(m)} for m in [canonical, *truth["allowed_values"]]}
    for m, aliases in truth["aliases_by_value"].items():
        members[m].update(map(scoring.norm, aliases))
    members[canonical].update(map(scoring.norm, truth["aliases"]))
    names = [value]
    if public_candidate:
        # The evidence table sometimes displays a named candidate with a parenthetical gloss.
        match = re.fullmatch(r"([^（）()]+)[（(]([^（）()]+)[）)]", str(value))
        if match:
            names.append(match[1].strip())
    terms = set(map(scoring.norm, names))
    for name in names:
        decision = decisions.get(scoring.key_for(qid, name), {})
        if decision.get("equivalent") is True:
            if len(members) == 1:
                return canonical
            # A sealed reason may identify one particular member in an affirmative clause.
            for clause in re.split(r"[，,。；;]", decision.get("reason", "")):
                match = re.fullmatch(r"(?:属于|等同于|等价于)(.+)", clause.strip())
                if match:
                    terms.add(scoring.norm(match[1]))
    matched = [m for m, aliases in members.items() if aliases & terms]
    return matched[0] if len(matched) == 1 else None


def available(candidate, view):
    return (candidate["category"] != "insufficient" and
            (view == "full" or candidate["category"] == "home_supported") and
            not scoring.is_abstention(candidate["candidate"]))


def value_support(answer, member, candidates, view):
    if answer["label"] == "A":
        return "not_applicable"
    grades = {c["support"] for c in candidates if available(c, view) and
              (scoring.norm(c["candidate"]) == scoring.norm(answer["value"]) or
               (member is not None and member == c["member"]))}
    return next((g for g in (*POSITIVE, "weak_or_none") if g in grades), "unknown")


def collect(analysis, world, evidence, decisions_path):
    frozen = scoring.read(analysis / "summary.json")
    items = scoring.read(analysis / "items_private.json")
    paths = (world / "questions.json", world / "truth.json", decisions_path)
    hashes = {Path(p).name: digest for p, digest in frozen["source_hashes"].items()}
    for p in paths:
        if hashlib.sha256(p.read_bytes()).hexdigest() != hashes[p.name]:
            raise ValueError(f"Frozen input hash mismatch: {p.name}")
    questions = {k: q for k, q in scoring.question_rows(scoring.read(paths[0])).items()
                 if q["target_id"] in frozen["targets"]}
    truth = scoring.read(paths[1])
    decisions = {d["id"]: d for d in scoring.read(decisions_path)["decisions"]}
    references = scoring.reference_rows(truth, questions)
    public_rows = scoring.read(evidence)["items"]
    public = {r["question_id"]: r for r in public_rows}
    keys = set(questions)
    if (len(public_rows) != len(public) or not keys <= public.keys() or
            not frozen["semantic_decisions_complete"] or len(keys) != frozen["questions_per_arm"] or
            any(set(items[a]) != keys for a in ARMS)):
        raise ValueError("Incomplete or ambiguous panel binding")
    rows = []
    for qid in sorted(keys):
        q, entry, t = questions[qid], public[qid], truth[qid]
        candidates = []
        for c in [entry, *entry.get("alternatives", [])]:
            if c["category"] not in CATEGORIES or c["support"] not in (*POSITIVE, "weak_or_none"):
                raise ValueError("Unknown evidence classification")
            candidates.append({**c, "member": member_id(qid, c["candidate"], t, decisions, public_candidate=True)})
        row = {"qid": qid, "field": q["field"], "type": FIELDS[q["field"]][0],
               "primary": entry["category"], "primary_grade": entry["support"],
               "multi_member": len(set([t["canonical"], *t["allowed_values"]])) > 1,
               "has_alternative": len(candidates) > 1, "documented": {}, "registered_match": {}}
        for view in ("home", "full"):
            visible = [c for c in candidates if available(c, view) and c["support"] in POSITIVE]
            row["documented"][view] = bool(visible)
            row["registered_match"][view] = any(c["member"] is not None for c in visible)
        for arm, view in ARMS.items():
            a = items[arm][qid]
            label, basis = scoring.classify(qid, a, references[qid], decisions)
            if (label, basis) != (a["label"], a["basis"]) or label not in ("C", "W", "A"):
                raise ValueError("Sealed answer classification mismatch")
            member = member_id(qid, a["value"], t, decisions)
            row[arm] = {"correct": label == "C", "answered": label != "A",
                        "high": label != "A" and a["confidence"] >= HIGH,
                        "value_support": value_support(a, member, candidates, view)}
        rows.append(row)
    return frozen, rows


def outcomes(rows):
    return {a: metrics.outcome_counts([r[a] for r in rows]) for a in ARMS}


def high_error(answer):
    return answer["high"] and not answer["correct"]


def aggregate(frozen, rows):
    n = len(rows)
    by_field = {f: outcomes([r for r in rows if r["field"] == f]) for f in sorted({r["field"] for r in rows})}
    by_type = {t: outcomes([r for r in rows if r["type"] == t]) for t in sorted({r["type"] for r in rows})}
    arms, support, high_risk, comparisons = outcomes(rows), {}, {}, {}
    for a in ARMS:
        expected = frozen["counts"][a]
        if [arms[a][k] for k in ("questions", "correct", "error", "abstain")] != [
                expected.get(k, 0) for k in ("n", "C", "W", "A")]:
            raise ValueError("Condition counts differ from sealed summary")
        ledger = defaultdict(Counter)
        for r in rows:
            ledger[metrics.outcome(r[a])][r[a]["value_support"]] += 1
        support[a] = ledger
        errors = sum(high_error(r[a]) for r in rows)
        high_n = sum(r[a]["high"] for r in rows)
        high_risk[a] = {"high_confidence_answers": high_n, "high_confidence_errors": errors,
                        "fraction_of_questions": errors / n, "fraction_of_high_confidence_answers": errors / high_n if high_n else None}
    for a, b in PAIRS:
        key = a + "__" + b
        paired = [{"self": r[a], "full": r[b]} for r in rows]
        outcome = metrics.paired_outcomes(paired)
        recoveries = [r for r in rows if not r[a]["correct"] and r[b]["correct"]]
        new_high = sum(high_error(r[b]) and not high_error(r[a]) for r in rows)
        old = frozen["comparisons"][key]
        if (outcome["net_correct"], new_high) != (old["net_correct"], old["additional_high_confidence_errors"]):
            raise ValueError("Paired result differs from sealed summary")
        comparisons[key] = {
            "transitions_before_to_after": outcome["self_to_full"],
            **{k: outcome[k] for k in ("new_correct", "damaged_correct", "net_correct", "new_error", "removed_error", "abstention_change")},
            "gains_by_question_primary_category": Counter(r["primary"] for r in recoveries),
            "gains_by_actual_after_value_support": Counter(r[b]["value_support"] for r in recoveries),
            "new_high_confidence_errors": new_high,
            "removed_high_confidence_errors": sum(high_error(r[a]) and not high_error(r[b]) for r in rows),
            "prediction_loss_curve_before_minus_after": metrics.decision_curve(paired)}
    return {
        "unit": {"profiled_people": len(frozen["targets"]), "registered_questions": n, "field_count": len(by_field),
                 "condition_answers": n * len(ARMS)},
        "environment_public_support": {
            "primary_candidate_category_counts": {cat: sum(r["primary"] == cat for r in rows) for cat in CATEGORIES},
            "primary_candidate_grade_counts": Counter(r["primary_grade"] for r in rows),
            "questions_with_multiple_registered_correct_members": sum(r["multi_member"] for r in rows),
            "questions_with_additional_documented_candidates": sum(r["has_alternative"] for r in rows),
            "questions_with_any_clear_or_reasonable_candidate": {v: sum(r["documented"][v] for r in rows) for v in ("home", "full")},
            "of_those_with_automatically_matched_registered_member": {v: sum(r["registered_match"][v] for r in rows) for v in ("home", "full")}},
        "model_point_responses": {"by_condition": arms, "by_field": by_field, "by_field_type": by_type,
            "equal_field_macro_accuracy": {a: mean(f[a]["accuracy"] for f in by_field.values()) for a in ARMS},
            "actual_value_evidence_by_condition_and_outcome": support},
        "reported_high_confidence_error_risk": {"threshold_inclusive": HIGH, "by_condition": high_risk},
        "paired_comparisons": comparisons,
        "not_estimated": ["population mutual information", "joint/event Brier or log gain",
                          "probabilistic decision vulnerability", "calibration", "causal use of cited sources"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("analysis", "world", "evidence", "decisions", "out", "private-out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    frozen, rows = collect(args.analysis, args.world, args.evidence, args.decisions)
    result = aggregate(frozen, rows)
    for path, data in ((args.private_out, rows), (args.out, result)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
