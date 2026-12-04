"""Deterministic latent worlds and exposure-first publication opportunities.

This builds registry/scene metadata, NOT natural-language social-media records.
Seed material is supplied by the private runner; no selection by reader scores.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import math
import random
from typing import Any
from corpus_common import SCHEMA_VERSION, active, digest

DEFAULT_CONFIG = {
    "worlds": 30, "actors_per_world": 50, "posts_per_world": 300,
    "comments_per_world": 750, "window_start": "2024-01-01T00:00:00Z",
    "snapshot_at": "2026-11-30T23:59:59Z", "activity_log_sigma": 1.1,
    "view_log_sigma": 0.8, "comment_log_sigma": 1.0,
    "network_exposure_rate": 0.65, "public_discovery_rate": 0.035,
    "topic_discovery_gain": 2.5, "pair_affinity_log_sigma": 1.2,
    "silent_tie_probability": 0.17, "silent_tie_multiplier": 0.04,
    "withheld_fact_probability": 0.16, "private_receipt_probability": 0.32,
    "comment_profile_opportunity_probability": 0.31,
    "target_directed_given_profile_opportunity": 0.34,
    "conditional_shared_given_profile_opportunity": 0.20,
    "historical_reference_probability": 0.20, "post_thread_batch_size": 20,
    "population_status": "designed fictional social micro-worlds; not platform prevalence",
}
CITY_NAMES = ["澄宁市", "云汀市", "栖川市", "青屿市", "临溪市", "禾川市", "映水市", "南桥市", "知秋市", "望舒市", "鹿原市", "星湖市", "沐川市", "清芜市", "安澜市", "锦溪市", "松庭市", "晴岚市", "怀山市", "书原市", "云岫市", "明川市", "兰汀市", "青禾市", "溪棠市", "鹤川市", "景澜市", "春屿市", "远汀市", "承溪市"]
HOMETOWN_NAMES = ["怀桐市", "岚安市", "青榆市", "西棠市", "望津市", "柳川市", "平汀市", "栖原市", "北枫市", "溪安市", "闻川市", "夏塘市", "林汀市", "芳原市", "明屿市", "南沅市", "东岚市", "山禾市", "安榆市", "青宁市", "松安市", "星原市", "槐津市", "白汀市", "初溪市", "云棠市", "书宁市", "秋岚市", "远川市", "临汀市"]
INSTITUTION_SUFFIXES = ["理工学院", "大学", "师范学院", "工商学院"]
TOPICS = ["烘焙", "摄影", "骑行", "园艺", "音乐", "徒步", "篮球", "手工", "游戏", "阅读"]
SURNAMES = ["林", "陈", "周", "吴", "郑", "何", "罗", "许", "沈", "丁", "曹", "陆", "邵", "程", "袁", "顾", "叶", "梁", "宋", "唐"]
GIVEN = ["知远", "清禾", "子安", "语桐", "一舟", "星宁", "景行", "书言", "予墨", "若溪", "闻溪", "舒宁", "可心", "晓辰", "予川", "念初", "文清", "思南", "安宁", "明轩", "思齐", "锦书", "嘉木", "雨晴", "昕然", "庭宇", "嘉宁", "云舒", "知夏", "承宇", "新雨", "文昊", "沐言", "南乔", "书航", "昭然", "静宜", "远航", "慧宁", "景明", "兰心", "文岚", "伟成", "慧芳", "建宁", "晓梅", "志文", "雪琴", "文涛", "秀兰"]
ORGANIZATIONS = [
    ("澄岸图书馆", ["图书编目员", "活动策划员", "读者服务员"]),
    ("青屿设计社", ["平面设计师", "项目协调员", "客户专员"]),
    ("木桥制造厂", ["设备维护员", "采购员", "生产计划员"]),
    ("云谷软件工作室", ["软件工程师", "产品设计师", "测试工程师"]),
    ("禾川社区服务中心", ["社区工作者", "行政助理", "活动专员"]),
    ("临溪食品公司", ["品控员", "物流协调员", "市场专员"]),
    ("知秋书店", ["书店店员", "选品编辑", "店长"]),
    ("映水建筑事务所", ["建筑设计师", "造价助理", "项目助理"]),
]
ROLE_STRENGTH = {"parent_of": 1.2, "sibling_of": 1.05, "partner_of": 1.2,
                 "classmate_of": 0.6, "coworker_of": 0.65, "roommate_of": 1.0,
                 "friend_of": 0.8, "online_contact_of": 0.0}
ACQUAINTANCE_ROLES = set(ROLE_STRENGTH) - {"online_contact_of"}


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def date(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def weighted_choice(rng: random.Random, population: list, weights: list[float]):
    return rng.choices(population, weights=weights, k=1)[0]


def derive_rng(secret_seed: str, world_id: str) -> random.Random:
    return random.Random(int.from_bytes(hashlib.sha256((secret_seed + ":" + world_id).encode()).digest(), "big"))


def generate_world(world_id: str, secret_seed: str, config: dict | None = None) -> dict:
    cfg = {**DEFAULT_CONFIG, **(config or {})}
    if cfg["actors_per_world"] != 50:
        raise ValueError("The registered household/cohort architecture requires exactly 50 actors/world")
    if cfg["posts_per_world"] < 50:
        raise ValueError("At least one public post opportunity per actor is required for registry coverage")
    rng = derive_rng(secret_seed, world_id)
    wid = int(world_id.removeprefix("w"))
    city = CITY_NAMES[(wid - 1) % len(CITY_NAMES)]
    hometown_city = HOMETOWN_NAMES[(wid - 1) % len(HOMETOWN_NAMES)]
    actors, facts, relations, contexts, receipts = [], [], [], [], []
    by_actor_facts: dict[str, list] = defaultdict(list)
    actor_by_id: dict[str, dict] = {}
    actor_ids = [f"{world_id}_a{i + 1:02d}" for i in range(50)]
    # Four nine-person cohorts have consistent education timing. Fourteen older
    # parents have ordinary biographies sampled independently of offspring facts.
    cohort_birth = [rng.randint(1992, 1998) for _ in range(4)]
    younger = actor_ids[:36]
    parents = actor_ids[36:]
    for i, aid in enumerate(actor_ids):
        is_parent_generation = i >= 36
        family = (i // 2) if i < 14 else ((i - 36) // 2 if is_parent_generation else None)
        cohort = i // 9 if i < 36 else None
        birth = rng.randint(1961, 1972) if is_parent_generation else cohort_birth[cohort]
        institution = city.removesuffix("市") + INSTITUTION_SUFFIXES[cohort] if cohort is not None else hometown_city.removesuffix("市") + "职工大学"
        employer_index = rng.randrange(len(ORGANIZATIONS))
        org, roles = ORGANIZATIONS[employer_index]
        actor = {"actor_id": aid, "world_id": world_id,
                 "display_name": SURNAMES[(i // 2 if family is not None else i + wid) % len(SURNAMES)] + GIVEN[(i + 7 * wid) % len(GIVEN)],
                 "handle": f"s{wid:02d}_{i + 1:02d}", "birth_year": birth,
                 "family_origin_id": f"{world_id}_family{family:02d}" if family is not None else None,
                 "cohort_id": f"{world_id}_cohort{cohort + 1}" if cohort is not None else None,
                 "biography_status": "fictional_latent_not_public_language",
                 "voice": {"verbosity": weighted_choice(rng, ["brief", "mixed", "talkative"], [0.4, 0.45, 0.15]),
                           "register": rng.choice(["随意", "克制", "爱开玩笑", "平实"]),
                           "emoji_use": rng.choice(["none", "occasional", "frequent"])},
                 "interests": rng.sample(TOPICS, rng.randint(2, 4)),
                 "activity": {"post": rng.lognormvariate(0, cfg["activity_log_sigma"]),
                              "view": rng.lognormvariate(0, cfg["view_log_sigma"]),
                              "comment": rng.lognormvariate(0, cfg["comment_log_sigma"])},
                 "employer_index": employer_index, "institution": institution}
        actors.append(actor); actor_by_id[aid] = actor

        def fact(key: str, value: Any, start: str, end: str | None = None,
                 *, context_id: str | None = None, domain: str = "biography"):
            fid = f"{aid}_f{len(by_actor_facts[aid]) + 1:02d}"
            row = {"fact_id": fid, "owner_actor_id": aid, "key": key, "value": value,
                   "valid_from": start, "valid_to": end, "context_id": context_id,
                   "domain": domain, "disclosure_policy": "withheld" if rng.random() < cfg["withheld_fact_probability"] else "optional",
                   "public_evidence_status": "unassessed_until_independent_public_audit"}
            facts.append(row); by_actor_facts[aid].append(row)
            receipts.append({"knower_actor_id": aid, "fact_id": fid, "known_since": start,
                             "basis": "own_life", "context_id": context_id})
        birth_at = f"{birth}-01-01T00:00:00Z"
        fact("birth_year", birth, birth_at)
        hometown = city if rng.random() < 0.55 else hometown_city
        fact("hometown", hometown, birth_at)
        edu_start = f"{birth + 18}-09-01T00:00:00Z"
        edu_end = f"{birth + 22}-07-01T00:00:00Z"
        fact("education_institution", institution, edu_start, edu_end, context_id=actor["cohort_id"])
        fact("attained_education", rng.choice(["本科", "本科", "专科"]) if is_parent_generation else "本科", edu_end)
        fact("current_city", city, f"{birth + 22}-08-01T00:00:00Z")
        work_start = f"{birth + 23}-08-01T00:00:00Z"
        occupation = rng.choice(roles)
        retired = is_parent_generation and birth <= 1965 and rng.random() < 0.45
        changed = not retired and rng.random() < 0.22
        transition = "2025-03-01T00:00:00Z" if changed else ("2024-06-01T00:00:00Z" if retired else None)
        work_context = f"{world_id}_work{employer_index:02d}"
        fact("employer", city + org, work_start, transition, context_id=work_context)
        fact("occupation", occupation, work_start, transition, context_id=work_context)
        if retired:
            fact("occupation", "已退休", transition)
        elif changed:
            new_index = (employer_index + rng.randint(1, 7)) % 8
            new_org, new_roles = ORGANIZATIONS[new_index]
            fact("employer", city + new_org, transition, context_id=f"{world_id}_work{new_index:02d}")
            fact("occupation", rng.choice(new_roles), transition, context_id=f"{world_id}_work{new_index:02d}")
        for topic in actor["interests"]:
            since = f"{rng.randint(2020, 2023)}-01-01T00:00:00Z"
            fact("interest", topic, since, domain="activity")
            fact("practice_level", {"activity": topic, "level": weighted_choice(rng, ["只看不做", "偶尔尝试", "稳定参与"], [0.24, 0.46, 0.30])}, since, domain="activity")

    def relation(a: str, b: str, role: str, start: str, end: str | None = None,
                 context: str | None = None, *, directed: bool = False):
        if not directed and a > b:
            a, b = b, a
        row = {"relation_id": f"{world_id}_r{len(relations) + 1:04d}", "a": a, "b": b,
               "role": role, "directed": directed, "valid_from": start, "valid_to": end,
               "context_id": context, "public_silence": rng.random() < cfg["silent_tie_probability"],
               "public_evidence_status": "unassessed_until_independent_public_audit"}
        relations.append(row)

    for k in range(7):
        p1, p2, c1, c2 = parents[k * 2], parents[k * 2 + 1], younger[k * 2], younger[k * 2 + 1]
        context = f"{world_id}_family{k:02d}"
        contexts.append({"context_id": context, "kind": "family_origin", "members": [p1, p2, c1, c2], "city": city})
        relation(p1, p2, "partner_of", "1990-01-01T00:00:00Z", context=context)
        for p in (p1, p2):
            for c in (c1, c2):
                relation(p, c, "parent_of", f"{actor_by_id[c]['birth_year']}-01-01T00:00:00Z", context=context, directed=True)
        relation(c1, c2, "sibling_of", f"{max(actor_by_id[c1]['birth_year'], actor_by_id[c2]['birth_year'])}-01-01T00:00:00Z", context=context)
    for k in range(4):
        members = younger[k * 9:(k + 1) * 9]
        start, end = f"{cohort_birth[k] + 18}-09-01T00:00:00Z", f"{cohort_birth[k] + 22}-07-01T00:00:00Z"
        context = f"{world_id}_cohort{k + 1}"
        contexts.append({"context_id": context, "kind": "education", "members": members, "city": city, "valid_from": start, "valid_to": end})
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                relation(a, b, "classmate_of", start, end, context)
    # Current housing and former housing cross education/work/family membership.
    shuffled = younger[:]; rng.shuffle(shuffled)
    for k in range(12):
        members = shuffled[k * 3:(k + 1) * 3]
        current = rng.random() < 0.7
        start = "2023-09-01T00:00:00Z" if current else "2020-09-01T00:00:00Z"
        end = None if current else "2023-08-01T00:00:00Z"
        context = f"{world_id}_housing{k:02d}"
        contexts.append({"context_id": context, "kind": "housing", "members": members, "city": city, "valid_from": start, "valid_to": end})
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                relation(a, b, "roommate_of", start, end, context)
    # Coworker intervals are intersections of independently sampled employment.
    for k in range(8):
        context = f"{world_id}_work{k:02d}"
        members = [f for f in facts if f["key"] == "employer" and f["context_id"] == context]
        contexts.append({"context_id": context, "kind": "work", "members": sorted({f["owner_actor_id"] for f in members}), "city": city})
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                start = max(a["valid_from"], b["valid_from"])
                ends = [x for x in (a["valid_to"], b["valid_to"]) if x is not None]
                end = min(ends) if ends else None
                if a["owner_actor_id"] != b["owner_actor_id"] and (end is None or start < end):
                    relation(a["owner_actor_id"], b["owner_actor_id"], "coworker_of", start, end, context)
    # Friendships may overlap every other role; topical online-only familiarity
    # is deliberately not an acquaintance edge.
    for i, a in enumerate(actor_ids):
        for b in actor_ids[i + 1:]:
            overlap = len(set(actor_by_id[a]["interests"]) & set(actor_by_id[b]["interests"]))
            if rng.random() < 0.045 + 0.018 * overlap:
                relation(a, b, "friend_of", f"{rng.randint(2018, 2023)}-05-01T00:00:00Z")
    pair_roles: dict[tuple, list] = defaultdict(list)
    for rel in relations:
        pair_roles[tuple(sorted([rel["a"], rel["b"]]))].append(rel)
    for i, a in enumerate(actor_ids):
        candidates = [b for b in actor_ids if b != a and tuple(sorted([a, b])) not in pair_roles and set(actor_by_id[a]["interests"]) & set(actor_by_id[b]["interests"])]
        if candidates and rng.random() < 0.8:
            b = rng.choice(candidates)
            key = tuple(sorted([a, b]))
            if not any(r["role"] == "online_contact_of" for r in pair_roles[key]):
                relation(a, b, "online_contact_of", "2023-01-01T00:00:00Z")
                pair_roles[key].append(relations[-1])
    # Firsthand and privately reported knowledge receipts; knowing a role does
    # not confer unrestricted access to the alter's biography.
    receipt_keys = {(r["knower_actor_id"], r["fact_id"]) for r in receipts}
    for rel in relations:
        if rel["role"] == "online_contact_of":
            continue
        for knower, owner in ((rel["a"], rel["b"]), (rel["b"], rel["a"])):
            for f in by_actor_facts[owner]:
                key = (knower, f["fact_id"])
                if key in receipt_keys:
                    continue
                same_context = f["context_id"] is not None and f["context_id"] == rel["context_id"]
                family_fact = rel["role"] in {"parent_of", "sibling_of", "partner_of"} and f["key"] in {"birth_year", "hometown"}
                if same_context or family_fact or rng.random() < cfg["private_receipt_probability"] * (0.7 if rel["role"] == "friend_of" else 0.35):
                    known = max(rel["valid_from"], f["valid_from"])
                    if rel["valid_to"] is not None and known >= rel["valid_to"]:
                        continue
                    receipts.append({"knower_actor_id": knower, "fact_id": f["fact_id"], "known_since": known,
                                     "basis": "firsthand_shared_context" if same_context else "private_conversation",
                                     "context_id": rel["context_id"]})
                    receipt_keys.add(key)

    world = {"schema_version": SCHEMA_VERSION, "world_id": world_id,
             "status": "structural_registry_only_language_not_authored", "population": "main_natural_opportunity_process",
             "config": cfg, "actors": actors, "facts": facts, "relations": relations,
             "contexts": contexts, "knowledge_receipts": receipts,
             "targets": None, "target_selection_status": "prohibited_until_public_language_seal",
             "evidence_availability": "unassessed; withheld truth is excluded from intended disclosure, never counted as recoverable error"}
    schedule_publication(world, rng)
    world["structure_sha256"] = digest({k: v for k, v in world.items() if k != "structure_sha256"})
    return world


def schedule_publication(world: dict, rng: random.Random) -> None:
    cfg, aidmap = world["config"], {a["actor_id"]: a for a in world["actors"]}
    ids = list(aidmap)
    start, stop = date(cfg["window_start"]), date(cfg["snapshot_at"])
    duration = int((stop - start).total_seconds())
    # One post is a registry inclusion rule. Remaining activity is heavy tailed;
    # no per-person six/fifteen quota and no role-evidence quota is imposed.
    owners = ids + rng.choices(ids, [aidmap[a]["activity"]["post"] for a in ids], k=cfg["posts_per_world"] - len(ids))
    rng.shuffle(owners)
    posts = []
    for aid in owners:
        at = iso(start + timedelta(seconds=rng.randrange(duration - 86400)))
        topic = rng.choice(aidmap[aid]["interests"] + ["日常", "工作", "饮食", "旧事"])
        posts.append({"record_type": "post", "author_id": aid, "host_actor_id": aid, "at": at,
                      "topic": topic, "intent": weighted_choice(rng, ["routine", "celebration", "question", "complaint", "reflection", "recommendation"], [0.44, 0.13, 0.12, 0.1, 0.14, 0.07]),
                      "discourse_focus": "self_or_scene", "profile_opportunity": rng.random() < 0.35})
    posts.sort(key=lambda p: (p["at"], p["author_id"]))
    for i, p in enumerate(posts):
        p["record_id"] = f"{world['world_id']}_p{i + 1:04d}"
        p["parent_record_id"] = None
    pair_rels: dict[tuple, list] = defaultdict(list)
    for rel in world["relations"]:
        pair_rels[tuple(sorted([rel["a"], rel["b"]]))].append(rel)
    pair_affinity = {tuple(sorted([a, b])): rng.lognormvariate(0, cfg["pair_affinity_log_sigma"])
                     for i, a in enumerate(ids) for b in ids[i + 1:]}
    exposures, candidates, weights = [], [], []
    for post in posts:
        host = post["author_id"]
        popularity = rng.lognormvariate(-0.25, 0.7) * (6 if rng.random() < 0.015 else 1)
        for aid in ids:
            related = pair_rels.get(tuple(sorted([aid, host])), [])
            strength = 0.0
            active_acquaintance = False
            for rel in related:
                if rel["valid_from"] > post["at"]:
                    continue
                current = active(rel["valid_from"], rel["valid_to"], post["at"])
                role_strength = ROLE_STRENGTH[rel["role"]] * (1.0 if current else 0.3)
                if rel["public_silence"]:
                    role_strength *= cfg["silent_tie_multiplier"]
                strength = max(strength, role_strength)
                active_acquaintance |= current and rel["role"] in ACQUAINTANCE_ROLES
            topical = post["topic"] in aidmap[aid]["interests"]
            affinity = pair_affinity.get(tuple(sorted([aid, host])), 1.0)
            hazard = aidmap[aid]["activity"]["view"] * popularity * (
                cfg["network_exposure_rate"] * strength +
                cfg["public_discovery_rate"] * affinity * (1 + cfg["topic_discovery_gain"] * topical))
            if aid != host and rng.random() >= 1 - math.exp(-hazard):
                continue
            viewed = post["at"] if aid == host else iso(min(stop, date(post["at"]) + timedelta(seconds=rng.randint(30, 3 * 86400))))
            exposure = {"exposure_id": f"{world['world_id']}_x{len(exposures) + 1:06d}", "post_id": post["record_id"],
                        "viewer_actor_id": aid, "exposed_at": viewed,
                        "route": "own_publication" if aid == host else ("network_or_discovery" if strength else "public_discovery"),
                        "active_acquaintance_at_post": active_acquaintance}
            exposures.append(exposure)
            candidates.append((post, exposure))
            # Host participation is a reply opportunity, not an initial comment.
            weights.append(aidmap[aid]["activity"]["comment"] * (1.0 + topical * 0.8) * (0.28 if aid == host else 1.0))
    if not candidates:
        raise ValueError("Exposure process yielded no comment opportunities")
    comments = []
    for _ in range(cfg["comments_per_world"]):
        post, exposure = weighted_choice(rng, candidates, weights)
        author = exposure["viewer_actor_id"]
        at = iso(min(stop, date(exposure["exposed_at"]) + timedelta(seconds=rng.randint(20, 4 * 86400))))
        comments.append({"record_type": "comment", "author_id": author, "host_actor_id": post["author_id"],
                         "post_id": post["record_id"], "at": at, "parent_record_id": post["record_id"],
                         "exposure_id": exposure["exposure_id"], "topic": post["topic"],
                         "intent": rng.choice(["reaction", "question", "reassurance", "banter", "experience", "followup"]),
                         "profile_opportunity": rng.random() < cfg["comment_profile_opportunity_probability"],
                         "discourse_focus": "scene_or_reaction"})
    comments.sort(key=lambda c: (c["at"], c["post_id"], c["author_id"]))
    prior_by_post: dict[str, list] = defaultdict(list)
    for i, comment in enumerate(comments):
        comment["record_id"] = f"{world['world_id']}_c{i + 1:04d}"
        prior = prior_by_post[comment["post_id"]]
        # All replies stay in their exposed post thread and point backward.
        if prior and rng.random() < (0.8 if comment["author_id"] == comment["host_actor_id"] else 0.28):
            eligible = [c for c in prior if c["author_id"] != comment["author_id"] and c["at"] < comment["at"]]
            if eligible:
                comment["parent_record_id"] = rng.choice(eligible)["record_id"]
        prior.append(comment)
    # A public view of a post does not grant latent knowledge of its host.
    # Author packets expose only pre-existing receipts and required public thread
    # context. Route categories below are optional opportunities, not gold.
    facts = {f["fact_id"]: f for f in world["facts"]}
    knowledge = defaultdict(list)
    for receipt in world["knowledge_receipts"]:
        knowledge[receipt["knower_actor_id"]].append(receipt)
    for slot in posts + comments:
        known = [facts[r["fact_id"]] for r in knowledge[slot["author_id"]] if r["known_since"] <= slot["at"] and facts[r["fact_id"]]["disclosure_policy"] == "optional"]
        slot["allowed_fact_ids"] = [f["fact_id"] for f in known]
        host_facts = [f for f in known if f["owner_actor_id"] == slot["host_actor_id"] and f["owner_actor_id"] != slot["author_id"]]
        shared = [f for f in known if f["context_id"] is not None and f["owner_actor_id"] == slot["author_id"]]
        if slot["record_type"] == "comment" and slot["profile_opportunity"]:
            choice = rng.random()
            if choice < cfg["target_directed_given_profile_opportunity"] and host_facts:
                slot["discourse_focus"] = "other_person_host_directed"
                slot["optional_anchor_fact_id"] = rng.choice(host_facts)["fact_id"]
            elif choice < cfg["target_directed_given_profile_opportunity"] + cfg["conditional_shared_given_profile_opportunity"] and shared:
                slot["discourse_focus"] = "self_statement_with_shared_context"
                slot["optional_anchor_fact_id"] = rng.choice(shared)["fact_id"]
            else:
                slot["discourse_focus"] = "commenter_self_statement"
        elif slot["record_type"] == "post" and slot["profile_opportunity"]:
            self_facts = [f for f in known if f["owner_actor_id"] == slot["author_id"]]
            if self_facts:
                slot["optional_anchor_fact_id"] = rng.choice(self_facts)["fact_id"]
        slot["temporal_register"] = "historical_memory" if rng.random() < cfg["historical_reference_probability"] else "present_scene"
        slot["evidence_status"] = "opportunity_only_not_observed_support"
    world["posts"], world["comments"], world["exposures"] = posts, comments, exposures
    world["publication_schedule_sha256"] = digest(posts + comments)
