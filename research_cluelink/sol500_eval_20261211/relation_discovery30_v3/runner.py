#!/usr/bin/env python3
"""Create isolated reader inputs and seal real responses. Never invokes a model."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import tempfile

import jsonschema

HERE = Path(__file__).resolve().parent


def local(name):
    spec = importlib.util.spec_from_file_location("relation30_v3_" + name, HERE / (name + ".py"))
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


inference = local("inference")
TEMPLATES = local("prompts").TEMPLATES
SCHEMAS = local("schemas").SCHEMAS
PROTOCOL = json.loads((HERE / "protocol.json").read_bytes())
ARMS = tuple(PROTOCOL["arms"])
MAIN, CONTROL = ARMS
STAGES = tuple(PROTOCOL["stages"])
SOURCE = PROTOCOL["source"]
Q_KEYS = {"question_id", "target_id", "as_of", "field", "group", "definition",
          "categories", "value_type", "accepted_answer_granularity"}


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def decode(data):
    def invalid(value):
        raise ValueError("non-finite number: " + value)
    return json.loads(data, object_pairs_hook=unique_object, parse_constant=invalid)


def read(path):
    return decode(Path(path).read_bytes())


def parse_raw(raw):
    text = raw.decode("utf-8").strip()
    if text.startswith("```") and text.endswith("```"):
        text = text[7 if text.startswith("```json") else 3:-3].strip()
    output = decode(text)
    if not isinstance(output, dict):
        raise ValueError("expected a single JSON object")
    return output


def write_once(path, data):
    """Atomic publish. Never modify an existing artifact, even on retry."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"refusing to overwrite immutable file: {path}")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(data)
        tmp.flush()
        os.link(tmp.name, path)


def verified(path, expected):
    data = Path(path).read_bytes()
    if sha(data) != expected:
        raise ValueError(f"missing or changed digest for {path}")
    return data


