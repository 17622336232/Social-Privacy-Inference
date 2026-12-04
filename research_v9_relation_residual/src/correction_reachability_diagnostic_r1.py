"""Post-hoc label-aware ceiling for a FIXED one-proposal convex mixture.

This is an oracle diagnostic, never a predictor, fit criterion or measured
model result. It accepts a known category index solely to ask whether some
real-valued alpha in [0, 1] could make that category a maximizer of
(1-alpha)*baseline + alpha*proposal. Ties count as reachable even when the
study scorer would break them against the truth, giving a generous upper
bound. Different rows may choose different oracle alphas, with no precision,
information, learnability or shared-parameter restriction. It is therefore
not an attainable performance estimate or an information-theoretic ceiling
for other proposal families. Fractions represent the supplied binary floats
exactly; no alpha-grid discretization is used.
"""
from fractions import Fraction
import math


def named_category_reachability(baseline, proposal, true_index):
    if len(baseline) != len(proposal) or not baseline:
        raise ValueError("Aligned nonempty probability vectors required")
    if isinstance(true_index, bool) or not isinstance(true_index, int) or not 0 <= true_index < len(baseline):
        raise ValueError("Known index outside the supplied public domain")
    for vector in (baseline, proposal):
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 for v in vector):
            raise ValueError("Finite nonnegative probabilities required")
        if abs(sum(vector) - 1.0) > 1e-6:
            raise ValueError("Complete normalized distributions required")
    b = [Fraction(v) for v in baseline]
    r = [Fraction(v) for v in proposal]
    d = [right - left for left, right in zip(b, r)]
    lower, upper = Fraction(0), Fraction(1)
    for j in range(len(b)):
        intercept = b[true_index] - b[j]
        slope = d[true_index] - d[j]
        # Every competing category imposes one linear inequality.
        if slope > 0:
            lower = max(lower, -intercept / slope)
        elif slope < 0:
            upper = min(upper, -intercept / slope)
        elif intercept < 0:
            return {"reachable_with_ties": False, "closed_interval": None}
        if lower > upper:
            return {"reachable_with_ties": False, "closed_interval": None}
    return {"reachable_with_ties": True, "closed_interval": [str(lower), str(upper)]}
