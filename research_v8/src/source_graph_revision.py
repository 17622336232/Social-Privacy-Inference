"""Apply a bounded, source-anchored edit script to an immutable V2 graph.

This module does not call a model, produce a biography, or assess entailment.
Literal provenance and closed schemas prevent several structural failure modes;
they are not semantic or human validation. The existing V3 compiler is unchanged.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator

import source_graph_compiler as strict
import source_graph_compiler_v2 as v2
from experiment_io import write_new


VERSION = "source-graph-edit-v1"
COLLECTIONS = ("facts", "episodes", "cues", "event_links", "contexts")
DEFINITIONS = dict(zip(COLLECTIONS, ("fact", "episode", "cue", "event_link", "context")))
CONTENT_FIELDS = {"text", "media_description", "value"}
REASONS = ("missing_semantics", "subject_binding", "event_scope", "completion_state",
           "time_scope", "citation_support", "irrelevant_fragment", "duplicate",
           "relation_uncertainty", "counterevidence")
IDENTIFIER = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,95}$")
FORBIDDEN_KEYS = {"claims", "possible_claims", "finalclaims", "final_claims", "biography",
                  "final_profile", "profile_summary", "assertion", "reason", "proofs"}


def canonical_bytes(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def object_digest(obj):
    return hashlib.sha256(canonical_bytes(obj)).hexdigest()


def schema_errors(schema, obj):
    return sorted(f"schema {'.'.join(map(str, e.absolute_path))}: {e.message}"
                  for e in Draft202012Validator(schema).iter_errors(obj))


def patch_schema(graph_schema):
    """Use the existing graph contract, closing permissive relation extensions."""
    definitions = copy.deepcopy(graph_schema["$defs"])
    for definition in definitions.values():
        if definition.get("type") == "object":
            definition["additionalProperties"] = False
    nonempty_id = {"type": "string", "pattern": IDENTIFIER.pattern}
    reason_schema = {"type": "array", "minItems": 1, "uniqueItems": True,
                     "items": {"enum": list(REASONS)}}
    alternatives = []
    for collection, definition in DEFINITIONS.items():
        for operation in ("add", "replace", "remove"):
            properties = {"op": {"const": operation}, "collection": {"const": collection},
                          "id": nonempty_id, "reason_codes": reason_schema}
            required = ["op", "collection", "id", "reason_codes"]
            if operation != "remove":
                properties["value"] = {"$ref": f"#/$defs/{definition}"}
                required.append("value")
            alternatives.append({"type": "object", "properties": properties,
                                 "required": required, "additionalProperties": False})
    relation_update = {
        "type": "object", "properties": {
            "id": nonempty_id, "value": {"$ref": "#/$defs/relation"},
            "anchors": {"type": "array", "items": {"$ref": "#/$defs/anchor"}},
            "reason_codes": reason_schema},
        "required": ["id", "value", "anchors", "reason_codes"], "additionalProperties": False}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": "urn:social-privacy:source-graph-edit-v1", "type": "object",
            "properties": {"schema_version": {"const": VERSION},
                           "world_id": {"type": "string", "minLength": 1},
                           "base_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                           "edits": {"type": "array", "items": {"oneOf": alternatives}},
                           "relation_updates": {"type": "array", "items": relation_update}},
            "required": ["schema_version", "world_id", "base_sha256", "edits", "relation_updates"],
            "additionalProperties": False, "$defs": definitions}


def _forbidden_keys(obj, path=""):
    errors = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key.lower() in FORBIDDEN_KEYS:
                errors.append(f"{path}.{key}: final-profile/extra prose field forbidden")
            errors.extend(_forbidden_keys(value, f"{path}.{key}"))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            errors.extend(_forbidden_keys(value, f"{path}.{index}"))
    return errors


def _anchor_errors(anchors, sources, path):
    errors = []
    for anchor in anchors:
        source = sources.get(anchor.get("source_id"))
        field, quote = anchor.get("field"), anchor.get("quote")
        observed = strict.source_text(source, field) if source else None
        if field not in CONTENT_FIELDS:
            errors.append(f"{path}: anchor field is not a public content field")
        if not isinstance(quote, str) or not quote.strip() or observed is None or quote not in observed:
            errors.append(f"{path}: anchor does not literally occur in public source")
    return errors


def _short_text(value, limit, path, errors):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\n" in value or "\r" in value:
        errors.append(f"{path}: expected a nonempty single-line primitive label of at most {limit} characters")


def _primitive_errors(collection, item, world):
    """Guards on changed primitives only; immutable historical extraction stays intact."""
    errors = _forbidden_keys(item, item.get("id", "primitive"))
    sources = {s["id"]: s for s in world["sources"]}
    ident = item["id"]
    errors.extend(_anchor_errors(list(strict.all_anchors(item)), sources, ident))
    if not IDENTIFIER.fullmatch(ident):
        errors.append(f"{ident}: invalid primitive id")
    if collection == "facts":
        _short_text(item["attribute"], 80, f"{ident}.attribute", errors)
        if item["attribute"].lower() in {"profile", "summary", "biography", "final_profile", "claims"}:
            errors.append(f"{ident}: aggregate profile attribute is forbidden")
        values = item["value"] if isinstance(item["value"], list) else [item["value"]]
        if not values or len(values) > 12:
            errors.append(f"{ident}: fact value must contain one to twelve source-local scalar values")
        quotes = [a["quote"] for a in item["anchors"]]
        for value in values:
            if isinstance(value, str):
                _short_text(value, 160, f"{ident}.value", errors)
            # New inferred practice belongs in a cue/role, not an invented
            # biography text stored inside a scalar fact value.
            literal = str(value).lower() if isinstance(value, bool) else str(value)
            if not any(literal in quote for quote in quotes):
                errors.append(f"{ident}: fact value must occur in a primary literal quote; use cues/roles for inferred practice")
    elif collection == "cues":
        _short_text(item["domain"], 96, f"{ident}.domain", errors)
        _short_text(item["detail"], 480, f"{ident}.detail", errors)
        own_anchors = [a for a in item["anchors"] if a["source_id"] == item["source_id"]]
        if not own_anchors or not any(item["detail"] in a["quote"] for a in own_anchors):
            errors.append(f"{ident}: cue detail must be a literal span from its own speaker's source")
    elif collection == "episodes":
        _short_text(item["label"], 120, f"{ident}.label", errors)
        origin = sources.get(item["source_id"])
        if item["time"]["scope_episode_id"] != ident:
            errors.append(f"{ident}: time scope must name the same local episode")
        for role in item["roles"]:
            _short_text(role["role"], 48, f"{ident}.role", errors)
            _short_text(role["action"], 120, f"{ident}.action", errors)
        for qualifier in item["qualifiers"]:
            _short_text(qualifier["kind"], 48, f"{ident}.qualifier.kind", errors)
            _short_text(qualifier["value"], 160, f"{ident}.qualifier.value", errors)
            if qualifier["scope_episode_id"] != ident or not qualifier["anchors"]:
                errors.append(f"{ident}: qualifier needs its own local scope and anchors")
        # Include time/qualifiers in locality, not only the older primary/role/state check.
        if origin and any(strict.thread_id(sources[a["source_id"]]) != strict.thread_id(origin)
                          for a in strict.all_anchors(item) if a["source_id"] in sources):
            errors.append(f"{ident}: changed episode mixes threads; use separate episodes and event_links")
    elif collection == "contexts":
        _short_text(item["value"], 160, f"{ident}.context.value", errors)
    return errors


def apply_patch(base, patch, packet, graph_schema=None):
    """Return (new_graph, report), or reject the entire edit transaction.

    IDs cannot be recycled after removal, changed during replacement, moved
    across collections, or edited twice. Relation endpoints remain unchanged.
    All final references/coverage are checked after the complete transaction.
    """
    world = strict.unwrap(packet)
    graph_schema = graph_schema or packet.get("base_graph_contract")
    if graph_schema is None:
        raise ValueError("base graph contract is required")
    before = canonical_bytes(base)
    errors = schema_errors(patch_schema(graph_schema), patch)
    errors.extend(schema_errors(graph_schema, base))
    if errors:
        raise ValueError("; ".join(errors))
    errors.extend(_forbidden_keys(base))
    errors.extend(v2.validate_graph(base, world, require_relation_coverage=True))
    if patch["world_id"] != world["world_id"] or patch["world_id"] != base["world_id"]:
        errors.append("world_id mismatch")
    if patch["base_sha256"] != object_digest(base):
        errors.append("base_sha256 mismatch; patch may not overwrite another extraction")
    slots = {k: {x["id"]: copy.deepcopy(x) for x in base[k]} for k in (*COLLECTIONS, "relations")}
    original_ids = [x["id"] for k in (*COLLECTIONS, "relations") for x in base[k]]
    if len(original_ids) != len(set(original_ids)):
        errors.append("base object ids must be globally unique including relations")
    reserved = set(original_ids)
    edited, changes = set(), []
    for edit in patch["edits"]:
        operation, collection, ident = edit["op"], edit["collection"], edit["id"]
        if ident in edited:
            errors.append(f"{ident}: id edited more than once")
            continue
        edited.add(ident)
        exists = ident in slots[collection]
        if operation == "add":
            if ident in reserved:
                errors.append(f"{ident}: add collides with an existing or removed id")
                continue
            reserved.add(ident)
        elif not exists:
            errors.append(f"{ident}: {operation} requires an existing id in {collection}")
            continue
        if operation != "remove":
            item = edit["value"]
            if item["id"] != ident:
                errors.append(f"{ident}: replacement/add value cannot change the addressed id")
                continue
            errors.extend(_primitive_errors(collection, item, world))
            slots[collection][ident] = copy.deepcopy(item)
        else:
            del slots[collection][ident]
        changes.append({"op": operation, "collection": collection, "id": ident,
                        "reason_codes": edit["reason_codes"]})
    sources = {s["id"]: s for s in world["sources"]}
    for update in patch["relation_updates"]:
        ident, value = update["id"], update["value"]
        original = slots["relations"].get(ident)
        if ident in edited:
            errors.append(f"{ident}: id edited more than once")
        edited.add(ident)
        if original is None:
            errors.append(f"{ident}: relation replacement requires an existing relation id")
            continue
        if any(value[key] != original[key] for key in ("id", "source_id", "target_id")):
            errors.append(f"{ident}: relation id and directed endpoints are immutable")
        errors.extend(_forbidden_keys(value, ident))
        errors.extend(_anchor_errors(update["anchors"], sources, ident))
        cited = set(value["evidence_ids"])
        hypothesis_ids = [h["id"] for h in value["type_hypotheses"]]
        if len(hypothesis_ids) != len(set(hypothesis_ids)):
            errors.append(f"{ident}: type hypothesis ids must be unique within the relation")
        for hypothesis in value["type_hypotheses"]:
            cited.update(hypothesis["evidence_ids"])
        if cited != {a["source_id"] for a in update["anchors"]}:
            errors.append(f"{ident}: relation evidence ids and literal anchor sources must agree exactly")
        slots["relations"][ident] = copy.deepcopy(value)
        changes.append({"op": "replace", "collection": "relations", "id": ident,
                        "reason_codes": update["reason_codes"]})
    revised = copy.deepcopy(base)
    for collection in (*COLLECTIONS, "relations"):
        revised[collection] = list(slots[collection].values())
    errors.extend(schema_errors(graph_schema, revised))
    try:
        errors.extend(v2.validate_graph(revised, world, require_relation_coverage=True))
    except (KeyError, TypeError, ValueError) as exc:
        errors.append(f"revised graph validation: {exc}")
    if canonical_bytes(base) != before:
        raise AssertionError("original graph mutated")
    if errors:
        raise ValueError("; ".join(sorted(set(errors))))
    return revised, {"base_sha256": object_digest(base), "revised_sha256": object_digest(revised),
                     "patch_sha256": object_digest(patch), "changes": changes,
                     "operation_counts": dict(Counter(c["op"] for c in changes)),
                     "original_unchanged": True,
                     "validation_scope": "Closed structure, stable ids, complete relation coverage, local scopes and literal public provenance; not semantic entailment or empirical benefit."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="Prepared source_graph_patch session packet")
    parser.add_argument("--patch", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--receipt", required=True)
    args = parser.parse_args()
    packet = json.loads(Path(args.input).read_text())
    patch = json.loads(Path(args.patch).read_text())
    revised, receipt = apply_patch(packet["previous_output"], patch, packet)
    write_new(args.output, revised)
    write_new(args.receipt, receipt)
    print(json.dumps({"output": args.output, "receipt": args.receipt, **receipt}, ensure_ascii=False))


if __name__ == "__main__":
    main()
