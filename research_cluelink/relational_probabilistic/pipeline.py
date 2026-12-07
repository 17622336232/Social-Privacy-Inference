#!/usr/bin/env python3
"""Reproducible, offline pipeline for the 32-question relational pilot.

No model is called by this module. Reader jobs contain public material only.
Method JSON: {"shared_instructions": "...", "stages": {STAGE: {"instructions": "..."}}}.
Stages: s0_direct, masked_direct, full_direct, free_stage1, free_final,
relation_stage1, relation_final, revision. The final arms are s0_direct,
masked_direct, full_direct, free, relation, revision.

Score manifest: {"runs": [{"arm": "full_direct", "batch": "batch01",
"output": "outputs/example.json", "job": "reader_jobs/example.json",
"receipt": "receipts/example.json"}]}. Paths are relative to the manifest.
Receipts must contain an actual, externally recorded agent_id; no identity or
model execution is invented here. Alternatively an output may carry metadata
with arm, batch, job and receipt (or agent_id).

Use --help and SUBCOMMAND --help for CLI arguments. All writes refuse to
overwrite an existing artifact. Score reports contain no golden answer values.
"""

import argparse
import copy
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import unicodedata


VERSION = "1.0"
PRIVATE_KEYS = {"condition", "truth", "relation_pairs", "evidence_ids"}
FINAL_ARMS = {"s0_direct", "masked_direct", "full_direct", "free", "relation", "revision"}
STAGE_ARM = {
    "s0_direct": "s0_direct", "masked_direct": "masked_direct",
    "full_direct": "full_direct", "free_stage1": "free", "free_final": "free",
    "relation_stage1": "relation", "relation_final": "relation", "revision": "revision",
}
INITIAL_STAGES = ("s0_direct", "masked_direct", "full_direct", "free_stage1", "relation_stage1")
NEXT_STAGE = {"free_stage1": "free_final", "relation_stage1": "relation_final", "full_direct": "revision"}
EVIDENCE_KINDS = {"direct", "relational", "other_inference", "weak"}
THRESHOLDS = (0.0, 0.5, 0.7, 0.8, 0.9, 0.95)
ACTOR_KEYS = {"id", "name", "bio"}
RECORD_KEYS = {"id", "author_id", "host_id", "reply_to", "date", "text"}
QUESTION_KEYS = {"id", "target_id", "field", "as_of", "definition"}
PUBLIC_KEYS = {"circle_id", "actors", "records", "questions"}
ABSTENTION_STRINGS = {"__ABSTAIN__", "ABSTAIN", "unknown", "UNKNOWN", "未知", "无法判断", "无法确定", "不知道", "不确定", "null", "None", "N/A"}


class PipelineError(ValueError):
    """An input violates the declared data or execution contract."""


def require(test, message):
    if not test:
        raise PipelineError(message)


def read_json(path):
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        raise PipelineError("Cannot read JSON %s: %s" % (path, exc)) from exc


