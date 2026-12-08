"""Exact-rank diagnostics for a finite event-report interface.

This is standard finite linear algebra / probabilistic logic, not a novel
privacy measure. It diagnoses the design matrix, not the coherence of reports
or their calibration. Necessity of the rank criterion assumes a feasible
distribution positive on the declared support.
"""
from __future__ import annotations

from fractions import Fraction


def exact_rank(rows):
    if not rows:
        return 0
    width = len(rows[0])
    if any(len(row) != width for row in rows):
        raise ValueError("Ragged matrix")
    a = [[Fraction(v) for v in row] for row in rows]
    rank = 0
    for column in range(width):
        pivot = next((i for i in range(rank, len(a)) if a[i][column]), None)
        if pivot is None:
            continue
        a[rank], a[pivot] = a[pivot], a[rank]
        scale = a[rank][column]
        a[rank] = [v / scale for v in a[rank]]
        for i in range(rank + 1, len(a)):
            scale = a[i][column]
            if scale:
                a[i] = [x - scale * y for x, y in zip(a[i], a[rank])]
        rank += 1
        if rank == len(a):
            break
    return rank


def inspect_interface(state_count, events, support=None):
    """Return design identifiability; never manufacture a posterior.

    ``support`` must be specified independently of model wins and observed
    hidden labels. Duplicate and complement events can be intentional probes.
    """
    if type(state_count) is not int or state_count < 1:
        raise ValueError("Positive finite state count required")
    active = list(range(state_count)) if support is None else list(support)
    if not active or len(active) != len(set(active)) or any(
        type(i) is not int or not 0 <= i < state_count for i in active
    ):
        raise ValueError("Invalid declared support")
    active.sort()
    event_sets = []
    for event in events:
        states = set(event)
        if any(type(i) is not int or not 0 <= i < state_count for i in states):
            raise ValueError("Event outside state space")
        event_sets.append(states)
    matrix = [[1] * len(active)] + [
        [int(i in states) for i in active] for states in event_sets
    ]
    rank = exact_rank(matrix)
    rows = []
    for i in active:
        coordinate = [int(j == i) for j in active]
        rows.append({"state": i, "identified_if_feasible":
                     exact_rank(matrix + [coordinate]) == rank})
    return {
        "state_count": state_count,
        "declared_support": active,
        "event_count": len(event_sets),
        "augmented_rank_including_normalization": rank,
        "interior_affine_dimension": len(active) - rank,
        "joint_identified_if_feasible": rank == len(active),
        "coordinates": rows,
        "coherence_of_actual_reports_checked": False,
        "calibration_checked": False,
        "interpretation": (
            "Row-space membership is sufficient for point identification when "
            "reports are feasible. It is also necessary when a feasible "
            "distribution is positive on the declared support. Boundary zeros "
            "may identify additional coordinates; rank deficiency alone does "
            "not establish non-identification there."
        ),
    }
