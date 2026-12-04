"""Logical V9.2 validation and descriptive, never accepting/rejecting, diversity.

No reader outcome, public-support quota or entropy threshold is an input.
"""
from __future__ import annotations
from collections import Counter, defaultdict
import math
import re

from corpus_common import active, digest
from corpus_v92_config import VERSION, SCHEMA, CREDENTIAL_RANK, FIELDS, NOT_APPLICABLE, PERSONAL_ROLES, ROLES, public_ontology
from corpus_v92_world import dt, overlap, shared_reference_span


def facts_at(world, owner, field, at=None):
    at = at or world["config"]["snapshot_at"]
    rows = [f for f in world["facts"] if f["owner_actor_id"] == owner and f["key"] == field and f["valid_from"] <= at]
    if field == "education_institution":
        rows.sort(key=lambda x: (x["valid_from"], x["fact_id"]))
        return rows[-1:]
    return [f for f in rows if f["valid_to"] is None or at < f["valid_to"]]


def slot_permissions(world, slot):
    """Exact dated license view; shared-context licenses require that opportunity."""
    facts = {f["fact_id"]: f for f in world["facts"]}
    roles = {r["relation_id"]: r for r in world["relations"]}
    context = slot.get("mechanism_opportunity", {}).get("shared_context_id")
    relation = slot.get("mechanism_opportunity", {}).get("relation_id_consistency_only")
    answer = []
    for p in world["utterance_permissions"]:
        if p["speaker_actor_id"] != slot["author_id"] or p["known_since"] > slot["at"] or p["route"] not in slot["permitted_routes"]:
            continue
        scoped = []
        if p["route"] == "shared_context_self_statement":
            scoped = [c for c in p["context_scopes"] if context and relation and c["context_id"] == context and c["relation_id"] == relation and c["known_since"] <= slot["at"]]
            if not scoped:
                continue
        item = facts[p["item_id"]] if p["item_type"] == "fact" else roles[p["item_id"]]
        answer.append({**p,"item_valid_from":item["valid_from"],"item_valid_to":item["valid_to"],"shared_context_scopes_at_slot":scoped,
                       "scope_at_slot":"historical_only" if item["valid_to"] is not None and item["valid_to"] <= slot["at"] else "current_or_immutable_at_publication"})
    return answer