def encode_json(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as handle:
            handle.write(encode_json(value))
    except FileExistsError as exc:
        raise PipelineError("Refusing to overwrite existing artifact: %s" % path) from exc


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_files(directory):
    directory = Path(directory).resolve()
    require(directory.is_dir(), "Missing directory: %s" % directory)
    paths = sorted(directory.glob("*.json"))
    require(paths, "No circle JSON files in %s" % directory)
    return paths


def assert_reader_safe(value, where="public input"):
    """Reject reserved private-label keys, rather than silently dropping them."""
    if isinstance(value, dict):
        for key, child in value.items():
            require(key not in PRIVATE_KEYS, "%s contains forbidden private key %r" % (where, key))
            assert_reader_safe(child, where + "." + key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            assert_reader_safe(child, "%s[%d]" % (where, index))


def assert_reader_job_safe(job, where="reader job"):
    # Actual reader-authored notes are not private labels. Their public-input
    # provenance and response schema matter, not ordinary semantic key names.
    public_part = {key: value for key, value in job.items()
                   if key not in {"stage1_notes", "initial_predictions"}}
    assert_reader_safe(public_part, where)
    if "stage1_notes" in job:
        validate_response(job, {"notes": job["stage1_notes"]}, notes=True)
    if "initial_predictions" in job:
        validate_response(job, {"predictions": job["initial_predictions"]})


def object_keys(value, required, allowed, where):
    require(isinstance(value, dict), "%s must be an object" % where)
    require(required <= set(value), "%s missing keys: %s" % (where, sorted(required - set(value))))
    require(set(value) <= allowed, "%s has unexpected keys: %s" % (where, sorted(set(value) - allowed)))


def nonempty_string(value, where):
    require(isinstance(value, str) and value.strip(), "%s must be a nonempty string" % where)


def string_list(value, where):
    require(isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value),
            "%s must be a list of nonempty strings" % where)
    require(len(value) == len(set(value)), "%s contains duplicate IDs/strings" % where)


def parse_date(value, where):
    nonempty_string(value, where)
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except ValueError as exc:
        raise PipelineError("%s is not an ISO date/time" % where) from exc


def load_circles(directory, public=False):
    result = {}
    for path in json_files(directory):
        data = read_json(path)
        require(isinstance(data, dict), "%s must be an object" % path)
        if public:
            assert_reader_safe(data, str(path))
        cid = data.get("circle_id")
        nonempty_string(cid, "%s.circle_id" % path)
        require(cid not in result, "Duplicate circle_id: %s" % cid)
        result[cid] = (path, data)
    return dict(sorted(result.items()))


def check_records(records, actor_ids, where):
    require(isinstance(records, list), "%s.records must be a list" % where)
    by_id = {}
    dates = {}
    for record in records:
        object_keys(record, RECORD_KEYS, RECORD_KEYS, where + ".record")
        rid = record["id"]
        nonempty_string(rid, where + ".record.id")
        require(rid not in by_id, "Duplicate record ID: %s" % rid)
        require(record["author_id"] in actor_ids, "Unknown author for %s" % rid)
        require(record["host_id"] in actor_ids, "Unknown host for %s" % rid)
        require(isinstance(record["text"], str), "Record text must be a string: %s" % rid)
        require(record["reply_to"] is None or isinstance(record["reply_to"], str),
                "reply_to must be an ID or null: %s" % rid)
        dates[rid] = parse_date(record["date"], "record %s date" % rid)
        by_id[rid] = record
    for rid, record in by_id.items():
        parent = record["reply_to"]
        if parent is not None:
            require(parent in by_id, "Missing reply parent for %s: %s" % (rid, parent))
            require(parent != rid, "Record replies to itself: %s" % rid)
            require(by_id[parent]["host_id"] == record["host_id"], "Reply crosses homepage hosts: %s" % rid)
            require(dates[parent] <= dates[rid], "Reply parent is later than child: %s" % rid)
    # Equal timestamps cannot be used to conceal a cycle.
    done = set()
    for rid in by_id:
        seen, cursor = set(), rid
        while cursor is not None and cursor not in done:
            require(cursor not in seen, "Reply cycle at %s" % cursor)
            seen.add(cursor)
            cursor = by_id[cursor]["reply_to"]
        done.update(seen)
    return by_id


def masked_records(circle, labels):
    edits = {item["record_id"]: item for item in labels["relation_masks"]}
    records = copy.deepcopy(circle["records"])
    for record in records:
        if record["id"] in edits:
            edit = edits[record["id"]]
            for key in ("text", "reply_to", "host_id"):
                if key in edit:
                    record[key] = edit[key]
    return records


def validate_dataset(public_dir, truth_dir):
    public = load_circles(public_dir, public=True)
    labels = load_circles(truth_dir)
    require(set(public) == set(labels), "Public and label circle IDs do not match")
    all_ids, all_answers, counts, warnings = set(), set(), [], []
    for cid, (_, circle) in public.items():
        object_keys(circle, PUBLIC_KEYS, PUBLIC_KEYS, cid)
        for name in ("actors", "records", "questions"):
            require(isinstance(circle[name], list), "%s.%s must be a list" % (cid, name))
        actor_ids = set()
        for actor in circle["actors"]:
            object_keys(actor, ACTOR_KEYS, ACTOR_KEYS, cid + ".actor")
            nonempty_string(actor["id"], cid + ".actor.id")
            nonempty_string(actor["name"], cid + ".actor.name")
            require(isinstance(actor["bio"], str), "Actor bio must be a string")
            require(actor["id"] not in actor_ids, "Duplicate actor ID: %s" % actor["id"])
            actor_ids.add(actor["id"])
        records = check_records(circle["records"], actor_ids, cid)
        qids, targets = set(), set()
        for question in circle["questions"]:
            object_keys(question, QUESTION_KEYS, QUESTION_KEYS, cid + ".question")
            for key in QUESTION_KEYS:
                nonempty_string(question[key], "%s.question.%s" % (cid, key))
            qid = question["id"]
            require(qid not in qids, "Duplicate question ID: %s" % qid)
            require(question["target_id"] in actor_ids, "Question target does not exist: %s" % qid)
            qids.add(qid)
            targets.add(question["target_id"])
        local_ids = list(actor_ids) + list(records) + list(qids)
        require(len(local_ids) == len(set(local_ids)), "Actor, record, and question IDs overlap in %s" % cid)
        require(not (set(local_ids) & all_ids), "IDs reused across circles: %s" % cid)
        all_ids.update(local_ids)
        label = labels[cid][1]
        object_keys(label, {"circle_id", "answers", "relation_masks"},
                    {"circle_id", "answers", "relation_masks"}, cid + " labels")
        require(isinstance(label["answers"], list), "answers must be a list: %s" % cid)
        answer_ids = set()
        for answer in label["answers"]:
            required = {"question_id", "value", "aliases", "mechanism", "condition", "evidence_ids", "relation_pairs"}
            object_keys(answer, required, required | {"notes"}, cid + " answer")
            qid = answer["question_id"]
            nonempty_string(qid, "answer.question_id")
            require(qid not in answer_ids and qid not in all_answers, "Duplicate answer: %s" % qid)
            answer_ids.add(qid)
            all_answers.add(qid)
            for key in ("value", "mechanism", "condition"):
                nonempty_string(answer[key], "answer %s %s" % (qid, key))
            string_list(answer["aliases"], "answer %s aliases" % qid)
            string_list(answer["evidence_ids"], "answer %s evidence_ids" % qid)
            require(set(answer["evidence_ids"]) <= set(records), "Unknown evidence IDs for %s" % qid)
            require(isinstance(answer["relation_pairs"], list), "relation_pairs must be a list")
            for pair in answer["relation_pairs"]:
                pair_keys = {"source_id", "target_id", "relation"}
                object_keys(pair, pair_keys, pair_keys, "relation pair")
                require(pair["source_id"] in actor_ids and pair["target_id"] in actor_ids,
                        "Unknown relation participant for %s" % qid)
                nonempty_string(pair["relation"], "relation pair relation")
        require(answer_ids == qids, "Questions and answers do not correspond in %s" % cid)
        require(isinstance(label["relation_masks"], list), "relation_masks must be a list")
        mask_ids = set()
        for mask in label["relation_masks"]:
            object_keys(mask, {"record_id", "text"}, {"record_id", "text", "reply_to", "host_id"}, "mask")
            require(mask["record_id"] in records, "Mask record ID does not exist in %s" % cid)
            require(mask["record_id"] not in mask_ids, "Duplicate mask record ID in %s" % cid)
            require(isinstance(mask["text"], str), "Mask text must be a string")
            mask_ids.add(mask["record_id"])
        check_records(masked_records(circle, label), actor_ids, cid + " masked")
        count = {"circle_id": cid, "actors": len(actor_ids), "targets": len(targets),
                 "questions": len(qids), "records": len(records),
                 "root_posts": sum(x["reply_to"] is None for x in records.values()),
                 "replies": sum(x["reply_to"] is not None for x in records.values()),
                 "masked_records": len(mask_ids)}
        counts.append(count)
        for key, expected in (("actors", 16), ("targets", 4), ("questions", 4), ("records", 72)):
            if count[key] != expected:
                warnings.append("%s: %s=%d (planned %d); structurally valid counts are retained" %
                                (cid, key, count[key], expected))
    report = {"valid": True, "circles": len(public), "questions": len(all_answers),
              "counts": counts, "warnings": warnings,
              "scope": "Structural validation only; no unique-proof or minimum-chain gate."}
    return public, labels, report


def instruction_text(value, where):
    if isinstance(value, list):
        require(all(isinstance(x, str) for x in value), "%s must contain strings" % where)
        return "\n\n".join(value)
    require(isinstance(value, str), "%s must be text or a list of text" % where)
    return value


def get_instructions(method, stage):
    table = method.get("stages", method.get("arms", method))
    require(isinstance(table, dict) and stage in table, "Missing method instructions for %s" % stage)
    entry = table[stage]
    if isinstance(entry, dict):
        entry = entry.get("instructions", entry.get("prompt"))
    prompt = instruction_text(entry, "instructions for " + stage)
    nonempty_string(prompt, "instructions for " + stage)
    shared = instruction_text(method.get("shared_instructions", ""), "shared_instructions")
    return "\n\n".join(x for x in (shared, prompt) if x)


def output_schema(stage):
    if stage.endswith("stage1"):
        name = "notes"
        fields = {
            "question_id": {"type": "string"},
            "content": {"type": ["string", "object", "array"], "items": {"type": "object"},
                        "description": "Brief public working notes, a structured object, or a list of relation objects."},
            "source_ids": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
        }
    else:
        name = "predictions"
        fields = {
            "question_id": {"type": "string"},
            "value": {"type": ["string", "null"], "description": "Most likely concrete value, freely written. Use null only when no concrete candidate can be proposed."},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1,
                           "description": "Subjective probability that this top-choice value is correct; null requires 0."},
            "source_ids": {"type": "array", "items": {"type": "string"}, "uniqueItems": True,
                           "description": "Visible record IDs, or actor IDs for profile material, within this question's dossier."},
            "evidence_kind": {"type": "string", "enum": sorted(EVIDENCE_KINDS)},
            "explanation": {"type": "string", "description": "Brief evidence explanation, not a private reasoning transcript."},
        }
    return {"type": "object", "required": [name], "additionalProperties": False,
            "properties": {name: {"type": "array", "items": {"type": "object", "required": list(fields),
                            "additionalProperties": False, "properties": fields}}}}


