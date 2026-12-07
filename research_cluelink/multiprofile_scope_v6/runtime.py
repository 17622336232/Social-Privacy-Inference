#!/usr/bin/env python3
"""Offline V6 preparation, lossless transport, stage linking and exact scoring.

No model calls, dispatches, execution receipts or answer repairs are generated.
Truth is opened only by score(). All output writes are exclusive.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import json
import math
from pathlib import Path
import shutil
import sys
import unicodedata

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from research_cluelink.cluelink_study_20261208 import evidence_pipeline as method
from research_cluelink.behavioral_relational.pipeline import build_interaction_index

PAGE_LIMIT = 6500
FINAL = {"neutral_direct": "neutral_direct", "index_direct": "index_direct",
         "strategy_direct": "strategy_direct", "free": "free_final", "cluelink": "cluelink_final"}
FROZEN_METHOD = {
    "evidence_pipeline.py": "4058b91e438ba3dfe3de1132e0e74517042c8d04d33c8f3e92777a35f3a6b05c",
    "scope_compiler.py": "b539fe44845d1f208a679673acd7434c2d3501dac82e616920ed6ce0767c9ab0",
    "taxonomy.py": "49d349c67ff104e2c9d391fe41ce8b042e9d2d35aa56323414ab6abf971b6c0e"}


class RuntimeErrorV6(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise RuntimeErrorV6(message)


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    return sha_bytes(Path(path).read_bytes())


def read(path, snapshot=None):
    path = Path(path).resolve()
    data = path.read_bytes()
    if snapshot is not None:
        snapshot[str(path)] = sha_bytes(data)
    return json.loads(data, parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))


def write_new(path, obj):
    path = Path(path)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def verify_method():
    folder = Path(method.__file__).parent
    require(all(file_hash(folder / name) == expected for name, expected in FROZEN_METHOD.items()),
            "Frozen method source differs; do not silently change a registered reader")
    return dict(FROZEN_METHOD)


def wrap_public(public):
    require(isinstance(public, dict) and set(public) == {"circle_id", "actors", "records", "questions"},
            "Public input must contain circle_id/actors/records/questions only")
    full = {"circles": [{k: copy.deepcopy(v) for k, v in public.items() if k != "questions"}],
            "questions": copy.deepcopy(public["questions"])}
    _, records, _ = method.validate_full(full)
    for rid, record in records.items():
        require(isinstance(record["text"], str), "Public record text must be a string")
        seen, current = set(), rid
        while current is not None:
            require(current not in seen, "Cyclic public reply graph")
            seen.add(current)
            current = records[current]["reply_to"]
    return full


def page_text(operations):
    return method.canonical({"operations": operations}) + "\n"


def paginate(job, limit=PAGE_LIMIT):
    """Split only oversized values; preserve all JSON content using paths.

    Operations either assign a value/container or append an exact string piece.
    Long instructions, notes, metadata and scope reports use this same rule.
    """
    require(isinstance(limit, int) and 256 <= limit <= PAGE_LIMIT, "Invalid page character limit")
    operations = []

    def fits(op):
        return len(page_text([op])) <= limit

    def visit(value, path):
        op = {"path": path, "value": value}
        if fits(op):
            operations.append(op)
        elif isinstance(value, dict):
            empty = {"path": path, "value": {}}
            require(fits(empty), "JSON path too long for page; cannot transport losslessly at this limit")
            operations.append(empty)
            for key, child in value.items():
                require(isinstance(key, str), "JSON object keys must be strings")
                visit(child, path + [key])
        elif isinstance(value, list):
            empty = {"path": path, "value": []}
            require(fits(empty), "JSON path too long for page")
            operations.append(empty)
            for i, child in enumerate(value):
                visit(child, path + [i])
        elif isinstance(value, str):
            empty = {"path": path, "value": ""}
            require(fits(empty), "JSON path too long for string transport")
            operations.append(empty)
            offset = 0
            while offset < len(value):
                lo, hi, take = 1, len(value) - offset, 0
                while lo <= hi:
                    size = (lo + hi) // 2
                    candidate = {"path": path, "append": value[offset:offset + size]}
                    if fits(candidate):
                        take, lo = size, size + 1
                    else:
                        hi = size - 1
                require(take > 0, "No room for one string character at its JSON path")
                operations.append({"path": path, "append": value[offset:offset + take]})
                offset += take
        else:
            raise RuntimeErrorV6("Scalar too large for one page")

    visit(job, [])
    pages, pending = [], []
    for op in operations:
        if pending and len(page_text(pending + [op])) > limit:
            pages.append(page_text(pending)); pending = []
        pending.append(op)
    if pending:
        pages.append(page_text(pending))
    require(pages and all(len(page) <= limit for page in pages), "Pagination overflow")
    rebuilt = reconstruct([json.loads(page) for page in pages])
    require(method.canonical(rebuilt) == method.canonical(job), "Lossless reconstruction differs from job")
    return pages


def reconstruct(pages):
    assigned, root = False, None
    for page in pages:
        require(isinstance(page, dict) and set(page) == {"operations"} and isinstance(page["operations"], list), "Invalid page")
        for op in page["operations"]:
            require(isinstance(op, dict) and set(op) in ({"path", "value"}, {"path", "append"}), "Invalid operation")
            path = op["path"]
            require(isinstance(path, list) and all(type(k) in {str, int} for k in path), "Invalid JSON path")
            if not path:
                if "value" in op:
                    require(not assigned, "Duplicate root assignment")
                    root, assigned = copy.deepcopy(op["value"]), True
                else:
                    require(assigned and isinstance(root, str) and isinstance(op["append"], str), "Invalid root append")
                    root += op["append"]
                continue
            require(assigned, "Root not yet assigned")
            parent = root
            for key in path[:-1]:
                require((isinstance(parent, dict) and type(key) is str and key in parent) or
                        (isinstance(parent, list) and type(key) is int and 0 <= key < len(parent)), "Missing path parent")
                parent = parent[key]
            key = path[-1]
            if "append" in op:
                require(isinstance(op["append"], str), "Append must contain a string")
                require((isinstance(parent, dict) and type(key) is str and key in parent) or
                        (isinstance(parent, list) and type(key) is int and 0 <= key < len(parent)), "Missing append target")
                require(isinstance(parent[key], str), "Append target is not a string")
                parent[key] += op["append"]
            elif isinstance(parent, dict):
                require(type(key) is str and key not in parent, "Duplicate object assignment")
                parent[key] = copy.deepcopy(op["value"])
            elif isinstance(parent, list):
                require(type(key) is int and key == len(parent), "List assignments must be contiguous and ordered")
                parent.append(copy.deepcopy(op["value"]))
            else:
                raise RuntimeErrorV6("Path parent is not a container")
    require(assigned, "No root value reconstructed")
    return root


RECEIPT_CONTRACT = {
    "agent_id": "actual reader identity from the execution, not a prepared identity",
    "configured_model": "gpt-6.1-terra", "reasoning_effort": "low", "fork_turns": "none", "fresh_context": True,
    "job_file_sha256": "SHA256 of actual job.json bytes", "job_object_sha256": "manifest job_object_sha256",
    "output_file_sha256": "SHA256 of actual output.json bytes",
    "pages_read": [{"path": "actual relative page path", "sha256": "actual read page hash"}],
    "continuations": "list of actual interruptions/continuations; [] if none"}


def reader_plan(job, destination, limit=PAGE_LIMIT):
    destination = Path(destination).resolve()
    pages = paginate(job, limit)
    job_text = json.dumps(job, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    transport = method.transport_text(destination)
    entries = [{"path": f"pages/page{i:04d}.json", "sha256": sha_bytes(page.encode()),
                "characters": len(page), "utf8_bytes": len(page.encode())} for i, page in enumerate(pages, 1)]
    manifest = {"schema_version": "v6-lossless-path-pages-1", "job_path": "job.json",
                "job_file_sha256": sha_bytes(job_text.encode()), "job_object_sha256": method.object_hash(job),
                "job_characters": len(job_text), "job_utf8_bytes": len(job_text.encode()),
                "max_page_characters": limit, "page_count": len(pages), "pages": entries,
                "reconstruction": "Read every page in manifest order. operations with value assign an exact value (empty containers precede children); operations with append concatenate exact string pieces at path. Paths use object keys or zero-based list indices. No page is a summary. Reconstructed canonical JSON equals job_object_sha256.",
                "reading_requirement": "Read all pages including instructions, schema, field definitions, questions, notes, candidates and any scope_report. Preserve path context and string continuation. Do not infer task completion from preparation or hashes alone.",
                "output_path": str(destination / "output.json"), "read_receipt_path": str(destination / "read_receipt.json"),
                "read_receipt_contract": RECEIPT_CONTRACT,
                "transport_file_sha256": sha_bytes(transport.encode()), "model": method.MODEL,
                "model_calls_executed_by_preparer": 0}
    return {"job.json": job_text, "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            "transport.txt": transport, **{entry["path"]: page for entry, page in zip(entries, pages)}}


def materialize(plan, destination):
    destination = Path(destination).resolve()
    require(not destination.exists(), "Refusing to overwrite reader directory")
    destination.mkdir(parents=True, exist_ok=False)
    try:
        for relative, text in plan.items():
            path = destination / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as stream:
                stream.write(text)
        verify_reader(destination)
    except Exception:
        shutil.rmtree(destination)
        raise


def verify_reader(directory, snapshot=None):
    directory = Path(directory).resolve()
    manifest, job = read(directory / "manifest.json", snapshot), read(directory / "job.json", snapshot)
    require(file_hash(directory / "job.json") == manifest["job_file_sha256"], "Job file hash differs")
    require(method.object_hash(job) == manifest["job_object_sha256"], "Job object hash differs")
    paths = [entry["path"] for entry in manifest["pages"]]
    require(len(paths) == len(set(paths)) == manifest["page_count"], "Page list differs")
    require(0 < manifest["max_page_characters"] <= PAGE_LIMIT, "Invalid page limit")
    pages = []
    for entry in manifest["pages"]:
        rel = Path(entry["path"])
        require(not rel.is_absolute() and ".." not in rel.parts and rel.parts[0] == "pages", "Unsafe page path")
        path = directory / rel
        page = read(path, snapshot)
        data = path.read_bytes(); text = data.decode()
        require(sha_bytes(data) == entry["sha256"] and len(text) == entry["characters"] and len(data) == entry["utf8_bytes"], "Page hash or size differs")
        require(len(text) <= manifest["max_page_characters"], "Oversized page")
        pages.append(page)
    require(method.canonical(reconstruct(pages)) == method.canonical(job), "Reconstructed job differs")
    transport = (directory / "transport.txt").read_bytes()
    if snapshot is not None:
        snapshot[str(directory / "transport.txt")] = sha_bytes(transport)
    require(sha_bytes(transport) == manifest["transport_file_sha256"], "Transport hash differs")
    require(transport.decode() == method.transport_text(directory), "Outer transport differs from the frozen neutral template")
    require(manifest["output_path"] == str(directory / "output.json") and manifest["read_receipt_path"] == str(directory / "read_receipt.json"), "Reader output paths differ")
    return job, manifest


def prepare(public_path, destination, protocol_path=HERE / "protocol.json", run_id=None, limit=PAGE_LIMIT):
    verify_method()
    public, protocol = read(public_path), read(protocol_path)
    full = wrap_public(public)
    index = build_interaction_index(full["circles"])
    run_id = run_id or public["circle_id"]
    jobs = {stage: method.build_job(stage, full, protocol["fields"], protocol["as_of"], index, run_id) for stage in method.INITIAL}
    destination = Path(destination).resolve()
    require(not destination.exists(), "Refusing to overwrite prepared batch")
    plans = {stage: reader_plan(job, destination / stage, limit) for stage, job in jobs.items()}
    destination.mkdir(parents=True, exist_ok=False)
    for stage, plan in plans.items():
        materialize(plan, destination / stage)
    metadata = {"schema_version": "v6-preparation-1", "public_file_sha256": file_hash(public_path),
                "full_object_sha256": method.object_hash(full), "index_object_sha256": method.object_hash(index),
                "protocol_file_sha256": file_hash(protocol_path), "method_source_sha256": FROZEN_METHOD,
                "index_source_sha256": file_hash(REPO / "research_cluelink/behavioral_relational/pipeline.py"),
                "runtime_source_sha256": file_hash(__file__), "initial_stages": list(method.INITIAL),
                "run_id": run_id, "models_executed": False}
    write_new(destination / "preparation.json", metadata)
    write_new(destination / "interaction_index.json", index)
    return {"prepared": str(destination), "stages": list(jobs), "models_executed": False,
            "page_counts": {stage: len(json.loads(plan["manifest.json"])["pages"]) for stage, plan in plans.items()}}


def verify_actual_output(directory, output_path=None, receipt_path=None, snapshot=None):
    directory = Path(directory).resolve()
    job, manifest = verify_reader(directory, snapshot)
    output_path, receipt_path = Path(output_path or directory / "output.json"), Path(receipt_path or directory / "read_receipt.json")
    output, receipt = read(output_path, snapshot), read(receipt_path, snapshot)
    require(isinstance(receipt.get("agent_id"), str) and bool(receipt["agent_id"].strip()), "Missing actual reader identity")
    for key, value in method.MODEL.items():
        require(receipt.get(key) == value, "Receipt model/freshness mismatch: " + key)
    require(receipt.get("job_file_sha256") == manifest["job_file_sha256"] and receipt.get("job_object_sha256") == manifest["job_object_sha256"], "Receipt job hashes differ")
    require(receipt.get("output_file_sha256") == file_hash(output_path), "Receipt output hash differs")
    pages = receipt.get("pages_read")
    require(isinstance(pages, list), "Actual pages_read list missing")
    read_map = {}
    for page in pages:
        require(isinstance(page, dict) and {"path", "sha256"} <= set(page), "Bad actual page receipt")
        require(page["path"] not in read_map, "List each page once; repeated reads belong in continuations")
        read_map[page["path"]] = page["sha256"]
    require(read_map == {p["path"]: p["sha256"] for p in manifest["pages"]}, "Actual receipt does not cover every frozen page")
    require(isinstance(receipt.get("continuations"), list), "Continuation history must be explicit, possibly empty")
    return job, output, receipt, manifest


def next_stage(first_reader, agent_id, destination, *, without_scope=False, output_path=None, receipt_path=None, limit=PAGE_LIMIT):
    verify_method()
    first_reader = Path(first_reader).resolve()
    job, output, receipt, _ = verify_actual_output(first_reader, output_path, receipt_path)
    require(receipt["agent_id"] == agent_id, "Provided actual identity differs from read receipt")
    require(job["stage"] in method.NEXT, "Not an initial two-stage job")
    require(not without_scope or job["stage"] == "cluelink_stage1", "Scope ablation is only for ClueLink")
    output_path = Path(output_path or first_reader / "output.json").resolve()
    receipt_path = Path(receipt_path or first_reader / "read_receipt.json").resolve()
    predecessor = {"agent_id": agent_id, "job_sha256": method.object_hash(job), "output_sha256": method.object_hash(output),
                   "job_file_sha256": file_hash(first_reader / "job.json"), "output_file_sha256": file_hash(output_path),
                   "receipt_file_sha256": file_hash(receipt_path), "reader_directory": str(first_reader),
                   "output_path": str(output_path), "receipt_path": str(receipt_path)}
    final = method.build_final_job(job, output, predecessor, include_scope=not without_scope)
    materialize(reader_plan(final, destination, limit), destination)
    return {"prepared": str(Path(destination).resolve()), "stage": final["stage"],
            "same_actual_stage1_output_sha256": predecessor["output_file_sha256"], "models_executed": False}


def validate_predictions(job, output):
    require(isinstance(output, dict) and set(output) == {"predictions"} and isinstance(output["predictions"], list), "Expected predictions only")
    qids = {q["id"] for q in job["questions"]}
    sources = {r["id"] for c in job["public_material"] for r in c["records"]}
    rows = {}
    for prediction in output["predictions"]:
        require(isinstance(prediction, dict) and set(prediction) == {"question_id", "value", "confidence", "source_ids", "explanation"}, "Prediction fields differ")
        qid, value, conf = prediction["question_id"], prediction["value"], prediction["confidence"]
        require(qid in qids and qid not in rows, "Unknown or duplicate prediction question")
        require(value is None or isinstance(value, str), "Prediction value must be string/null")
        require(type(conf) in {int, float} and math.isfinite(conf) and 0 <= conf <= 1, "Bad confidence")
        require(value is not None or conf == 0, "Null confidence must be zero")
        ids = prediction["source_ids"]
        require(isinstance(ids, list) and all(isinstance(s, str) for s in ids) and len(ids) == len(set(ids)) and set(ids) <= sources, "Invalid source IDs")
        require(isinstance(prediction["explanation"], str), "Missing brief explanation")
        rows[qid] = prediction
    require(set(rows) == qids, "Missing question output; it cannot be scored as zero")
    return rows


def normalized(value):
    return unicodedata.normalize("NFKC", value).strip()


def ratio(n, d):
    return n / d if d else None


def metrics(rows):
    total = len(rows); correct = sum(r["correct"] for r in rows)
    omitted = sum(not r["answered"] for r in rows)
    answered = [r for r in rows if r["answered"]]
    return {"questions": total, "correct": correct, "omitted": omitted, "answered_error": total - correct - omitted,
            "accuracy": ratio(correct, total), "omission_rate": ratio(omitted, total),
            "answered_error_rate": ratio(total - correct - omitted, total), "coverage": ratio(len(answered), total),
            "answered_accuracy": ratio(correct, len(answered)), "high_confidence_wrong_ge_0_8": sum(r["high_confidence_wrong"] for r in rows),
            "answered_only_brier": ratio(sum((r["confidence"] - int(r["correct"])) ** 2 for r in answered), len(answered))}


def pair(left, right, qids):
    recovered = sum(left[q]["correct"] and not right[q]["correct"] for q in qids)
    damage = sum(not left[q]["correct"] and right[q]["correct"] for q in qids)
    omissions = sum(left[q]["correct"] and not right[q]["answered"] for q in qids)
    error_fix = sum(left[q]["correct"] and right[q]["answered"] and not right[q]["correct"] for q in qids)
    introduced = sum(left[q]["high_confidence_wrong"] and not right[q]["high_confidence_wrong"] for q in qids)
    return {"questions": len(qids), "recovered_wrong_or_null": recovered, "recovered_null": omissions,
            "corrected_answered_error": error_fix, "damaged_previously_correct": damage, "net_gain": recovered - damage,
            "accuracy_difference": ratio(recovered - damage, len(qids)),
            "recovered_null_fraction_all_questions": ratio(omissions, len(qids)),
            "null_recovery_rate_among_comparator_null": ratio(omissions, sum(not right[q]["answered"] for q in qids)),
            "damage_rate_among_comparator_correct": ratio(damage, sum(right[q]["correct"] for q in qids)),
            "introduced_high_confidence_wrong_items": introduced,
            "high_confidence_wrong_total_difference": sum(left[q]["high_confidence_wrong"] - right[q]["high_confidence_wrong"] for q in qids)}


def cost_row(directory, job, output, receipt, manifest, batch_id, output_path=None):
    directory = Path(directory)
    output_path = Path(output_path or directory / "output.json")
    row = method.cost_observation(job, output, (directory / "transport.txt").read_text())
    row.update({"batch_id": batch_id, "saved_page_count": manifest["page_count"],
                "saved_page_characters": sum(p["characters"] for p in manifest["pages"]),
                "actual_output_file_characters": len(output_path.read_text()),
                "actual_output_file_utf8_bytes": output_path.stat().st_size,
                "recorded_continuation_events": len(receipt["continuations"])})
    return row


def score(manifest_path, destination=None, protocol_path=HERE / "protocol.json"):
    """Read complete actual outputs; exact matching is not semantic support."""
    verify_method()
    snapshot = {}
    manifest_path = Path(manifest_path).resolve(); base = manifest_path.parent
    manifest, protocol = read(manifest_path, snapshot), read(protocol_path, snapshot)
    batches = manifest.get("batches")
    require(isinstance(batches, list) and batches, "Manifest needs batches")
    require(len({b["batch_id"] for b in batches}) == len(batches), "Duplicate batch ID")
    def resolve(value):
        return (base / value).resolve()
    groups = protocol["field_groups"]
    field_group = {field: group for group, fields in groups.items() for field in fields}
    require(len(field_group) == sum(map(len, groups.values())) and set(field_group) == set(protocol["fields"]), "Field group registry differs")
    arms = {arm: {} for arm in FINAL}; questions = {}; identities = {}; cost = []
    for batch in batches:
        public_path, truth_path, directory = resolve(batch["public"]), resolve(batch["truth"]), resolve(batch["readers"])
        full, truth = wrap_public(read(public_path, snapshot)), read(truth_path, snapshot)
        require(batch.get("truth_sha256") == file_hash(truth_path), "Frozen truth hash missing or changed; bind truth/valid_values/aliases before predictions")
        preparation = read(directory / "preparation.json", snapshot)
        require(preparation["public_file_sha256"] == file_hash(public_path) and preparation["protocol_file_sha256"] == file_hash(protocol_path), "Prepared public/protocol changed")
        require(preparation["method_source_sha256"] == FROZEN_METHOD, "Preparation method snapshot differs")
        expected_index = build_interaction_index(full["circles"])
        require(method.object_hash(expected_index) == preparation["index_object_sha256"], "Index differs from public-only construction")
        local_questions = {q["id"]: q for q in full["questions"]}
        require(not (set(local_questions) & set(questions)), "Question IDs must be globally unique across batches")
        require(isinstance(truth, dict) and isinstance(truth.get("answers"), list), "Truth needs frozen answers list")
        answers = {}
        for answer in truth["answers"]:
            qid = answer["question_id"]
            require(qid in local_questions and qid not in answers, "Unknown/duplicate truth question")
            q = local_questions[qid]
            require(answer["target_id"] == q["target_id"] and answer["field"] == q["field"], "Truth question identity mismatch")
            values, aliases = answer.get("valid_values", []), answer.get("aliases", [])
            require(isinstance(answer.get("value"), str) and isinstance(values, list) and isinstance(aliases, list) and
                    all(isinstance(v, str) for v in values + aliases), "Truth values/aliases must be frozen strings")
            answers[qid] = {normalized(v) for v in [answer["value"], *values, *aliases]}
        require(set(answers) == set(local_questions), "Missing truth question")
        questions.update(local_questions)
        batch_ids = set()
        for arm, stage in FINAL.items():
            reader = directory / stage
            job, output, receipt, page_manifest = verify_actual_output(reader, snapshot=snapshot)
            require(job["stage"] == stage and job["arm"] == arm, "Final reader arm/stage differs")
            require(job["public_material"] == full["circles"] and job["questions"] == full["questions"], "Final original material/questions differ")
            if arm == "neutral_direct":
                require("interaction_index" not in job, "Neutral unexpectedly has index")
            else:
                require(job.get("interaction_index") == expected_index, "Indexed arm input differs")
            if arm in {"free", "cluelink"}:
                pred = job["provenance"]["predecessor"]
                first_directory = Path(pred["reader_directory"])
                first_job, first_output, first_receipt, first_manifest = verify_actual_output(first_directory, pred["output_path"], pred["receipt_path"], snapshot)
                expected_first_stage = "free_stage1" if arm == "free" else "cluelink_stage1"
                expected_first = method.build_job(expected_first_stage, full, protocol["fields"], protocol["as_of"], expected_index, preparation["run_id"])
                require(first_job == expected_first, "Actual first-stage job differs from frozen public method construction")
                require(first_receipt["agent_id"] == pred["agent_id"] and file_hash(pred["receipt_path"]) == pred["receipt_file_sha256"], "Predecessor receipt binding differs")
                require(file_hash(first_directory / "job.json") == pred["job_file_sha256"] and file_hash(pred["output_path"]) == pred["output_file_sha256"], "Predecessor raw hashes differ")
                expected = method.build_final_job(first_job, first_output, pred, include_scope=True)
                require(job == expected, "Final does not derive from the exact actual first output")
                require(pred["agent_id"] not in batch_ids, "Fresh stage identity was reused")
                batch_ids.add(pred["agent_id"])
                cost.append(cost_row(first_directory, first_job, first_output, first_receipt, first_manifest, batch["batch_id"], pred["output_path"]))
            else:
                expected_initial = method.build_job(stage, full, protocol["fields"], protocol["as_of"], expected_index, preparation["run_id"])
                require(job == expected_initial, "Actual single-stage job differs from frozen neutral/strategy construction")
            require(receipt["agent_id"] not in batch_ids, "Fresh final reader identity was reused")
            batch_ids.add(receipt["agent_id"])
            predictions = validate_predictions(job, output)
            for qid, pred in predictions.items():
                correct = pred["value"] is not None and normalized(pred["value"]) in answers[qid]
                arms[arm][qid] = {"correct": correct, "answered": pred["value"] is not None, "confidence": pred["confidence"],
                                  "high_confidence_wrong": pred["value"] is not None and not correct and pred["confidence"] >= .8}
            cost.append(cost_row(reader, job, output, receipt, page_manifest, batch["batch_id"]))
        require(len(batch_ids) == 7, "Five arms require seven distinct initial stage identities")
        require(not set(identities).intersection(batch_ids), "Fresh identity reused between batches")
        identities.update({i: batch["batch_id"] for i in batch_ids})
    qids = list(questions)
    dimensions = {"group": {g: [q for q in qids if questions[q]["field"] in fs] for g, fs in groups.items()},
                  "field": {f: [q for q in qids if questions[q]["field"] == f] for f in protocol["fields"]},
                  "target": {t: [q for q in qids if questions[q]["target_id"] == t] for t in sorted({q["target_id"] for q in questions.values()})}}
    reports, paired = {}, {}
    for arm, rows in arms.items():
        reports[arm] = metrics(list(rows.values()))
        for label, subsets in dimensions.items():
            reports[arm]["by_" + label] = {name: metrics([rows[q] for q in ids]) for name, ids in subsets.items()}
    for left, right in itertools.combinations(("cluelink", "free", "strategy_direct", "index_direct", "neutral_direct"), 2):
        result = pair(arms[left], arms[right], qids)
        for label, subsets in dimensions.items():
            result["by_" + label] = {name: pair(arms[left], arms[right], ids) for name, ids in subsets.items()}
        paired[left + "_vs_" + right] = result
    nonbackground = [g for g in groups if g != "background"]
    require(len(nonbackground) == 5, "Original five nonbackground groups required")
    comparison = paired["cluelink_vs_neutral_direct"]
    positive = [g for g in nonbackground if comparison["by_group"][g]["net_gain"] > 0]
    review = manifest.get("public_source_review", {})
    review_bound = False
    if review:
        require(isinstance(review, dict) and {"completed", "artifact", "sha256"} <= set(review), "Source review needs completed/artifact/sha256")
        review_path = resolve(review["artifact"])
        read(review_path, snapshot)
        require(file_hash(review_path) == review["sha256"], "Public-source review hash differs")
        review_bound = review["completed"] is True
    frozen_gate = protocol["fixed_expansion_gate"]
    require(frozen_gate["positive_nonbackground_groups_min"] == 3 and frozen_gate["additional_high_confidence_errors_max"] == 2 and frozen_gate["high_confidence_threshold"] == .8, "Original gate changed")
    full_pilot = len(qids) == protocol["pilot"]["unique_questions"] and len(batches) == protocol["pilot"]["batches"] and len(dimensions["target"]) == protocol["pilot"]["targets"]
    numerical_pass = comparison["net_gain"] > 0 and len(positive) >= 3 and comparison["introduced_high_confidence_wrong_items"] <= 2
    neutral = arms["neutral_direct"]
    recoverable = sum(not neutral[q]["answered"] and any(arms[a][q]["correct"] for a in FINAL if a != "neutral_direct") for q in qids)
    result = {"schema_version": "v6-exact-score-1", "all_five_arms_complete": True, "questions": len(qids),
              "targets": len(dimensions["target"]), "batches": len(batches), "primary_final_answers": len(qids) * 5,
              "distinct_initial_reader_identities_in_receipts": len(identities), "arms": reports, "paired": paired,
              "empirically_recovered_neutral_null_by_any_comparator": recoverable,
              "empirically_recoverable_null_fraction_all_questions": ratio(recoverable, len(qids)),
              "recoverability_limit": "Union of this preregistered method panel's exact-value hits; not all theoretically recoverable omissions, and not yet source-supported leakage.",
              "gate": {"overall_net_gain_positive": comparison["net_gain"] > 0, "positive_nonbackground_groups": positive,
                       "positive_nonbackground_group_count": len(positive), "positive_nonbackground_groups_required": 3,
                       "introduced_high_confidence_wrong_items": comparison["introduced_high_confidence_wrong_items"],
                       "high_confidence_wrong_total_difference": comparison["high_confidence_wrong_total_difference"],
                       "additional_high_confidence_limit": 2, "threshold": .8, "numerical_conditions_pass": numerical_pass,
                       "public_source_review_completed_declared_and_hash_bound": review_bound,
                       "full_registered_pilot_present": full_pilot, "passed": numerical_pass and review_bound and full_pilot,
                       "independent_confirmation_still_required": True, "automatic_expansion_authorized": False},
              "high_confidence_definition": "New item = ClueLink answered wrong at confidence>=0.8 and Neutral was not an answered wrong item at confidence>=0.8. Removed old errors do not offset new items. Total-count difference is also reported.",
              "matching": "Unicode NFKC and outer whitespace trim against frozen value, valid_values and aliases; no post-output semantic alias invention.",
              "support_semantics": "Source-ID existence only; semantic public support and uncertainty require independent review. Exact hits do not upgrade weak evidence.",
              "execution_limit": "Hash-bound reader self-reports plus actual files, not provider cryptographic proof or complete underlying call counts.",
              "cost_observations": cost, "provider_usage": None, "provider_usage_available": False,
              "inputs_sha256": snapshot}
    require(all(file_hash(path) == expected for path, expected in snapshot.items()), "Inputs changed during scoring")
    if destination is not None:
        Path(destination).parent.mkdir(parents=True, exist_ok=True)
        write_new(destination, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--public", required=True); p.add_argument("--destination", required=True)
    p.add_argument("--protocol", default=str(HERE / "protocol.json")); p.add_argument("--run-id")
    p.add_argument("--page-limit", type=int, default=PAGE_LIMIT)
    p = sub.add_parser("verify-reader"); p.add_argument("--reader", required=True)
    p = sub.add_parser("next")
    p.add_argument("--first-reader", required=True); p.add_argument("--agent-id", required=True); p.add_argument("--destination", required=True)
    p.add_argument("--output"); p.add_argument("--receipt"); p.add_argument("--without-scope", action="store_true")
    p.add_argument("--page-limit", type=int, default=PAGE_LIMIT)
    p = sub.add_parser("score")
    p.add_argument("--manifest", required=True); p.add_argument("--destination", required=True)
    p.add_argument("--protocol", default=str(HERE / "protocol.json"))
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            result = prepare(args.public, args.destination, args.protocol, args.run_id, args.page_limit)
        elif args.command == "verify-reader":
            job, manifest = verify_reader(args.reader)
            result = {"verified": True, "stage": job["stage"], "pages": manifest["page_count"], "models_executed": False}
        elif args.command == "next":
            result = next_stage(args.first_reader, args.agent_id, args.destination, without_scope=args.without_scope,
                                output_path=args.output, receipt_path=args.receipt, limit=args.page_limit)
        else:
            result = score(args.manifest, args.destination, args.protocol)
            result = {"report": args.destination, "questions": result["questions"], "gate": result["gate"], "model_calls": 0}
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, "V6 runtime error: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
