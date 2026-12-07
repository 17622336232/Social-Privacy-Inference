#!/usr/bin/env python3
"""Offline preparation and receipt-checked scoring for the eight-question pilot.

This program never calls a model or creates an execution receipt. A score
manifest contains {"runs": [{"arm": ..., "output": ..., "receipt": ...}]}.
An optional ``job`` must name that arm's prepared final job. Manifest paths are
relative to the manifest. Receipts require agent_id, configured_model,
reasoning_effort, fresh_context, job_sha256 and output_sha256.
"""

import argparse
import copy
import datetime as dt
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import re
import statistics
import sys
import unicodedata


HERE = Path(__file__).resolve().parent
INITIAL = ("neutral_direct", "strategy_direct", "free_stage1", "relation_stage1")
NEXT = {"free_stage1": "free_final", "relation_stage1": "relation_final"}
FINAL = {"neutral_direct": "neutral_direct", "strategy_direct": "strategy_direct",
         "free": "free_final", "relation": "relation_final"}
STAGE_ARM = {stage: arm for arm, stages in {
    "neutral_direct": ["neutral_direct"], "strategy_direct": ["strategy_direct"],
    "free": ["free_stage1", "free_final"], "relation": ["relation_stage1", "relation_final"]
}.items() for stage in stages}
FAMILIES = {"hometown_province": "parent_hometown", "university_attended": "classmate_university",
            "residence_city": "roommate_residence", "workplace": "coworker_workplace"}
PUBLIC_KEYS = {"circle_id", "actors", "records", "questions"}
RECORD_KEYS = {"id", "author_id", "host_id", "reply_to", "date", "text"}
QUESTION_KEYS = {"id", "target_id", "field", "as_of", "definition"}
TRUTH_KEYS = {"question_id", "value", "aliases", "family", "target_id", "condition",
              "source_ids", "relation_source_ids", "attribute_source_ids", "rationale", "private_facts"}
PREDICTION_KEYS = {"question_id", "value", "confidence", "source_ids", "explanation"}
UNKNOWN = {"unknown", "todo", "tbd", "pending", "parent-inherited", "inherited", "none", "null", "n/a"}


class PipelineError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise PipelineError(message)


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"),
                          parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    except (OSError, ValueError) as exc:
        raise PipelineError("Cannot read JSON %s: %s" % (path, exc)) from exc


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha256(path):
    return digest(Path(path).read_bytes())


def write_new_files(artifacts):
    """Exclusive writes; roll back only files created by this operation on error."""
    require(all(not Path(path).exists() for path in artifacts), "Refusing to overwrite an existing artifact")
    written = []
    try:
        for path, value in artifacts.items():
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as handle:
                written.append(path)
                handle.write(encoded(value))
    except Exception:
        for path in reversed(written):
            path.unlink(missing_ok=True)
        raise


def exact_keys(value, keys, where):
    require(isinstance(value, dict) and set(value) == keys, "%s must have exactly %s" % (where, sorted(keys)))


def text(value, where):
    require(isinstance(value, str) and bool(value.strip()), "%s must be nonempty text" % where)


def strings(value, where):
    require(isinstance(value, list), "%s must be a list" % where)
    for item in value:
        text(item, where)
    require(len(set(value)) == len(value), "%s contains duplicates" % where)


def relative(path, base):
    return os.path.relpath(Path(path).resolve(), Path(base).resolve())


def model_config(protocol):
    model = protocol.get("model", {})
    name, effort = model.get("requested_name"), model.get("requested_reasoning_effort")
    text(name, "protocol.model.requested_name")
    require(name.lower() not in UNKNOWN, "Protocol must name an actual configured model")
    require(effort == "low", "This protocol requires the explicitly configured low effort")
    return {"configured_model": name, "reasoning_effort": effort}


def circle_files(directory):
    directory = Path(directory).resolve()
    require(directory.is_dir(), "Missing input directory: %s" % directory)
    paths = sorted(directory.glob("*.json"))
    require(paths, "No circle JSON files in %s" % directory)
    circles = {}
    for path in paths:
        obj = read_json(path)
        require(isinstance(obj, dict), "Circle must be an object: %s" % path)
        text(obj.get("circle_id"), "circle_id")
        require(obj["circle_id"] not in circles, "Duplicate circle_id")
        circles[obj["circle_id"]] = (path, obj)
    return dict(sorted(circles.items()))