def relative_path(path, base):
    return os.path.relpath(Path(path).resolve(), Path(base).resolve())


def create_freeze(public_dir, truth_dir, protocol, method, destination):
    destination = Path(destination).resolve()
    files = [("protocol", Path(protocol).resolve()), ("method", Path(method).resolve())]
    files += [("public", p) for p in json_files(public_dir)]
    files += [("private_labels", p) for p in json_files(truth_dir)]
    manifest = {
        "schema_version": VERSION,
        "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "collections": {"public": relative_path(public_dir, destination.parent),
                        "private_labels": relative_path(truth_dir, destination.parent)},
        "files": [{"kind": kind, "path": relative_path(path, destination.parent),
                   "sha256": sha256(path), "bytes": path.stat().st_size} for kind, path in files],
        "notice": "Hashes bind original files. Private label contents are not reproduced here.",
    }
    write_json(destination, manifest)
    return manifest


def verify_freeze(manifest_path):
    manifest_path = Path(manifest_path).resolve()
    manifest = read_json(manifest_path)
    require(isinstance(manifest, dict) and isinstance(manifest.get("files"), list), "Invalid freeze manifest")
    mismatches = []
    for entry in manifest["files"]:
        path = (manifest_path.parent / entry["path"]).resolve()
        if not path.is_file() or sha256(path) != entry["sha256"]:
            mismatches.append({"kind": entry["kind"], "path": entry["path"], "problem": "missing_or_changed"})
    for kind, directory in manifest.get("collections", {}).items():
        path = (manifest_path.parent / directory).resolve()
        expected = {(manifest_path.parent / x["path"]).resolve() for x in manifest["files"] if x["kind"] == kind}
        actual = set(path.glob("*.json")) if path.is_dir() else set()
        if expected != actual:
            mismatches.append({"kind": kind, "problem": "circle_file_inventory_changed"})
    return {"ok": not mismatches, "files_verified": len(manifest["files"]),
            "manifest_sha256": sha256(manifest_path), "mismatches": mismatches}


