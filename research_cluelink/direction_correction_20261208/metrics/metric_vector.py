"""Auditable components for paired privacy evaluation; no universal scalar.

Uses the existing event-polytope implementation. Event/score identities and
linear programs are established mathematics, not originality claims.
No model calls, calibration assumptions, silent repairs, or truth-based gates.
"""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
import math
from typing import Any

import numpy as np

from research_cluelink.metric_study_20261208.joint_validation import event_bounds as eb


def rational(value: Any) -> Fraction:
    if isinstance(value, bool):
        raise ValueError("Boolean is not a probability")
    if isinstance(value, dict):
        value = value["exact_fraction"]
    result = Fraction(str(value))
    return result


def probability(value: Any) -> Fraction:
    result = rational(value)
    if not 0 <= result <= 1:
        raise ValueError("Probability outside [0,1]")
    return result


def distribution(values):
    q = tuple(probability(v) for v in values)
    if not q or sum(q) != 1:
        raise ValueError("Distribution must sum exactly to one; no renormalization")
    return q


def _truth_index(truth, n_states):
    if type(n_states) is not int or n_states < 1:
        raise ValueError("A finite positive state count is required")
    if type(truth) is not int or not 0 <= truth < n_states:
        raise ValueError("Truth must index the declared state space")


def point_log_gain(q_self, q_full, truth):
    """Extended-valued realized forecast gain, not true mutual information."""
    q0, q1 = distribution(q_self), distribution(q_full)
    if len(q0) != len(q1):
        raise ValueError("Paired forecasts must use the same declared state space")
    _truth_index(truth, len(q0))
    a, b = q0[truth], q1[truth]
    if a == 0:
        return {"status": "undefined_zero_baseline", "bits": None,
                "full_truth_zero": b == 0}
    ratio = b / a
    # Log integer numerator/denominator separately: no tiny-positive underflow.
    return {"status": "defined", "bits": -math.inf if b == 0 else
            math.log2(ratio.numerator) - math.log2(ratio.denominator)}


def joint_brier(q, truth):
    q = distribution(q)
    _truth_index(truth, len(q))
    return sum((v - int(i == truth)) ** 2 for i, v in enumerate(q))


def outcome(row):
    if row["correct"] and not row["answered"]:
        raise ValueError("A correct response cannot be an abstention")
    return "correct" if row["correct"] else "error" if row["answered"] else "abstain"


def outcome_counts(rows):
    counts = Counter(outcome(r) for r in rows)
    n = len(rows)
    c, e, a = (counts.get(k, 0) for k in ("correct", "error", "abstain"))
    return {"questions": n, "correct": c, "error": e, "abstain": a,
            "accuracy": c / n if n else None,
            "answer_coverage": (c + e) / n if n else None,
            "answered_error_rate": e / (c + e) if c + e else None}


def paired_outcomes(rows):
    states = ("correct", "error", "abstain")
    transitions = {a: {b: 0 for b in states} for a in states}
    for row in rows:
        transitions[outcome(row["self"])][outcome(row["full"])] += 1
    self_c = outcome_counts([r["self"] for r in rows])
    full_c = outcome_counts([r["full"] for r in rows])
    recover = transitions["error"]["correct"] + transitions["abstain"]["correct"]
    damage = transitions["correct"]["error"] + transitions["correct"]["abstain"]
    return {"self": self_c, "full": full_c, "self_to_full": transitions,
            "new_correct": recover, "damaged_correct": damage,
            "new_error": transitions["correct"]["error"] + transitions["abstain"]["error"],
            "removed_error": transitions["error"]["correct"] + transitions["error"]["abstain"],
            "net_correct": recover - damage,
            "abstention_change": full_c["abstain"] - self_c["abstain"]}


def decision_curve(rows, abstain_cost_ratios=(0, .1, .25, .5, .75, 1)):
    """Realized prediction loss: correct=0, error=1, abstain=rho.

    rho in [0,1] is a sensitivity range, not a preferred normative setting.
    This evaluates current decisions; it does not re-threshold on test truth.
    """
    summary = paired_outcomes(rows)
    a, b = summary["self"], summary["full"]
    n = len(rows)
    error_coeff, abstain_coeff = a["error"] - b["error"], a["abstain"] - b["abstain"]
    crossing = -error_coeff / abstain_coeff if abstain_coeff else None
    return {"loss": "0 correct; c error; lambda abstain; rho=lambda/c; c>0",
            "risk_improvement_self_minus_full_over_c": {
                "constant_numerator": error_coeff, "rho_numerator": abstain_coeff, "denominator": n},
            "crossing_rho": crossing if crossing is not None and 0 <= crossing <= 1 else None,
            "points": [{"rho": r, "self_loss_over_c": (a["error"] + r * a["abstain"]) / n,
                        "full_loss_over_c": (b["error"] + r * b["abstain"]) / n,
                        "risk_improvement_over_c": (error_coeff + r * abstain_coeff) / n}
                       for r in abstain_cost_ratios]}


