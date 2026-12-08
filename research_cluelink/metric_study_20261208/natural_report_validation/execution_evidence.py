"""Parent-observed execution bindings, immutable parent-captured snapshots,
and reader receipt *self-report* consistency. No full access-log claim.

First-complete selection covers the recorded parent-captured attempts only;
child intermediate writes, internal attempts and overwritten files are unseen.
This module records/validates evidence; it never calls a reader or model.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from pathlib import Path

from report_io import load_json, strict_loads, ReportJSONError, parse_iso_timestamp, snapshot_transport_state

TRANSPORT_REPAIR_MESSAGE = (
    "请只补全缺失或JSON运输不完整的文件。已经完整写出的JSON文件必须保持原字节；"
    "不得根据概率正确性、一致性、评分或隐藏信息修改答案。只使用本任务目录中原先允许的三份材料，"
    "保持同一身份，不调用额外模型或API。补全后如实报告实际读取范围和写入文件。"
)
RECEIPT_REQUIRED = {
    "stage_id", "model", "reasoning_effort", "fork_turns", "input_sha256",
    "read_case_ids", "tools_used", "files_read", "additional_model_calls", "paid_api_calls", "provider_usage",
}
READABLE_FILES = {"TASK.md", "INPUT.json", "OUTPUT_SCHEMA.json"}
TASK_LEAF_PATTERN = re.compile(r"[a-z0-9_]+\Z")
CANONICAL_TASK_PATTERN = re.compile(r"/root(?:/[a-z0-9_]+)+\Z")
CAPTURE_SCOPE = "recorded_parent_captured_attempt_snapshots_only"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def evidence_file(root, stage, relative, expected_sha, failures, label):
    prefix = (root / "execution" / stage["stage_id"]).resolve()
    if not isinstance(relative, str) or Path(relative).is_absolute():
        failures.append(f"{label}_path_invalid")
        return None
    path = (root / relative).resolve()
    if not path.is_relative_to(prefix):
        failures.append(f"{label}_outside_stage_evidence_directory")
        return None
    if not path.is_file():
        failures.append(f"{label}_file_missing")
        return None
    if not isinstance(expected_sha, str) or sha(path) != expected_sha:
        failures.append(f"{label}_hash_mismatch")
        return None
    return path


def read_observation(root, stage, path, digest, failures, label):
    source = evidence_file(root, stage, path, digest, failures, label)
    if source is None:
        return None
    try:
        value = load_json(source)
    except (ValueError, UnicodeDecodeError, OSError):
        failures.append(f"{label}_invalid_json")
        return None
    if not isinstance(value, dict):
        failures.append(f"{label}_invalid_object")
        return None
    return value


def response_task_identity(observation, failures, label="parent_spawn_response"):
    """Parse the actual spawn response, never the parent-extracted ID.

    collaboration.spawn_agent returns an object with canonical task_name.
    No implicit wrapper adapter or identity inferred from the request is used.
    """
    response = observation.get("response")
    if not isinstance(response, dict):
        failures.append(f"{label}_missing_or_invalid_object")
        return None
    identity = response.get("task_name")
    if not isinstance(identity, str) or not CANONICAL_TASK_PATTERN.fullmatch(identity):
        failures.append(f"{label}_task_name_missing_or_invalid")
        return None
    return identity


def other_stage_response_identities(root, stage, dispatches):
    """Only hash-verified preserved responses establish observed reuse.

    An unreadable other-stage observation supplies no identity here; its own
    stage audit records that execution failure. A claimed ID is no substitute.
    """
    identities = []
    for dispatch in dispatches:
        if not isinstance(dispatch, dict):
            continue
        other_stage = dispatch.get("stage_id")
        if not isinstance(other_stage, str) or not TASK_LEAF_PATTERN.fullmatch(other_stage) or other_stage == stage["stage_id"]:
            continue
        errors = []
        observation = read_observation(root, {"stage_id": other_stage}, dispatch.get("spawn_observation_path"),
                                       dispatch.get("spawn_observation_sha256"), errors, "other_stage_spawn_observation")
        if observation and observation.get("tool") == "collaboration.spawn_agent":
            identity = response_task_identity(observation, errors)
            if identity is not None:
                identities.append({"stage_id": other_stage, "response_task_name": identity})
    return identities


def time_or_failure(value, failures, key):
    try:
        return parse_iso_timestamp(value)
    except (TypeError, ValueError):
        failures.append(key)
        return None


def snapshot_bytes(root, stage, attempt, kind, failures):
    path_key, hash_key = f"{kind}_snapshot_path", f"{kind}_snapshot_sha256"
    if path_key not in attempt or hash_key not in attempt:
        failures.append(f"attempt_{kind}_snapshot_metadata_missing")
        return None
    relative, digest = attempt[path_key], attempt[hash_key]
    if relative is None and digest is None:
        return None
    path = evidence_file(root, stage, relative, digest, failures, f"attempt_{kind}_snapshot")
    return path.read_bytes() if path is not None else None


def audit_attempts(root, stage, dispatch, failures, dispatch_time, spawn_observed_time):
    attempts = dispatch.get("attempts")
    if not isinstance(attempts, list) or not 1 <= len(attempts) <= 2:
        failures.append("initial_plus_at_most_one_transport_attempt_required")
        return None, None, {"recorded_attempts": 0, "snapshots": []}
    records, primary = [], {"output": None, "receipt": None}
    previous_time = dispatch_time
    first_states = None
    for index, attempt in enumerate(attempts):
        if not isinstance(attempt, dict):
            failures.append("attempt_not_object")
            continue
        if type(attempt.get("attempt_index")) is not int or attempt["attempt_index"] != index:
            failures.append("attempt_index_invalid")
        if attempt.get("same_agent_id") != dispatch.get("agent_id"):
            failures.append("transport_attempt_changed_reader_identity")
        expected_kind = "initial" if index == 0 else "transport_repair"
        if attempt.get("kind") != expected_kind:
            failures.append("attempt_kind_invalid")
        observed = read_observation(root, stage, attempt.get("observation_path"), attempt.get("observation_sha256"),
                                    failures, f"attempt{index}_parent_observation")
        observed_time = None
        if index == 0:
            if attempt.get("observation_path") != dispatch.get("spawn_observation_path") or attempt.get("observation_sha256") != dispatch.get("spawn_observation_sha256"):
                failures.append("initial_attempt_not_bound_to_observed_spawn")
            if attempt.get("repair_reason") is not None:
                failures.append("initial_attempt_has_repair_reason")
            observed_time = spawn_observed_time
        else:
            if attempt.get("repair_reason") != "missing_or_invalid_json_transport":
                failures.append("repair_reason_not_predeclared_transport")
            if first_states is None or not any(v["repair_eligible"] for v in first_states.values()):
                failures.append("semantic_retry_after_complete_first_snapshots_forbidden")
            if not observed or observed.get("tool") != "collaboration.followup_task":
                failures.append("transport_parent_tool_not_followup_task")
            else:
                request = observed.get("request")
                if not isinstance(request, dict) or request.get("target") != dispatch.get("agent_id") or request.get("message") != TRANSPORT_REPAIR_MESSAGE:
                    failures.append("transport_request_differs_from_frozen_no_feedback_message")
                if "response" not in observed:
                    failures.append("transport_parent_response_not_preserved")
                observed_time = time_or_failure(observed.get("observed_utc"), failures, "transport_observation_timestamp_invalid")
                if observed_time and previous_time and observed_time < previous_time:
                    failures.append("transport_request_predates_prior_snapshot")
        captured = time_or_failure(attempt.get("captured_utc"), failures, "attempt_snapshot_timestamp_invalid")
        if captured and previous_time and captured < previous_time:
            failures.append("snapshot_time_not_monotone")
        if captured and observed_time and captured < observed_time:
            failures.append("snapshot_predates_parent_observation")
        raw = {kind: snapshot_bytes(root, stage, attempt, kind, failures) for kind in ("output", "receipt")}
        states = {kind: snapshot_transport_state(value) for kind, value in raw.items()}
        if index == 0:
            first_states = states
        for kind in ("output", "receipt"):
            if primary[kind] is None and states[kind]["complete"]:
                primary[kind] = {"attempt_index": index, "raw_bytes": raw[kind],
                    "snapshot_path": attempt[f"{kind}_snapshot_path"], "sha256": attempt[f"{kind}_snapshot_sha256"]}
            elif primary[kind] is not None and raw[kind] is not None and hashlib.sha256(raw[kind]).hexdigest() != primary[kind]["sha256"]:
                failures.append(f"first_complete_{kind}_snapshot_was_rewritten")
        records.append({"attempt_index": index, "kind": expected_kind, "captured_utc": attempt.get("captured_utc"),
                        "transport_states": states, "output_snapshot_sha256": attempt.get("output_snapshot_sha256"),
                        "receipt_snapshot_sha256": attempt.get("receipt_snapshot_sha256")})
        if captured:
            previous_time = captured
    for kind in ("output", "receipt"):
        selected = primary[kind]
        if selected is None:
            failures.append(f"no_complete_{kind}_snapshot")
            continue
        if type(dispatch.get(f"primary_{kind}_attempt_index")) is not int or dispatch.get(f"primary_{kind}_attempt_index") != selected["attempt_index"]:
            failures.append(f"{kind}_primary_is_not_first_complete_snapshot")
        if dispatch.get(f"original_{kind}_sha256") != selected["sha256"]:
            failures.append(f"original_{kind}_hash_not_bound_to_first_complete_snapshot")
    details = {"recorded_attempts": len(attempts), "recorded_transport_continuations": max(0, len(attempts) - 1),
               "initial_transport_states": first_states, "snapshots": records,
               "selection_rule": "first syntactically complete snapshot among recorded parent-captured attempts; complete schema/probability failures are not replaceable",
               "evidence_scope": CAPTURE_SCOPE,
               "unobserved_history": "child intermediate writes, internal attempts, unreturned tool histories, and files overwritten before parent capture",
               "continuation_limit_scope": "parent-recorded dispatch/attempt list only; not a certification of internal execution history",
               "primary_output_attempt_index": primary["output"]["attempt_index"] if primary["output"] else None,
               "primary_receipt_attempt_index": primary["receipt"]["attempt_index"] if primary["receipt"] else None}
    return primary["output"], primary["receipt"], details


def receipt_check(raw_bytes, root, stage, dispatch, failures):
    receipt = None
    if raw_bytes is not None:
        try:
            receipt = strict_loads(raw_bytes.decode("utf-8"))
        except ReportJSONError as exc:
            failures.append(f"receipt_{exc.kind}")
        except UnicodeDecodeError:
            failures.append("receipt_invalid_utf8")
    if not isinstance(receipt, dict):
        failures.append("missing_valid_receipt")
        return {"reader_access_manifest_check": "unavailable_self_report", "receipt": None}
    for key in sorted(RECEIPT_REQUIRED - set(receipt)):
        failures.append(f"receipt_required_field_missing:{key}")
    for key in ("stage_id", "model", "reasoning_effort", "fork_turns", "input_sha256"):
        if receipt.get(key) != stage[key]:
            failures.append(f"receipt_{key}_mismatch")
    read_ids = receipt.get("read_case_ids")
    if not isinstance(read_ids, list) or not all(isinstance(x, str) for x in read_ids) or Counter(read_ids) != Counter(stage["case_ids"]):
        failures.append("complete_case_reading_not_self_reported")
    for key in ("additional_model_calls", "paid_api_calls"):
        if type(receipt.get(key)) is not int or receipt[key] != 0:
            failures.append(f"receipt_{key}_must_be_integer_zero_not_bool")
    tools = receipt.get("tools_used")
    if not isinstance(tools, list) or not all(isinstance(x, str) and x for x in tools):
        failures.append("receipt_tools_used_must_be_string_list")
    folder = (root / stage["reader_directory_relative"]).resolve()
    allowed = {(folder / name).resolve() for name in READABLE_FILES}
    reported = receipt.get("files_read")
    access_failures = []
    normalized = []
    if not isinstance(reported, list) or not all(isinstance(x, str) and x for x in reported):
        access_failures.append("receipt_files_read_must_be_string_list")
    else:
        for filename in reported:
            try:
                path = Path(filename)
                resolved = (path if path.is_absolute() else folder / path).resolve()
            except (ValueError, OSError, RuntimeError):
                access_failures.append("receipt_task_file_path_invalid")
                continue
            normalized.append(str(resolved))
            if resolved not in allowed:
                access_failures.append("self_reported_forbidden_task_data_file_access")
        if not allowed.issubset({Path(x) for x in normalized}):
            access_failures.append("self_report_missing_required_TASK_INPUT_SCHEMA_read")
    failures.extend(access_failures)
    if "provider_usage" in receipt and receipt["provider_usage"] is not None:
        if dispatch.get("provider_usage_evidence") != "separately_returned_by_tool" or "observed_provider_usage" not in dispatch or receipt["provider_usage"] != dispatch["observed_provider_usage"]:
            failures.append("unavailable_provider_usage_must_be_explicit_null")
    return {"reader_access_manifest_check": "failed_as_self_report" if access_failures else "passed_as_self_report",
            "normalized_self_reported_task_files": normalized, "receipt": receipt,
            "statement": "An internally consistent reader manifest is not independently verified file access"}


def audit_execution(root, stage, dispatches):
    failures = []
    selected = [d for d in dispatches if isinstance(d, dict) and d.get("stage_id") == stage["stage_id"]]
    result = {"stage_id": stage["stage_id"], "actual_dispatch_records": len(selected),
              "dispatch_evidence_level": "unavailable", "artifact_binding": "not_verified",
              "tool_log_availability": "unavailable", "file_access_evidence": "reader_self_report_only",
              "independent_file_access_audit": "not_performed", "access_unverified": True,
              "snapshot_evidence_scope": CAPTURE_SCOPE,
              "provider_identity_and_usage_authentication": "unavailable_unless_separately_returned"}
    if len(selected) != 1:
        failures.append("missing_or_duplicate_actual_dispatch")
        return None, {**result, "audit_failures": failures, "reader_access_manifest_check": "unavailable_self_report"}
    dispatch = selected[0]
    if "tool_log_audit_status" in dispatch:
        failures.append("obsolete_full_tool_log_audit_claim_is_not_accepted")
    if not isinstance(dispatch.get("agent_id"), str) or not dispatch["agent_id"]:
        failures.append("actual_agent_identity_missing")
    elif sum(isinstance(d, dict) and d.get("agent_id") == dispatch["agent_id"] for d in dispatches) != 1:
        failures.append("reader_identity_reused_across_initial_stages")
    for key in ("model", "reasoning_effort", "fork_turns", "dispatch_message_sha256"):
        if dispatch.get(key) != stage[key]:
            failures.append(f"dispatch_{key}_mismatch")
    declarations = {"dispatch_evidence_level": "root_observed_tool_request_and_returned_identity",
                    "tool_log_availability": "unavailable", "file_access_evidence": "reader_self_report_only",
                    "independent_file_access_audit": "not_performed"}
    for key, expected in declarations.items():
        if dispatch.get(key) != expected:
            failures.append(f"dispatch_{key}_must_state_actual_evidence_limit")
    observed_forbidden = dispatch.get("observed_forbidden_file_accesses")
    if not isinstance(observed_forbidden, list) or not all(isinstance(x, str) and x for x in observed_forbidden):
        failures.append("parent_observed_forbidden_access_list_missing_or_invalid")
    elif observed_forbidden:
        failures.append("parent_observed_forbidden_file_access")
    dispatch_time = time_or_failure(dispatch.get("dispatched_utc"), failures, "dispatch_timestamp_invalid")
    try:
        freeze_time = parse_iso_timestamp(load_json(root / "FREEZE.json")["frozen_utc"])
    except (ValueError, OSError, KeyError, TypeError):
        failures.append("formal_freeze_timestamp_unavailable_or_invalid")
        freeze_time = None
    if dispatch_time and freeze_time and dispatch_time < freeze_time:
        failures.append("dispatch_precedes_formal_freeze")
    observation = read_observation(root, stage, dispatch.get("spawn_observation_path"), dispatch.get("spawn_observation_sha256"),
                                   failures, "parent_spawn_observation")
    spawn_time = None
    if observation is not None:
        request = observation.get("request")
        if observation.get("tool") != "collaboration.spawn_agent" or not isinstance(request, dict):
            failures.append("parent_spawn_request_invalid")
        else:
            for key in ("model", "reasoning_effort", "fork_turns"):
                if request.get(key) != stage[key]:
                    failures.append(f"observed_spawn_request_{key}_mismatch")
            if request.get("message") != stage["dispatch_message"]:
                failures.append("observed_spawn_message_differs_from_frozen_plan")
            if not isinstance(request.get("task_name"), str) or not TASK_LEAF_PATTERN.fullmatch(request["task_name"]):
                failures.append("observed_spawn_task_name_missing_or_invalid")
        identity = response_task_identity(observation, failures)
        result["observed_response_task_name"] = identity
        result["parent_extracted_returned_agent_id"] = observation.get("returned_agent_id")
        result["dispatch_agent_id"] = dispatch.get("agent_id")
        if identity is None or identity != observation.get("returned_agent_id") or identity != dispatch.get("agent_id"):
            failures.append("parent_returned_identity_not_bound")
        if identity is not None and isinstance(request, dict) and identity.rsplit("/", 1)[-1] != request.get("task_name"):
            failures.append("returned_task_path_does_not_match_requested_leaf")
        reused = [record for record in other_stage_response_identities(root, stage, dispatches)
                  if record["response_task_name"] == identity]
        result["observed_response_identity_reuse_other_stages"] = reused
        if reused:
            failures.append("observed_response_identity_reused_across_initial_stages")
        spawn_time = time_or_failure(observation.get("observed_utc"), failures, "parent_spawn_observation_timestamp_invalid")
        if spawn_time and dispatch_time and spawn_time < dispatch_time:
            failures.append("parent_spawn_observation_predates_dispatch")
        result["dispatch_evidence_level"] = "root_observed_tool_request_and_returned_identity"
    output, receipt, transport = audit_attempts(root, stage, dispatch, failures, dispatch_time, spawn_time)
    checked = receipt_check(receipt["raw_bytes"] if receipt else None, root, stage, dispatch, failures)
    raw = None
    if output:
        try:
            raw = strict_loads(output["raw_bytes"].decode("utf-8"))
        except ReportJSONError as exc:
            failures.append(f"prediction_{exc.kind}")
        except UnicodeDecodeError:
            failures.append("prediction_invalid_utf8")
    if output and receipt:
        result["artifact_binding"] = "first_complete_parent_captured_snapshot_hashes_checked"
    result.update({"audit_failures": failures, "transport": transport,
        "reader_access_manifest_check": checked["reader_access_manifest_check"],
        "receipt_self_report": checked,
        "original_output_sha256": output["sha256"] if output else None,
        "original_receipt_sha256": receipt["sha256"] if receipt else None,
        "original_output_snapshot_path": output["snapshot_path"] if output else None,
        "original_receipt_snapshot_path": receipt["snapshot_path"] if receipt else None})
    return raw, result
