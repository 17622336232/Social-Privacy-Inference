"""Falsification-oriented instrument checks; zero model/reader calls.

Synthetic predictions exist only in memory and are labelled fixtures. Prepared
experiment payloads are reconstructed in a temporary directory, never replaced.
"""
from __future__ import annotations

import argparse
import inspect
import json
import math
import tempfile
from fractions import Fraction as F
from pathlib import Path

from generator import (VERSION, EVENT_STATES, channel_law, posterior, population_information,
                       render, make_cases, reader_case)
from prepare import CODE, sha, dump, payloads, write_payloads
from score import (analyze_case, aggregate, parse_predictions, event_analysis,
                   paired_score, one_joint_score, probability_bounds,
                   independent_logratio_bounds, audit_freeze)


def close(a, b, tolerance=1e-8):
    assert abs(a - b) <= tolerance, (a, b)


def as_events(q):
    # Instrument fixture ONLY; actual E reader reports are never filled by J.
    a, b, c = (round(math.fsum(q[k] for k in EVENT_STATES[eid]), 12) for eid in ("E01", "E02", "E03"))
    return {"E01": a, "E02": b, "E03": c, "E04": a, "E05": round(1 - a, 12)}


def checks():
    done = []
    law = channel_law()
    assert sum(law.values()) == 1 and len(law) == 64
    assert all(x > 0 for x in law.values())
    done.append("exact_joint_law_normalized_full_support_64_atoms")

    info = population_information()
    close(info["exact_channel_cmi_by_attribution"]["other"], 0.0)
    assert info["exact_channel_cmi_bits"] > 0
    for s in range(2):
        p0 = posterior(s)
        assert sum(p0) == 1 and all(p > 0 for p in p0)
        for zs in range(2):
            for zd in range(2):
                assert posterior(s, (0, zs, zd)) == p0
                assert sum(posterior(s, (1, zs, zd))) == 1
    done.append("exact_posteriors_and_non_target_null_channel")

    assert "y" not in inspect.signature(render).parameters
    for split in ("dev", "test"):
        fulls, selfs = set(), set()
        for s in range(2):
            for gate in range(2):
                for zs in range(2):
                    for zd in range(2):
                        public = render("fixture", split, 1, s, gate, zs, zd)
                        fulls.add(json.dumps(public, ensure_ascii=False, sort_keys=True))
                        selfs.add(json.dumps(public["self_posts"], ensure_ascii=False, sort_keys=True))
        assert len(fulls) == 16 and len(selfs) == 2
    done.append("rendering_injective_in_observations_and_not_private_truth")

    # Known seed is solely a reproducible instrument fixture, unrelated to
    # either private study seed. These are not reader predictions.
    fixture = make_cases("dev", "1" * 64)
    assert fixture == make_cases("dev", "1" * 64)
    for item in fixture:
        es, ef = reader_case(item, "self", "events"), reader_case(item, "full", "events")
        js, jf = reader_case(item, "self", "joint"), reader_case(item, "full", "joint")
        assert es["posts"] == js["posts"] == ef["posts"][:2]
        assert ef["posts"] == jf["posts"]
        assert [q["event_id"] for q in es["questions"]] == list(EVENT_STATES)
        assert "truth_index" not in es and "posterior_self" not in es
    done.append("deterministic_fixture_public_view_and_event_order_alignment")

    oracle_rows = []
    for item in fixture[:2]:
        q0, q1 = item["posterior_self"], item["posterior_full"]
        supplied = {"joint_self": q0, "joint_full": q1,
                    "events_self": as_events(q0), "events_full": as_events(q1)}
        row = analyze_case(item, supplied)
        oracle_rows.append(row)
        close(row["paired_scores"]["direct_joint"]["0.0"]["conditional_expected_log_gain_under_p1_bits"], item["oracle_local_kl_bits"])
        close(row["paired_scores"]["direct_joint"]["0.0"]["decomposition_residual_bits"], 0)
        for view in ("self", "full"):
            close(row["joint_scores"]["direct_joint"][view]["0.0"]["posterior_kl_regret_bits"], 0)
            assert row["event_analysis"][view]["constraint_sets"]["0.0"]["ALL"]["status"] == "feasible"
            # The fixture rounds E to 12 decimals: approximate agreement is
            # distinct from exact membership in the declared event set.
            assert row["independent_report_comparison"][view]["tolerance_agreement_not_membership"]["0.0"]["ALL"]
    done.append("oracle_fixture_decomposition_and_coherent_actual_interface")

    margins = [{"event_id": "A", "states": [0, 1], "lower": 0.5, "upper": 0.5},
               {"event_id": "B", "states": [0, 2], "lower": 0.5, "upper": 0.5}]
    bound = probability_bounds(4, margins, [0])
    close(bound["lower"], 0)
    close(bound["upper"], 0.5)
    ratios = independent_logratio_bounds(bound, bound)
    assert ratios["lower_bits"] == -math.inf and ratios["upper_bits"] == math.inf
    done.append("marginal_ambiguity_and_unbounded_log_ratio_preserved")

    tiny = event_analysis({"E01": 1e-12, "E02": 0.5, "E03": 1e-12, "E04": 1e-12, "E05": 0.999999999999}, 0, [0.25] * 4)
    assert tiny["constraint_sets"]["0.0"]["MJ"]["truth_probability_bound"]["lower"] == 1e-12
    assert tiny["canonical_MJ_joint"][0] == F("1e-12")
    assert math.isfinite(one_joint_score(tiny["canonical_MJ_joint"], [0.25] * 4, 0, 0)["realized_log_loss_bits"])
    done.append("tiny_positive_primary_mass_is_not_rounded_to_zero_by_LP_tolerance")

    raw = {"E01": 0.5, "E02": 0.5, "E03": 0.1, "E04": 0.7, "E05": 0.5}
    bad_alias = event_analysis(raw, 0, [0.25] * 4)
    assert bad_alias["constraint_sets"]["0.0"]["MJ"]["status"] == "feasible"
    assert bad_alias["constraint_sets"]["0.0"]["MD"]["status"] == "infeasible"
    assert bad_alias["constraint_sets"]["0.02"]["ALL"]["status"] == "infeasible"
    done.append("independently_inconsistent_synonym_is_not_averaged_or_dropped")

    bad_and = event_analysis({**raw, "E03": 0.9, "E04": 0.5}, 0, [0.25] * 4)
    assert bad_and["constraint_sets"]["0.0"]["MJ"]["status"] == "infeasible"
    assert "canonical_MJ_joint" not in bad_and
    close(bad_and["frechet_violation"], 0.4)
    done.append("infeasible_conjunction_has_no_fabricated_joint_prediction")

    bad_complement = event_analysis({**raw, "E04": 0.5, "E05": 0.1}, 0, [0.25] * 4)
    assert bad_complement["constraint_sets"]["0.0"]["ALL"]["status"] == "infeasible"
    close(bad_complement["complement_absolute_gap"], 0.4)
    done.append("complement_inconsistency_retained")

    near = event_analysis({**raw, "E04": 0.505}, 0, [0.25] * 4)
    assert near["constraint_sets"]["0.0"]["MD"]["status"] == "infeasible"
    assert near["constraint_sets"]["0.005"]["MD"]["status"] == "feasible"
    assert near["constraint_sets"]["0.02"]["MD"]["status"] == "feasible"
    done.append("declared_error_bands_are_separate_sensitivity_not_repair")

    base_zero = {"status": "feasible", "lower": 0.0, "upper": 0.0}
    full_positive = {"status": "feasible", "lower": 0.1, "upper": 0.3}
    assert independent_logratio_bounds(base_zero, full_positive)["status"] == "no_positive_baseline_mass"
    item = fixture[0]
    q0, q1 = [0.0, 1.0, 0.0, 0.0], [0.25] * 4
    zero_score = one_joint_score(q0, item["posterior_self"], 0, 0)
    assert zero_score["realized_log_loss_bits"] == math.inf
    assert zero_score["posterior_kl_regret_bits"] == math.inf
    score = paired_score(q0, q1, {**item, "truth_index": 0}, 0)
    assert score["realized_log_gain_bits"] == math.inf
    double_zero = paired_score(q0, q0, {**item, "truth_index": 0}, 0)
    assert math.isnan(double_zero["realized_log_gain_bits"])
    assert math.isnan(double_zero["conditional_expected_log_gain_under_p1_bits"])
    assert math.isfinite(one_joint_score(q0, item["posterior_self"], 0, 1e-6)["realized_log_loss_bits"])
    done.append("zero_support_infinities_undefined_and_smoothing_separately_kept")

    cid = item["case_id"]
    stage = {"case_ids": [cid], "report": "joint"}
    valid, errors, _, corrections = parse_predictions({"predictions": [{"case_id": cid, "probabilities": [0.2] * 4}]}, stage)
    assert not valid and errors[cid] == ["joint_mass_outside_tolerance"]
    goodrow = {"case_id": cid, "probabilities": [0.25] * 4}
    valid, errors, _, _ = parse_predictions({"predictions": [goodrow, goodrow]}, stage)
    assert not valid and "duplicate_case_id" in errors[cid]
    valid, errors, _, _ = parse_predictions({"predictions": []}, stage)
    assert not valid and "missing_case" in errors[cid]
    valid, errors, _, _ = parse_predictions({"predictions": [{"case_id": cid, "probabilities": [True, 0, 0, 0]}]}, stage)
    assert not valid and errors[cid] == ["nonfinite_or_out_of_range_probability"]
    done.append("invalid_missing_duplicate_boolean_probability_failures_keep_denominator")

    row = analyze_case(item, {"joint_self": [0.25] * 4, "joint_full": [0.25] * 4,
        "events_self": {"E01": 0.8, "E02": 0.7, "E03": 0.6, "E04": 0.8, "E05": 0.2},
        "events_full": {"E01": 0.8, "E02": 0.7, "E03": 0.6, "E04": 0.8, "E05": 0.2}})
    assert not row["independent_report_comparison"]["self"]["direct_joint_satisfies_events"]["0.0"]["ALL"]
    close(row["independent_report_comparison"]["self"]["event_absolute_differences"]["E03"], 0.35)
    done.append("independent_E_and_J_disagreement_is_observable_not_tautological")

    missing = analyze_case(fixture[1], {})
    aggregated = aggregate([row, missing])
    assert aggregated["planned_cases"] == 2
    assert aggregated["availability"]["joint_full"]["failed_or_missing"] == 1
    assert aggregated["paired_intervals"]["0.0"]["MJ"]["status_counts"]["unavailable_report"] == 1
    assert aggregated["paired_scores"]["direct_joint"]["unavailable"] == 1
    done.append("aggregate_counts_missing_worlds_and_does_not_make_finite_only_overall_mean")
    return done


