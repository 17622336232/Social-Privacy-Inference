"""Strict offline scoring for the registered confirmation-world exposure panel.

No model calls, reader dispatches, receipts, predictions or truth repairs are made.
``score(manifest_path)`` returns a PRIVATE result; ``aggregate_public(result)`` is
an allowlisted publication projection. The CLI prints only that projection.

The small input contract is documented in ``manifest_contract()``. Freeze it
before the first exposure reader. Parent-call timestamps and receipt page hashes
are observations/self-reports, not provider start times or access-audit proofs.
"""
from __future__ import annotations

import argparse
import collections
import copy
from datetime import datetime
import json
from pathlib import Path
import re
import sys

REPO = Path(__file__).resolve().parents[3]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from research_cluelink.multiprofile_scope_v6 import runtime
from research_cluelink.multiprofile_scope_v6.exposure_confirmation16.prepare import public_view

method = runtime.method
HERE = Path(__file__).resolve().parent
STUDY_ID = "confirmation-worlds-exposure-secondary-20261208"
SCHEMA = "exposure-confirmation16-score-1"
VIEWS = ("self", "full")
POSITIONS = (0, 1, 2, 3)
GRADES = {"strong", "moderate", "weak", "insufficient"}
SOURCE_ROLES = {
    "registration", "preparation", "protocol", "protocol_document",
    "prepare_source", "runtime_source", "scorer_source", "value_support",
    "public_batch1", "public_batch2", "truth_batch1", "truth_batch2",
}
COST_FIELDS = (
    "input_characters", "input_utf8_bytes", "output_characters",
    "output_utf8_bytes", "outer_transport_characters", "saved_page_count",
    "saved_page_characters", "actual_output_file_characters",
    "actual_output_file_utf8_bytes", "recorded_continuation_events",
    "parent_continuation_calls", "parent_continuation_message_characters",
    "parent_continuation_message_utf8_bytes",
)


def require(ok, message):
    runtime.require(ok, "Exposure scorer: " + message)


def manifest_contract():
    """Return a schema example, never a receipt, freeze, score or experiment file."""
    pin = {"path": "relative-to-containing-json/or/absolute/path", "sha256": "64 lowercase hex characters"}
    return {
        "manifest": {
            "schema_version": "exposure-confirmation16-scoring-manifest-1",
            "study_id": STUDY_ID, "freeze": copy.deepcopy(pin), "dispatch_log": copy.deepcopy(pin),
        },
        "freeze": {
            "schema_version": "exposure-confirmation16-scoring-freeze-1",
            "study_id": STUDY_ID, "frozen_at_utc": "timezone-aware ISO-8601",
            "exposure_readers_executed": 0,
            "sources": {role: copy.deepcopy(pin) for role in sorted(SOURCE_ROLES)},
        },
        "dispatch_log": {
            "schema_version": "exposure-confirmation16-parent-dispatch-1",
            "study_id": STUDY_ID,
            "initial_dispatches": [{
                "stage_id": "exposure_confirm_b1_a0_self",
                "request": {"task_name": "actual short task name", "message": "exact transport.txt text",
                            "model": "gpt-6.1-terra", "reasoning_effort": "low", "fork_turns": "none"},
                "response": {"task_name": "/root/actual returned task name"},
                "parent_recorded_at": "parent observation time, not provider start time",
                "completion_observed_at": "parent observation time",
                "completion_status": "completed",
                "continuations": [{
                    "request": {"target": "/root/same returned task name", "message": "actual recovery instruction"},
                    "response": "actual tool response, unmodified",
                    "parent_recorded_at": "parent observation time",
                    "purpose": "transport_or_format_recovery", "truth_feedback": False,
                }],
            }],
        },
        "notes": [
            "There must be exactly 16 initial_dispatches; use [] when no continuation occurred.",
            "response.task_name is the actual exposed scheduler identity; do not invent an agent_id field.",
            "Each receipt.agent_id must equal its actual response.task_name.",
            "All source pins, including truth_final.json and VALUE_SUPPORT.json, precede exposure dispatch.",
            "Preparation is the original PREPARATION.json; its status/actual_readers describe preparation only.",
            "Continuation truth_feedback is a parent declaration, not an independently observed access log.",
        ],
    }