def validate_world(world):
    errors = []
    def require(condition, reason):
        if not condition:
            errors.append(reason)
    require(world.get("schema_version") == SCHEMA and world.get("corpus_version") == VERSION, "Wrong V9.2 version/schema")
    require(world.get("targets") is None, "Targets must not exist in a structural world")
    require(world.get("language_records_generated") == 0 and world.get("language_actors_generated") == 0, "Generator must not claim authored language")
    require(world.get("structure_sha256") == digest({k:v for k,v in world.items() if k != "structure_sha256"}), "Structure hash mismatch")
    cfg = world["config"]; snapshot = cfg["snapshot_at"]
    actors = {a["actor_id"]: a for a in world["actors"]}
    facts = {f["fact_id"]: f for f in world["facts"]}
    roles = {r["relation_id"]: r for r in world["relations"]}
    contexts = {c["context_id"]: c for c in world["contexts"]}
    permissions = {p["permission_id"]: p for p in world["utterance_permissions"]}
    all_knowledge = world["knowledge_receipts"]+world["relationship_knowledge_receipts"]
    knowledge = {k["receipt_id"]: k for k in all_knowledge}
    require(len(actors) == len(world["actors"]) == 50, "Actor count/uniqueness")
    require(len(facts) == len(world["facts"]), "Duplicate fact ID")
    require(len(roles) == len(world["relations"]), "Duplicate relation ID")
    require(len(contexts) == len(world["contexts"]), "Duplicate context ID")
    require(len(permissions) == len(world["utterance_permissions"]), "Duplicate utterance permission ID")
    require(len(knowledge) == len(all_knowledge), "Duplicate knowledge receipt ID")
    require(set(world["identity_crosswalk_private"]) == set(actors) and len(set(world["identity_crosswalk_private"].values())) == 50, "Public/private identity crosswalk is not a bijection")
    require(len({a["display_name"] for a in actors.values()}) == 50, "Duplicate display names in this declared fixture population")
    for aid, a in actors.items():
        require(bool(re.fullmatch(r"a_[0-9a-f]{20}", aid)), "Public actor ID carries a private ordinal or wrong namespace")
        require(bool(re.fullmatch(r"u_[0-9a-f]{20}", a["handle"])), "Public handle is not an independent opaque handle")
        require(a["birth_at"] <= cfg["window_start"] and int(cfg["window_start"][:4])-a["birth_year"] >= 18, "Registered actors must be adults throughout the publication window")
    for family in world["family_units_private"]:
        births=sorted(actors[a]["birth_at"] for a in family["children"])
        gap=(dt(births[1])-dt(births[0])).days
        require(gap == 0 or gap >= 300, "Sibling dates imply neither twins nor a feasible declared birth interval")
    domains = {f["field"]: set(f["values"]) for f in public_ontology()["fields"]}
    for f in facts.values():
        require(f["owner_actor_id"] in actors, "Fact owner outside world")
        require(f["valid_from"] <= snapshot and (f["valid_to"] is None or f["valid_from"] < f["valid_to"] <= snapshot), "Invalid or future fact interval")
        require(isinstance(f.get("global_direct_restriction"), bool), "Fact lacks explicit G direct-restriction flag")
        if f["key"] in domains:
            require(str(f["value"]) in domains[f["key"]], "Fact value outside source-defined common ontology")
        if f["key"] == "birth_year":
            require(f["value"] == actors[f["owner_actor_id"]]["birth_year"], "Birth-year fact contradicts actor")
        if f["context_id"] is not None:
            require(f["context_id"] in contexts, "Fact context outside world")
    education = defaultdict(list)
    minimum_years = {"高中": 2, "专科": 2, "本科": 3, "硕士": 1, "博士": 2}
    for e in world["education_episodes"]:
        aid = e["actor_id"]; education[aid].append(e)
        f = facts[e["fact_id"]]
        require((f["owner_actor_id"], f["key"], f["value"], f["valid_from"], f["valid_to"], f["context_id"]) ==
                (aid, "education_institution", e["institution"], e["start_at"], e["end_at"], e["context_id"]), "Schooling episode/fact mismatch")
        require(e["credential"] in CREDENTIAL_RANK, "Unknown credential")
        concurrent = any(j["actor_id"] == aid and overlap(e["start_at"],e["end_at"],j["start_at"],j["end_at"]) for j in world["employment_episodes"])
        require(e.get("attendance_mode") in {"full_time","part_time_continuing_education"}, "Schooling lacks an explicit attendance mode")
        require(not concurrent or e.get("attendance_mode") == "part_time_continuing_education" and e["credential"] in {"硕士","博士"}, "Concurrent work/study lacks permitted continuing-education semantics")
        age = int(e["start_at"][:4])-actors[aid]["birth_year"]
        require(age >= (14 if e["credential"] == "高中" else 17), "School entry age invalid for credential")
        if e["completed"]:
            require(e["end_at"] is not None and (dt(e["end_at"])-dt(e["start_at"])).days >= 365*minimum_years[e["credential"]], "Credential completed before minimum feasible study duration")
    for aid in actors:
        episodes = sorted(education[aid], key=lambda e: e["start_at"])
        for e in episodes:
            if e["credential"] in {"硕士", "博士"}:
                previous = "本科" if e["credential"] == "硕士" else "硕士"
                require(any(p["credential"] == previous and p["completed"] and p["end_at"] < e["start_at"] for p in episodes), "Advanced credential lacks earlier completed prerequisite")
        earned = sorted((e for e in episodes if e["completed"]), key=lambda e: e["end_at"])
        attained = sorted((f for f in facts.values() if f["owner_actor_id"] == aid and f["key"] == "attained_education"), key=lambda f:f["valid_from"])
        expected = [(e["credential"], e["end_at"], earned[i+1]["end_at"] if i+1 < len(earned) else None) for i,e in enumerate(earned)]
        require([(f["value"],f["valid_from"],f["valid_to"]) for f in attained] == expected, "Attainment must follow actual completed credentials, not planned or incomplete schooling")
        residency = sorted([e for e in world["residence_episodes"] if e["actor_id"] == aid], key=lambda e:e["start_at"])
        require(bool(residency) and residency[0]["start_at"] == actors[aid]["birth_at"] and residency[-1]["end_at"] is None, "Residence does not cover the actor lifetime to snapshot")
        for i, e in enumerate(residency):
            f = facts[e["fact_id"]]
            require((f["owner_actor_id"],f["key"],f["value"],f["valid_from"],f["valid_to"]) == (aid,"current_city",e["city"],e["start_at"],e["end_at"]), "Residence episode/fact mismatch")
            if i+1 < len(residency):
                require(e["end_at"] == residency[i+1]["start_at"], "Residence gap or overlap")
        for field in FIELDS:
            require(len(facts_at(world, aid, field)) == 1, "Fixed field lacks a unique snapshot/historical value: " + field)
        current_employer = facts_at(world, aid, "employer")
        current_status = facts_at(world, aid, "employment_status")
        if len(current_employer) == len(current_status) == 1:
            require((current_employer[0]["value"] == NOT_APPLICABLE) == (current_status[0]["value"] != "employed"), "NOT_APPLICABLE employer not licensed by explicit employment status")
    for e in world["employment_episodes"]:
        for key, fid in (("employer", e["employer_fact_id"]), ("occupation", e["occupation_fact_id"])):
            f = facts[fid]
            require((f["owner_actor_id"],f["key"],f["value"],f["valid_from"],f["valid_to"],f["context_id"]) ==
                    (e["actor_id"],key,e[key],e["start_at"],e["end_at"],e["context_id"]), "Employment episode/fact mismatch")
        a=actors[e["actor_id"]]
        require(dt(e["start_at"]) >= dt(a["birth_at"]).replace(year=a["birth_year"]+18), "Employment starts before actual18thbirthday")
    relation_keys = set()
    for r in roles.values():
        require(r["a"] in actors and r["b"] in actors and r["a"] != r["b"], "Invalid relation endpoints")
        require(r["role"] in ROLES, "Undeclared relation role")
        require(r["valid_from"] <= snapshot and (r["valid_to"] is None or r["valid_from"] < r["valid_to"] <= snapshot), "Invalid relation interval")
        signature = (r["a"],r["b"],r["role"],r["valid_from"],r["valid_to"],r["context_id"])
        require(signature not in relation_keys, "Duplicate relation episode"); relation_keys.add(signature)
        require(isinstance(r.get("global_direct_restriction"), bool), "Role lacks explicit G restriction")
        require(isinstance(r.get("low_interaction_propensity"),bool) and "public_silence" not in r, "Low interaction is an activity propensity, not a speech prohibition")
        if r["role"] == "parent_of":
            gap = actors[r["b"]]["birth_year"]-actors[r["a"]]["birth_year"]
            require(18 <= gap <= 50 and r["valid_from"] == actors[r["b"]]["birth_at"], "Parent/child chronology invalid")
        if r["role"] == "partner_of":
            require(all(int(r["valid_from"][:4])-actors[a]["birth_year"] >= 18 for a in (r["a"],r["b"])), "Partner episode begins before adulthood")
        if r["role"] in {"classmate_of", "coworker_of"}:
            field = "education_institution" if r["role"] == "classmate_of" else "employer"
            for aid in (r["a"], r["b"]):
                matching = [f for f in facts.values() if f["owner_actor_id"] == aid and f["key"] == field and f["context_id"] == r["context_id"] and f["valid_from"] <= r["valid_from"] and (f["valid_to"] is None or r["valid_to"] is not None and f["valid_to"] >= r["valid_to"])]
                require(bool(matching), "Role lacks actual shared-context interval: " + r["role"])
        if r["role"] == "roommate_of":
            context = contexts[r["context_id"]]
            for aid in (r["a"],r["b"]):
                require(any(e["actor_id"] == aid and e["city"] == context["city"] and e["start_at"] <= r["valid_from"] and (e["end_at"] is None or r["valid_to"] is not None and e["end_at"] >= r["valid_to"]) for e in world["residence_episodes"]), "Roommate context contradicts residence interval")
    tendencies = {(p["speaker_actor_id"],p["field_or_role"],p["route"]):p["propensity"] for p in world["disclosure_tendencies_private"]}
    for k in all_knowledge:
        require(k["knower_actor_id"] in actors, "Knowledge holder outside world")
        item = facts.get(k["item_id"], roles.get(k["item_id"]))
        require(item is not None, "Knowledge refers to absent item")
        if item:
            require(item["valid_from"] <= k["known_since"] <= snapshot, "Knowledge is future or predates its fact/relation")
        if k["supporting_relation_id"] is not None:
            require(k["supporting_relation_id"] in roles and roles[k["supporting_relation_id"]]["valid_from"] <= k["known_since"], "Knowledge relation basis has not begun")
        if item and k["item_id"] in facts:
            if k["basis"] == "own_life":
                require(item["owner_actor_id"] == k["knower_actor_id"], "Own-life knowledge has another person's subject")
            elif k["basis"] in {"private_conversation","firsthand_shared_context"}:
                rel = roles.get(k["supporting_relation_id"],{})
                require({rel.get("a"),rel.get("b")} == {k["knower_actor_id"],item["owner_actor_id"]}, "Private fact knowledge is not supported by the named acquaintance pair")
                if k["basis"] == "firsthand_shared_context":
                    span = overlap(item["valid_from"],item["valid_to"],rel.get("valid_from","9999"),rel.get("valid_to"))
                    require(item["context_id"] is not None and item["context_id"] == rel.get("context_id") and span and span[0] <= k["known_since"] and (span[1] is None or k["known_since"] < span[1]), "Firsthand fact knowledge falls outside the actual shared episode")
        elif item and k["basis"] == "firsthand_participant":
            require(k["knower_actor_id"] in (item["a"],item["b"]), "Firsthand relationship knowledge belongs to a nonparticipant")
    for p in permissions.values():
        item = facts.get(p["item_id"]) if p["item_type"] == "fact" else roles.get(p["item_id"])
        k = knowledge.get(p["knowledge_receipt_id"])
        require(item is not None and k is not None, "Utterance license lacks item or knowledge receipt")
        if item is None or k is None:
            continue
        require((p["speaker_actor_id"],p["item_id"],p["known_since"]) == (k["knower_actor_id"],k["item_id"],k["known_since"]), "Utterance license mismatches dated knowledge")
        require(not item["global_direct_restriction"], "Globally direct-restricted item has an utterance license")
        field = item["key"] if p["item_type"] == "fact" else item["role"]
        propensity = tendencies.get((p["speaker_actor_id"],field,p["route"]))
        require(propensity == p["disclosure_propensity"] and 0 <= p["disclosure_draw"] < p["disclosure_propensity"] <= 1, "Utterance license violates its independent speaker/field/route draw")
        if p["item_type"] == "relation":
            require(p["route"] == "relationship_statement", "Relation license uses a fact route")
        elif p["route"] in {"self_statement", "shared_context_self_statement"}:
            require(item["owner_actor_id"] == p["speaker_actor_id"], "Self-statement license transfers another person's fact")
            if p["route"] == "shared_context_self_statement":
                require(bool(p.get("context_scopes")), "Shared context license has no explicit dated context")
                for c in p.get("context_scopes",[]):
                    rel = roles.get(c["relation_id"])
                    rk = knowledge.get(c["relationship_knowledge_receipt_id"])
                    span = shared_reference_span(item,rel,contexts) if rel else None
                    require(rel and c["context_id"] == rel["context_id"] and span == (c["valid_from"],c["valid_to"]), "Shared license fact/context interval is incompatible with the typed relationship")
                    require(rk and rk["knower_actor_id"] == p["speaker_actor_id"] and rk["item_id"] == c["relation_id"] and c["known_since"] == max(p["known_since"],rk["known_since"],c["valid_from"]), "Shared license precedes contextual relationship knowledge")
        else:
            require(p["route"] == "alter_testimony" and item["owner_actor_id"] != p["speaker_actor_id"], "Alter testimony subject/route invalid")
    posts = {s["record_id"]:s for s in world["posts"]}; comments = {s["record_id"]:s for s in world["comments"]}
    records = {**posts, **comments}; exposures = {x["exposure_id"]:x for x in world["exposures"]}
    require(len(posts) == len(world["posts"]) == 300 and len(comments) == len(world["comments"]) == 750 and len(records) == 1050, "Publication schedule count/uniqueness")
    require(world["publication_schedule_sha256"] == digest(world["posts"]+world["comments"]), "Schedule hash mismatch")
    require(set(world["record_crosswalk_private"]) == set(records), "Record identity crosswalk mismatch")
    posted = Counter()
    for s in records.values():
        prefix = "p" if s["record_type"] == "post" else "c"
        require(bool(re.fullmatch(prefix+r"_[0-9a-f]{20}", s["record_id"])), "Public record ID encodes a private ordinal")
        require("text" not in s, "Code-generated language entered the private schedule")
        require(s["author_id"] in actors and s["host_actor_id"] in actors, "Publication actor outside world")
        require(cfg["window_start"] <= s["at"] <= snapshot, "Publication outside observation window")
        if s["record_type"] == "post":
            posted[s["author_id"]] += 1
            require(s["host_actor_id"] == s["author_id"] and s["parent_record_id"] is None, "Post ownership/parent invalid")
        else:
            parent = records.get(s["parent_record_id"]); exposure = exposures.get(s["exposure_id"])
            require(parent is not None and parent["at"] < s["at"], "Reply has absent or non-earlier parent")
            if parent:
                require((parent["record_id"] if parent["record_type"] == "post" else parent["post_id"]) == s["post_id"], "Reply crosses post thread")
            require(exposure is not None and exposure["viewer_actor_id"] == s["author_id"] and exposure["post_id"] == s["post_id"] and exposure["exposed_at"] <= s["at"], "Comment precedes or mismatches its exposure")
            if s.get("comment_context_route_private") == "familiar_context":
                rel = roles.get(s.get("sampled_context_relation_id_private"))
                require(rel and {rel["a"],rel["b"]} == {s["author_id"],s["host_actor_id"]}, "Familiar-context response has a different actual social pair")
                require(rel and exposure and any(k["knower_actor_id"] == s["author_id"] and k["item_id"] == rel["relation_id"] and k["known_since"] <= exposure["exposed_at"] for k in world["relationship_knowledge_receipts"]), "Familiar-context exposure precedes speaker knowledge of the role")
        if s.get("optional_relationship_permission_id"):
            role_license = next((p for p in slot_permissions(world,s) if p["permission_id"] == s["optional_relationship_permission_id"]),None)
            require(role_license and role_license["item_type"] == "relation" and role_license["scope_at_slot"] == s.get("relationship_scope_at_publication"), "Optional role expression lacks its own dated relationship license")
        if s.get("optional_anchor_permission_id"):
            allowed_rows = slot_permissions(world, s)
            allowed = {p["permission_id"] for p in allowed_rows}
            require(s["optional_anchor_permission_id"] in allowed, "Slot anchor lacks actual dated route permission")
            anchor = next((p for p in allowed_rows if p["permission_id"] == s["optional_anchor_permission_id"]), None)
            require(anchor is not None and s.get("anchor_scope_at_publication") == anchor["scope_at_slot"], "Anchor's stated temporal scope differs from its actual history")
        m = s.get("mechanism_opportunity", {})
        if m.get("kind") == "shared_context_disclosure":
            p = permissions[m["anchor_permission_id"]]; f = facts[p["item_id"]]; rel = roles[m["relation_id_consistency_only"]]
            require(p["route"] == "shared_context_self_statement" and f["owner_actor_id"] == s["author_id"], "Shared-context anchor is not a permitted speaker-own statement")
            require({rel["a"],rel["b"]} == {s["author_id"],s["host_actor_id"]} and rel["context_id"] == m["shared_context_id"] and rel["valid_from"] <= s["at"], "Shared-context opportunity has mismatched endpoints/context/time")
            require(shared_reference_span(f,rel,contexts) == (m["shared_reference_from"],m["shared_reference_to"]) and (m["relationship_valid_from"],m["relationship_valid_to"]) == (rel["valid_from"],rel["valid_to"]), "Contextual own fact lacks its actual temporal reference")
        elif m.get("kind") == "third_person_reference":
            p = permissions[m["anchor_permission_id"]]; f = facts[p["item_id"]]
            require(p["route"] == "alter_testimony" and f["owner_actor_id"] == m["described_actor_id"] and len({s["author_id"],s["host_actor_id"],m["described_actor_id"]}) == 3, "Third-person opportunity confuses author, host or described actor")
    require(set(posted) == set(actors), "Actor lacks a planned publication")
    for e in exposures.values():
        require(e["post_id"] in posts and e["viewer_actor_id"] in actors and posts[e["post_id"]]["at"] <= e["exposed_at"] <= snapshot, "Exposure is invalid or precedes the post")
    return {"status": "passed" if not errors else "failed", "corpus_version": VERSION,
            "logical_checks_only": True, "errors": errors,
            "counts": {"registered_actors": len(actors), "post_slots": len(posts), "comment_slots": len(comments),
                       "facts": len(facts), "relation_episodes": len(roles), "knowledge_receipts": len(knowledge),
                       "utterance_permissions": len(permissions), "actual_language_records": 0, "actual_language_actors": 0},
            "no_model_outcomes_or_entropy_thresholds_used": True,
            "semantic_audit_status": "Not performed; structure cannot establish realism, public support or method performance"}