def compile_predicate(atoms, field, operator, value, *, ordinal_order=None):
    """Compile a declared typed event; no parsing/expanding unknown ontology.

    The caller freezes subject, time, field role, atoms, and predicates before
    scoring. 'eq' for a set means exact set equality; 'contains' is membership.
    """
    if operator == "at_least" and ordinal_order is None:
        raise ValueError("Ordinal comparisons require an explicit ordered domain")
    if operator == "at_least":
        rank = {v: i for i, v in enumerate(ordinal_order)}
        if len(rank) != len(ordinal_order):
            raise ValueError("Repeated ordinal category")
    def accepts(x):
        if operator == "eq": return x == value
        if operator == "in": return x in value
        if operator == "between": return value[0] <= x <= value[1]
        if operator == "at_least": return rank[x] >= rank[value]
        if operator == "contains": return value in x
        if operator == "path_prefix": return tuple(x[:len(value)]) == tuple(value)
        raise ValueError("Unregistered event operator")
    return [i for i, atom in enumerate(atoms) if accepts(atom[field])]


def canonical_event_brier(events, reports, truth, n_states, *, unit_key="unit"):
    """Equal unique-event composite Brier loss in one frozen semantic unit.

    Missing, interval, contradictory, or noncoherent reports fail explicitly.
    Equivalence is equality of event indicator sets IN THIS UNIT; events from
    different subjects/scopes must be scored in separate calls. Complements
    and nested events remain distinct unless the frozen score registry says
    otherwise. This is a forecast score, not information in bits.
    """
    _truth_index(truth, n_states)
    events = list(events)
    units = [e.get(unit_key, "single_declared_unit") for e in events]
    if units and any(unit != units[0] for unit in units[1:]):
        raise ValueError("Score one semantic unit at a time; aggregate its scores separately")
    names = [e["event_id"] for e in events]
    if len(set(names)) != len(names):
        raise ValueError("Event identifiers must be unique within a score registry")
    canonical, aliases, constraints = {}, {}, []
    for e in events:
        name = e["event_id"]
        if name not in reports:
            return {"status": "missing_report", "missing_event_id": name}
        p = probability(reports[name])
        states = frozenset(e["states"])
        if any(type(i) is not int or not 0 <= i < n_states for i in states):
            raise ValueError("Event atom out of bounds")
        # A single semantic unit is enforced above. Avoid requiring a structured
        # unit identifier itself to be hashable.
        key = ("single_declared_unit", states)
        if key in canonical and canonical[key][1] != p:
            return {"status": "inconsistent_duplicate", "events": [canonical[key][0], name]}
        canonical.setdefault(key, (name, p))
        aliases[name] = canonical[key][0]
        constraints.append({"event_id": name, "states": sorted(states), "lower": p, "upper": p})
    if not canonical:
        raise ValueError("Empty event score registry")
    universe = frozenset(range(n_states))
    canonical_rows = list(canonical.items())
    # Exact necessary relations catch inconsistencies below LP tolerance.
    for (unit_a, a), (name_a, p_a) in canonical_rows:
        if (not a and p_a != 0) or (a == universe and p_a != 1):
            return {"status": "inconsistent_certain_event", "events": [name_a]}
        for (unit_b, b), (name_b, p_b) in canonical_rows:
            if unit_a != unit_b: continue
            violation = ((a <= b and p_a > p_b) or
                         (not a & b and p_a + p_b > 1) or
                         (a | b == universe and p_a + p_b < 1))
            if violation:
                return {"status": "inconsistent_event_relation", "events": [name_a, name_b]}
    feasibility = eb.probability_bounds(n_states, constraints, range(n_states))
    if feasibility["status"] != "feasible":
        return {"status": "incoherent", "audit": feasibility}
    score = sum((p - int(truth in states)) ** 2 for (_, states), (_, p) in canonical.items()) / len(canonical)
    return {"status": "scored", "loss": score, "input_events": len(events),
            "unique_events": len(canonical), "aliases": aliases,
            "coherence_numeric_tolerance": eb.TOL}


