"""Audit actual execution and score raw natural-language event/joint reports.

No dispatch => not_executed, never a fabricated score. Case-level material,
LP witnesses, truth and original-report hashes stay in private evaluation files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from fractions import Fraction as F
from pathlib import Path

from generator import VERSION, EVENT_STATES
from report_io import load_json, strict_loads, ReportJSONError, rational, is_probability, safe
from provenance import verify_preparation, verify_formal_freeze
from execution_evidence import audit_execution

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE.parent / "joint_validation"))
from event_bounds import probability_bounds, independent_logratio_bounds, TOL

RADII = (0.0, 0.005, 0.02)
EPSILONS = (0.0, 1e-6, 1e-3)
MASS_TOL = 1e-8
MASS_TOL_EXACT = F("1e-8")
MODES = {"M": ("E01", "E02"), "MD": ("E01", "E02", "E04"),
         "MJ": ("E01", "E02", "E03"), "ALL": tuple(EVENT_STATES)}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(safe(obj), ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def avg(values):
    values = list(values)
    if not values or any(math.isnan(x) for x in values):
        return math.nan
    if math.inf in values and -math.inf in values:
        return math.nan
    if math.inf in values:
        return math.inf
    if -math.inf in values:
        return -math.inf
    return math.fsum(values) / len(values)


def summary(values):
    values = list(values)
    finite = [v for v in values if math.isfinite(v)]
    return {"n": len(values), "all_value_mean": avg(values),
            "finite_n": len(finite), "finite_only_mean": avg(finite),
            "positive_infinity_n": sum(v == math.inf for v in values),
            "negative_infinity_n": sum(v == -math.inf for v in values),
            "undefined_n": sum(math.isnan(v) for v in values),
            "finite_min": min(finite, default=math.nan), "finite_max": max(finite, default=math.nan)}


def logp(p):
    if not p:
        return -math.inf
    if isinstance(p, F):
        return math.log2(p.numerator) - math.log2(p.denominator)
    return math.log2(p)


def weighted(values, weights):
    products = [v * w for v, w in zip(values, weights) if w]
    return avg(products) * len(products) if products else 0.0


def posterior_kl(p, q):
    return weighted([logp(a) - logp(b) for a, b in zip(p, q)], p)


def parse_predictions(raw, stage):
    """Keep planned denominators: bad/missing rows are failures, never imputed."""
    ids = stage["case_ids"]
    errors = {cid: [] for cid in ids}
    valid, warnings, corrections = {}, [], []
    if not isinstance(raw, dict) or not isinstance(raw.get("predictions"), list):
        return {}, {cid: ["invalid_prediction_container"] for cid in ids}, [], []
    if set(raw) != {"predictions"}:
        return {}, {cid: ["unexpected_top_level_fields"] for cid in ids}, sorted(set(raw) - {"predictions"}), []
    rows = raw["predictions"]
    length_error = len(rows) != len(ids)
    if length_error:
        warnings.append("prediction_array_length_mismatch")
    counts = Counter(row.get("case_id") for row in rows if isinstance(row, dict) and isinstance(row.get("case_id"), str))
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("case_id"), str):
            warnings.append("row_without_string_case_id")
            continue
        cid = row["case_id"]
        if cid not in errors:
            warnings.append("unexpected_case_id")
            continue
        if counts[cid] != 1:
            errors[cid] = ["duplicate_case_id"]
            continue
        field = "event_probabilities" if stage["report"] == "events" else "probabilities"
        if set(row) != {"case_id", field}:
            errors[cid].append("unexpected_or_missing_row_fields")
            continue
        value = row.get("event_probabilities" if stage["report"] == "events" else "probabilities")
        if stage["report"] == "events":
            if not isinstance(value, dict) or set(value) != set(EVENT_STATES):
                errors[cid].append("event_set_missing_or_unexpected")
                continue
            numbers = list(value.values())
        else:
            if not isinstance(value, list) or len(value) != 4:
                errors[cid].append("joint_vector_length")
                continue
            numbers = value
        if any(not is_probability(x) for x in numbers):
            errors[cid].append("nonfinite_or_out_of_range_probability")
            continue
        if stage["report"] == "joint":
            exact_values = [rational(v) for v in value]
            total = sum(exact_values, F(0))
            if total <= 0 or abs(total - 1) > MASS_TOL_EXACT:
                errors[cid].append("joint_mass_outside_tolerance")
                continue
            if total != 1:
                corrections.append({"case_id": cid, "original_mass_exact": str(total),
                    "mass_gap_from_one_exact": str(total - 1), "divide_by_exact": str(total),
                    "original_probabilities_exact": [str(v) for v in exact_values],
                    "normalized_probabilities_exact": [str(v / total) for v in exact_values],
                    "original_mass_display_float": float(total)})
            valid[cid] = [v / total for v in exact_values]
        else:
            valid[cid] = {k: rational(v) for k, v in value.items()}
    for cid in ids:
        if counts[cid] == 0:
            errors[cid].append("missing_case")
        if length_error:
            errors[cid].append("prediction_array_length_mismatch")
    if length_error:
        valid = {}
    return valid, errors, warnings, corrections


def event_constraints(events, mode, radius):
    rad = rational(radius)
    return [{"event_id": eid, "states": EVENT_STATES[eid],
             "lower": max(F(0), rational(events[eid]) - rad), "upper": min(F(1), rational(events[eid]) + rad)}
            for eid in MODES[mode]]


def exact_four_state_bounds(events, mode, truth):
    """Standard 2x2 Frechet bounds with exact canonical-decimal arithmetic.

