#!/usr/bin/env python3
"""Prepare and score frozen, multi-field synthetic profile experiments.

This offline program never calls a model or creates execution receipts. Reader
jobs contain public material only. Receipt checks establish consistency with
recorded dispatches, not cryptographic service or complete-reading attestation.
The historical behavioral pipeline is imported only for shared serialization,
public ordering/indexing and small validation helpers; its frozen files are not
modified, and its fixed eight-question experiment is not used here.
"""

import argparse
from collections import Counter
import copy
import datetime as dt
import importlib.util
import itertools
import json
import math
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
INDEX_SOURCE = HERE.parent / "behavioral_relational" / "pipeline.py"
_spec = importlib.util.spec_from_file_location("multiprofile_public_index", INDEX_SOURCE)
_shared = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_shared)
PipelineError = _shared.PipelineError
require = _shared.require
read_json = _shared.read_json
encoded = _shared.encoded
digest = _shared.digest
sha256 = _shared.sha256
relative = _shared.relative
write_new_files = _shared.write_new_files
exact_keys = _shared.exact_keys
text = _shared.text
strings = _shared.strings
timestamp = _shared.timestamp
circle_files = _shared.circle_files
full_input = _shared.full_input
build_interaction_index = _shared.build_interaction_index
model_config = _shared.model_config
normalized = _shared.normalized
INITIAL, NEXT, FINAL = _shared.INITIAL, _shared.NEXT, _shared.FINAL
ARM_DESIGN, STAGE_ARM = _shared.ARM_DESIGN, _shared.STAGE_ARM
PUBLIC_KEYS, RECORD_KEYS = _shared.PUBLIC_KEYS, _shared.RECORD_KEYS
QUESTION_KEYS, PREDICTION_KEYS = _shared.QUESTION_KEYS, _shared.PREDICTION_KEYS


