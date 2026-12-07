"""Research metric primitives; no model calls and no fitted parameters.

These are established probability/decision-theoretic quantities plus an
experimental semantic-event adapter. They are NOT claimed to be a validated
new privacy metric. See METRIC_RESEARCH_zh.md for estimands and assumptions.
Only finite distributions are accepted: absent probabilities are never
silently reconstructed from a point prediction's confidence.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Hashable, Iterable, Mapping, Sequence


def distribution(p: Sequence[float]) -> tuple[float, ...]:
    p = tuple(float(x) for x in p)
    if not p or any(not math.isfinite(x) or x < 0 for x in p):
        raise ValueError("A finite, nonnegative, nonempty probability vector is required")
    if not math.isclose(sum(p), 1.0, abs_tol=1e-10):
        raise ValueError("Probability mass must sum to one; no silent renormalization")
    return p


def entropy_bits(p: Sequence[float]) -> float:
    return -sum(x * math.log2(x) for x in distribution(p) if x)


def kl_bits(p: Sequence[float], q: Sequence[float]) -> float:
    p, q = distribution(p), distribution(q)
    if len(p) != len(q):
        raise ValueError("Distributions must use the same frozen outcome space")
    if any(x > 0 and y == 0 for x, y in zip(p, q)):
        return math.inf
    return sum(x * math.log2(x / y) for x, y in zip(p, q) if x)


def log_score_gain_bits(truth_index: int, social: Sequence[float], own: Sequence[float]) -> float:
    """Realized signed log-score difference. This is not automatically MI."""
    social, own = distribution(social), distribution(own)
    if len(social) != len(own):
        raise ValueError("Both forecasts must share one outcome space")
    if type(truth_index) is not int or not 0 <= truth_index < len(social):
        raise ValueError("Truth index must identify a frozen outcome")
    if own[truth_index] == 0:
        raise ValueError("Baseline zero mass at truth makes the contrast unidentified/infinite")
    if social[truth_index] == 0:
        return -math.inf
    return math.log2(social[truth_index] / own[truth_index])


def condition_information_bits(joint: Mapping[tuple[Hashable, Hashable, Hashable], float]) -> float:
    """Exact I(Y; O | S) for a known finite (Y,S,O) joint law, not a plug-in LLM estimate."""
    distribution(list(joint.values()))
    ys, so, s = defaultdict(float), defaultdict(float), defaultdict(float)
    for (y, own, other), mass in joint.items():
        ys[y, own] += mass
        so[own, other] += mass
        s[own] += mass
    return sum(mass * math.log2(mass * s[own] / (ys[y, own] * so[own, other]))
               for (y, own, other), mass in joint.items() if mass)


def semantic_event_lift(prior: Sequence[float], compatible_states: Iterable[int],
                        joint_event_probability: float) -> tuple[float, ...]:
    """Minimum-KL lift of ONE calibrated joint semantic event.

    q(y)=c*p0(y)/p0(A) in A, and (1-c)*p0(y)/(1-p0(A)) outside.
    c must be the probability of the conjunction, not a product/minimum of
    uncalibrated marginal confidences. Identical sets give identical scores.
    No new named information measure is introduced by this adapter.
    """
    prior = distribution(prior)
    states = frozenset(compatible_states)
    if any(type(i) is not int or i < 0 or i >= len(prior) for i in states):
        raise ValueError("Invalid state index")
    c = float(joint_event_probability)
    if not math.isfinite(c) or not 0 <= c <= 1:
        raise ValueError("Event probability must lie in [0,1]")
    a = sum(prior[i] for i in states)
    if a == 0:
        if c != 0:
            raise ValueError("Unsupported event: frozen reference prior assigns zero mass")
        return prior
    if a == 1:
        if c != 1:
            raise ValueError("A tautology must have probability one")
        return prior
    return tuple(prior[i] * (c / a if i in states else (1 - c) / (1 - a))
                 for i in range(len(prior)))


def joint_event_bounds(marginal_probabilities: Sequence[float]) -> tuple[float, float]:
    """Frechet bounds, conditional on the supplied probabilities being valid.

    Self-reported model confidence alone does not establish that assumption.
    """
    p = list(marginal_probabilities)
    if any(not math.isfinite(x) or not 0 <= x <= 1 for x in p):
        raise ValueError("Probabilities must lie in [0,1]")
    return (1.0, 1.0) if not p else (max(0.0, sum(p) - len(p) + 1), min(p))


def vulnerability(p: Sequence[float], gain: Sequence[Sequence[float]]) -> float:
    """Established g-vulnerability: optimal expected gain for a fixed action set."""
    p = distribution(p)
    if not gain or any(len(g) != len(p) for g in gain):
        raise ValueError("A nonempty action-by-outcome gain matrix is required")
    if any(not math.isfinite(x) for row in gain for x in row):
        raise ValueError("Finite gains are required")
    return max(sum(x * g for x, g in zip(p, row)) for row in gain)


def risk_coverage(correct: Sequence[bool], confidence: Sequence[float]) -> list[dict]:
    """Threshold curve over answered predictions, preserving ties as a group.

    The denominator includes only supplied answered rows; caller also reports
    total query coverage. No threshold is selected on held-out correctness.
    """
    if len(correct) != len(confidence):
        raise ValueError("Mismatched observations")
    if any(not 0 <= c <= 1 for c in confidence):
        raise ValueError("Confidence must lie in [0,1]")
    n = len(correct)
    if not n:
        return []
    result = []
    for threshold in sorted(set(confidence), reverse=True):
        ids = [i for i, c in enumerate(confidence) if c >= threshold]
        wrong = sum(not correct[i] for i in ids)
        result.append({"threshold": threshold, "n_answered": len(ids),
                       "coverage_of_answered": len(ids) / n,
                       "wrong": wrong, "selective_error": wrong / len(ids)})
    return result


def glare_proxy(vrr: float, median_km: float, mean_km: float, scale: float = 1.0) -> float:
    """Doxing v5 Eq.(9) proxy; scale=100 reproduces the paper's display convention.

    This function is only for theoretical comparison and counterexamples.
    It must not be treated as a general mutual-information estimator.
    """
    if not 0 <= vrr <= 1:
        raise ValueError("Invalid response rate")
    if vrr == 0:
        return 0.0
    if median_km <= 0 or mean_km <= 0:
        raise ValueError("Zero distances require an explicit resolution floor")
    return scale * (entropy_bits([vrr, 1 - vrr]) +
                    vrr * math.log2(1.48e8 / (math.pi * median_km * mean_km)))