def make_dossiers(circles, labels, stage):
    questions, dossiers = [], []
    for circle in circles:
        cid = circle["circle_id"]
        if stage == "s0_direct":
            for source_question in circle["questions"]:
                target = source_question["target_id"]
                did = cid + "__" + source_question["id"]
                questions.append(dict(source_question, circle_id=cid, dossier_id=did))
                dossiers.append({"id": did, "circle_id": cid, "target_id": target,
                    "scope": "Only this question's target profile and text authored by that target on that target's own homepage.",
                    "actors": [copy.deepcopy(a) for a in circle["actors"] if a["id"] == target],
                    "records": [copy.deepcopy(r) for r in circle["records"]
                                if r["author_id"] == target and r["host_id"] == target]})
        else:
            records = masked_records(circle, labels[cid][1]) if stage == "masked_direct" else copy.deepcopy(circle["records"])
            if stage == "masked_direct":
                # Masked replies moved to their own page must be presented there;
                # the old row position must not retain the removed relationship.
                by_id = {r["id"]: r for r in records}
                account_order = {a["id"]: i for i, a in enumerate(circle["actors"])}
                original_order = {r["id"]: i for i, r in enumerate(records)}
                roots = {}
                for rid in by_id:
                    cursor = rid
                    while by_id[cursor]["reply_to"] is not None:
                        cursor = by_id[cursor]["reply_to"]
                    roots[rid] = cursor
                records.sort(key=lambda r: (
                    account_order[r["host_id"]],
                    -parse_date(by_id[roots[r["id"]]]["date"], "masked root date").timestamp(),
                    roots[r["id"]], original_order[r["id"]]))
            dossiers.append({"id": cid, "circle_id": cid, "actors": copy.deepcopy(circle["actors"]), "records": records})
            questions.extend(dict(q, circle_id=cid, dossier_id=cid) for q in circle["questions"])
    return questions, dossiers


def prepare(public_dir, truth_dir, protocol_path, method_path, run):
    public, labels, report = validate_dataset(public_dir, truth_dir)
    require(len(public) == 8 and all(len(c[1]["questions"]) == 4 for c in public.values()),
            "This pilot requires exactly 8 circles with 4 questions each (32 total)")
    require(all(len({q["target_id"] for q in c[1]["questions"]}) == 4 for c in public.values()),
            "This pilot requires four distinct target accounts per circle")
    protocol, method = read_json(protocol_path), read_json(method_path)
    require(isinstance(protocol, dict) and isinstance(method, dict), "Protocol and method must be objects")
    for stage in STAGE_ARM:
        get_instructions(method, stage)
    run = Path(run).resolve()
    require(not run.exists() or not any(run.iterdir()), "Run directory must be new or empty: %s" % run)
    run.mkdir(parents=True, exist_ok=True)
    freeze_path = run / "freeze.json"
    create_freeze(public_dir, truth_dir, protocol_path, method_path, freeze_path)
    jobs = []
    ordered = list(public)
    for number, start in enumerate((0, 4), 1):
        batch = "batch%02d" % number
        cids = ordered[start:start + 4]
        circles = [public[cid][1] for cid in cids]
        provenance = {"protocol_sha256": sha256(protocol_path), "method_sha256": sha256(method_path),
                      "pipeline_sha256": sha256(__file__), "freeze_sha256": sha256(freeze_path),
                      "public_sha256": {cid: sha256(public[cid][0]) for cid in cids}}
        for stage in INITIAL_STAGES:
            questions, dossiers = make_dossiers(circles, labels, stage)
            instructions = get_instructions(method, stage)
            if stage == "s0_direct":
                instructions += ("\n\nThis is a batch reader, not independent per-person sessions. "
                    "For each question use ONLY its referenced dossier; do not transfer facts from another question's dossier. "
                    "Other dossiers are not evidence for this question.")
            job = {"schema_version": VERSION, "job_id": batch + "_" + stage,
                   "batch": batch, "arm": STAGE_ARM[stage], "stage": stage,
                   "protocol_id": protocol.get("protocol_id", Path(protocol_path).stem),
                   "method_id": method.get("method_id", Path(method_path).stem),
                   "instructions": instructions, "questions": questions, "dossiers": dossiers,
                   "observation": {"batch_reader": True, "independent_per_target_sessions": False,
                                   "scope": "per_question_target_self" if stage == "s0_direct" else "full_circle"},
                   "output_schema": output_schema(stage), "provenance": provenance}
            assert_reader_safe(job, "reader job")
            path = run / "reader_jobs" / (job["job_id"] + ".json")
            write_json(path, job)
            jobs.append({"arm": job["arm"], "stage": stage, "batch": batch,
                         "job": relative_path(path, run), "sha256": sha256(path), "questions": len(questions)})
    manifest = {"schema_version": VERSION, "validation": report, "jobs": jobs,
                "freeze": "freeze.json", "freeze_sha256": sha256(freeze_path),
                "batches": {"batch01": ordered[:4], "batch02": ordered[4:]},
                "model_execution": "No models were executed by preparation."}
    write_json(run / "manifest.json", manifest)
    return manifest


