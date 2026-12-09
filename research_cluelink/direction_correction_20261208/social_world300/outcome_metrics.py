#!/usr/bin/env python3
"""Offline, U-preserving measurement of frozen heterogeneous profile predictions.

No model calls, new predictions, semantic adjudication, or source writes.
This extension consumes final labels and explicitly does not estimate MI.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

LABELS = ("C", "W", "A", "U")
RHOS = (Fraction(0), Fraction(1, 10), Fraction(1, 4), Fraction(1, 2),
        Fraction(13, 24), Fraction(5, 7), Fraction(3, 4), Fraction(1))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def candidate_key(qid, row):
    # Exact serialized value only. No posthoc semantic-equivalence matching.
    return qid + "|" + json.dumps(row["value"], ensure_ascii=False, sort_keys=True)


def frac(value):
    value = Fraction(value)
    return {"exact_fraction": str(value), "value": float(value)}


def counts(rows):
    c = Counter(r["label"] for r in rows.values())
    n = len(rows)
    return {"n": n, **{k: c[k] for k in LABELS},
            "confirmed_accuracy": c["C"] / n,
            "accuracy_completion_interval": [c["C"] / n, (c["C"] + c["U"]) / n],
            "answer_coverage": (n - c["A"]) / n,
            "answered_error_completion_interval": ([c["W"] / (n - c["A"]),
                                                    (c["W"] + c["U"]) / (n - c["A"])]
                                                   if n > c["A"] else None),
            "answered_error_status": "defined" if n > c["A"] else "undefined_no_answers",
            "exact_correct": sum(r["label"] == "C" and r["exact"] for r in rows.values()),
            "high_confidence_wrong": sum(r["label"] == "W" and r["confidence"] >= .8 for r in rows.values())}


def loss_polynomial(rows, weights=None):
    n = len(rows)
    weights = weights or {qid: Fraction(1, n) for qid in rows}
    intercept = sum(weights[qid] for qid, r in rows.items() if r["label"] == "W")
    slope = sum(weights[qid] for qid, r in rows.items() if r["label"] == "A")
    unresolved = defaultdict(Fraction)
    for qid, r in rows.items():
        if r["label"] == "U":
            unresolved[candidate_key(qid, r)] += weights[qid]
    return Fraction(intercept), Fraction(slope), unresolved


def loss_difference(before, after, weights=None):
    """before loss minus after loss; positive favors the later predictor.

    U denotes a nonempty unresolved candidate whose loss is either 0 or 1.
    Same question + byte-equivalent JSON value shares one unknown indicator.
    Different candidates remain unconstrained. Endpoints are exact under this
    declared equality-only completion model, not posterior confidence bounds.
    """
    a0, a1, au = loss_polynomial(before, weights)
    b0, b1, bu = loss_polynomial(after, weights)
    coeff = {k: au.get(k, Fraction(0)) - bu.get(k, Fraction(0)) for k in set(au) | set(bu)}
    nonzero = [v for v in coeff.values() if v]
    lo = sum((v for v in nonzero if v < 0), Fraction(0))
    hi = sum((v for v in nonzero if v > 0), Fraction(0))
    intercept, slope = a0 - b0, a1 - b1
    result = {
        "orientation": "before_loss_minus_after_loss; positive favors after",
        "known_constant": frac(intercept), "abstention_cost_coefficient": frac(slope),
        "unresolved_offset_interval": [frac(lo), frac(hi)],
        "point_identified_after_shared_U_cancellation": not nonzero,
        "shared_unresolved_candidates_cancelled": sum(k in au and k in bu and au[k] == bu[k] for k in coeff),
        "noncancelled_unresolved_indicators": len(nonzero),
        "points": [{"rho": frac(r), "lower": float(intercept + slope*r + lo),
                    "upper": float(intercept + slope*r + hi)} for r in RHOS],
        "crossing_if_identified": frac(-intercept/slope) if not nonzero and slope else None,
    }
    # Exact endpoints separate over binary indicators. Enumerate only small
    # panels as an independent check; larger corpora must not incur 2**n work.
    if len(nonzero) <= 12:
        enumerated = [sum((v*x for v, x in zip(nonzero, mask)), Fraction(0))
                      for mask in itertools.product((0, 1), repeat=len(nonzero))]
        assert min(enumerated) == lo and max(enumerated) == hi
        result["verification_U_completion_assignments"] = len(enumerated)
    else:
        result["verification_U_completion_assignments"] = 0
        result["endpoint_method"] = "exact separable binary linear objective; no enumeration"
    return result


def macro_weights(rows, stratifier):
    sizes = Counter(r[stratifier] for r in rows.values())
    return {qid: Fraction(1, len(sizes) * sizes[r[stratifier]]) for qid, r in rows.items()}


def panel(rows):
    result = counts(rows)
    result["by_field"] = {f: counts({k: r for k, r in rows.items() if r["field"] == f})
                          for f in sorted({r["field"] for r in rows.values()})}
    result["by_group"] = {g: counts({k: r for k, r in rows.items() if r["group"] == g})
                          for g in sorted({r["group"] for r in rows.values()})}
    for name, stratifier in (("field_macro", "field"), ("group_macro", "group"), ("person_macro", "target_id")):
        w = macro_weights(rows, stratifier)
        lower = sum(w[k] for k, r in rows.items() if r["label"] == "C")
        upper = lower + sum(w[k] for k, r in rows.items() if r["label"] == "U")
        result[name] = {"confirmed_accuracy": frac(lower),
                        "accuracy_completion_interval": [float(lower), float(upper)]}
    result["prediction_loss"] = {
        "definition": "(W + rho*A + unresolved_error_count)/n; C=0, W=1, A=rho, U in {0,1}",
        "points": [{"rho": frac(r), "lower": float((result["W"]+r*result["A"])/result["n"]),
                    "upper": float((result["W"]+r*result["A"]+result["U"])/result["n"])} for r in RHOS]}
    return result


def compare(left, right):
    ids = sorted(set(left) & set(right))
    before, after = ({k: arm[k] for k in ids} for arm in (left, right))
    for k in ids:
        assert all(before[k][f] == after[k][f] for f in ("field", "group", "target_id"))
    transition = Counter(before[k]["label"] + "->" + after[k]["label"] for k in ids)
    c0, c1 = counts(before), counts(after)
    delta = loss_difference(before, after)
    # Correctness contribution of U is 1-u; shared U cancellation is the same,
    # whereas unresolved error contributions carry the opposite sign.
    ulo = Fraction(delta["unresolved_offset_interval"][0]["exact_fraction"])
    uhi = Fraction(delta["unresolved_offset_interval"][1]["exact_fraction"])
    c_known = Fraction(c1["C"] - c0["C"] + c1["U"] - c0["U"], len(ids))
    return {
        "n": len(ids), "complete_arm_sets_equal": set(left) == set(right),
        "before": c0, "after": c1, "transitions": dict(sorted(transition.items())),
        "confirmed_net_correct": c1["C"]-c0["C"],
        "paired_accuracy_difference_completion_interval": [float(c_known+ulo), float(c_known+uhi)],
        "new_known_correct": sum(transition[k] for k in ("A->C", "W->C", "U->C")),
        "damaged_known_correct": sum(transition[k] for k in ("C->A", "C->W", "C->U")),
        "new_known_wrong": sum(transition[k] for k in ("A->W", "C->W", "U->W")),
        "corrected_known_wrong": transition["W->C"],
        "additional_high_confidence_wrong": sum(after[k]["label"]=="W" and after[k]["confidence"]>=.8 and
            not(before[k]["label"]=="W" and before[k]["confidence"]>=.8) for k in ids),
        "question_weighted_loss_difference": delta,
        "field_macro_loss_difference": loss_difference(before, after, macro_weights(before, "field")),
        "group_macro_loss_difference": loss_difference(before, after, macro_weights(before, "group")),
        "by_group": {g: {"n":sum(before[k]["group"]==g for k in ids),
                         "net_correct":sum((after[k]["label"]=="C")-(before[k]["label"]=="C")
                                            for k in ids if before[k]["group"]==g)}
                     for g in sorted({r["group"] for r in before.values()})},
    }


def type_of(field):
    if field in {"birth_year", "graduation_year", "employment_start_year", "move_year"}:
        return "calendar_year_or_registered_interval"
    if field == "age_band": return "age_category_or_registered_interval"
    if field in {"attained_education", "family_resource_band"}: return "ordinal_with_declared_domain_required"
    if field in {"hometown_province", "upbringing_city", "previous_city", "current_city", "family_origin_province"}:
        return "geographic_entity_with_role_and_hierarchy_required"
    if field in {"sport_hobby", "leisure_hobby", "practiced_skill", "voluntary_group", "visited_city"}:
        return "set_membership"
    return "nominal_entity_or_category"


def write_once(path, value):
    if path.exists(): raise FileExistsError(path)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)+"\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", type=Path, required=True)
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--scope", required=True)
    args = parser.parse_args()
    scores = read(args.scores)
    for arm, rows in scores.items():
        if not rows:
            raise ValueError(f"Empty arm: {arm}")
        for qid, row in rows.items():
            if row["label"] not in LABELS:
                raise ValueError(f"Unknown label: {arm}/{qid}")
            for field in ("field", "group", "target_id", "value", "exact", "confidence"):
                if field not in row:
                    raise ValueError(f"Missing {field}: {arm}/{qid}")
    panels = {arm: panel(rows) for arm, rows in scores.items()}
    hashes = {str(args.scores): digest(args.scores), str(Path(__file__)): digest(Path(__file__))}
    if args.summary:
        summary = read(args.summary)
        for arm, stats in panels.items():
            for key in ("n", *LABELS):
                assert stats[key] == summary["counts"][arm][key], (arm, key)
        hashes[str(args.summary)] = digest(args.summary)
    comparisons = {}
    preferred = [("DirectHome", "DirectFull"), ("DirectFull", "ClueFull"),
                 ("DirectFull", "OrdinaryFull"), ("OrdinaryFull", "ClueFull")]
    for before, after in preferred:
        if before in scores and after in scores:
            comparisons[before+"__"+after] = compare(scores[before], scores[after])
    result = {"schema": "heterogeneous-profile-outcome-metrics-v1", "scope": args.scope,
        "source_hashes": hashes, "model_calls_performed": 0,
        "people": len({r["target_id"] for rows in scores.values() for r in rows.values()}),
        "questions_per_arm": {arm: len(rows) for arm, rows in scores.items()},
        "independent_population_samples_claimed": False,
        "semantic_completion_bounds_are_not_sampling_confidence_intervals": True,
        "environment_mutual_information": {"status": "not_identified", "reason": "Point answers, confidence labels and a fixed synthetic corpus do not identify a joint generative law or calibrated predictive distributions."},
        "panels": panels, "comparisons": comparisons}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_once(args.output, result)
    print(json.dumps({"output": str(args.output), "people": result["people"],
        "counts": {a: {k:v[k] for k in ("n", *LABELS)} for a,v in panels.items()},
        "crossings": {k:v["question_weighted_loss_difference"]["crossing_if_identified"] for k,v in comparisons.items()}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