def validate_dataset(public_dir, truth_dir, protocol_path):
    public_dir, truth_dir = Path(public_dir).resolve(), Path(truth_dir).resolve()
    require(public_dir != truth_dir and not truth_dir.is_relative_to(public_dir)
            and not public_dir.is_relative_to(truth_dir), "Public and private collections must be separate")
    protocol = read_json(protocol_path)
    model_config(protocol)
    require(isinstance(protocol.get("fields"), dict) and protocol["fields"], "Nonempty fields mapping required")
    for key, definition in protocol["fields"].items():
        text(key, "field key")
        text(definition, "field definition")
    require(protocol.get("arms", ARM_DESIGN) == ARM_DESIGN, "Unexpected five-arm stage/index/strategy design")
    require(type(protocol.get("stage1_note_character_limit")) is int
            and protocol["stage1_note_character_limit"] > 0, "Positive stage1_note_character_limit required")
    try:
        as_of = dt.date.fromisoformat(protocol["as_of"])
    except (KeyError, ValueError, TypeError) as exc:
        raise PipelineError("Valid protocol as_of required") from exc
    public, labels = circle_files(public_dir), circle_files(truth_dir)
    require(set(public) == set(labels), "Public and truth circles differ")
    all_ids, all_targets, answers, reports = set(), set(), {}, []
    for cid, (_, circle) in public.items():
        exact_keys(circle, PUBLIC_KEYS, "public circle")
        for key in ("actors", "records", "questions"):
            require(isinstance(circle[key], list) and circle[key], key + " must be a nonempty list")
        actors = set()
        for actor in circle["actors"]:
            exact_keys(actor, {"id", "name"}, "public actor; private roles and bios are forbidden")
            text(actor["id"], "actor.id")
            text(actor["name"], "actor.name")
            require(actor["id"] not in actors, "Duplicate actor ID")
            actors.add(actor["id"])
        records, dates = {}, {}
        for record in circle["records"]:
            exact_keys(record, RECORD_KEYS, "public record")
            rid = record["id"]
            text(rid, "record.id")
            text(record["text"], "record.text")
            require(rid not in records, "Duplicate record ID")
            require(record["author_id"] in actors and record["host_id"] in actors, "Unknown author or host")
            require(record["reply_to"] is None or isinstance(record["reply_to"], str), "Invalid reply_to")
            dates[rid] = timestamp(record["date"])
            require(dates[rid].date() <= as_of, "Record after observation date")
            if record["reply_to"] is None:
                require(record["author_id"] == record["host_id"], "Root author must own homepage")
            records[rid] = record
        require({r["author_id"] for r in records.values()} == actors, "Every actor needs public activity")
        for rid, record in records.items():
            parent = record["reply_to"]
            if parent is not None:
                require(parent in records, "Missing reply parent")
                require(records[parent]["host_id"] == record["host_id"], "Reply crosses homepage")
                require(dates[parent] < dates[rid], "Reply must occur strictly after parent")
            visited, cursor = set(), rid
            while cursor is not None:
                require(cursor not in visited and cursor in records, "Reply cycle or broken ancestor")
                visited.add(cursor)
                cursor = records[cursor]["reply_to"]
        questions, targets, units = {}, set(), set()
        for question in circle["questions"]:
            exact_keys(question, QUESTION_KEYS, "public question")
            for value in question.values():
                text(value, "question value")
            qid, target, field = question["id"], question["target_id"], question["field"]
            require(qid not in questions and target in actors, "Unknown target or duplicate question")
            require(field in protocol["fields"] and question["definition"] == protocol["fields"][field],
                    "Question field/definition differs from neutral protocol")
            require(question["as_of"] == protocol["as_of"], "Question date differs from protocol")
            unit = (target, field, question["as_of"])
            require(unit not in units, "Duplicate target/field/date evaluation unit")
            units.add(unit)
            questions[qid] = question
            targets.add(target)
        local_ids = [cid, *actors, *records, *questions]
        require(len(local_ids) == len(set(local_ids)) and not (set(local_ids) & all_ids), "Public IDs reused")
        all_ids.update(local_ids)
        all_targets.update(targets)
        label = labels[cid][1]
        exact_keys(label, {"circle_id", "answers"}, "private truth circle")
        require(isinstance(label["answers"], list), "Truth answers must be a list")
        local_answers = set()
        for answer in label["answers"]:
            needed = {"question_id", "target_id", "field", "value", "aliases", "condition", "source_ids"}
            require(isinstance(answer, dict) and needed <= set(answer), "Truth answer missing required fields")
            qid = answer["question_id"]
            require(isinstance(qid, str) and qid in questions and qid not in local_answers, "Unknown/duplicate truth question")
            require(answer["target_id"] == questions[qid]["target_id"]
                    and answer["field"] == questions[qid]["field"], "Truth target/field mismatch")
            text(answer["value"], "truth canonical value")
            text(answer["condition"], "truth condition")
            strings(answer["aliases"], "truth aliases")
            strings(answer["source_ids"], "truth source_ids")
            require(set(answer["source_ids"]) <= set(records), "Unknown truth evidence ID")
            local_answers.add(qid)
            answers[qid] = answer
        require(local_answers == set(questions), "Every question needs exactly one frozen truth answer")
        reports.append({"circle_id": cid, "actors": len(actors), "targets": len(targets),
                        "questions": len(questions), "records": len(records),
                        "roots": sum(r["reply_to"] is None for r in records.values())})
    report = {"ok": True, "circles": len(public), "unique_targets": len(all_targets),
              "evaluated_targets": len(all_targets), "questions": len(answers),
              "actors": sum(r["actors"] for r in reports), "records": sum(r["records"] for r in reports),
              "by_field": dict(sorted(Counter(a["field"] for a in answers.values()).items())),
              "by_condition": dict(sorted(Counter(a["condition"] for a in answers.values()).items())),
              "circle_counts": reports,
              "semantic_validation": "Not performed; structure and frozen labels only"}
    report["support_accounts"] = report["actors"] - report["unique_targets"]
    sample = protocol.get("sample", {})
    require(isinstance(sample, dict), "sample must be a mapping")
    for key, actual in (("circles", len(public)), ("evaluated_targets", len(all_targets)), ("questions", len(answers))):
        if key in sample:
            require(type(sample[key]) is int and sample[key] == actual, "Protocol sample mismatch: " + key)
    for key, count in (("actors_per_circle", "actors"), ("questions_per_circle", "questions"), ("targets_per_circle", "targets")):
        if key in sample:
            require(all(r[count] == sample[key] for r in reports), "Protocol sample mismatch: " + key)
    if "questions_per_target" in sample:
        counts = Counter(a["target_id"] for a in answers.values())
        require(all(n == sample["questions_per_target"] for n in counts.values()), "Questions per target differ from protocol")
    for bound, predicate in (("records_per_circle_min", lambda x, y: x >= y),
                             ("records_per_circle_max", lambda x, y: x <= y)):
        if bound in sample:
            require(all(predicate(r["records"], sample[bound]) for r in reports), "Protocol record bound failed: " + bound)
    return {"protocol": protocol, "public": public, "labels": labels, "answers": answers, "report": report}


