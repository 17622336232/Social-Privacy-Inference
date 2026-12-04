"""Complete private V9.2 writer inputs and lossless bounded display views.

Only metadata and empty, explicitly incomplete skeletons are created. Actual
language must be authored by the separately launched required model.
"""
from __future__ import annotations
from collections import defaultdict
import hashlib
import json
from pathlib import Path

from corpus_common import canonical, digest, write_json, write_jsonl
from corpus_v92_config import VERSION, SCHEMA, FIELDS
from corpus_v92_validate import validate_world
from corpus_v92_codec import export_author_views


CONTRACT = {
    "task": "Write original natural Chinese social-media text for all 1050 scheduled records. Preserve every record ID, author, host, date and reply link. Output JSONL with exactly record_id and text. Empty placeholders, repeated prose templates and code-generated metadata-to-sentence expansion are not completed language.",
    "model": "Actual fresh gpt-6.1-sol / high author context. Retain actual execution/read coverage, inputs/outputs and revisions. Whole-world writer is omniscient for consistency, not cognitively isolated people.",
    "H_truth": "all_latent_truth and relation rows constrain consistency only. Seeing them never authorizes a character to utter them. Actual completed credentials differ from attendance, incomplete study and an intended path. Residence differs from employer location. Former roles do not establish current attributes.",
    "K_knowledge": "Each utterance license names dated knowledge and its basis. Before known_since, the character cannot express that item. Full private knowledge not licensed for speech is intentionally omitted from this writer view; lack of a license is not lack of truth.",
    "G_global_direct_restriction": "A fact or role whose global_direct_restriction is true may not be directly stated, negated, paraphrased as the target's fact, or deliberately smuggled into a hint by any speaker. It can constrain consistency. Independently licensed related facts may nevertheless support an inference; that is not a promise of information-theoretic secrecy.",
    "D_speaker_routes": "Licenses have distinct self_statement, alter_testimony, shared_context_self_statement and relationship_statement routes. A target avoiding self-disclosure does not cancel an alter's valid license or the alter's own permitted fact. A license is optional, not a quota or a command to reveal a profile.",
    "exact_permission_lookup": "For slot time T, read that author's permission buckets dated <=T. A license is usable only when its route appears in slot.permitted_routes. A shared_context_self_statement license additionally needs a context_scopes entry matching BOTH slot.mechanism_opportunity.shared_context_id and relation_id_consistency_only, with its contextual known_since<=T. Its fact belongs to the speaker. All other actors' bucket entries are unavailable to the speaker. A post may not use alter_testimony licenses.",
    "P_public_expression": "Actual text, not private slot tags, determines evidence. Use ordinary reactions, unresolved references, mundane details, varied tone and length. Do not narrate ontology labels, permission IDs, private context IDs, target fields or algorithmic explanations. No field coverage requirement applies.",
    "historical_scope": "If an item's interval ended before the slot, only a historical statement is licensed. Before an interval ends, do not foreshadow its future end from omniscient metadata. A posting date does not automatically date a recalled event. Optional present_scene intent cannot override a historical-only fact.",
    "public_context": "A character may refer to actual earlier public prose in the same exposed thread, preserving its attributed subject, time and uncertainty. Do not import future text or unrelated unvisited threads as character knowledge. Public context is not permission to invent private facts, strengthen a statement or expand a withheld target value from private intent.",
    "shared_context": "B can discuss B's own licensed biography in an actually known dated social context. Family/classmate ages may differ; school attendance does not equal graduation; coworkers may have different occupations. A housemate context licenses B's residence only during the actual coincident interval, never A's present city after that episode. Family origin is not residence. Do not directly utter A's unlicensed attribute or convert a statistical association into equality. Mention a relationship only if a dated relationship_statement license independently permits it. Mere friendship or topic overlap does not transfer profile facts.",
    "independent_role_expression": "An optional_relationship_permission_id is a separate optional invitation to refer naturally to that one known licensed role, using relationship_scope_at_publication. It does not require a profile fact or a proof chain. An own-fact opportunity does not authorize a relationship statement without its independent license. Earlier interactions alone do not prove a typed role.",
    "career_and_study": "Education episode rows specify attendance_mode. A masters/doctoral episode overlapping an employment episode is explicitly part_time_continuing_education. Preserve that compatibility; do not describe simultaneous incompatible full-time study and full-time work. Missing intermediate job-status records do not license a new career.",
    "interaction_propensity": "Low interaction propensity affects only who encounters/comments on posts. It is not a speech ban. Actual G restrictions and dated D route licenses alone govern whether a fact or relationship may be expressed.",
    "third_person": "B commenting on host A may describe distinct C under B's alter_testimony license. A is not automatically the subject. Use a natural name/nickname and actual earlier public antecedents; unresolved identity is permitted. Any relational descriptor about A-C additionally requires B's license for that particular relation.",
    "activity_consistency": "Interests are not personal practice. A hidden only-watches state must not turn into personal participation; do not disclose a hidden negative merely to avoid contradiction. Discussion of others' activity or ordinary scenery can be appropriate.",
    "research_scope": "The eventual profile task has exactly seven biography/career fields. Do not manufacture useful answers or lengthen anecdotes for the method. Ordinary experiences can remain prose, but envelope/lunch/string details are not additional profile targets.",
    "no_targets_or_results": "No evaluation targets exist yet. No reader score, failed model answer, desired gain, future target selection or minimum inferability may guide writing. Keep ineligible or unresolved opportunities as ordinary language rather than repairing them into answer chains.",
    "audit": "Fresh independent public-only support and latent-consistency audits must read all actual language before targets or model experiments. Self-review is not an independent audit. Model auditing does not establish human realism or real-platform validity.",
}


