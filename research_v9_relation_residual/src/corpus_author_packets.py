"""Private, target-free authoring exports. No natural-language corpus is fabricated.

A whole-world writer can read all shards. It is therefore an omniscient writer
constrained by an explicit knowledge contract, not 50 cognitively isolated agents.
Independent public-only and latent-consistency auditors must assess adherence.
"""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path
from corpus_common import SCHEMA_VERSION, canonical, digest, write_json, write_jsonl

AUTHORING_CONTRACT = {
    "task": "Write original Chinese social-media language for every assigned slot; preserve IDs, authors, chronology, parent links, and world facts.",
    "output": "UTF-8 JSONL, one object per scheduled slot: {\"record_id\": \"...\", \"text\": \"fresh authored language\"}. No metadata, evidence labels, predictions, or targets in text.",
    "completion": "A structural slot is not completed public language. Blank text, placeholders, generated prose templates and metadata-to-sentence expansion do not satisfy authoring.",
    "knowledge": "At each slot, use only its allowed_fact_ids, the author's ego relations already begun by that time, and earlier public records actually read in that post thread. Never invent another actor's private fact or use a future fact. A writer sees broader information but each actor must obey this contract.",
    "disclosure": "Facts and optional anchors are permissions and inspiration, not statements that must appear. Ordinary reactions and content without profile evidence are expected. Preserve ambiguous, omitted, historical and unobservable information. Never paste the biography into captions.",
    "voice": "Vary topics, rhythm, length, punctuation, humor, emoji, specificity, and mundane conversation in ways consistent with each voice. Avoid one shared template, repetitive task-like phrasing, and relation-label explanations.",
    "discourse": "other_person_host_directed refers to the host, commenter_self_statement concerns the commenter, self_statement_with_shared_context may state only genuinely shared facts with appropriate temporal context. Do not turn the commenter's own hobby, job, possessions or travel into a host fact. These private opportunity tags are not public gold labels.",
    "relations": "Relationships may appear naturally through address, memories or interaction; no obligation to name a relation. Parents have their own biographies and agendas. Friend/classmate/roommate/coworker roles can overlap and can be historical.",
    "time": "Use valid_from/valid_to and known_since. A historical fact may be recalled as historical; an ended role must not be asserted as current. Snapshot and all prior acquired text remain complete.",
    "independence": "No targets exist yet. No baseline/reader scores, inference outputs, desired gains or answer-key coverage may guide language.",
    "writer_model": "gpt-6.1-sol / high in a fresh context; execution provenance must be retained by the runner. This file does not claim a model was run.",
    "audit": "Author self-checks do not replace independent public-only support annotation and latent consistency review. Unsupported inferred profiles remain unsupported even if latent facts are true.",
}


def export_author_packets(world: dict, output_dir: Path, thread_batch_size: int = 20) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    facts = {f["fact_id"]: f for f in world["facts"]}
    actors = {a["actor_id"]: a for a in world["actors"]}
    comments = defaultdict(list)
    for comment in world["comments"]:
        comments[comment["post_id"]].append(comment)
    shards = []
    for index in range(0, len(world["posts"]), thread_batch_size):
        posts = world["posts"][index:index + thread_batch_size]
        slots = []
        for post in posts:
            slots.append(post)
            slots.extend(sorted(comments[post["record_id"]], key=lambda c: (c["at"], c["record_id"])))
        authors = sorted({s["author_id"] for s in slots})
        fact_ids = sorted({fid for s in slots for fid in s["allowed_fact_ids"]})
        ego_relations = [r for r in world["relations"] if r["a"] in authors or r["b"] in authors]
        # Include public handles for referenced alters; latent age/family/group/
        # activity attributes remain outside the public identity projection.
        identities = [{"actor_id": a, "display_name": actors[a]["display_name"], "handle": actors[a]["handle"]} for a in actors]
        shard = {"schema_version": SCHEMA_VERSION, "classification": "PRIVATE_AUTHORING_INPUT_NOT_PREDICTOR_INPUT",
                 "world_id": world["world_id"], "contract": AUTHORING_CONTRACT,
                 "writer_isolation": "omniscient_world_writer_obeying_per_actor_receipts; not cognitive isolation",
                 "structure_sha256": world["structure_sha256"],
                 "identities": identities,
                 "voices": {a: actors[a]["voice"] for a in authors},
                 "permitted_fact_dictionary": {fid: {k: v for k, v in facts[fid].items() if k not in {"disclosure_policy", "public_evidence_status"}} for fid in fact_ids},
                 "ego_relations": [{k: v for k, v in r.items() if k not in {"public_silence", "public_evidence_status"}} for r in ego_relations],
                 "slots": [{k: v for k, v in s.items() if k not in {"exposure_id", "evidence_status"}} for s in slots],
                 "all_slots_required": True, "targets": None}
        name = f"{world['world_id']}_threads_{index + 1:04d}_{index + len(posts):04d}.json"
        write_json(output_dir / name, shard, private=True)
        shards.append({"file": name, "posts": len(posts), "comments": len(slots) - len(posts),
                       "records": len(slots), "packet_sha256": digest(shard)})
    compact_summary = export_compact_writer_packet(world, output_dir)
    manifest = {"schema_version": SCHEMA_VERSION, "classification": "PRIVATE_AUTHORING_INPUT_NOT_PREDICTOR_INPUT",
                "world_id": world["world_id"], "status": "ready_for_genuine_authoring_no_language_completed",
                "writer_unit": "whole world; shards are display/read chunks, not mandatory fresh model jobs",
                "structure_sha256": world["structure_sha256"], "contract": AUTHORING_CONTRACT,
                "posts": len(world["posts"]), "comments": len(world["comments"]), "actors": len(world["actors"]),
                "output_schema": {"record_id": "exact scheduled string ID", "text": "fresh original authored UTF-8 content"},
                "shards": shards, "compact_whole_world_packet": compact_summary}
    write_json(output_dir / "manifest.json", manifest, private=True)
    # Empty text is an explicitly incomplete submission skeleton, never a record
    # in the public corpus. It lives only in the private authoring directory.
    write_jsonl(output_dir / "submission_skeleton.jsonl",
                ({"record_id": s["record_id"], "text": ""} for s in world["posts"] + world["comments"]), private=True)
    return manifest