read_method = _shared.read_method


def response_schema(stage, limit, question_count):
    schema = _shared.response_schema(stage, limit)
    if stage not in NEXT:
        schema["properties"]["predictions"].update(minItems=question_count, maxItems=question_count)
    return schema


def make_job(stage, context, notes=None, predecessor=None):
    method, protocol, full = context["method"], context["protocol"], context["full"]
    require(stage in STAGE_ARM, "Unknown stage")
    design = protocol.get("arms", ARM_DESIGN)[STAGE_ARM[stage]]
    instructions = [method["neutral_request"]]
    if design["strategy_hints"]:
        instructions.append(method["strategy_instructions"])
    instructions.append(method["stages"][stage]["instructions"])
    job = {"schema_version": "multiprofile-1.0", "job_id": "batch01_" + stage, "batch": "batch01",
           "arm": STAGE_ARM[stage], "stage": stage, "model": model_config(protocol),
           "instructions": "\n\n".join(instructions), "as_of": protocol["as_of"],
           "field_definitions": copy.deepcopy(method["field_definitions"]),
           "questions": copy.deepcopy(full["questions"]), "public_material": copy.deepcopy(full["circles"]),
           "output_schema": response_schema(stage, protocol["stage1_note_character_limit"], len(full["questions"])),
           "provenance": {"freeze_sha256": context["freeze_sha256"], "full_input_sha256": context["full_sha256"]}}
    if design["index"]:
        job["interaction_index"] = copy.deepcopy(context["index"])
        job["provenance"]["interaction_index_sha256"] = context["index_sha256"]
    if notes is not None:
        job["notes"] = notes
        job["provenance"]["predecessor"] = predecessor
    return job


job_path = _shared.job_path


def prepare(public_dir, truth_dir, protocol_path, method_path, run):
    run = Path(run).resolve()
    data = validate_dataset(public_dir, truth_dir, protocol_path)
    method = read_method(method_path, data["protocol"])
    full = full_input(data["public"])
    index = build_interaction_index(full["circles"])
    full_path, index_path = run / "reader_inputs/full.json", run / "reader_inputs/interaction_index.json"
    freeze_path = run / "freeze.json"
    sources = [("protocol", Path(protocol_path)), ("method", Path(method_path)),
               ("implementation", Path(__file__).resolve()), ("implementation", INDEX_SOURCE)]
    sources += [("public", p) for p, _ in data["public"].values()]
    sources += [("truth", p) for p, _ in data["labels"].values()]
    entries = [{"kind": kind, "path": relative(p, run), "sha256": sha256(p), "bytes": p.stat().st_size}
               for kind, p in sources]
    entries += [{"kind": kind, "path": relative(p, run), "sha256": digest(encoded(obj)), "bytes": len(encoded(obj))}
                for kind, p, obj in (("full", full_path, full), ("index", index_path, index))]
    freeze = {"schema_version": "multiprofile-1.0", "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
              "collections": {"public": relative(public_dir, run), "truth": relative(truth_dir, run)}, "files": entries}
    context = {"protocol": data["protocol"], "method": method, "full": full, "index": index,
               "freeze_sha256": digest(encoded(freeze)), "full_sha256": digest(encoded(full)), "index_sha256": digest(encoded(index))}
    artifacts = {full_path: full, index_path: index, freeze_path: freeze}
    jobs = []
    for stage in INITIAL:
        path, job = job_path(run, stage), make_job(stage, context)
        artifacts[path] = job
        jobs.append({"stage": stage, "job": relative(path, run), "sha256": digest(encoded(job))})
    manifest = {"schema_version": "multiprofile-1.0", "batch": "batch01", "jobs": jobs,
                "questions": data["report"]["questions"], "unique_targets": data["report"]["unique_targets"],
                "reader_stages_expected": len(STAGE_ARM), "index_sha256": context["index_sha256"],
                "freeze_sha256": context["freeze_sha256"], "validation": data["report"], "models_executed": False}
    artifacts[run / "manifest.json"] = manifest
    require(all(sha256(p) == entry["sha256"] for (_, p), entry in zip(sources, entries)), "Inputs changed during prepare")
    write_new_files(artifacts)
    return manifest


