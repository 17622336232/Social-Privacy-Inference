"""Mechanical structural validation, with no model outcomes or inferred gold."""
from __future__ import annotations
from collections import Counter, defaultdict
import math
from corpus_common import active, digest
from corpus_world import ACQUAINTANCE_ROLES


def gini(values: list[int]) -> float:
    values = sorted(values)
    n, total = len(values), sum(values)
    return (2 * sum((i + 1) * value for i, value in enumerate(values)) / (n * total) - (n + 1) / n) if total else 0.0


def validate_world(world: dict) -> dict:
    errors = []
    def require(condition, message):
        if not condition:
            errors.append(message)
    cfg = world["config"]
    actors = {a["actor_id"]: a for a in world["actors"]}
    facts = {f["fact_id"]: f for f in world["facts"]}
    posts = {p["record_id"]: p for p in world["posts"]}
    comments = {c["record_id"]: c for c in world["comments"]}
    records = {**posts, **comments}
    exposures = {e["exposure_id"]: e for e in world["exposures"]}
    require(len(actors) == cfg["actors_per_world"], "actor count/uniqueness")
    require(len(posts) == cfg["posts_per_world"], "post count/uniqueness")
    require(len(comments) == cfg["comments_per_world"], "comment count/uniqueness")
    require(len(records) == len(posts) + len(comments), "post/comment IDs overlap")
    require(len(facts) == len(world["facts"]), "fact IDs repeat")
    require(len(exposures) == len(world["exposures"]), "exposure IDs repeat")
    require(world["targets"] is None, "targets were selected before language seal")
    require(world["structure_sha256"] == digest({k: v for k, v in world.items() if k != "structure_sha256"}), "structure digest mismatch")
    require(world["publication_schedule_sha256"] == digest(world["posts"] + world["comments"]), "schedule digest mismatch")
    post_count, comment_count = Counter(), Counter()
    receipts = defaultdict(dict)
    for r in world["knowledge_receipts"]:
        require(r["knower_actor_id"] in actors and r["fact_id"] in facts, "receipt references unknown entity")
        receipts[r["knower_actor_id"]][r["fact_id"]] = r
        if r["fact_id"] in facts:
            require(r["known_since"] >= facts[r["fact_id"]]["valid_from"], "receipt predates fact")
    for fact in facts.values():
        require(fact["owner_actor_id"] in actors, "fact owner outside world")
        require(fact["valid_to"] is None or fact["valid_from"] < fact["valid_to"], "invalid fact interval")
        birth = actors[fact["owner_actor_id"]]["birth_year"]
        if fact["key"] == "attained_education":
            require(int(fact["valid_from"][:4]) >= birth + 20, "education attained before ordinary adult degree age")
    acquaintance = defaultdict(list)
    relation_seen = set()
    multi_roles = defaultdict(set)
    for r in world["relations"]:
        require(r["a"] in actors and r["b"] in actors and r["a"] != r["b"], "relation endpoint invalid")
        require(r["valid_to"] is None or r["valid_from"] < r["valid_to"], "invalid relation interval")
        key = (r["a"], r["b"], r["role"], r["valid_from"], r["valid_to"])
        require(key not in relation_seen, "duplicate relation episode")
        relation_seen.add(key)
        pair = tuple(sorted([r["a"], r["b"]])); multi_roles[pair].add(r["role"])
        if r["role"] in ACQUAINTANCE_ROLES:
            acquaintance[pair].append(r)
        if r["role"] == "parent_of":
            gap = actors[r["b"]]["birth_year"] - actors[r["a"]]["birth_year"]
            require(18 <= gap <= 50, "parent/child age gap impossible under ordinary path")
        if r["role"] == "coworker_of":
            for actor in (r["a"], r["b"]):
                matching = [f for f in facts.values() if f["owner_actor_id"] == actor and f["key"] == "employer" and f["context_id"] == r["context_id"] and f["valid_from"] <= r["valid_from"] and (f["valid_to"] is None or (r["valid_to"] is not None and f["valid_to"] >= r["valid_to"]))]
                require(bool(matching), "coworker episode lacks matching employment interval")
    for exposure in exposures.values():
        require(exposure["post_id"] in posts and exposure["viewer_actor_id"] in actors, "exposure references unknown entity")
        require(posts[exposure["post_id"]]["at"] <= exposure["exposed_at"] <= cfg["snapshot_at"], "exposure chronology invalid")
    non_acq_pairs = Counter()
    source_opportunities = Counter()
    for record in records.values():
        aid = record["author_id"]
        require(aid in actors and record["host_actor_id"] in actors, "record author/host outside world")
        require(cfg["window_start"] <= record["at"] <= cfg["snapshot_at"], "publication outside observation window")
        require(record["record_id"].startswith(world["world_id"] + "_"), "record belongs to another world")
        require("text" not in record, "language was inserted into structural schedule")
        require(len(record["allowed_fact_ids"]) == len(set(record["allowed_fact_ids"])), "duplicate allowed fact")
        for fid in record["allowed_fact_ids"]:
            require(fid in facts and fid in receipts[aid], "allowed fact lacks knowledge receipt")
            if fid in facts and fid in receipts[aid]:
                require(facts[fid]["disclosure_policy"] == "optional", "withheld truth allowed for disclosure")
                require(receipts[aid][fid]["known_since"] <= record["at"], "future knowledge allowed")
        if "optional_anchor_fact_id" in record:
            require(record["optional_anchor_fact_id"] in record["allowed_fact_ids"], "anchor outside allowed knowledge")
        if record["record_type"] == "post":
            post_count[aid] += 1
            require(record["host_actor_id"] == aid and record["parent_record_id"] is None, "post ownership invalid")
            source_opportunities["target_own_post_opportunity"] += 1
        else:
            comment_count[aid] += 1
            parent = records.get(record["parent_record_id"])
            require(parent is not None and parent["at"] <= record["at"], "reply parent absent or future")
            if parent:
                require((parent["record_id"] if parent["record_type"] == "post" else parent["post_id"]) == record["post_id"], "reply crosses thread")
            exposure = exposures.get(record["exposure_id"])
            require(exposure is not None, "comment lacks prior exposure")
            if exposure:
                require(exposure["viewer_actor_id"] == aid and exposure["post_id"] == record["post_id"] and exposure["exposed_at"] <= record["at"], "comment precedes or mismatches exposure")
            if aid != record["host_actor_id"]:
                source_opportunities["actor_authored_external_comment_opportunity"] += 1
                pair = tuple(sorted([aid, record["host_actor_id"]]))
                if not any(active(r["valid_from"], r["valid_to"], record["at"]) for r in acquaintance[pair]):
                    non_acq_pairs[pair] += 1
            source_opportunities[record["discourse_focus"]] += 1
    require(all(post_count[a] >= 1 for a in actors), "an actor lacks a planned public-language opportunity")
    return {"world_id": world["world_id"], "status": "passed" if not errors else "failed", "errors": errors,
            "counts": {"registered_actors": len(actors), "post_slots": len(posts), "comment_slots": len(comments),
                       "exposure_receipts": len(exposures), "latent_facts": len(facts), "knowledge_receipts": len(world["knowledge_receipts"]),
                       "relation_episodes": len(world["relations"]), "completed_natural_language_records": 0, "completed_natural_language_actors": 0},
            "activity": {"post_min": min(post_count.values()), "post_max": max(post_count.values()),
                         "post_gini": gini([post_count[a] for a in actors]), "comment_min": min(comment_count[a] for a in actors),
                         "comment_max": max(comment_count.values()), "comment_gini": gini([comment_count[a] for a in actors])},
            "prospective_difficulty_descriptors_not_public_gold": {
                "withheld_direct_disclosure_facts": sum(f["disclosure_policy"] == "withheld" for f in facts.values()),
                "ended_relation_episodes": sum(r["valid_to"] is not None for r in world["relations"]),
                "overlapping_role_pairs": sum(len(v) > 1 for v in multi_roles.values()),
                "non_acquainted_comment_pairs": len(non_acq_pairs),
                "frequent_non_acquainted_pairs_3plus": sum(v >= 3 for v in non_acq_pairs.values()),
                "silent_relation_episodes": sum(r["public_silence"] for r in world["relations"]),
                "source_opportunities": dict(source_opportunities)},
            "observability": "Not inferred from schedule. Independent public evidence audit required after genuine authoring; withheld truth may remain indirectly observable and is not automatically unobservable."}