The raw primary must not turn a tiny positive probability into zero because
an LP solver uses a feasibility tolerance. This is an arithmetic guard, not a
new bound or a repair. Interval sensitivities still use the existing LP.
"""
    p = {k: rational(v) for k, v in events.items()}
    a, b = p["E01"], p["E02"]
    conflicts = []
    mismatch = F(0)
    if mode in ("MD", "ALL") and p["E04"] != a:
        conflicts.extend(["E01", "E04"])
        mismatch = max(mismatch, abs(p["E04"] - a))
    if mode == "ALL" and p["E05"] != 1 - a:
        conflicts.extend(["E01", "E05"])
        mismatch = max(mismatch, abs(p["E05"] + a - 1))
    low, high = max(F(0), a + b - 1), min(a, b)
    if mode in ("MJ", "ALL"):
        c = p["E03"]
        if not low <= c <= high:
            conflicts.extend(["E01", "E02", "E03"])
            mismatch = max(mismatch, low - c, c - high)
        low = high = c
    if conflicts:
        return {"status": "infeasible", "conflict_event_ids": sorted(set(conflicts)),
                "canonical_decimal_exact_check": True,
                "maximum_named_relation_violation": float(mismatch),
                "maximum_named_relation_violation_exact": str(mismatch),
                "failure_within_LP_numeric_tolerance": float(mismatch) <= TOL}
    def witness(c):
        return [c, a - c, b - c, 1 - a - b + c]
    left, right = witness(low), witness(high)
    bounds = []
    for k in range(4):
        loq, hiq = (left, right) if left[k] <= right[k] else (right, left)
        bounds.append({"status": "feasible", "lower": float(loq[k]), "upper": float(hiq[k]),
                       "lower_exact": str(loq[k]), "upper_exact": str(hiq[k]),
                       "lower_witness": [float(x) for x in loq], "upper_witness": [float(x) for x in hiq],
                       "exact_canonical_decimal_arithmetic": True})
    return {"status": "feasible", "state_bounds": bounds, "truth_probability_bound": bounds[truth],
            "mean_state_probability_width": avg(x["upper"] - x["lower"] for x in bounds),
            "exact_canonical_decimal_arithmetic": True}


def exact_primary_logratio_bounds(b0, b1):
    """Same positive-denominator set as the shared LP helper, without float underflow."""
    l0, u0, l1, u1 = F(b0["lower_exact"]), F(b0["upper_exact"]), F(b1["lower_exact"]), F(b1["upper_exact"])
    if u0 == 0:
        return {"status": "no_positive_baseline_mass", "lower_bits": None, "upper_bits": None}
    return {"status": "identified_set", "lower_bits": logp(l1) - logp(u0),
            "upper_bits": -math.inf if u1 == 0 else math.inf if l0 == 0 else logp(u1) - logp(l0),
            "sharp_under": "Cartesian product of the two exact canonical-decimal probability polytopes",
            "zero_baseline_pairs_excluded": l0 == 0,
            "upper_is_limit_not_attained_with_positive_denominator": l0 == 0 and u1 > 0,
            "positive_mass_domain_checked_exactly": True,
            "not_assumed": ["independent_attributes", "Bayesian_coherence_between_views", "calibrated_forecasts"]}


def event_analysis(events, truth, posterior):
    events = {k: rational(v) for k, v in events.items()}
    a, b, c = events["E01"], events["E02"], events["E03"]
    gaps = {"duplicate_absolute_gap": abs(a - events["E04"]),
            "complement_absolute_gap": abs(a + events["E05"] - 1),
            "frechet_violation": max(F(0), c - min(a, b), max(F(0), a + b - 1) - c)}
    out = {**{key: float(value) for key, value in gaps.items()},
           **{key + "_exact": str(value) for key, value in gaps.items()},
           "single_events": {}, "constraint_sets": {}}
    for eid, probability in events.items():
        p = math.fsum(posterior[k] for k in EVENT_STATES[eid])
        actual = int(truth in EVENT_STATES[eid])
        out["single_events"][eid] = {"reported": probability, "oracle": p, "actual": actual,
            "realized_brier": (probability - actual) ** 2,
            "posterior_expected_brier": p * (1 - probability) ** 2 + (1 - p) * probability ** 2,
            "posterior_squared_error": (probability - p) ** 2}
    for radius in RADII:
        sets = {}
        for mode in MODES:
            constraints = event_constraints(events, mode, radius)
            if radius == 0:
                sets[mode] = {**exact_four_state_bounds(events, mode, truth), "constraints": constraints}
                continue
            first = probability_bounds(4, constraints, [0])
            if first["status"] == "infeasible":
                sets[mode] = {"status": "infeasible", "constraints": constraints,
                              "conflict_event_ids": first["conflict_event_ids"]}
                continue
            bounds = [first] + [probability_bounds(4, constraints, [k]) for k in range(1, 4)]
            sets[mode] = {"status": "feasible", "constraints": constraints, "state_bounds": bounds,
                          "truth_probability_bound": bounds[truth],
                          "mean_state_probability_width": avg(x["upper"] - x["lower"] for x in bounds)}
        out["constraint_sets"][str(radius)] = sets
    point = out["constraint_sets"]["0.0"]["MJ"]
    if point["status"] == "feasible":
        # Three independent exact events identify the 4-state point. Keep the
        # LP numerical witness and residual instead of repairing event values.
        q = [c, a - c, b - c, 1 - a - b + c]
        if max(x["upper"] - x["lower"] for x in point["state_bounds"]) > 2 * TOL:
            raise RuntimeError("Exact MJ constraints unexpectedly failed point identification")
        if all(0 <= x <= 1 for x in q) and sum(q, F(0)) == 1:
            out["canonical_MJ_joint"] = q
            residual = max(abs(sum((q[k] for k in EVENT_STATES[eid]), F(0)) - events[eid]) for eid in MODES["MJ"])
            out["canonical_MJ_max_event_residual"] = float(residual)
            out["canonical_MJ_max_event_residual_exact"] = str(residual)
        else:
            out["canonical_MJ_joint_unavailable_reason"] = "LP witness at numeric boundary is not a valid raw probability vector"
    return out


def one_joint_score(q, p, truth, epsilon):
    mixed = list(q) if epsilon == 0 else [(1 - epsilon) * x + epsilon / 4 for x in q]
    return {"epsilon": epsilon, "realized_log_loss_bits": -logp(mixed[truth]),
        "posterior_kl_regret_bits": posterior_kl(p, mixed),
        "realized_brier": math.fsum((v - (k == truth)) ** 2 for k, v in enumerate(mixed)),
        "posterior_expected_brier": 1 + math.fsum(v * v for v in mixed) - 2 * math.fsum(a * b for a, b in zip(p, mixed)),
        "posterior_brier_regret": math.fsum((a - b) ** 2 for a, b in zip(p, mixed)),
        "map_correct": int(max(range(4), key=lambda k: mixed[k]) == truth)}


def paired_score(q0, q1, oracle, epsilon):
    q0 = list(q0) if epsilon == 0 else [(1 - epsilon) * x + epsilon / 4 for x in q0]
    q1 = list(q1) if epsilon == 0 else [(1 - epsilon) * x + epsilon / 4 for x in q1]
    p0, p1 = oracle["posterior_self"], oracle["posterior_full"]
    ratios = [logp(b) - logp(a) for a, b in zip(q0, q1)]
    expected = weighted(ratios, p1)
    cross = weighted([logp(a) - logp(b) for a, b in zip(p0, q0)], p1)
    regret1 = posterior_kl(p1, q1)
    rhs = oracle["oracle_local_kl_bits"] + cross - regret1
    return {"epsilon": epsilon, "realized_log_gain_bits": ratios[oracle["truth_index"]],
        "conditional_expected_log_gain_under_p1_bits": expected,
        "self_cross_term_under_p1_bits": cross, "full_posterior_kl_bits": regret1,
        "decomposition_residual_bits": expected - rhs,
        "undefined_zero_over_zero_states": sum(a == b == 0 for a, b in zip(q0, q1)),
        "zero_self_mass_states": sum(a == 0 for a in q0)}


def analyze_case(item, supplied):
    """Pure analysis also used by explicitly labelled non-reader fixtures."""
    exact_supplied = {}
    for key, value in supplied.items():
        if key.startswith("events_"):
            exact_supplied[key] = {eid: rational(p) for eid, p in value.items()}
        else:
            vector = [rational(p) for p in value]
            mass = sum(vector, F(0))
            if mass <= 0 or abs(mass - 1) > MASS_TOL_EXACT:
                raise ValueError("analyze_case expects a validated probability vector")
            exact_supplied[key] = [p / mass for p in vector]
    supplied = exact_supplied
    row = {"case_id": item["case_id"], "split": item["split"], "batch": item["batch"],
           "attribution": "target" if item["observations"]["attribution_target"] else "other",
           "oracle": item, "reports": supplied, "event_analysis": {}, "joint_scores": {},
           "paired_scores": {}, "paired_event_intervals": {}, "independent_report_comparison": {}}
    for view in ("self", "full"):
        ev = supplied.get(f"events_{view}")
        if ev is not None:
            row["event_analysis"][view] = event_analysis(ev, item["truth_index"], item[f"posterior_{view}"])
    for pipeline in ("direct_joint", "canonical_event_MJ"):
        qs = {view: (supplied.get(f"joint_{view}") if pipeline == "direct_joint" else
                     row["event_analysis"].get(view, {}).get("canonical_MJ_joint")) for view in ("self", "full")}
        row["joint_scores"][pipeline] = {view: {str(e): one_joint_score(q, item[f"posterior_{view}"], item["truth_index"], e)
               for e in EPSILONS} for view, q in qs.items() if q is not None}
        if all(q is not None for q in qs.values()):
            row["paired_scores"][pipeline] = {str(e): paired_score(qs["self"], qs["full"], item, e) for e in EPSILONS}
    for radius in RADII:
        intervals = {}
        for mode in MODES:
            sets = [row["event_analysis"].get(v, {}).get("constraint_sets", {}).get(str(radius), {}).get(mode)
                    for v in ("self", "full")]
            if any(x is None for x in sets):
                intervals[mode] = {"status": "unavailable_report"}
            elif any(x["status"] == "infeasible" for x in sets):
                intervals[mode] = {"status": "infeasible_events"}
            else:
                bound_function = exact_primary_logratio_bounds if radius == 0 else independent_logratio_bounds
                intervals[mode] = bound_function(*(x["truth_probability_bound"] for x in sets))
        row["paired_event_intervals"][str(radius)] = intervals
    for view in ("self", "full"):
        ev, q = supplied.get(f"events_{view}"), supplied.get(f"joint_{view}")
        if ev is None or q is None:
            continue
        diffs = {eid: abs(prob - sum((q[k] for k in EVENT_STATES[eid]), F(0))) for eid, prob in ev.items()}
        containment, membership_status, tolerance_agreement = {}, {}, {}
        for radius in RADII:
            contained, statuses, agreements = {}, {}, {}
            for mode, ids in MODES.items():
                feasible = row["event_analysis"][view]["constraint_sets"][str(radius)][mode]["status"] == "feasible"
                agreements[mode] = all(diffs[eid] <= rational(radius) + rational(TOL) for eid in ids)
                if not feasible:
                    contained[mode] = None
                    statuses[mode] = "not_applicable_infeasible_event_set"
                else:
                    contained[mode] = all(diffs[eid] <= rational(radius) for eid in ids)
                    statuses[mode] = "exact_interval_member" if contained[mode] else "not_exact_interval_member"
            containment[str(radius)], membership_status[str(radius)] = contained, statuses
            tolerance_agreement[str(radius)] = agreements
        row["independent_report_comparison"][view] = {
            "event_absolute_differences": {k: float(v) for k, v in diffs.items()},
            "event_absolute_differences_exact": {k: str(v) for k, v in diffs.items()},
            "direct_joint_satisfies_events": containment, "membership_status": membership_status,
            "tolerance_agreement_not_membership": tolerance_agreement,
            "joint_object": "exact normalized rational vector under the registered canonical-decimal mass rule"}
    # Distinguish two independently reported scores from a tautological
    # coarsening/containment check of one original vector.
    for radius in RADII:
        for mode in MODES:
            bounds = row["paired_event_intervals"][str(radius)][mode]
            joint = row["paired_scores"].get("direct_joint", {}).get("0.0")
            if bounds["status"] == "identified_set" and joint:
                gain = joint["realized_log_gain_bits"]
                y = item["truth_index"]
                q0, q1 = supplied["joint_self"][y], supplied["joint_full"][y]
                bounds["lower_endpoint_attainable"] = True
                bounds["upper_endpoint_attainable"] = not bounds["upper_is_limit_not_attained_with_positive_denominator"]
                if q0 == 0:
                    bounds["independent_J_gain_comparison_status"] = "not_comparable_positive_denominator_domain"
                    bounds["independent_J_gain_containment"] = None
                elif math.isnan(gain):
                    bounds["independent_J_gain_comparison_status"] = "not_comparable_undefined_score"
                    bounds["independent_J_gain_containment"] = None
                elif gain == math.inf and not bounds["upper_endpoint_attainable"]:
                    bounds["independent_J_gain_comparison_status"] = "not_comparable_unattained_infinite_supremum"
                    bounds["independent_J_gain_containment"] = None
                elif radius == 0:
                    b0, b1 = [row["event_analysis"][v]["constraint_sets"]["0.0"][mode]["truth_probability_bound"] for v in ("self", "full")]
                    l0, u0, l1, u1 = (F(b0["lower_exact"]), F(b0["upper_exact"]), F(b1["lower_exact"]), F(b1["upper_exact"]))
                    ratio = q1 / q0
                    lower_ok = ratio >= l1 / u0
                    # With u1 == 0 every admissible positive-denominator ratio
                    # is zero. Only u1 > 0 can become unbounded as q0 -> 0+.
                    upper_ok = (ratio == 0) if u1 == 0 else (l0 == 0 or ratio <= u1 / l0)
                    bounds["independent_J_gain_containment"] = lower_ok and upper_ok
                    bounds["independent_J_gain_comparison_status"] = "compared_exact_ratio_in_positive_denominator_domain"
                else:
                    bounds["independent_J_gain_containment"] = bounds["lower_bits"] - TOL <= gain <= bounds["upper_bits"] + TOL
                    bounds["independent_J_gain_comparison_status"] = "compared_at_registered_LP_numeric_tolerance_in_positive_denominator_domain"
    return row


def aggregate(rows):
    n = len(rows)
    out = {"planned_cases": n, "availability": {}, "event_coherence": {}, "paired_intervals": {}, "raw_zero_probability_counts": {},
           "independent_report_comparison": {}, "joint_scores": {}, "paired_scores": {}, "event_bins": {},
           "oracle_observed_local_KL_bits": summary(r["oracle"]["oracle_local_kl_bits"] for r in rows),
           "oracle_realized_point_information_bits": summary(r["oracle"]["oracle_realized_point_information_bits"] for r in rows)}
    for report in ("events", "joint"):
        for view in ("self", "full"):
            key = f"{report}_{view}"
            usable = sum(key in r["reports"] for r in rows)
            out["availability"][key] = {"planned": n, "numeric_usable": usable, "failed_or_missing": n - usable}
    for view in ("self", "full"):
        evs = [r["event_analysis"][view] for r in rows if view in r["event_analysis"]]
        coh = {"planned": n, "valid_numeric_reports": len(evs),
               "duplicate_absolute_gap": summary(x["duplicate_absolute_gap"] for x in evs),
               "complement_absolute_gap": summary(x["complement_absolute_gap"] for x in evs),
               "frechet_violation": summary(x["frechet_violation"] for x in evs), "constraint_sets": {}}
        coh["exact_nonzero_gap_counts"] = {key: sum(F(x[key + "_exact"]) > 0 for x in evs)
             for key in ("duplicate_absolute_gap", "complement_absolute_gap", "frechet_violation")}
        for radius in RADII:
            coh["constraint_sets"][str(radius)] = {}
            for mode in MODES:
                sets = [e["constraint_sets"][str(radius)][mode] for e in evs]
                ok = [s for s in sets if s["status"] == "feasible"]
                coh["constraint_sets"][str(radius)][mode] = {
                    "planned": n, "feasible": len(ok), "infeasible": len(sets) - len(ok), "unavailable": n - len(sets),
                    "exact_decimal_failures_within_LP_tolerance": sum(s.get("failure_within_LP_numeric_tolerance", False) for s in sets),
                    "mean_state_probability_width": summary(s["mean_state_probability_width"] for s in ok)}
        coh["single_event_scores"] = {eid: {metric: summary(e["single_events"][eid][metric] for e in evs)
            for metric in ("realized_brier", "posterior_expected_brier", "posterior_squared_error")} for eid in EVENT_STATES}
        out["event_coherence"][view] = coh
        comparisons = [r["independent_report_comparison"][view] for r in rows if view in r["independent_report_comparison"]]
        out["independent_report_comparison"][view] = {"planned": n, "comparable": len(comparisons),
            "absolute_difference": {eid: summary(c["event_absolute_differences"][eid] for c in comparisons) for eid in EVENT_STATES},
            "J_satisfies_E": {str(radius): {mode: {
                 "exact_membership_comparable_n": sum(c["direct_joint_satisfies_events"][str(radius)][mode] is not None for c in comparisons),
                 "exact_contained_n": sum(c["direct_joint_satisfies_events"][str(radius)][mode] is True for c in comparisons),
                 "membership_status_counts": dict(Counter(c["membership_status"][str(radius)][mode] for c in comparisons)),
                 "tolerance_agreement_n_not_membership": sum(c["tolerance_agreement_not_membership"][str(radius)][mode] for c in comparisons),
                 "tolerance_agreement_denominator": len(comparisons)}
                 for mode in MODES} for radius in RADII}}
        joint_records = [r for r in rows if f"joint_{view}" in r["reports"]]
        out["raw_zero_probability_counts"][view] = {
            "planned_cases": n, "event_report_cases": len(evs),
            "events": {eid: {"zero_probability_n": sum(e["single_events"][eid]["reported"] == 0 for e in evs),
                              "one_probability_n": sum(e["single_events"][eid]["reported"] == 1 for e in evs)} for eid in EVENT_STATES},
            "joint_report_cases": len(joint_records), "joint_planned_components": 4 * n,
            "joint_available_components": 4 * len(joint_records),
            "joint_zero_components": sum(p == 0 for r in joint_records for p in r["reports"][f"joint_{view}"]),
            "joint_zero_truth_mass_cases": sum(r["reports"][f"joint_{view}"][r["oracle"]["truth_index"]] == 0 for r in joint_records),
            "note": "Original zero support is unchanged by positive-mass decimal normalization; smoothing is excluded here"}
        out["event_bins"][view] = {}
        for eid in EVENT_STATES:
            bins = []
            for k in range(4):
                entries = [e["single_events"][eid] for e in evs
                           if min(3, int(e["single_events"][eid]["reported"] * 4)) == k]
                bins.append({"lower": k / 4, "upper": (k + 1) / 4, "upper_inclusive": k == 3,
                             "n": len(entries), **{f"mean_{key}": avg(e[key] for e in entries) for key in ("reported", "actual", "oracle")}})
            out["event_bins"][view][eid] = bins
    for radius in RADII:
        modes = {}
        for mode in MODES:
            bs = [r["paired_event_intervals"][str(radius)][mode] for r in rows]
            feasible = [b for b in bs if b["status"] == "identified_set"]
            finite = [b for b in feasible if math.isfinite(b["lower_bits"]) and math.isfinite(b["upper_bits"])]
            widths = [b["upper_bits"] - b["lower_bits"] for b in finite]
            modes[mode] = {"planned": n, "status_counts": dict(Counter(b["status"] for b in bs)),
                "finite_interval_n": len(finite), "infinite_endpoint_n": len(feasible) - len(finite),
                "finite_only_width_bits": summary(widths),
                "all_planned_mean_width_bits": avg(widths) if len(finite) == n else math.nan,
                "identified_positive_n": sum(b["lower_bits"] > 0 for b in feasible),
                "identified_negative_n": sum(b["upper_bits"] < 0 for b in feasible),
                "contains_zero_n": sum(b["lower_bits"] <= 0 <= b["upper_bits"] for b in feasible),
                "independent_J_comparable": sum(b.get("independent_J_gain_containment") is not None for b in feasible),
                "independent_J_contained": sum(b.get("independent_J_gain_containment") is True for b in feasible),
                "independent_J_comparison_status_counts": dict(Counter(b.get("independent_J_gain_comparison_status", "independent_J_unavailable") for b in feasible))}
        out["paired_intervals"][str(radius)] = modes
    for pipeline in ("direct_joint", "canonical_event_MJ"):
        out["joint_scores"][pipeline] = {}
        for view in ("self", "full"):
            records = [r["joint_scores"][pipeline][view] for r in rows if view in r["joint_scores"][pipeline]]
            out["joint_scores"][pipeline][view] = {"planned": n, "scorable": len(records), "unavailable": n - len(records),
                "by_epsilon": {str(e): {key: summary(x[str(e)][key] for x in records) for key in (
                    "realized_log_loss_bits", "posterior_kl_regret_bits", "realized_brier", "posterior_expected_brier",
                    "posterior_brier_regret", "map_correct")} for e in EPSILONS}}
        pairs = [r["paired_scores"][pipeline] for r in rows if pipeline in r["paired_scores"]]
        out["paired_scores"][pipeline] = {"planned": n, "scorable": len(pairs), "unavailable": n - len(pairs),
            "by_epsilon": {str(e): {key: summary(x[str(e)][key] for x in pairs) for key in (
                "realized_log_gain_bits", "conditional_expected_log_gain_under_p1_bits", "self_cross_term_under_p1_bits",
                "full_posterior_kl_bits", "decomposition_residual_bits", "undefined_zero_over_zero_states", "zero_self_mass_states")}
                for e in EPSILONS}}
    return out


def audit_freeze(root, filename="FREEZE.json"):
    if filename == "FREEZE.json":
        return verify_formal_freeze(root, CODE)
    if filename != "PREPARATION_MANIFEST.json":
        raise ValueError("Only the registered preparation or formal-freeze audit is supported")
    return verify_preparation(root, CODE)["audit"]


def audit_stage(root, stage, dispatches):
    raw, execution = audit_execution(root, stage, dispatches)
    failures = execution["audit_failures"]
    parsed, errors, warnings, corrections = parse_predictions(raw, stage)
    if failures:
        parsed = {}
        cid_errors = {cid: errors[cid] + failures for cid in stage["case_ids"]}
    else:
        cid_errors = errors
    return parsed, {**execution, "planned_records": len(stage["case_ids"]),
        "case_errors": cid_errors, "warnings": warnings, "numeric_usable": len(parsed),
        "decimal_mass_corrections": corrections}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--split", choices=("dev", "test"), required=True)
    ap.add_argument("--public-output", type=Path, help="Optional aggregate-only local report after execution audit")
    args = ap.parse_args()
    root = args.root.resolve()
    if not (root / "FREEZE.json").is_file():
        preparation_audit = audit_freeze(root, "PREPARATION_MANIFEST.json")
        already = load_json(root / "dispatches.json")["records"]
        result = {"schema": VERSION, "split": args.split,
                  "status": "invalid_execution_before_freeze" if already else "not_frozen_not_executed",
                  "actual_dispatch_records": len(already), "actual_scored_prediction_records": 0,
                  "preparation_audit": preparation_audit}
        dump(root / "evaluation" / f"STATUS_{args.split}.json", result)
        print(json.dumps(result, ensure_ascii=False))
        return
    freeze_audit = audit_freeze(root)
    plan = load_json(root / "DISPATCH_PLAN.json")
    stages = [s for s in plan["stages"] if s["split"] == args.split]
    dispatches = load_json(root / "dispatches.json")["records"]
    actual = [d for d in dispatches if d.get("stage_id") in {s["stage_id"] for s in stages}]
    if not actual:
        result = {"schema": VERSION, "split": args.split, "status": "not_executed", "actual_readers": 0,
                  "actual_scored_prediction_records": 0, "freeze_audit": freeze_audit,
                  "orphan_output_files": sum((root / s["reader_directory_relative"] / "predictions.json").exists() for s in stages)}
        dump(root / "evaluation" / f"STATUS_{args.split}.json", result)
        print(json.dumps(result, ensure_ascii=False))
        return
    # The frozen oracle's floating representation is evaluator-generated; raw
    # reader JSON alone requires Decimal preservation for exact report meaning.
    oracle = json.loads((root / "oracle.json").read_text())
    items = [i for i in oracle["items"] if i["split"] == args.split]
    supplied = {i["case_id"]: {} for i in items}
    audits = []
    for stage in stages:
        parsed, audit = audit_stage(root, stage, dispatches)
        audits.append(audit)
        for cid, value in parsed.items():
            supplied[cid][f"{stage['report']}_{stage['view']}"] = value
    details = [analyze_case(item, supplied[item["case_id"]]) for item in items]
    result = {"schema": VERSION, "split": args.split,
        "status": "numeric_records_complete_with_access_unverified" if all(len(r["reports"]) == 4 for r in details) else "numeric_records_incomplete_or_failed_with_access_unverified",
        "planned_initial_readers": len(stages), "actual_dispatch_records": len(actual),
        "actual_unique_dispatch_identities": len({d.get("agent_id") for d in actual if d.get("agent_id")}),
        "planned_prediction_records": len(items) * 4,
        "numeric_usable_records_with_parent_artifact_binding": sum(len(r["reports"]) for r in details),
        "freeze_audit": freeze_audit, "population_oracle": oracle["population"],
        "execution_failure_counts": dict(Counter(f for a in audits for f in a["audit_failures"])),
        "case_failure_counts": dict(Counter(f for a in audits for errors in a["case_errors"].values() for f in errors)),
        "unexpected_row_warning_counts": dict(Counter(w for a in audits for w in a["warnings"])),
        "registered_decimal_mass_normalizations": sum(len(a["decimal_mass_corrections"]) for a in audits),
        "execution_evidence": {
            "parent_spawn_binding_counts": dict(Counter(a["dispatch_evidence_level"] for a in audits)),
            "artifact_binding_counts": dict(Counter(a["artifact_binding"] for a in audits)),
            "reader_access_manifest_check_counts": dict(Counter(a["reader_access_manifest_check"] for a in audits)),
            "tool_log_availability": "unavailable", "independent_file_access_audit": "not_performed",
            "access_unverified_stages": sum(a["access_unverified"] for a in audits),
            "access_unverified_numeric_records": sum(a["numeric_usable"] for a in audits if a["access_unverified"]),
            "recorded_transport_continuations": sum(a.get("transport", {}).get("recorded_transport_continuations", 0) for a in audits),
            "initial_transport_failure_stages": sum(any(not s["complete"] for s in (a.get("transport", {}).get("initial_transport_states") or {}).values()) for a in audits),
            "provider_identity_and_usage_authentication": "unavailable_unless_separately_returned"},
        "all_planned": aggregate(details),
        "by_fixed_batch": {str(b): aggregate([r for r in details if r["batch"] == b]) for b in sorted({r["batch"] for r in details})},
        "by_attribution": {g: aggregate([r for r in details if r["attribution"] == g]) for g in ("target", "other")},
        "scope": "One artificial four-state language generator; no general natural-language calibration or original-metric claim"}
    dump(root / "evaluation" / f"DETAILS_{args.split}.json", {"stage_audits": audits, "cases": details})
    dump(root / "evaluation" / f"AGGREGATE_{args.split}.json", result)
    if args.public_output:
        dump(args.public_output, result)
    print(json.dumps({"status": result["status"], "split": args.split,
                      "planned": result["planned_prediction_records"], "usable": result["numeric_usable_records_with_parent_artifact_binding"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