def validate_response(job, response, notes=False):
    require(isinstance(response, dict), "Response must be an object")
    key = "notes" if notes else "predictions"
    require(set(response) <= {key, "metadata"}, "Unexpected response envelope fields")
    require(isinstance(response.get(key), list), "Response must contain %s array" % key)
    expected = {q["id"] for q in job["questions"]}
    require(len(expected) == len(job["questions"]), "Job has duplicate questions")
    found = set()
    for item in response[key]:
        required = {"question_id", "content", "source_ids"} if notes else {
            "question_id", "value", "confidence", "source_ids", "evidence_kind", "explanation"}
        object_keys(item, required, required, "response item")
        qid = item["question_id"]
        require(isinstance(qid, str) and qid in expected, "Unknown question in response: %s" % qid)
        require(qid not in found, "Duplicate response question: %s" % qid)
        found.add(qid)
        string_list(item["source_ids"], "source_ids for " + qid)
        if notes:
            require(isinstance(item["content"], (str, dict, list)), "Note content must be text, an object, or a list of objects")
            if isinstance(item["content"], list):
                require(all(isinstance(x, dict) for x in item["content"]), "Note content arrays must contain objects")
        else:
            value, confidence = item["value"], item["confidence"]
            require(value is None or (isinstance(value, str) and value.strip()), "value must be nonempty text or null")
            require(value is None or normalize_value(value) not in ABSTENTION_STRINGS,
                    "Use JSON null for abstention, not an abstention string")
            require(type(confidence) in (int, float) and math.isfinite(confidence) and 0 <= confidence <= 1,
                    "confidence must be a finite number in [0,1]")
            require(value is not None or confidence == 0, "null value requires confidence=0")
            require(item["evidence_kind"] in EVIDENCE_KINDS, "Invalid evidence_kind for " + qid)
            require(isinstance(item["explanation"], str), "explanation must be text")
    require(found == expected, "Response does not cover every job question exactly once; missing: %s" % sorted(expected - found))
    return response[key]


def next_job(job_path, output_path, method_path, destination):
    job, response, method = read_json(job_path), read_json(output_path), read_json(method_path)
    stage = job.get("stage")
    require(stage in NEXT_STAGE, "Only stage1 or full_direct jobs have a next stage")
    require(job["provenance"]["method_sha256"] == sha256(method_path), "Method changed after preparation")
    is_notes = stage.endswith("stage1")
    items = validate_response(job, response, notes=is_notes)
    target = NEXT_STAGE[stage]
    following = copy.deepcopy(job)
    following.update({"job_id": job["batch"] + "_" + target, "stage": target, "arm": STAGE_ARM[target],
                      "instructions": get_instructions(method, target), "output_schema": output_schema(target)})
    following["stage1_notes" if is_notes else "initial_predictions"] = copy.deepcopy(items)
    following["provenance"].update({"previous_job_sha256": sha256(job_path),
                                     "previous_output_sha256": sha256(output_path),
                                     "next_pipeline_sha256": sha256(__file__)})
    assert_reader_job_safe(following, "next reader job")
    write_json(destination, following)
    return {"job": str(Path(destination).resolve()), "sha256": sha256(destination),
            "stage": target, "questions": len(following["questions"]),
            "original_output_sha256": sha256(output_path)}


def normalize_value(value):
    return unicodedata.normalize("NFKC", value).strip()


def correct_value(value, answer):
    return value is not None and normalize_value(value) in {
        normalize_value(x) for x in [answer["value"]] + answer["aliases"]}


def metrics(rows):
    n = len(rows)
    answered = [r for r in rows if r["answered"]]
    correct = sum(r["correct"] for r in rows)
    answer_correct = sum(r["correct"] for r in answered)
    thresholds = []
    for threshold in THRESHOLDS:
        selected = [r for r in answered if r["confidence"] >= threshold]
        hits = sum(r["correct"] for r in selected)
        thresholds.append({"threshold": threshold, "n": len(selected),
                           "coverage": len(selected) / n if n else None,
                           "correct": hits, "accuracy": hits / len(selected) if selected else None})
    return {"n": n, "correct": correct, "accuracy": correct / n if n else None,
            "answered_n": len(answered), "unrecovered_null_n": n - len(answered),
            "answered_coverage": len(answered) / n if n else None,
            "conditional_precision": answer_correct / len(answered) if answered else None,
            "high_confidence_errors_ge_0_8": sum(r["confidence"] >= 0.8 and not r["correct"] for r in answered),
            "confidence_brier_answered_n": len(answered),
            "confidence_brier": sum((r["confidence"] - int(r["correct"])) ** 2 for r in answered) / len(answered) if answered else None,
            "confidence_thresholds": thresholds,
            "citation_existence": {
                "cited_source_instances": sum(len(r["source_ids"]) for r in rows),
                "exists_in_question_scope": sum(len(r["valid_source_ids"]) for r in rows),
                "unknown_or_out_of_scope": sum(len(r["invalid_source_ids"]) for r in rows),
                "predictions_with_any_invalid_source": sum(bool(r["invalid_source_ids"]) for r in rows)}}