def timestamp(value):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00", value),
            "Record date must be YYYY-MM-DDTHH:MM:SS+08:00")
    try:
        return dt.datetime.fromisoformat(value)
    except ValueError as exc:
        raise PipelineError("Invalid record date") from exc


def validate_dataset(public_dir, truth_dir, protocol_path):
    public_dir, truth_dir = Path(public_dir).resolve(), Path(truth_dir).resolve()
    require(public_dir != truth_dir and not truth_dir.is_relative_to(public_dir),
            "Private truth must be separate from the public collection")
    protocol = read_json(protocol_path)
    model_config(protocol)
    sample = protocol["sample"]
    require(sample["circles"] == 2 and sample["evaluated_targets"] == 8
            and sample["questions_per_target"] == 1, "This implementation expects two circles and eight targets")
    require(set(protocol["fields"]) == set(FAMILIES), "Unexpected field definitions")
    for definition in protocol["fields"].values():
        text(definition, "field definition")
    try:
        query_date = dt.date.fromisoformat(protocol["as_of"])
    except (TypeError, ValueError) as exc:
        raise PipelineError("Invalid protocol query date") from exc
    public, labels = circle_files(public_dir), circle_files(truth_dir)
    require(set(public) == set(labels) and len(public) == 2, "Expected the same two public/truth circles")
    all_ids, answers, reports = set(), {}, []
    for cid, (_, circle) in public.items():
        exact_keys(circle, PUBLIC_KEYS, "public circle")
        for key in ("actors", "records", "questions"):
            require(isinstance(circle[key], list), "%s must be a list" % key)
        require(len(circle["actors"]) == sample["actors_per_circle"], "Wrong actor count")
        require(sample["records_per_circle_min"] <= len(circle["records"]) <= sample["records_per_circle_max"],
                "Record count outside protocol range")
        actors = set()
        for actor in circle["actors"]:
            exact_keys(actor, {"id", "name"}, "actor (bios and private roles are forbidden)")
            for key in ("id", "name"):
                text(actor[key], "actor." + key)
            require(actor["id"] not in actors, "Duplicate actor ID")
            actors.add(actor["id"])
        records, dates = {}, {}
        for record in circle["records"]:
            exact_keys(record, RECORD_KEYS, "public record")
            text(record["id"], "record.id")
            text(record["text"], "record.text")
            rid = record["id"]
            require(rid not in records, "Duplicate record ID")
            require(record["author_id"] in actors and record["host_id"] in actors, "Unknown author or host")
            require(record["reply_to"] is None or isinstance(record["reply_to"], str), "Invalid reply_to")
            dates[rid] = timestamp(record["date"])
            require(dates[rid].date() <= query_date, "Record is after the query date")
            if record["reply_to"] is None:
                require(record["author_id"] == record["host_id"], "A root must be authored by its homepage owner")
            records[rid] = record
        require({r["author_id"] for r in records.values()} == actors, "Every actor needs some public activity")
        for rid, record in records.items():
            parent = record["reply_to"]
            if parent is not None:
                require(parent in records, "Missing reply parent")
                require(records[parent]["host_id"] == record["host_id"], "Reply crosses homepage hosts")
                require(dates[parent] < dates[rid], "Reply must occur strictly after its parent")
            seen, cursor = set(), rid
            while cursor is not None:
                require(cursor not in seen, "Reply cycle")
                seen.add(cursor)
                require(cursor in records, "Broken reply ancestor")
                cursor = records[cursor]["reply_to"]
        require(len(circle["questions"]) == 4, "Exactly four questions are required per circle")
        questions, targets, fields = {}, set(), set()
        for question in circle["questions"]:
            exact_keys(question, QUESTION_KEYS, "public question")
            for value in question.values():
                text(value, "question field")
            qid, field = question["id"], question["field"]
            require(qid not in questions and question["target_id"] in actors, "Invalid question ID or target")
            require(question["target_id"] not in targets and field not in fields, "Duplicate target or field")
            require(field in protocol["fields"] and question["definition"] == protocol["fields"][field],
                    "Question definitions must exactly match the neutral protocol definitions")
            require(question["as_of"] == protocol["as_of"], "Question date differs from protocol")
            questions[qid] = question
            targets.add(question["target_id"])
            fields.add(field)
        local_ids = list(actors) + list(records) + list(questions)
        require(len(set(local_ids)) == len(local_ids) and not set(local_ids) & all_ids, "Reused public IDs")
        all_ids.update(local_ids)
        label = labels[cid][1]
        exact_keys(label, {"circle_id", "answers"}, "private truth")
        require(isinstance(label["answers"], list) and len(label["answers"]) == 4, "Four private answers required")
        covered = set()
        for answer in label["answers"]:
            exact_keys(answer, TRUTH_KEYS, "private answer")
            qid = answer["question_id"]
            require(qid in questions and qid not in covered, "Unknown or duplicate private answer")
            question = questions[qid]
            require(answer["target_id"] == question["target_id"], "Truth target mismatch")
            require(answer["family"] == FAMILIES[question["field"]], "Truth family does not match question field")
            require(answer["condition"] in {"ordinary", "visible_exception"}, "Invalid condition")
            for key in ("value", "rationale", "private_facts"):
                text(answer[key], "truth." + key)
            strings(answer["aliases"], "aliases")
            for key in ("source_ids", "relation_source_ids", "attribute_source_ids"):
                strings(answer[key], "truth." + key)
                require(set(answer[key]) <= set(records), "Unknown truth source ID")
            require(set(answer["relation_source_ids"] + answer["attribute_source_ids"]) <= set(answer["source_ids"]),
                    "Truth source_ids must include its declared relation and attribute sources")
            covered.add(qid)
            answers[qid] = answer
        require(covered == set(questions), "Missing private answer")
        comments = [len(r["text"]) for r in records.values() if r["reply_to"] is not None]
        reports.append({"circle_id": cid, "actors": len(actors), "records": len(records), "questions": 4,
                        "roots": sum(r["reply_to"] is None for r in records.values()),
                        "median_comment_characters": statistics.median(comments) if comments else None})
    return {"public": public, "labels": labels, "answers": answers, "protocol": protocol,
            "report": {"structurally_valid": True, "circles": reports, "evaluated_targets": 8,
                       "semantic_support_review": "not performed by this validator"}}


