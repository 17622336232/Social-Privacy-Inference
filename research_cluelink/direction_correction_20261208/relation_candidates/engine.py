"""Compile public observations into competing, source-bound candidates for each question."""

from collections import defaultdict
from itertools import combinations
import unicodedata

from ..relation_first_practical import engine as binding


ROLES = {"actor", "co_actor", "recipient", "present", "observer", "unknown"}
ACTIVE = {"actor", "co_actor"}
FREQUENCIES = {"regular", "repeated", "once", "unknown"}
BASES = {"stated", "participation", "relation", "incidental", "population"}
GRAINS = {"requested", "range", "category", "undetermined"}
YEAR_ANCHORS = {"same_event", "personal_interval", "population", "unknown"}
HABITS = {"leisure_hobby", "sport_hobby", "work_schedule", "commute_mode"}
REQUIRES_ACTION = {"practiced_skill", "voluntary_group", "event_role", "pet_species"}
ORDER = {"strong": 0, "plausible": 1, "tentative": 2}


def option(value, choices, name):
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f"invalid {name}: {value}")
    return value


def observations(public, output):
    """An observation holds the original fact subject, witnesses, roles and exact quotations."""
    sources = binding.public_sources(public)
    people = {p["person_id"] for p in public["profiles"]}
    result, held = {}, []
    for number, row in enumerate(binding.rows(output, "observations"), 1):
        try:
            oid = binding.nonblank(row.get("id"), "observation id")
            if oid in result:
                raise ValueError("duplicate observation id")
            subject = option(row.get("source_person"), people | {"unknown"}, "original fact subject")
            roles = row.get("roles", {})
            if not isinstance(roles, dict) or set(roles) - people:
                raise ValueError("roles must identify public accounts")
            roles = {p: option(role, ROLES, "participation role") for p, role in roles.items()}
            refs = binding.citations(row.get("evidence"), sources)
            if not refs:
                raise ValueError("observation has no public quotation")
            episode = row.get("episode") or ""
            if not isinstance(episode, str):
                raise ValueError("episode must be a short description or identifier")
            time = binding.time_info(row.get("time"), None, public["as_of"])
            if "frame" in time:
                option(time["frame"], {"ongoing", "former", "unknown"}, "time frame")
            result[oid] = {
                "id": oid, "event": binding.nonblank(row.get("event"), "source fact or concrete event"),
                "source_person": subject, "roles": roles,
                "frequency": option(row.get("frequency", "unknown"), FREQUENCIES, "frequency"),
                "time": time, "episode": episode, "evidence": refs,
            }
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            held.append({"observation_number": number, "reason": str(exc)})
    return result, held


def unique_ids(row, key, available):
    ids = binding.rows(row, key)
    if any(not isinstance(i, str) or i not in available for i in ids):
        raise ValueError(f"{key} contains an unknown observation")
    return list(dict.fromkeys(ids))


def supported_scope(row, field, evidence_ids):
    scope = row.get("scope", {})
    if not isinstance(scope, dict):
        raise ValueError("scope must describe the granularity supported")
    grain = option(scope.get("grain", "requested"), GRAINS, "supported granularity")
    extent = scope.get("text", "")
    if not isinstance(extent, str):
        raise ValueError("scope text must be a string")
    result = {"grain": grain, "text": extent}
    if field.endswith("_year"):
        anchor = row.get("year_anchor", {})
        if not isinstance(anchor, dict):
            raise ValueError("year_anchor must identify a cited observation")
        kind = option(anchor.get("kind", "unknown"), YEAR_ANCHORS, "year anchor")
        oid = anchor.get("observation")
        if kind in {"same_event", "personal_interval"} and oid not in evidence_ids:
            kind = "unknown"
        if row["basis"] == "population":
            kind = "population"
        if kind in {"unknown", "population"} and grain == "requested":
            result["grain"] = "undetermined"
        result["year_anchor"] = {"kind": kind, "observation": oid if oid in evidence_ids else None}
    return result