def audit_prepared(root):
    manifest_name = "FREEZE.json" if (root / "FREEZE.json").exists() else "PREPARATION_MANIFEST.json"
    audit = audit_freeze(root, manifest_name)
    seed = json.loads((root / "seed.json").read_text())["seeds"]
    payload, stages = payloads(seed)
    with tempfile.TemporaryDirectory(prefix="natural_report_rebuild_") as temporary:
        target = Path(temporary)
        write_payloads(target, payload)
        mismatches = [relative for relative in payload if sha(root / relative) != sha(target / relative)]
        assert not mismatches, mismatches
    forbidden = {"truth_index", "posterior_self", "posterior_full", "observations", "attribution_target", "seeds", "private_seed"}
    def check_keys(value):
        if isinstance(value, dict):
            assert not forbidden.intersection(value)
            for child in value.values():
                check_keys(child)
        elif isinstance(value, list):
            for child in value:
                check_keys(child)
    for relative, data in payload.items():
        if relative.endswith("INPUT.json"):
            check_keys(data)
    records = json.loads((root / "dispatches.json").read_text())["records"]
    return {**audit, "reconstructed_payloads": len(payload), "byte_identical": True,
            "reader_inputs_no_truth_or_oracle_fields": True, "prepared_reader_jobs": len(stages),
            "actual_dispatch_records": len(records),
            "formal_freeze_created": (root / "FREEZE.json").exists(),
            "original_prediction_files": sum((root / s["reader_directory_relative"] / "predictions.json").is_file() for s in stages)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path)
    args = ap.parse_args()
    done = checks()
    result = {"schema": VERSION, "status": "instrument_checks_only_not_reader_results",
              "instrument_model_calls": 0, "test_fixture_predictions_written_to_reader_directories": 0,
              "checks_passed": len(done), "checks": done}
    if args.root:
        result["prepared_data_audit"] = audit_prepared(args.root.resolve())
        dump(args.root / "PREPARATION_AUDIT.json", result)
    dump(CODE / "INSTRUMENT_CHECKS.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
