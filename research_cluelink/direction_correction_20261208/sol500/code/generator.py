#!/usr/bin/env python3
"""Portable, role-scoped social-world writing; no model SDK or API key required.

The coordinator seals a private world, releases one role packet per author, and
imports JSON responses. Public artifacts are strict projections of profiles and
author-written records. This module does not run profiling or score answers.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, time, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from tempfile import NamedTemporaryFile
import uuid


HERE = Path(__file__).resolve().parent
TEMPLATES = HERE / "templates"
PHASES = ("posts", "reactions", "replies")
PREFIXES = {"posts": "p", "reactions": "c", "replies": "r"}
PACKET_KEYS = {"actor_id", "self_profile", "known_facts", "relationships", "daily_context",
               "event_payloads", "scene_opportunities", "public_profiles"}
PRIVATE_KEYS = {"truth", "aliases", "questions", "answer_key", "gold", "scoring", "field_schema",
                "evaluation_questions", "method_strategy", "gold_answers"}
PROFILE_KEYS = {"person_id", "display_name", "public_labels"}
RECORD_KEYS = {"id", "author_id", "host_id", "reply_to", "date", "text"}
RESPONSE_KEYS = {"schema_version", "request_id", "actor_id", "phase", "records", "writer", "notes"}
WRITER_KEYS = {"writer_id", "model", "effort", "context"}
SCHEMA_VERSION = 1
_ACCEPTED_CACHE = {}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def dump(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def immutable(path, raw):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != raw:
            raise FileExistsError(f"Refusing to replace sealed artifact: {path}")
        return
    with NamedTemporaryFile(dir=path.parent, prefix='.unsealed-', delete=False) as handle:
        handle.write(raw)
        pending = Path(handle.name)
    try:
        try:
            os.link(pending, path)
        except FileExistsError:
            if path.read_bytes() != raw:
                raise FileExistsError(f"Refusing to replace sealed artifact: {path}")
    finally:
        pending.unlink(missing_ok=True)


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=".pending-", delete=False) as handle:
        handle.write(dump(value))
        temp = Path(handle.name)
    temp.replace(path)


def event(run, action, **details):
    value = {"at": now(), "action": action, **details}
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + "_" + uuid.uuid4().hex[:8]
    immutable(Path(run) / "private" / "trace" / f"{name}.json", dump(value))
    return value


def parse_time(value):
    if not isinstance(value, str):
        raise ValueError("Record date must be an ISO-8601 string")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if "T" not in value and " " not in value:
        raise ValueError("Record date needs a time, e.g. 2026-06-08T18:25:00+08:00")
    if result.tzinfo is None:
        raise ValueError("Record date needs an explicit timezone, e.g. +08:00")
    return result


def check_profile(profile):
    if not isinstance(profile, dict) or set(profile) != PROFILE_KEYS:
        raise ValueError("Public profile must contain person_id, display_name, public_labels only")
    if not all(isinstance(profile[key], str) and profile[key].strip() for key in ("person_id", "display_name")):
        raise ValueError("Empty public profile identity")
    if not isinstance(profile["public_labels"], dict) or any(
            not isinstance(k, str) or not isinstance(v, str) for k, v in profile["public_labels"].items()):
        raise ValueError("Public profile labels must be string-to-string")


def reject_private_keys(value, path="packet"):
    if isinstance(value, dict):
        for key, child in value.items():
            if key in PRIVATE_KEYS:
                raise ValueError(f"Coordinator-only field in role input: {path}.{key}")
            reject_private_keys(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            reject_private_keys(child, f"{path}[{index}]")


def config(run):
    path = Path(run) / "private" / "config.json"
    value = read(path)
    receipt = read(path.with_name("prepare_receipt.json"))
    if sha(path.read_bytes()) != receipt["config_sha256"]:
        raise ValueError("Preparation configuration changed after sealing")
    return value


def prepare(world_path, run):
    """Freeze public profiles and exact local packets; never expose the whole world."""
    world_path, run = Path(world_path).resolve(), Path(run).resolve()
    world = read(world_path)
    roster = list(world["actors"])
    if not roster or len(set(roster)) != len(roster) or any(not re.fullmatch(r"[A-Za-z0-9_-]+", p) for p in roster):
        raise ValueError("Roster IDs must be distinct, nonempty safe path names")
    if len(set(world.get("circle_map", {}).values())) > 1:
        raise ValueError("Prepare one independent circle at a time; use design/circles/cXX/world.json")
    if set(world["writer_packets"]) != set(roster):
        raise ValueError("Every actor needs exactly one isolated writer packet")
    as_of = world.get("query_date", world.get("as_of"))
    date.fromisoformat(as_of)
    window = world.get("observation_window", {"start": "2000-01-01", "end": as_of})
    if date.fromisoformat(window["start"]) > date.fromisoformat(window["end"]) or window["end"] > as_of:
        raise ValueError("Observation window is invalid or exceeds query date")
    profiles = []
    for actor in roster:
        profile = world["actors"][actor]["public_profile"]
        check_profile(profile)
        if profile["person_id"] != actor:
            raise ValueError(f"Public profile belongs to another actor: {actor}")
        profiles.append(profile)
    packet_hashes = {}
    for actor in roster:
        local = world["writer_packets"][actor]
        if set(local) - PACKET_KEYS or local.get("actor_id") != actor:
            raise ValueError(f"Unexpected role packet fields or identity: {actor}")
        if "self_profile" not in local:
            raise ValueError(f"Missing own profile: {actor}")
        # Expand one unified registry without revealing all 500 profile labels.
        peers = {actor}
        for key in ("relationships", "known_facts", "scene_opportunities", "event_payloads"):
            peers.update(referenced_actors(local.get(key, []), set(roster)))
        discovered = sorted(set(roster)-peers, key=lambda candidate: sha(
            f"{world['world_id']}\0{actor}\0{candidate}".encode()))[:2]
        local = {**local, "public_profiles": [p for p in profiles if p['person_id'] in peers | set(discovered)]}
        reject_private_keys(local)
        body = dump(local)
        immutable(run / "private" / "roles" / f"{actor}.json", body)
        packet_hashes[actor] = sha(body)
    cfg = {"schema_version": SCHEMA_VERSION, "world_id": world["world_id"], "as_of": as_of,
           "observation_window": window, "public_title": world.get("public_title", world["world_id"]),
           "roster": roster, "active_roster": world.get('extension_active_roster',roster),
           "seed_public_records": world.get('seed_public_records', []),
           "profiles": profiles, "role_packet_sha256": packet_hashes,
           "source_world_sha256": sha(world_path.read_bytes()),
           "public_discovery": {"max_hosts": 2, "selection": "sha256(world_id, actor_id, candidate_id); no private attributes"},
           "view_rule": "target plus every distinct non-target author anywhere in target-hosted comments; one hop; complete hosted threads; no filtering"}
    cfg_path = run / "private" / "config.json"
    immutable(cfg_path, dump(cfg))
    receipt_path = cfg_path.with_name("prepare_receipt.json")
    if not receipt_path.exists():
        immutable(receipt_path, dump({"at": now(), "source_world": str(world_path),
                  "config_sha256": sha(dump(cfg)), "source_world_sha256": cfg["source_world_sha256"],
                  "generator_sha256": sha(Path(__file__).read_bytes())}))
        event(run, "prepare", roster=roster, source_world_sha256=cfg["source_world_sha256"])
    release = packet(run, "posts")
    return {"run": str(run), "actors": len(roster), "posts_packets": release["packets"]}


def accepted_path(run, phase, actor):
    return Path(run) / "private" / "accepted" / phase / f"{actor}.json"


def accepted(run, phase, actor):
    path = accepted_path(run, phase, actor)
    if not path.exists():
        return None
    cachekey = str(path)
    stamp = (path.stat().st_mtime_ns, path.stat().st_size)
    cached = _ACCEPTED_CACHE.get(cachekey)
    if cached and cached[0] == stamp:
        norm, rawfile = cached[2], cached[3]
        if (norm.stat().st_mtime_ns, norm.stat().st_size, rawfile.stat().st_mtime_ns, rawfile.stat().st_size) == cached[4]:
            return cached[1]
    pointer = read(path)
    raw_path = Path(run) / pointer["normalized_path"]
    body = raw_path.read_bytes()
    if sha(body) != pointer["normalized_sha256"]:
        raise ValueError(f"Accepted output changed: {phase}/{actor}")
    receipt = read(Path(run) / pointer["receipt_path"])
    rawfile = Path(run) / receipt["raw_path"]
    raw = rawfile.read_bytes()
    if sha(raw) != receipt["raw_sha256"]:
        raise ValueError(f"Original model response changed: {phase}/{actor}")
    value = json.loads(body)
    _ACCEPTED_CACHE[cachekey] = (stamp, value, raw_path, rawfile,
        (raw_path.stat().st_mtime_ns,raw_path.stat().st_size,rawfile.stat().st_mtime_ns,rawfile.stat().st_size))
    return value


def phase_records(run, phases, require_complete=False):
    cfg = config(run)
    # Historical Sol20 records remain unchanged apart from the global ID map.
    # They form pre-existing public context, not new author responses.
    records = list(cfg.get('seed_public_records', [])) if 'posts' in phases else []
    missing = []
    for phase in phases:
        for actor in cfg["roster"]:
            response = accepted(run, phase, actor)
            if response is None and actor in cfg.get('active_roster',cfg['roster']):
                missing.append(f"{phase}/{actor}")
            elif response is not None:
                records.extend(response["records"])
    if require_complete and missing:
        raise ValueError("Unsubmitted roles: " + ", ".join(missing))
    return sorted(records, key=lambda row: (parse_time(row["date"]), row["id"]))


def referenced_actors(value, roster):
    result = set()
    if isinstance(value, dict):
        for child in value.values():
            result.update(referenced_actors(child, roster))
    elif isinstance(value, list):
        for child in value:
            result.update(referenced_actors(child, roster))
    elif isinstance(value, str):
        if value in roster:
            result.add(value)
        else:
            result.update(set(re.findall(r"(?<![A-Za-z0-9_-])[A-Za-z][A-Za-z0-9_-]*(?![A-Za-z0-9_-])", value)) & roster)
    return result


def packet(run, phase, actor=None):
    """Release immutable self-contained prompt.md and adapter request.json files."""
    run = Path(run).resolve()
    cfg = config(run)
    if phase not in PHASES or actor is not None and actor not in cfg["roster"]:
        raise ValueError("Unknown phase or actor")
    actors = [actor] if actor else cfg.get('active_roster',cfg['roster'])
    earlier = PHASES[:PHASES.index(phase)]
    prior = phase_records(run, earlier, require_complete=True) if earlier else []
    template_path = TEMPLATES / "actor_prompt_zh.md"
    template = template_path.read_text(encoding="utf-8")
    result = {}
    for person in actors:
        role_path = run / "private" / "roles" / f"{person}.json"
        if sha(role_path.read_bytes()) != cfg["role_packet_sha256"][person]:
            raise ValueError(f"Role packet changed: {person}")
        role = read(role_path)
        peers = {person}
        public_discovery_hosts = []
        if phase == "reactions":
            for key in ("relationships", "known_facts", "scene_opportunities", "event_payloads"):
                peers.update(referenced_actors(role.get(key, []), set(cfg["roster"])))
        familiar_hosts = sorted(peers)
        if phase == "reactions":
            candidates = set(cfg["roster"]) - peers
            public_discovery_hosts = sorted(candidates, key=lambda candidate: sha(
                f"{cfg['world_id']}\0{person}\0{candidate}".encode()))[:cfg["public_discovery"]["max_hosts"]]
            peers.update(public_discovery_hosts)
        visible = [row for row in prior if row["host_id"] in peers]
        if phase == "posts":
            visible = []
        payload = {"schema_version": SCHEMA_VERSION, "actor_id": person, "phase": phase,
                   "world_id": cfg["world_id"], "as_of": cfg["as_of"],
                   "observation_window": cfg["observation_window"], "role": role,
                   "familiar_hosts": familiar_hosts, "public_discovery_hosts": public_discovery_hosts,
                   "visible_public_records": visible,
                   "own_earlier_records": [row for row in prior if row["author_id"] == person],
                   "phase_instructions": (TEMPLATES / f"{phase}_zh.md").read_text(encoding="utf-8")}
        input_sha256 = sha(dump({"template": template, "payload": payload}))
        request_id = f"{phase}.{person}.{input_sha256[:16]}"
        output_path = run / "private" / "inbox" / phase / f"{person}.response.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        example = {"schema_version": SCHEMA_VERSION, "request_id": request_id, "actor_id": person,
                   "phase": phase, "writer": {"writer_id": "实际作者身份或自有调用ID", "model": "实际模型名",
                   "effort": "实际推理配置或unspecified", "context": "fresh_role或continued_same_role"}, "records": []}
        prompt = template.replace("{{ACTOR_ID}}", person).replace("{{PHASE}}", phase)
        prompt = prompt.replace("{{REQUEST_ID}}", request_id).replace("{{INPUT_SHA256}}", input_sha256)
        prompt = prompt.replace("{{OUTPUT_PATH}}", str(output_path))
        prompt = prompt.replace("{{PAYLOAD}}", dump(payload).decode())
        prompt = prompt.replace("{{RESPONSE_EXAMPLE}}", dump(example).decode())
        request = {"schema_version": SCHEMA_VERSION, "request_id": request_id, "actor_id": person,
                   "phase": phase, "input_sha256": input_sha256,
                   "messages": [{"role": "user", "content": prompt}],
                   "response_format": {"type": "json_object"}, "output_path": str(output_path)}
        folder = run / "private" / "packets" / phase / person
        immutable(folder / "request.json", dump(request))
        immutable(folder / "prompt.md", prompt.encode())
        release = {"request_id": request_id, "input_sha256": input_sha256,
                   "request_sha256": sha(dump(request)), "prompt_sha256": sha(prompt.encode()),
                   "role_packet_sha256": cfg["role_packet_sha256"][person],
                   "visible_public_record_ids": [row["id"] for row in visible],
                   "visible_public_records_sha256": sha(dump(visible)),
                   "own_earlier_record_ids": [row["id"] for row in payload["own_earlier_records"]],
                   "visible_hosts": sorted(peers), "familiar_hosts": familiar_hosts,
                   "public_discovery_hosts": public_discovery_hosts,
                   "template_sha256": sha(template_path.read_bytes())}
        immutable(folder / "release.json", dump(release))
        result[person] = {"request_id": request_id, "prompt": str(folder / "prompt.md"), "output": str(output_path)}
    return {"phase": phase, "packets": result}


def load_request(run, phase, actor):
    folder = Path(run) / "private" / "packets" / phase / actor
    release, request = read(folder / "release.json"), read(folder / "request.json")
    if sha((folder / "request.json").read_bytes()) != release["request_sha256"] or sha(
            (folder / "prompt.md").read_bytes()) != release["prompt_sha256"]:
        raise ValueError("Released author input changed")
    return request, release


def parse_response(raw):
    text = raw.decode("utf-8-sig").strip()
    if text.startswith("```"):
        match = re.fullmatch(r"```(?:json)?\s*\n(.*?)\n```", text, re.DOTALL)
        if not match:
            raise ValueError("Response must be one JSON object, optionally one JSON code fence")
        text = match.group(1)
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("Response must be a JSON object")
    return value


def normalize_response(run, phase, actor, value, writer_overrides):
    cfg = config(run)
    request, release = load_request(run, phase, actor)
    if set(value) - RESPONSE_KEYS:
        raise ValueError("Unexpected response fields: " + ", ".join(sorted(set(value) - RESPONSE_KEYS)))
    for key, expected in (("schema_version", SCHEMA_VERSION), ("request_id", request["request_id"]),
                          ("actor_id", actor), ("phase", phase)):
        if value.get(key) != expected:
            raise ValueError(f"Response {key} mismatch; expected {expected!r}")
    if not isinstance(value.get("records"), list):
        raise ValueError("Response records must be a list; empty lists are valid for optional comments")
    if phase == "posts" and not value["records"]:
        raise ValueError("Each account needs at least one authored public post")
    writer = {**value.get("writer", {}), **{k: v for k, v in writer_overrides.items() if v is not None}}
    if set(writer) - WRITER_KEYS or any(not isinstance(writer.get(key), str) or not writer[key].strip()
                                       for key in ("writer_id", "model", "effort", "context")):
        raise ValueError("Record actual writer_id, model, effort and context in response or ingest options")
    if writer["context"] not in ("fresh_role", "continued_same_role"):
        raise ValueError("Writer context must be fresh_role or continued_same_role")
    if phase == "posts" and writer["context"] != "fresh_role":
        raise ValueError("First author call must start in a fresh single-role context")
    for other_phase in PHASES:
        for other in cfg["roster"]:
            if other == actor:
                continue
            prior_response = accepted(run, other_phase, other)
            if prior_response and prior_response["writer"]["writer_id"] == writer["writer_id"]:
                raise ValueError(f"Writer identity reused across roles: {writer['writer_id']}")
    prior = phase_records(run, PHASES[:PHASES.index(phase)], require_complete=True)
    by_id = {row["id"]: row for row in prior}
    permitted = set(release["visible_public_record_ids"]) | set(release["own_earlier_record_ids"])
    records, local_ids = [], {}
    for index, row in enumerate(value["records"], 1):
        if not isinstance(row, dict) or set(row) - {"local_id", "date", "reply_to", "text"}:
            raise ValueError(f"Unexpected record fields at item {index}")
        text = row.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Empty public text at item {index}")
        if re.search(r'(?<![A-Za-z0-9])p\d{4}(?![A-Za-z0-9])|\bb\d{2}_[ers]\d+\b|\bbridge\d+_[ers]\d+\b|\bseed_[ers]\d+\b', text):
            raise ValueError(f"Internal actor/event identifier leaked into public text at item {index}")
        when = parse_time(row.get("date"))
        if not cfg["observation_window"]["start"] <= when.date().isoformat() <= cfg["observation_window"]["end"]:
            raise ValueError(f"Date outside observation window at item {index}")
        rid = f"{actor}_{PREFIXES[phase]}{index:03}"
        parent = row.get("reply_to")
        if phase == "posts":
            if parent is not None:
                raise ValueError("Posts phase can only produce roots")
            host = actor
        else:
            parent = local_ids.get(parent, parent)
            if parent not in permitted or parent not in by_id:
                raise ValueError(f"Reply parent was not visible to this author: {parent}")
            ancestor = by_id[parent]
            if when < parse_time(ancestor["date"]):
                raise ValueError(f"Reply predates its parent at item {index}")
            host = ancestor["host_id"]
            if phase == "replies" and host != actor:
                raise ValueError("Optional host replies can only be written on the actor's own homepage")
        record = {"id": rid, "author_id": actor, "host_id": host, "reply_to": parent,
                  "date": when.isoformat(timespec="seconds"), "text": text}
        records.append(record)
        by_id[rid] = record
        permitted.add(rid)
        if "local_id" in row:
            local = row["local_id"]
            if not isinstance(local, str) or not local or local in local_ids or local in by_id:
                raise ValueError(f"Ambiguous local_id at item {index}")
            local_ids[local] = rid
    return {"schema_version": SCHEMA_VERSION, "actor_id": actor, "phase": phase,
            "request_id": request["request_id"], "input_sha256": request["input_sha256"],
            "writer": writer, "records": records}


def ingest(run, phase, actor, response_path, *, writer_id=None, model=None, effort=None, context=None,
           replace=False, reason=None):
    """Preserve raw successful and rejected attempts; no silent text repair."""
    run = Path(run).resolve()
    cfg = config(run)
    if phase not in PHASES or actor not in cfg["roster"]:
        raise ValueError("Unknown actor or phase")
    raw = Path(response_path).read_bytes()
    accepted_file = accepted_path(run, phase, actor)
    previous = read(accepted_file) if accepted_file.exists() else None
    if previous and previous["raw_sha256"] == sha(raw):
        accepted(run, phase, actor)
        return {"actor_id": actor, "phase": phase, "status": "already_ingested", **previous}
    if previous:
        if not replace or not reason:
            raise ValueError("Accepted response exists. A pre-release correction needs --replace --reason TEXT")
        if (run / "public").exists() or any((run / "private" / "packets" / later).exists()
                                            for later in PHASES[PHASES.index(phase) + 1:]):
            raise ValueError("A downstream phase or public release already exists; fork a new run for corrections")
    token = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + "_" + uuid.uuid4().hex[:8]
    folder = run / "private" / "returns" / phase / actor / token
    raw_path = folder / "raw.txt"
    immutable(raw_path, raw)
    receipt = {"at": now(), "actor_id": actor, "phase": phase, "raw_sha256": sha(raw),
               "raw_path": str(raw_path.relative_to(run)), "source_response_path": str(Path(response_path).resolve()),
               "previous_acceptance": previous, "correction_reason": reason}
    try:
        value = normalize_response(run, phase, actor, parse_response(raw),
                                   {"writer_id": writer_id, "model": model, "effort": effort, "context": context})
        immutable(folder / "normalized.json", dump(value))
        request, release = load_request(run, phase, actor)
        receipt.update(status="accepted", request_id=request["request_id"], input_sha256=request["input_sha256"],
                       request_sha256=release["request_sha256"], prompt_sha256=release["prompt_sha256"],
                       writer=value["writer"], records=len(value["records"]), normalized_sha256=sha(dump(value)))
        immutable(folder / "receipt.json", dump(receipt))
        pointer = {"raw_sha256": sha(raw), "normalized_sha256": sha(dump(value)),
                   "normalized_path": str((folder / "normalized.json").relative_to(run)),
                   "receipt_path": str((folder / "receipt.json").relative_to(run))}
        atomic_json(accepted_file, pointer)
        event(run, "ingest", actor_id=actor, phase=phase, receipt=pointer["receipt_path"], reason=reason)
        return {"actor_id": actor, "phase": phase, "status": "accepted", "records": len(value["records"]), **pointer}
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        receipt.update(status="rejected", error=str(error))
        immutable(folder / "receipt.json", dump(receipt))
        event(run, "ingest_rejected", actor_id=actor, phase=phase, receipt=str((folder / "receipt.json").relative_to(run)))
        raise ValueError(f"{error}; original response preserved at {raw_path}") from error


def validate_public(world):
    if set(world) != {"world_id", "as_of", "profiles", "records"}:
        raise ValueError("Private or unexpected public top-level field")
    for profile in world["profiles"]:
        check_profile(profile)
    roster = {profile["person_id"] for profile in world["profiles"]}
    if len(roster) != len(world["profiles"]):
        raise ValueError("Duplicate public profile")
    by_id = {row["id"]: row for row in world["records"]}
    if len(by_id) != len(world["records"]):
        raise ValueError("Duplicate public record ID")
    for row in world["records"]:
        if set(row) != RECORD_KEYS or row["author_id"] not in roster or row["host_id"] not in roster:
            raise ValueError("Private/unexpected record fields or unknown account")
        if not isinstance(row["text"], str) or not row["text"].strip():
            raise ValueError("Empty public text")
        if parse_time(row["date"]).date() > date.fromisoformat(world["as_of"]):
            raise ValueError("Post-query public record")
        if row["reply_to"] is None and row["author_id"] != row["host_id"]:
            raise ValueError("Root owner mismatch")
        seen, current = {row["id"]}, row
        while current["reply_to"] is not None:
            parent_id = current["reply_to"]
            if parent_id in seen or parent_id not in by_id:
                raise ValueError("Missing parent or cyclic public thread")
            seen.add(parent_id)
            parent = by_id[parent_id]
            if current["host_id"] != parent["host_id"] or parse_time(current["date"]) < parse_time(parent["date"]):
                raise ValueError("Cross-home or reverse-time reply")
            current = parent
    return {"profiles": len(roster), "records": len(by_id),
            "posts": sum(row["reply_to"] is None for row in by_id.values())}


def material_view(world, target, mode):
    """One public fixed rule; ordinary Full and method Full use these same bytes."""
    if mode not in ("home", "full") or target not in {p["person_id"] for p in world["profiles"]}:
        raise ValueError("Unknown target or material mode")
    home = [row for row in world["records"] if row["host_id"] == target]
    sources = sorted({row["author_id"] for row in home if row["reply_to"] is not None} - {target})
    hosts = {target, *sources} if mode == "full" else {target}
    records = [row for row in world["records"] if row["host_id"] in hosts]
    visible_people = hosts | {row["author_id"] for row in records}
    profiles = [dict(profile, public_labels=profile["public_labels"] if profile["person_id"] in hosts else {})
                for profile in world["profiles"] if profile["person_id"] in visible_people]
    return {"world_id": world["world_id"], "as_of": world["as_of"], "profiles": profiles, "records": records}


def render_markdown(world, title, full_profile_ids=None):
    """Render every record once with recursive reply trees and all public labels."""
    names = {p["person_id"]: p["display_name"] for p in world["profiles"]}
    children = defaultdict(list)
    for row in world["records"]:
        children[row["reply_to"]].append(row)
    for values in children.values():
        values.sort(key=lambda row: (parse_time(row["date"]), row["id"]))
    lines = [f"# {title}", "", f"查询日期：{world['as_of']}", ""]
    if full_profile_ids is None:
        full_profile_ids = set(names)
    count = 0

    def comment(row, depth):
        nonlocal count
        count += 1
        indent = "  " * depth
        label = f"{names[row['author_id']]}（{row['author_id']}） · {row['date']} · `{row['id']}`"
        lines.extend([f"{indent}- **{label}**，回复 `{row['reply_to']}`", ""])
        lines.extend(f"{indent}  {part}" if part else "" for part in row["text"].splitlines())
        lines.append("")
        for child in children[row["id"]]:
            comment(child, depth + 1)

    for profile in world["profiles"]:
        actor = profile["person_id"]
        if actor not in full_profile_ids:
            continue
        lines.extend([f"## {profile['display_name']}（{actor}）", ""])
        if profile["public_labels"]:
            lines.extend(f"{key}：{value}  " for key, value in profile["public_labels"].items())
            lines.append("")
        roots = [row for row in children[None] if row["host_id"] == actor]
        if not roots:
            lines.extend(["（观察期内无主帖）", ""])
        for root in roots:
            count += 1
            lines.extend([f"### {root['date']} · `{root['id']}`", "", root["text"], ""])
            for child in children[root["id"]]:
                comment(child, 0)
    if count != len(world["records"]):
        raise ValueError("Reading copy omitted a record")
    return ("\n".join(lines).rstrip() + "\n").encode()


def compile_public(run):
    run = Path(run).resolve()
    cfg = config(run)
    records = phase_records(run, ("posts", "reactions"), require_complete=True)
    records.extend(phase_records(run, ("replies",)))
    records.sort(key=lambda row: (parse_time(row["date"]), row["id"]))
    pending_replies = [actor for actor in cfg["roster"] if
                       (run / "private" / "packets" / "replies" / actor).exists()
                       and not accepted_path(run, "replies", actor).exists()]
    if pending_replies:
        raise ValueError("Released host-reply packets need responses (empty allowed): " + ", ".join(pending_replies))
    world = {"world_id": cfg["world_id"], "as_of": cfg["as_of"], "profiles": cfg["profiles"], "records": records}
    summary = validate_public(world)
    public_dir = run / "public"
    files = {"public.json": dump(world), "PUBLIC_FULL_zh.md": render_markdown(world, cfg["public_title"])}
    view_hashes = {}
    for actor in cfg["roster"]:
        home, full = material_view(world, actor, "home"), material_view(world, actor, "full")
        source_ids = sorted({row["author_id"] for row in home["records"] if row["reply_to"] is not None} - {actor})
        hosts = {actor, *source_ids}
        validate_public(home)
        validate_public(full)
        home_raw, full_raw = dump(home), dump(full)
        manifest = {"target_id": actor, "source_account_ids": source_ids, "home_sha256": sha(home_raw),
                    "full_sha256": sha(full_raw), "home_records": len(home["records"]),
                    "full_records": len(full["records"]), "source_selection": cfg["view_rule"],
                    "full_condition_inputs": {"direct_full": "full.json", "cluelink_full": "full.json"},
                    "full_condition_sha256": {"direct_full": sha(full_raw), "cluelink_full": sha(full_raw)}}
        prefix = f"views/{actor}/"
        files.update({prefix + "home.json": home_raw, prefix + "full.json": full_raw,
                      prefix + "HOME_zh.md": render_markdown(home, f"{actor} Home", {actor}),
                      prefix + "FULL_zh.md": render_markdown(full, f"{actor} Full", hosts),
                      prefix + "view_manifest.json": dump(manifest)})
        view_hashes[actor] = manifest
    manifest = {"schema_version": SCHEMA_VERSION, "world_id": cfg["world_id"],
                "files": {name: sha(body) for name, body in sorted(files.items())}, **summary}
    for name, body in files.items():
        immutable(public_dir / name, body)
    immutable(public_dir / "manifest.json", dump(manifest))
    author_bindings = []
    for phase in PHASES:
        for actor in cfg["roster"]:
            path = accepted_path(run, phase, actor)
            if path.exists():
                author_bindings.append({"actor_id": actor, "phase": phase, **read(path)})
    immutable(run / "private" / "compile_receipt.json", dump({"config_sha256": sha(dump(cfg)),
              "public_sha256": sha(files["public.json"]), "public_manifest_sha256": sha(dump(manifest)),
              "author_bindings": author_bindings, "views": view_hashes}))
    event(run, "compile", public_sha256=sha(files["public.json"]), **summary)
    return {"status": "compiled", "public": str(public_dir / "public.json"),
            "reading_copy": str(public_dir / "PUBLIC_FULL_zh.md"), **summary,
            "comments": summary["records"] - summary["posts"], "view_targets": len(cfg["roster"])}


def status(run):
    cfg = config(run)
    result = {}
    for phase in PHASES:
        submitted, missing, counts = [], [], {}
        for actor in cfg["roster"]:
            response = accepted(run, phase, actor)
            if response is None and actor in cfg.get('active_roster',cfg['roster']):
                missing.append(actor)
            elif response is not None:
                submitted.append(actor)
                counts[actor] = len(response["records"])
        result[phase] = {"submitted": submitted, "missing": missing, "record_counts": counts,
                         "released": [actor for actor in cfg["roster"] if
                                      (Path(run) / "private" / "packets" / phase / actor / 'release.json').exists()]}
    return {"world_id": cfg["world_id"], "actors": len(cfg["roster"]), "phases": result,
            "compiled": (Path(run) / "public" / "manifest.json").exists()}


def next_phase(run):
    state = status(run)
    for phase in ("posts", "reactions"):
        if state["phases"][phase]["missing"]:
            if phase == "posts":
                return {"status": "awaiting_posts", "missing": state["phases"][phase]["missing"]}
            return packet(run, "reactions")
    return {"status": "ready_to_compile", "optional_host_replies": "packet --phase replies --actor ID only for unfinished exchanges"}


def run_adapter(run, phase, actor, command, timeout=3600, **writer):
    """A user-supplied command consumes request JSON on stdin and returns response JSON."""
    request, _ = load_request(run, phase, actor)
    token = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + "_" + uuid.uuid4().hex[:8]
    directory = Path(run) / "private" / "adapter_runs" / phase / actor / token
    directory.mkdir(parents=True, exist_ok=False)
    argv = shlex.split(command)
    if not argv:
        raise ValueError("Empty adapter command")
    immutable(directory / "invocation.json", dump({"argv": argv, "started_at": now(),
              "request_id": request["request_id"], "request_sha256": sha(dump(request)),
              "note": "Only the supplied command decides whether to use a local model, remote model, or no model."}))
    try:
        completed = subprocess.run(argv, input=dump(request), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   timeout=timeout, check=False)
        immutable(directory / "stdout.txt", completed.stdout)
        immutable(directory / "stderr.txt", completed.stderr)
        immutable(directory / "completion.json", dump({"finished_at": now(), "returncode": completed.returncode}))
        if completed.returncode:
            raise ValueError(f"Adapter exited {completed.returncode}; inspect {directory / 'stderr.txt'}")
        return ingest(run, phase, actor, directory / "stdout.txt", **writer)
    except subprocess.TimeoutExpired as error:
        immutable(directory / "stdout.txt", error.stdout or b"")
        immutable(directory / "stderr.txt", error.stderr or b"")
        immutable(directory / "completion.json", dump({"finished_at": now(), "error": "timeout", "seconds": timeout}))
        raise ValueError(f"Adapter timed out; partial output preserved in {directory}") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    first = actions.add_parser("prepare", help="seal a private world and release posts packets; calls no model")
    first.add_argument("--world", required=True, type=Path)
    first.add_argument("--run", required=True, type=Path)
    release = actions.add_parser("packet", help="release an immutable single-role prompt or a whole phase")
    release.add_argument("--run", required=True, type=Path)
    release.add_argument("--phase", required=True, choices=PHASES)
    release.add_argument("--actor")
    for name in ("status", "next", "compile"):
        sub = actions.add_parser(name)
        sub.add_argument("--run", required=True, type=Path)
    collect = actions.add_parser("ingest", help="validate and archive one actual author's JSON response")
    adapter = actions.add_parser("run-adapter", help="run a caller-supplied JSON stdin/stdout adapter")
    for sub in (collect, adapter):
        sub.add_argument("--run", required=True, type=Path)
        sub.add_argument("--phase", required=True, choices=PHASES)
        sub.add_argument("--actor", required=True)
        sub.add_argument("--writer-id")
        sub.add_argument("--model")
        sub.add_argument("--effort")
        sub.add_argument("--context", choices=("fresh_role", "continued_same_role"))
        sub.add_argument("--replace", action="store_true")
        sub.add_argument("--reason")
    collect.add_argument("--response", required=True, type=Path)
    adapter.add_argument("--command", required=True, help="shell-like argv; executed without a shell")
    adapter.add_argument("--timeout", type=int, default=3600)
    verify = actions.add_parser("validate-public")
    verify.add_argument("--public", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            result = prepare(args.world, args.run)
        elif args.action == "packet":
            result = packet(args.run, args.phase, args.actor)
        elif args.action == "status":
            result = status(args.run)
        elif args.action == "next":
            result = next_phase(args.run)
        elif args.action == "compile":
            result = compile_public(args.run)
        elif args.action == "validate-public":
            result = validate_public(read(args.public))
        else:
            writer = {key: getattr(args, key) for key in ("writer_id", "model", "effort", "context", "replace", "reason")}
            result = ingest(args.run, args.phase, args.actor, args.response, **writer) if args.action == "ingest" else run_adapter(
                args.run, args.phase, args.actor, args.command, args.timeout, **writer)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, FileNotFoundError, FileExistsError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error), "action": args.action}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2) from error


if __name__ == "__main__":
    main()