def normalized_value(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def record_threads(public):
    records = {r["id"]: r for r in public["records"]}
    roots = {}
    for rid in records:
        root = records[rid]
        while root.get("reply_to") is not None:
            root = records[root["reply_to"]]
        roots[rid] = root["id"]
    for rid, (_, author) in binding.public_sources(public).items():
        if rid not in roots:
            roots[rid] = f"profile/{author}"
    return roots


def path_priority(route, field, obs, target):
    basis, scope = route["basis"], route["scope"]
    fact = obs[route["fact"]]
    action = [obs[i] for i in route["actions"]]
    active = [o for o in action if o["roles"].get(target) in ACTIVE]
    relevant = action or [fact]
    passive = any(o["roles"].get(target) in {"recipient", "present", "observer"} for o in relevant)
    if basis == "population" or scope["grain"] != "requested":
        return "tentative", "证据粒度较粗或依赖人群常态"
    if basis == "incidental":
        return "tentative", "物品或场景的间接提示"
    if basis == "relation" and route["relation_id"] is None:
        return "tentative", "关系解释尚未连到具体关联账号"
    if field in binding.CURRENT and all(o["time"].get("frame") == "former" for o in relevant):
        return "tentative", "证据仅描述以往的状态或活动"
    if field in HABITS | REQUIRES_ACTION and passive and not active:
        return "tentative", "目标仅收受、旁观或在场"
    if basis == "stated" and fact["source_person"] == target and not (
            field in HABITS and all(o["frequency"] == "once" for o in relevant)):
        return "strong", "原句直接归属目标所问属性"
    if field in HABITS:
        if any(o["frequency"] == "regular" for o in active):
            return "strong", "目标在相应活动中有日常参与"
        if any(o["frequency"] == "repeated" for o in active):
            return "plausible", "目标多次参与该活动"
        if active:
            return "tentative", "目标参与过，频率支持有限"
        return "tentative", "缺少目标参与该日常活动的线索"
    if basis == "participation" and active and field in {"event_role", "voluntary_group", "practiced_skill", "visited_city"}:
        return "strong", "目标实际参与，符合该字段的行为要求"
    if basis == "relation" and route["relation_id"]:
        return "plausible", "来源事实经关系与具体事件联系到目标字段"
    return "plausible", "有与目标字段相关的个体证据"


def route_cards(rows, questions, obs, relations):
    """Adapt ID-based routes to the existing question, relationship and cycle checks."""
    cards, metadata, held = [], [], []
    for number, row in enumerate(rows, 1):
        try:
            qid = binding.nonblank(row.get("question_id"), "question ID")
            q = questions[qid]
            fact = obs[binding.nonblank(row.get("fact"), "source fact observation ID")]
            bridges = unique_ids(row, "bridges", obs)
            used = {fact["id"], *bridges}
            actions = unique_ids(row, "actions", used)
            basis = option(row.get("basis"), BASES, "field applicability")
            candidate = binding.nonblank(row.get("value"), "candidate value")
            mechanism = binding.nonblank(row.get("mechanism"), "field-specific mechanism")
            boundary = binding.nonblank(row.get("boundary"), "candidate boundary")
            scope = supported_scope(row, q["field"], used)
            people = {obs[i]["source_person"] for i in used}
            people.update(p for i in used for p in obs[i]["roles"])
            peer_ids = {r["relation_id"]: r["peer_id"] for r in relations}
            rid = row.get("relation_id")
            # When a joint event is the primary fact, preserve the enumerated
            # peer hypotheses even if the statement's original subject is the target.
            choices = [rid]
            if rid is None and basis == "relation" and fact["source_person"] == q["target_id"]:
                matches = [r for r, peer in peer_ids.items() if peer in people]
                if matches:
                    choices = matches
            for relation in choices:
                card = {"question_id": qid, "source_person": fact["source_person"],
                        "relation_id": relation, "fact": fact["evidence"][0], "candidate": candidate,
                        "target_link": mechanism, "link_evidence": [ref for i in bridges for ref in obs[i]["evidence"]],
                        "uncertainty": boundary, "time": row.get("validity"), "depends_on": row.get("depends_on", [])}
                cards.append(card)
                metadata.append({"input_route": number, "fact": fact["id"], "bridges": bridges, "actions": actions,
                                 "basis": basis, "mechanism": mechanism, "boundary": boundary, "scope": scope})
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            held.append({"input_route": number, "reason": str(exc)})
    return cards, metadata, held


def origins(ids, obs, sources, roots, relation_refs=()):
    refs = [ref["record_id"] for i in ids for ref in obs[i]["evidence"]]
    refs.extend(r["record_id"] for r in relation_refs)
    return ({sources[rid][1] for rid in refs}, {roots[rid] for rid in refs},
            {obs[i]["episode"] for i in ids if obs[i]["episode"]})


def candidate_summary(value, paths, field, target, obs, sources, roots, relation_refs):
    ranks = [path_priority(p, field, obs, target) for p in paths]
    priority = min((rank for rank, _ in ranks), key=ORDER.get)
    authors, fact_threads, _ = origins({p["fact"] for p in paths}, obs, sources, roots)
    # Distinct raw quotes in one exchange or two competing relation labels
    # over the same premises never become two independent chains.
    contexts = [origins({p["fact"], *p["bridges"]}, obs, sources, roots, relation_refs.get(p["relation_id"], []))
                for p in paths]
    separate = any(all(x.isdisjoint(y) for x, y in zip(left, right))
                   for left, right in combinations(contexts, 2))
    for path, (rank, reason) in zip(paths, ranks):
        path["priority"], path["why"] = rank, reason
    # Individually occasional episodes can jointly support recurrence, even if
    # the same person recounted both. Use the reader's distinct concrete events.
    if priority == "tentative" and field in HABITS:
        actions = {i for p in paths if p["scope"]["grain"] == "requested" and
                   p["basis"] in {"participation", "relation", "stated"} for i in p["actions"]
                   if obs[i]["roles"].get(target) in ACTIVE and obs[i]["episode"]
                   and obs[i]["time"].get("frame") != "former"}
        distinct_episodes = any(obs[a]["episode"] != obs[b]["episode"] and
                                origins([a], obs, sources, roots)[1].isdisjoint(origins([b], obs, sources, roots)[1])
                                for a, b in combinations(actions, 2))
        if distinct_episodes:
            priority = "plausible"
    reason = next((why for rank, why in ranks if rank == priority), "目标在不同具体事件中参与同一活动")
    return {"value": value, "priority": priority, "why": reason, "fact_authors": sorted(authors),
            "fact_threads": sorted(fact_threads), "separate_sources_and_contexts": separate, "paths": paths}


def compile_panel(public, questions, home, full):
    target = questions[0]["target_id"]
    binding.bind(target, full)
    if "candidates" not in full:
        raise ValueError("expected candidates, possibly an empty array")
    home_public = {**public, "records": [r for r in public["records"] if r["host_id"] == target],
                   "profiles": [dict(p, public_labels=p["public_labels"] if p["person_id"] == target else {})
                                for p in public["profiles"]]}
    obs, held = observations(home_public, home)
    added, invalid = observations(public, full)
    held.extend(invalid)
    for oid, observation in added.items():
        if oid in obs:
            if observation != obs[oid]:
                held.append({"observation": oid, "reason": "Full redefines a Home observation"})
                # A route naming this ID could now refer to two different facts.
                del obs[oid]
        else:
            obs[oid] = observation
    updates = {"target_id": target, "relations": full.get("relations", []), "cards": []}
    by_id = {binding.question_id(q): q for q in questions}
    relations = binding.compile_cards(public, questions, home, updates)["relations"]
    cards, metadata, invalid = route_cards(binding.rows(full, "candidates"), by_id, obs, relations)
    held.extend(invalid)
    joined = binding.compile_cards(public, questions, home, dict(updates, cards=cards))
    held.extend(joined["held"])
    relation_peers = {r["relation_id"]: r["peer_id"] for r in joined["relations"]}
    relation_refs = {r["relation_id"]: r["evidence"] for r in joined["relations"]}
    sources, roots = binding.public_sources(public), record_threads(public)
    groups = defaultdict(dict)
    for card in joined["cards"]:
        qid, value = card["question_id"], card["candidate"]
        path = dict(metadata[card["card_number"] - 1], relation_id=card["relation_id"])
        used = [obs[i] for i in {path["fact"], *path["bridges"]}]
        # A witness may speak about a different person. Bind the relation
        # through a named participant, the original subject, or an actual speaker.
        named = {o["source_person"] for o in used} | {p for o in used for p in o["roles"]}
        speakers = {sources[r["record_id"]][1] for o in used for r in o["evidence"]}
        if path["relation_id"] and relation_peers[path["relation_id"]] not in named | speakers:
            held.append({"input_route": path["input_route"], "reason": "relationship peer outside cited path"})
            continue
        if card["depends_on"]:
            path["depends_on"] = card["depends_on"]
        if card["time"] != {"status": "unknown"}:
            path["validity"] = card["time"]
        key = normalized_value(value)
        bucket = groups[qid].setdefault(key, (value, []))[1]
        if not any({k: v for k, v in prior.items() if k != "input_route"} ==
                   {k: v for k, v in path.items() if k != "input_route"} for prior in bucket):
            bucket.append(path)
    panels = {}
    for qid, q in by_id.items():
        items = [candidate_summary(value, paths, q["field"], target, obs, sources, roots, relation_refs)
                 for value, paths in groups[qid].values()]
        panels[qid] = sorted(items, key=lambda item: (ORDER[item["priority"]], not item["separate_sources_and_contexts"]))
    return {"target_id": target, "relations": joined["relations"], "observations": obs,
            "candidates": panels, "held": held}


def reader_notes(report, public):
    """Index repeated quotations and use documented columns to fit the shared note allowance."""
    sources = binding.public_sources(public)
    quotes, quote_ids = {}, {}

    def refs(evidence):
        ids = []
        for ref in evidence:
            key = (ref["record_id"], ref["quote"])
            if key not in quote_ids:
                qid = str(len(quotes) + 1)
                quote_ids[key] = qid
                quotes[qid] = [key[0], sources[key[0]][1], key[1]]
            ids.append(quote_ids[key])
        return ids

    relations = {}
    for r in report["relations"]:
        relations[r["relation_id"]] = [r["peer_id"], r["label"], refs(r["evidence"]),
                                        r.get("status", "candidate"), r.get("depends_on", [])]
    obs = {i: [o["event"], o["source_person"], o["roles"], o["frequency"], o["time"],
               o["episode"], refs(o["evidence"])] for i, o in report["observations"].items()}
    paths = ["relation_id", "fact", "bridges", "actions", "basis", "mechanism", "scope", "boundary", "priority", "why"]
    panels = {}
    for qid, candidates in report["candidates"].items():
        panels[qid] = [[c["value"], c["priority"], c["why"], c["fact_authors"], c["fact_threads"],
                        c["separate_sources_and_contexts"],
                        [[p[k] for k in paths] + [p.get("validity"), p.get("depends_on", [])] for p in c["paths"]]]
                       for c in candidates]
    return {"target_id": report["target_id"], "columns": {
            "quotes": ["record_id", "speaker", "quote"], "relations": ["peer", "type", "quotes", "status", "depends_on"],
            "observations": ["event", "original_subject", "roles", "frequency", "time", "episode", "quotes"],
            "candidates": ["value", "priority", "why", "fact_authors", "fact_threads", "separate_sources_and_contexts", "paths"],
            "paths": paths + ["validity", "depends_on"]},
            "quotes": quotes, "relations": relations, "observations": obs, "candidates": panels}