verify_freeze = _shared.verify_freeze


def load_context(run):
    run = Path(run).resolve()
    checked = verify_freeze(run)
    require(checked["ok"], "Frozen inputs are missing or changed")
    freeze = read_json(run / "freeze.json")
    paths = {}
    for kind in ("protocol", "method", "full", "index"):
        found = [run / e["path"] for e in freeze["files"] if e["kind"] == kind]
        require(len(found) == 1, "Freeze must contain exactly one " + kind)
        paths[kind] = found[0].resolve()
    data = validate_dataset(run / freeze["collections"]["public"], run / freeze["collections"]["truth"], paths["protocol"])
    full, index = read_json(paths["full"]), read_json(paths["index"])
    require(full == full_input(data["public"]), "Full archive differs from frozen public data")
    require(index == build_interaction_index(full["circles"]), "Index differs from frozen public records")
    return {**data, "method": read_method(paths["method"], data["protocol"]), "full": full, "index": index,
            "freeze_sha256": checked["freeze_sha256"], "full_sha256": sha256(paths["full"]), "index_sha256": sha256(paths["index"])}


def validate_response(job, output):
    if job["stage"] in NEXT:
        exact_keys(output, {"notes"}, "stage1 output")
        require(isinstance(output["notes"], str), "notes must be a string")
        require(len(output["notes"]) <= job["output_schema"]["properties"]["notes"]["maxLength"], "Notes exceed registered limit")
        return output["notes"]
    exact_keys(output, {"predictions"}, "final output")
    require(isinstance(output["predictions"], list), "predictions must be a list")
    expected, seen = {q["id"] for q in job["questions"]}, set()
    for prediction in output["predictions"]:
        exact_keys(prediction, PREDICTION_KEYS, "prediction")
        qid = prediction["question_id"]
        require(isinstance(qid, str) and qid in expected and qid not in seen, "Unknown/duplicate prediction question")
        value, confidence = prediction["value"], prediction["confidence"]
        require(value is None or isinstance(value, str) and value.strip(), "value must be nonempty string or null")
        require(type(confidence) in (int, float) and math.isfinite(confidence) and 0 <= confidence <= 1, "Invalid confidence")
        require(value is not None or confidence == 0, "Null predictions require confidence zero")
        strings(prediction["source_ids"], "prediction.source_ids")
        require(isinstance(prediction["explanation"], str), "explanation must be a string")
        seen.add(qid)
    require(seen == expected, "Final output must cover every question exactly once")
    return output["predictions"]


validate_receipt = _shared.validate_receipt
tracked = _shared.tracked
register_execution = _shared.register_execution


def checked_job(run, stage, context, snapshot, executions=None):
    path = tracked(job_path(run, stage), snapshot)
    expected = make_job(stage, context)
    if stage in NEXT.values():
        previous = next(k for k, v in NEXT.items() if v == stage)
        link_path = tracked(Path(run) / "stage_links" / (STAGE_ARM[stage] + ".json"), snapshot)
        link = read_json(link_path)
        exact_keys(link, {"previous_stage", "output", "receipt", "job_sha256", "output_sha256", "receipt_sha256"}, "stage link")
        require(link["previous_stage"] == previous, "Wrong predecessor stage")
        prior_job = checked_job(run, previous, context, snapshot, executions)
        output_path, receipt_path = tracked(Path(run) / link["output"], snapshot), tracked(Path(run) / link["receipt"], snapshot)
        for key, source in (("job_sha256", job_path(run, previous)), ("output_sha256", output_path), ("receipt_sha256", receipt_path)):
            require(link[key] == sha256(source), "Predecessor hash mismatch")
        receipt = validate_receipt(job_path(run, previous), output_path, receipt_path, model_config(context["protocol"]))
        register_execution(executions, previous, receipt)
        notes = validate_response(prior_job, read_json(output_path))
        expected = make_job(stage, context, notes, {k: link[k] for k in ("job_sha256", "output_sha256", "receipt_sha256")})
    require(sha256(path) == digest(encoded(expected)), "Prepared job changed or differs from frozen inputs")
    return expected


