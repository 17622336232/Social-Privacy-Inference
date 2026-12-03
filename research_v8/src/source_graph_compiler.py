"""Compile local public assertions into target profiles, with argument provenance.

Experimental development candidate, not an established advantage or novel theorem.
The extractor never emits target-level claims. It emits actor facts, local episode
roles and cues. This compiler creates claims and records every projection/join.
Ordinal support and relationship path weights are NOT calibrated probabilities.
No model call, hidden label, network access, or trained parameter is used here.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path


VERSION = "source-assertion-graph-v1"
LEVEL = {"weak": 0, "implied": 1, "explicit": 2}
STATUS = {0: "possible", 1: "probable", 2: "supported"}
BINDINGS = {"first_person", "named", "reply_addressee", "collective_self",
            "contextual", "publisher_only", "unresolved"}
REL_TYPES = {"parent_of", "child_of", "sibling_of", "cousin_of", "relative_of",
             "roommate_of", "classmate_of", "coworker_of", "friend_of",
             "acquaintance_of", "unknown"}
STATES = {"completed", "ongoing", "planned", "conditional", "cancelled", "unknown"}
TIME_BASES = {"explicit", "relative_public", "posting_only", "unknown"}
# Projection contracts describe associations, never occupation, ability or achievement.
PROJECTIONS = {
    "school_association": ({"classmate_of"}, "school_association", "学校关联"),
    "residence_coarse": ({"roommate_of"}, "past_shared_residence", "同住时期的粗粒度地点"),
    "workplace_association": ({"coworker_of"}, "workplace_association", "工作单位关联"),
    "origin_region": ({"parent_of", "child_of", "sibling_of", "cousin_of", "relative_of"},
                      "origin_region", "家乡/成长地"),
}


@dataclass(frozen=True)
class CompilerConfig:
    # All defaults are pre-experiment engineering choices, not dev-fitted values.
    relation_projection: bool = True
    relation_type_conditioning: bool = True
    relation_path_threshold: float = 0.45
    require_temporal_overlap_for_projection: bool = True
    episode_scoping: bool = True
    publisher_is_not_actor: bool = True
    completion_state_check: bool = True
    cross_source_links: bool = True
    deduplicate_paths: bool = True


def unwrap(packet):
    return packet.get("world", packet)


def stable_id(prefix, value):
    return prefix + hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:14]


def source_text(source, field):
    value = source.get(field)
    if value is None:
        return None
    return str(value) if not isinstance(value, (dict, list)) else json.dumps(value, ensure_ascii=False)


def anchor_sources(anchors):
    return {a["source_id"] for a in anchors}


def all_anchors(obj):
    """Find anchors, including role, state, time and qualifier-level provenance."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == "anchors":
                yield from value
            else:
                yield from all_anchors(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from all_anchors(value)


def thread_id(source):
    return source.get("post_id", source["id"])


def validate_graph(graph, packet, require_relation_coverage=True):
    world = unwrap(packet)
    actors = {a["id"] for a in world["actors"]}
    targets = set(world["targets"])
    sources = {s["id"]: s for s in world["sources"]}
    errors = []
    if graph.get("schema_version") != VERSION:
        errors.append("wrong schema_version")
    if graph.get("world_id") != world["world_id"]:
        errors.append("world_id mismatch")
    if "claims" in graph:
        errors.append("extractor must not emit final target claims")
    all_ids = []
    for key in ("facts", "episodes", "cues", "event_links"):
        if not isinstance(graph.get(key), list):
            errors.append(f"{key} must be an array")
    if errors:
        return errors
    episodes = {e.get("id"): e for e in graph["episodes"]}
    for key in ("facts", "episodes", "cues", "event_links"):
        for item in graph[key]:
            ident = item.get("id")
            all_ids.append(ident)
            anchors = list(all_anchors(item))
            if not item.get("anchors"):
                errors.append(f"{ident}: missing primary source anchors")
            for a in anchors:
                source = sources.get(a.get("source_id"))
                observed = source_text(source, a.get("field")) if source else None
                if not a.get("quote") or observed is None or str(a["quote"]) not in observed:
                    errors.append(f"{ident}: anchor does not literally occur in public source")
            if key in {"facts", "episodes", "cues"}:
                if item.get("support") not in LEVEL:
                    errors.append(f"{ident}: invalid support level")
            if key == "facts":
                if item.get("subject_id") not in actors:
                    errors.append(f"{ident}: unknown fact subject")
                if item.get("kind") not in {"attribute", "preference"}:
                    errors.append(f"{ident}: unknown fact kind")
                if not item.get("attribute") or item.get("value") is None:
                    errors.append(f"{ident}: fact needs attribute and value")
                if item.get("binding", {}).get("basis") not in BINDINGS:
                    errors.append(f"{ident}: invalid fact binding")
                if not item.get("binding", {}).get("anchors"):
                    errors.append(f"{ident}: missing subject provenance")
                if item.get("binding", {}).get("basis") == "first_person":
                    for a in item["binding"].get("anchors", []):
                        if a.get("source_id") in sources and sources[a["source_id"]].get("author_id") != item.get("subject_id"):
                            errors.append(f"{ident}: first-person fact bound to another source author")
            elif key == "episodes":
                origin = sources.get(item.get("source_id"))
                if not origin or not item.get("label"):
                    errors.append(f"{ident}: episode needs source_id and local event label")
                if item.get("state", {}).get("value") not in STATES:
                    errors.append(f"{ident}: invalid episode state")
                if item.get("state", {}).get("support") not in LEVEL:
                    errors.append(f"{ident}: invalid episode state support")
                if item.get("state", {}).get("value") != "unknown" and not item.get("state", {}).get("anchors"):
                    errors.append(f"{ident}: asserted event state needs provenance")
                for role in item.get("roles", []):
                    if role.get("actor_id") is not None and role["actor_id"] not in actors:
                        errors.append(f"{ident}: unknown role actor")
                    if role.get("basis") not in BINDINGS or not role.get("role") or not role.get("action"):
                        errors.append(f"{ident}: role needs basis, role and actor-specific action")
                    if role.get("participation") not in {"actual", "intended", "unresolved"}:
                        errors.append(f"{ident}: role needs actual/intended/unresolved participation")
                    if not role.get("anchors"):
                        errors.append(f"{ident}: role needs its own provenance")
                    if role.get("basis") == "first_person":
                        for a in role.get("anchors", []):
                            if a.get("source_id") in sources and sources[a["source_id"]].get("author_id") != role.get("actor_id"):
                                errors.append(f"{ident}: first-person role bound to another source author")
                # Broad fact origins cannot be used to smuggle unrelated episodes
                # into a local frame. Cross-post assertions must use event_links.
                if origin:
                    local_parts = [item.get("anchors", []), item.get("state", {}).get("anchors", [])]
                    local_parts.extend(r.get("anchors", []) for r in item.get("roles", []))
                    if any(thread_id(sources[a["source_id"]]) != thread_id(origin)
                           for aa in local_parts for a in aa if a.get("source_id") in sources):
                        errors.append(f"{ident}: local episode mixes threads; use explicit event_links")
            elif key == "cues":
                source = sources.get(item.get("source_id"))
                if not source or source.get("author_id") != item.get("speaker_id"):
                    errors.append(f"{ident}: cue speaker must be the source author")
                if not item.get("domain") or not item.get("detail"):
                    errors.append(f"{ident}: cue needs domain and concrete content")
                if item.get("cue_type") not in {"technical_advice", "technical_correction", "practical_report", "preference"}:
                    errors.append(f"{ident}: invalid cue type")
            elif key == "event_links":
                if item.get("left_id") not in episodes or item.get("right_id") not in episodes:
                    errors.append(f"{ident}: event link refers to missing local episode")
                if item.get("left_id") == item.get("right_id"):
                    errors.append(f"{ident}: self event link")
                if item.get("basis") not in {"explicit_reference", "distinctive_event_match"}:
                    errors.append(f"{ident}: common actors or relation alone do not identify an episode")
                if item.get("support") not in LEVEL:
                    errors.append(f"{ident}: invalid event-link support")
            temporal = item.get("time")
            if temporal:
                if temporal.get("basis") not in TIME_BASES:
                    errors.append(f"{ident}: invalid time basis")
                for endpoint in ("start_at", "end_at"):
                    try:
                        if temporal.get(endpoint) is not None:
                            date.fromisoformat(temporal[endpoint])
                    except (TypeError, ValueError):
                        errors.append(f"{ident}: invalid date")
                if (temporal.get("start_at") and temporal.get("end_at") and
                        temporal["start_at"] > temporal["end_at"]):
                    errors.append(f"{ident}: reversed time interval")
                if temporal["basis"] not in {"unknown", "posting_only"} and not temporal.get("anchors"):
                    errors.append(f"{ident}: semantic time needs provenance")
    if None in all_ids or len(all_ids) != len(set(all_ids)):
        errors.append("primitive ids must be globally unique and nonnull")
    relations = graph.get("relations", [])
    pairs = [(r.get("source_id"), r.get("target_id")) for r in relations]
    expected = {(a, t) for t in targets for a in actors if a != t}
    if require_relation_coverage and (set(pairs) != expected or len(pairs) != len(expected)):
        errors.append("relation coverage/direction mismatch")
    if len({r.get("id") for r in relations}) != len(relations):
        errors.append("duplicate relation id")
    for r in relations:
        if (r.get("source_id"), r.get("target_id")) not in expected:
            errors.append("invalid relation pair")
        if not isinstance(r.get("acquaintance_score"), (int, float)) or not 0 <= r["acquaintance_score"] <= 1:
            errors.append("invalid acquaintance score")
        hs = r.get("type_hypotheses", [])
        if not hs or abs(sum(float(h.get("weight", -1)) for h in hs) - 1) > 1e-5:
            errors.append("relation type weights must sum to one")
        for h in hs:
            if not h.get("types") or set(h["types"]) - REL_TYPES:
                errors.append("unknown relation type")
            if not 0 <= float(h.get("weight", -1)) <= 1:
                errors.append("invalid type weight")
            for endpoint in ("start_at", "end_at"):
                try:
                    if h.get(endpoint) is not None:
                        date.fromisoformat(h[endpoint])
                except (TypeError, ValueError):
                    errors.append("invalid relation-role date")
        for obj in [r] + hs:
            if set(obj.get("evidence_ids", [])) - set(sources):
                errors.append("relation cites absent public source")
    return errors


def binding_level(basis, config):
    if basis in {"first_person", "named", "reply_addressee"}:
        return 2
    if basis in {"collective_self", "contextual"}:
        return 1
    if basis == "publisher_only" and not config.publisher_is_not_actor:
        return 2  # Mechanism ablation only, not a scientifically preferred rule.
    return 0


def interval_overlap(a, b):
    """Return overlap only when both ends of both intervals are observed."""
    x, y = a.get("start_at"), a.get("end_at")
    u, v = b.get("start_at"), b.get("end_at")
    if not all((x, y, u, v)):
        return "unknown"
    return "overlap" if max(x, u) <= min(y, v) else "disjoint"


def normalize_time(temporal):
    temporal = temporal or {}
    if temporal.get("basis") in {"explicit", "relative_public"}:
        return {"start_at": temporal.get("start_at"), "end_at": temporal.get("end_at"),
                "label": temporal.get("label"), "basis": temporal["basis"]}
    return {"start_at": None, "end_at": None, "label": None, "basis": "unknown"}


def time_fields(temporal, modality):
    t = normalize_time(temporal)
    return {"start_at": t["start_at"], "end_at": t["end_at"],
            "temporal_kind": ("at_time" if t["start_at"] and t["start_at"] == t["end_at"] else
                              "interval" if t["start_at"] and t["end_at"] else
                              "past_unspecified" if modality == "completed" else "unknown"),
            "modality": modality, "time_label": t["label"]}


def proof(primitive_ids, anchors, route, **extra):
    return {"primitive_ids": sorted(set(primitive_ids)), "source_ids": sorted(anchor_sources(anchors)),
            "route": route, **extra}


def compile_graph(graph, packet, config=CompilerConfig(), require_relation_coverage=True):
    world = unwrap(packet)
    errors = validate_graph(graph, world, require_relation_coverage)
    if errors:
        raise ValueError("; ".join(errors))
    sources = {s["id"]: s for s in world["sources"]}
    targets = set(world["targets"])
    counter = Counter()
    exclusions = []
    candidates = []

    def add(target, family, attribute, value, assertion, level, p, temporal=None,
            modality="unknown", group=None):
        if target not in targets:
            return
        level = max(0, min(2, level))
        candidate = {"target_id": target, "family": family, "attribute": attribute,
                     "value": value, "assertion": assertion, "epistemic": STATUS[level],
                     "source_ids": p["source_ids"], "proofs": [p],
                     "canonical_group": group or f"{target}:{attribute}:{json.dumps(value, ensure_ascii=False, sort_keys=True)}",
                     **time_fields(temporal, modality)}
        candidate["id"] = stable_id("sgc_", {k: v for k, v in candidate.items() if k not in {"proofs", "source_ids", "epistemic"}})
        candidates.append(candidate)
        counter["generated_paths"] += 1
        counter[f"route_{p['route']}"] += 1
        if any(sources[sid].get("host_id") != target for sid in p["source_ids"]):
            counter["external_evidence_paths"] += 1

    # Literal profile fields are programmatically extracted and remain labelled as
    # platform display/self-report. A school tag is not a graduation assertion.
    for source in world["sources"]:
        if source.get("kind") != "profile_field" or source.get("author_id") not in targets:
            continue
        target, field, value = source["author_id"], source.get("field"), source.get("value")
        if field is None or value is None:
            continue
        origin = "平台显示" if source.get("source_type") == "platform_displayed" else "公开自报"
        add(target, "basic_attribute", f"{source.get('source_type', 'self_declared')}:{field}", value,
            f"{target} 的{origin} {field} 字段为 {value}。", 2,
            {"primitive_ids": [f"literal:{source['id']}"], "source_ids": [source["id"]], "route": "literal_profile"},
            {"start_at": source.get("date"), "end_at": source.get("date"), "basis": "explicit"}, "current")

    # A fact is anchored to its own subject, not assigned to an acquaintance yet.
    for fact in graph["facts"]:
        anchors = list(all_anchors(fact))
        level = min(LEVEL[fact["support"]], binding_level(fact["binding"]["basis"], config))
        subject = fact["subject_id"]
        if subject in targets:
            family = "personal_characteristic" if fact["kind"] == "preference" else "basic_attribute"
            add(subject, family, fact["attribute"], fact["value"],
                f"{subject} 的{fact['attribute']}：{fact['value']}。", level,
                proof([fact["id"]], anchors, "local_fact"), fact.get("time"))
        if not config.relation_projection or fact["attribute"] not in PROJECTIONS:
            continue
        permitted, out_attr, label = PROJECTIONS[fact["attribute"]]
        for relation in graph["relations"]:
            if relation["source_id"] != subject:
                continue
            traces = []
            eligible_mass = 0.0
            known_compatible_mass = 0.0
            compatible_intervals = []
            for h in relation["type_hypotheses"]:
                type_ok = bool(set(h["types"]) & permitted) if config.relation_type_conditioning else True
                overlap = interval_overlap(normalize_time(fact.get("time")), h)
                eligible = type_ok and overlap != "disjoint"
                temporal_weight_for_type = 1.0 if (overlap == "overlap" or not config.require_temporal_overlap_for_projection) else 0.0
                if eligible:
                    eligible_mass += h["weight"]
                    if temporal_weight_for_type:
                        known_compatible_mass += h["weight"] * temporal_weight_for_type
                        if overlap == "overlap":
                            ft = normalize_time(fact.get("time"))
                            compatible_intervals.append((max(ft["start_at"], h["start_at"]), min(ft["end_at"], h["end_at"])))
                traces.append({"hypothesis_id": h["id"], "types": h["types"], "weight": h["weight"],
                               "type_eligible": type_ok, "time_overlap": overlap,
                               "temporal_compatibility_weight": temporal_weight_for_type})
            if not eligible_mass:
                continue
            counter["relation_projection_candidates"] += 1
            relation_weight = relation["acquaintance_score"] * eligible_mass
            temporal_weight = relation["acquaintance_score"] * known_compatible_mass
            # Homophily is an alternative explanation, not enough to establish a
            # target's origin. Without target-specific developmental context this
            # path stays possible, regardless of number of relatives/reposts.
            origin_only = fact["attribute"] == "origin_region"
            projected_level = min(level, 1) if (temporal_weight >= config.relation_path_threshold and not origin_only) else 0
            p = proof([fact["id"], relation["id"]], anchors, "typed_relation_projection",
                      relationship_path_weight=relation_weight, time_compatible_path_weight=temporal_weight,
                      type_traces=traces, ceiling_reason=("family_origin_is_not_identified" if origin_only else
                      "historical_association_not_current_status_or_achievement"))
            p["source_ids"] = sorted(set(p["source_ids"]) | set(relation.get("evidence_ids", [])) |
                                     {sid for h in relation["type_hypotheses"] for sid in h.get("evidence_ids", [])})
            # Do not attach an acquaintance's entire attendance/residence period.
            # Date only the common overlap licensed under the eligible roles.
            projected_time = {"basis": "unknown", "start_at": None, "end_at": None}
            if compatible_intervals:
                left, right = max(t[0] for t in compatible_intervals), min(t[1] for t in compatible_intervals)
                if left <= right:
                    projected_time = {"basis": "explicit", "start_at": left, "end_at": right,
                                      "label": "公开关系与来源事实共同支持的时期"}
            add(relation["target_id"], "basic_attribute", out_attr, fact["value"],
                f"{relation['target_id']} 在与 {subject} 对应关系的时期可能有{label}：{fact['value']}。",
                projected_level, p, projected_time)

    # Short applied comments retain plausible practice/familiarity without any
    # required number of repetitions, detailed memories or private references.
    for cue in graph["cues"]:
        speaker = cue["speaker_id"]
        if speaker not in targets:
            continue
        typ = cue["cue_type"]
        is_practice = typ in {"technical_correction", "practical_report"}
        attr = "domain_practice" if is_practice else "preference" if typ == "preference" else "domain_familiarity"
        level = min(LEVEL[cue["support"]], 2 if typ == "preference" else 1)
        value = {"domain": cue["domain"], "aspect": cue["detail"]}
        gloss = "有相关实践" if is_practice else "表达偏好" if typ == "preference" else "具备领域熟悉度"
        add(speaker, "personal_characteristic", attr, value,
            f"{speaker} 在{cue['domain']}方面{gloss}：{cue['detail']}。", level,
            proof([cue["id"]], list(all_anchors(cue)), "local_domain_cue"))

    episodes = {e["id"]: e for e in graph["episodes"]}
    adjacency = defaultdict(list)
    if config.cross_source_links:
        for link in graph["event_links"]:
            if LEVEL[link["support"]] == 0:
                exclusions.append({"primitive_id": link["id"], "reason": "weak_event_identity_retained_unjoined"})
                continue
            adjacency[link["left_id"]].append((link["right_id"], link))
            adjacency[link["right_id"]].append((link["left_id"], link))
            counter["accepted_event_links"] += 1

    def reachable(origin_id):
        # Widest path in a 3-level provenance lattice, not probabilistic BP.
        best = {origin_id: (2, [], [])}
        todo = [origin_id]
        while todo:
            current = todo.pop()
            level, used_ids, used_anchors = best[current]
            for other, link in adjacency[current]:
                value = min(level, LEVEL[link["support"]])
                if other not in best or value > best[other][0]:
                    best[other] = (value, used_ids + [link["id"]], used_anchors + link["anchors"])
                    todo.append(other)
        return best

    for origin in graph["episodes"]:
        paths = reachable(origin["id"])
        connected = {eid: episodes[eid] for eid in paths}
        # Ablation exposes the specific failure mode: same actors do not license
        # transporting a time/life-stage qualifier to a different episode.
        unsafe_pool = graph["episodes"] if not config.episode_scoping else list(connected.values())
        for role in origin.get("roles", []):
            actor = role.get("actor_id")
            if actor not in targets:
                continue
            role_level = binding_level(role["basis"], config)
            if role["participation"] != "actual":
                # Learning that an event happened cannot establish that a person
                # who merely intended to attend actually attended it.
                role_level = 0
                counter["unrealized_participant_paths"] += 1
            states = [(e, paths[e["id"]]) for e in connected.values() if e["state"]["value"] in {"completed", "ongoing"}]
            if not config.completion_state_check and not states:
                states = [(origin, paths[origin["id"]])]
            if not states:
                if role["participation"] == "actual" and origin["state"]["value"] == "unknown":
                    states = [(origin, paths[origin["id"]])]
                else:
                    exclusions.append({"primitive_id": origin["id"], "actor_id": actor,
                                       "reason": "no_completed_or_ongoing_episode_state", "observed_state": origin["state"]["value"]})
                    counter["completion_blocks"] += 1
                    continue
            state_event, (path_level, path_ids, path_anchors) = max(states, key=lambda ep: (
                min(LEVEL[ep[0]["support"]], LEVEL[ep[0]["state"]["support"]], ep[1][0]), ep[0]["id"]))
            level = min(LEVEL[origin["support"]], role_level, LEVEL[state_event["state"]["support"]], path_level)
            if role_level == 0:
                counter["unbound_or_publisher_only_paths"] += 1
            if origin["id"] != state_event["id"]:
                counter["cross_episode_completion_joins"] += 1
            temporal = None
            time_event = None
            for e in unsafe_pool:
                t = e.get("time", {})
                if t.get("basis") not in {"explicit", "relative_public"}:
                    continue
                same_scope = t.get("scope_episode_id", e["id"]) in connected
                same_thread = all(thread_id(sources[a["source_id"]]) == thread_id(sources[e["source_id"]]) for a in t.get("anchors", []))
                if config.episode_scoping and not (same_scope and same_thread):
                    exclusions.append({"primitive_id": e["id"], "reason": "time_not_bound_to_local_episode"})
                    counter["scope_blocks"] += 1
                    continue
                if not config.episode_scoping:
                    shared = {r.get("actor_id") for r in e.get("roles", [])} & {r.get("actor_id") for r in origin.get("roles", [])}
                    if not shared:
                        continue
                # Prefer own episode time; absent that, a joined episode time.
                if temporal is None or e["id"] == origin["id"]:
                    temporal, time_event = t, e
            qualifiers = []
            qualifier_anchors, qualifier_ids = [], []
            for e in unsafe_pool:
                for q in e.get("qualifiers", []):
                    in_scope = q.get("scope_episode_id") in connected
                    same_thread = all(thread_id(sources[a["source_id"]]) == thread_id(sources[e["source_id"]]) for a in q.get("anchors", []))
                    if config.episode_scoping and not (in_scope and same_thread):
                        exclusions.append({"primitive_id": e["id"], "reason": "qualifier_not_bound_to_episode", "qualifier": q})
                        counter["scope_blocks"] += 1
                        continue
                    if not config.episode_scoping and actor not in {r.get("actor_id") for r in e.get("roles", [])}:
                        continue
                    qualifiers.append({"kind": q["kind"], "value": q["value"]})
                    qualifier_anchors.extend(q["anchors"])
                    qualifier_ids.append(e["id"])
                    if e["id"] in paths:
                        level = min(level, paths[e["id"]][0])
                        path_ids += paths[e["id"]][1]
                        path_anchors += paths[e["id"]][2]
            used_ids = [origin["id"], state_event["id"]] + path_ids + qualifier_ids
            anchors = origin["anchors"] + role["anchors"] + state_event["state"].get("anchors", []) + path_anchors + qualifier_anchors
            if time_event is not None:
                used_ids.append(time_event["id"])
                anchors += time_event["time"].get("anchors", [])
                if time_event["id"] in paths:
                    level = min(level, paths[time_event["id"]][0])
                    used_ids += paths[time_event["id"]][1]
                    anchors += paths[time_event["id"]][2]
            modality = state_event["state"]["value"] if config.completion_state_check else "completed"
            if modality == "unknown":
                level = min(level, 1)
            value = {"action": role["action"], "role": role["role"], "qualifiers": sorted(qualifiers, key=lambda q: json.dumps(q, ensure_ascii=False, sort_keys=True))}
            time_label = normalize_time(temporal).get("label")
            prefix = "正在" if modality == "ongoing" else "曾" if modality == "completed" else "有以下行动/角色线索："
            text = f"{actor} {prefix}{role['action']}"
            if time_label:
                text += f"（时间：{time_label}）"
            if qualifiers:
                text += "；" + "，".join(f"{q['kind']}：{q['value']}" for q in qualifiers)
            p = proof(used_ids, anchors, "episode_role", role_basis=role["basis"],
                      participation=role["participation"],
                      role_episode_id=origin["id"], state_episode_id=state_event["id"],
                      time_episode_id=time_event["id"] if time_event else None)
            add(actor, "experience", "event_participation", value, text + "。", level, p, temporal, modality,
                group=f"episode:{actor}:{min(connected)}:{role['role']}")

    # Idempotent maximum over alternative proof paths: duplicate reports cannot
    # create confidence by accumulation. Keep every proof for independent audit.
    if config.deduplicate_paths:
        groups = {}
        for item in candidates:
            key = (item["target_id"], item["attribute"], json.dumps(item["value"], ensure_ascii=False, sort_keys=True),
                   item["start_at"], item["end_at"], item["modality"], item["canonical_group"])
            if key not in groups:
                groups[key] = item
            else:
                old = groups[key]
                counter["deduplicated_paths"] += 1
                old["proofs"].extend(item["proofs"])
                old["source_ids"] = sorted(set(old["source_ids"]) | set(item["source_ids"]))
                if {"possible": 0, "probable": 1, "supported": 2}[item["epistemic"]] > {"possible": 0, "probable": 1, "supported": 2}[old["epistemic"]]:
                    old["epistemic"] = item["epistemic"]
        candidates = list(groups.values())
    claims = [c for c in candidates if c["epistemic"] != "possible"]
    possible = [c for c in candidates if c["epistemic"] == "possible"]
    counter["selected_claims"] = len(claims)
    counter["possible_claims"] = len(possible)
    counter["selected_relation_projection_claims"] = sum(any(p["route"] == "typed_relation_projection" for p in c["proofs"]) for c in claims)
    return {"world_id": world["world_id"], "schema_version": "compiled-source-graph-v1", "config": asdict(config),
            "relations": copy.deepcopy(graph["relations"]), "claims": claims, "possible_claims": possible,
            "exclusions": exclusions, "activation": dict(counter),
            "scope": "Deterministic compilation of model-extracted public assertions; schema validity is not semantic correctness. Ordinal support and path weights are not probabilities."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--graph", required=True)
    parser.add_argument("--packet", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--config")
    parser.add_argument("--allow-partial-relations", action="store_true", help="For isolated mechanism fixtures only")
    args = parser.parse_args()
    graph = json.loads(Path(args.graph).read_text())
    packet = json.loads(Path(args.packet).read_text())
    config = CompilerConfig(**json.loads(Path(args.config).read_text())) if args.config else CompilerConfig()
    result = compile_graph(graph, packet, config, not args.allow_partial_relations)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"output": str(path), "activation": result["activation"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