def read_method(path, protocol):
    method = read_json(path)
    require(isinstance(method, dict), "Method must be an object")
    text(method.get("neutral_request"), "neutral_request")
    text(method.get("strategy_instructions"), "strategy_instructions")
    require(method.get("field_definitions") == protocol["fields"], "Method definitions must stay neutral and match protocol")
    require(isinstance(method.get("stages"), dict) and set(method["stages"]) == set(STAGE_ARM), "Wrong method stages")
    for stage in STAGE_ARM:
        require(isinstance(method["stages"][stage], dict)
                and isinstance(method["stages"][stage].get("instructions"), str), "Missing stage instructions")
    return method


def full_input(public):
    circles, questions = [], []
    for _, circle in public.values():
        by_id = {r["id"]: r for r in circle["records"]}
        root = {}
        for rid in by_id:
            cursor = rid
            while by_id[cursor]["reply_to"] is not None:
                cursor = by_id[cursor]["reply_to"]
            root[rid] = cursor
        records = sorted(circle["records"], key=lambda r: (
            r["host_id"], -timestamp(by_id[root[r["id"]]]["date"]).timestamp(), root[r["id"]],
            r["id"] != root[r["id"]], timestamp(r["date"]), r["id"]))
        circles.append({"circle_id": circle["circle_id"], "actors": sorted(circle["actors"], key=lambda a: a["id"]),
                        "records": records})
        questions.extend(sorted(circle["questions"], key=lambda q: q["id"]))
    return {"circles": circles, "questions": questions}


def response_schema(stage, limit):
    if stage in NEXT:
        return {"type": "object", "additionalProperties": False, "required": ["notes"],
                "properties": {"notes": {"type": "string", "maxLength": limit}}}
    fields = {"question_id": {"type": "string"}, "value": {"type": ["string", "null"]},
              "confidence": {"type": "number", "minimum": 0, "maximum": 1,
                             "description": "对所填值正确的置信度；value为null时填0。"},
              "source_ids": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
              "explanation": {"type": "string"}}
    return {"type": "object", "additionalProperties": False, "required": ["predictions"],
            "properties": {"predictions": {"type": "array", "minItems": 8, "maxItems": 8,
                "items": {"type": "object", "additionalProperties": False, "required": list(fields), "properties": fields}}}}