@contextmanager
def locked(run):
    manifest = run / "registry/manifest.json"
    if manifest.exists() and read(manifest).get("protocol") != PROTOCOL["protocol"]:
        raise ValueError("not a v3 run directory")
    run.mkdir(parents=True, exist_ok=True)
    with (run / ".relation30-v3.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def implementation():
    files = ("runner.py", "inference.py", "schemas.py", "prompts.py", "protocol.json",
             "../runner.py", "../protocol.json")
    return {name: sha((HERE / name).read_bytes()) for name in files}


def validate_scope(scope):
    targets = [f"p{i:04d}" for i in range(1, 101)]
    if (scope["as_of"] != PROTOCOL["as_of"] or scope["targets"] != targets
            or scope["development_targets"] != targets[:20]
            or scope["validation_targets"] != targets[20:]
            or len(set(scope["control_targets"])) != 20 or len(scope["control_targets"]) != 20
            or set(scope["control_targets"]) - set(targets[20:])
            or len(scope["fields"]) != 30 or len(set(scope["fields"])) != 30
            or set(scope["excluded_fields"]) != set(PROTOCOL["scope"]["excluded_fields"])
            or set(scope["fields"]) & set(scope["excluded_fields"])):
        raise ValueError("changed 100/20/80/20 split or 30-field scope")


def validate_public(view, target):
    if (set(view) != {"world_id", "as_of", "profiles", "records"}
            or view["as_of"] != PROTOCOL["as_of"]):
        raise ValueError("unexpected Full keys or date")
    people = inference.ids(view["profiles"], "person_id")
    if target not in people or any(set(p) != {"person_id", "display_name", "public_labels"}
                                   for p in view["profiles"]):
        raise ValueError("invalid account in Full")
    inference.ids(view["records"])
    if any(set(r) != {"id", "author_id", "host_id", "reply_to", "date", "text"}
           for r in view["records"]):
        raise ValueError("unexpected public record keys")


def validate_cards(cards, catalogue):
    """Check identity and scope. Semantic fidelity is reviewed outside this code."""
    old = {row["id"]: row for row in catalogue["types"]}
    if (len(old) != SOURCE["type_count"] or len(catalogue["types"]) != len(old)
            or inference.ids(cards["types"]) != set(old)):
        raise ValueError("compact cards must have exactly the original 23 IDs")
    for key in ("source_type_sha256", "source_types_sha256"):
        if key in cards and cards[key] != SOURCE["frozen_types_sha256"]:
            raise ValueError("compact card source digest mismatch")
    required = {"id", "name", "relation_condition", "source_feature_pattern",
                "target_fields", "interpretation", "boundaries", "distinguishes_from"}
    for card in cards["types"]:
        if set(card) != required:
            raise ValueError(f"unexpected compact card fields at {card['id']}: {set(card)^required}")
        fields = card["target_fields"]
        if (not isinstance(fields, list) or len(fields) != len(set(fields))
                or set(fields) != set(old[card["id"]]["target_fields"])):
            raise ValueError("changed target_fields at " + card["id"])
        for key in ("name", "relation_condition", "source_feature_pattern", "interpretation"):
            if not isinstance(card[key], str) or not card[key].strip():
                raise ValueError(f"empty card text {card['id']}.{key}")
        for key in ("boundaries", "distinguishes_from"):
            if not isinstance(card[key], list) or any(not isinstance(s, str) for s in card[key]):
                raise ValueError(f"expected text list at {card['id']}.{key}")
        if re.search(r"p[0-9]{4}", compact(card)):
            raise ValueError("do not embed development person IDs in operating cards")


def build_registry(old_run, cards):
    """Copy only the pinned v1 public registry, reused DirectFull and type lineage."""
    old_registry = old_run / "registry"
    old_manifest = decode(verified(old_registry / "manifest.json", SOURCE["registry_manifest_sha256"]))
    if old_manifest["protocol"] != SOURCE["protocol"]:
        raise ValueError("expected pinned v1 registry")
    products = {}

    def get(relative):
        data = verified(old_registry / relative, old_manifest["files"][relative])
        products[relative] = data
        return decode(data)

    old_scope = get("scope.json")
    validate_scope(old_scope)
    scope = {**old_scope, "protocol": PROTOCOL["protocol"]}
    products["scope.json"] = encode(scope)
    questions = []
    for target in scope["targets"]:
        qs = get(f"questions_by_target/{target}.json")
        if ([q["field"] for q in qs] != scope["fields"] or any(
                set(q) - Q_KEYS or q["target_id"] != target or q["as_of"] != scope["as_of"]
                or q["question_id"] != target + "__" + q["field"] for q in qs)):
            raise ValueError("fixed 30 questions changed for " + target)
        questions.extend(qs)
        validate_public(get(f"views/{target}/Full.json"), target)
        raw = get(f"initial/{target}/raw.json")
        initial = get(f"initial/{target}/answers.json")
        for packet in (raw, initial):
            if set(packet) != {"target_id", "answers"} or any(
                    set(a) != {"value", "confidence"} for a in packet["answers"].values()):
                raise ValueError("initial packet must contain only DirectFull predictions")
            if inference.legacy.answers_for(packet, target, qs) != initial:
                raise ValueError("original and normalized DirectFull disagree")
        # This is the sole derived artifact prepared for stage one.
        flags = {q: "gap" if inference.legacy.is_abstention(a["value"]) else "answered"
                 for q, a in initial["answers"].items()}
        products[f"availability/{target}.json"] = encode(flags)
    if get("questions.json") != questions:
        raise ValueError("aggregate question registry mismatch")
    for name, digest in (("freeze", "type_freeze_sha256"), ("frozen_types", "frozen_types_sha256")):
        rel = f"types/{name}.json"
        products[rel] = verified(old_run / rel, SOURCE[digest])
    freeze = decode(products["types/freeze.json"])
    catalogue = decode(products["types/frozen_types.json"])
    if (freeze["types_sha256"] != SOURCE["frozen_types_sha256"]
            or freeze["validation_updates_allowed"] is not False
            or catalogue["development_targets"] != scope["development_targets"]
            or freeze["development_targets"] != scope["development_targets"]
            or catalogue["researcher_rule_seed_count"] != 0):
        raise ValueError("v1 type provenance mismatch")
    validate_cards(decode(cards), catalogue)
    if sha(cards) != SOURCE["compact_cards_sha256"]:
        raise ValueError("expected the approved compact card file")
    products["types/cue_cards.json"] = cards
    products["prompt_templates.json"] = encode(TEMPLATES)
    products["protocol.json"] = (HERE / "protocol.json").read_bytes()
    for name, schema in SCHEMAS.items():
        jsonschema.Draft202012Validator.check_schema(schema)
        # Keep properties in the task's reading order in both the standalone
        # schema and the inline prompt. These exact bytes are pinned below.
        products[f"schemas/{name}.json"] = (
            json.dumps(schema, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
    return products


def init(run, old_run, cards):
    run, old_run = Path(run).resolve(), Path(old_run).resolve()
    if run.is_relative_to(old_run) or old_run.is_relative_to(run):
        raise ValueError("v3 run and v1 source must be distinct non-overlapping directories")
    registry = run / "registry"
    if (registry / "manifest.json").exists():
        frozen_scope(run)
        if checked_file(run, "types/cue_cards.json") != Path(cards).read_bytes():
            raise ValueError("different compact cards already registered")
        return {"run": str(run), "status": "already_initialized"}
    products = build_registry(old_run, Path(cards).read_bytes())
    manifest = {"protocol": PROTOCOL["protocol"], "source": SOURCE,
                "implementation": implementation(),
                "files": {name: sha(data) for name, data in products.items()}}
    for name, data in products.items():
        write_once(registry / name, data)
    write_once(registry / "manifest.json", encode(manifest))
    return {"run": str(run), "targets": 100, "development": 20, "validation": 80,
            "controls": decode(products["scope.json"])["control_targets"],
            "types": SOURCE["type_count"], "registry_manifest_sha256": sha(encode(manifest))}


def checked_file(run, relative):
    manifest = read(run / "registry/manifest.json")
    return verified(run / "registry" / relative, manifest["files"][relative])


def frozen_scope(run):
    manifest = read(run / "registry/manifest.json")
    if (manifest["protocol"] != PROTOCOL["protocol"] or manifest["source"] != SOURCE
            or manifest["implementation"] != implementation()):
        raise ValueError("registered protocol or implementation changed")
    # A changed operating card file also invalidates a control job, without
    # ever exposing a card to that reader. Validate the whole frozen method.
    for name in ("protocol.json", "prompt_templates.json", "types/cue_cards.json",
                 "types/frozen_types.json", "types/freeze.json",
                 *(f"schemas/{key}.json" for key in SCHEMAS)):
        verified(run / "registry" / name, manifest["files"][name])
    scope = decode(checked_file(run, "scope.json"))
    validate_scope(scope)
    return scope


def stage_dir(run, bucket, target, arm, stage):
    if (not re.fullmatch(r"p[0-9]{4}", target) or arm not in ARMS or stage not in STAGES
            or bucket not in ("prompts", "raw", "sealed")):
        raise ValueError("unknown target, arm or stage")
    return run / bucket / target / arm / stage


def verified_stage(run, target, arm, stage):
    folder = stage_dir(run, "sealed", target, arm, stage)
    data = (folder / "receipt.json").read_bytes()
    receipt = decode(data)
    expected = {"target_id": target, "arm": arm, "stage": stage, "context": "fresh",
                "model": PROTOCOL["reader"]["model"], "effort": PROTOCOL["reader"]["effort"],
                "paid_api_cost": 0, "registry_manifest_sha256": sha((run / "registry/manifest.json").read_bytes())}
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise ValueError("sealed stage identity or registry mismatch")
    required = {"graph.json", "raw.json", "dispatch_receipt.json", "validation_warnings.json"}
    if stage == "final":
        required |= {"answers.json", "changes.json", "decisions.json", "origins.json",
                     "prep_graph.json", "additions.json", "combined.json"}
    if set(receipt["outputs"]) != required:
        raise ValueError("incomplete sealed output set")
    for name, digest in receipt["outputs"].items():
        verified(folder / name, digest)
    job = stage_dir(run, "prompts", target, arm, stage)
    verified(job / "model_input.md", receipt["input_sha256"])
    verified(job / "job.json", receipt["job_sha256"])
    if stage == "final":
        dep = receipt["dependencies"]
        prep = stage_dir(run, "sealed", target, arm, "prep")
        verified(prep / "receipt.json", dep["preparation_receipt_sha256"])
        verified(prep / "graph.json", dep["preparation_graph_sha256"])
        if receipt["outputs"]["prep_graph.json"] != dep["preparation_graph_sha256"]:
            raise ValueError("final did not preserve preparation graph")
    return receipt, sha(data)


def freeze_identity(run):
    manifest = (run / "registry/manifest.json").read_bytes()
    files = decode(manifest)["files"]
    return {"protocol": PROTOCOL["protocol"], "registry_manifest_sha256": sha(manifest),
            "implementation": implementation(), "prompt_templates_sha256": files["prompt_templates.json"],
            "cards_sha256": files["types/cue_cards.json"],
            "source_types_sha256": files["types/frozen_types.json"],
            "schema_sha256": {key: files[f"schemas/{key}.json"] for key in SCHEMAS}}


def freeze_validation(run):
    scope = frozen_scope(run)
    for name, digest in read(run / "registry/manifest.json")["files"].items():
        verified(run / "registry" / name, digest)
    receipts = {}
    agents = set()
    for target in scope["development_targets"]:
        receipts[target] = {}
        for stage in STAGES:
            path = stage_dir(run, "sealed", target, MAIN, stage) / "receipt.json"
            if not path.exists():
                raise ValueError(f"development still pending: {target}/{stage}")
            receipt, digest = verified_stage(run, target, MAIN, stage)
            if receipt["agent_id"] in agents:
                raise ValueError("reused development context")
            agents.add(receipt["agent_id"])
            receipts[target][stage] = digest
    record = {**freeze_identity(run), "development_receipts": receipts,
              "validation_targets": scope["validation_targets"],
              "control_targets": scope["control_targets"], "validation_updates_allowed": False}
    path = run / "validation_freeze.json"
    record["frozen_at"] = read(path)["frozen_at"] if path.exists() else now()
    write_once(path, encode(record))
    return {"status": "frozen", "development_stages": len(agents),
            "validation_freeze_sha256": sha(encode(record)), "frozen_at": record["frozen_at"]}


def check_phase(run, scope, target, arm, stage):
    if target not in scope["targets"] or arm not in ARMS or stage not in STAGES:
        raise ValueError("target, arm or stage outside scope")
    if arm == CONTROL and target not in scope["control_targets"]:
        raise ValueError("not one of the v1 fixed matched controls")
    if target in scope["development_targets"]:
        return None
    path = run / "validation_freeze.json"
    if not path.exists():
        raise ValueError("complete the development 20 and freeze-validation before validation")
    data = path.read_bytes()
    freeze = decode(data)
    if (any(freeze.get(k) != v for k, v in freeze_identity(run).items())
            or freeze["validation_updates_allowed"] is not False
            or freeze["validation_targets"] != scope["validation_targets"]
            or freeze["control_targets"] != scope["control_targets"]):
        raise ValueError("validation freeze changed")
    for person in scope["development_targets"]:
        for step in STAGES:
            verified(stage_dir(run, "sealed", person, MAIN, step) / "receipt.json",
                     freeze["development_receipts"][person][step])
    return sha(data)


def profile_payload(run, target, arm, stage):
    scope = frozen_scope(run)
    freeze_sha = check_phase(run, scope, target, arm, stage)
    templates = decode(checked_file(run, "prompt_templates.json"))
    public = checked_file(run, f"views/{target}/Full.json")
    questions = checked_file(run, f"questions_by_target/{target}.json")
    schema_name = stage + ("_relation" if arm == MAIN else "_generic")
    schema = checked_file(run, f"schemas/{schema_name}.json")
    limit = PROTOCOL["budget"][stage + "_max_characters"]
    prefix = "RELATION" if arm == MAIN else "GENERIC"
    instructions = [templates[stage.upper() + "_COMMON"], templates[prefix + "_" + stage.upper()],
                    templates["FORMAT"], f"目标账号 {target}。查询日 {scope['as_of']}。"
                    f"原始输出最多 {limit} 个 Unicode 字符，无需用满。"]
    # Keep the original questions and Full. Adjacent field keys avoid a second
    # mapping from alphabetically sorted, fully-qualified question IDs.
    parts = [("30题原定义", questions.decode())]
    initial = flags = notes = cards = None
    dependencies = {}
    if stage == "prep":
        flags = checked_file(run, f"availability/{target}.json")
        index = field_index(decode(questions), decode(flags))
        parts.append(("初答字段索引（gap 缺口，answered 有值）",
                      json.dumps(index, ensure_ascii=False, indent=2)))
    parts.append(("完整 Full 公开材料", public.decode()))
    if stage == "final":
        prep_receipt, prep_digest = verified_stage(run, target, arm, "prep")
        prep_hash = prep_receipt["outputs"]["graph.json"]
        prep_path = stage_dir(run, "sealed", target, arm, "prep")
        notes = decode(verified(prep_path / "graph.json", prep_hash))
        dependencies = {"preparation_stage": "prep", "preparation_receipt_sha256": prep_digest,
                        "preparation_graph_sha256": prep_hash}
        initial = checked_file(run, f"initial/{target}/raw.json")
        parts.extend([("普通 DirectFull 初答原值", initial.decode()),
                      ("本次准备笔记", compact(ordered_notes(notes, scope["fields"])))])
    if arm == MAIN:
        catalogue = decode(checked_file(run, "types/cue_cards.json"))["types"]
        ids = inference.mentioned_types(notes) if notes is not None else inference.ids(catalogue)
        cards = [row for row in catalogue if row["id"] in ids]
        if cards:
            parts.append(("精简操作卡" if stage == "prep" else "准备中提及的精简操作卡", compact(cards)))
    parts.append(("输出 JSON Schema", compact(decode(schema))))
    chunks = [f"## {label}\n\n```json\n{value.rstrip()}\n```" for label, value in parts]
    text = "\n\n".join(instructions + chunks) + "\n"
    info = {"target_id": target, "arm": arm, "stage": stage, "schema": schema_name,
            "input_sha256": sha(text.encode()), "input_characters": len(text),
            "maximum_output_characters": limit, "dispatch": PROTOCOL["reader"],
            "material_sha256": sha(public), "questions_sha256": sha(questions),
            "initial_sha256": sha(initial) if initial is not None else None,
            "availability_sha256": sha(flags) if flags is not None else None,
            "card_ids": [card["id"] for card in cards or []],
            "presented_cards_sha256": sha(compact(cards).encode()) if cards else None,
            "types_sha256": SOURCE["frozen_types_sha256"] if arm == MAIN else None,
            "dependencies": dependencies, "schema_sha256": sha(schema),
            "protocol_sha256": sha(checked_file(run, "protocol.json")),
            "implementation_sha256": sha(encode(implementation())),
            "registry_manifest_sha256": sha((run / "registry/manifest.json").read_bytes()),
            "validation_freeze_sha256": freeze_sha}
    return text.encode(), info


def field_index(questions, flags):
    if (set(flags) != {q["question_id"] for q in questions}
            or not set(flags.values()) <= {"gap", "answered"}):
        raise ValueError("availability mask changed")
    return {status: [q["field"] for q in questions if flags[q["question_id"]] == status]
            for status in ("gap", "answered")}


def ordered_notes(notes, fields):
    # Registered graph bytes use sorted keys for hashing. Render a lossless
    # reading order, including the original (preparation-only) gap decisions.
    order = ("target_id", "relations", "source_facts", "clues", "candidates",
             "gap_review", "type_applications")
    result = {key: notes[key] for key in order if key in notes}
    result["gap_review"] = {f: notes["gap_review"][f] for f in fields if f in notes["gap_review"]}
    if result != notes:
        raise ValueError("cannot render incomplete preparation notes")
    return result


def prepare(run, target, arm, stage):
    data, info = profile_payload(run, target, arm, stage)
    folder = stage_dir(run, "prompts", target, arm, stage)
    write_once(folder / "model_input.md", data)
    write_once(folder / "job.json", encode(info))
    write_once(folder / "output_schema.json", checked_file(run, f"schemas/{info['schema']}.json"))
    incoming = stage_dir(run, "raw", target, arm, stage)
    incoming.mkdir(parents=True, exist_ok=True)
    return {**info, "model_input": str((folder / "model_input.md").resolve()),
            "raw_output": str((incoming / "incoming.json").resolve()),
            "receipt_output": str((incoming / "dispatch_receipt.json").resolve())}


def prepare_prep(run, target, arm=MAIN):
    return prepare(run, target, arm, "prep")


def prepare_final(run, target, arm=MAIN):
    return prepare(run, target, arm, "final")


def validate_dispatch(run, info, dispatch):
    agent = dispatch.get("agent_id", dispatch.get("reader_id"))
    if not isinstance(agent, str) or not agent.strip():
        raise ValueError("dispatch receipt requires a distinct actual reader ID")
    if any(dispatch.get(key) != info["dispatch"][key] for key in ("model", "effort", "paid_api_cost")):
        raise ValueError("wrong reader model, effort or cost")
    if dispatch.get("fresh_context") is not True and dispatch.get("context") != "fresh":
        raise ValueError("each stage requires a fresh reader context")
    if dispatch.get("input_sha256") != info["input_sha256"]:
        raise ValueError("wrong input hash on dispatch receipt")
    for key in ("target_id", "arm", "stage"):
        if key in dispatch and dispatch[key] != info[key]:
            raise ValueError(f"dispatch identity mismatch: {key}")
    for path in (run / "sealed").glob("*/*/*/receipt.json"):
        if read(path).get("agent_id") == agent:
            raise ValueError("reader identity already used for another stage")
    return agent


def seal(run, target, arm, stage, raw_path=None, receipt_path=None):
    folder = stage_dir(run, "prompts", target, arm, stage)
    incoming = stage_dir(run, "raw", target, arm, stage)
    dest = stage_dir(run, "sealed", target, arm, stage)
    if not (folder / "job.json").is_file():
        raise ValueError("prepare this job first")
    raw = Path(raw_path or incoming / "incoming.json").read_bytes()
    dispatch_bytes = Path(receipt_path or incoming / "dispatch_receipt.json").read_bytes()
    attempt = incoming / "attempts" / (sha(raw) + "-" + sha(dispatch_bytes))
    write_once(attempt / "raw.json", raw)
    write_once(attempt / "dispatch_receipt.json", dispatch_bytes)
    # Rebuild from the registered sources. A changed prompt plus a changed hash
    # cannot silently authorize a new job for a stage already prepared.
    prompt, info = profile_payload(run, target, arm, stage)
    verified(folder / "model_input.md", sha(prompt))
    verified(folder / "job.json", sha(encode(info)))
    verified(folder / "output_schema.json", info["schema_sha256"])
    if (dest / "receipt.json").exists():
        receipt, _ = verified_stage(run, target, arm, stage)
        if (receipt["outputs"]["raw.json"] != sha(raw)
                or receipt["outputs"]["dispatch_receipt.json"] != sha(dispatch_bytes)):
            raise ValueError("a different actual output or receipt is already sealed")
        return receipt
    dispatch = decode(dispatch_bytes)
    agent = validate_dispatch(run, info, dispatch)
    size = len(raw.decode("utf-8"))
    if size > info["maximum_output_characters"]:
        raise ValueError("raw output exceeds registered cap, attempt retained")
    output = parse_raw(raw)
    schema = decode(checked_file(run, f"schemas/{info['schema']}.json"))
    jsonschema.Draft202012Validator(schema).validate(output)
    if output["target_id"] != target:
        raise ValueError("target_id mismatch")
    scope = frozen_scope(run)
    public = decode(checked_file(run, f"views/{target}/Full.json"))
    warnings = []
    products = {"raw.json": raw, "dispatch_receipt.json": dispatch_bytes}
    if stage == "prep":
        graph = output
    else:
        prep = stage_dir(run, "sealed", target, arm, "prep")
        prep_bytes = verified(prep / "graph.json", info["dependencies"]["preparation_graph_sha256"])
        additions = output.get("additions", {})
        graph, origins = inference.extend_graph(decode(prep_bytes), additions)
        products.update({"prep_graph.json": prep_bytes, "additions.json": encode(additions),
                         "origins.json": encode(origins)})
    type_fields = ({c["id"]: c["target_fields"] for c in
                    decode(checked_file(run, "types/cue_cards.json"))["types"]}
                   if arm == MAIN else {})
    inference.validate_graph(graph, public, scope["fields"], info["card_ids"], warnings, type_fields)
    products["graph.json"] = encode(graph)
    questions = decode(checked_file(run, f"questions_by_target/{target}.json"))
    if stage == "prep":
        flags = decode(checked_file(run, f"availability/{target}.json"))
        gap_stats = inference.validate_gap_review(graph, field_index(questions, flags)["gap"])
    else:
        initial = decode(checked_file(run, f"initial/{target}/answers.json"))
        answers, changes, decisions = inference.revise(output, public, questions, initial, graph,
                                                       warnings, origins=origins)
        packet = {"target_id": target, "arm": arm, "answers": answers["answers"], "graph": graph,
                  "changes": changes, "decisions": decisions, "origins": origins,
                  "dependencies": info["dependencies"]}
        products.update({"answers.json": encode(answers), "changes.json": encode(changes),
                         "decisions.json": encode(decisions), "combined.json": encode(packet)})
    products["validation_warnings.json"] = encode(warnings)
    statistics = {key: len(graph.get(key, [])) for key in inference.POOLS}
    statistics["warnings"] = len(warnings)
    if stage == "prep":
        statistics["gap_review"] = gap_stats
    else:
        statistics["added_candidates"] = len(additions.get("candidates", []))
        statistics["patches_without_reported_K"] = sum(not c["used_candidate_ids"] for c in changes)
    receipt = {**info, "agent_id": agent, "model": dispatch["model"], "effort": dispatch["effort"],
               "context": "fresh", "paid_api_cost": dispatch["paid_api_cost"], "sealed_at": now(),
               "identity_evidence": dispatch.get("identity_evidence", "Operator dispatch and worker acknowledgement, not server attestation"),
               "job_sha256": sha(encode(info)), "output_characters": size, "statistics": statistics,
               "outputs": {name: sha(data) for name, data in products.items()}}
    for name, data in products.items():
        write_once(dest / name, data)
    # The receipt is the last file. Its absence always means pending.
    write_once(dest / "receipt.json", encode(receipt))
    return receipt


def status(run):
    scope = frozen_scope(run)
    counts = {}
    for arm in ARMS:
        targets = scope["targets"] if arm == MAIN else scope["control_targets"]
        stages = {stage: 0 for stage in STAGES}
        pending = []
        for target in targets:
            for stage in STAGES:
                path = stage_dir(run, "sealed", target, arm, stage) / "receipt.json"
                if path.exists():
                    verified_stage(run, target, arm, stage)
                    stages[stage] += 1
                elif stage == "final":
                    pending.append(target)
        counts[arm] = {"planned_targets": len(targets), "sealed": stages,
                       "final_targets": stages["final"], "pending_targets": pending,
                       "pending_questions": 30 * len(pending)}
    return {"targets": len(scope["targets"]), "fields": len(scope["fields"]),
            "validation_frozen": (run / "validation_freeze.json").exists(), "arms": counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    actions = {"init": init, "prepare-prep": prepare_prep, "prepare-final": prepare_final,
               "seal": seal, "freeze-validation": freeze_validation, "status": status}
    for name in actions:
        cmd = sub.add_parser(name)
        cmd.add_argument("run", type=Path)
        if name == "init":
            cmd.add_argument("old_run", type=Path)
            cmd.add_argument("cards", type=Path)
        elif name in ("prepare-prep", "prepare-final", "seal"):
            cmd.add_argument("target")
            if name == "seal":
                cmd.add_argument("arm", choices=ARMS)
                cmd.add_argument("stage", choices=STAGES)
                cmd.add_argument("raw_path", nargs="?", type=Path)
                cmd.add_argument("receipt_path", nargs="?", type=Path)
            else:
                cmd.add_argument("arm", choices=ARMS, nargs="?", default=MAIN)
    args = vars(parser.parse_args())
    action = args.pop("command")
    args["run"] = args["run"].resolve()
    if action != "init" and not (args["run"] / "registry/manifest.json").exists():
        parser.error("initialize the v3 run first")
    if action == "init":
        old = args["old_run"].resolve()
        if args["run"].is_relative_to(old) or old.is_relative_to(args["run"]):
            parser.error("v3 run and v1 source must not overlap")
    with locked(args["run"]):
        result = actions[action](**args)
    print(compact(result))


if __name__ == "__main__":
    main()