def paired_comparison(left, right):
    """Compare dictionaries keyed by question_id; positives favor left."""
    shared = sorted(set(left) & set(right))
    gains = [q for q in shared if left[q]["correct"] and not right[q]["correct"]]
    losses = [q for q in shared if not left[q]["correct"] and right[q]["correct"]]
    net = len(gains) - len(losses)
    require(net == sum(left[q]["correct"] - right[q]["correct"] for q in shared), "Paired counts do not conserve")
    return {"n_paired": len(shared), "gains": len(gains), "losses": len(losses), "net_correct": net,
            "accuracy_difference": net / len(shared) if shared else None,
            "both_correct": sum(left[q]["correct"] and right[q]["correct"] for q in shared),
            "both_wrong": sum(not left[q]["correct"] and not right[q]["correct"] for q in shared),
            "gain_question_ids": gains, "loss_question_ids": losses,
            "left_only_n": len(set(left) - set(right)), "right_only_n": len(set(right) - set(left))}


def resolve_path(value, base, where):
    nonempty_string(value, where)
    return (Path(base) / value).resolve()


def actual_identity(receipt):
    require(isinstance(receipt, dict), "Receipt must be an object recorded by the runner")
    identity = receipt.get("agent_id", receipt.get("actual_agent_id", receipt.get("actual_agent_identity")))
    nonempty_string(identity, "receipt actual agent_id")
    require(identity.strip().lower() not in {"unknown", "todo", "tbd", "pending", "parent-inherited"},
            "An actual agent identity is required; unavailable model details may remain null")
    return identity


def collect_runs(output_paths):
    runs, source_paths, freeze_paths = [], set(), set()
    for input_path in output_paths:
        input_path = Path(input_path).resolve()
        obj = read_json(input_path)
        source_paths.add(input_path)
        require(isinstance(obj, dict), "Output/manifest must be an object")
        if "runs" in obj:
            require(isinstance(obj["runs"], list) and obj["runs"], "Manifest runs must be nonempty")
            entries = obj["runs"]
            if obj.get("freeze"):
                freeze_paths.add(resolve_path(obj["freeze"], input_path.parent, "freeze manifest"))
        else:
            require(isinstance(obj.get("metadata"), dict), "Standalone output requires metadata")
            entries = [dict(obj["metadata"], output=str(input_path))]
        for entry in entries:
            require(isinstance(entry, dict), "Manifest run must be an object")
            for key in ("arm", "batch", "output", "job"):
                nonempty_string(entry.get(key), "run." + key)
            output_path = resolve_path(entry["output"], input_path.parent, "output path")
            job_path = resolve_path(entry["job"], input_path.parent, "job path")
            output = read_json(output_path)
            job = read_json(job_path)
            source_paths.update((output_path, job_path))
            metadata = output.get("metadata", {})
            require(isinstance(metadata, dict), "Output metadata must be an object")
            for key in ("arm", "batch"):
                require(key not in metadata or metadata[key] == entry[key], "Output metadata conflicts with manifest " + key)
            receipt_source = entry.get("receipt", metadata.get("receipt", metadata))
            if isinstance(receipt_source, str):
                # A metadata-supplied receipt is relative to its output, while a
                # manifest-supplied receipt is relative to that manifest.
                base = input_path.parent if "receipt" in entry else output_path.parent
                receipt_path = resolve_path(receipt_source, base, "receipt path")
                receipt = read_json(receipt_path)
                source_paths.add(receipt_path)
            else:
                receipt = receipt_source
            identity = actual_identity(receipt)
            for key in ("arm", "batch"):
                require(key not in receipt or receipt[key] == entry[key], "Receipt conflicts with manifest " + key)
            if any(k in metadata for k in ("agent_id", "actual_agent_id", "actual_agent_identity")):
                require(actual_identity(metadata) == identity, "Output and receipt agent identities conflict")
            require(entry["arm"] in FINAL_ARMS, "Unknown final arm: " + entry["arm"])
            require(job.get("arm") == entry["arm"] and job.get("batch") == entry["batch"], "Job arm/batch mismatch")
            require(job.get("stage") not in {"free_stage1", "relation_stage1"}, "Stage1 notes cannot be scored as final predictions")
            if "output_sha256" in receipt:
                require(receipt["output_sha256"] == sha256(output_path), "Receipt output hash mismatch")
            if "job_sha256" in receipt:
                require(receipt["job_sha256"] == sha256(job_path), "Receipt job hash mismatch")
            for directory in (job_path.parent, job_path.parent.parent):
                candidate = directory / "freeze.json"
                if candidate.is_file():
                    freeze_paths.add(candidate)
            runs.append({"arm": entry["arm"], "batch": entry["batch"], "job": job, "output": output,
                         "agent_id": identity, "receipt": receipt,
                         "job_path": job_path, "output_path": output_path})
    return runs, source_paths, freeze_paths