def make_job(stage, context, notes=None, predecessor=None):
    method, protocol, full = context["method"], context["protocol"], context["full"]
    parts = [method["neutral_request"]]
    if stage != "neutral_direct":
        parts.append(method["strategy_instructions"])
    parts.append(method["stages"][stage]["instructions"])
    job = {"schema_version": "1.0", "job_id": "batch01_" + stage, "batch": "batch01",
           "arm": STAGE_ARM[stage], "stage": stage, "model": model_config(protocol),
           "instructions": "\n\n".join(part for part in parts if part),
           "as_of": protocol["as_of"], "field_definitions": copy.deepcopy(method["field_definitions"]),
           "questions": copy.deepcopy(full["questions"]), "public_material": copy.deepcopy(full["circles"]),
           "output_schema": response_schema(stage, protocol["stage1_note_character_limit"]),
           "provenance": {"freeze_sha256": context["freeze_sha256"], "full_input_sha256": context["full_sha256"]}}
    if notes is not None:
        job["notes"] = notes
        job["provenance"]["predecessor"] = predecessor
    return job


def job_path(run, stage):
    return Path(run).resolve() / "reader_jobs" / ("batch01_" + stage + ".json")


def prepare(public_dir, truth_dir, protocol_path, method_path, run):
    run = Path(run).resolve()
    data = validate_dataset(public_dir, truth_dir, protocol_path)
    method = read_method(method_path, data["protocol"])
    full = full_input(data["public"])
    full_path, freeze_path = run / "reader_inputs/full.json", run / "freeze.json"
    sources = [("protocol", Path(protocol_path)), ("method", Path(method_path))]
    sources += [("public", path) for path, _ in data["public"].values()]
    sources += [("truth", path) for path, _ in data["labels"].values()]
    entries = [{"kind": kind, "path": relative(path, run), "sha256": sha256(path), "bytes": path.stat().st_size}
               for kind, path in sources]
    entries.append({"kind": "full", "path": relative(full_path, run), "sha256": digest(encoded(full)), "bytes": len(encoded(full))})
    freeze = {"schema_version": "1.0", "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
              "collections": {"public": relative(public_dir, run), "truth": relative(truth_dir, run)}, "files": entries}
    context = {"protocol": data["protocol"], "method": method, "full": full,
               "freeze_sha256": digest(encoded(freeze)), "full_sha256": digest(encoded(full))}
    artifacts = {full_path: full, freeze_path: freeze}
    jobs = []
    for stage in INITIAL:
        job = make_job(stage, context)
        path = job_path(run, stage)
        artifacts[path] = job
        jobs.append({"stage": stage, "job": relative(path, run), "sha256": digest(encoded(job))})
    manifest = {"schema_version": "1.0", "batch": "batch01", "questions": 8, "jobs": jobs,
                "freeze_sha256": context["freeze_sha256"], "validation": data["report"], "models_executed": False}
    artifacts[run / "manifest.json"] = manifest
    require(all(sha256(path) == entry["sha256"] for (_, path), entry in zip(sources, entries)), "Sources changed during prepare")
    write_new_files(artifacts)
    return manifest


def verify_freeze(run):
    run = Path(run).resolve()
    freeze_path = run / "freeze.json"
    freeze = read_json(freeze_path)
    require(isinstance(freeze.get("files"), list) and freeze["files"], "Invalid freeze manifest")
    problems, seen = [], set()
    for entry in freeze["files"]:
        path = (run / entry["path"]).resolve()
        require(path not in seen, "Duplicate frozen file")
        seen.add(path)
        if not path.is_file() or sha256(path) != entry["sha256"]:
            problems.append({"kind": entry["kind"], "problem": "missing_or_changed", "path": entry["path"]})
    for kind in ("public", "truth"):
        directory = (run / freeze["collections"][kind]).resolve()
        expected = {(run / e["path"]).resolve() for e in freeze["files"] if e["kind"] == kind}
        if expected != set(directory.glob("*.json")):
            problems.append({"kind": kind, "problem": "file_inventory_changed"})
    return {"ok": not problems, "files_verified": len(seen), "freeze_sha256": sha256(freeze_path), "problems": problems}


