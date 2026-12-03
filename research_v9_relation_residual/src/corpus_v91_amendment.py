"""Prospective V9.1 enrichment after author/auditor pilot, before any readers.

Immutable V9 worlds w01-w03 remain an initial-generator pilot. This module copies
only unauthored w04-w30 to a separate version, preserves base biographies and
publication topology, and augments private authoring opportunities. No language,
auditor judgment, prediction, score, selected target or answer key is generated.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import random
from corpus_common import active, canonical, digest, read_json, write_json, write_jsonl
from corpus_validate import validate_world

VERSION = "v9.1-third-person-and-shared-context-opportunities-1"
SCHEMA = "v9-corpus-structural-1.1"
CONFIG = {
    "version": VERSION,
    "amended_world_ids": [f"w{i:02d}" for i in range(4, 31)],
    "preserved_initial_generator_pilot": ["w01", "w02", "w03"],
    "third_person_opportunity_probability": 0.10,
    "shared_context_opportunity_probability": 0.08,
    "draw": "One uniform independent draw per existing comment; <.10 third person, [.10,.18) shared context, otherwise original opportunity. If no eligible candidate, retain original opportunity, without resampling the world or another mechanism.",
    "third_person_candidate_sampling": "Uniform among eligible dated fact/host-alter-relation pairs. No target, support label, reader score, failure case or profile gain is an input.",
    "shared_context_transfer_keys": ["education_institution", "employer"],
    "rates_status": "Prospectively enriched mechanism distribution; not representative platform prevalence.",
    "recoverability": "Opportunities do not guarantee public evidence, public entity resolution, relation recovery or target coverage. Omission/ambiguity may remain; independent public audit decides actual availability.",
    "role_receipt_temporal_rule": "Shared work/education/housing membership must overlap the host-alter role interval; a family third actor cannot know before birth. Dated private reports require pre-existing acquaintance paths.",
    "writer_truth_visibility": "All latent facts are visible to the omniscient writer strictly for consistency; only dated per-actor permission buckets authorize utterance.",
    "no_reader_basis": "Pilot author/public-support/latent-consistency audits identified sparse conditional relational transfer and interest/practice inconsistency before target selection or reader prediction. Not amended using model inference errors or desired score gains.",
}

CONTRACT = {
    "writer": "Fresh gpt-6.1-sol / high context; whole-world omniscient writer, not cognitively isolated actor agents. Retain actual execution hashes and read coverage.",
    "output": "UTF-8 JSONL only: exactly one {record_id,text} object per scheduled slot, original natural Chinese language, all IDs once. Multiple append batches allowed.",
    "two_views": "all_latent_truth rows constrain consistency and NEVER confer permission to utter. utterance_permissions_by_actor dated buckets are the ONLY private-fact utterance permissions; use buckets dated <=slot.at. Public facts actually read earlier in the thread may also be used with their public scope.",
    "withheld": "A hidden value can forbid contradictions but cannot be stated, negated, paraphrased, hinted as an intentional answer, or otherwise uttered as that actor's fact without permission. Do not turn visibility of all truth into omniscient character knowledge. Related public clues can independently make a hidden fact inferable; independent audit decides this.",
    "interest_is_not_practice": "Topic/interest never licenses doing the activity. A latent '只看不做' actor must not be described personally cycling, baking, gardening, playing etc. merely because the post topic names it. If that constraint itself is not disclosable, avoid stating the hidden negative. Watching, discussion or another person's activity may fit only when otherwise permitted; ignoring a topic is allowed to preserve consistency.",
    "chronology": "Ended facts/roles may be recalled as historical but not asserted as current. Future truth is consistency context only and cannot be uttered or foreshadowed before knowledge. No future records are earlier public context.",
    "ordinary_language": "Keep mundane reactions, varied voice/length/style, doubts, gaps and unresolved referents. Facts are not a biography checklist. Never generate corpus language with sentence templates or engineered answer-key summaries.",
    "third_person": "In a third_person_reference opportunity, B comments on host A's page about distinct actor C. Communicate naturally about C using only B's dated allowed anchor fact. A's hosting the thread does NOT make C's fact A's fact. Use a natural nickname or permitted relational reference, not an explicit synthetic actor ID. Prefer a reference already naturally introduced in earlier actual prose; absence of a unique public antecedent can leave it ambiguous. Do not force account resolution.",
    "role_knowledge": "A relational descriptor is permitted only if this slot carries a dated relationship-knowledge receipt authorizing B to know A-C's role. Otherwise use the permitted nickname/public identity context. Never copy hidden relation labels into public gold or narrate the ontology.",
    "shared_context": "In shared_context_disclosure, B may disclose B's own allowed school/employer fact. A and B truly share that specific context and interval; unrelated tastes/jobs never transfer. Do not explicitly state A's hidden fact. A reader would still need independently public relation/time evidence to transfer it.",
    "earlier_discourse": "earlier_discourse_opportunities are optional natural address/memory opportunities attached to already scheduled earlier public records. They may introduce a nickname or genuinely known shared role; they never require a complete resolution chain or future anchor fact. Inspect actual earlier prose before using it as evidence. Schedule metadata is not public evidence.",
    "targets": "No target IDs exist in this packet. Never ensure coverage for a future target or use reader scores. The enriched mechanism stratum must be reported separately from platform-prevalence claims.",
    "audits": "Fresh independent high-model public-only and latent-consistency audits are required; no human approval gate. Author self-checking is not an independent audit.",
}


def topology(world: dict) -> list:
    cols = ("record_id", "record_type", "author_id", "host_actor_id", "at", "parent_record_id", "post_id", "exposure_id")
    return [{k: s.get(k) for k in cols} for s in world["posts"] + world["comments"]]


def overlap(a: dict, b: dict) -> bool:
    start = max(a["valid_from"], b["valid_from"])
    ends = [x for x in (a.get("valid_to"), b.get("valid_to")) if x is not None]
    return not ends or start < min(ends)


def relation_active_or_historical(r: dict, at: str) -> bool:
    return r["valid_from"] <= at


def call_name(actor: dict) -> str:
    # Public identity-derived names; no latent relation or answer encoded.
    name = actor["display_name"]
    return name[1:] if len(name) >= 3 else "小" + name[0]


def amend_world(base: dict, mechanism_seed: str) -> tuple[dict, dict]:
    if base["world_id"] not in CONFIG["amended_world_ids"]:
        raise ValueError("Initial-generator pilot worlds w01-w03 cannot be amended")
    rng = random.Random(int.from_bytes(hashlib.sha256((VERSION + ":" + mechanism_seed + ":" + base["world_id"]).encode()).digest(), "big"))
    world = deepcopy(base)
    world["schema_version"] = SCHEMA
    world["corpus_version"] = VERSION
    world["population"] = "prospectively_enriched_mechanism_distribution_v9_1"
    world["status"] = "structural_registry_only_language_not_authored"
    actor_map = {a["actor_id"]: a for a in world["actors"]}
    facts = {f["fact_id"]: f for f in world["facts"]}
    contexts = {c["context_id"]: c for c in world["contexts"]}
    by_owner = defaultdict(list)
    for f in facts.values():
        by_owner[f["owner_actor_id"]].append(f)
    knowledge = defaultdict(list)
    for receipt in world["knowledge_receipts"]:
        knowledge[receipt["knower_actor_id"]].append(receipt)
    by_pair, by_actor_relation = defaultdict(list), defaultdict(list)
    for relation in world["relations"]:
        by_pair[tuple(sorted([relation["a"], relation["b"]]))].append(relation)
        by_actor_relation[relation["a"]].append(relation)
        by_actor_relation[relation["b"]].append(relation)
    records = {s["record_id"]: s for s in world["posts"] + world["comments"]}
    earlier_by_host_author = defaultdict(list)
    for slot in sorted(records.values(), key=lambda s: (s["at"], s["record_id"])):
        earlier_by_host_author[(slot["host_actor_id"], slot["author_id"])].append(slot)
    # A role is already first-hand knowledge for its endpoints; a third actor
    # knows it only through actual shared membership, or an explicitly sampled
    # dated report when acquainted with both endpoints. The latter is a new,
    # private latent conversation receipt, never public evidence.
    role_receipts = []
    role_receipt_index = {}
    for relation in world["relations"]:
        if relation["role"] == "online_contact_of":
            continue
        for aid in actor_map:
            known_since, basis = None, None
            if aid in (relation["a"], relation["b"]):
                known_since, basis = relation["valid_from"], "firsthand_participant"
            elif relation["context_id"] and aid in contexts.get(relation["context_id"], {}).get("members", []):
                ctx = contexts[relation["context_id"]]
                spans = []
                if ctx["kind"] in {"education", "work"}:
                    spans = [(f["valid_from"], f["valid_to"]) for f in by_owner[aid] if f["context_id"] == relation["context_id"] and f["key"] in {"education_institution", "employer"}]
                elif ctx["kind"] == "family_origin":
                    spans = [(f"{actor_map[aid]['birth_year']}-01-01T00:00:00Z", None)]
                elif ctx["kind"] == "housing":
                    spans = [(ctx["valid_from"], ctx["valid_to"])]
                for member_from, member_to in spans:
                    onset = max(relation["valid_from"], member_from)
                    ends = [end for end in (relation["valid_to"], member_to) if end is not None]
                    if not ends or onset < min(ends):
                        known_since, basis = onset, "firsthand_shared_membership_during_role_interval"
                        break
            else:
                one = [r for r in by_pair.get(tuple(sorted([aid, relation["a"]])), []) if r["role"] != "online_contact_of"]
                two = [r for r in by_pair.get(tuple(sorted([aid, relation["b"]])), []) if r["role"] != "online_contact_of"]
                if one and two and rng.random() < 0.25:
                    known_since = max(relation["valid_from"], min(r["valid_from"] for r in one), min(r["valid_from"] for r in two))
                    if relation["valid_to"] is not None and known_since >= relation["valid_to"]:
                        known_since = None
                    else:
                        basis = "private_report_between_acquainted_actors"
            if known_since is not None:
                known_since = max(known_since, f"{actor_map[aid]['birth_year']}-01-01T00:00:00Z")
                receipt = {"receipt_id": f"{world['world_id']}_rk{len(role_receipts) + 1:05d}", "knower_actor_id": aid,
                           "relation_id": relation["relation_id"], "known_since": known_since, "basis": basis}
                role_receipts.append(receipt)
                role_receipt_index[(aid, relation["relation_id"])] = receipt
    discourse_by_record = defaultdict(list)
    counts = Counter()
    mechanism_rows = []
    for slot in world["comments"]:
        draw = rng.random()
        requested = "third_person_reference" if draw < 0.10 else ("shared_context_disclosure" if draw < 0.18 else "original_opportunity")
        counts["drawn:" + requested] += 1
        if requested == "original_opportunity":
            slot["generation_stratum"] = "original_opportunity_backbone"
            continue
        a, b, at = slot["host_actor_id"], slot["author_id"], slot["at"]
        candidates = []
        allowed = {r["fact_id"]: r for r in knowledge[b] if r["known_since"] <= at and facts[r["fact_id"]]["disclosure_policy"] == "optional"}
        if requested == "third_person_reference" and a != b:
            for relation in by_actor_relation[a]:
                if relation["role"] == "online_contact_of" or not relation_active_or_historical(relation, at):
                    continue
                c = relation["b"] if relation["a"] == a else relation["a"]
                if c in (a, b):
                    continue
                for fid, receipt in allowed.items():
                    f = facts[fid]
                    if f["owner_actor_id"] != c or not overlap(f, relation):
                        continue
                    # Prior account interactions can supply an optional public
                    # identity/role premise, but no such premise is fabricated.
                    prior = [s for s in earlier_by_host_author.get((c, a), []) + earlier_by_host_author.get((a, c), []) if s["at"] < at and relation["valid_from"] <= s["at"]]
                    if not prior:
                        continue
                    candidates.append((f, relation, receipt, c, prior))
        elif requested == "shared_context_disclosure" and a != b:
            for relation in by_pair.get(tuple(sorted([a, b])), []):
                if relation["role"] not in {"classmate_of", "coworker_of"} or not relation_active_or_historical(relation, at):
                    continue
                for fid in allowed:
                    f = facts[fid]
                    if f["owner_actor_id"] != b or f["key"] not in CONFIG["shared_context_transfer_keys"] or f["context_id"] != relation["context_id"] or not overlap(f, relation):
                        continue
                    matches = [af for af in by_owner[a] if af["key"] == f["key"] and af["value"] == f["value"] and af["context_id"] == f["context_id"] and overlap(af, f) and overlap(af, relation)]
                    prior = [s for s in earlier_by_host_author.get((a, b), []) + earlier_by_host_author.get((b, a), []) if s["at"] < at and relation["valid_from"] <= s["at"]]
                    if matches and prior:
                        candidates.append((f, relation, allowed[fid], a, prior, matches[0]))
        if not candidates:
            slot["generation_stratum"] = "original_opportunity_backbone_no_eligible_enrichment"
            slot["unrealized_mechanism_draw"] = requested
            counts["unrealized_no_candidate:" + requested] += 1
            continue
        item = rng.choice(candidates)
        fact, relation, receipt, c, prior = item[:5]
        premise = rng.choice(prior)
        role_receipt = role_receipt_index.get((b, relation["relation_id"]))
        if role_receipt is not None and role_receipt["known_since"] > at:
            role_receipt = None
        mechanism = {"kind": requested, "speaker_actor_id": b, "host_actor_id": a,
                     "referenced_actor_id": c, "anchor_fact_id": fact["fact_id"],
                     "fact_knowledge_receipt": receipt,
                     "host_referenced_relation_id": relation["relation_id"],
                     "relation_time_status": "current_at_comment" if active(relation["valid_from"], relation["valid_to"], at) else "historical_only",
                     "optional_earlier_public_record_ids": [premise["record_id"]],
                     "public_premise_status": "opportunity_only_not_evidence_until_authored_and_independently_audited"}
        if requested == "third_person_reference":
            mechanism["reference_permissions"] = {"nickname": call_name(actor_map[c]), "public_identity_actor_id": c,
                                                  "relational_descriptor_allowed": role_receipt is not None,
                                                  "role_knowledge_receipt": role_receipt}
        else:
            mechanism["shared_context_id"] = fact["context_id"]
            mechanism["counterpart_latent_fact_id_consistency_only"] = item[5]["fact_id"]
            mechanism["utterance_scope"] = "speaker_self_fact_only; host fact requires separate public relational inference"
        slot["generation_stratum"] = "enriched_mechanism_opportunity"
        slot["v91_mechanism"] = mechanism
        # The earlier writer receives a natural opportunity, never a command to
        # utter hidden facts or complete the later inference chain.
        earlier_author = premise["author_id"]
        own_role_receipt = role_receipt_index.get((earlier_author, relation["relation_id"]))
        discourse = {"kind": "optional_identity_or_shared_context_antecedent", "for_later_record_id": slot["record_id"],
                     "participants": [a, c], "nickname": call_name(actor_map[c]),
                     "relation_id": relation["relation_id"],
                     "role_mention_allowed": own_role_receipt is not None and own_role_receipt["known_since"] <= premise["at"],
                     "constraint": "Optional natural address or shared memory only; do not disclose a later anchor fact or invent a public premise. Earlier record author must know any role mentioned. Can remain ambiguous."}
        if len(discourse_by_record[premise["record_id"]]) < 3:
            discourse_by_record[premise["record_id"]].append(discourse)
        counts["realized_opportunity:" + requested] += 1
        mechanism_rows.append({"record_id": slot["record_id"], "kind": requested, "speaker": b, "host": a, "referenced": c,
                               "anchor_fact_id": fact["fact_id"], "relation_id": relation["relation_id"], "earlier_record_id": premise["record_id"]})
    for post in world["posts"]:
        post["generation_stratum"] = "original_opportunity_backbone"
    for rid, opportunities in discourse_by_record.items():
        records[rid]["v91_earlier_discourse_opportunities"] = opportunities
    world["relationship_knowledge_receipts"] = role_receipts
    world["amendment"] = {"version": VERSION, "config_sha256": digest(CONFIG),
                          "base_structure_sha256": base["structure_sha256"], "base_publication_schedule_sha256": base["publication_schedule_sha256"],
                          "publication_topology_sha256": digest(topology(base)),
                          "all_latent_truth_visible_for_consistency_only": True,
                          "counts": dict(counts), "language_authored": False, "reader_predictions_seen": False,
                          "distribution": "enriched mechanism opportunity mixture, not platform prevalence"}
    world["publication_schedule_sha256"] = digest(world["posts"] + world["comments"])
    world["structure_sha256"] = digest({k: v for k, v in world.items() if k != "structure_sha256"})
    validation = validate_amended_world(base, world)
    if validation["status"] != "passed":
        raise ValueError(str(validation))
    return world, {"world_id": world["world_id"], "base_structure_sha256": base["structure_sha256"],
                   "amended_structure_sha256": world["structure_sha256"], "base_schedule_sha256": base["publication_schedule_sha256"],
                   "amended_schedule_sha256": world["publication_schedule_sha256"],
                   "publication_topology_sha256_unchanged": digest(topology(world)), "counts": dict(counts),
                   "latent_truth_rows": len(world["facts"]), "mechanism_rows": mechanism_rows, "validation": validation}


def validate_amended_world(base: dict, world: dict) -> dict:
    report = validate_world(world)
    errors = list(report["errors"])
    if topology(base) != topology(world):
        errors.append("Base publication/exposure topology changed")
    for key in ("actors", "facts", "relations", "contexts", "knowledge_receipts", "exposures"):
        if base[key] != world[key]:
            errors.append("Original latent structure changed: " + key)
    facts = {f["fact_id"]: f for f in world["facts"]}
    relations = {r["relation_id"]: r for r in world["relations"]}
    records = {s["record_id"]: s for s in world["posts"] + world["comments"]}
    for slot in world["comments"]:
        m = slot.get("v91_mechanism")
        if not m:
            continue
        b, a, c = m["speaker_actor_id"], m["host_actor_id"], m["referenced_actor_id"]
        f, r = facts[m["anchor_fact_id"]], relations[m["host_referenced_relation_id"]]
        if b != slot["author_id"] or a != slot["host_actor_id"] or m["anchor_fact_id"] not in slot["allowed_fact_ids"]:
            errors.append("Mechanism violates slot author/host/dated utterance permission")
        if m["fact_knowledge_receipt"]["known_since"] > slot["at"] or f["disclosure_policy"] != "optional":
            errors.append("Mechanism uses future or prohibited knowledge")
        if m["kind"] == "third_person_reference":
            if len({a, b, c}) != 3 or f["owner_actor_id"] != c or {r["a"], r["b"]} != {a, c}:
                errors.append("Third-person reference lacks distinct B/A/C and true A-C role")
            receipt = m["reference_permissions"]["role_knowledge_receipt"]
            if m["reference_permissions"]["relational_descriptor_allowed"] and (not receipt or receipt["known_since"] > slot["at"]):
                errors.append("Descriptor without dated role knowledge")
        elif m["kind"] == "shared_context_disclosure":
            other = facts[m["counterpart_latent_fact_id_consistency_only"]]
            if f["owner_actor_id"] != b or other["owner_actor_id"] != a or f["key"] != other["key"] or f["value"] != other["value"] or f["context_id"] != other["context_id"] or f["context_id"] != r["context_id"]:
                errors.append("Shared-context candidate does not license the stated narrow transfer")
        for rid in m["optional_earlier_public_record_ids"]:
            if rid not in records or records[rid]["at"] >= slot["at"]:
                errors.append("Antecedent opportunity is absent or not earlier")
    return {"status": "passed" if not errors else "failed", "errors": errors,
            "base_structural_checks": report["status"], "original_latent_structure_preserved": True,
            "publication_topology_preserved": topology(base) == topology(world)}


def export_writer_packet(world: dict, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    all_facts = world["facts"]
    buckets = defaultdict(lambda: defaultdict(list))
    facts = {f["fact_id"]: f for f in all_facts}
    for receipt in world["knowledge_receipts"]:
        if facts[receipt["fact_id"]]["disclosure_policy"] == "optional":
            buckets[receipt["knower_actor_id"]][receipt["known_since"]].append(receipt["fact_id"])
    fact_cols = ["fact_id", "owner_actor_id", "key", "value", "valid_from", "valid_to", "context_id", "disclosure_policy"]
    relation_cols = ["relation_id", "a", "b", "role", "valid_from", "valid_to", "context_id"]
    slot_cols = ["record_id", "record_type", "author_id", "host_actor_id", "at", "parent_record_id", "post_id", "topic", "intent", "discourse_focus", "temporal_register", "optional_anchor_fact_id", "generation_stratum", "v91_mechanism", "v91_earlier_discourse_opportunities"]
    comments = defaultdict(list)
    for s in world["comments"]:
        comments[s["post_id"]].append(s)
    slots = []
    for post in world["posts"]:
        for slot in [post] + sorted(comments[post["record_id"]], key=lambda s: (s["at"], s["record_id"])):
            slots.append([slot.get(k, slot["record_id"] if k == "post_id" else None) for k in slot_cols])
    packet = {"schema_version": SCHEMA, "corpus_version": VERSION, "classification": "PRIVATE_OMNISCIENT_WRITER_INPUT_NOT_PREDICTOR_INPUT",
              "world_id": world["world_id"], "structure_sha256": world["structure_sha256"], "contract": CONTRACT,
              "read_me": "All latent truth is non-disclosable consistency context. Permissions are separately bucketed per speaker/date. v91_mechanism overrides the old discourse_focus only for that slot; all other slots retain original opportunities. Earlier discourse opportunities remain optional and are not evidence until language is authored/audited.",
              "actors": [{"actor_id": a["actor_id"], "display_name": a["display_name"], "handle": a["handle"], "voice": a["voice"]} for a in world["actors"]],
              "fact_columns": fact_cols, "all_latent_truth": [[f[k] for k in fact_cols] for f in all_facts],
              "all_latent_truth_scope": "consistency_only_no_utterance_authority",
              "utterance_permissions_by_actor": {aid: {at: sorted(set(fids)) for at, fids in sorted(times.items())} for aid, times in buckets.items()},
              "relation_columns": relation_cols, "relations_consistency_only": [[r[k] for k in relation_cols] for r in world["relations"]],
              "role_utterance_permission": "An actor may know its own begun relations. Third-person relational descriptors additionally require the per-slot dated role receipt. No hidden role is public gold.",
              "slot_columns": slot_cols, "slots": slots, "targets": None,
              "counts": {"all_latent_truth_rows": len(all_facts), "directly_optional_fact_rows": sum(f["disclosure_policy"] == "optional" for f in all_facts), "required_public_records": len(slots)}}
    path = output_dir / "writer_packet.compact.json"
    path.write_bytes(canonical(packet) + b"\n"); path.chmod(0o600)
    write_jsonl(output_dir / "submission_skeleton.jsonl", ({"record_id": row[0], "text": ""} for row in slots), private=True)
    manifest = {"world_id": world["world_id"], "corpus_version": VERSION, "status": "ready_for_genuine_authoring_zero_language_created_by_builder",
                "packet": path.name, "packet_sha256": digest(packet), "packet_bytes": path.stat().st_size,
                "structure_sha256": world["structure_sha256"], "counts": packet["counts"], "mechanism_counts": world["amendment"]["counts"]}
    write_json(output_dir / "manifest.json", manifest, private=True)
    return manifest


def build(root: Path, world_ids: list[str] | None = None) -> dict:
    requested = CONFIG["amended_world_ids"] if world_ids is None else world_ids
    if not set(requested) <= set(CONFIG["amended_world_ids"]):
        raise ValueError("Only unauthored w04-w30 may be prospectively amended")
    original = root / "private/corpus_v9"
    new = root / "private/corpus_v9_1"
    new.mkdir(parents=True, exist_ok=True); new.chmod(0o700)
    registry = read_json(original / "seed_registry.json")
    target = read_json(original / "target_randomization.json")
    amendment_registry = {"version": VERSION, "config_sha256": digest(CONFIG),
                          "mechanism_seed_derivation": "sha256(private_original_world_seed + ':' + version); original seed unchanged and never public",
                          "original_seed_registry_sha256": digest(registry),
                          "target_seed_commitment_sha256_unchanged": target["public_protocol"]["target_seed_commitment_sha256"],
                          "registered_at": datetime.now(timezone.utc).isoformat(),
                          "no_reader_predictions": True, "targets_selected": False}
    private_registry = new / "amendment_registry.json"
    if private_registry.exists():
        prior = read_json(private_registry)
        if prior["config_sha256"] != digest(CONFIG):
            raise ValueError("V9.1 config already committed with a different hash; version the next amendment")
        amendment_registry = prior
    else:
        write_json(private_registry, amendment_registry, private=True)
    # Preserve the exact target seed and ranking protocol. Version binding is an
    # explicit prospective amendment below, not silent randomization reseeding.
    write_json(new / "target_randomization.json", target, private=True)
    mapping, manifests = [], []
    for wid in requested:
        if (original / "authored" / f"{wid}.jsonl").exists():
            raise ValueError(f"{wid} already has original authored language; do not silently amend it")
        base = read_json(original / "structures" / f"{wid}.json")
        seed = hashlib.sha256((registry["world_seeds"][wid] + ":" + VERSION).encode()).hexdigest()
        amended, row = amend_world(base, seed)
        output = new / "structures" / f"{wid}.json"
        if output.exists() and read_json(output)["structure_sha256"] != amended["structure_sha256"]:
            raise ValueError(f"{wid} V9.1 output differs from the existing version; refusing overwrite")
        write_json(output, amended, private=True)
        manifest = export_writer_packet(amended, new / "authoring" / wid)
        write_json(new / "validation" / f"{wid}.json", row, private=True)
        mapping.append({k: v for k, v in row.items() if k != "mechanism_rows"})
        manifests.append(manifest)
    public = {"version": VERSION, "config": CONFIG, "config_sha256": digest(CONFIG),
              "status": "prospective_structural_amendment_no_language_or_reader_outputs_generated",
              "authorization": "Root approved prospective reconstruction amendment under user authorization; w01-w03 original-generator pilot preserved",
              "amendment_basis": CONFIG["no_reader_basis"],
              "counting": {"initial_generator_pilot_actors": 150, "v9_1_registered_actors": 1350,
                           "total_distinct_registered_actors": 1500, "completed_language_actors_created_by_builder": 0,
                           "posts_registered_total": 9000, "comments_registered_total": 22500},
              "strata": {"initial_generator_pilot": ["w01", "w02", "w03"],
                         "v9_1_development": [f"w{i:02d}" for i in range(4, 11)],
                         "v9_1_selection_calibration": [f"w{i:02d}" for i in range(11, 17)],
                         "v9_1_confirmation": [f"w{i:02d}" for i in range(17, 31)],
                         "inference_scope": "Confirmation is conditional on the enriched V9.1 generating regime. Initial three pilot worlds are not claimed homogeneous. Slot mechanism rates are designed, not platform prevalence."},
              "target_protocol": {"original_protocol_sha256_unchanged": target["public_protocol"]["protocol_sha256"],
                                  "target_seed_commitment_sha256_unchanged": target["public_protocol"]["target_seed_commitment_sha256"],
                                  "targets_per_world": 5, "version_binding": "w01-w03 use original archives; w04-w30 use V9.1 archives. Same committed seed and original post-audited-language-seal ranking applied to each exact version's archive hash. No mixed duplicate world scoring."},
              "preserved": ["all original V9 structures/author inputs/texts", "base actors/facts/relations/contexts/knowledge/exposures", "post/comment authors, IDs, dates, parents and exposure IDs", "original seed values", "target seed and commitment"],
              "modified_only_in_new_version": ["private writer receives ALL latent facts as non-disclosable constraints", "separate dated utterance permissions", "10% third-person/8% shared-context opportunity draws with eligibility filtering and no replacement", "dated third-actor relationship knowledge receipts", "optional earlier discourse/identity premises", "version-specific schedule/structure hashes"],
              "observability": "Independent public-only model audit determines actual identity resolution, relation premises and atomic support after fresh language; no latent metadata is public gold; unobservable truth stays unobservable.",
              "current_processed_worlds": requested, "before_after_mapping": mapping,
              "writer_packet_manifests": manifests,
              "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((root / "src").glob("corpus_*.py"))},
              "no_reader_proof": {"declared_by_root": "No measured model readers or target selection before amendment; pilot author/support/consistency model audits motivated the amendment",
                                  "checkpoint_utc": datetime.now(timezone.utc).isoformat(),
                                  "experiments_file_inventory": sorted(str(p.relative_to(root / "experiments")) for p in (root / "experiments").rglob("*") if p.is_file()),
                                  "original_target_selection_files": len(list((original / "target_selection").glob("*.json"))),
                                  "v9_1_target_selection_files": len(list((new / "target_selection").glob("*.json"))),
                                  "cpu_relation_diagnostic_note": "A separate structural CPU relation OOF diagnostic may exist; it is not a measured GPT profile reader and is not an input to this generator.",
                                  "builder_inputs": ["original private structure", "original private seed", "fixed V9.1 config"],
                                  "builder_has_no_prediction_or_score_argument": True,
                                  "limit": "Local artifact inventory plus root execution attestation is bounded evidence, not proof about unlogged external activity."}}
    write_json(root / "design/v9_1/CORPUS_AMENDMENT.json", public)
    write_json(root / "reports/v9_1/CORPUS_AMENDMENT_BUILD.json", public)
    return public


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--worlds", nargs="+")
    args = parser.parse_args()
    report = build(args.root.resolve(), args.worlds)
    print({"version": VERSION, "worlds_processed": len(report["current_processed_worlds"]),
           "mechanism_opportunities": {m["world_id"]: m["mechanism_counts"] for m in report["writer_packet_manifests"]},
           "language_created": 0, "readers_run": 0})


if __name__ == "__main__":
    main()