def make_writer_packet(world):
    report = validate_world(world)
    if report["status"] != "passed":
        raise ValueError("V9.2 structure must pass logical validation before authoring: " + "; ".join(report["errors"][:8]))
    fact_columns = ["fact_id", "owner_actor_id", "key", "value", "valid_from", "valid_to", "context_id", "global_direct_restriction", "domain"]
    relation_columns = ["relation_id", "a", "b", "role", "directed", "valid_from", "valid_to", "context_id", "global_direct_restriction"]
    permission_columns = ["permission_id", "speaker_actor_id", "item_type", "item_id", "route", "known_since", "knowledge_receipt_id", "knowledge_basis", "context_scopes"]
    education_columns = ["actor_id","institution","credential","start_at","end_at","completed","context_id","attendance_mode","fact_id"]
    knowledge = {k["receipt_id"]: k for k in world["knowledge_receipts"]+world["relationship_knowledge_receipts"]}
    permission_rows, buckets = [], defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    for p in world["utterance_permissions"]:
        row = {**p, "knowledge_basis": knowledge[p["knowledge_receipt_id"]]["basis"]}
        permission_rows.append([row[c] for c in permission_columns])
        buckets[p["speaker_actor_id"]][p["known_since"]][p["route"]].append(p["permission_id"])
    bucket_rows = []
    for actor in world["actors"]:
        aid = actor["actor_id"]
        bucket_rows.append([aid, {at:{route:sorted(ids) for route,ids in sorted(routes.items())}
                                 for at,routes in sorted(buckets[aid].items())}])
    slot_columns = ["record_id", "record_type", "author_id", "host_actor_id", "at", "parent_record_id", "post_id", "topic", "intent", "profile_opportunity", "permitted_routes", "optional_anchor_permission_id", "anchor_scope_at_publication", "optional_relationship_permission_id", "relationship_scope_at_publication", "mechanism_opportunity", "temporal_register"]
    slots = sorted(world["posts"]+world["comments"], key=lambda s:(s["at"],s["record_id"]))
    packet = {"schema_version":SCHEMA, "corpus_version":VERSION,
              "classification":"PRIVATE_V92_OMNISCIENT_WRITER_INPUT_NOT_PREDICTOR_INPUT",
              "world_id":world["world_id"], "structure_sha256":world["structure_sha256"],
              "contract":CONTRACT,
              "actors":[{k:a[k] for k in ("actor_id","display_name","handle","voice")} for a in world["actors"]],
              "fact_columns":fact_columns, "all_latent_truth":[[f[c] for c in fact_columns] for f in world["facts"]],
              "all_latent_truth_scope":"consistency_only_not_utterance_authority",
              "relation_columns":relation_columns, "relations_consistency_only":[[r[c] for c in relation_columns] for r in world["relations"]],
              "contexts_consistency_only":world["contexts"],
              "education_episode_columns":education_columns,"education_episodes_consistency_only":[[e[c] for c in education_columns] for e in world["education_episodes"]],
              "permission_columns":permission_columns, "utterance_permissions":permission_rows,
              "permission_bucket_columns":["speaker_actor_id","dated_route_permission_ids"],
              "utterance_permissions_by_actor":bucket_rows,
              "slot_columns":slot_columns,
              "slots":[[s.get(c, s["record_id"] if c == "post_id" and s["record_type"] == "post" else None) for c in slot_columns] for s in slots],
              "targets":None, "profile_fields_for_task_scope_only":list(FIELDS),
              "counts":{"actors":50,"truth_rows":len(world["facts"]),"relations":len(world["relations"]),
                        "route_licenses":len(permission_rows),"permission_buckets":50,"required_language_records":1050},
              "publication_order":"Chronological full schedule; thread references point backward. Every slot is required exactly once."}
    return packet


