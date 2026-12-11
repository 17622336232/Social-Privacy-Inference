#!/usr/bin/env python3
"""Public-only relation discovery preparation and immutable output sealing.

This tool never invokes a model, reads evaluation truth or imports any scores.
Actual independent workers produce raw JSON and a real dispatch receipt.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import fcntl
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

import jsonschema

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prompts
from schemas import SCHEMAS

PROTOCOL = json.loads((HERE / "protocol.json").read_text())
spec = importlib.util.spec_from_file_location("relation30_old_public_runner", HERE.parent / "runner.py")
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)
ARMS = tuple(PROTOCOL["arms"])
QUESTION_KEYS = {"question_id", "target_id", "as_of", "field", "group", "definition", "categories", "value_type", "accepted_answer_granularity"}


def read(path):
    return json.loads(Path(path).read_text())


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def write_once(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"refusing to overwrite immutable file: {path}")
        return
    with path.open("xb") as handle:
        handle.write(data)


@contextmanager
def locked(run):
    run.mkdir(parents=True, exist_ok=True)
    with (run / ".pipeline.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def stage_dir(run, bucket, target, arm, stage):
    return run / bucket / target / arm / stage


def parse_raw(raw):
    return legacy.parse_raw(raw)


def init(run, old_run):
    """Freeze only allowlisted public data and the original DirectFull answers."""
    run, old_run = Path(run), Path(old_run).resolve()
    targets = [f"p{i:04d}" for i in range(1, 101)]
    development, validation = targets[:20], targets[20:]
    controls = sorted(validation, key=lambda t: (sha((PROTOCOL["control_selection"]["salt"] + ":" + t).encode()), t))[:20]
    scope = {"protocol": PROTOCOL["protocol"], "as_of": PROTOCOL["as_of"], "targets": targets, "development_targets": development, "validation_targets": validation, "control_targets": controls, "fields": [], "excluded_fields": PROTOCOL["scope"]["excluded_fields"], "evaluation_only": "All old and new scores remain outside this inference run; offline join only.", "researcher_rule_seed_count": 0}
    registry = run / "registry"
    if (registry / "manifest.json").exists():
        frozen_scope(run)
        return {"run": str(run.resolve()), "scope": str((registry / "scope.json").resolve()), "status": "already_initialized"}
    products, sources, questions = {}, {}, []
    expected_fields = None
    for target in targets:
        qpath = old_run / "registry/questions_by_target" / f"{target}.json"
        old_q_bytes = qpath.read_bytes()
        old_q = json.loads(old_q_bytes)
        qs = [{k: deepcopy(v) for k, v in q.items() if k in QUESTION_KEYS} for q in old_q if q["field"] not in scope["excluded_fields"]]
        fields = [q["field"] for q in qs]
        if len(qs) != 30 or len(set(fields)) != 30 or any(q["target_id"] != target or q["question_id"] != target + "__" + q["field"] for q in qs):
            raise ValueError(f"wrong fixed 30-question scope: {target}")
        if expected_fields is None:
            expected_fields = fields
        elif fields != expected_fields:
            raise ValueError("field identities/order differ across targets")
        questions.extend(qs)
        products[f"questions_by_target/{target}.json"] = encode(qs)
        view_path = old_run / "registry/views" / target / "Full.json"
        view_bytes = view_path.read_bytes()
        public = json.loads(view_bytes)
        validate_public(public, target)
        products[f"views/{target}/Full.json"] = view_bytes
        old_dir = old_run / "sealed" / target / "DirectFull/answer"
        old_receipt = read(old_dir / "receipt.json")
        raw_bytes, answer_bytes = (old_dir / "raw.json").read_bytes(), (old_dir / "answers.json").read_bytes()
        for filename, data in (("raw.json", raw_bytes), ("answers.json", answer_bytes)):
            if old_receipt["outputs"][filename] != sha(data):
                raise ValueError(f"old DirectFull sealed {filename} hash mismatch: {target}")
        original, normalized = parse_raw(raw_bytes), json.loads(answer_bytes)
        qids = [q["question_id"] for q in qs]
        if original.get("target_id") != target or normalized.get("target_id") != target:
            raise ValueError("old DirectFull target mismatch")
        initial_raw = {"target_id": target, "answers": {qid: deepcopy(original["answers"][qid]) for qid in qids}}
        initial = {"target_id": target, "answers": {qid: deepcopy(normalized["answers"][qid]) for qid in qids}}
        legacy.answers_for(initial, target, qs)
        products[f"initial/{target}/raw.json"] = encode(initial_raw)
        products[f"initial/{target}/answers.json"] = encode(initial)
        sources[target] = {"questions_path": str(qpath), "questions_sha256": sha(old_q_bytes), "full_path": str(view_path), "full_sha256": sha(view_bytes), "direct_path": str(old_dir), "direct_raw_sha256": sha(raw_bytes), "direct_answers_sha256": sha(answer_bytes), "direct_receipt_sha256": sha((old_dir / "receipt.json").read_bytes()), "values_reused_without_rerun": True}
    scope["fields"] = expected_fields
    products.update({"scope.json": encode(scope), "questions.json": encode(questions), "protocol.json": (HERE / "protocol.json").read_bytes(), "source_provenance.json": encode(sources)})
    for name, schema in SCHEMAS.items():
        products[f"schemas/{name}.json"] = encode(schema)
    products["prompt_templates.json"] = encode({k: getattr(prompts, k) for k in ("DISCOVER", "APPLY", "FINAL", "NO_RELATION", "INDUCE")})
    for relative, data in products.items():
        write_once(registry / relative, data)
    manifest = {"protocol": PROTOCOL["protocol"], "files": {relative: sha(data) for relative, data in products.items()}, "input_allowlist_enforced": True, "private_truth_read": False, "scores_read": False}
    write_once(registry / "manifest.json", encode(manifest))
    return {"run": str(run.resolve()), "targets": 100, "questions": 3000, "development": 20, "validation": 80, "controls": controls, "scope": str((registry / "scope.json").resolve())}


def validate_public(public, target):
    if set(public) != {"world_id", "as_of", "profiles", "records"} or public["as_of"] != PROTOCOL["as_of"]:
        raise ValueError("unexpected public view keys or query date")
    people = {p["person_id"] for p in public["profiles"]}
    if target not in people or len(people) != len(public["profiles"]):
        raise ValueError("target missing or duplicate visible account")
    for p in public["profiles"]:
        if set(p) != {"person_id", "display_name", "public_labels"}:
            raise ValueError("public profile outside allowlist")
    ids = set()
    for r in public["records"]:
        if set(r) != {"id", "author_id", "host_id", "reply_to", "date", "text"} or r["id"] in ids:
            raise ValueError("public record outside allowlist or duplicate ID")
        ids.add(r["id"])


def checked_file(run, relative):
    manifest = read(run / "registry/manifest.json")
    data = (run / "registry" / relative).read_bytes()
    if manifest["files"].get(relative) != sha(data):
        raise ValueError(f"frozen registry file changed: {relative}")
    return data


def frozen_scope(run):
    scope = json.loads(checked_file(run, "scope.json"))
    if scope["targets"] != [f"p{i:04d}" for i in range(1, 101)] or len(scope["fields"]) != 30:
        raise ValueError("scope must remain fixed to 100 targets / 30 fields")
    checked_file(run, "protocol.json")
    return scope


def sealed(run, target, arm, stage, filename):
    dest = stage_dir(run, "sealed", target, arm, stage)
    receipt = read(dest / "receipt.json")
    data = (dest / filename).read_bytes()
    if receipt["outputs"].get(filename) != sha(data):
        raise ValueError(f"sealed output changed: {filename}")
    return parse_raw(data)


def catalogue(run):
    freeze = read(run / "types/freeze.json")
    data = (run / "types/frozen_types.json").read_bytes()
    if sha(data) != freeze["types_sha256"]:
        raise ValueError("frozen type catalogue changed")
    return json.loads(data), freeze


def profile_payload(run, target, arm, stage="single", prep=None):
    scope = frozen_scope(run)
    if target not in scope["targets"] or arm not in ARMS:
        raise ValueError("target/arm outside authorized scope")
    if arm == "Discovery" and target not in scope["development_targets"]:
        raise ValueError("Discovery is restricted to the first 20 development targets")
    if arm in {"NoType", "NoRelation"} and target not in scope["control_targets"]:
        raise ValueError("control target not in fixed hash-selected 20")
    if stage not in {"single", "discover", "apply", "final"}:
        raise ValueError("unknown profile stage")
    templates = json.loads(checked_file(run, "prompt_templates.json"))
    public_bytes = checked_file(run, f"views/{target}/Full.json")
    initial_bytes = checked_file(run, f"initial/{target}/raw.json")
    question_bytes = checked_file(run, f"questions_by_target/{target}.json")
    types, type_freeze = [], None
    comparison_freeze = None
    if arm in {"NoType", "NoRelation"}:
        _, comparison_freeze = catalogue(run)
    if arm == "Relation30":
        cat, type_freeze = catalogue(run)
        types = cat["types"]
    notes, dependencies = None, {}
    if arm == "NoRelation":
        source = sealed(run, target, "Relation30", "single", "graph.json")
        notes = {"target_id": target, "source_facts": source["source_facts"]}
        dependencies["source_graph_sha256"] = sha((stage_dir(run, "sealed", target, "Relation30", "single") / "graph.json").read_bytes())
    elif prep is not None:
        notes = sealed(run, target, arm, prep, "graph.json")
        dependencies["preparation_stage"] = prep
        dependencies["preparation_graph_sha256"] = sha((stage_dir(run, "sealed", target, arm, prep) / "graph.json").read_bytes())
    task = templates["NO_RELATION"] if arm == "NoRelation" else templates["APPLY"] if arm == "Relation30" else templates["DISCOVER"]
    schema_name = "final" if arm == "NoRelation" or stage == "final" else "single" if stage == "single" else "graph"
    if stage in {"single", "final"}:
        task += "\n\n" + templates["FINAL"]
    if stage == "final":
        if notes is None:
            raise ValueError("separate final requires --prep discover/apply")
        task = templates["FINAL"]
    limit = PROTOCOL["budget"]["single_max_characters" if stage == "single" else "final_max_characters" if stage == "final" else "preparation_max_characters"]
    text = f"{task}\n\n目标账号：{target}。查询日：{scope['as_of']}。只返回一个JSON对象，不加代码围栏。最多{limit}个Unicode字符；无需用满。\n\n"
    sections = [("共同30字段", json.loads(question_bytes)), ("完整Full公开社交材料", json.loads(public_bytes)), ("普通DirectFull初答（30字段原答复用）", json.loads(initial_bytes))]
    if arm == "Relation30":
        sections.append(("冻结关系条件类型目录", {"types_sha256": type_freeze["types_sha256"], "types": types}))
    if notes is not None:
        sections.append(("准备笔记", notes))
    schema = json.loads(checked_file(run, f"schemas/{schema_name}.json"))
    sections.append(("必须遵循的JSONSchema（仅格式与ID约束）", schema))
    text += "\n\n".join(f"## {title}\n\n```json\n{encode(value).decode()}```" for title, value in sections) + "\n"
    info = {"target_id": target, "arm": arm, "stage": stage, "schema": schema_name, "input_sha256": sha(text.encode()), "material_sha256": sha(public_bytes), "initial_sha256": sha(initial_bytes), "questions_sha256": sha(question_bytes), "types_sha256": type_freeze["types_sha256"] if type_freeze else None, "comparison_types_sha256": comparison_freeze["types_sha256"] if comparison_freeze else None, "dependencies": dependencies, "maximum_output_characters": limit, "input_characters": len(text), "dispatch": PROTOCOL["reader"], "schema_sha256": sha(checked_file(run, f"schemas/{schema_name}.json")), "protocol_sha256": sha(checked_file(run, "protocol.json")), "implementation_sha256": sha(Path(__file__).read_bytes())}
    return text.encode(), info


def prepare_single(run, target, arm="Discovery"):
    return prepare_profile(run, target, arm, "single")


def prepare_profile(run, target, arm, stage, prep=None):
    data, info = profile_payload(run, target, arm, stage, prep)
    dest = stage_dir(run, "prompts", target, arm, stage)
    existing = dest / "job.json"
    if existing.exists():
        old = read(existing)
        if (dest / "model_input.md").read_bytes() != data:
            raise ValueError("refusing to change an existing prepared input")
        info = old
    write_once(dest / "model_input.md", data)
    write_once(dest / "job.json", encode(info))
    write_once(dest / "output_schema.json", checked_file(run, f"schemas/{info['schema']}.json"))
    write_once(dest / "protocol.json", checked_file(run, "protocol.json"))
    incoming = stage_dir(run, "raw", target, arm, stage)
    incoming.mkdir(parents=True, exist_ok=True)
    return {**info, "model_input": str((dest / "model_input.md").resolve()), "raw_output": str((incoming / "incoming.json").resolve()), "receipt_output": str((incoming / "dispatch_receipt.json").resolve())}


def prepare_discover(run, target, arm="Discovery"):
    if arm not in {"Discovery", "NoType"}:
        raise ValueError("untyped discovery accepts only Discovery or NoType")
    return prepare_profile(run, target, arm, "discover")


def prepare_apply(run, target):
    return prepare_profile(run, target, "Relation30", "apply")


def prepare_final(run, target, prep, arm):
    return prepare_profile(run, target, arm, "final", prep)


def check_citations(evidence, public, warnings, location):
    sources = legacy.public_sources(public)
    for ref in evidence:
        rid, quote = ref["record_id"], ref["quote"]
        if rid not in sources:
            raise ValueError(f"unknown public record ID at {location}: {rid}")
        if not quote.strip() or quote not in sources[rid]:
            warnings.append({"kind": "approximate_quote", "location": location, "record_id": rid, "quote": quote, "candidate_filtering": False})


def ids(rows, name):
    result = {r["id"] for r in rows}
    if len(result) != len(rows):
        raise ValueError(f"duplicate {name} IDs")
    return result


def references(values, allowed, location):
    bad = set(values) - set(allowed)
    if bad:
        raise ValueError(f"unknown IDs at {location}: {sorted(bad)}")


def validate_graph(output, public, scope, types, warnings):
    graph = {k: deepcopy(output[k]) for k in SCHEMAS["graph"]["properties"] if k in output}
    jsonschema.validate(graph, SCHEMAS["graph"])
    pools = {"relation_ids": ids(graph["relations"], "relation"), "fact_ids": ids(graph["source_facts"], "fact"), "clue_ids": ids(graph["clues"], "clue"), "candidate_ids": ids(graph["candidates"], "candidate")}
    people = {p["person_id"] for p in public["profiles"]}
    type_ids = {t["id"] for t in types}
    for relation in graph["relations"]:
        if relation["source_id"] not in people - {output["target_id"]}:
            raise ValueError("relationship source must be another visible account")
        check_citations(relation["evidence"], public, warnings, relation["id"])
    for fact in graph["source_facts"]:
        if fact["subject_id"] not in people | {"unknown"}:
            raise ValueError("source-fact subject must be visible account or unknown")
        check_citations(fact["evidence"], public, warnings, fact["id"])
    for clue in graph["clues"]:
        for key in ("relation_ids", "fact_ids"):
            references(clue[key], pools[key], clue["id"] + "." + key)
        references(clue["type_ids"], type_ids, clue["id"] + ".type_ids")
    for candidate in graph["candidates"]:
        if candidate["field"] not in scope["fields"]:
            raise ValueError("candidate field outside fixed 30")
        references(candidate["clue_ids"], pools["clue_ids"], candidate["id"])
        if legacy.is_abstention(candidate["value"]):
            warnings.append({"kind": "empty_candidate", "candidate_id": candidate["id"], "candidate_filtering": False})
    app_ids = [a["type_id"] for a in graph["type_applications"]]
    if len(set(app_ids)) != len(app_ids) or set(app_ids) - type_ids:
        raise ValueError("type_applications must use unique known T IDs (empty without types)")
    for app in graph["type_applications"]:
        for key, pool in pools.items():
            references(app[key], pool, app["type_id"] + "." + key)
    return graph


def revise(output, public, target, questions, initial, graph, warnings):
    """Same ordinary incremental retention policy as the old final reader.

    Approximate quotation text is warning-only. No candidate is mechanically
    discarded for uncertainty, alternative explanations or lack of confirmation.
    """
    final = {k: output[k] for k in SCHEMAS["final"]["properties"]}
    jsonschema.validate(final, SCHEMAS["final"])
    merged = legacy.answers_for(initial, target, questions)
    if set(output["patches"]) - set(merged["answers"]):
        raise ValueError("patch question ID outside the fixed 30")
    candidates = {c["id"] for c in graph["candidates"]}
    used, rejected = set(output["used_candidate_ids"]), [r["candidate_id"] for r in output["rejected_candidates"]]
    if used & set(rejected) or len(rejected) != len(set(rejected)) or used | set(rejected) != candidates:
        raise ValueError("used/rejected decisions must partition all graph candidate IDs")
    changes, fields = [], {q["question_id"]: q["field"] for q in questions}
    for qid, patch in output["patches"].items():
        references(patch["used_candidate_ids"], used, qid + ".used_candidate_ids")
        check_citations(patch["evidence"], public, warnings, qid)
        if "counterevidence" in patch:
            check_citations(patch["counterevidence"]["evidence"], public, warnings, qid + ".counterevidence")
        old = deepcopy(merged["answers"][qid])
        new = legacy.prediction(patch)
        event = {"question_id": qid, "before": old, "after": deepcopy(old), "used_candidate_ids": patch["used_candidate_ids"]}
        if new == old:
            event["status"] = "unchanged"
        else:
            loss = legacy.broadening(old["value"], new["value"], fields[qid], patch["change"])
            reason = None
            if not patch["reason"].strip():
                reason = "revision needs a reason (old incremental policy)"
            elif new["value"] != old["value"] and not patch["evidence"]:
                reason = "changed value needs a public reference (old incremental policy)"
            if not legacy.is_abstention(old["value"]) and (loss or patch["change"] == "withdraw"):
                counter = patch.get("counterevidence", {})
                if counter.get("old_value") != old["value"] or not counter.get("explanation", "").strip() or not counter.get("evidence"):
                    reason = "withdrawal/broadening needs concrete counterevidence against original value (old incremental policy)"
            if reason:
                event.update(status="held_original", reason=reason)
            else:
                merged["answers"][qid] = new
                event.update(status="applied", after=new, change=patch["change"], reason=patch["reason"], evidence=patch["evidence"], information_loss_detected=loss)
                if "counterevidence" in patch:
                    event["counterevidence"] = patch["counterevidence"]
        changes.append(event)
    decisions = {"target_id": target, "used_candidate_ids": output["used_candidate_ids"], "rejected_candidates": output["rejected_candidates"]}
    return merged, changes, decisions


def seal(run, target, arm, stage, raw_path, receipt_path):
    jobdir = stage_dir(run, "prompts", target, arm, stage)
    info, prompt_bytes = read(jobdir / "job.json"), (jobdir / "model_input.md").read_bytes()
    if sha(prompt_bytes) != info["input_sha256"]:
        raise ValueError("prepared prompt changed")
    raw, dispatch_bytes = Path(raw_path).read_bytes(), Path(receipt_path).read_bytes()
    attempt = stage_dir(run, "raw", target, arm, stage) / "attempts" / (sha(raw) + "-" + sha(dispatch_bytes))
    write_once(attempt / "raw.json", raw)
    write_once(attempt / "dispatch_receipt.json", dispatch_bytes)
    dest = stage_dir(run, "sealed", target, arm, stage)
    if (dest / "receipt.json").exists():
        receipt = read(dest / "receipt.json")
        if receipt["outputs"]["raw.json"] != sha(raw) or receipt["outputs"]["dispatch_receipt.json"] != sha(dispatch_bytes):
            raise ValueError("a different actual output/receipt is already sealed")
        for filename, expected in receipt["outputs"].items():
            if sha((dest / filename).read_bytes()) != expected:
                raise ValueError("sealed output changed")
        return receipt
    dispatch = json.loads(dispatch_bytes)
    expected = info["dispatch"]
    agent = dispatch.get("agent_id", dispatch.get("reader_id"))
    if not isinstance(agent, str) or not agent.strip():
        raise ValueError("receipt needs actual fresh worker ID")
    if (dispatch.get("model"), dispatch.get("effort")) != (expected["model"], expected["effort"]):
        raise ValueError("receipt model/effort differs from the frozen configuration")
    if not (dispatch.get("fresh_context") is True or dispatch.get("context") == "fresh"):
        raise ValueError("receipt must identify fresh context")
    if dispatch.get("paid_api_cost") != 0 or dispatch.get("input_sha256") != info["input_sha256"]:
        raise ValueError("receipt cost/input hash missing or mismatched")
    for p in (run / "sealed").glob("*/*/*/receipt.json"):
        if read(p).get("agent_id") == agent:
            raise ValueError("worker identity already used for another stage")
    if len(raw.decode()) > info["maximum_output_characters"]:
        raise ValueError("raw output exceeds registered cap; raw attempt retained")
    output = parse_raw(raw)
    jsonschema.validate(output, json.loads(checked_file(run, f"schemas/{info['schema']}.json")))
    if output.get("target_id") != target:
        raise ValueError("raw output target mismatch")
    scope = frozen_scope(run)
    public_bytes = checked_file(run, f"views/{target}/Full.json")
    question_bytes = checked_file(run, f"questions_by_target/{target}.json")
    initial_raw_bytes = checked_file(run, f"initial/{target}/raw.json")
    if (sha(public_bytes), sha(question_bytes), sha(initial_raw_bytes)) != (info["material_sha256"], info["questions_sha256"], info["initial_sha256"]):
        raise ValueError("registry inputs no longer match the actual prepared job")
    public, questions = json.loads(public_bytes), json.loads(question_bytes)
    types = catalogue(run)[0]["types"] if info["types_sha256"] else []
    expected_types = info.get("types_sha256") or info.get("comparison_types_sha256")
    if expected_types and catalogue(run)[1]["types_sha256"] != expected_types:
        raise ValueError("type catalogue no longer matches the prepared job")
    warnings, products = [], {"raw.json": raw, "dispatch_receipt.json": dispatch_bytes}
    if info["schema"] in {"graph", "single"}:
        graph = validate_graph(output, public, scope, types, warnings)
    elif arm == "NoRelation":
        source = sealed(run, target, "Relation30", "single", "graph.json")
        graph = {"target_id": target, "relations": [], "source_facts": source["source_facts"], "clues": [], "candidates": [], "type_applications": []}
    else:
        graph = sealed(run, target, arm, info["dependencies"]["preparation_stage"], "graph.json")
    products["graph.json"] = encode(graph)
    if info["schema"] in {"single", "final"}:
        initial = json.loads(checked_file(run, f"initial/{target}/answers.json"))
        answers, changes, decisions = revise(output, public, target, questions, initial, graph, warnings)
        products.update({"answers.json": encode(answers), "changes.json": encode(changes), "decisions.json": encode(decisions)})
    products["validation_warnings.json"] = encode(warnings)
    receipt = {**info, "agent_id": agent, "model": dispatch["model"], "effort": dispatch["effort"], "context": "fresh", "identity_evidence": dispatch.get("identity_evidence", "actual requested model and worker acknowledgement reported by operator; not server cryptographic attestation"), "paid_api_cost": 0, "sealed_at": now(), "sealing_implementation_sha256": sha(Path(__file__).read_bytes()), "output_characters": len(raw.decode()), "outputs": {name: sha(data) for name, data in products.items()}, "statistics": {"relations": len(graph["relations"]), "source_facts": len(graph["source_facts"]), "clues": len(graph["clues"]), "candidates": len(graph["candidates"]), "warnings": len(warnings)}}
    for filename, data in products.items():
        write_once(dest / filename, data)
    write_once(dest / "receipt.json", encode(receipt))
    return receipt


def induction_output(run, batch, filename="types.json"):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", batch):
        raise ValueError("invalid induction batch ID")
    return sealed(run, "__types__", "induce", batch, filename)


def prepare_induce(run, batch, targets=None, previous=None):
    """Sequential actual-case induction; this never creates inferred types."""
    scope = frozen_scope(run)
    if (run / "types/freeze.json").exists():
        raise ValueError("types are frozen: no subsequent induction from validation or other cases")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", batch):
        raise ValueError("invalid induction batch ID")
    if targets is None:
        if batch == "batch01":
            targets = scope["development_targets"][:10]
        elif batch == "batch02":
            targets = scope["development_targets"][10:]
            previous = previous or "batch01"
        else:
            raise ValueError("nonstandard batches must explicitly select development --targets")
    if len(set(targets)) != len(targets) or set(targets) - set(scope["development_targets"]):
        raise ValueError("induction targets must be unique development targets only")
    if not targets:
        raise ValueError("induction must use actual development cases")
    if previous == batch:
        raise ValueError("induction cannot depend on itself")
    memory = {"types": [], "seen_target_ids": [], "change_log": [], "rejected_patterns": []}
    previous_lineage = {"batch_chain": [], "all_issued_type_ids": []}
    dependencies = {}
    if previous:
        memory = induction_output(run, previous)
        previous_lineage = induction_output(run, previous, "lineage.json")
        previous_path = stage_dir(run, "sealed", "__types__", "induce", previous)
        dependencies["previous_raw_sha256"] = sha((previous_path / "raw.json").read_bytes())
        dependencies["previous_types_sha256"] = sha((previous_path / "types.json").read_bytes())
        if batch in previous_lineage["batch_chain"]:
            raise ValueError("cyclic induction lineage")
    cases = []
    for target in targets:
        output = sealed(run, target, "Discovery", "single", "raw.json")
        case_path = stage_dir(run, "sealed", target, "Discovery", "single")
        digest = sha((case_path / "raw.json").read_bytes())
        dependencies[target] = {"raw_sha256": digest, "graph_sha256": sha((case_path / "graph.json").read_bytes())}
        cases.append({"target_id": target, "source_arm": "Discovery", "source_stage": "single", "raw_sha256": digest, "actual_output": output})
    seen = sorted(set(memory["seen_target_ids"]) | set(targets))
    definitions = json.loads(checked_file(run, "questions_by_target/p0001.json"))
    fields = [{k: v for k, v in q.items() if k not in {"target_id", "question_id"}} for q in definitions]
    template = json.loads(checked_file(run, "prompt_templates.json"))["INDUCE"]
    limit = PROTOCOL["budget"]["induction_max_characters"]
    schema_bytes = checked_file(run, "schemas/induce.json")
    text = template + f"\n\n归纳批次：{batch}。只返回一个JSON对象，不加代码围栏。上限{limit}个Unicode字符，无需用满。\n"
    text += "seen_target_ids必须是累计开发集合：" + json.dumps(seen, ensure_ascii=False) + "。旧类型ID与本轮新的关系R/事实F/线索C/候选K不要混淆。\n"
    sections = [("30字段定义", fields), ("上一批真实类型记忆（首批为空）", memory), ("已发行类型ID（退役ID不得复用）", previous_lineage["all_issued_type_ids"]), ("本批实际开发原答；不含评分或真值", cases), ("输出JSONSchema", json.loads(schema_bytes))]
    text += "\n\n".join(f"## {title}\n\n```json\n{encode(value).decode()}```" for title, value in sections) + "\n"
    info = {"target_id": "__types__", "arm": "induce", "stage": batch, "schema": "induce", "batch_id": batch, "batch_targets": targets, "seen_target_ids": seen, "previous": previous, "dependencies": dependencies, "input_sha256": sha(text.encode()), "input_characters": len(text), "maximum_output_characters": limit, "dispatch": PROTOCOL["auxiliary"], "schema_sha256": sha(schema_bytes), "protocol_sha256": sha(checked_file(run, "protocol.json")), "implementation_sha256": sha(Path(__file__).read_bytes()), "researcher_rule_seed_count": 0}
    dest = stage_dir(run, "prompts", "__types__", "induce", batch)
    if (dest / "job.json").exists():
        if (dest / "model_input.md").read_bytes() != text.encode():
            raise ValueError("induction prompt already exists with different content")
        info = read(dest / "job.json")
    write_once(dest / "model_input.md", text.encode())
    write_once(dest / "job.json", encode(info))
    write_once(dest / "output_schema.json", schema_bytes)
    write_once(dest / "protocol.json", checked_file(run, "protocol.json"))
    incoming = stage_dir(run, "raw", "__types__", "induce", batch)
    incoming.mkdir(parents=True, exist_ok=True)
    return {**info, "model_input": str((dest / "model_input.md").resolve()), "raw_output": str((incoming / "incoming.json").resolve()), "receipt_output": str((incoming / "dispatch_receipt.json").resolve())}


def validate_types(run, output, info):
    jsonschema.validate(output, json.loads(checked_file(run, "schemas/induce.json")))
    if set(output["seen_target_ids"]) != set(info["seen_target_ids"]):
        raise ValueError("induction seen_target_ids must exactly match cumulative actual development cases")
    scope = frozen_scope(run)
    current = ids(output["types"], "type")
    previous, old_lineage = None, {"all_issued_type_ids": [], "batch_chain": []}
    if info["previous"]:
        previous = induction_output(run, info["previous"])
        old_lineage = induction_output(run, info["previous"], "lineage.json")
    old_active = {t["id"] for t in previous["types"]} if previous else set()
    historical = set(old_lineage["all_issued_type_ids"])
    if (current - old_active) & historical:
        raise ValueError("a previously retired type ID has been reused")
    largest = max([int(i[1:]) for i in historical], default=0)
    if any(int(i[1:]) <= largest for i in current - historical):
        raise ValueError("new type IDs must be allocated above the historical maximum")
    graphs = {t: sealed(run, t, "Discovery", "single", "graph.json") for t in info["seen_target_ids"]}
    pools = {t: {"relation_ids": {r["id"] for r in g["relations"]}, "fact_ids": {f["id"] for f in g["source_facts"]}, "clue_ids": {c["id"] for c in g["clues"]}, "candidate_ids": {k["id"] for k in g["candidates"]}} for t, g in graphs.items()}
    for typ in output["types"]:
        references(typ["target_fields"], scope["fields"], typ["id"] + ".target_fields")
        for case in typ["evidence_cases"]:
            target = case["target_id"]
            if target not in pools:
                raise ValueError("type evidence refers to an unseen/nondevelopment target")
            for key, pool in pools[target].items():
                references(case[key], pool, typ["id"] + ":" + target + "." + key)
            if not any(case[key] for key in pools[target]):
                raise ValueError("type evidence must reference an actual R/F/C/K case ID")
    change_ids = {ident for change in output["change_log"] for key in ("from_ids", "to_ids") for ident in change[key]}
    if any(not re.fullmatch(r"T[0-9]{4,}", ident) for ident in change_ids):
        raise ValueError("change_log must use stable T IDs")
    if any(int(i[1:]) <= largest for i in change_ids - historical):
        raise ValueError("new change-log type IDs must exceed the historical maximum")
    issued = current | historical | change_ids
    for change in output["change_log"]:
        references(change["from_ids"], issued, "change_log.from_ids")
        references(change["to_ids"], issued, "change_log.to_ids")
    for rejected in output["rejected_patterns"]:
        references(rejected["case_target_ids"], info["seen_target_ids"], "rejected_patterns.case_target_ids")
    lineage = {"batch_id": info["batch_id"], "previous": info["previous"], "batch_chain": old_lineage["batch_chain"] + [info["batch_id"]], "batch_target_ids": info["batch_targets"], "seen_target_ids": info["seen_target_ids"], "all_issued_type_ids": sorted(issued, key=lambda i: int(i[1:])), "researcher_rule_seed_count": 0, "source_arm": "Discovery", "source_stage": "single"}
    return lineage


def seal_induce(run, batch, raw_path, receipt_path):
    if (run / "types/freeze.json").exists():
        raise ValueError("types frozen; no new induction output may be sealed")
    jobdir = stage_dir(run, "prompts", "__types__", "induce", batch)
    info = read(jobdir / "job.json")
    if sha((jobdir / "model_input.md").read_bytes()) != info["input_sha256"]:
        raise ValueError("induction prompt changed")
    raw, dispatch_bytes = Path(raw_path).read_bytes(), Path(receipt_path).read_bytes()
    attempt = stage_dir(run, "raw", "__types__", "induce", batch) / "attempts" / (sha(raw) + "-" + sha(dispatch_bytes))
    write_once(attempt / "raw.json", raw)
    write_once(attempt / "dispatch_receipt.json", dispatch_bytes)
    dest = stage_dir(run, "sealed", "__types__", "induce", batch)
    if (dest / "receipt.json").exists():
        receipt = read(dest / "receipt.json")
        if receipt["outputs"]["raw.json"] != sha(raw) or receipt["outputs"]["dispatch_receipt.json"] != sha(dispatch_bytes):
            raise ValueError("different induction output/receipt already sealed")
        for filename, expected in receipt["outputs"].items():
            if sha((dest / filename).read_bytes()) != expected:
                raise ValueError("sealed induction output changed")
        return receipt
    dispatch = json.loads(dispatch_bytes)
    agent = dispatch.get("agent_id", dispatch.get("reader_id"))
    if not isinstance(agent, str) or not agent.strip():
        raise ValueError("induction receipt needs actual fresh worker ID")
    if (dispatch.get("model"), dispatch.get("effort")) != ("gpt-6-astra", "max"):
        raise ValueError("induction must be actual gpt-6-astra max")
    if not (dispatch.get("fresh_context") is True or dispatch.get("context") == "fresh"):
        raise ValueError("induction must have a fresh context")
    if dispatch.get("paid_api_cost") != 0 or dispatch.get("input_sha256") != info["input_sha256"]:
        raise ValueError("induction receipt cost or input hash mismatch")
    for path in (run / "sealed").glob("*/*/*/receipt.json"):
        if read(path).get("agent_id") == agent:
            raise ValueError("worker identity already used")
    if len(raw.decode()) > info["maximum_output_characters"]:
        raise ValueError("induction output exceeds registered cap; attempt retained")
    for target in info["batch_targets"]:
        actual = stage_dir(run, "sealed", target, "Discovery", "single")
        if sha((actual / "raw.json").read_bytes()) != info["dependencies"][target]["raw_sha256"]:
            raise ValueError("development source changed after induction preparation")
    output = parse_raw(raw)
    lineage = validate_types(run, output, info)
    products = {"raw.json": raw, "dispatch_receipt.json": dispatch_bytes, "types.json": encode(output), "lineage.json": encode(lineage), "change_log.json": encode(output["change_log"]), "rejected_patterns.json": encode(output["rejected_patterns"])}
    receipt = {**info, "agent_id": agent, "model": dispatch["model"], "effort": dispatch["effort"], "context": "fresh", "paid_api_cost": 0, "identity_evidence": dispatch.get("identity_evidence", "actual requested model and worker acknowledgement reported by operator; not server cryptographic attestation"), "sealed_at": now(), "sealing_implementation_sha256": sha(Path(__file__).read_bytes()), "outputs": {name: sha(data) for name, data in products.items()}, "output_characters": len(raw.decode()), "statistics": {"types": len(output["types"]), "cumulative_development_cases": len(output["seen_target_ids"])}}
    for name, data in products.items():
        write_once(dest / name, data)
    write_once(dest / "receipt.json", encode(receipt))
    return receipt


def freeze_types(run, batch):
    scope = frozen_scope(run)
    if (run / "types/freeze.json").exists():
        _, freeze = catalogue(run)
        if freeze["source_batch"] != batch:
            raise ValueError("cannot replace an already frozen catalogue")
        return freeze
    output, lineage = induction_output(run, batch), induction_output(run, batch, "lineage.json")
    if set(output["seen_target_ids"]) != set(scope["development_targets"]):
        raise ValueError("freeze requires all and only the 20 development cases")
    source = stage_dir(run, "sealed", "__types__", "induce", batch)
    cat = {"protocol": PROTOCOL["protocol"], "types": output["types"], "development_targets": scope["development_targets"], "source_batches": lineage["batch_chain"], "researcher_rule_seed_count": 0}
    data = encode(cat)
    source_graphs = {t: sha((stage_dir(run, "sealed", t, "Discovery", "single") / "graph.json").read_bytes()) for t in scope["development_targets"]}
    freeze = {"protocol": PROTOCOL["protocol"], "frozen_at": now(), "types_sha256": sha(data), "source_batch": batch, "source_batches": lineage["batch_chain"], "source_raw_sha256": sha((source / "raw.json").read_bytes()), "source_receipt_sha256": sha((source / "receipt.json").read_bytes()), "development_graphs": source_graphs, "development_targets": scope["development_targets"], "validation_updates_allowed": False, "type_count": len(cat["types"]), "researcher_rule_seed_count": 0, "implementation_sha256": sha(Path(__file__).read_bytes())}
    write_once(run / "types/frozen_types.json", data)
    write_once(run / "types/freeze.json", encode(freeze))
    return freeze


def status(run):
    scope = frozen_scope(run)
    counts = {arm: {"sealed_stages": 0, "final_targets": 0} for arm in ARMS}
    for path in (run / "sealed").glob("*/*/*/receipt.json"):
        r = read(path)
        if r.get("arm") in counts:
            counts[r["arm"]]["sealed_stages"] += 1
            counts[r["arm"]]["final_targets"] += int("answers.json" in r["outputs"])
    return {"targets": len(scope["targets"]), "fields": len(scope["fields"]), "arms": counts, "types_frozen": (run / "types/freeze.json").exists()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init"); p.add_argument("run", type=Path); p.add_argument("old_run", type=Path)
    p = sub.add_parser("prepare-single"); p.add_argument("run", type=Path); p.add_argument("target"); p.add_argument("arm", choices=ARMS, nargs="?", default="Discovery")
    p = sub.add_parser("prepare-discover"); p.add_argument("run", type=Path); p.add_argument("target"); p.add_argument("arm", choices=("Discovery", "NoType"), nargs="?", default="Discovery")
    p = sub.add_parser("prepare-apply"); p.add_argument("run", type=Path); p.add_argument("target")
    p = sub.add_parser("prepare-final"); p.add_argument("run", type=Path); p.add_argument("target"); p.add_argument("prep", choices=("discover", "apply")); p.add_argument("arm", choices=ARMS)
    p = sub.add_parser("prepare-induce"); p.add_argument("run", type=Path); p.add_argument("batch"); p.add_argument("--previous"); p.add_argument("--targets", nargs="+")
    p = sub.add_parser("seal-induce"); p.add_argument("run", type=Path); p.add_argument("batch"); p.add_argument("raw_path", type=Path); p.add_argument("receipt_path", type=Path)
    p = sub.add_parser("freeze-types"); p.add_argument("run", type=Path); p.add_argument("batch")
    p = sub.add_parser("seal"); p.add_argument("run", type=Path); p.add_argument("target"); p.add_argument("arm", choices=ARMS); p.add_argument("stage", choices=("single", "discover", "apply", "final")); p.add_argument("raw_path", type=Path); p.add_argument("receipt_path", type=Path)
    p = sub.add_parser("status"); p.add_argument("run", type=Path)
    args = vars(parser.parse_args()); command = args.pop("command")
    args["run"] = args["run"].resolve()
    with locked(args["run"]):
        result = {"init": init, "prepare-single": prepare_single, "prepare-discover": prepare_discover, "prepare-apply": prepare_apply, "prepare-final": prepare_final, "prepare-induce": prepare_induce, "seal-induce": seal_induce, "freeze-types": freeze_types, "seal": seal, "status": status}[command](**args)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
