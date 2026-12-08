"""Offline RR1/RR2/C2 checks and regressions; every execution is explicit MOCK.

No model or agent is called. Execution-like files exist only in deleted temporary
directories. Prior official instrument results are never rewritten. Optional
--root is a read-only audit of the prepared study after its revision is bound.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import tempfile
from fractions import Fraction as F
from pathlib import Path

# Import the preparation entry point before score inserts the shared LP path.
from prepare import CODE, sha
from validate_preparation import checks as original_checks, audit_prepared
from validate_revision import revision_checks, fixture_execution
from execution_evidence import CAPTURE_SCOPE
from generator import make_cases
from provenance import (append_source_revision, validate_final_review,
                        verify_preparation, write_new)
from report_io import load_json, strict_loads, ReportJSONError, safe
from score import analyze_case, aggregate, audit_stage, parse_predictions


def reject_value_error(fn):
    try:
        fn()
    except ValueError as exc:
        return str(exc)
    raise AssertionError("MOCK invalid evidence unexpectedly accepted")


def rr1_checks():
    item = {**make_cases("dev", "1" * 64)[0], "truth_index": 0}
    e = {"E01": F(1, 2), "E02": F(1, 2), "E03": F(1, 4), "E04": F(1, 2), "E05": F(1, 2)}
    zero_e = {"E01": 0, "E02": F(1, 2), "E03": 0, "E04": 0, "E05": 1}
    bounded_e = {"E01": F(9, 10), "E02": F(9, 10), "E03": F(81, 100), "E04": F(9, 10), "E05": F(1, 10)}
    uniform, zero_q = [F(1, 4)] * 4, [0, F(1, 2), F(1, 2), 0]
    small_q = [F(1, 1024), F(1023, 3072), F(1023, 3072), F(1023, 3072)]
    cases = [
        ("RR1_exact_counterexample_finite_gain_outside_zero_ratio_set", e, zero_e, uniform, uniform, 0.0, False, 1, 0),
        ("zero_numerator_attains_negative_infinity", e, zero_e, uniform, zero_q, -math.inf, True, 1, 1),
        ("zero_denominator_positive_numerator_stays_outside_domain", e, zero_e, zero_q, uniform, math.inf, None, 0, 0),
        ("zero_over_zero_stays_undefined_outside_domain", e, zero_e, zero_q, zero_q, math.nan, None, 0, 0),
        ("positive_full_upper_zero_self_lower_remains_unbounded", e, e, small_q, uniform, 8.0, True, 1, 1),
        ("positive_self_lower_retains_finite_upper", bounded_e, e, uniform, uniform, 0.0, False, 1, 0),
        ("no_positive_self_mass_has_no_comparison", zero_e, e, uniform, uniform, 0.0, None, 0, 0),
    ]
    out = {}
    for name, e0, e1, q0, q1, expected_gain, contained, comparable_n, contained_n in cases:
        row = analyze_case(item, {"events_self": e0, "events_full": e1, "joint_self": q0, "joint_full": q1})
        gain = row["paired_scores"]["direct_joint"]["0.0"]["realized_log_gain_bits"]
        assert (math.isnan(gain) and math.isnan(expected_gain)) or gain == expected_gain, name
        bound = row["paired_event_intervals"]["0.0"]["M"]
        agg = aggregate([row])["paired_intervals"]["0.0"]["M"]
        assert bound.get("independent_J_gain_containment") is contained, name
        assert (agg["independent_J_comparable"], agg["independent_J_contained"]) == (comparable_n, contained_n), name
        if name.startswith("RR1_") or name == "zero_numerator_attains_negative_infinity":
            assert bound["lower_bits"] == bound["upper_bits"] == -math.inf
            assert bound["lower_endpoint_attainable"] and bound["upper_endpoint_attainable"]
        if name == "positive_full_upper_zero_self_lower_remains_unbounded":
            assert bound["upper_bits"] == math.inf and not bound["upper_endpoint_attainable"]
        out[name] = {"raw_gain_bits": gain, "M_interval": bound,
                     "comparable": agg["independent_J_comparable"], "contained": agg["independent_J_contained"]}
    return out


def replace_spawn_mock(root, dispatch, mutate):
    """Create new adversarial MOCK observation bytes; keep original fixture."""
    observation = load_json(root / dispatch["spawn_observation_path"])
    mutate(observation, dispatch)
    path = root / "execution" / dispatch["stage_id"] / "modified_mock_spawn_observation.json"
    write_new(path, observation)
    dispatch["spawn_observation_path"] = str(path.relative_to(root))
    dispatch["spawn_observation_sha256"] = sha(path)
    dispatch["attempts"][0]["observation_path"] = dispatch["spawn_observation_path"]
    dispatch["attempts"][0]["observation_sha256"] = dispatch["spawn_observation_sha256"]


def rr2_checks():
    def no_change(o, d):
        pass
    def nested_identity(o, d):
        identity = "/root/mock_parent/instrument_fixture"
        o["response"]["task_name"] = o["returned_agent_id"] = d["agent_id"] = identity
        for attempt in d["attempts"]:
            attempt["same_agent_id"] = identity
    def dispatch_mismatch(o, d):
        d["agent_id"] = "/root/mock_other_agent"
        d["attempts"][0]["same_agent_id"] = d["agent_id"]
    cases = [
        ("valid_actual_response_shape", no_change, None),
        ("valid_nested_canonical_path_matches_requested_leaf", nested_identity, None),
        ("RR2_actual_canonical_identity_differs", lambda o, d: o["response"].update(task_name="/root/mock_different_agent"), "parent_returned_identity_not_bound"),
        ("RR2_literal_rereview_mock_counterexample", lambda o, d: o["response"].update(task_name="/root/MOCK_DIFFERENT_AGENT"), "parent_returned_identity_not_bound"),
        ("response_absent", lambda o, d: o.pop("response"), "parent_spawn_response_missing_or_invalid_object"),
        ("response_empty_object", lambda o, d: o.update(response={}), "parent_spawn_response_task_name_missing_or_invalid"),
        ("response_null", lambda o, d: o.update(response=None), "parent_spawn_response_missing_or_invalid_object"),
        ("response_string", lambda o, d: o.update(response="{}"), "parent_spawn_response_missing_or_invalid_object"),
        ("unrecognized_wrapper", lambda o, d: o.update(response={"result": {"task_name": d["agent_id"]}}), "parent_spawn_response_task_name_missing_or_invalid"),
        ("response_has_other_identity_field_only", lambda o, d: o.update(response={"agent_id": d["agent_id"]}), "parent_spawn_response_task_name_missing_or_invalid"),
        ("noncanonical_response_leaf", lambda o, d: o["response"].update(task_name="instrument_fixture"), "parent_spawn_response_task_name_missing_or_invalid"),
        ("empty_response_task_name", lambda o, d: o["response"].update(task_name=""), "parent_spawn_response_task_name_missing_or_invalid"),
        ("extracted_identity_mismatch", lambda o, d: o.update(returned_agent_id="/root/mock_other_agent"), "parent_returned_identity_not_bound"),
        ("dispatch_identity_mismatch", dispatch_mismatch, "parent_returned_identity_not_bound"),
        ("requested_leaf_mismatch", lambda o, d: o["request"].update(task_name="mock_other_leaf"), "returned_task_path_does_not_match_requested_leaf"),
        ("empty_entire_observation", lambda o, d: o.clear(), "parent_returned_identity_not_bound"),
    ]
    out = {}
    for name, mutate, expected in cases:
        with tempfile.TemporaryDirectory(prefix="MOCK_natural_RR2_") as temporary:
            root = Path(temporary)
            stage, dispatch = fixture_execution(root)
            replace_spawn_mock(root, dispatch, mutate)
            values, audit = audit_stage(root, stage, [dispatch])
            if expected is None:
                assert len(values) == 1 and audit["audit_failures"] == [], (name, audit)
                assert audit["observed_response_task_name"] == dispatch["agent_id"]
            else:
                assert not values and expected in audit["audit_failures"], (name, audit)
            out[name] = {"numeric_usable": len(values), "failures": audit["audit_failures"],
                         "observed_response_task_name": audit.get("observed_response_task_name"),
                         "access_unverified": audit["access_unverified"]}
    with tempfile.TemporaryDirectory(prefix="MOCK_natural_RR2_reuse_") as temporary:
        root = Path(temporary)
        stage, dispatch = fixture_execution(root)
        other_stage = "mock_other_initial_stage"
        other_observation = load_json(root / dispatch["spawn_observation_path"])
        other_observation["returned_agent_id"] = "/root/mock_claimed_different_agent"
        other_path = root / "execution" / other_stage / "spawn_observation.json"
        write_new(other_path, other_observation)
        other = {"stage_id": other_stage, "agent_id": other_observation["returned_agent_id"],
                 "spawn_observation_path": str(other_path.relative_to(root)), "spawn_observation_sha256": sha(other_path)}
        values, audit = audit_stage(root, stage, [dispatch, other])
        assert not values and "observed_response_identity_reused_across_initial_stages" in audit["audit_failures"]
        assert "reader_identity_reused_across_initial_stages" not in audit["audit_failures"]
        out["actual_response_identity_reuse_with_distinct_claimed_ids"] = {
            "numeric_usable": len(values), "failures": audit["audit_failures"],
            "reuse": audit["observed_response_identity_reuse_other_stages"]}
    return out


def previous_independent_checks():
    """Recheck the 39 previously passing independent cases, using real shape."""
    output = {}
    receipt_cases = [
        ("valid_limited_evidence", {}, None),
        ("missing_provider_usage", {"omit_receipt_fields": ["provider_usage"]}, "receipt_required_field_missing:provider_usage"),
        ("usage_without_tool_evidence", {"receipt_override": {"provider_usage": {"tokens": 1}}}, "unavailable_provider_usage_must_be_explicit_null"),
        ("bool_additional_calls", {"receipt_override": {"additional_model_calls": False}}, "receipt_additional_model_calls_must_be_integer_zero_not_bool"),
        ("bool_paid_calls", {"receipt_override": {"paid_api_calls": False}}, "receipt_paid_api_calls_must_be_integer_zero_not_bool"),
        ("forbidden_path", {"receipt_override": {"files_read": ["../oracle.json"]}}, "self_reported_forbidden_task_data_file_access"),
        ("required_file_omitted", {"receipt_override": {"files_read": ["TASK.md", "INPUT.json"]}}, "self_report_missing_required_TASK_INPUT_SCHEMA_read"),
        ("non_string_tools", {"receipt_override": {"tools_used": [1]}}, "receipt_tools_used_must_be_string_list"),
        ("non_string_files", {"receipt_override": {"files_read": [1]}}, "receipt_files_read_must_be_string_list"),
        ("invalid_timestamp", {"dispatch_time": "NOT_ISO"}, "dispatch_timestamp_invalid"),
        ("timezone_missing", {"dispatch_time": "2026-01-01T00:00:01"}, "dispatch_timestamp_invalid"),
        ("before_freeze", {"dispatch_time": "2025-12-31T23:59:59+00:00"}, "dispatch_precedes_formal_freeze"),
        ("parent_observed_forbidden", {"observed_forbidden": ["MOCK forbidden access actually recorded"]}, "parent_observed_forbidden_file_access"),
        ("duplicate_case_ids", {"receipt_override": {"read_case_ids": ["fixture", "fixture"]}}, "complete_case_reading_not_self_reported"),
    ]
    receipt_results = {}
    for name, kwargs, expected in receipt_cases:
        with tempfile.TemporaryDirectory(prefix="MOCK_natural_receipt_") as temporary:
            root = Path(temporary)
            stage, dispatch = fixture_execution(root, **kwargs)
            values, audit = audit_stage(root, stage, [dispatch])
            assert bool(values) is (expected is None), (name, audit)
            assert (not audit["audit_failures"]) if expected is None else expected in audit["audit_failures"], name
            receipt_results[name] = {"numeric_usable": len(values), "failures": audit["audit_failures"]}
    output["receipt_and_time"] = receipt_results

    good = b'{"predictions":[{"case_id":"fixture","probabilities":[0.25,0.25,0.25,0.25]}]}'
    changed = b'{"predictions":[{"case_id":"fixture","probabilities":[1,0,0,0]}]}'
    bad_schema = b'{"predictions":[],"extra":true}'
    duplicate = b'{"predictions":[],"predictions":[]}'
    attempts = [
        ("missing_output_one_completion", {"initial_output_missing": True, "add_repair": True}, None),
        ("missing_receipt_unchanged_prediction", {"initial_receipt_missing": True, "add_repair": True}, None),
        ("noop_retry_after_complete", {"add_repair": True}, "semantic_retry_after_complete_first_snapshots_forbidden"),
        ("prediction_changed_while_repairing_receipt", {"initial_receipt_missing": True, "add_repair": True, "repair_prediction": changed}, "first_complete_output_snapshot_was_rewritten"),
        ("schema_failure_cannot_be_replaced", {"raw_prediction": bad_schema, "add_repair": True, "repair_prediction": good}, "semantic_retry_after_complete_first_snapshots_forbidden"),
        ("duplicate_keys_cannot_be_replaced", {"raw_prediction": duplicate, "add_repair": True}, "semantic_retry_after_complete_first_snapshots_forbidden"),
        ("three_attempts", {"initial_output_missing": True, "add_repair": True}, "initial_plus_at_most_one_transport_attempt_required"),
        ("repair_identity_changed", {"initial_output_missing": True, "add_repair": True}, "transport_attempt_changed_reader_identity"),
        ("primary_not_first_complete", {"initial_output_missing": True, "add_repair": True, "primary_output_override": 0}, "output_primary_is_not_first_complete_snapshot"),
        ("truncated_output_completion", {"raw_prediction": b'{"predictions":[', "add_repair": True, "repair_prediction": good}, None),
    ]
    attempt_results = {}
    for name, kwargs, expected in attempts:
        with tempfile.TemporaryDirectory(prefix="MOCK_natural_attempt_") as temporary:
            root = Path(temporary)
            stage, dispatch = fixture_execution(root, **kwargs)
            if name == "three_attempts":
                dispatch["attempts"].append(copy.deepcopy(dispatch["attempts"][-1]))
            if name == "repair_identity_changed":
                dispatch["attempts"][1]["same_agent_id"] = "/root/mock_changed_identity"
            if name == "truncated_output_completion":
                dispatch["primary_output_attempt_index"] = 1
                dispatch["original_output_sha256"] = dispatch["attempts"][1]["output_snapshot_sha256"]
            values, audit = audit_stage(root, stage, [dispatch])
            assert bool(values) is (expected is None), (name, audit)
            assert (not audit["audit_failures"]) if expected is None else expected in audit["audit_failures"], (name, audit)
            assert audit["snapshot_evidence_scope"] == CAPTURE_SCOPE
            if name != "three_attempts":
                assert audit["transport"]["evidence_scope"] == CAPTURE_SCOPE
                assert "recorded parent-captured attempts" in audit["transport"]["selection_rule"]
                assert "overwritten before parent capture" in audit["transport"]["unobserved_history"]
            attempt_results[name] = {"numeric_usable": len(values), "failures": audit["audit_failures"],
                                     "snapshot_evidence_scope": audit["snapshot_evidence_scope"]}
    output["recorded_parent_attempts_and_C2_scope"] = attempt_results

    with tempfile.TemporaryDirectory(prefix="MOCK_natural_review_gate_") as temporary:
        root = Path(temporary)
        write_new(root / "PREPARATION_MANIFEST.json", {"MOCK": True})
        binding = {"source_sha256": {"mock.py": "mock_source"}, "pointer": {"revision_sha256": "mock_revision"}}
        base = {"MOCK": True, "verdict": "pass", "created_utc": "2026-01-01T00:00:00+00:00",
                "resolved_issue_ids": [f"R{k}" for k in range(1, 7)],
                "reviewed_snapshot": {"source_sha256": binding["source_sha256"], "source_revision_sha256": "mock_revision",
                                      "prepared_manifest_sha256": sha(root / "PREPARATION_MANIFEST.json")}}
        cases = [("matching_MOCK", lambda r: None), ("revise", lambda r: r.update(verdict="revise")),
                 ("wrong_source", lambda r: r["reviewed_snapshot"].update(source_sha256={})),
                 ("wrong_revision", lambda r: r["reviewed_snapshot"].update(source_revision_sha256="wrong")),
                 ("wrong_manifest", lambda r: r["reviewed_snapshot"].update(prepared_manifest_sha256="wrong")),
                 ("missing_R6", lambda r: r["resolved_issue_ids"].remove("R6")),
                 ("timestamp_without_timezone", lambda r: r.update(created_utc="2026-01-01T00:00:00"))]
        gate_results = {}
        for name, mutate in cases:
            review = copy.deepcopy(base); mutate(review)
            path = root / (name + ".json"); write_new(path, review)
            error = None
            if name == "matching_MOCK":
                validate_final_review(root, path, binding)
            else:
                error = reject_value_error(lambda: validate_final_review(root, path, binding))
            gate_results[name] = {"accepted": error is None, "error": error}
        output["previous_review_gate"] = gate_results

    schemas = {}
    for name, text, kind in [("duplicate_event_key", '{"E01":0.5,"E01":0.7}', "duplicate_json_key"),
                             ("NaN", '{"a":NaN}', "non_json_numeric_constant"),
                             ("Infinity", '{"a":Infinity}', "non_json_numeric_constant")]:
        try:
            strict_loads(text)
            raise AssertionError(name)
        except ReportJSONError as exc:
            assert exc.kind == kind
            schemas[name] = kind
    raw = {"predictions": [{"case_id": "fixture", "event_probabilities": {f"E{k:02d}": 0.5 for k in range(1, 7)}}]}
    values, errors, _, _ = parse_predictions(raw, {"case_ids": ["fixture"], "report": "events"})
    assert not values and "event_set_missing_or_unexpected" in errors["fixture"]
    schemas["extra_event_key"] = errors
    output["strict_schema"] = schemas
    masses = []
    for literal, expected in [("[0.99999999,0,0,0]", True), ("[1,1e-8,0,0]", True),
                              ("[0.999999989999,0,0,0]", False), ("[1,0.000000010001,0,0]", False)]:
        raw = strict_loads('{"predictions":[{"case_id":"fixture","probabilities":' + literal + '}]}')
        values, errors, _, corrections = parse_predictions(raw, {"case_ids": ["fixture"], "report": "joint"})
        assert bool(values) is expected
        masses.append({"raw_vector": literal, "accepted": bool(values), "errors": errors, "corrections": corrections})
    output["exact_mass_boundaries"] = masses
    return output


def source_chain_checks():
    """Minimal private MOCK chain: append, preserve, detect altered ancestors."""
    out = {}
    with tempfile.TemporaryDirectory(prefix="MOCK_natural_revision_chain_") as temporary:
        top = Path(temporary); root = top / "private"; code = top / "code"
        root.mkdir(); code.mkdir()
        (root / "protected.txt").write_bytes(b"MOCK protected payload\n")
        (code / "mock.py").write_bytes(b"# MOCK version 001\n")
        source1 = {"mock.py": sha(code / "mock.py")}
        base = {"MOCK": True, "source_sha256": {"mock.py": "mock_original_source_digest"},
                "private_file_sha256": {"protected.txt": sha(root / "protected.txt")}}
        write_new(root / "PREPARATION_MANIFEST.json", base)
        write_new(root / "PREREGISTRATION_DRAFT.json", {"MOCK": True})
        write_new(root / "dispatches.json", {"MOCK": True, "records": []})
        for name in ("ARCHIVE_MANIFEST.json", "DEPENDENCY_ARCHIVE_MANIFEST.json"):
            write_new(root / "versions/pre_review_v1" / name, {"MOCK": True, "file_sha256": {}})
        parent = {"MOCK": True, "revision_id": "source_revision_001",
                  "base_preparation_manifest_sha256": sha(root / "PREPARATION_MANIFEST.json"),
                  "original_registration_sha256": sha(root / "PREREGISTRATION_DRAFT.json"),
                  "prior_source_sha256": base["source_sha256"], "source_sha256": source1,
                  "evidence_file_sha256": {}, "protected_private_file_sha256": base["private_file_sha256"]}
        write_new(root / "SOURCE_REVISION_001.json", parent)
        pointer = {"revision_path": "SOURCE_REVISION_001.json", "revision_sha256": sha(root / "SOURCE_REVISION_001.json")}
        write_new(root / "ACTIVE_SOURCE_REVISION.json", pointer)
        old_bytes = {name: (root / name).read_bytes() for name in ("SOURCE_REVISION_001.json", "PREPARATION_MANIFEST.json", "PREREGISTRATION_DRAFT.json")}
        archive = root / "versions/source_revision_001_pre_002"
        archive_files = {"private/ACTIVE_SOURCE_REVISION.json": (root / "ACTIVE_SOURCE_REVISION.json").read_bytes(),
                         "private/SOURCE_REVISION_001.json": old_bytes["SOURCE_REVISION_001.json"],
                         "public/mock.py": (code / "mock.py").read_bytes()}
        for name, data in archive_files.items():
            path = archive / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
        archive_path = archive / "ARCHIVE_MANIFEST.json"
        write_new(archive_path, {"MOCK": True, "source_revision_sha256": pointer["revision_sha256"], "source_sha256": source1,
                                "active_pointer_sha256": sha(root / "ACTIVE_SOURCE_REVISION.json"),
                                "file_sha256": {name: sha(archive / name) for name in archive_files}})
        review_path = root / "independent_rereview/REVIEW.json"
        write_new(review_path, {"MOCK": True, "verdict": "revise", "remaining_required_findings": [{"id": "RR1"}, {"id": "RR2"}],
                               "reviewed_snapshot": {"source_sha256": source1, "source_revision_sha256": pointer["revision_sha256"],
                                                     "prepared_manifest_sha256": sha(root / "PREPARATION_MANIFEST.json")}})
        for name in ("DIAGNOSTICS.json", "receipt.json"):
            write_new(review_path.parent / name, {"MOCK": True})
        evidence = root / "revisions/revision_002"
        write_new(evidence / "DISPOSITION.json", {"MOCK": True, "addressed_issue_ids": ["R3", "R5", "RR1", "RR2"],
                    "carried_forward_resolved_issue_ids": ["R1", "R2", "R4", "R6"], "addressed_recommendation_ids": ["C2"]})
        write_new(evidence / "INSTRUMENT_CHECKS.json", {"MOCK": True, "status": "all_prereader_revision_checks_passed", "actual_reader_calls": 0})
        write_new(evidence / "PAYLOAD_PRESERVATION.json", {"MOCK": True})
        (evidence / "SOURCE_DIFF.patch").write_bytes(b"MOCK diff only\n")
        (code / "mock.py").write_bytes(b"# MOCK version 002\n")
        source2 = {"mock.py": sha(code / "mock.py")}
        revision = append_source_revision(root, code, source2, review_path, evidence / "DISPOSITION.json",
                                          evidence / "INSTRUMENT_CHECKS.json", archive_path)
        binding = verify_preparation(root, code)
        assert binding["revision"] == revision and len(binding["audit"]["source_revision_chain"]) == 2
        assert all((root / name).read_bytes() == data for name, data in old_bytes.items())
        assert not (root / "FREEZE.json").exists()
        out["append_002_preserves_001_registration_and_manifest"] = True
        for name, path in [("ancestor_revision_tampering_rejected", root / "SOURCE_REVISION_001.json"),
                           ("archived_source_tampering_rejected", archive / "public/mock.py"),
                           ("protected_payload_tampering_rejected", root / "protected.txt")]:
            original = path.read_bytes(); path.write_bytes(original + b" ")
            out[name] = reject_value_error(lambda: verify_preparation(root, code))
            path.write_bytes(original)
        final = {"MOCK": True, "verdict": "pass", "created_utc": "2026-01-01T00:00:00+00:00",
                 "resolved_issue_ids": sorted(revision["required_review_issue_ids"]),
                 "reviewed_snapshot": {"source_sha256": source2, "source_revision_sha256": binding["pointer"]["revision_sha256"],
                                       "prepared_manifest_sha256": sha(root / "PREPARATION_MANIFEST.json")}}
        final_path = root / "MOCK_current_review.json"; write_new(final_path, final)
        validate_final_review(root, final_path, binding)
        out["matching_002_review_binds_all_required_issues"] = True
        final["resolved_issue_ids"].remove("RR2")
        missing_path = root / "MOCK_missing_RR2_review.json"; write_new(missing_path, final)
        out["missing_RR2_review_rejected"] = reject_value_error(lambda: validate_final_review(root, missing_path, binding))
        out["old_revise_review_rejected"] = reject_value_error(lambda: validate_final_review(root, review_path, binding))
        assert not (root / "FREEZE.json").exists()
        out["formal_freeze_never_created"] = True
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, help="Read-only audit of the already registered active revision")
    ap.add_argument("--output", type=Path, help="New instrument result file; existing files are refused")
    args = ap.parse_args()
    if args.output and args.output.exists():
        raise ValueError("Refuse overwrite of a prior instrument result")
    original, previous = original_checks(), revision_checks()
    rr1, rr2, regressions, chain = rr1_checks(), rr2_checks(), previous_independent_checks(), source_chain_checks()
    result = {"schema": "natural-report-prereader-revision-002-checks-v1",
              "status": "all_prereader_revision_checks_passed", "instrument_test_only": True, "MOCK_only": True,
              "actual_reader_calls": 0, "paid_api_calls": 0, "official_reader_predictions_written": 0,
              "official_dispatch_records_written": 0, "formal_study_freeze_created": False,
              "original_groups_passed": len(original), "original_checks": original,
              "revision_001_groups_passed": len(previous), "revision_001_findings": previous,
              "RR1_cases_passed": len(rr1), "RR1_findings": rr1, "RR2_cases_passed": len(rr2), "RR2_findings": rr2,
              "previous_independent_cases_passed": sum(len(v) for v in regressions.values()),
              "previous_independent_findings": regressions,
              "C2_scope": CAPTURE_SCOPE, "source_chain_checks_passed": len(chain), "source_chain_findings": chain,
              "limits": "MOCK instrument behavior only; no reader probability, calibration, complete access log or internal-history evidence"}
    if args.root:
        result["read_only_preparation_audit"] = audit_prepared(args.root.resolve())
    result = safe(result)
    if args.output:
        write_new(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