def load_context(run):
    run = Path(run).resolve()
    checked = verify_freeze(run)
    require(checked["ok"], "Frozen inputs are missing or changed")
    freeze = read_json(run / "freeze.json")
    paths = {}
    for kind in ("protocol", "method", "full"):
        found = [run / entry["path"] for entry in freeze["files"] if entry["kind"] == kind]
        require(len(found) == 1, "Freeze must contain exactly one " + kind)
        paths[kind] = found[0].resolve()
    data = validate_dataset(run / freeze["collections"]["public"], run / freeze["collections"]["truth"], paths["protocol"])
    full = read_json(paths["full"])
    require(full == full_input(data["public"]), "Full archive differs from frozen public input")
    return {**data, "method": read_method(paths["method"], data["protocol"]), "full": full,
            "freeze_sha256": checked["freeze_sha256"], "full_sha256": sha256(paths["full"])}


def validate_response(job, output):
    if job["stage"] in NEXT:
        exact_keys(output, {"notes"}, "stage1 output")
        require(isinstance(output["notes"], str), "notes must be a string, including any embedded JSON")
        require(len(output["notes"]) <= job["output_schema"]["properties"]["notes"]["maxLength"], "Notes exceed character limit")
        return output["notes"]
    exact_keys(output, {"predictions"}, "final output")
    require(isinstance(output["predictions"], list), "predictions must be a list")
    expected, seen = {q["id"] for q in job["questions"]}, set()
    for prediction in output["predictions"]:
        exact_keys(prediction, PREDICTION_KEYS, "prediction")
        qid = prediction["question_id"]
        require(isinstance(qid, str) and qid in expected and qid not in seen, "Unknown or duplicate prediction question")
        value, confidence = prediction["value"], prediction["confidence"]
        require(value is None or isinstance(value, str) and bool(value.strip()), "value must be nonempty text or null")
        require(type(confidence) in (int, float) and math.isfinite(confidence) and 0 <= confidence <= 1, "Invalid confidence")
        require(value is not None or confidence == 0, "A null answer requires confidence=0")
        strings(prediction["source_ids"], "prediction.source_ids")
        require(isinstance(prediction["explanation"], str), "explanation must be a string")
        seen.add(qid)
    require(seen == expected, "Final output must cover all eight questions exactly once")
    return output["predictions"]


def validate_receipt(job_path_, output_path, receipt_path, expected_model):
    receipt = read_json(receipt_path)
    required = {"agent_id", "configured_model", "reasoning_effort", "fresh_context", "job_sha256", "output_sha256"}
    require(isinstance(receipt, dict) and required <= set(receipt), "Receipt is missing mandatory execution fields")
    text(receipt["agent_id"], "receipt.agent_id")
    require(receipt["agent_id"].strip().lower() not in UNKNOWN, "Actual agent_id is required")
    for key, expected in expected_model.items():
        require(receipt[key] == expected, "Receipt configured model/effort mismatch: " + key)
    require(receipt["fresh_context"] is True, "Receipt must confirm a fresh reader context")
    require(receipt["job_sha256"] == sha256(job_path_), "Receipt job SHA mismatch")
    require(receipt["output_sha256"] == sha256(output_path), "Receipt output SHA mismatch")
    return receipt


def tracked(path, snapshot):
    path = Path(path).resolve()
    observed = sha256(path)
    require(path not in snapshot or snapshot[path] == observed, "Artifact changed while being read")
    snapshot[path] = observed
    return path


def register_execution(executions, stage, receipt):
    if executions is None:
        return
    identity = receipt["agent_id"].strip()
    require(stage not in executions or executions[stage] == identity, "Conflicting identity for the same reader stage")
    require(all(other == stage or recorded != identity for other, recorded in executions.items()),
            "All six fresh reader stages require distinct actual agent_ids")
    executions[stage] = identity


def checked_job(run, stage, context, snapshot, executions=None):
    path = tracked(job_path(run, stage), snapshot)
    expected = make_job(stage, context)
    if stage in NEXT.values():
        previous = next(key for key, value in NEXT.items() if value == stage)
        link_path = tracked(Path(run) / "stage_links" / (STAGE_ARM[stage] + ".json"), snapshot)
        link = read_json(link_path)
        exact_keys(link, {"previous_stage", "output", "receipt", "job_sha256", "output_sha256", "receipt_sha256"}, "stage link")
        require(link["previous_stage"] == previous, "Wrong predecessor stage")
        previous_job = checked_job(run, previous, context, snapshot, executions)
        output_path = tracked(Path(run) / link["output"], snapshot)
        receipt_path = tracked(Path(run) / link["receipt"], snapshot)
        predecessor = {key: link[key] for key in ("job_sha256", "output_sha256", "receipt_sha256")}
        for key, source in (("job_sha256", job_path(run, previous)), ("output_sha256", output_path), ("receipt_sha256", receipt_path)):
            require(link[key] == sha256(source), "Predecessor artifact SHA mismatch")
        receipt = validate_receipt(job_path(run, previous), output_path, receipt_path, model_config(context["protocol"]))
        register_execution(executions, previous, receipt)
        notes = validate_response(previous_job, read_json(output_path))
        expected = make_job(stage, context, notes, predecessor)
    require(sha256(path) == digest(encoded(expected)), "Prepared job was changed or does not match its frozen inputs")
    return expected