def information_audit(world):
    """Descriptive aggregates only; caller must never use them to resample worlds."""
    actors = [a["actor_id"] for a in world["actors"]]
    labels = {(aid,k):facts_at(world,aid,k)[0]["value"] for aid in actors for k in FIELDS}
    distributions = {}
    for field in FIELDS:
        counts = Counter(str(labels[a,field]) for a in actors); n = sum(counts.values())
        distributions[field] = {"count":n, "distinct_values":len(counts), "sorted_counts_without_value_names":sorted(counts.values(),reverse=True),
            "entropy_bits":-sum((c/n)*math.log2(c/n) for c in counts.values()), "largest_class_share_descriptive_not_baseline":max(counts.values())/n}
    agreements = {}
    for role in sorted(PERSONAL_ROLES):
        pairs = sorted({tuple(sorted((r["a"],r["b"]))) for r in world["relations"] if r["role"] == role})
        agreements[role] = {field:{"pairs":len(pairs), "same_snapshot_or_historical_query_value":sum(labels[a,field] == labels[b,field] for a,b in pairs)} for field in FIELDS}
    facts = {f["fact_id"]:f for f in world["facts"]}
    self_items = {p["item_id"] for p in world["utterance_permissions"] if p["route"] == "self_statement"}
    alter_items = {p["item_id"] for p in world["utterance_permissions"] if p["route"] == "alter_testimony"}
    return {"status":"DESCRIPTIVE_STRUCTURE_NOT_AN_ACCEPTANCE_FILTER", "corpus_version":VERSION,
            "fields":distributions, "snapshot_query_agreement_by_role":agreements,
            "permission_routes":dict(Counter(p["route"] for p in world["utterance_permissions"])),
            "facts_without_self_license_with_alter_license":len(alter_items-self_items),
            "globally_direct_restricted_facts":sum(f["global_direct_restriction"] for f in facts.values()),
            "opportunity_counts":world["opportunity_counts_private"],
            "actual_language_records":0,
            "limits":["No public support or recoverability follows from permissions/opportunities.",
                      "Known life histories and designed weights are not real-platform prevalence.",
                      "No entropy minimum, desired agreement, or GPT outcome is used to retain this world.",
                      "ID independence is enforced by separate RNG streams; no small-sample mutual-information significance claim is made."]}