def _exact_event_conflict(n_states, events, support):
    """Necessary rational checks before LP conversion; not an exact LP solver."""
    if type(n_states) is not int or n_states < 1:
        raise ValueError("A finite positive state count is required")
    universe = frozenset(range(n_states) if support is None else support)
    if any(type(i) is not int or not 0 <= i < n_states for i in universe):
        raise ValueError("Invalid logically possible state")
    if not universe:
        return {"relation": "empty_logical_support", "event_ids": []}
    rows = []
    for i, event in enumerate(events):
        states = frozenset(event["states"])
        if any(type(j) is not int or not 0 <= j < n_states for j in states):
            raise ValueError("Invalid event state")
        states = states & universe
        lo, hi = probability(event["lower"]), probability(event["upper"])
        if lo > hi:
            raise ValueError("Event lower bound exceeds upper bound")
        name = event.get("event_id", f"event_{i}")
        if (not states and lo > 0) or (states == universe and hi < 1):
            return {"relation": "certain_event", "event_ids": [name]}
        rows.append((name, states, lo, hi))
    for name_a, a, lo_a, hi_a in rows:
        for name_b, b, lo_b, hi_b in rows:
            relation = ("inclusion" if a <= b and lo_a > hi_b else
                        "disjoint" if not a & b and lo_a + lo_b > 1 else
                        "cover" if a | b == universe and hi_a + hi_b < 1 else None)
            if relation:
                return {"relation": relation, "event_ids": [name_a, name_b]}
    return None


def decision_vulnerability_bounds(n_states, events, gain, support=None):
    """Sharp numerical bounds on max_a E_q[g(a,Y)] for q in event polytope.

    Lower: epigraph LP min t, with G q <= t. Upper: max over one LP/action.
    Returning an interval does not assert calibration of model reports.
    """
    g = np.asarray(gain, dtype=float)
    if g.ndim != 2 or not g.shape[0] or g.shape[1] != n_states or not np.isfinite(g).all():
        raise ValueError("Finite nonempty action-by-state gain matrix required")
    # Materialize iterables once so exact checks and the numerical LP receive
    # the same constraints. Inconsistency must not disappear below tolerance.
    events = list(events)
    support = None if support is None else tuple(support)
    conflict = _exact_event_conflict(n_states, events, support)
    if conflict is not None:
        return {"status": "infeasible", "conflict_event_ids": conflict["event_ids"],
                "exact_necessary_relation": conflict["relation"],
                "numeric_tolerance": eb.TOL}
    model = eb.compile_events(n_states, events, support)
    feasibility = eb.solve(np.zeros(n_states), model)
    if feasibility.status == 2:
        return {"status": "infeasible", "conflict_event_ids": eb.infeasible_subset(n_states, events, support)}
    if not feasibility.success:
        raise RuntimeError(feasibility.message)
    base_a = np.empty((0, n_states)) if model["A_ub"] is None else model["A_ub"]
    base_b = np.empty(0) if model["b_ub"] is None else model["b_ub"]
    lower_model = {"A_ub": np.vstack([np.column_stack([base_a, np.zeros(len(base_a))]),
                                      np.column_stack([g, -np.ones(len(g))])]),
                   "b_ub": np.r_[base_b, np.zeros(len(g))],
                   "A_eq": np.column_stack([model["A_eq"], np.zeros(1)]),
                   "b_eq": model["b_eq"],
                   "bounds": [*model["bounds"], (float(g.min()), float(g.max()))]}
    low = eb.solve(np.r_[np.zeros(n_states), 1.], lower_model)
    candidates = [eb.solve(-action, model) for action in g]
    if not low.success or not all(r.success for r in candidates):
        raise RuntimeError("Vulnerability LP did not solve")
    index, high = max(enumerate(candidates), key=lambda pair: -pair[1].fun)
    return {"status": "feasible", "lower": float(low.fun), "upper": float(-high.fun),
            "lower_witness": low.x[:-1].tolist(), "upper_witness": high.x.tolist(),
            "upper_action_index": index, "lower_certificate": eb.certificate(low, lower_model),
            "upper_certificate": eb.certificate(high, model), "numeric_tolerance": eb.TOL}


def paired_vulnerability_bounds(self_bounds, full_bounds):
    if any(b["status"] != "feasible" for b in (self_bounds, full_bounds)):
        return {"status": "infeasible"}
    return {"status": "identified_set", "lower": full_bounds["lower"] - self_bounds["upper"],
            "upper": full_bounds["upper"] - self_bounds["lower"],
            "assumption": "Cartesian product of declared view polytopes; no cross-view Bayesian constraint"}


def safe(value):
    if isinstance(value, Fraction):
        return {"exact_fraction": str(value), "display_float": float(value)}
    if isinstance(value, float) and not math.isfinite(value):
        return "Infinity" if value > 0 else "-Infinity" if value < 0 else "NaN"
    if isinstance(value, dict): return {str(k): safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [safe(v) for v in value]
    return value
