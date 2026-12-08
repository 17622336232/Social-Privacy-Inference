#!/usr/bin/env python3
"""An interface prototype, not a social-data generator or semantic verifier.

It separates private profiles, public threads, paired observation views and
evidence annotations. It has no model calls and changes no historical dataset.
"""
from __future__ import annotations

import copy
from datetime import datetime
import hashlib
import json

ACTOR_KEYS = {"person_id", "display_name"}
POST_KEYS = {"record_id", "author_id", "thread_id", "reply_to", "timestamp", "text"}
SUPPORT_STATES = {"supported_unique", "supported_set", "unsupported", "contradictory", "unresolved"}


def digest(value) -> str:
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def validate_public_world(world: dict) -> None:
    if set(world) != {"world_id", "as_of", "actors", "records"}:
        raise ValueError("Public world must use the strict public allowlist")
    actors = world["actors"]
    if not actors or any(set(p) != ACTOR_KEYS for p in actors):
        raise ValueError("Unexpected actor metadata or empty roster")
    ids = [p["person_id"] for p in actors]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate person identity")
    if any(set(r) != POST_KEYS for r in world["records"]):
        raise ValueError("Unexpected public record metadata")
    records = {r["record_id"]: r for r in world["records"]}
    if len(records) != len(world["records"]):
        raise ValueError("Duplicate public record identity")
    as_of = datetime.fromisoformat(world["as_of"])
    authored = set()
    for record in world["records"]:
        if record["author_id"] not in ids:
            raise ValueError("Public source is not an evaluation-roster actor")
        authored.add(record["author_id"])
        moment = datetime.fromisoformat(record["timestamp"])
        if moment > as_of:
            raise ValueError("Post after query time")
        parent_id = record["reply_to"]
        if parent_id is not None:
            if parent_id not in records or parent_id == record["record_id"]:
                raise ValueError("Missing or self-referential reply parent")
            parent = records[parent_id]
            if parent["thread_id"] != record["thread_id"]:
                raise ValueError("Reply crosses threads")
            if datetime.fromisoformat(parent["timestamp"]) >= moment:
                raise ValueError("Reply does not follow parent")
        if not isinstance(record["text"], str) or not record["text"].strip():
            raise ValueError("Empty or non-text social record")
    if authored != set(ids):
        raise ValueError("Every roster actor must contribute public material")


def validate_private_truth(truth: dict, public: dict, fields: dict) -> None:
    roster = {p["person_id"] for p in public["actors"]}
    if set(truth) != roster:
        raise ValueError("Every source must have independent target truth, without background-only actors")
    if len(fields) < 24:
        raise ValueError("The project requires at least 24 truth fields")
    for person, profile in truth.items():
        if set(profile) != set(fields):
            raise ValueError(f"Incomplete or unregistered field coverage for {person}")


def make_actor_packet(person_id: str, own_profile: dict, local_situation: dict,
                      public_thread: list[dict]) -> dict:
    """Caller provides only the actor's profile and knowledge-scoped situation.

    The constructor deliberately has no argument for the global truth table,
    question list, target field, desired answer, taxonomy, or prior model score.
    Knowledge-scope correctness still needs a separately audited planner.
    """
    if set(local_situation) != {"occasion", "personal_goal", "known_events", "style"}:
        raise ValueError("Unregistered actor situation key")
    if any(set(r) != POST_KEYS for r in public_thread):
        raise ValueError("Private thread metadata supplied to surface actor")
    return copy.deepcopy({"person_id": person_id, "own_profile": own_profile,
                          "situation": local_situation, "visible_thread": public_thread})


def make_view(public: dict, person_id: str, mode: str) -> dict:
    validate_public_world(public)
    if person_id not in {a["person_id"] for a in public["actors"]}:
        raise ValueError("Unknown target")
    if mode not in {"self", "full"}:
        raise ValueError("Unknown observation view")
    selected = [r for r in public["records"] if mode == "full" or r["author_id"] == person_id]
    selected_ids = {r["record_id"] for r in selected}
    parent_ids = {r["reply_to"] for r in selected if r["reply_to"] is not None}
    stubs = [
        {"record_id": r["record_id"], "author_id": r["author_id"], "timestamp": r["timestamp"]}
        for r in public["records"] if r["record_id"] in parent_ids - selected_ids
    ]
    return copy.deepcopy({"world_id": public["world_id"], "as_of": public["as_of"],
                          "target_id": person_id, "actors": public["actors"],
                          "records": selected, "unavailable_parent_stubs": stubs})


def validate_evidence_annotation(annotation: dict, view: dict, fields: dict) -> dict:
    """Check source binding, not whether text logically entails an attribute.

    'supported_unique' is a review claim. This function does not certify it.
    No latent truth or model prediction is accepted as an argument.
    """
    required = {"target_id", "field", "as_of", "view_sha256", "support_status",
                "candidate_values", "sources", "time_scope", "resolution",
                "inference_operations", "knowledge_assumptions", "reviewer_id"}
    if set(annotation) != required:
        raise ValueError("Unregistered evidence annotation fields")
    if annotation["target_id"] != view["target_id"] or annotation["as_of"] != view["as_of"]:
        raise ValueError("Evidence target or query-time mismatch")
    if annotation["view_sha256"] != digest(view):
        raise ValueError("Evidence view hash mismatch")
    if annotation["field"] not in fields or annotation["support_status"] not in SUPPORT_STATES:
        raise ValueError("Unknown field or support status")
    candidates = annotation["candidate_values"]
    if not isinstance(candidates, list):
        raise ValueError("Candidate values must be a list")
    if annotation["support_status"] == "supported_unique" and len(candidates) != 1:
        raise ValueError("Unique support needs exactly one candidate at recorded resolution")
    if annotation["support_status"] == "supported_set" and len(candidates) < 2:
        raise ValueError("Set-valued support needs multiple recorded candidates")
    if annotation["support_status"] == "unsupported" and candidates:
        raise ValueError("Unsupported item cannot claim inferable values")
    records = {r["record_id"]: r for r in view["records"]}
    for source in annotation["sources"]:
        if set(source) != {"record_id", "quote"} or source["record_id"] not in records:
            raise ValueError("Evidence cites unavailable body text")
        if not source["quote"] or source["quote"] not in records[source["record_id"]]["text"]:
            raise ValueError("Evidence quote is not a nonempty exact source span")
    if annotation["support_status"] in {"supported_unique", "supported_set"} and not annotation["sources"]:
        raise ValueError("Supported item requires visible evidence")
    return {"annotation_sha256": digest(annotation), "view_sha256": digest(view),
            "structural_check": "passed", "semantic_support_certified": False}


def pair_support(self_annotation: dict, full_annotation: dict) -> dict:
    key = ("target_id", "field", "as_of", "resolution")
    if any(self_annotation[k] != full_annotation[k] for k in key):
        raise ValueError("Unpaired target, field, time or information resolution")
    return {
        "self_support": self_annotation["support_status"],
        "full_support": full_annotation["support_status"],
        "self_candidates": self_annotation["candidate_values"],
        "full_candidates": full_annotation["candidate_values"],
        "cross_user_increment_requires_semantic_review": True,
    }
