"""R1-R6 and C1-C3 prereader regression checks, explicitly instrument-only.

All execution-like data below are unit-test fixtures in deleted temporary
directories. No actual dispatch is recorded; no official reader directory,
input, output, receipt, seed, oracle or plan is modified.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import tempfile
from fractions import Fraction as F
from pathlib import Path

from execution_evidence import TRANSPORT_REPAIR_MESSAGE
from generator import make_cases
from prepare import CODE, dump, sha
from provenance import validate_final_review, verify_baseline_private
from report_io import strict_loads, ReportJSONError, snapshot_transport_state
from score import analyze_case, aggregate, parse_predictions, event_analysis, audit_stage
from validate_preparation import checks as previous_checks, audit_prepared


def fixture_execution(root, *, receipt_override=None, omit_receipt_fields=(), dispatch_time="2026-01-01T00:00:01+00:00",
                      raw_prediction=None, initial_output_missing=False, initial_receipt_missing=False,
                      add_repair=False, repair_prediction=None, primary_output_override=None,
                      observed_forbidden=None):
    """Synthetic evidence fixture, not a model call or authentic execution."""
    folder = root / "readers" / "instrument_fixture_stage"
    folder.mkdir(parents=True)
    for name in ("TASK.md", "INPUT.json", "OUTPUT_SCHEMA.json"):
        (folder / name).write_text("INSTRUMENT TEST FIXTURE ONLY\n")
    (root / "FREEZE.json").write_text(json.dumps({"instrument_test_only": True, "frozen_utc": "2026-01-01T00:00:00+00:00"}))
    message = "INSTRUMENT TEST FIXTURE ONLY; no actual model call."
    stage = {"stage_id": "instrument_fixture_stage", "case_ids": ["fixture"], "report": "joint",
             "reader_directory_relative": "readers/instrument_fixture_stage", "model": "gpt-6.1-terra",
             "reasoning_effort": "low", "fork_turns": "none", "dispatch_message": message,
             "dispatch_message_sha256": hashlib.sha256(message.encode()).hexdigest(),
             "input_sha256": sha(folder / "INPUT.json")}
    base = root / "execution" / stage["stage_id"]
    base.mkdir(parents=True)
    def put(relative, value):
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise AssertionError("Fixture writer never overwrites an existing snapshot")
        target.write_bytes(value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode())
        return relative, sha(target)
    prefix = str(base.relative_to(root))
    agent_id = "/root/instrument_fixture"
    observation = {"instrument_test_only": True, "tool": "collaboration.spawn_agent",
        "request": {"task_name": "instrument_fixture", "message": message, "model": stage["model"],
                    "reasoning_effort": "low", "fork_turns": "none"},
        "response": {"task_name": agent_id},
        "returned_agent_id": agent_id, "observed_utc": "2026-01-01T00:00:02+00:00"}
    spawn_path, spawn_sha = put(f"{prefix}/spawn_observation.json", observation)
    receipt = {key: stage[key] for key in ("stage_id", "model", "reasoning_effort", "fork_turns", "input_sha256")}
    receipt.update({"read_case_ids": ["fixture"], "tools_used": ["fixture_no_actual_tools"],
                    "files_read": ["TASK.md", "./INPUT.json", str(folder / "OUTPUT_SCHEMA.json")],
                    "additional_model_calls": 0, "paid_api_calls": 0, "provider_usage": None})
    receipt.update(receipt_override or {})
    for key in omit_receipt_fields:
        receipt.pop(key, None)
    prediction = raw_prediction if raw_prediction is not None else json.dumps({"predictions": [{"case_id": "fixture", "probabilities": [0.25] * 4}]}).encode()
    receipt_bytes = json.dumps(receipt, ensure_ascii=False).encode()
    def attempt(index, output_bytes, rec_bytes, observation_path, observation_sha):
        item = {"attempt_index": index, "same_agent_id": agent_id,
                "kind": "initial" if index == 0 else "transport_repair",
                "repair_reason": None if index == 0 else "missing_or_invalid_json_transport",
                "captured_utc": "2026-01-01T00:00:03+00:00" if index == 0 else "2026-01-01T00:00:05+00:00",
                "observation_path": observation_path, "observation_sha256": observation_sha}
        for kind, value in (("output", output_bytes), ("receipt", rec_bytes)):
            if value is None:
                item[f"{kind}_snapshot_path"] = item[f"{kind}_snapshot_sha256"] = None
            else:
                p, digest = put(f"{prefix}/attempt{index:03d}/{kind}.raw.json", value)
                item[f"{kind}_snapshot_path"], item[f"{kind}_snapshot_sha256"] = p, digest
        return item
    attempts = [attempt(0, None if initial_output_missing else prediction, None if initial_receipt_missing else receipt_bytes, spawn_path, spawn_sha)]
    if add_repair:
        followup = {"instrument_test_only": True, "tool": "collaboration.followup_task",
                    "request": {"target": agent_id, "message": TRANSPORT_REPAIR_MESSAGE},
                    "response": {"fixture_only": True}, "observed_utc": "2026-01-01T00:00:04+00:00"}
        p, digest = put(f"{prefix}/transport_observation.json", followup)
        attempts.append(attempt(1, repair_prediction if repair_prediction is not None else prediction, receipt_bytes, p, digest))
    output_index = 1 if initial_output_missing else 0
    receipt_index = 1 if initial_receipt_missing else 0
    dispatch = {**{k: stage[k] for k in ("stage_id", "model", "reasoning_effort", "fork_turns", "dispatch_message_sha256")},
        "agent_id": agent_id, "dispatched_utc": dispatch_time,
        "dispatch_evidence_level": "root_observed_tool_request_and_returned_identity",
        "tool_log_availability": "unavailable", "file_access_evidence": "reader_self_report_only",
        "independent_file_access_audit": "not_performed",
        "observed_forbidden_file_accesses": observed_forbidden or [],
        "spawn_observation_path": spawn_path, "spawn_observation_sha256": spawn_sha,
        "attempts": attempts, "primary_output_attempt_index": output_index if primary_output_override is None else primary_output_override,
        "primary_receipt_attempt_index": receipt_index,
        "original_output_sha256": attempts[output_index]["output_snapshot_sha256"] if output_index < len(attempts) else None,
        "original_receipt_sha256": attempts[receipt_index]["receipt_snapshot_sha256"] if receipt_index < len(attempts) else None}
    return stage, dispatch


def revision_checks():
    findings = {}
    with tempfile.TemporaryDirectory(prefix="natural_report_instrument_R1_") as temporary:
        root = Path(temporary)
        stage, dispatch = fixture_execution(root)
        parsed, audit = audit_stage(root, stage, [dispatch])
        assert len(parsed) == 1 and not audit["audit_failures"]
        assert audit["access_unverified"] is True
        assert audit["tool_log_availability"] == "unavailable" and audit["independent_file_access_audit"] == "not_performed"
        assert audit["reader_access_manifest_check"] == "passed_as_self_report"
        unsupported = copy.deepcopy(dispatch)
        unsupported["tool_log_availability"] = "available"
        parsed_bad, audit_bad = audit_stage(root, stage, [unsupported])
        assert not parsed_bad and "dispatch_tool_log_availability_must_state_actual_evidence_limit" in audit_bad["audit_failures"]
        legacy_claim = {**dispatch, "tool_log_audit_status": "passed"}
        parsed_legacy, audit_legacy = audit_stage(root, stage, [legacy_claim])
        assert not parsed_legacy and "obsolete_full_tool_log_audit_claim_is_not_accepted" in audit_legacy["audit_failures"]
        findings["R1"] = {"honest_unavailable_numeric_usable": len(parsed), "access_unverified": audit["access_unverified"],
                          "unsupported_complete_log_claim_rejected": True}

    item = {**make_cases("dev", "1" * 64)[0], "truth_index": 0}
    e = {"E01": 0.5, "E02": 0.5, "E03": 0.25, "E04": 0.500000000001, "E05": 0.5}
    row = analyze_case(item, {"events_self": e, "events_full": e, "joint_self": [0.25] * 4, "joint_full": [0.25] * 4})
    comparison = row["independent_report_comparison"]["self"]
    for mode in ("MD", "ALL"):
        assert row["event_analysis"]["self"]["constraint_sets"]["0.0"][mode]["status"] == "infeasible"
        assert comparison["direct_joint_satisfies_events"]["0.0"][mode] is None
        assert comparison["membership_status"]["0.0"][mode] == "not_applicable_infeasible_event_set"
        assert comparison["tolerance_agreement_not_membership"]["0.0"][mode] is True
    feasible_near = {**e, "E04": 0.5, "E02": 0.500000000001}
    feasible_row = analyze_case(item, {"events_self": feasible_near, "joint_self": [0.25] * 4})
    cp = feasible_row["independent_report_comparison"]["self"]
    assert cp["direct_joint_satisfies_events"]["0.0"]["M"] is False
    assert cp["tolerance_agreement_not_membership"]["0.0"]["M"] is True
    findings["R2"] = {"infeasible_MD_ALL_membership": "not_applicable_infeasible_event_set", "near_agreement_not_relabelled_membership": True}

    coherent_e = {**e, "E04": 0.5}
    zero = [0, 0.5, 0.5, 0]
    row = analyze_case(item, {"events_self": coherent_e, "events_full": coherent_e, "joint_self": zero, "joint_full": [0.25] * 4})
    bound = row["paired_event_intervals"]["0.0"]["M"]
    assert row["paired_scores"]["direct_joint"]["0.0"]["realized_log_gain_bits"] == float("inf")
    assert bound["upper_is_limit_not_attained_with_positive_denominator"]
    assert not bound["upper_endpoint_attainable"]
    assert bound["independent_J_gain_comparison_status"] == "not_comparable_positive_denominator_domain"
    assert bound["independent_J_gain_containment"] is None
    agg = aggregate([row])["paired_intervals"]["0.0"]["M"]
    assert agg["independent_J_comparable"] == agg["independent_J_contained"] == 0
    negative = analyze_case(item, {"events_self": coherent_e, "events_full": coherent_e, "joint_self": [0.25] * 4, "joint_full": zero})
    assert negative["paired_scores"]["direct_joint"]["0.0"]["realized_log_gain_bits"] == -float("inf")
    assert negative["paired_event_intervals"]["0.0"]["M"]["independent_J_gain_containment"] is True
    findings["R3"] = {"raw_positive_over_zero": "+infinity", "positive_domain_comparable_n": 0,
                      "positive_domain_contained_n": 0, "attainable_zero_over_positive_negative_infinity_retained": True}

    stage = {"case_ids": ["fixture"], "report": "joint"}
    boundaries = []
    for literal, expected in (("[0.99999999,0,0,0]", True), ("[1,1e-8,0,0]", True),
                              ("[0.999999989999,0,0,0]", False), ("[1,0.000000010001,0,0]", False)):
        raw = strict_loads('{"predictions":[{"case_id":"fixture","probabilities":' + literal + '}]}')
        values, errors, _, corrections = parse_predictions(raw, stage)
        assert bool(values) is expected
        if expected:
            assert sum(values["fixture"], F(0)) == 1
            assert corrections[0]["mass_gap_from_one_exact"] in ("-1/100000000", "1/100000000")
        boundaries.append({"vector": literal, "accepted": bool(values)})
    gaps = event_analysis({"E01": 0.8, "E02": 0.5, "E03": 0.4, "E04": 0.8, "E05": 0.19999999999999996}, 0, [0.25] * 4)
    assert F(gaps["complement_absolute_gap_exact"]) == F("4e-17")
    assert gaps["complement_absolute_gap"] > 0
    tiny = F("1e-1000")
    tiny_e = {"E01": tiny, "E02": F(1, 2), "E03": tiny, "E04": tiny, "E05": 1 - tiny}
    tiny_row = analyze_case(item, {"events_self": tiny_e, "events_full": tiny_e})
    assert tiny_row["paired_event_intervals"]["0.0"]["MJ"]["status"] == "identified_set"
    assert tiny_row["paired_event_intervals"]["0.0"]["MJ"]["lower_bits"] == 0
    assert tiny_row["paired_event_intervals"]["0.0"]["MJ"]["upper_bits"] == 0
    findings["R4"] = {"symmetric_decimal_boundaries": boundaries, "complement_gap_exact": gaps["complement_absolute_gap_exact"],
                      "complement_gap_display": gaps["complement_absolute_gap"], "positive_1e_minus_1000_domain_not_underflowed_to_zero": True}

    with tempfile.TemporaryDirectory(prefix="natural_report_instrument_R5_") as temporary:
        root = Path(temporary)
        stage, dispatch = fixture_execution(root, receipt_override={"files_read": ["../oracle.json"],
            "additional_model_calls": False, "paid_api_calls": False}, omit_receipt_fields=["provider_usage"], dispatch_time="NOT_A_TIMESTAMP")
        values, audit = audit_stage(root, stage, [dispatch])
        assert not values
        required = {"dispatch_timestamp_invalid", "self_reported_forbidden_task_data_file_access",
                    "receipt_required_field_missing:provider_usage", "receipt_additional_model_calls_must_be_integer_zero_not_bool",
                    "receipt_paid_api_calls_must_be_integer_zero_not_bool"}
        assert required.issubset(set(audit["audit_failures"]))
        findings["R5"] = {"all_review_counterexample_failures_detected": True, "required_detected_failures": sorted(required)}
    with tempfile.TemporaryDirectory(prefix="natural_report_instrument_R5_time_") as temporary:
        root = Path(temporary)
        stage, dispatch = fixture_execution(root, dispatch_time="2025-12-31T23:59:59+00:00", observed_forbidden=["a forbidden task-data file actually observed by parent"])
        values, audit = audit_stage(root, stage, [dispatch])
        assert not values and "dispatch_precedes_formal_freeze" in audit["audit_failures"]
        assert "parent_observed_forbidden_file_access" in audit["audit_failures"]

    duplicate = b'{"predictions":[{"case_id":"fixture","probabilities":[1,0,0,0],"probabilities":[0.25,0.25,0.25,0.25]}]}'
    for text in (duplicate.decode(), '{"predictions":[{"case_id":"fixture","event_probabilities":{"E01":0.5,"E01":0.7}}]}'):
        try:
            strict_loads(text)
            raise AssertionError("Duplicate JSON key was silently accepted")
        except ReportJSONError as exc:
            assert exc.kind == "duplicate_json_key"
    extra_top = {"predictions": [{"case_id": "fixture", "probabilities": [0.25] * 4}], "extra": True}
    values, errors, _, _ = parse_predictions(extra_top, stage)
    assert not values and "unexpected_top_level_fields" in errors["fixture"]
    extra_row = {"predictions": [{"case_id": "fixture", "probabilities": [0.25] * 4, "extra": True}]}
    values, errors, _, _ = parse_predictions(extra_row, stage)
    assert not values and "unexpected_or_missing_row_fields" in errors["fixture"]
    with tempfile.TemporaryDirectory(prefix="natural_report_instrument_R6_") as temporary:
        root = Path(temporary)
        stage, dispatch = fixture_execution(root, raw_prediction=duplicate)
        values, audit = audit_stage(root, stage, [dispatch])
        assert not values and "prediction_duplicate_json_key" in audit["audit_failures"]
        assert audit["transport"]["initial_transport_states"]["output"]["complete"] is True
        assert audit["transport"]["initial_transport_states"]["output"]["repair_eligible"] is False
    findings["R6"] = {"duplicate_probability_and_event_keys_rejected": True, "extra_top_and_row_fields_rejected": True,
                      "complete_but_ambiguous_JSON_cannot_be_replaced_as_transport_repair": True}

    edge_e = {"E01": 0, "E02": 0, "E03": 0, "E04": 0, "E05": 1}
    edge = analyze_case(item, {"events_self": edge_e, "joint_self": zero, "joint_full": [0.25] * 4})
    counts = aggregate([edge])["raw_zero_probability_counts"]
    assert counts["self"]["events"]["E01"]["zero_probability_n"] == 1
    assert counts["self"]["events"]["E05"]["one_probability_n"] == 1
    assert counts["self"]["joint_zero_components"] == 2 and counts["self"]["joint_zero_truth_mass_cases"] == 1
    assert counts["full"]["joint_zero_components"] == 0
    findings["C1"] = {"raw_event_zero_one_and_joint_zero_support_counts_preserved": True}

    with tempfile.TemporaryDirectory(prefix="natural_report_instrument_C2_ok_") as temporary:
        root = Path(temporary)
        stage, dispatch = fixture_execution(root, initial_output_missing=True, add_repair=True)
        values, audit = audit_stage(root, stage, [dispatch])
        assert len(values) == 1 and not audit["audit_failures"]
        assert audit["transport"]["primary_output_attempt_index"] == 1 and audit["transport"]["primary_receipt_attempt_index"] == 0
        assert audit["transport"]["recorded_transport_continuations"] == 1
    with tempfile.TemporaryDirectory(prefix="natural_report_instrument_C2_bad_") as temporary:
        root = Path(temporary)
        replacement = b'{"predictions":[{"case_id":"fixture","probabilities":[1,0,0,0]}]}'
        stage, dispatch = fixture_execution(root, add_repair=True, repair_prediction=replacement, primary_output_override=1)
        values, audit = audit_stage(root, stage, [dispatch])
        assert not values
        required = {"semantic_retry_after_complete_first_snapshots_forbidden", "first_complete_output_snapshot_was_rewritten", "output_primary_is_not_first_complete_snapshot"}
        assert required.issubset(set(audit["audit_failures"]))
    findings["C2"] = {"one_transport_completion_after_missing_output_allowed": True,
                       "first_complete_snapshot_and_unchanged_other_file_enforced": True,
                       "second_semantic_answer_cannot_replace_primary": True}

    with tempfile.TemporaryDirectory(prefix="natural_report_instrument_C3_") as temporary:
        root = Path(temporary)
        (root / "PREPARATION_MANIFEST.json").write_text('{"instrument_fixture_only":true}\n')
        binding = {"source_sha256": {"fixture.py": "fixture_source_digest"}, "pointer": {"revision_sha256": "fixture_revision_digest"}}
        review = {"verdict": "revise", "created_utc": "2026-01-01T00:00:00+00:00", "resolved_issue_ids": [f"R{k}" for k in range(1, 7)],
                  "reviewed_snapshot": {"source_sha256": binding["source_sha256"], "source_revision_sha256": "fixture_revision_digest",
                                        "prepared_manifest_sha256": sha(root / "PREPARATION_MANIFEST.json")}}
        path = root / "fixture_review_only.json"
        path.write_text(json.dumps(review))
        try:
            validate_final_review(root, path, binding)
            raise AssertionError("A revise verdict allowed formal freeze")
        except ValueError:
            pass
        review["verdict"] = "pass"
        review["reviewed_snapshot"]["source_revision_sha256"] = "wrong_revision"
        path.write_text(json.dumps(review))
        try:
            validate_final_review(root, path, binding)
            raise AssertionError("An unrelated pass review allowed formal freeze")
        except ValueError:
            pass
    findings["C3"] = {"revise_verdict_and_wrong_revision_pass_rejected": True, "no_formal_study_freeze_created": True}
    return findings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path)
    ap.add_argument("--private-output", type=Path)
    args = ap.parse_args()
    existing = previous_checks()
    findings = revision_checks()
    result = {"schema": "natural-report-prereader-revision-checks-v1", "status": "all_prereader_revision_checks_passed",
              "instrument_test_only": True, "actual_reader_calls": 0, "official_reader_predictions_written": 0,
              "official_dispatch_records_written": 0, "formal_study_freeze_created": False,
              "existing_checks_passed": len(existing), "existing_checks": existing,
              "revision_groups_passed": len(findings), "revision_findings": findings}
    dump(CODE / "REVISION_INSTRUMENT_CHECKS.json", result)
    if args.private_output:
        dump(args.private_output, result)
    if args.root:
        verify_baseline_private(args.root.resolve())
        audit = audit_prepared(args.root.resolve())
        dump(args.root / "REVISION_PREPARATION_AUDIT.json", {"instrument_test_only": True, "audit": audit})
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
