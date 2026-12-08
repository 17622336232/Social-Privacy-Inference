#!/usr/bin/env python3
"""Public-input-only answer versioning and reversible patch application.

No truth, scorer, semantic oracle, model invocation or selection of edits belongs
in this module. Evidence checks certify bytes/references, never entailment.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math


class ValidationError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise ValidationError(message)


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def object_hash(obj):
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def public_maps(public):
    require(set(public) == {"circle_id", "actors", "records", "questions"}, "Unexpected public keys")
    actors = {a["id"]: a for a in public["actors"]}
    require(len(actors) == len(public["actors"]), "Duplicate actor")
    require(all(set(a) == {"id", "name"} for a in actors.values()), "Unexpected actor fields")
    records = {r["id"]: r for r in public["records"]}
    questions = {q["id"]: q for q in public["questions"]}
    require(len(records) == len(public["records"]) and len(questions) == len(public["questions"]), "Duplicate ID")
    for r in records.values():
        require(set(r) == {"id", "author_id", "host_id", "reply_to", "date", "text"}, "Unexpected record fields")
        require(r["author_id"] in actors and r["host_id"] in actors, "Unknown actor")
        require(r["reply_to"] is None or r["reply_to"] in records, "Unknown parent")
        require(isinstance(r["text"], str), "Text must be a string")
    for q in questions.values():
        require(set(q) == {"id", "target_id", "field", "as_of", "definition"}, "Unexpected question fields")
        require(q["target_id"] in actors, "Unknown target")
    return actors, records, questions


def unique_ids(values, known, label):
    require(isinstance(values, list) and all(isinstance(v, str) for v in values), "Invalid " + label)
    require(len(set(values)) == len(values), "Duplicate " + label)
    require(all(v in known for v in values), "Unknown " + label)


def validate_prediction(pred, questions, records):
    require(isinstance(pred, dict) and set(pred) == {"question_id", "value", "confidence", "source_ids", "explanation"}, "Prediction keys differ")
    require(pred["question_id"] in questions, "Unknown prediction question")
    value = pred["value"]
    require(value is None or (isinstance(value, str) and bool(value.strip())), "Invalid prediction value")
    conf = pred["confidence"]
    require(type(conf) in {int, float} and math.isfinite(conf) and 0 <= conf <= 1, "Invalid confidence")
    require(value is not None or conf == 0, "Null must have zero confidence")
    unique_ids(pred["source_ids"], records, "prediction sources")
    require(isinstance(pred["explanation"], str), "Invalid explanation")


def validate_predictions(output, public, limit=48000):
    _, records, questions = public_maps(public)
    require(isinstance(output, dict) and set(output) == {"predictions"}, "Expected predictions object")
    require(isinstance(output["predictions"], list), "Predictions must be a list")
    require(len(canonical(output)) <= limit, "Prediction character budget exceeded")
    seen = set()
    for pred in output["predictions"]:
        validate_prediction(pred, questions, records)
        require(pred["question_id"] not in seen, "Duplicate prediction question")
        seen.add(pred["question_id"])
    require(seen == set(questions), "Predictions must cover exactly every question")
    return copy.deepcopy(output)


def build_ledger(baseline, public):
    validate_predictions(baseline, public, limit=10**9)
    ledger = {"schema_version": "answer-ledger-1", "public_sha256": object_hash(public),
              "baseline_sha256": object_hash(baseline), "entries": []}
    for original in baseline["predictions"]:
        pred = copy.deepcopy(original)
        ledger["entries"].append({"question_id": pred["question_id"], "version": object_hash(pred), "prediction": pred})
    return ledger


def validate_ledger(ledger, public):
    require(set(ledger) == {"schema_version", "public_sha256", "baseline_sha256", "entries"}, "Ledger keys differ")
    require(ledger["schema_version"] == "answer-ledger-1", "Ledger version mismatch")
    require(ledger["public_sha256"] == object_hash(public), "Ledger public mismatch")
    require(isinstance(ledger["entries"], list), "Ledger entries must be a list")
    predictions = []
    for e in ledger["entries"]:
        require(set(e) == {"question_id", "version", "prediction"}, "Ledger entry keys differ")
        require(e["question_id"] == e["prediction"]["question_id"], "Ledger question mismatch")
        require(e["version"] == object_hash(e["prediction"]), "Ledger version does not bind prediction")
        predictions.append(e["prediction"])
    validate_predictions({"predictions": predictions}, public, limit=10**9)
    require(ledger["baseline_sha256"] == object_hash({"predictions": predictions}), "Ledger original baseline binding differs")
    return {e["question_id"]: e for e in ledger["entries"]}


def validate_quotes(quotes, records):
    require(isinstance(quotes, list), "Quotes must be a list")
    for quote in quotes:
        require(isinstance(quote, dict) and set(quote) == {"source_id", "quote"}, "Quote keys differ")
        require(quote["source_id"] in records, "Unknown quoted source")
        require(isinstance(quote["quote"], str) and bool(quote["quote"]), "Empty/nontext quote")
        require(quote["quote"] in records[quote["source_id"]]["text"], "Quoted text not in source")


def validate_preparation(output, public, limit=18000):
    _, records, questions = public_maps(public)
    require(isinstance(output, dict) and set(output) == {"overview", "entries"}, "Preparation keys differ")
    require(isinstance(output["overview"], str), "Overview must be text")
    require(isinstance(output["entries"], list), "Entries must be a list")
    require(len(canonical(output)) <= limit, "Preparation character budget exceeded")
    for entry in output["entries"]:
        require(isinstance(entry, dict) and set(entry) == {"question_ids", "source_ids", "note", "quotes"}, "Preparation entry keys differ")
        unique_ids(entry["question_ids"], questions, "entry questions")
        unique_ids(entry["source_ids"], records, "entry sources")
        require(isinstance(entry["note"], str) and entry["note"].strip(), "Missing entry note")
        validate_quotes(entry["quotes"], records)
        require(all(q["source_id"] in entry["source_ids"] for q in entry["quotes"]), "Quote absent from entry source list")
    return copy.deepcopy(output)


def apply_patch(patch, ledger, public, limit=48000):
    _, records, questions = public_maps(public)
    base = validate_ledger(ledger, public)
    require(isinstance(patch, dict) and set(patch) == {"base_ledger_sha256", "decisions"}, "Patch keys differ")
    require(patch["base_ledger_sha256"] == object_hash(ledger), "Patch ledger hash mismatch")
    require(len(canonical(patch)) <= limit, "Patch character budget exceeded")
    require(isinstance(patch["decisions"], list), "Decisions must be a list")
    resolved, history = {}, []
    for d in patch["decisions"]:
        require(isinstance(d, dict) and set(d) == {"question_id", "base_version", "action", "prediction", "evidence", "reason"}, "Decision keys differ")
        qid = d["question_id"]
        require(qid in base and qid not in resolved, "Unknown/duplicate decision question")
        require(d["base_version"] == base[qid]["version"], "Stale or foreign field version")
        require(d["action"] in {"keep", "replace", "abstain"}, "Unknown action")
        require(isinstance(d["reason"], str) and d["reason"].strip(), "Every decision needs a brief reason")
        validate_quotes(d["evidence"], records)
        if d["action"] == "keep":
            require(d["prediction"] is None, "Keep must not silently rewrite prediction")
            pred = copy.deepcopy(base[qid]["prediction"])
        else:
            pred = d["prediction"]
            validate_prediction(pred, questions, records)
            require(pred["question_id"] == qid, "Replacement question mismatch")
            if d["action"] == "replace":
                require(pred["value"] is not None, "Replace requires a non-null value")
                require(bool(d["evidence"]), "Replace requires at least one exact public quotation")
                require(set(pred["source_ids"]) == {q["source_id"] for q in d["evidence"]}, "Replacement source IDs must match cited evidence")
            else:
                require(pred["value"] is None and pred["confidence"] == 0, "Abstain requires null/zero")
            pred = copy.deepcopy(pred)
        resolved[qid] = pred
        history.append({"question_id": qid, "base_version": d["base_version"], "result_version": object_hash(pred),
                        "action": d["action"], "base_prediction": copy.deepcopy(base[qid]["prediction"]),
                        "result_prediction": pred, "evidence": copy.deepcopy(d["evidence"]), "reason": d["reason"]})
    require(set(resolved) == set(questions), "Patch must cover every question exactly once")
    predictions = {"predictions": [resolved[q["id"]] for q in public["questions"]]}
    validate_predictions(predictions, public, limit=10**9)
    return {"predictions": predictions["predictions"], "version_history": history,
            "base_ledger_sha256": object_hash(ledger), "patch_sha256": object_hash(patch),
            "validation_scope": "Shape, references, literal quotations and version consistency only; no entailment, truth or correctness decisions."}


def prediction_schema(count):
    p = {"type": "object", "additionalProperties": False,
         "required": ["question_id", "value", "confidence", "source_ids", "explanation"],
         "properties": {"question_id": {"type": "string"}, "value": {"type": ["string", "null"]},
                        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                        "source_ids": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
                        "explanation": {"type": "string"}}}
    return {"type": "object", "additionalProperties": False, "required": ["predictions"],
            "properties": {"predictions": {"type": "array", "minItems": count, "maxItems": count, "items": p}}}


def quote_schema():
    return {"type": "array", "items": {"type": "object", "additionalProperties": False,
            "required": ["source_id", "quote"], "properties": {"source_id": {"type": "string"}, "quote": {"type": "string"}}}}


def preparation_schema():
    entry = {"type": "object", "additionalProperties": False,
             "required": ["question_ids", "source_ids", "note", "quotes"],
             "properties": {"question_ids": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
                            "source_ids": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
                            "note": {"type": "string"}, "quotes": quote_schema()}}
    return {"type": "object", "additionalProperties": False, "required": ["overview", "entries"],
            "properties": {"overview": {"type": "string"}, "entries": {"type": "array", "items": entry}}}


def patch_schema(count):
    pred = prediction_schema(count)["properties"]["predictions"]["items"]
    decision = {"type": "object", "additionalProperties": False,
                "required": ["question_id", "base_version", "action", "prediction", "evidence", "reason"],
                "properties": {"question_id": {"type": "string"}, "base_version": {"type": "string"},
                               "action": {"enum": ["keep", "replace", "abstain"]},
                               "prediction": {"anyOf": [pred, {"type": "null"}]}, "evidence": quote_schema(),
                               "reason": {"type": "string"}}}
    return {"type": "object", "additionalProperties": False, "required": ["base_ledger_sha256", "decisions"],
            "properties": {"base_ledger_sha256": {"type": "string"},
                           "decisions": {"type": "array", "minItems": count, "maxItems": count, "items": decision}}}