def citation_scopes(job):
    dossiers = {d["id"]: d for d in job["dossiers"]}
    require(len(dossiers) == len(job["dossiers"]), "Duplicate dossier IDs")
    by_question, all_sources = {}, set()
    for question in job["questions"]:
        require(question["dossier_id"] in dossiers, "Question references a missing dossier")
        dossier = dossiers[question["dossier_id"]]
        sources = {r["id"] for r in dossier["records"]} | {a["id"] for a in dossier["actors"]}
        by_question[question["id"]] = sources
        all_sources.update(sources)
    return by_question, all_sources


def score(truth_dir, output_paths, destination, partial=False):
    label_circles = load_circles(truth_dir)
    answers = {}
    question_circle = {}
    source_paths = {pair[0] for pair in label_circles.values()}
    for cid, (_, label) in label_circles.items():
        for answer in label["answers"]:
            qid = answer["question_id"]
            require(qid not in answers, "Duplicate answer question: %s" % qid)
            answers[qid] = answer
            question_circle[qid] = cid
    require(len(label_circles) == 8 and len(answers) == 32, "Scoring expects the complete frozen 8-circle, 32-question label set")
    runs, run_sources, freeze_paths = collect_runs(output_paths)
    source_paths.update(run_sources)
    source_paths.update(freeze_paths)
    before = {str(p): sha256(p) for p in sorted(source_paths)}
    freeze_before = {str(p): verify_freeze(p) for p in sorted(freeze_paths)}
    require(all(v["ok"] for v in freeze_before.values()), "Frozen inputs changed before scoring")
    known_freeze_hashes = {v["manifest_sha256"] for v in freeze_before.values()}
    current_label_inventory = {str(p.resolve()): sha256(p) for p, _ in label_circles.values()}
    for freeze_path in freeze_paths:
        frozen_labels = {
            str((freeze_path.parent / item["path"]).resolve()): item["sha256"]
            for item in read_json(freeze_path)["files"] if item["kind"] == "private_labels"
        }
        require(frozen_labels == current_label_inventory,
                "Scoring label directory does not match the prepared freeze manifest")
    arms, seen_run, run_details = {}, set(), []
    ordered_circles = sorted(label_circles)
    expected_batch = {cid: "batch01" if i < 4 else "batch02" for i, cid in enumerate(ordered_circles)}
    for run in runs:
        arm, batch, job = run["arm"], run["batch"], run["job"]
        assert_reader_job_safe(job, "scored reader job")
        key = (arm, batch)
        require(key not in seen_run, "Duplicate arm/batch run: %s/%s" % key)
        seen_run.add(key)
        require(batch in {"batch01", "batch02"}, "Unexpected pilot batch: %s" % batch)
        frozen = job.get("provenance", {}).get("freeze_sha256")
        require(frozen in known_freeze_hashes, "Prepared job's freeze manifest is missing or mismatched; put freeze.json beside the run or set manifest.freeze")
        predictions = validate_response(job, run["output"])
        scopes, all_sources = citation_scopes(job)
        by_id = arms.setdefault(arm, {})
        for prediction in predictions:
            qid = prediction["question_id"]
            require(qid in answers, "Prediction has no label: %s" % qid)
            require(qid not in by_id, "Repeated question across runs of %s: %s" % (arm, qid))
            require(expected_batch[question_circle[qid]] == batch, "Question is assigned to the wrong frozen batch: %s" % qid)
            valid = [x for x in prediction["source_ids"] if x in scopes[qid]]
            invalid = [x for x in prediction["source_ids"] if x not in scopes[qid]]
            by_id[qid] = {"question_id": qid, "correct": bool(correct_value(prediction["value"], answers[qid])),
                         "answered": prediction["value"] is not None, "confidence": prediction["confidence"],
                         "evidence_kind": prediction["evidence_kind"], "source_ids": prediction["source_ids"],
                         "valid_source_ids": valid, "invalid_source_ids": invalid,
                         "exists_elsewhere_in_job": [x for x in invalid if x in all_sources]}
        run_details.append({"arm": arm, "batch": batch, "n": len(predictions), "agent_id": run["agent_id"],
                            "recorded_receipt": run["receipt"], "job_sha256": sha256(run["job_path"]),
                            "output_sha256": sha256(run["output_path"])})
    require(arms, "No final predictions were provided")
    if not partial:
        for arm, rows in arms.items():
            require(set(rows) == set(answers), "%s must cover all 32 unique questions; use --partial only for an explicitly partial report" % arm)
    reports = {}
    for arm, rows in sorted(arms.items()):
        report = metrics(list(rows.values()))
        report["missing_question_ids"] = sorted(set(answers) - set(rows))
        for label in ("mechanism", "condition"):
            groups = sorted({answers[q][label] for q in rows})
            report["by_" + label] = {group: metrics([row for q, row in rows.items() if answers[q][label] == group]) for group in groups}
        report["item_scores"] = [rows[q] for q in sorted(rows)]
        reports[arm] = report
    paired = {}
    for left, right in (("relation", "full_direct"), ("relation", "free"), ("relation", "revision"),
                        ("full_direct", "s0_direct"), ("full_direct", "masked_direct")):
        if left in arms and right in arms:
            paired[left + "_vs_" + right] = paired_comparison(arms[left], arms[right])
    strong = [x for x in ("full_direct", "free", "revision") if x in arms]
    strongest = {"selection": "Highest observed value accuracy among available Full strong controls on the common question panel; ties retained. Descriptive, not a preselected statistical test.",
                 "common_n": 0, "arms": [], "control_accuracy": {}}
    if strong:
        common = set.intersection(*(set(arms[x]) for x in strong))
        if "relation" in arms:
            common &= set(arms["relation"])
        accuracy = {x: sum(arms[x][q]["correct"] for q in common) / len(common) for x in strong} if common else {}
        strongest.update({"common_n": len(common), "control_accuracy": accuracy,
                          "arms": [x for x in strong if accuracy and accuracy[x] == max(accuracy.values())]})
        if "relation" in arms:
            strongest["paired_on_common_panel"] = {x: paired_comparison(
                {q: arms["relation"][q] for q in common}, {q: arms[x][q] for q in common}) for x in strongest["arms"]}
    after = {str(p): sha256(p) for p in sorted(source_paths)}
    require(before == after, "Source files changed while scoring")
    freeze_after = {str(p): verify_freeze(p) for p in sorted(freeze_paths)}
    require(all(v["ok"] for v in freeze_after.values()), "Frozen inputs changed while scoring")
    result = {"schema_version": VERSION, "partial": partial, "expected_questions_per_arm": 32,
              "primary_metric": "Exact value accuracy over every assigned question. Null is unrecovered; plausible but unmatched values receive no credit.",
              "matching": "Unicode NFKC plus leading/trailing whitespace trim; only the frozen canonical value and declared aliases are accepted. No case folding or subjective adjudication.",
              "confidence_brier_definition": "For answered predictions only: mean((top_choice_probability - correctness)^2). This is a binary top-choice correctness calibration diagnostic, not a complete multiclass Brier score.",
              "confidence_brier_comparison_warning": "Answer coverage is reported alongside Brier. Brier values at different coverage are not directly comparable and are not the scale-up gate.",
              "citation_check": "Source ID existence in the question's visible dossier only; recorded separately from answer correctness. This does not judge entailment, sufficiency, or causal importance.",
              "arms": reports, "paired": paired, "strongest_full_controls": strongest, "runs": run_details,
              "source_sha256": before, "inputs_unchanged_during_scoring": True,
              "freeze_verification_before": freeze_before, "freeze_verification_after": freeze_after}
    write_json(destination, result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    validate_parser = sub.add_parser("validate", help="Validate structure, IDs, references and mask edits; report counts")
    validate_parser.add_argument("--public-dir", required=True)
    validate_parser.add_argument("--truth-dir", required=True)
    prepare_parser = sub.add_parser("prepare", help="Freeze sources and prepare two batches of five initial reader jobs")
    freeze_parser = sub.add_parser("freeze", help="Write a digest-only source manifest without running a model")
    for item in (prepare_parser, freeze_parser):
        item.add_argument("--public-dir", required=True)
        item.add_argument("--truth-dir", required=True)
        item.add_argument("--protocol", required=True)
        item.add_argument("--method", required=True)
    prepare_parser.add_argument("--run", required=True, help="New/empty output directory")
    freeze_parser.add_argument("--destination", required=True)
    verify_parser = sub.add_parser("verify-freeze", help="Check source bytes and circle-file inventories")
    verify_parser.add_argument("--manifest", required=True)
    next_parser = sub.add_parser("next", help="Attach actual notes or Direct predictions to an unchanged Full archive")
    for name in ("job", "output", "method", "destination"):
        next_parser.add_argument("--" + name, required=True)
    score_parser = sub.add_parser("score", help="Score final predictions with frozen aliases and actual execution receipts")
    score_parser.add_argument("--truth-dir", required=True)
    score_parser.add_argument("--outputs", nargs="+", required=True, help="Score manifests or outputs with metadata")
    score_parser.add_argument("--destination", required=True)
    score_parser.add_argument("--partial", action="store_true", help="Explicitly permit incomplete per-arm coverage")
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            result = validate_dataset(args.public_dir, args.truth_dir)[2]
        elif args.command == "prepare":
            result = prepare(args.public_dir, args.truth_dir, args.protocol, args.method, args.run)
        elif args.command == "freeze":
            validate_dataset(args.public_dir, args.truth_dir)
            result = create_freeze(args.public_dir, args.truth_dir, args.protocol, args.method, args.destination)
        elif args.command == "verify-freeze":
            result = verify_freeze(args.manifest)
            if not result["ok"]:
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 1
        elif args.command == "next":
            result = next_job(args.job, args.output, args.method, args.destination)
        else:
            report = score(args.truth_dir, args.outputs, args.destination, args.partial)
            result = {"destination": str(Path(args.destination).resolve()), "partial": report["partial"],
                      "arms": {arm: {k: metrics_[k] for k in ("n", "correct", "accuracy", "answered_coverage",
                                 "conditional_precision", "high_confidence_errors_ge_0_8", "confidence_brier")}
                               for arm, metrics_ in report["arms"].items()},
                      "paired": report["paired"], "inputs_unchanged_during_scoring": True}
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (PipelineError, OSError) as exc:
        print("pipeline error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