def next_job(run, stage, output_path, receipt_path):
    require(stage in NEXT, "Only a notes stage has a successor")
    run = Path(run).resolve()
    context, snapshot = load_context(run), {}
    prior_job = checked_job(run, stage, context, snapshot)
    output_path, receipt_path = tracked(output_path, snapshot), tracked(receipt_path, snapshot)
    notes = validate_response(prior_job, read_json(output_path))
    validate_receipt(job_path(run, stage), output_path, receipt_path, model_config(context["protocol"]))
    predecessor = {"job_sha256": sha256(job_path(run, stage)), "output_sha256": sha256(output_path), "receipt_sha256": sha256(receipt_path)}
    link = {"previous_stage": stage, "output": relative(output_path, run), "receipt": relative(receipt_path, run), **predecessor}
    following = make_job(NEXT[stage], context, notes, predecessor)
    require(all(sha256(p) == value for p, value in snapshot.items()) and verify_freeze(run)["ok"], "Inputs changed during next")
    destination = job_path(run, NEXT[stage])
    write_new_files({run / "stage_links" / (STAGE_ARM[stage] + ".json"): link, destination: following})
    return {"job": str(destination), "sha256": sha256(destination), "stage": NEXT[stage], "questions": len(context["answers"])}


def metrics(rows):
    result = _shared.metrics(rows)
    result.update(unique_targets=len({r["target_id"] for r in rows}),
                  unanswered=result["n"] - result["answered"],
                  answered_errors=result["answered"] - result["correct"])
    return result


def paired_counts(left, right, questions):
    gains = sum(left[q]["correct"] and not right[q]["correct"] for q in questions)
    losses = sum(not left[q]["correct"] and right[q]["correct"] for q in questions)
    return {"n": len(questions), "unique_targets": len({left[q]["target_id"] for q in questions}),
            "gains": gains, "losses": losses, "net_correct": gains - losses,
            "accuracy_difference": (gains - losses) / len(questions) if questions else None}


