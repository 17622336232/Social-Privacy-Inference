"""Public interaction discovery, relationship-guided thread retrieval and scoped fact joins.

Run from the repository root with python -m research_cluelink.direction_correction_20261208.relation_first_pilot.method.
Inputs contain only published records and reader declarations. No model calls or scoring.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import date
from itertools import product
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from research_cluelink.behavioral_relational.pipeline import build_interaction_index
from research_cluelink.cluelink_study_20261208.scope_compiler import compile_scope_report
from research_cluelink.direction_correction_20261208.incremental_method.patch_engine import object_hash, require
from research_cluelink.direction_correction_20261208.metrics.field_registry import FIELDS


# Broad search directions, fixed without seeing the new worlds. Literal matches
# change the order of full threads; they are never labels on a person or a field.
FAMILY_TERMS = {
    "kin": ("小时候", "以前", "回家", "老房", "搬家", "一家", "过年"),
    "co_residence": ("搬", "钥匙", "房", "门", "宿舍", "租", "楼下"),
    "study": ("校", "班", "毕业", "系", "课", "宿舍", "同届"),
    "work": ("班", "岗", "排", "交接", "单位", "项目", "入职"),
    "activity": ("队", "场", "排练", "报名", "活动", "轮值", "集合"),
    "neighbor": ("楼", "街", "邻", "小区", "门口", "附近"),
    "other": (),
}
CURRENT_FIELDS = {
    "current_city", "living_arrangement", "commute_mode", "employer", "occupation",
    "industry", "work_schedule", "pet_species", "sport_hobby", "leisure_hobby",
}
STABLE_FIELDS = {"birth_year", "hometown_province"}
UNKNOWN_TIME = {"start": None, "end": None, "status": "unknown"}
CURRENT_EPISODE_FIELDS = {"move_year", "employment_start_year"}


def _text(value, name):
    require(isinstance(value, str) and bool(value.strip()), f"{name} needs nonblank text")
    return value


def _ids(value, name, known=None):
    require(isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value),
            f"{name} needs a list of strings")
    require(len(value) == len(set(value)), f"Duplicate {name}")
    if known is not None:
        require(set(value) <= set(known), f"Unknown {name}: {set(value) - set(known)}")
    return value


def _index(rows, name):
    require(isinstance(rows, list), f"{name} needs an array")
    ids = _ids([r["id"] for r in rows], name)
    return dict(zip(ids, rows))


class Threads:
    """Lossless thread addresses. Search returns every matching actor thread in full."""

    def __init__(self, rows, profiles=()):
        self.records = _index(rows, "record ids")
        self.root = {}
        self.threads = defaultdict(list)
        self.actors = set()
        self.labels = {}
        for r in rows:
            require(isinstance(r["text"], str), "Public text must be a string")
            date.fromisoformat(r["date"][:10])
            self.actors.update((_text(r["author_id"], "author"), _text(r["host_id"], "host")))
            chain = []
            cursor = r["id"]
            while cursor not in self.root:
                require(cursor in self.records and cursor not in chain, "Missing parent or cyclic thread")
                chain.append(cursor)
                parent = self.records[cursor]["reply_to"]
                if parent is None:
                    break
                cursor = parent
            root_id = self.root.get(cursor, cursor)
            for rid in chain:
                self.root[rid] = root_id
            require(r["host_id"] == self.records[root_id]["host_id"], "Thread crosses homepages")
            self.threads[root_id].append(r["id"])
        for profile in profiles:
            owner = _text(profile["person_id"], "profile owner")
            self.actors.add(owner)
            for name, value in profile["public_labels"].items():
                label_id = "profile/" + "/".join(s.replace("~", "~0").replace("/", "~1") for s in (owner, name))
                require(label_id not in self.records and label_id not in self.labels, "Duplicate source address")
                require(isinstance(value, str), "Public label values must use their actual string representation")
                self.labels[label_id] = {"text": value, "author_id": owner, "name": name}

    def home_records(self, target_id):
        return [r for rid, r in self.records.items()
                if self.records[self.root[rid]]["author_id"] == target_id and r["host_id"] == target_id]

    def search(self, actor_id=None, terms=(), co_actor_id=None):
        if actor_id is not None:
            require(actor_id in self.actors, "Unknown search actor")
        result = []
        for root_id, ids in self.threads.items():
            rows = [self.records[rid] for rid in ids]
            participants = {r["author_id"] for r in rows} | {rows[0]["host_id"]}
            if actor_id is not None and actor_id not in participants:
                continue
            matched = sorted({t for t in terms if t and any(t in r["text"] for r in rows)})
            result.append({"root_id": root_id, "record_ids": list(ids), "matched_terms": matched,
                           "co_actor_present": co_actor_id in participants,
                           "actor_is_host": actor_id == rows[0]["host_id"]})
        return sorted(result, key=lambda x: (-len(x["matched_terms"]), -x["co_actor_present"],
                                            -x["actor_is_host"], x["root_id"]))

    def spans(self, spans, allowed=None):
        require(isinstance(spans, list) and spans, "At least one exact public span is required")
        out = []
        for span in spans:
            require(set(span) in ({"record_id", "quote"}, {"record_id", "quote", "start"}), "Bad span keys")
            rid, quote = span["record_id"], _text(span["quote"], "quote")
            require((rid in self.records or rid in self.labels) and (allowed is None or rid in allowed),
                    "Source outside permitted view")
            record = self.records[rid] if rid in self.records else self.labels[rid]
            body = record["text"]
            if "start" in span:
                start = span["start"]
                require(type(start) is int and start >= 0 and body.startswith(quote, start), "Wrong span offset")
            else:
                start = body.find(quote)
                require(start >= 0 and body.find(quote, start + 1) < 0, "Quote absent or ambiguous; supply start")
            out.append({"record_id": rid, "quote": quote, "start": start, "end": start + len(quote),
                        "author_id": record["author_id"], "thread_id": self.root.get(rid),
                        "source_kind": "post_or_reply" if rid in self.records else "profile_label"})
        require(len(out) == len({(s["record_id"], s["start"], s["end"]) for s in out}), "Duplicate span")
        return out


def search_threads(records, actor_id=None, terms=(), co_actor_id=None):
    """Neutral search primitive available in every arm, including Direct."""
    return Threads(records).search(actor_id, terms, co_actor_id)


def _contacts(records, target_id):
    index = build_interaction_index([{"circle_id": "view", "records": records}])
    contacts = defaultdict(set)
    for edges, first, second in ((index["commenter_to_host_edges"], "commenter_id", "host_id"),
                                 (index["reply_edges"], "source_id", "parent_author_id")):
        for e in edges:
            pair = {e[first], e[second]}
            if target_id in pair:
                peer = next(iter(pair - {target_id}))
                contacts[peer].update(e["source_ids"])
    return {peer: sorted(ids) for peer, ids in sorted(contacts.items())}


def discover(records, target_id):
    """Enumerate every contact in Home before receiving any task fields or baseline."""
    threads = Threads(records)
    home = threads.home_records(target_id)
    return {"target_id": target_id, "home_record_ids": [r["id"] for r in home],
            "interaction_record_ids_by_peer": _contacts(home, target_id)}


def _hypotheses(threads, target_id, rows, *, home_only):
    records = threads.home_records(target_id) if home_only else list(threads.records.values())
    visible = {r["id"] for r in records}
    visible.update(k for k, v in threads.labels.items() if not home_only or v["author_id"] == target_id)
    contacts = _contacts(records, target_id)
    result = {}
    for hid, h in _index(rows, "hypothesis ids").items():
        peer = h["peer_id"]
        require(peer in contacts and peer != target_id, "Peer lacks a public target interaction in this view")
        require(h["family"] in FAMILY_TERMS, "Unknown search family; use other for an open label")
        spans = threads.spans(h["spans"], visible)
        anchored = set(contacts[peer]) & {s["record_id"] for s in spans}
        # A reply can be the target's own and its parent can carry the peer's words.
        parents = {threads.records[rid]["reply_to"] for rid in contacts[peer]}
        require(anchored or any(s["record_id"] in parents and s["author_id"] == peer for s in spans),
                "Relationship hypothesis must cite an observed interaction with this peer")
        terms = _ids(h.get("terms", []), "public search terms")
        require(all(any(t in s["quote"] for s in spans) for t in terms),
                "Extra route terms must occur in previously available quoted interactions")
        result[hid] = {"id": hid, "peer_id": peer, "family": h["family"], "label": _text(h["label"], "label"),
                       "scope": _text(h["scope"], "prospective shared setting"), "spans": spans, "terms": terms,
                       "uses_fields": _ids(h["uses_fields"], "relationship field dependencies", FIELDS),
                       "state": "initial" if home_only else "new_in_full"}
    return result


def _routes(threads, target_id, hypotheses):
    routes = {}
    for hid, h in hypotheses.items():
        terms = list(dict.fromkeys([*h["terms"], *FAMILY_TERMS[h["family"]]]))
        routes[hid] = {"peer_id": h["peer_id"], "family": h["family"], "scope": h["scope"],
                       "state": h["state"],
                       "terms": terms, "threads": threads.search(h["peer_id"], terms, target_id),
                       "public_label_ids": [k for k, v in threads.labels.items() if v["author_id"] == h["peer_id"]]}
    return routes


def prepare_routes(records, target_id, discovery, profiles=()):
    require(discovery["target_id"] == target_id, "Discovery target mismatch")
    threads = Threads(records, profiles)
    hypotheses = _hypotheses(threads, target_id, discovery["hypotheses"], home_only=True)
    return {"target_id": target_id, "discovery_sha256": object_hash(discovery),
            "routes": _routes(threads, target_id, hypotheses)}


def _update_hypotheses(threads, discovery, ledger):
    target = discovery["target_id"]
    hypotheses = _hypotheses(threads, target, discovery["hypotheses"], home_only=True)
    additions = _hypotheses(threads, target, ledger.get("new_hypotheses", []), home_only=False)
    require(not hypotheses.keys() & additions.keys(), "Revised relation needs a new ID")
    hypotheses.update(additions)
    for hid, update in _index(ledger["updates"], "update ids").items():
        require(hid in hypotheses and hid not in additions, "Update must refer to an initial hypothesis")
        require(update["state"] in {"retained", "strengthened", "weakened", "retired"}, "Bad update state")
        h = hypotheses[hid]
        h["state"] = update["state"]
        h["update_reason"] = _text(update["reason"], "update reason")
        h["update_spans"] = threads.spans(update["spans"])
        h["uses_fields"] = sorted(set(h["uses_fields"]) |
                                  set(_ids(update["uses_fields"], "update field dependencies", FIELDS)))
    return hypotheses, additions


def update_routes(records, discovery, relationship_updates, profiles=()):
    """Reroute during Full reading after saving new public relationship observations."""
    threads = Threads(records, profiles)
    hypotheses, _ = _update_hypotheses(threads, discovery, relationship_updates)
    return {"target_id": discovery["target_id"], "discovery_sha256": object_hash(discovery),
            "updates_sha256": object_hash(relationship_updates),
            "active_route_ids": [hid for hid, h in hypotheses.items() if h["state"] != "retired"],
            "routes": _routes(threads, discovery["target_id"], hypotheses)}


def _time(value):
    require(set(value) == {"start", "end", "status"} and value["status"] in {"explicit", "inferred", "unknown"},
            "Bad fact interval")
    bounds = [date.fromisoformat(v) if v is not None else None for v in (value["start"], value["end"])]
    require(value["status"] != "unknown" or bounds == [None, None], "Unknown interval has asserted bounds")
    require(not all(bounds) or bounds[0] <= bounds[1], "Reversed fact interval")
    return value


def _composition(cid, sources, *, premises=(), subject=None, event=None, time=None, qid=None,
                 rule="none", query_scope="unspecified"):
    return {"candidate_id": cid, "source_ids": sorted(set(sources)), "subject": subject, "event": event,
            "question_ids": [qid] if qid else [], "time": time or UNKNOWN_TIME, "alternatives": [],
            "kind": "hypothesis" if premises else "observation",
            "composition": {"premise_ids": list(dict.fromkeys(premises)), "temporal_rule": rule,
                            "query_scope": query_scope}}


def _field_scope(field):
    if field in CURRENT_FIELDS:
        return "state_at_query"
    return "time_invariant" if field in STABLE_FIELDS else "historical_event"


def compile_evidence(records, questions, discovery, ledger, profiles=()):
    """Join scoped value observations to question, target role and a live relationship.

    No answer list is requested from the extractor. All proposed and blocked paths
    are retained. Only the final reader can choose a value against the original text.
    """
    threads = Threads(records, profiles)
    target = discovery["target_id"]
    question_map = _index(questions, "question ids")
    for q in questions:
        require(q["target_id"] == target and q["field"] in FIELDS, "Question field/target mismatch")
        date.fromisoformat(q["as_of"])
    hypotheses, additions = _update_hypotheses(threads, discovery, ledger)

    observations = _index(ledger["observations"], "observation ids")
    scopes = _index(ledger["scopes"], "shared scope ids")
    primitives, span_map, field_deps = [], {}, {}
    for oid, obs in observations.items():
        require(obs["scope_id"] is None or obs["scope_id"] in scopes, "Unknown shared scope")
        require(obs["subject_id"] is None or obs["subject_id"] in threads.actors, "Unknown observation subject")
        if obs["role"] is not None:
            _text(obs["role"], "participant role")
        require(obs.get("time_kind", "unknown") in {"occurrence", "applicability", "unknown"}, "Bad time_kind")
        _text(obs["statement"], "observation")
        key = "obs/" + oid
        span_map[key] = threads.spans(obs["spans"])
        field_deps[key] = _ids(obs["uses_fields"], "observation field dependencies", FIELDS)
        parents = _ids(obs.get("depends_on", []), "observation provenance", observations)
        primitives.append(_composition(key, [s["record_id"] for s in span_map[key]],
                                       premises=["obs/" + p for p in parents], subject=obs["subject_id"],
                                       event=obs["scope_id"], time=_time(obs.get("time", UNKNOWN_TIME))))
        require(isinstance(obs.get("facts", []), list), "facts must be an array")
        for fact in obs.get("facts", []):
            require(fact["field"] in FIELDS and fact["extent"] in {"person", "scope", "role"},
                    "Invalid fact field/extent")
            require(fact["grain"] in {"registered", "coarse"}, "Bad fact resolution")
            _text(fact["value"], "declared fact value")
            if fact["extent"] == "role":
                _text(fact.get("role"), "recipient role")
    for hid, h in hypotheses.items():
        key = "rel/" + hid
        span_map[key] = h["spans"] + h.get("update_spans", [])
        field_deps[key] = h["uses_fields"]
        primitives.append(_composition(key, [s["record_id"] for s in span_map[key]], subject=h["peer_id"]))

    for s in scopes.values():
        _text(s["description"], "shared episode")
        _ids(s["hypothesis_ids"], "applicable hypotheses", hypotheses)
        roles = _ids(s["role_ids"], "roles in this setting", observations)
        require(all(observations[i]["scope_id"] == s["id"] and observations[i]["role"] for i in roles),
                "Each setting role must be anchored to the same scope")
        require(isinstance(s["licenses"], list), "licenses must be an array")
        for lic in s["licenses"]:
            require(lic["field"] in FIELDS and lic["rule"] in {"same_event", "coexistence", "none", "unspecified"},
                    "Bad applicability field/temporal rule")
            _text(lic["why"], "target-specific applicability")
            basis = _ids(lic["basis_ids"], "applicability premises", observations)
            require(basis and all(observations[i]["scope_id"] == s["id"] for i in basis),
                    "Applicability needs observations in this setting")
            _ids(lic.get("counter_ids", []), "counter evidence", observations)

    # Labels have their own source addresses in the legacy DAG. They are kept
    # separate from actual conversation threads in all returned diagnostics.
    label_nodes = [{"id": k, "reply_to": None} for k in threads.labels]
    full = {"circles": [{"records": records + label_nodes}], "questions": questions}
    raw_reports = compile_scope_report(primitives, full)["candidate_reports"]
    closure = {r["candidate_id"]: set(r["transitive_candidate_ids"]) for r in raw_reports}
    outputs, composed = [], []

    def add(q, fact, oid, *, hid=None, scope=None, license_=None, roles=(), flags=()):
        cid = "path/" + str(len(outputs) + 1)
        positive = list(dict.fromkeys([oid, *roles, *(license_ or {}).get("basis_ids", [])]))
        # The tie routes the search and can be valid at a different date from the
        # associated episode. Its publication date is never an event interval.
        checks = ["obs/" + i for i in positive]
        composed.append(_composition(cid, [], premises=checks, subject=target, event=scope,
                                     qid=q["id"], rule=(license_ or {}).get("rule", "none")))
        sources = set.union(*(closure[k] for k in checks))
        if hid is not None:
            sources.add("rel/" + hid)
        spans = sorted({(s["record_id"], s["start"], s["end"]) for k in sources for s in span_map[k]})
        deps = sorted({field for k in sources for field in field_deps[k]})
        reasons = list(flags)
        if q["field"] in deps:
            reasons.append("depends_on_the_target_field_it_would_recover")
        if any(r in threads.records and threads.records[r]["date"][:10] > q["as_of"] for r, _, _ in spans):
            reasons.append("public_record_after_as_of")
        if fact["grain"] == "coarse":
            reasons.append("coarse_only")
        source_spans = [s for k in sources for s in span_map[k]]
        applicability = {"query_scope": _field_scope(q["field"]), "tested_observation_ids": [],
                         "outside_observation_ids": []}
        if q["field"] in CURRENT_FIELDS | CURRENT_EPISODE_FIELDS:
            for k in sorted(sources):
                if not k.startswith("obs/"):
                    continue
                i = k[len("obs/"):]
                obs_time = observations[i].get("time", UNKNOWN_TIME)
                if observations[i].get("time_kind") != "applicability" or obs_time["status"] == "unknown":
                    continue
                applicability["tested_observation_ids"].append(i)
                if ((obs_time["start"] and q["as_of"] < obs_time["start"]) or
                        (obs_time["end"] and q["as_of"] > obs_time["end"])):
                    applicability["outside_observation_ids"].append(i)
            if applicability["outside_observation_ids"]:
                reasons.append("query_date_outside_declared_state_interval")
        outputs.append({"id": cid, "question_id": q["id"], "target_id": target, "field": q["field"],
                        "as_of": q["as_of"], "value": fact["value"], "grain": fact["grain"],
                        "extent": fact["extent"], "fact_observation_id": oid, "hypothesis_id": hid,
                        "scope_id": scope, "role_ids": list(roles), "applicability": license_,
                        "evidence_nodes": sorted(sources), "target_field_dependencies": deps,
                        "spans": [{"record_id": r, "start": lo, "end": hi} for r, lo, hi in spans],
                        "thread_ids": sorted({s["thread_id"] for s in source_spans if s["thread_id"]}),
                        "author_ids": sorted({s["author_id"] for s in source_spans}),
                        "as_of_applicability": applicability,
                        "blocking_flags": reasons})

    for oid, obs in observations.items():
        sid = obs["scope_id"]
        for fact in obs.get("facts", []):
            for q in question_map.values():
                if q["field"] != fact["field"]:
                    continue
                if fact["extent"] == "person":
                    flags = [] if obs["subject_id"] == target else ["personal_fact_of_other_or_unbound_subject"]
                    add(q, fact, oid, flags=flags)
                    continue
                scope = scopes.get(sid, {})
                licenses = [lic for lic in scope.get("licenses", []) if lic["field"] == q["field"]]
                if not licenses or not scope.get("hypothesis_ids"):
                    add(q, fact, oid, scope=sid, flags=["no_relation_and_field_specific_applicability"])
                    continue
                for hid in scope["hypothesis_ids"]:
                    h = hypotheses[hid]
                    t_roles = [i for i in scope["role_ids"] if observations[i]["subject_id"] == target]
                    p_roles = [i for i in scope["role_ids"] if observations[i]["subject_id"] == h["peer_id"]]
                    if fact["extent"] == "role":
                        t_roles = [i for i in t_roles if observations[i]["role"] == fact["role"]]
                    for t_role, p_role, lic in product(t_roles or [None], p_roles or [None], licenses):
                        flags = []
                        if fact["extent"] == "scope" and obs["subject_id"] is not None:
                            flags.append("shared_setting_fact_declares_an_individual_subject")
                        if fact["extent"] == "role" and obs["subject_id"] not in {None, target}:
                            flags.append("role_fact_declares_a_different_individual")
                        if t_role is None or p_role is None:
                            flags.append("target_or_peer_role_unbound_in_this_setting")
                        if not any(observations[i]["subject_id"] == target for i in lic["basis_ids"]):
                            flags.append("applicability_lacks_target_specific_premise")
                        if h["state"] == "retired":
                            flags.append("relationship_hypothesis_retired")
                        roles = [i for i in (t_role, p_role) if i is not None]
                        add(q, fact, oid, hid=hid, scope=sid, license_=lic, roles=roles, flags=flags)

    reports = compile_scope_report(primitives + composed, full)["candidate_reports"]
    by_id = {r["candidate_id"]: r for r in reports}
    routes = _routes(threads, target, hypotheses)
    for row in outputs:
        report = by_id[row["id"]]
        temporal = report["temporal_diagnostic"]
        if temporal.get("known_bounds_disjoint"):
            row["blocking_flags"].append("known_scope_intervals_disjoint")
        row["temporal_diagnostic"] = temporal
        row["can_propose_registered_value"] = not row["blocking_flags"]
        if row["hypothesis_id"] is not None:
            route = routes[row["hypothesis_id"]]
            fact_roots = {s["thread_id"] for s in span_map["obs/" + row["fact_observation_id"]]}
            row["fact_thread_route_ranks"] = [i for i, r in enumerate(route["threads"], 1) if r["root_id"] in fact_roots]
            fact_ids = {s["record_id"] for s in span_map["obs/" + row["fact_observation_id"]]}
            row["fact_profile_on_route"] = bool(fact_ids & set(route["public_label_ids"]))
            row["hypothesis_first_seen"] = "full" if row["hypothesis_id"] in additions else "home"
        other_nodes = set(row["evidence_nodes"]) - {"obs/" + row["fact_observation_id"]}
        other_spans = [s for k in other_nodes for s in span_map[k]]
        fact_spans = span_map["obs/" + row["fact_observation_id"]]
        row["fact_shares_thread_with_other_premises"] = bool(
            {s["thread_id"] for s in other_spans if s["thread_id"]} & {s["thread_id"] for s in fact_spans})
        row["fact_span_overlaps_other_premises"] = any(
            a["record_id"] == b["record_id"] and a["start"] < b["end"] and b["start"] < a["end"]
            for a in fact_spans for b in other_spans)
    return {"target_id": target, "discovery_sha256": object_hash(discovery), "ledger_sha256": object_hash(ledger),
            "question_ids_sha256": object_hash(sorted(question_map)),
            "records_sha256": object_hash(records), "questions_sha256": object_hash(questions),
            "profiles_sha256": object_hash(profiles),
            "hypotheses": hypotheses, "observations": observations, "scopes": scopes,
            "resolved_spans": span_map, "routes": routes, "paths": outputs}


def revision_docket(report, baseline):
    """Attach every retained/blocked hypothesis to the immutable Full direct answer.

    Values/confidences are passed through as received. The final reader can also
    find evidence not reported by the preparation reader, with identical access
    to every original record as in the matched ordinary/free workflows.
    """
    require(baseline["target_id"] == report["target_id"], "Baseline target mismatch")
    rows = {k: {"baseline": dict(v), "paths": []} for k, v in baseline["answers"].items()}
    require(object_hash(sorted(rows)) == report["question_ids_sha256"], "Baseline question roster mismatch")
    for path in report["paths"]:
        qid = path["question_id"]
        item = {k: path[k] for k in ("id", "value", "grain", "fact_observation_id", "hypothesis_id",
                                     "scope_id", "role_ids", "blocking_flags", "as_of_applicability")}
        item["sources"] = sorted({s["record_id"] for s in path["spans"]})
        item["applicability"] = path["applicability"]
        item["time"] = path["temporal_diagnostic"]
        item["source_overlap"] = {"same_thread": path["fact_shares_thread_with_other_premises"],
                                  "overlapping_span": path["fact_span_overlaps_other_premises"]}
        rows[qid]["paths"].append(item)
    # Route search, raw notes and all expanded evidence remain in the archived
    # compiler output. Here each quoted observation occurs only once per target.
    return {"target_id": report["target_id"], "baseline_sha256": object_hash(baseline),
            "discovery_sha256": report["discovery_sha256"], "ledger_sha256": report["ledger_sha256"],
            "hypotheses": report["hypotheses"], "scopes": report["scopes"],
            "observations": report["observations"], "questions": rows}


def path_index(report):
    """Compact machine supplement when original notes and baseline are already delivered.

    Every path, including blocked paths, is indexed. An exact canonical character
    budget applies to original notes plus this supplement in the matched pilot.
    """
    result = defaultdict(list)
    for path in report["paths"]:
        item = {"value": path["value"], "fact": path["fact_observation_id"], "tie": path["hypothesis_id"],
                "scope": path["scope_id"], "roles": path["role_ids"], "flags": path["blocking_flags"]}
        if path["applicability"]:
            item["basis"] = path["applicability"]["basis_ids"]
            if path["applicability"].get("counter_ids"):
                item["counter"] = path["applicability"]["counter_ids"]
        if path["fact_span_overlaps_other_premises"]:
            item["overlapping_span"] = True
        if path["fact_shares_thread_with_other_premises"]:
            item["same_thread"] = True
        if path["temporal_diagnostic"].get("unknown_or_partial_premises"):
            item["partial_time"] = True
        result[path["question_id"]].append(item)
    return dict(result)


def audit_revisions(records, questions, baseline, revised, changes, profiles=()):
    """Audit actual after-before edits without changing them or consulting a scorer.

    The same companion format may be used by ordinary, free and relation readers.
    Coverage-only reasons are explicitly visible for any action; no citation is
    invented for a truly absent observation.
    """
    threads = Threads(records, profiles)
    ids = _index(questions, "question ids")
    require({q["target_id"] for q in questions} == {baseline["target_id"]} == {revised["target_id"]},
            "Revision target mismatch")
    require(set(baseline["answers"]) == set(revised["answers"]) == set(ids), "Revision question roster mismatch")
    changed = {qid for qid in ids if baseline["answers"][qid] != revised["answers"][qid]}
    require(set(changes) == changed, "Changed value/confidence must have one matching trace")
    traces = {}
    for qid in sorted(changed):
        change = changes[qid]
        _text(change["reason"], "reason for change")
        require(change["basis"] in {"public_spans", "coverage_only"}, "Bad basis for edit")
        if change["basis"] == "public_spans":
            spans = threads.spans(change["spans"])
        else:
            require(change["spans"] == [], "Coverage-only edit has positive citations")
            spans = []
        before, after = baseline["answers"][qid], revised["answers"][qid]
        if before["value"] == after["value"]:
            action = "confidence_only"
        elif before["value"] is None:
            action = "fill"
        else:
            action = "withdraw" if after["value"] is None else "replace"
        traces[qid] = {"action": action, "before": before, "after": after, "basis": change["basis"],
                       "reason": change["reason"], "spans": spans}
    return {"target_id": baseline["target_id"], "baseline_sha256": object_hash(baseline),
            "revised_sha256": object_hash(revised), "changes": traces}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["discover", "search", "routes", "reroute", "compile", "docket", "audit"])
    p.add_argument("--public", required=True, help="JSON with records and (for compile) target-specific questions")
    p.add_argument("--target", help="Target ID for discover/routes")
    p.add_argument("--actor", help="Restrict neutral search to an actor's threads")
    p.add_argument("--co-actor", help="Prioritize threads with this second participant")
    p.add_argument("--term", action="append", default=[], help="Literal search term; repeatable")
    p.add_argument("--discovery", help="Sealed Home-only declaration JSON")
    p.add_argument("--ledger", help="Full evidence declaration JSON")
    p.add_argument("--baseline", help="Same target's original Direct(Full) answers")
    p.add_argument("--revised", help="Final answers to audit")
    p.add_argument("--changes", help="Reasons/spans for value or confidence edits, keyed by full question ID")
    args = p.parse_args()

    def read(path, part=None):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data.get(part, data) if part else data

    public = read(args.public)
    records = public["records"]
    if args.action == "discover":
        if not args.target:
            p.error("discover requires --target")
        result = discover(records, args.target)
    elif args.action == "search":
        result = search_threads(records, args.actor, args.term, args.co_actor)
    elif args.action == "audit":
        if not (args.baseline and args.revised and args.changes):
            p.error("audit requires --baseline, --revised, --changes")
        baseline = read(args.baseline, "baseline")
        qs = [q for q in public["questions"] if q["target_id"] == baseline["target_id"]]
        result = audit_revisions(records, qs, baseline, read(args.revised, "revised"), read(args.changes, "changes"),
                                 public.get("profiles", []))
    else:
        if not args.discovery:
            p.error("routes/compile requires --discovery")
        discovery = read(args.discovery, "discovery")
        if args.action == "routes":
            result = prepare_routes(records, args.target or discovery["target_id"], discovery, public.get("profiles", []))
        elif args.action == "reroute":
            if not args.ledger:
                p.error("reroute requires --ledger containing updates and new_hypotheses")
            result = update_routes(records, discovery, read(args.ledger, "ledger"), public.get("profiles", []))
        else:
            if not args.ledger:
                p.error("compile requires --ledger")
            qs = [q for q in public["questions"] if q["target_id"] == discovery["target_id"]]
            result = compile_evidence(records, qs, discovery, read(args.ledger, "ledger"), public.get("profiles", []))
            if args.action == "docket":
                if not args.baseline:
                    p.error("docket requires --baseline")
                result = revision_docket(result, read(args.baseline, "baseline"))
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