def export_compact_writer_packet(world: dict, output_dir: Path) -> dict:
    """Deduplicate facts/receipts and encode rows with explicit column schemas.

    This is an alternate whole-world input, not extra data to read in addition
    to every verbose shard. Slot-specific allowed knowledge equals facts listed
    in that author's knowledge buckets with bucket date <= slot timestamp.
    """
    facts = {f["fact_id"]: f for f in world["facts"] if f["disclosure_policy"] == "optional"}
    buckets = defaultdict(lambda: defaultdict(list))
    for receipt in world["knowledge_receipts"]:
        if receipt["fact_id"] in facts:
            buckets[receipt["knower_actor_id"]][receipt["known_since"]].append(receipt["fact_id"])
    fact_cols = ["fact_id", "owner_actor_id", "key", "value", "valid_from", "valid_to", "context_id"]
    relation_cols = ["relation_id", "a", "b", "role", "valid_from", "valid_to", "context_id"]
    slot_cols = ["record_id", "record_type", "author_id", "host_actor_id", "at", "parent_record_id", "post_id", "topic", "intent", "discourse_focus", "temporal_register", "optional_anchor_fact_id"]
    slots = []
    comments = defaultdict(list)
    for c in world["comments"]:
        comments[c["post_id"]].append(c)
    for post in world["posts"]:
        for slot in [post] + sorted(comments[post["record_id"]], key=lambda r: (r["at"], r["record_id"])):
            slots.append([slot.get(key, slot["record_id"] if key == "post_id" else None) for key in slot_cols])
    packet = {"schema_version": SCHEMA_VERSION, "classification": "PRIVATE_AUTHORING_INPUT_NOT_PREDICTOR_INPUT",
              "world_id": world["world_id"], "structure_sha256": world["structure_sha256"],
              "contract": AUTHORING_CONTRACT,
              "read_me": "This compact whole-world packet replaces reading every verbose shard. Row arrays use the exact *_columns schemas. For a slot at T, permitted facts are the author's knowledge_by_actor buckets dated <=T, never another author's buckets. Facts with valid_to before T are historical only. Later records are not public context for earlier records. All 1050 output IDs are required once.",
              "actors": [{"actor_id": a["actor_id"], "display_name": a["display_name"], "handle": a["handle"], "voice": a["voice"]} for a in world["actors"]],
              "fact_columns": fact_cols, "facts": [[f[key] for key in fact_cols] for f in facts.values()],
              "knowledge_by_actor": {aid: {at: sorted(set(fids)) for at, fids in sorted(times.items())} for aid, times in buckets.items()},
              "relation_columns": relation_cols, "relations": [[r[key] for key in relation_cols] for r in world["relations"]],
              "slot_columns": slot_cols, "slots": slots, "targets": None}
    payload = canonical(packet) + b"\n"
    output = output_dir / "writer_packet.compact.json"
    output.write_bytes(payload)
    output.chmod(0o600)
    return {"file": output.name, "bytes": len(payload), "sha256": digest(packet), "records": len(slots),
            "knowledge_scope": "deduplicated per-author receipt buckets, evaluated at each slot time"}