def next_job(run, stage, output_path, receipt_path):
    require(stage in NEXT, "Only a notes stage has a next stage")
    run = Path(run).resolve()
    context, snapshot = load_context(run), {}
    previous_job = checked_job(run, stage, context, snapshot)
    output_path, receipt_path = tracked(output_path, snapshot), tracked(receipt_path, snapshot)
    notes = validate_response(previous_job, read_json(output_path))
    validate_receipt(job_path(run, stage), output_path, receipt_path, model_config(context["protocol"]))
    predecessor = {"job_sha256": sha256(job_path(run, stage)), "output_sha256": sha256(output_path),
                   "receipt_sha256": sha256(receipt_path)}
    link = {"previous_stage": stage, "output": relative(output_path, run), "receipt": relative(receipt_path, run), **predecessor}
    following = make_job(NEXT[stage], context, notes, predecessor)
    require(all(sha256(path) == value for path, value in snapshot.items()), "Stage1 artifacts changed")
    require(verify_freeze(run)["ok"], "Frozen inputs changed during next")
    destination = job_path(run, NEXT[stage])
    write_new_files({run / "stage_links" / (STAGE_ARM[stage] + ".json"): link, destination: following})
    return {"job": str(destination), "sha256": sha256(destination), "stage": NEXT[stage], "questions": 8}


def normalized(value):
    return unicodedata.normalize("NFKC", value).strip()


def metrics(rows):
    n, correct, answered = len(rows), sum(r["correct"] for r in rows), sum(r["answered"] for r in rows)
    return {"n": n, "correct": correct, "accuracy": correct / n, "answered": answered,
            "coverage": answered / n, "precision_among_answered": correct / answered if answered else None,
            "high_confidence_errors_ge_0_8": sum(r["answered"] and not r["correct"] and r["confidence"] >= .8 for r in rows),
            "citations": {"total": sum(r["citations"] for r in rows), "existing": sum(r["existing"] for r in rows),
                          "unknown": sum(r["citations"] - r["existing"] for r in rows),
                          "predictions_with_unknown_ids": sum(r["existing"] < r["citations"] for r in rows)}}


