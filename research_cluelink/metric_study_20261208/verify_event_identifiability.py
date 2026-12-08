"""Finite mathematical checks; no model calls or private experimental data."""
from __future__ import annotations

import hashlib
import itertools
import json
from pathlib import Path

from event_identifiability import inspect_interface
from joint_validation.event_bounds import probability_bounds


def main():
    prior = [0.1, 0.2, 0.3, 0.4]  # Instrument fixture, not a sampled study.
    events = [[i for i in range(4) if mask & (1 << i)]
              for mask in range(1, 15)]
    checked = 0
    designs = 0
    for size in range(4):
        for selected in itertools.combinations(events, size):
            design = inspect_interface(4, selected)
            reports = [{"event_id": str(j), "states": states,
                        "lower": sum(prior[i] for i in states),
                        "upper": sum(prior[i] for i in states)}
                       for j, states in enumerate(selected)]
            for row in design["coordinates"]:
                bound = probability_bounds(4, reports, [row["state"]])
                assert bound["status"] == "feasible"
                point = abs(bound["upper"] - bound["lower"]) < 1e-7
                assert point == row["identified_if_feasible"], (selected, row, bound)
                checked += 1
            designs += 1
    marginal = inspect_interface(4, [[0, 1], [0, 2]])
    repeated = inspect_interface(4, [[0, 1], [0, 2], [0, 1], [2, 3]])
    conjunction = inspect_interface(4, [[0, 1], [0, 2], [0]])
    singleton = inspect_interface(4, [[0]])
    assert marginal["augmented_rank_including_normalization"] == 3
    assert repeated["augmented_rank_including_normalization"] == 3
    assert conjunction["joint_identified_if_feasible"]
    assert [r["state"] for r in singleton["coordinates"]
            if r["identified_if_feasible"]] == [0]
    boundary_reports = [
        {"event_id": "A", "states": [0, 1], "lower": 1, "upper": 1},
        {"event_id": "B", "states": [0, 2], "lower": 0, "upper": 0},
    ]
    boundary = [probability_bounds(4, boundary_reports, [i]) for i in range(4)]
    assert [r["lower"] for r in boundary] == [0, 1, 0, 0]
    assert [r["upper"] for r in boundary] == [0, 1, 0, 0]
    assert not marginal["joint_identified_if_feasible"]
    conflicting = [
        {"event_id": "a", "states": [0], "lower": .1, "upper": .1},
        {"event_id": "b", "states": [1], "lower": .2, "upper": .2},
        {"event_id": "c", "states": [2], "lower": .3, "upper": .3},
        {"event_id": "duplicate_a", "states": [0], "lower": .2, "upper": .2},
    ]
    assert inspect_interface(4, [x["states"] for x in conflicting])["joint_identified_if_feasible"]
    assert probability_bounds(4, conflicting, [0])["status"] == "infeasible"
    base = Path(__file__).resolve().parent
    report = {
        "status": "passed",
        "instrument_only": True,
        "model_calls": 0,
        "new_profile_predictions": 0,
        "interior_event_designs_checked": designs,
        "coordinate_rank_vs_independent_lp_comparisons": checked,
        "rank_lp_mismatches": 0,
        "boundary_counterexample_retained": True,
        "full_rank_inconsistent_report_counterexample_retained": True,
        "duplicate_and_complement_do_not_raise_rank": True,
        "conjunction_identifies_four_state_joint_if_feasible": True,
        "one_target_can_be_identified_without_whole_joint": True,
        "fixture_prior": prior,
        "lp_point_width_tolerance": 1e-7,
        "rank_arithmetic": "exact rational elimination",
        "limitations": "Finite checks corroborate implementation, not a proof for all dimensions. The general proof and interior/boundary conditions are stated separately. No privacy efficacy, natural-language calibration, or population claim.",
        "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in [base / "event_identifiability.py", Path(__file__).resolve(),
                                    base / "joint_validation/event_bounds.py"]},
    }
    (base / "EVENT_IDENTIFIABILITY_CHECKS.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