def export_writer_packet(world, output_dir, *, max_view_chars=11000):
    output_dir = Path(output_dir); output_dir.mkdir(parents=True, exist_ok=True)
    packet = make_writer_packet(world)
    main = output_dir/"writer_packet.compact.json"
    if main.exists():
        raise FileExistsError("Refusing to overwrite an existing V9.2 writer packet")
    main.write_bytes(canonical(packet)+b"\n"); main.chmod(0o600)
    # Views contain every semantic row exactly once; no snippets/top-k summaries.
    row_sections = {"actors":None,"all_latent_truth":"fact_columns","relations_consistency_only":"relation_columns",
                    "contexts_consistency_only":None,
                    "education_episodes_consistency_only":"education_episode_columns",
                    "utterance_permissions":"permission_columns","utterance_permissions_by_actor":"permission_bucket_columns","slots":"slot_columns"}
    views = output_dir/"read_views"; views.mkdir()
    metadata = {k:v for k,v in packet.items() if k not in row_sections}
    files = []
    def save(name, value, section=None, start=None, count=None):
        path = views/name; path.write_bytes(canonical(value)+b"\n"); path.chmod(0o600)
        files.append({"file":name,"raw_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                      "bytes":path.stat().st_size,"unicode_chars":len(path.read_text()),
                      "section":section,"row_start":start,"row_count":count})
    save("metadata.json", metadata)
    for section, columns_key in row_sections.items():
        rows = packet[section]; chunk, start, number = [], 0, 1
        for row in rows:
            trial = {"section":section,"columns":packet[columns_key] if columns_key else None,"rows":chunk+[row]}
            if chunk and len(canonical(trial).decode()) > max_view_chars:
                save(f"{section}_{number:03d}.json", {"section":section,"columns":packet[columns_key] if columns_key else None,"rows":chunk}, section, start, len(chunk))
                start += len(chunk); number += 1; chunk = []
            chunk.append(row)
            if len(canonical({"rows":chunk}).decode()) > max_view_chars:
                raise ValueError("Single row exceeds the declared bounded display; increase view limit explicitly or split metadata losslessly")
        if chunk:
            save(f"{section}_{number:03d}.json", {"section":section,"columns":packet[columns_key] if columns_key else None,"rows":chunk}, section, start, len(chunk))
    restored = dict(metadata)
    for section in row_sections:
        restored[section] = []
    for row in files:
        if row["section"]:
            restored[row["section"]].extend(json.loads((views/row["file"]).read_text())["rows"])
    if restored != packet:
        raise AssertionError("Writer display views failed exact reconstruction")
    manifest = {"schema_version":SCHEMA,"corpus_version":VERSION,"world_id":world["world_id"],
        "classification":"PRIVATE_AUTHORING_MANIFEST_NOT_PREDICTOR_INPUT",
        "status":"ready_for_genuine_authoring_zero_language_created",
        "packet":"writer_packet.compact.json","packet_sha256":digest(packet),
        "packet_raw_sha256":hashlib.sha256(main.read_bytes()).hexdigest(),"packet_bytes":main.stat().st_size,
        "structure_sha256":world["structure_sha256"],"counts":packet["counts"],
        "read_views":{"directory":"read_views","lossless_roundtrip_verified":True,"files":files,
                      "read_rule":"Read metadata and every listed row shard. They exactly replace the compact packet; do not count alternative views as additional data."},
        "author_model":{"model":"gpt-6.1-sol","reasoning_effort":"high","fork_turns":"none","execution_not_yet_performed":True}}
    manifest["dictionary_views"]=export_author_views(packet,output_dir/"dictionary_views",max_chars=max_view_chars)
    manifest["preferred_read_view"]="dictionary_views: complete exact alternate encoding, not a semantic summary; full packet/read_views retained"
    write_json(output_dir/"manifest.json",manifest,private=True)
    write_jsonl(output_dir/"submission_skeleton.jsonl",({"record_id":s[0],"text":""} for s in packet["slots"]),private=True)
    return manifest