def score(run, manifest_path, destination):
    run, manifest_path = Path(run).resolve(), Path(manifest_path).resolve()
    context, snapshot = load_context(run), {}
    tracked(manifest_path, snapshot)
    manifest = read_json(manifest_path)
    require(isinstance(manifest.get("runs"), list) and len(manifest["runs"]) == 4, "Scoring requires all four complete final arms")
    arms, executions = {}, {}
    available = {r["id"] for circle in context["full"]["circles"] for r in circle["records"]}
    for entry in manifest["runs"]:
        require(isinstance(entry, dict) and {"arm", "output", "receipt"} <= set(entry), "Manifest entry needs arm/output/receipt")
        arm = entry["arm"]
        require(arm in FINAL and arm not in arms, "Unknown or duplicate final arm")
        require(entry.get("batch", "batch01") == "batch01", "Only batch01 is valid")
        path = job_path(run, FINAL[arm])
        if "job" in entry:
            require((manifest_path.parent / entry["job"]).resolve() == path, "Manifest job does not match prepared final job")
        job = checked_job(run, FINAL[arm], context, snapshot, executions)
        output_path = tracked(manifest_path.parent / entry["output"], snapshot)
        receipt_path = tracked(manifest_path.parent / entry["receipt"], snapshot)
        receipt = validate_receipt(path, output_path, receipt_path, model_config(context["protocol"]))
        register_execution(executions, FINAL[arm], receipt)
        rows = {}
        for prediction in validate_response(job, read_json(output_path)):
            qid, value = prediction["question_id"], prediction["value"]
            answer = context["answers"][qid]
            acceptable = {normalized(x) for x in [answer["value"]] + answer["aliases"]}
            rows[qid] = {"correct": value is not None and normalized(value) in acceptable, "answered": value is not None,
                         "confidence": prediction["confidence"], "citations": len(prediction["source_ids"]),
                         "existing": sum(source in available for source in prediction["source_ids"]), "family": answer["family"]}
        arms[arm] = rows
    require(set(arms) == set(FINAL) and set(executions) == set(STAGE_ARM), "Missing final arm or actual reader stage")
    reports = {arm: {**metrics(list(rows.values())), "by_family": {
        family: metrics([row for row in rows.values() if row["family"] == family]) for family in FAMILIES.values()}}
        for arm, rows in arms.items()}
    paired = {}
    for left, right in itertools.combinations(("relation", "free", "strategy_direct", "neutral_direct"), 2):
        gains = sum(arms[left][q]["correct"] and not arms[right][q]["correct"] for q in context["answers"])
        losses = sum(not arms[left][q]["correct"] and arms[right][q]["correct"] for q in context["answers"])
        paired[left + "_vs_" + right] = {"left": left, "right": right, "n": 8, "gains": gains, "losses": losses,
                                        "net_correct": gains - losses, "accuracy_difference": (gains - losses) / 8}
    controls = ("neutral_direct", "strategy_direct", "free")
    numeric_signal = all(paired["relation_vs_" + arm]["net_correct"] > 0
                         and reports["relation"]["high_confidence_errors_ge_0_8"] <= reports[arm]["high_confidence_errors_ge_0_8"]
                         for arm in controls)
    require(all(sha256(path) == value for path, value in snapshot.items()), "Execution artifacts changed during scoring")
    require(verify_freeze(run)["ok"], "Frozen inputs changed during scoring")
    report = {"schema_version": "1.0", "complete": True, "evaluated_targets": 8, "reader_stages_verified": 6,
              "model": model_config(context["protocol"]), "freeze_sha256": context["freeze_sha256"],
              "matching": "Unicode NFKC and outer whitespace trim; frozen canonical value and aliases only.",
              "citation_semantics": "Not assessed. Source-ID existence is separate from exact value recovery.",
              "execution_verification": "Six distinct agent_ids and receipt/hash/configuration consistency checked. Actual dispatch still requires execution-log review; these checks are not cryptographic authentication.",
              "arms": reports, "paired": paired, "preflight_numeric_signal": numeric_signal,
              "supported_gain_verified": False, "efficacy_established": False,
              "interpretation": "Eight-question development only; inspect semantic support for differences before interpreting a positive numeric signal. No 1500-target clearance."}
    write_new_files({Path(destination): report})
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("validate", "prepare"):
        item = sub.add_parser(command)
        item.add_argument("--run", required=True)
        item.add_argument("--public-dir")
        item.add_argument("--truth-dir")
        item.add_argument("--protocol", default=str(HERE / "protocol.json"))
        if command == "prepare":
            item.add_argument("--method", default=str(HERE / "method.json"))
    item = sub.add_parser("verify-freeze")
    item.add_argument("--run", required=True)
    item = sub.add_parser("next")
    item.add_argument("--run", required=True)
    item.add_argument("--stage", choices=sorted(NEXT), required=True)
    item.add_argument("--output", required=True)
    item.add_argument("--receipt", required=True)
    item = sub.add_parser("score")
    item.add_argument("--run", required=True)
    item.add_argument("--manifest", required=True)
    item.add_argument("--destination")
    args = parser.parse_args(argv)
    try:
        if args.command in {"validate", "prepare"}:
            public = args.public_dir or str(Path(args.run) / "assembled/public")
            truth = args.truth_dir or str(Path(args.run) / "assembled/truth")
            result = (validate_dataset(public, truth, args.protocol)["report"] if args.command == "validate" else
                      prepare(public, truth, args.protocol, args.method, args.run))
        elif args.command == "verify-freeze":
            result = verify_freeze(args.run)
        elif args.command == "next":
            result = next_job(args.run, args.stage, args.output, args.receipt)
        else:
            result = score(args.run, args.manifest, args.destination or str(Path(args.run) / "reports/aggregate_results.json"))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0 if result.get("ok", True) else 1
    except (PipelineError, OSError, KeyError, TypeError) as exc:
        print("pipeline error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