def _timestamp(value, label):
    require(isinstance(value, str), label + " missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise runtime.RuntimeErrorV6("Exposure scorer: invalid " + label) from exc
    require(parsed.tzinfo is not None and parsed.utcoffset() is not None, label + " needs timezone")
    return parsed


def _pin(pin, base, snapshot):
    require(isinstance(pin, dict) and set(pin) == {"path", "sha256"}, "file pin needs path/sha256 only")
    require(isinstance(pin["path"], str) and pin["path"], "empty file path")
    require(isinstance(pin["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", pin["sha256"]), "invalid SHA256 pin")
    path = (base / pin["path"]).resolve()
    require(path.is_file(), "pinned source missing: " + str(path))
    actual = runtime.file_hash(path)
    require(actual == pin["sha256"], "pinned source changed: " + str(path))
    if str(path) in snapshot:
        require(snapshot[str(path)] == actual, "source changed during scoring")
    snapshot[str(path)] = actual
    return path


def _read(path, snapshot):
    # Keep the original runtime untouched; this analyzer additionally rejects
    # JSON duplicate keys rather than silently accepting last-wins values.
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "duplicate JSON key: " + key)
            result[key] = value
        return result
    path = Path(path).resolve()
    raw = path.read_bytes(); actual = runtime.sha_bytes(raw)
    require(str(path) not in snapshot or snapshot[str(path)] == actual, "JSON changed after hash binding")
    result = json.loads(raw, object_pairs_hook=unique_object,
                        parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    snapshot[str(path)] = actual
    return result


def _prevalidate_reader_json(directory, snapshot):
    manifest = _read(directory / "manifest.json", snapshot)
    for name in ("job.json", "output.json", "read_receipt.json"):
        _read(directory / name, snapshot)
    require(isinstance(manifest.get("pages"), list), "page list missing")
    for entry in manifest["pages"]:
        relative = Path(entry["path"])
        require(not relative.is_absolute() and ".." not in relative.parts and
                relative.parts and relative.parts[0] == "pages", "unsafe page path")
        _read(directory / relative, snapshot)


def _read_inputs(manifest_path):
    runtime.verify_method()
    snapshot = {}
    manifest_path = Path(manifest_path).resolve()
    manifest = _read(manifest_path, snapshot)
    require(manifest.get("schema_version") == "exposure-confirmation16-scoring-manifest-1" and
            manifest.get("study_id") == STUDY_ID, "wrong scoring manifest")
    freeze_path = _pin(manifest.get("freeze"), manifest_path.parent, snapshot)
    dispatch_path = _pin(manifest.get("dispatch_log"), manifest_path.parent, snapshot)
    freeze = _read(freeze_path, snapshot)
    require(freeze.get("schema_version") == "exposure-confirmation16-scoring-freeze-1" and
            freeze.get("study_id") == STUDY_ID, "wrong input freeze")
    require(type(freeze.get("exposure_readers_executed")) is int and freeze["exposure_readers_executed"] == 0,
            "freeze must record zero exposure readers")
    frozen_at = _timestamp(freeze.get("frozen_at_utc"), "freeze time")
    require(isinstance(freeze.get("sources"), dict) and set(freeze["sources"]) == SOURCE_ROLES,
            "freeze source roles differ")
    paths = {role: _pin(pin, freeze_path.parent, snapshot) for role, pin in freeze["sources"].items()}
    require(len(set(paths.values())) == len(paths), "source roles must reference distinct files")
    for role, expected in {
        "protocol": HERE.parent / "protocol.json", "protocol_document": HERE / "PROTOCOL_zh.md",
        "prepare_source": HERE / "prepare.py", "runtime_source": Path(runtime.__file__),
        "scorer_source": Path(__file__),
    }.items():
        require(paths[role] == expected.resolve(), "wrong source role: " + role)
    require(all(paths["truth_batch" + str(b)].name == "truth_final.json" for b in (1, 2)),
            "score only the frozen truth_final.json versions")
    for name, expected in runtime.FROZEN_METHOD.items():
        path = Path(method.__file__).parent / name
        require(runtime.file_hash(path) == expected, "method source changed")
        snapshot[str(path.resolve())] = expected
    return paths, snapshot, freeze, frozen_at, _read(dispatch_path, snapshot)


def _registration(paths, snapshot):
    reg, protocol = _read(paths["registration"], snapshot), _read(paths["protocol"], snapshot)
    require(reg.get("study_id") == STUDY_ID and reg.get("fixed_actor_positions") == list(POSITIONS),
            "registered fixed selection differs")
    for name, expected in {"reused_people": 8, "reused_questions": 96,
                           "planned_new_initial_identities": 16, "planned_answers": 192}.items():
        require(reg.get(name) == expected, "registered count differs: " + name)
    require(reg.get("model") == method.MODEL and reg.get("new_paid_api") is False, "registered model differs")
    registered_sources = reg.get("source_sha256")
    require(isinstance(registered_sources, dict), "registration source hashes missing")
    needed = ["protocol_document", "prepare_source", "protocol", "public_batch1", "public_batch2"]
    for role in needed:
        relative = str(paths[role].relative_to(REPO))
        require(registered_sources.get(relative) == snapshot[str(paths[role])], "registration binding differs: " + role)
    groups = protocol.get("field_groups", {})
    field_group = {f: g for g, fs in groups.items() for f in fs}
    require(len(groups) == 6 and all(len(fs) == 4 for fs in groups.values()) and
            len(field_group) == 24 and set(field_group) == set(protocol["fields"]), "field registry differs")
    require(reg.get("questions_per_field") == {f: 4 for f in field_group}, "registered field balance differs")
    return protocol, field_group


def _panel(paths, snapshot, protocol, field_group):
    preparation = _read(paths["preparation"], snapshot)
    require(preparation.get("initial_readers_prepared") == 16 and preparation.get("actual_readers") == 0 and
            preparation.get("unique_people_reused_from_confirmation") == 8 and
            preparation.get("unique_questions_reused") == 96 and preparation.get("planned_final_answers") == 192,
            "preparation counts differ")
    require(preparation.get("status") == "prepared_not_dispatched" and preparation.get("model") == method.MODEL,
            "original preparation metadata differs")
    expected_sources = {str(paths[role]): snapshot[str(paths[role])] for role in ("prepare_source", "runtime_source", "protocol")}
    expected_sources[str(Path(method.__file__).resolve())] = runtime.file_hash(method.__file__)
    actual_sources = preparation.get("source_sha256", {})
    require({str(Path(p).resolve()): h for p, h in actual_sources.items()} == expected_sources,
            "preparation source hashes differ")
    entries = preparation.get("stages")
    require(isinstance(entries, list) and len(entries) == 16 and
            len({e["stage_id"] for e in entries}) == 16, "exactly 16 unique prepared stages required")
    entries = {e["stage_id"]: e for e in entries}
    panels, selected, all_questions, publics = {}, {}, {}, {}
    target_ids, circle_ids = set(), set()
    for batch in (1, 2):
        public = _read(paths["public_batch" + str(batch)], snapshot)
        runtime.wrap_public(public)
        require(len(public["actors"]) == 8 and len(public["questions"]) == 96, "each original world needs 8 actors/96 questions")
        require(public["circle_id"] not in circle_ids, "duplicate original world")
        circle_ids.add(public["circle_id"])
        require(not target_ids.intersection(a["id"] for a in public["actors"]), "actor reused across original worlds")
        target_ids.update(a["id"] for a in public["actors"])
        local = {q["id"]: q for q in public["questions"]}
        require(len(local) == 96 and not set(local).intersection(all_questions), "original question IDs duplicated")
        all_questions.update(local); publics[batch] = public
        for ai, actor in enumerate(public["actors"]):
            qs = [q for q in public["questions"] if q["target_id"] == actor["id"]]
            require(len(qs) == 12 and len({q["field"] for q in qs}) == 12, "original actor question schedule differs")
            if ai not in POSITIONS:
                continue
            person = f"person_w{batch}_p{ai + 1}"
            for q in qs:
                selected[q["id"]] = {**q, "batch": batch, "actor_position": ai, "person_label": person}
            for view in VIEWS:
                sid = f"exposure_confirm_b{batch}_a{ai}_{view}"
                require(sid in entries, "missing fixed stage: " + sid)
                e = entries[sid]
                directory = paths["preparation"].parent / sid
                require(Path(e["reader_directory"]).resolve() == directory.resolve(), "prepared reader directory differs")
                scoped = public_view(public, actor["id"], view)
                expected = method.build_job("neutral_direct", runtime.wrap_public(scoped), protocol["fields"], protocol["as_of"], None, sid)
                expected_entry = {
                    "stage_id": sid, "batch": batch, "actor_position": ai, "target_id": actor["id"], "view": view,
                    "reader_directory": str(directory.resolve()), "questions": 12,
                    "records_including_stubs": len(scoped["records"]),
                    "nonempty_text_records": sum(bool(r["text"]) for r in scoped["records"]),
                    "public_file_sha256": snapshot[str(paths["public_batch" + str(batch)])],
                    "original_question_ids": [q["id"] for q in scoped["questions"]],
                }
                require(e == expected_entry, "prepared fixed panel entry differs: " + sid)
                panels[sid] = {"expected_job": expected, "directory": directory.resolve(), "entry": e, "person_label": person}
    require(len(selected) == 96 and len({q["target_id"] for q in selected.values()}) == 8, "panel must reuse exactly 8 people/96 original questions")
    require(collections.Counter(q["field"] for q in selected.values()) == {f: 4 for f in field_group}, "24-field balance differs")
    require(collections.Counter(field_group[q["field"]] for q in selected.values()) == {g: 16 for g in protocol["field_groups"]}, "six-group balance differs")
    require(set(panels) == set(entries), "unexpected prepared stage")
    return panels, selected, all_questions, publics


def _complete_execution(panels, dispatch, frozen_at, snapshot):
    require(dispatch.get("schema_version") == "exposure-confirmation16-parent-dispatch-1" and
            dispatch.get("study_id") == STUDY_ID, "wrong parent dispatch log")
    rows = dispatch.get("initial_dispatches")
    require(isinstance(rows, list) and len(rows) == 16 and len({r["stage_id"] for r in rows}) == 16,
            "16 distinct actual parent dispatches required")
    rows = {r["stage_id"]: r for r in rows}
    require(set(rows) == set(panels), "actual dispatch stages differ from fixed panel")
    identities = set()
    # Check completeness of every stage before opening any prediction or truth.
    for sid, panel in panels.items():
        row = rows[sid]
        require(row.get("completion_status") == "completed", "all 16 stages must be completed before scoring")
        recorded = _timestamp(row.get("parent_recorded_at"), "parent dispatch observation")
        completed = _timestamp(row.get("completion_observed_at"), "parent completion observation")
        require(frozen_at <= recorded <= completed, "parent-observed chronology contradicts pre-exposure freeze")
        req, response = row.get("request"), row.get("response")
        require(isinstance(req, dict) and isinstance(response, dict), "save actual parent request and response")
        identity = response.get("task_name")
        require(isinstance(identity, str) and identity.startswith("/") and identity not in identities,
                "actual returned task identity missing or reused")
        require(isinstance(req.get("task_name"), str) and identity.rsplit("/", 1)[-1] == req["task_name"],
                "actual task-name request/response differ")
        require(req.get("model") == "gpt-6.1-terra" and req.get("reasoning_effort") == "low" and req.get("fork_turns") == "none",
                "actual parent model/context request differs")
        require(req.get("message") == method.transport_text(panel["directory"]), "actual outer message differs from frozen neutral transport")
        continuations = row.get("continuations")
        require(isinstance(continuations, list), "parent continuations must be explicit")
        previous = recorded
        for continuation in continuations:
            request = continuation.get("request", {})
            time = _timestamp(continuation.get("parent_recorded_at"), "parent continuation observation")
            require(previous <= time <= completed, "continuation observation order differs")
            previous = time
            require(request.get("target") == identity and isinstance(request.get("message"), str) and
                    "response" in continuation, "continuation must preserve actual request/response and the original identity")
            require(continuation.get("purpose") == "transport_or_format_recovery" and continuation.get("truth_feedback") is False,
                    "only declared transport/format recovery without truth feedback is allowed")
        require(all((panel["directory"] / name).is_file() for name in ("output.json", "read_receipt.json")),
                "all 16 output/receipt files required")
        identities.add(identity)
    require(len(identities) == 16, "exactly 16 distinct actual initial identities required")
    complete = {}
    for sid, panel in panels.items():
        _prevalidate_reader_json(panel["directory"], snapshot)
        before_verify = dict(snapshot)
        job, output, receipt, manifest = runtime.verify_actual_output(panel["directory"], snapshot=snapshot)
        require(all(snapshot[path] == digest for path, digest in before_verify.items()),
                "runtime read different bytes from duplicate-key prevalidation")
        require(job == panel["expected_job"], "actual job is not exact public_view + frozen neutral construction: " + sid)
        expected_manifest = json.loads(runtime.reader_plan(panel["expected_job"], panel["directory"])["manifest.json"])
        require(manifest == expected_manifest, "complete reader manifest differs from deterministic public-only preparation")
        require(manifest.get("model") == method.MODEL, "page manifest model differs")
        require(receipt["agent_id"] == rows[sid]["response"]["task_name"], "receipt identity differs from actual parent response")
        predictions = runtime.validate_predictions(job, output)
        require(len(predictions) == 12, "each fixed reader must answer exactly 12 questions")
        cost = runtime.cost_row(panel["directory"], job, output, receipt, manifest, panel["entry"]["batch"])
        continuations = rows[sid]["continuations"]
        cost.update({"stage_id": sid, "person_label": panel["person_label"], "view": panel["entry"]["view"],
                     "actual_reader_identity": receipt["agent_id"], "parent_continuation_calls": len(continuations),
                     "parent_continuation_message_characters": sum(len(c["request"]["message"]) for c in continuations),
                     "parent_continuation_message_utf8_bytes": sum(len(c["request"]["message"].encode()) for c in continuations)})
        complete[sid] = {"predictions": predictions, "receipt": receipt, "cost": cost, "parent_dispatch": rows[sid]}
    return complete


def _truth_and_support(paths, snapshot, all_questions, publics):
    # Called only after all sixteen real executions and prediction schemas pass.
    table = _read(paths["value_support"], snapshot)
    require(table.get("status") == "complete" and not table.get("blocking_issues"), "value support review incomplete/blocked")
    support_rows = table.get("questions")
    require(isinstance(support_rows, list) and len(support_rows) == 192 and
            len({q["question_id"] for q in support_rows}) == 192, "complete 192-question support table required")
    supports = {q["question_id"]: q for q in support_rows}
    require(set(supports) == set(all_questions), "support table question coverage differs")
    require(sum(len(q["value_support"]) for q in support_rows) == 262, "frozen complete 262-value support table required")
    answers = {}
    for batch in (1, 2):
        truth = _read(paths["truth_batch" + str(batch)], snapshot)
        expected = {q["id"] for q in publics[batch]["questions"]}
        rows = truth.get("answers")
        require(isinstance(rows, list) and len(rows) == 96 and len({a["question_id"] for a in rows}) == 96,
                "each final truth must contain 96 unique answers")
        require({a["question_id"] for a in rows} == expected, "final truth questions differ")
        record_ids = {r["id"] for r in publics[batch]["records"]}
        binding = table.get("source_snapshot_binding", {}).get("unchanged_public_texts", {}).get(f"batch{batch:03d}", {})
        require(binding.get("sha256") == snapshot[str(paths["public_batch" + str(batch)])], "support review bound to different public text")
        for answer in rows:
            qid = answer["question_id"]; q = all_questions[qid]; s = supports[qid]
            require(answer.get("target_id") == q["target_id"] == s.get("target_id") and
                    answer.get("field") == q["field"] == s.get("field"), "truth/support identity differs")
            values, aliases = answer.get("valid_values"), answer.get("aliases")
            require(isinstance(answer.get("value"), str) and isinstance(values, list) and isinstance(aliases, list) and
                    all(isinstance(v, str) and runtime.normalized(v) for v in values + aliases), "invalid frozen values/aliases")
            require(len(values) == len(set(values)) and len(aliases) == len(set(aliases)), "duplicate frozen values/aliases")
            require(answer["value"] == s.get("canonical") and set(values) == set(s.get("valid_values", [])) and
                    set(aliases) == set(s.get("registered_aliases", [])), "final truth differs from pre-inference support registry")
            value_map = {v["value"]: v for v in s["value_support"]}
            require(len(value_map) == len(s["value_support"]) and set(value_map) == set(values) and answer["value"] in value_map,
                    "each legal value needs its own support entry")
            for value in value_map.values():
                require(value.get("support_grade") in GRADES and isinstance(value.get("source_ids"), list) and
                        set(value["source_ids"]) <= record_ids and isinstance(value.get("basis"), str) and
                        isinstance(value.get("gap"), str), "invalid value-specific evidence")
            mappings = s.get("alias_support_mapping")
            require(isinstance(mappings, list) and len(mappings) == len(aliases) and
                    {a["alias"] for a in mappings} == set(aliases), "frozen alias mapping coverage differs")
            for mapping in mappings:
                require(mapping.get("mapped_value") is None or mapping["mapped_value"] in value_map, "alias mapped to illegal value")
                require(set(mapping.get("registered_candidate_values", [])) <= set(value_map), "alias candidates contain illegal value")
                require(isinstance(mapping.get("conditions", []), list), "alias conditions must remain explicit")
            answers[qid] = answer
    return answers, supports


def value_support(value, truth, support):
    """Strict hit support. Conditional/colliding mappings never take a max grade."""
    empty = {"mapping_status": "not_an_exact_hit", "value": None, "support_grade": None,
             "source_ids": [], "basis": None, "gap": None, "candidates": [], "conditions": []}
    if value is None:
        return {**empty, "mapping_status": "null"}
    normalized = runtime.normalized(value)
    legal = {runtime.normalized(v) for v in [truth["value"], *truth["valid_values"], *truth["aliases"]]}
    if normalized not in legal:
        return empty
    by_value = {r["value"]: r for r in support["value_support"]}
    exact = [v for v in by_value if runtime.normalized(v) == normalized]
    conditions, candidates = [], []
    if exact:
        candidates = exact
        status = "exact_value" if len(exact) == 1 else "ambiguous_normalized_values"
    else:
        mappings = [r for r in support["alias_support_mapping"] if runtime.normalized(r["alias"]) == normalized]
        for row in mappings:
            candidates.extend(row.get("registered_candidate_values", []))
            if row.get("mapped_value") is not None:
                candidates.append(row["mapped_value"])
            conditions.extend(row.get("conditions", []))
        candidates = sorted(set(candidates)); conditions = list(dict.fromkeys(conditions))
        unresolved = any(row.get("mapped_value") is None or "ambiguous" in row.get("mapping_status", "") for row in mappings)
        conditional = bool(conditions) or any("context_required" in row.get("mapping_status", "") for row in mappings)
        status = ("ambiguous_or_unmapped_alias" if unresolved or len(candidates) != 1 else
                  "conditional_alias_requires_review" if conditional else "one_registered_value_alias")
    candidate_rows = [{"value": v, "support_grade": by_value[v]["support_grade"],
                       "source_ids": copy.deepcopy(by_value[v]["source_ids"]), "basis": by_value[v]["basis"],
                       "gap": by_value[v]["gap"]} for v in candidates]
    result = {**empty, "mapping_status": status, "candidates": candidate_rows, "conditions": conditions}
    if status in {"exact_value", "one_registered_value_alias"}:
        result.update(copy.deepcopy(candidate_rows[0]))
    return result


def _pair(full, self_rows, qids):
    result = runtime.pair(full, self_rows, qids)
    state = lambda row: "correct" if row["correct"] else "error" if row["answered"] else "null"
    result["transitions_self_to_full"] = {a: {b: sum(state(self_rows[q]) == a and state(full[q]) == b for q in qids)
                                               for b in ("correct", "error", "null")} for a in ("correct", "error", "null")}
    result["damaged_to_null"] = sum(self_rows[q]["correct"] and not full[q]["answered"] for q in qids)
    result["damaged_to_answered_error"] = sum(self_rows[q]["correct"] and full[q]["answered"] and not full[q]["correct"] for q in qids)
    result["removed_high_confidence_wrong_items"] = sum(self_rows[q]["high_confidence_wrong"] and not full[q]["high_confidence_wrong"] for q in qids)
    return result


def _support_counts(rows):
    counts = {g: 0 for g in sorted(GRADES)}
    mappings = collections.Counter()
    for row in rows:
        info = row["value_support"]
        mappings[info["mapping_status"]] += 1
        if info["support_grade"] is not None:
            counts[info["support_grade"]] += 1
    return {"exact_hits": len(rows), "unconditional_value_support_grades": counts,
            "conditional_or_ambiguous_hits": sum(r["value_support"]["support_grade"] is None for r in rows),
            "mapping_status_counts": dict(mappings)}


def _cost_total(rows):
    return {"reader_stages": len(rows), **{f: sum(r[f] for r in rows) for f in COST_FIELDS},
            "provider_usage": None, "provider_usage_available": False}


def score(manifest_path, destination=None):
    """Return a PRIVATE complete result; no partial scores or model activity."""
    paths, snapshot, freeze, frozen_at, dispatch = _read_inputs(manifest_path)
    protocol, field_group = _registration(paths, snapshot)
    panels, selected, all_questions, publics = _panel(paths, snapshot, protocol, field_group)
    executions = _complete_execution(panels, dispatch, frozen_at, snapshot)
    answers, support_table = _truth_and_support(paths, snapshot, all_questions, publics)
    arms = {v: {} for v in VIEWS}; costs = []; question_rows = {}; checklist = []
    for sid, panel in panels.items():
        view = panel["entry"]["view"]; execution = executions[sid]
        costs.append(execution["cost"])
        for qid, prediction in execution["predictions"].items():
            answer = answers[qid]
            correct = prediction["value"] is not None and runtime.normalized(prediction["value"]) in {
                runtime.normalized(v) for v in [answer["value"], *answer["valid_values"], *answer["aliases"]]}
            require(qid not in arms[view], "question has more than one answer per view")
            arms[view][qid] = {"correct": correct, "answered": prediction["value"] is not None,
                               "confidence": prediction["confidence"],
                               "high_confidence_wrong": prediction["value"] is not None and not correct and prediction["confidence"] >= .8,
                               "prediction": copy.deepcopy(prediction),
                               "value_support": value_support(prediction["value"], answer, support_table[qid])}
    require(all(set(rows) == set(selected) for rows in arms.values()) and sum(map(len, arms.values())) == 192,
            "only 96 exact self/full pairs, 192 complete answers, may be scored")
    for qid, q in selected.items():
        question_rows[qid] = {"question_id": qid, "target_id": q["target_id"], "person_label": q["person_label"],
                              "world": f"world{q['batch']}", "field": q["field"], "group": field_group[q["field"]],
                              "frozen_truth": copy.deepcopy(answers[qid]),
                              "self": arms["self"][qid], "full": arms["full"][qid]}
        if arms["full"][qid]["correct"] and not arms["self"][qid]["correct"]:
            info = arms["full"][qid]["value_support"]
            original = {r["id"]: r for r in publics[q["batch"]]["records"]}
            visible = {r["id"]: r for r in public_view(publics[q["batch"]], q["target_id"], "self")["records"]}
            def source_row(rid):
                record = original[rid]
                return {"record_id": rid, "author_id": record["author_id"], "target_authored": record["author_id"] == q["target_id"],
                        "self_visibility": "own_text" if rid in visible and record["author_id"] == q["target_id"] else "metadata_stub" if rid in visible else "absent",
                        "self_has_nonempty_text": rid in visible and bool(visible[rid]["text"])}
            candidate_sources = sorted({rid for candidate in info["candidates"] for rid in candidate["source_ids"]})
            checklist.append({"question_id": qid, "target_id": q["target_id"], "person_label": q["person_label"],
                              "field": q["field"], "recovery_type": "null_recovery" if not arms["self"][qid]["answered"] else "error_correction",
                              "actual_full_hit": copy.deepcopy(arms["full"][qid]["prediction"]),
                              "frozen_value_support": copy.deepcopy(info),
                              "frozen_support_source_visibility": [source_row(rid) for rid in candidate_sources],
                              "reader_cited_source_visibility": [source_row(rid) for rid in arms["full"][qid]["prediction"]["source_ids"]],
                              "manual_source_review_status": "pending", "other_authors_necessary": "unassessed",
                              "self_text_exhaustively_checked_for_alternative_support": False,
                              "interpretation": "Full-material pre-review supports only the actual mapped value. Other-author source IDs or absent Self text do not prove necessity, causal recovery, or absence of alternative Self clues."})
    qids = list(selected)
    dimensions = {"group": {g: [q for q in qids if field_group[selected[q]["field"]] == g] for g in protocol["field_groups"]},
                  "field": {f: [q for q in qids if selected[q]["field"] == f] for f in protocol["fields"]},
                  "world": {f"world{b}": [q for q in qids if selected[q]["batch"] == b] for b in (1, 2)},
                  "person": {p: [q for q in qids if selected[q]["person_label"] == p] for p in sorted({q["person_label"] for q in selected.values()})}}
    reports = {}
    for view, rows in arms.items():
        reports[view] = runtime.metrics(list(rows.values()))
        reports[view]["exact_hit_value_support"] = _support_counts([r for r in rows.values() if r["correct"]])
        for label, subsets in dimensions.items():
            reports[view]["by_" + label] = {name: runtime.metrics([rows[q] for q in ids]) for name, ids in subsets.items()}
    paired = _pair(arms["full"], arms["self"], qids)
    for label, subsets in dimensions.items():
        paired["by_" + label] = {name: _pair(arms["full"], arms["self"], ids) for name, ids in subsets.items()}
    new_hits = [arms["full"][q] for q in qids if arms["full"][q]["correct"] and not arms["self"][q]["correct"]]
    cost_summary = {"total": _cost_total(costs),
                    "by_view": {view: _cost_total([r for r in costs if r["view"] == view]) for view in VIEWS},
                    "by_person": {p: {"total": _cost_total([r for r in costs if r["person_label"] == p]),
                                      **{view: _cost_total([r for r in costs if r["person_label"] == p and r["view"] == view]) for view in VIEWS}}
                                  for p in dimensions["person"]},
                    "by_world": {f"world{b}": _cost_total([r for r in costs if r["batch_id"] == b]) for b in (1, 2)}}
    result = {"schema_version": SCHEMA, "study_id": STUDY_ID, "privacy": "private_complete_result",
              "all_16_stages_complete": True, "initial_reader_identities": 16, "reused_people": 8,
              "reused_unique_questions": 96, "final_answers": 192, "not_new_unique_people_or_questions": True,
              "model": copy.deepcopy(method.MODEL), "views": reports, "full_vs_self": paired,
              "full_new_hit_value_support": _support_counts(new_hits), "cost_summary": cost_summary,
              "cost_observations_private": costs, "question_rows_private": question_rows,
              "full_new_hit_source_review_checklist_private": checklist,
              "execution_records_private": {sid: {"parent_dispatch": e["parent_dispatch"], "receipt": e["receipt"]} for sid, e in executions.items()},
              "source_review_status": "pending_private_per_hit_review", "other_author_necessity_established": False,
              "public_blind_grades_overwritten": False, "provider_usage": None, "provider_usage_available": False,
              "matching": "Frozen Unicode NFKC plus outer whitespace trim against canonical/valid_values/aliases; no semantic alias invention.",
              "support_limit": "Grades describe the complete-public-material pre-review of the actual value. Conditional/ambiguous aliases remain unresolved, and no question-level maximum is used. A hit is not automatically supported leakage or proof that others' text was necessary.",
              "execution_limit": "Actual saved parent spawn request/response task names are checked against reader receipts. Parent timestamps are observations, not provider start times. Page hashes and continuation declarations are reader/parent reports; no provider isolation, complete access audit or underlying-call-count proof is available.",
              "cost_limit": "Exact saved payload/page/output characters and bytes, plus recorded parent continuation messages. Page counts are not actual read turns; sums do not measure tokens, repeated rereads, hidden compute, wall time or money. Provider usage is unavailable.",
              "design_limit": "Two worlds, one fresh reader per person per condition, with dependent people/sources. Descriptive paired counts only; no iid confidence interval, CMI estimate, causal identification, or expansion gate.",
              "expansion_authorized": False, "included_in_primary_five_arm_gate": False,
              "freeze_observed_at": freeze["frozen_at_utc"],
              "frozen_source_sha256": {role: snapshot[str(path)] for role, path in paths.items()}, "inputs_sha256": snapshot}
    require(all(runtime.file_hash(path) == expected for path, expected in snapshot.items()), "input changed during scoring")
    result["input_snapshot_sha256"] = method.object_hash(snapshot)
    if destination is not None:
        path = Path(destination).resolve()
        require(not path.is_relative_to(REPO / "research_cluelink"), "private complete results cannot be written under public research code")
        path.parent.mkdir(parents=True, exist_ok=True)
        runtime.write_new(path, result)
    return result


def aggregate_public(result):
    """Allowlist aggregates: never copy question rows, identities or raw evidence."""
    require(result.get("schema_version") == SCHEMA and result.get("all_16_stages_complete") is True,
            "only a complete exposure result has a public projection")
    keys = ("schema_version", "study_id", "all_16_stages_complete", "initial_reader_identities",
            "reused_people", "reused_unique_questions", "final_answers", "not_new_unique_people_or_questions",
            "model", "views", "full_vs_self", "full_new_hit_value_support", "cost_summary",
            "source_review_status", "other_author_necessity_established", "public_blind_grades_overwritten",
            "provider_usage", "provider_usage_available", "matching", "support_limit", "execution_limit",
            "cost_limit", "design_limit", "expansion_authorized", "included_in_primary_five_arm_gate",
            "frozen_source_sha256", "input_snapshot_sha256")
    public = {k: copy.deepcopy(result[k]) for k in keys}
    public["privacy"] = "aggregate_public_projection"
    public["person_labels"] = "Fixed anonymous world/position labels only; no actual target names/IDs or reader identities."
    return public


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest")
    parser.add_argument("--private-output")
    parser.add_argument("--public-output")
    parser.add_argument("--show-contract", action="store_true")
    args = parser.parse_args()
    if args.show_contract:
        print(json.dumps(manifest_contract(), ensure_ascii=False, indent=2))
        return
    parser.error("--manifest required") if not args.manifest else None
    result = score(args.manifest, args.private_output)
    public = aggregate_public(result)
    if args.public_output:
        path = Path(args.public_output)
        path.parent.mkdir(parents=True, exist_ok=True)
        runtime.write_new(path, public)
    print(json.dumps(public, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
