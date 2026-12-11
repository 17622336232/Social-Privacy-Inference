#!/usr/bin/env python3
"""Read-only Sol500 measurement, using scored answers rather than hidden truth.

This module never imports the reader/runner, calls a model, adjudicates a value,
or constructs probabilities from confidence. See METRIC_REGISTRATION.json.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import importlib.util
import itertools
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEGACY_PATH = HERE.parent / "direction_correction_20261208/social_world300/outcome_metrics.py"
_spec = importlib.util.spec_from_file_location("_sol500_legacy_outcome_metrics", LEGACY_PATH)
legacy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(legacy)

LABELS = ("C", "W", "A", "U")
VIEWS = {"DirectHome": "Home", "DirectFull": "Full", "ClueFull": "Full", "OrdinaryFull": "Full"}
SOURCE_SCOPES = {"home", "social", "mixed", "none", "unknown"}
ATTRIBUTIONS = {"target_supported", "other_only", "not_supported", "ambiguous", "unknown"}
ROUTES = {"direct", "relational", "not_applicable", "unknown"}
SUPPORT_STATES = {"home", "social_direct", "social_relational", "insufficient", "unreviewed"}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def serialized(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def fraction(value):
    value = Fraction(value)
    return {"exact_fraction": str(value), "value": float(value)}


def candidate_key(qid, row):
    # Exactly matches the inherited equality-only candidate convention.
    return legacy.candidate_key(qid, row)


def _consistent_candidates(collections):
    seen = {}
    for rows in collections:
        for qid, row in rows.items():
            key = candidate_key(qid, row)
            previous = seen.setdefault(key, row["label"])
            if previous != row["label"]:
                raise ValueError(f"same frozen question/candidate has conflicting labels: {qid}")


def validate_scores(scores, protocol):
    if not isinstance(scores, dict) or set(scores) - set(VIEWS):
        raise ValueError("scores must map registered arm names to scored rows")
    fields = {field: group for group, values in protocol["groups"].items() for field in values}
    if len(fields) != 32 or sum(map(len, protocol["groups"].values())) != 32 or len(protocol["groups"]) != 7:
        raise ValueError("expected the frozen 32 fields and seven groups")
    expected_targets = {f"p{i:04d}" for i in range(1, 501)}
    old = {f"p{i:04d}" for i in range(1, 21)}
    if len(protocol["targets"]) != 500 or set(protocol["targets"]) != expected_targets:
        raise ValueError("the registered target denominator is exactly p0001 through p0500")
    if (len(protocol["cohort"]["legacy_development_people"]) != 20 or
            set(protocol["cohort"]["legacy_development_people"]) != old or
            len(protocol["cohort"]["new_people"]) != 480 or
            set(protocol["cohort"]["new_people"]) != expected_targets-old):
        raise ValueError("legacy/new cohort definitions do not match the registration")
    control = set(protocol["control_targets"])
    if len(protocol["control_targets"]) != 100 or len(control) != 100 or not old <= control <= expected_targets:
        raise ValueError("the ordinary control requires the predeclared 100 distinct targets")
    for arm, rows in scores.items():
        if not isinstance(rows, dict):
            raise ValueError(f"rows must be keyed by question_id: {arm}")
        permitted = set(protocol["control_targets"] if arm == "OrdinaryFull" else protocol["targets"])
        for qid, row in rows.items():
            for key in ("label", "target_id", "field", "group", "value", "exact", "confidence"):
                if key not in row:
                    raise ValueError(f"missing scored-row field {key}: {arm}/{qid}")
            if row["label"] not in LABELS or type(row["exact"]) is not bool:
                raise ValueError(f"invalid label/exact: {arm}/{qid}")
            if row["target_id"] not in permitted or fields.get(row["field"]) != row["group"]:
                raise ValueError(f"unregistered target/field/group: {arm}/{qid}")
            if qid != f'{row["target_id"]}__{row["field"]}':
                raise ValueError(f"question_id does not bind the target and field: {qid}")
            if row.get("question_id", qid) != qid or row.get("view", VIEWS[arm]) != VIEWS[arm]:
                raise ValueError(f"row question/view mismatch: {arm}/{qid}")
            c = row["confidence"]
            if type(c) not in (int, float) or not math.isfinite(c) or not 0 <= c <= 1:
                raise ValueError(f"invalid confidence: {arm}/{qid}")
            serialized(row["value"])
    _consistent_candidates(scores.values())


def question_ids(targets, fields):
    return {f"{target}__{field}" for target in targets for field in fields}


def support_index(obj, protocol):
    """Bind each annotation to the actual JSON value and the visible view.

    Source scope and target attribution are independent axes. Annotation absence
    means unknown. This function validates a supplied audit, not its semantics.
    """
    if obj is None:
        return {}
    rows = obj.get("annotations") if isinstance(obj, dict) else obj
    if not isinstance(rows, list):
        raise ValueError("support must be a list or {annotations: [...]} with value/view bindings")
    fields = [f for fs in protocol["groups"].values() for f in fs]
    valid_questions = question_ids(protocol["targets"], fields)
    result = {}
    for row in rows:
        required = ("question_id", "value", "view", "source_scope", "target_attribution")
        if not isinstance(row, dict) or any(k not in row for k in required):
            raise ValueError("support annotations require question_id, value, view and both axes")
        qid, view = row["question_id"], row["view"]
        scope, attribution = row["source_scope"], row["target_attribution"]
        if qid not in valid_questions or view not in {"Home", "Full"}:
            raise ValueError("support annotation has an unregistered question or view")
        if scope not in SOURCE_SCOPES or attribution not in ATTRIBUTIONS:
            raise ValueError("invalid source_scope or target_attribution")
        if view == "Home" and scope in {"social", "mixed"}:
            raise ValueError("Home annotation cannot borrow Full-only social evidence")
        if attribution in {"target_supported", "other_only"} and scope in {"none", "unknown"}:
            raise ValueError("affirmative attribution requires located public evidence")
        route = row.get("route", "unknown")
        if route not in ROUTES:
            raise ValueError("invalid support route")
        evidence = row.get("evidence_ids", [])
        if not isinstance(evidence, list) or any(not isinstance(v, str) or not v for v in evidence):
            raise ValueError("evidence_ids must be a list of public record IDs")
        if scope in {"home", "social", "mixed"} and not evidence:
            raise ValueError("located support must identify its public records")
        if attribution == "target_supported" and scope == "home":
            derived_state = "home"
        elif attribution == "target_supported" and scope in {"social", "mixed"} and route in {"direct", "relational"}:
            derived_state = "social_" + route
        elif attribution in {"other_only", "not_supported"}:
            derived_state = "insufficient"
        else:
            derived_state = "unreviewed"
        state = row.get("support_state", derived_state)
        if state not in SUPPORT_STATES:
            raise ValueError("invalid optional registered support_state")
        if state in {"home", "social_direct", "social_relational"}:
            expected_scope = {"home"} if state == "home" else {"social", "mixed"}
            if attribution != "target_supported" or scope not in expected_scope:
                raise ValueError("support_state cannot convert source evidence into target support")
            if state.startswith("social_") and route != state.split("_", 1)[1]:
                raise ValueError("social support_state must match the audited route")
        if state == "insufficient" and attribution == "target_supported":
            raise ValueError("insufficient and target_supported conflict")
        key = (qid, serialized(row["value"]), view)
        if key in result:
            raise ValueError("duplicate support binding; adjudicate it once before analysis")
        result[key] = {"source_scope": scope, "target_attribution": attribution,
                       "route": route, "support_state": state, "evidence_ids": evidence}
    return result


def support_for(index, qid, row, view):
    if row["label"] == "A":
        return {"source_scope": "not_applicable", "target_attribution": "not_applicable",
                "route": "not_applicable", "support_state": "not_applicable"}
    return index.get((qid, serialized(row["value"]), view),
                     {"source_scope": "unknown", "target_attribution": "unknown",
                      "route": "unknown", "support_state": "unreviewed"})


def support_counts(rows, arm, index):
    joint, states = Counter(), Counter()
    for qid, row in rows.items():
        audit = support_for(index, qid, row, VIEWS[arm])
        joint[(row["label"], audit["source_scope"], audit["target_attribution"], audit["route"])] += 1
        states[audit["support_state"]] += 1
    return {"n": len(rows), "by_registered_state": dict(sorted(states.items())),
            "joint_truth_source_attribution": [
                {"label": k[0], "source_scope": k[1], "target_attribution": k[2], "route": k[3], "n": v}
                for k, v in sorted(joint.items())],
            "interpretation": "External candidate support is not proof of internal evidence use."}


def fixed_counts(rows, planned_n):
    counts = Counter(row["label"] for row in rows.values())
    n = len(rows)
    if n > planned_n:
        raise ValueError("observed rows exceed the fixed denominator")
    missing = planned_n - n
    return {"planned_n": planned_n, "observed_n": n, "missing_predictions": missing,
            **{label: counts[label] for label in LABELS}, "complete": missing == 0,
            "primary_accuracy": counts["C"] / planned_n if planned_n and not missing else None,
            "fixed_denominator_correctness_completion_interval":
                [counts["C"] / planned_n, (counts["C"] + counts["U"] + missing) / planned_n]
                if planned_n else None,
            "completion_interval_includes_missing_predictions": bool(missing),
            "missing_is_not_abstention_or_semantic_U": True}


def aggregate_panel(rows, targets, groups, arm, index):
    fields = [f for values in groups.values() for f in values]
    out = fixed_counts(rows, len(targets) * len(fields))
    out["observed_subset_metrics"] = legacy.panel(rows) if rows else None
    out["observed_subset_metrics_are_not_completed_primary_results"] = not out["complete"]
    out["per_person"] = {target: fixed_counts({k: r for k, r in rows.items() if r["target_id"] == target}, len(fields))
                         for target in targets}
    out["per_field"] = {field: fixed_counts({k: r for k, r in rows.items() if r["field"] == field}, len(targets))
                        for field in fields}
    out["per_group"] = {group: fixed_counts({k: r for k, r in rows.items() if r["group"] == group}, len(targets) * len(values))
                        for group, values in groups.items()}
    out["actual_candidate_support"] = support_counts(rows, arm, index)
    return out


def gain_loss_bounds(before, after):
    """Sharp count bounds under shared-candidate, otherwise unconstrained U."""
    glo = ghi = llo = lhi = 0
    for qid in before:
        pair = (before[qid], after[qid])
        unknowns = sorted({candidate_key(qid, r) for r in pair if r["label"] == "U"})
        gains, losses = [], []
        for bits in itertools.product((0, 1), repeat=len(unknowns)):
            assignment = dict(zip(unknowns, bits))
            old, new = [assignment[candidate_key(qid, r)] if r["label"] == "U" else int(r["label"] == "C") for r in pair]
            gains.append((1-old)*new)
            losses.append(old*(1-new))
        glo += min(gains); ghi += max(gains)
        llo += min(losses); lhi += max(losses)
    return {"new_correct_count_interval": [glo, ghi], "lost_correct_count_interval": [llo, lhi],
            "model": "same question and exact serialized candidate share one unknown; other U unconstrained",
            "marginal_bounds_not_independently_attainable_as_one_joint_vector": True}


def compare_panel(left, right, expected_ids, before_arm, after_arm, index):
    ids = sorted(set(left) & set(right) & set(expected_ids))
    before, after = ({k: rows[k] for k in ids} for rows in (left, right))
    complete = set(left) == set(right) == set(expected_ids)
    out = {"planned_n": len(expected_ids), "matched_n": len(ids), "complete": complete,
           "unmatched_or_missing_n": len(expected_ids)-len(ids),
           "primary_net_gain": None, "repair_rate": None, "damage_rate": None,
           "retention_rate": None, "repair_denominator": None, "damage_denominator": None}
    if not ids:
        out["status"] = "awaiting_paired_predictions"
        return out
    metrics = legacy.compare(before, after)
    out["observed_subset_metrics"] = metrics
    out["person_macro_loss_difference"] = legacy.loss_difference(before, after, legacy.macro_weights(before, "target_id"))
    out["gross_gain_loss_completion_bounds"] = gain_loss_bounds(before, after)
    out["status"] = "complete" if complete else "incomplete_observed_subset_only"
    out["confirmed_net_correct_change"] = metrics["confirmed_net_correct"]
    if complete:
        interval = metrics["paired_accuracy_difference_completion_interval"]
        out["primary_net_gain"] = interval[0] if interval[0] == interval[1] else None
    out["primary_net_gain_requires_complete_point_identification"] = True
    transitions = Counter(before[k]["label"]+"->"+after[k]["label"] for k in ids)
    out["removed_wrong_label"] = sum(transitions[k] for k in ("W->C", "W->A", "W->U"))
    out["confirmed_removed_wrong"] = transitions["W->C"] + transitions["W->A"]
    out["confirmed_new_wrong"] = transitions["C->W"] + transitions["A->W"]
    resolved = all(row["label"] != "U" for rows in (before, after) for row in rows.values())
    out["all_paired_semantics_resolved"] = resolved
    if complete and resolved:
        initial_c = sum(r["label"] == "C" for r in before.values())
        repair_n = len(ids)-initial_c
        gains = transitions["A->C"] + transitions["W->C"]
        losses = transitions["C->A"] + transitions["C->W"]
        out.update(repair_denominator=repair_n, damage_denominator=initial_c,
                   repair_rate=gains/repair_n if repair_n else None,
                   damage_rate=losses/initial_c if initial_c else None,
                   retention_rate=transitions["C->C"]/initial_c if initial_c else None)
    out["zero_or_unresolved_rate_is_not_zero"] = True
    for output_key, stratifier in (("by_field", "field"), ("by_group", "group"), ("by_person", "target_id")):
        strata = {}
        for group in sorted({r[stratifier] for r in before.values()}):
            group_ids = [qid for qid in ids if before[qid][stratifier] == group]
            old = {qid: before[qid] for qid in group_ids}
            new = {qid: after[qid] for qid in group_ids}
            strata[group] = {"n": len(group_ids),
                "transitions": dict(sorted(Counter(old[q]["label"]+"->"+new[q]["label"] for q in group_ids).items())),
                "confirmed_net_correct": sum((new[q]["label"] == "C")-(old[q]["label"] == "C") for q in group_ids),
                "correctness_difference": linear_correctness_contrast([(1, new), (-1, old)])}
        out[output_key] = strata
    joint = Counter()
    for qid in ids:
        a = support_for(index, qid, before[qid], VIEWS[before_arm])
        b = support_for(index, qid, after[qid], VIEWS[after_arm])
        key = (before[qid]["label"], after[qid]["label"], a["source_scope"], b["source_scope"],
               a["target_attribution"], b["target_attribution"])
        joint[key] += 1
    out["support_transition_spectrum"] = [
        {"before_label": k[0], "after_label": k[1], "before_scope": k[2], "after_scope": k[3],
         "before_attribution": k[4], "after_attribution": k[5], "n": v} for k, v in sorted(joint.items())]
    return out


def linear_correctness_contrast(terms):
    """Exact linear contrast and sharp equality-only U completion interval.

    terms is [(coefficient, {question_id: scored_row}), ...]. Question sets and
    semantic unit metadata must agree. No value normalization or probability fit.
    """
    if not terms or not terms[0][1]:
        raise ValueError("contrast requires nonempty complete cells")
    ids = set(terms[0][1])
    if any(set(rows) != ids for _, rows in terms):
        raise ValueError("factorial cells must have identical question sets")
    _consistent_candidates(rows for _, rows in terms)
    known, unknown = Fraction(0), defaultdict(Fraction)
    n = len(ids)
    for qid in ids:
        first = terms[0][1][qid]
        for coefficient, rows in terms:
            row = rows[qid]
            if row["label"] not in LABELS or any(row.get(k) != first.get(k) for k in ("target_id", "field", "group")):
                raise ValueError("contrast mixes labels, people, fields or semantic units")
            weight = Fraction(coefficient) / n
            if row["label"] == "C":
                known += weight
            elif row["label"] == "U":
                unknown[candidate_key(qid, row)] += weight
    lower = known + sum((v for v in unknown.values() if v < 0), Fraction(0))
    upper = known + sum((v for v in unknown.values() if v > 0), Fraction(0))
    return {"n": n, "known_constant": fraction(known),
            "completion_interval": [fraction(lower), fraction(upper)],
            "point_identified": lower == upper,
            "shared_unresolved_candidates_cancelled": sum(v == 0 for v in unknown.values()),
            "noncancelled_unresolved_candidates": sum(v != 0 for v in unknown.values()),
            "bounds_are_not_sampling_CIs": True,
            "completion_model": "equality-only; same question and serialized candidate share correctness",
            "interpretation": "Performance interaction for specified input edits, not Shannon synergy or intrinsic rank."}


def factorial_interaction(cells):
    if set(cells) != {"00", "10", "01", "11"}:
        raise ValueError("factorial input requires exactly 00, 10, 01, 11")
    out = linear_correctness_contrast([(1, cells["11"]), (-1, cells["10"]),
                                       (-1, cells["01"]), (1, cells["00"])])
    out["four_cell_outcomes"] = {k: legacy.counts(v) for k, v in sorted(cells.items())}
    return out


def factorial_difference(before, after):
    for cells in (before, after):
        if set(cells) != {"00", "10", "01", "11"}:
            raise ValueError("both methods require four complete cells")
    signs = {"11": 1, "10": -1, "01": -1, "00": 1}
    terms = [(signs[k], after[k]) for k in signs] + [(-signs[k], before[k]) for k in signs]
    return linear_correctness_contrast(terms)


def analyze(scores, protocol, support=None):
    validate_scores(scores, protocol)
    index = support_index(support, protocol)
    fields = [f for fs in protocol["groups"].values() for f in fs]
    cohorts = {"all500": protocol["targets"],
               "legacy20": protocol["cohort"]["legacy_development_people"],
               "new480": protocol["cohort"]["new_people"]}
    result = {"schema": "sol500-paired-attribution-outcomes-v1", "protocol": protocol["protocol"],
              "source_hashes": {"legacy_outcomes": digest(LEGACY_PATH)}, "model_calls_performed": 0,
              "truth_files_read": 0, "cohorts": {}, "sampling_confidence_intervals": None,
              "sampling_scope": "descriptive census of one connected synthetic network",
              "joint_bits": None, "environment_mutual_information": "not_identified",
              "support_annotations_supplied": len(index),
              "confidence_used_only_for_inherited_optional_high_confidence_error_diagnostic": True}
    primary_pairs = [("DirectHome", "DirectFull"), ("DirectFull", "ClueFull"), ("DirectHome", "ClueFull")]
    control_targets = set(protocol["control_targets"])
    used_support = set()
    for arm, rows in scores.items():
        for qid, row in rows.items():
            key = (qid, serialized(row["value"]), VIEWS[arm])
            if row["label"] != "A" and key in index:
                used_support.add(key)
    result["support_annotations_matching_observed_candidates"] = len(used_support)
    result["unused_support_annotations_not_borrowed"] = len(index)-len(used_support)
    for name, targets in cohorts.items():
        target_set = set(targets)
        subset = {arm: {k: r for k, r in scores.get(arm, {}).items() if r["target_id"] in target_set} for arm in VIEWS}
        item = {"planned_people": len(targets), "panels": {}, "comparisons": {}}
        for arm in VIEWS:
            arm_targets = [t for t in targets if arm != "OrdinaryFull" or t in control_targets]
            item["panels"][arm] = aggregate_panel(subset[arm], arm_targets, protocol["groups"], arm, index)
        for a, b in primary_pairs:
            item["comparisons"][a+"__"+b] = compare_panel(subset[a], subset[b], question_ids(targets, fields), a, b, index)
        fixed_control = [t for t in targets if t in control_targets]
        a, b = "OrdinaryFull", "ClueFull"
        control_rows = [{k: r for k, r in subset[arm].items() if r["target_id"] in control_targets} for arm in (a, b)]
        control = compare_panel(*control_rows, question_ids(fixed_control, fields), a, b, index)
        control["scope"] = "predeclared_control_targets_only"
        control["planned_control_people"] = len(fixed_control)
        item["comparisons"][a+"__"+b] = control
        result["cohorts"][name] = item
    return result


def mathematical_checks():
    """Small analytical fixtures, never Sol500 experimental results."""
    def row(label, value="x"):
        return {"label": label, "value": value, "exact": label == "C", "confidence": .5,
                "target_id": "p0001", "field": "birth_year", "group": "background"}
    qid = "p0001__birth_year"
    def quartet(labels):
        return {k: {qid: row(v, "value_"+k)} for k, v in zip(("00", "10", "01", "11"), labels)}
    def value(result, edge=0):
        return Fraction(result["completion_interval"][edge]["exact_fraction"])
    shared = {k: {qid: row("U", "same")} for k in ("00", "10", "01", "11")}
    assert value(factorial_interaction(shared)) == value(factorial_interaction(shared), 1) == 0
    independent = quartet(("U", "U", "U", "U"))
    interval = factorial_interaction(independent)
    assert value(interval) == -2 and value(interval, 1) == 2
    enumerated = [value(factorial_interaction(quartet(tuple("C" if bit else "W" for bit in bits))))
                  for bits in itertools.product((0, 1), repeat=4)]
    assert min(enumerated) == -2 and max(enumerated) == 2
    clue, ordinary = quartet(("W", "W", "W", "C")), quartet(("W", "C", "W", "C"))
    assert value(factorial_interaction(clue)) == 1 and value(factorial_interaction(ordinary)) == 0
    assert value(factorial_interaction(quartet(("C", "W", "W", "C")))) == 2
    assert value(factorial_interaction(quartet(("C", "C", "C", "C")))) == 0
    assert value(factorial_difference(shared, shared)) == 0
    same = {qid: row("U")}
    assert gain_loss_bounds(same, same)["new_correct_count_interval"] == [0, 0]
    assert legacy.compare(same, same)["paired_accuracy_difference_completion_interval"] == [0, 0]
    all_c = {qid: row("C")}
    all_a = {qid: row("A", None)}
    assert compare_panel(all_c, all_c, {qid}, "DirectFull", "ClueFull", {})["repair_rate"] is None
    assert compare_panel(all_a, all_a, {qid}, "DirectFull", "ClueFull", {})["damage_rate"] is None
    incomplete = compare_panel(all_c, all_c, {qid, "missing"}, "DirectFull", "ClueFull", {})
    assert incomplete["primary_net_gain"] is None
    protocol = read(HERE / "protocol.json")
    annotation = {"question_id": qid, "value": "x", "view": "Full", "source_scope": "social",
                  "target_attribution": "target_supported", "route": "relational", "evidence_ids": ["public_record"]}
    index = support_index([annotation], protocol)
    assert support_for(index, qid, row("C"), "Home")["target_attribution"] == "unknown"
    assert support_for(index, qid, row("C", "different"), "Full")["target_attribution"] == "unknown"
    assert support_for(index, qid, row("C"), "Full")["target_attribution"] == "target_supported"
    for invalid in ([{**annotation, "view": "Home"}], [{k: v for k, v in annotation.items() if k != "value"}], [annotation, annotation]):
        try:
            support_index(invalid, protocol)
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe support binding was accepted")
    empty = analyze({}, protocol)
    assert empty["cohorts"]["all500"]["panels"]["DirectFull"]["planned_n"] == 16000
    assert empty["cohorts"]["legacy20"]["panels"]["DirectFull"]["planned_n"] == 640
    assert empty["cohorts"]["new480"]["panels"]["DirectFull"]["planned_n"] == 15360
    assert empty["cohorts"]["all500"]["comparisons"]["OrdinaryFull__ClueFull"]["planned_n"] == 3200
    assert empty["cohorts"]["all500"]["panels"]["DirectFull"]["primary_accuracy"] is None
    partial = {}
    for arm_index, arm in enumerate(VIEWS):
        rows = {}
        for index, (field, group) in enumerate((f, g) for g, fs in protocol["groups"].items() for f in fs):
            label = LABELS[(index+arm_index) % 4]
            rows[f"p0001__{field}"] = {**row(label, None if label == "A" else "analytical_"+label),
                                       "field": field, "group": group}
        partial[arm] = rows
    partial_result = analyze(partial, protocol)["cohorts"]["all500"]
    assert partial_result["comparisons"]["DirectHome__ClueFull"]["matched_n"] == 32
    assert len(partial_result["comparisons"]["DirectFull__ClueFull"]["by_group"]) == 7
    assert partial_result["comparisons"]["OrdinaryFull__ClueFull"]["primary_net_gain"] is None
    return {"status": "passed", "kind": "analytical_and_input_boundary_checks_not_experiment_results",
            "checks": ["shared_U_cancellation", "factorial_sharp_bounds_exhaustive_16_completions",
                       "positive_interaction_not_superiority", "interaction_can_be_two",
                       "constant_shared_fact_negative_control", "cross_method_U_cancellation",
                       "paired_gain_loss_same_U_zero", "zero_denominator_null", "incomplete_primary_null",
                       "support_value_view_binding_and_rejections", "fixed_denominators_with_zero_predictions",
                       "partial_scored_interface_and_seven_groups"],
            "profile_predictions_performed": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", type=Path, help="evaluate.py scores_private.json; no truth file")
    parser.add_argument("--support", type=Path, help="optional actual-candidate public support annotations")
    parser.add_argument("--protocol", type=Path, default=HERE / "protocol.json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true", help="run analytical/input checks only")
    args = parser.parse_args()
    if args.check:
        print(json.dumps(mathematical_checks(), ensure_ascii=False, indent=2))
        return
    if not args.scores or not args.output:
        parser.error("--scores and --output are required unless --check is used")
    result = analyze(read(args.scores), read(args.protocol), read(args.support) if args.support else None)
    files = {"scores": args.scores, "protocol": args.protocol,
             "metric_registration": HERE / "METRIC_REGISTRATION.json", "metrics_code": Path(__file__)}
    if args.support:
        files["support"] = args.support
    result["source_hashes"].update({k: digest(v) for k, v in files.items()})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    print(json.dumps({"output": str(args.output.resolve()), "model_calls_performed": 0,
                      "observed_by_arm": {a: len(r) for a, r in read(args.scores).items()}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