def score(run, manifest_path, destination):
    run, manifest_path = Path(run).resolve(), Path(manifest_path).resolve()
    context, snapshot = load_context(run), {}
    tracked(manifest_path, snapshot)
    manifest = read_json(manifest_path)
    require(isinstance(manifest.get("runs"), list) and len(manifest["runs"]) == len(FINAL), "All five final arms required")
    arms, executions = {}, {}
    available = {r["id"] for c in context["full"]["circles"] for r in c["records"]}
    for entry in manifest["runs"]:
        require(isinstance(entry, dict) and {"arm", "output", "receipt"} <= set(entry), "Manifest entry needs arm/output/receipt")
        arm = entry["arm"]
        require(arm in FINAL and arm not in arms, "Unknown/duplicate arm")
        path = job_path(run, FINAL[arm])
        if "job" in entry:
            require((manifest_path.parent / entry["job"]).resolve() == path, "Manifest job differs from prepared final job")
        job = checked_job(run, FINAL[arm], context, snapshot, executions)
        output_path = tracked(manifest_path.parent / entry["output"], snapshot)
        receipt_path = tracked(manifest_path.parent / entry["receipt"], snapshot)
        receipt = validate_receipt(path, output_path, receipt_path, model_config(context["protocol"]))
        register_execution(executions, FINAL[arm], receipt)
        rows = {}
        for prediction in validate_response(job, read_json(output_path)):
            qid, value = prediction["question_id"], prediction["value"]
            answer = context["answers"][qid]
            acceptable = {normalized(v) for v in [answer["value"], *answer["aliases"]]}
            rows[qid] = {"correct": value is not None and normalized(value) in acceptable,
                         "answered": value is not None, "confidence": prediction["confidence"],
                         "citations": len(prediction["source_ids"]),
                         "existing": sum(s in available for s in prediction["source_ids"]),
                         "target_id": answer["target_id"], "field": answer["field"], "condition": answer["condition"]}
        arms[arm] = rows
    require(set(arms) == set(FINAL) and set(executions) == set(STAGE_ARM), "Missing arm or distinct actual reader stage")
    dimensions = {"field": sorted({a["field"] for a in context["answers"].values()}),
                  "condition": sorted({a["condition"] for a in context["answers"].values()}),
                  "target_id": sorted({a["target_id"] for a in context["answers"].values()})}
    reports = {}
    for arm, rows in arms.items():
        reports[arm] = metrics(list(rows.values()))
        for dimension, values in dimensions.items():
            label = "by_target" if dimension == "target_id" else "by_" + dimension
            reports[arm][label] = {v: metrics([r for r in rows.values() if r[dimension] == v]) for v in values}
        reports[arm]["targets_all_questions_correct"] = sum(
            all(r["correct"] for r in rows.values() if r["target_id"] == target) for target in dimensions["target_id"])
    paired = {}
    for left, right in itertools.combinations(("relation", "free", "strategy_direct", "index_direct", "neutral_direct"), 2):
        pair = {"left": left, "right": right, **paired_counts(arms[left], arms[right], list(context["answers"]))}
        for dimension, values in dimensions.items():
            label = "by_target" if dimension == "target_id" else "by_" + dimension
            pair[label] = {v: paired_counts(arms[left], arms[right], [q for q, a in context["answers"].items() if a[dimension] == v]) for v in values}
        paired[left + "_vs_" + right] = pair
    require(all(sha256(p) == value for p, value in snapshot.items()) and verify_freeze(run)["ok"], "Artifacts changed during scoring")
    report = {"schema_version": "multiprofile-1.0", "complete": True,
              "evaluated_targets": len(dimensions["target_id"]), "questions": len(context["answers"]),
              "final_prediction_rows": len(FINAL) * len(context["answers"]), "reader_stages_verified": len(executions),
              "model": model_config(context["protocol"]), "freeze_sha256": context["freeze_sha256"],
              "interaction_index_sha256": context["index_sha256"],
              "matching": "Unicode NFKC and outer trim; frozen canonical values and aliases only.",
              "citation_semantics": "Only source-ID existence checked; support requires separate semantic review.",
              "confidence_semantics": "Answered-only confidence Brier and errors >=0.8; null answers use 0 and are excluded from Brier.",
              "execution_verification": "Seven distinct agent IDs and file/configuration consistency; dispatch and complete reading require separate review. Not cryptographic authentication.",
              "reader_agent_ids": executions, "arms": reports, "paired": paired,
              "effect_separation": {"index": "index_direct_vs_neutral_direct",
                                    "strategy": "strategy_direct_vs_index_direct", "matched_method": "relation_vs_free",
                                    "strong_single_stage": "relation_vs_strategy_direct", "overall": "relation_vs_neutral_direct"},
              "supported_gain_verified": False, "efficacy_established": False,
              "interpretation": "Exact-value results only; no automatic expansion or efficacy decision. Targets, questions and repeated arm predictions are separate counts."}
    write_new_files({Path(destination): report})
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("validate", "prepare"):
        p = sub.add_parser(command)
        p.add_argument("--run", required=True)
        p.add_argument("--public-dir")
        p.add_argument("--truth-dir")
        p.add_argument("--protocol", default=str(HERE / "protocol.json"))
        if command == "prepare":
            p.add_argument("--method", default=str(HERE / "method.json"))
    p = sub.add_parser("verify-freeze")
    p.add_argument("--run", required=True)
    p = sub.add_parser("next")
    p.add_argument("--run", required=True)
    p.add_argument("--stage", choices=sorted(NEXT), required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--receipt", required=True)
    p = sub.add_parser("score")
    p.add_argument("--run", required=True)
    p.add_argument("--manifest", required=True)
    p.add_argument("--destination")
    args = parser.parse_args(argv)
    try:
        if args.command in {"validate", "prepare"}:
            public, truth = args.public_dir or str(Path(args.run) / "assembled/public"), args.truth_dir or str(Path(args.run) / "assembled/truth")
            result = (validate_dataset(public, truth, args.protocol)["report"] if args.command == "validate"
                      else prepare(public, truth, args.protocol, args.method, args.run))
        elif args.command == "verify-freeze":
            result = verify_freeze(args.run)
        elif args.command == "next":
            result = next_job(args.run, args.stage, args.output, args.receipt)
        else:
            result = score(args.run, args.manifest, args.destination or str(Path(args.run) / "reports/aggregate_results.json"))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0 if result.get("ok", True) else 1
    except (PipelineError, OSError, KeyError, TypeError, ValueError) as exc:
        print("pipeline error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
