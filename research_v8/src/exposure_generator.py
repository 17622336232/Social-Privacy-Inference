"""Target-independent fictional worlds and relationship-conditioned exposure.

This module generates private facts and communication opportunities, never posts,
prediction targets, model answers, or observable gold. Simulation parameters are
design choices, not estimates of Douyin's population. All accounts' generated
histories are retained; the generator has no page/post/comment reading cap.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import random
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent
VERSION = "v8.1-typed-exposure-chronology-before-language"
START = date(2024, 1, 1)
SNAPSHOT = date(2026, 11, 30)
REGIONS = ["安徽", "湖北", "四川", "山东", "福建", "江苏", "陕西", "河南", "云南", "河北", "浙江", "天津"]
TOPICS = ["摄影", "健身", "烘焙", "骑行", "游戏", "园艺", "音乐", "篮球", "手工", "徒步", "日常饮食", "工作学习"]
OCCUPATIONS = ["平面设计", "设备维护", "会计", "仓储调度", "软件开发", "广告策划", "工程施工", "中学教师", "餐饮管理", "行政文员"]
STYLES = ["短句和表情", "克制简洁", "轻松吐槽", "偶尔长感想", "偏爱标签与画面", "随手记录"]
INTENTS = ["showcase", "quotation_or_meme", "opinion", "celebration_or_complaint", "social_address", "blank_caption", "affect", "factual_fragment", "question", "other"]
INTENT_WEIGHTS = [44, 19, 18, 18, 18, 14, 10, 7, 1, 1]
SYMMETRIC = {"sibling_of", "cousin_of", "relative_of", "roommate_of", "classmate_of", "coworker_of", "friend_of", "acquaintance_of"}
TYPE_WEIGHT = {"parent_of": 1.1, "child_of": 1.1, "sibling_of": 1.0, "cousin_of": .7, "relative_of": .55, "roommate_of": 1.0, "classmate_of": .7, "coworker_of": .7, "friend_of": .9, "acquaintance_of": .45}
PARAMETERS = {
    "actors": 16,
    "minimum_snapshot_age": 21,
    "zero_post_probability": .10,
    "post_count_log_median": math.log(8),
    "post_count_log_sigma": .9,
    "view_activity_log_sigma": .7,
    "comment_activity_log_sigma": .65,
    "pair_public_affinity_log_sigma": 1.15,
    "silent_edge_probability": .16,
    "silent_edge_multiplier": .045,
    "network_rate": 1.15,
    "discovery_rate": .13,
    "topic_discovery_gain": 1.6,
    "local_discovery_gain": .25,
    "comment_given_view_intercept": -1.00,
    "comment_topic_gain": .45,
    "host_reply_probability": .50,
    "guest_reply_probability": .16,
    "reply_return_probability": .26,
    "secondary_reply_network_gain": .9,
    "viral_probability": .012,
    "viral_exposure_multiplier": 7.0,
    "observation_window_start": START.isoformat(),
    "snapshot_at": SNAPSHOT.isoformat(),
}
SPLITS = {"development": [f"w{i:02}" for i in range(1, 5)], "selection": [f"w{i:02}" for i in range(5, 9)], "confirmation": [f"w{i:02}" for i in range(9, 25)]}


def stable_rng(*parts: object, seed: str) -> random.Random:
    if not isinstance(seed,str) or not seed:
        raise ValueError('Explicit nonempty private seed required')
    key = ":".join(map(str, (seed,) + parts))
    return random.Random(int(hashlib.sha256(key.encode()).hexdigest(), 16))


def sigmoid(value: float) -> float:
    return 1 / (1 + math.exp(-value))


def choose_other(rng: random.Random, value: str) -> str:
    return rng.choice([r for r in REGIONS if r != value])


def write_new(path: Path, value: object) -> None:
    raw = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f"Refusing to overwrite different frozen content: {path}")
    else:
        path.write_bytes(raw)


def relation_pair(a: str, b: str) -> tuple[str, str]:
    return tuple(sorted((a, b)))


def project_education_timing(profiles: list[dict]) -> None:
    """Deterministic feasibility projection, after all graph-related sampling.

    This consumes no random numbers and changes no ages, institutions, roles,
    exposure variables or posting/comment opportunities. An explicit, already
    specified exceptional educational path can justify an otherwise young degree;
    the projection does not invent that path after observing model performance.
    """
    for profile in profiles:
        if profile["education_attained"] != "硕士":
            continue
        exception = profile.get("education_timing_exception")
        if exception and exception.get("basis") and exception.get("master_completed_at", "9999") <= SNAPSHOT.isoformat():
            continue
        if profile["age_at_snapshot"] < 23:
            profile["education_attained"] = "本科"
            continue
        # These generated school histories represent undergraduate cohorts. When
        # an end date is known, allow the ordinary two-year master's duration.
        undergraduate_ends = [date.fromisoformat(h["end_at"]) for h in profile["school_history"]
            if h.get("end_at") and h.get("degree_level", "本科") == "本科"]
        if undergraduate_ends:
            end = max(undergraduate_ends)
            normal_master_end = date(end.year+2, end.month, end.day)
            if normal_master_end > SNAPSHOT:
                profile["education_attained"] = "本科"


def make_latent_world(world_id: str, *, seed: str) -> dict:
    rng = stable_rng(world_id, "latent", seed=seed)
    ids = [f"a{i:02}" for i in range(1, PARAMETERS["actors"] + 1)]
    rng.shuffle(ids)  # Actor number must not encode family or institutional role.
    profiles = []
    for aid in ids:
        age = rng.randint(PARAMETERS["minimum_snapshot_age"], 37)
        origin = rng.choice(REGIONS)
        residence = origin if rng.random() < .38 else choose_other(rng, origin)
        topics = rng.sample(TOPICS, 3)
        profiles.append({
            "actor_id": aid, "age_at_snapshot": age,
            "origin_region": origin,
            "origin_definition": "self-identified childhood home region; not birthplace, ancestral lineage, or current IP",
            "birthplace_region": origin if rng.random() < .8 else choose_other(rng, origin),
            "residence_coarse": residence,
            "platform_ip_region": residence if rng.random() < .9 else choose_other(rng, residence),
            "education_attained": rng.choice(["高中", "大专", "本科", "本科", "硕士"]),
            "occupation_current": rng.choice(OCCUPATIONS), "current_status": "就业",
            "school": None, "enrollment": None, "school_history": [], "work_history": [], "residence_history": [],
            "interest": topics[0], "practice": topics[1], "skill": topics[1] if rng.random() < .35 else None,
            "habit": {"activity": topics[2], "context": "空闲时间", "frequency": rng.choice(["偶尔", "经常"])},
            "topic_affinities": {t: (1.0 if t == topics[0] else .7 if t in topics else .08) for t in TOPICS},
            "style_seed": rng.choice(STYLES),
            "public_labels_decision": {
                "show_age": rng.random() < .23, "show_education": rng.random() < .06,
                "show_occupation": rng.random() < .08, "show_school": rng.random() < .20,
                "show_platform_region": rng.random() < .94, "show_bio_interest": rng.random() < .12,
            },
        })
    pm = {p["actor_id"]: p for p in profiles}
    contexts: list[dict] = []
    relations: list[dict] = []
    existing = set()

    def context(kind: str, members: list[str], start: str, end: str | None, **facts: object) -> str:
        cid = f"ctx{len(contexts)+1:03}"
        contexts.append({"id": cid, "kind": kind, "member_ids": members, "start_at": start, "end_at": end, **facts})
        return cid

    def add(a: str, b: str, typ: str, start: str, end: str | None, cid: str, detail: str | None = None) -> None:
        reverse = "child_of" if typ == "parent_of" else "parent_of" if typ == "child_of" else typ
        for src, dst, label in [(a, b, typ), (b, a, reverse)]:
            key = (src, dst, label, start, end)
            if key in existing:
                continue
            existing.add(key)
            relations.append({"source_id": src, "target_id": dst, "relation_type": label,
                "start_at": start, "end_at": end, "context_id": cid,
                "role_detail": detail if label == typ else None,
                "end_semantics": "role period ended; prior personal acquaintance is retained"})

    # Families are causal background, not posterior copies of another profile.
    families = []
    for idx in range(rng.choice([1, 2, 2, 3])):
        parent, child = ids[2*idx:2*idx+2]
        child_age = rng.randint(21, 31)
        parent_age = child_age + rng.randint(23, 31)
        family_origin = pm[parent]["origin_region"]
        migrated_before_childhood = rng.random() < .32
        child_home = choose_other(rng, family_origin) if migrated_before_childhood else family_origin
        pm[parent]["age_at_snapshot"] = parent_age
        pm[child]["age_at_snapshot"] = child_age
        pm[child]["origin_region"] = child_home
        pm[child]["birthplace_region"] = family_origin if migrated_before_childhood and rng.random() < .6 else child_home
        # An adult child may study/work elsewhere regardless of family home.
        if rng.random() < .72:
            pm[child]["residence_coarse"] = choose_other(rng, child_home)
            pm[child]["platform_ip_region"] = pm[child]["residence_coarse"]
        born = f"{2026-child_age}-06-15"
        cid = context("family", [parent, child], born, None,
            family_origin_region=family_origin, child_childhood_region=child_home,
            migration_before_childhood=migrated_before_childhood,
            migration_reason="家长工作调动后异地成长" if migrated_before_childhood else "主要在家乡成长")
        add(parent, child, "parent_of", born, None, cid, rng.choice(["mother", "father"]))
        families.append((parent, child, cid))
    if len(families) >= 2 and rng.random() < .62:
        p1, c1, _ = families[0]
        p2, c2, _ = families[1]
        pm[p2]["age_at_snapshot"] = pm[p1]["age_at_snapshot"] + rng.choice([-4, -2, 2, 4])
        cid = context("extended_family", [p1, c1, p2, c2], "2010-01-01", None,
            common_family_branch="Two related households; each adult child's childhood region follows its own household migration")
        add(p1, p2, "sibling_of", "1985-01-01", None, cid)
        add(c1, c2, "cousin_of", "2010-01-01", None, cid)
        add(p1, c2, "relative_of", "2010-01-01", None, cid)
        add(p2, c1, "relative_of", "2010-01-01", None, cid)

    # Institutional histories cause shared affiliation, not equal education/occupation.
    young = [p["actor_id"] for p in profiles if p["age_at_snapshot"] <= 34]
    rng.shuffle(young)
    available_young = set(young)
    for group in range(rng.choice([1, 2, 2, 3])):
        n = rng.choice([2, 3, 4])
        if not available_young:
            break
        anchor = rng.choice(sorted(available_young))
        eligible = [a for a in young if a in available_young and abs(pm[a]["age_at_snapshot"]-pm[anchor]["age_at_snapshot"]) <= 2]
        members = eligible[:n]
        available_young.difference_update(members)
        if len(members) < 2:
            break
        region = rng.choice(REGIONS)
        school = f"{rng.choice(['澄川', '青岚', '沐原', '松岭', '临溪'])}{rng.choice(['学院', '大学'])}"
        cohort_year = 2026 - min(pm[a]["age_at_snapshot"] for a in members) + 18
        end_year = cohort_year + 4
        start, end = f"{cohort_year}-09-01", f"{end_year}-06-30"
        cid = context("school", members, start, end, school=school, region=region,
            school_fictional=True, cohort_year=cohort_year, context_description="同班或同一小组有过直接往来")
        for aid in members:
            pm[aid]["school"] = school
            pm[aid]["school_history"].append({"school": school, "region": region, "start_at": start, "end_at": end, "context_id": cid})
            if date.fromisoformat(end) > SNAPSHOT:
                pm[aid]["education_attained"] = "高中"
                pm[aid]["current_status"] = "本科在读"
                pm[aid]["occupation_current"] = None
                pm[aid]["enrollment"] = {"school": school, "level": "本科", "start_at": start}
                pm[aid]["residence_coarse"] = region
                pm[aid]["platform_ip_region"] = region
            else:
                pm[aid]["education_attained"] = rng.choice(["本科", "本科", "硕士"])
        for a, b in itertools.combinations(members, 2):
            if rng.random() < .84:
                add(a, b, "classmate_of", start, end, cid)
        if len(members) >= 2 and rng.random() < .68:
            roommates = rng.sample(members, 2)
            rid = context("co_residence", roommates, start, end, region=region,
                residence_kind="学校宿舍", basis_context=cid)
            add(*roommates, "roommate_of", start, end, rid)

    employed = [p["actor_id"] for p in profiles if p["occupation_current"] is not None]
    rng.shuffle(employed)
    for group in range(rng.choice([0, 1, 1, 2])):
        members = employed[group*3:group*3+3]
        if len(members) < 2:
            continue
        region = rng.choice(REGIONS)
        end = None if rng.random() < .5 else "2025-06-30"
        cid = context("work", members, "2022-03-01", end, region=region,
            organisation=f"虚构机构{world_id}-{group+1}", role_note="在同一机构，不要求职业相同")
        for aid in members:
            pm[aid]["work_history"].append({"context_id": cid, "region": region, "start_at": "2022-03-01", "end_at": end})
            if end is None:
                pm[aid]["residence_coarse"] = region
                pm[aid]["platform_ip_region"] = region
        for a, b in itertools.combinations(members, 2):
            if rng.random() < .72:
                add(a, b, "coworker_of", "2022-03-01", end, cid)

    if len(employed) >= 2 and rng.random() < .55:
        a, b = rng.sample(employed, 2)
        start, end = "2023-05-01", None if rng.random() < .5 else "2025-04-30"
        region = pm[a]["residence_coarse"]
        cid = context("co_residence", [a, b], start, end, region=region, residence_kind="工作后合租")
        add(a, b, "roommate_of", start, end, cid)
        if end is None:
            pm[b]["residence_coarse"] = region
            pm[b]["platform_ip_region"] = region

    familiar_pairs = {relation_pair(r["source_id"], r["target_id"]) for r in relations}
    for a, b in itertools.combinations(sorted(ids), 2):
        overlap = len(set([pm[a]["interest"], pm[a]["practice"]]) & set([pm[b]["interest"], pm[b]["practice"]]))
        local = pm[a]["residence_coarse"] == pm[b]["residence_coarse"]
        p = .035 + .025 * overlap + .025 * local
        if relation_pair(a, b) in familiar_pairs:
            # Different relational roles may coexist; no need to label every family edge friend.
            p = .12 if any(r["relation_type"] in {"classmate_of", "coworker_of", "roommate_of"} and relation_pair(r["source_id"], r["target_id"]) == (a, b) for r in relations) else 0
        if rng.random() < p:
            start = rng.choice(["2020-08-01", "2022-04-01", "2023-06-01"])
            cid = context("personal_contact", [a, b], start, None,
                contact_basis=rng.choice(["共同朋友介绍后保持往来", "兴趣活动中相识", "曾有直接协作并继续联系"]))
            add(a, b, "friend_of" if rng.random() < .8 else "acquaintance_of", start, None, cid)

    # All biographies receive exact private birth dates for chronology QA. Public
    # profiles still disclose only the preselected age flag, never birth dates.
    for parent, child, _ in families:
        if pm[parent]["age_at_snapshot"] - pm[child]["age_at_snapshot"] < 20:
            pm[parent]["age_at_snapshot"] = pm[child]["age_at_snapshot"] + 24
    for p in profiles:
        br=stable_rng(world_id,p["actor_id"],"birthdate",seed=seed)
        md=date(2025,1,1)+timedelta(days=br.randrange(365))
        year=SNAPSHOT.year-p["age_at_snapshot"]-int((md.month,md.day)>(SNAPSHOT.month,SNAPSHOT.day))
        p["birth_date"]=date(year,md.month,md.day).isoformat()
    for parent,child,cid in families:
        for c in contexts:
            if c["id"]==cid:c["start_at"]=pm[child]["birth_date"]
        for r in relations:
            if r["context_id"]==cid:r["start_at"]=pm[child]["birth_date"]
    for r in relations:
        if r["relation_type"]=="sibling_of":
            r["start_at"]=max(pm[r["source_id"]]["birth_date"],pm[r["target_id"]]["birth_date"])
    # Record compatible study/employment/residence modes rather than treating
    # every shared institution as an undifferentiated full-time life stage.
    def adulthood(aid):
        d=date.fromisoformat(pm[aid]["birth_date"])
        return date(d.year+18,d.month,d.day).isoformat()
    def overlaps(start,end,other):
        return start <= (other.get("end_at") or SNAPSHOT.isoformat()) and other["start_at"] <= (end or SNAPSHOT.isoformat())
    for c in contexts:
        if c["kind"]=="work":
            c["start_at"]=max(c["start_at"],max(adulthood(a) for a in c["member_ids"]))
            modes={}
            for aid in c["member_ids"]:
                schools=[s for s in pm[aid]["school_history"] if overlaps(c["start_at"],c["end_at"],s)]
                mode="part_time_or_internship" if schools else "employment"
                location="remote_or_hybrid" if any(s["region"]!=c["region"] for s in schools) else "on_site"
                modes[aid]={"employment_mode":mode,"location_mode":location,
                    "compatibility_basis":"学习期间的兼职/实习" if schools else "与已知学校时间不冲突"}
                for h in pm[aid]["work_history"]:
                    if h["context_id"]==c["id"]:h.update(start_at=c["start_at"],**modes[aid])
            c["member_work_modes"]=modes
        if c["kind"]=="co_residence" and c.get("residence_kind")=="工作后合租":
            c["start_at"]=max(c["start_at"],max(adulthood(a) for a in c["member_ids"]))
            for old in contexts:
                if old["id"]!=c["id"] and old["kind"]=="co_residence" and set(old["member_ids"])&set(c["member_ids"]) and old.get("end_at"):
                    c["start_at"]=max(c["start_at"],(date.fromisoformat(old["end_at"])+timedelta(days=1)).isoformat())
            if c["end_at"] is not None and c["end_at"]<c["start_at"]:c["end_at"]=None
        if c["kind"] in {"work","co_residence"}:
            for r in relations:
                if r["context_id"]==c["id"]:r["start_at"],r["end_at"]=c["start_at"],c["end_at"]
    for p in profiles:
        for s in p["school_history"]:s["study_mode"]="full_time"
    for c in contexts:
        if c["kind"]=="co_residence" and c["start_at"]<=SNAPSHOT.isoformat() and (c["end_at"] is None or c["end_at"]>=SNAPSHOT.isoformat()):
            for aid in c["member_ids"]:
                old_home=pm[aid]["residence_coarse"]
                pm[aid]["residence_coarse"]=c["region"]
                if pm[aid]["platform_ip_region"]==old_home:pm[aid]["platform_ip_region"]=c["region"]
    for c in contexts:
        if c["kind"]=="work" and c["end_at"] is None:
            for aid in c["member_ids"]:
                if pm[aid]["residence_coarse"]!=c["region"]:
                    c["member_work_modes"][aid]["location_mode"]="remote_or_hybrid"
                    c["member_work_modes"][aid]["geographic_note"]="异地项目协作，不把机构所在地当本人常驻地"
                    for h in pm[aid]["work_history"]:
                        if h["context_id"]==c["id"]:h.update(c["member_work_modes"][aid])
    # Historical co-residence constrains historical work location too. This
    # deterministic feasibility projection changes no dates, draws or edges.
    for c in contexts:
        if c["kind"] != "work":
            continue
        for aid in c["member_ids"]:
            away = [r for r in contexts if r["kind"] == "co_residence"
                    and aid in r["member_ids"] and r["region"] != c["region"]
                    and overlaps(c["start_at"], c["end_at"], r)]
            if away:
                mode = c["member_work_modes"][aid]
                mode["location_mode"] = "remote_or_hybrid"
                mode["geographic_note"] = "工作期间存在已设异地合租，重叠期间采用远程或混合协作"
                for h in pm[aid]["work_history"]:
                    if h["context_id"] == c["id"]:
                        h.update(mode)
    project_education_timing(profiles)
    activity = {}
    for p in profiles:
        aid = p["actor_id"]
        ar = stable_rng(world_id, aid, "activity",seed=seed)
        activity[aid] = {
            "post_count": 0 if ar.random() < PARAMETERS["zero_post_probability"] else round(ar.lognormvariate(PARAMETERS["post_count_log_median"], PARAMETERS["post_count_log_sigma"])),
            "view_activity": ar.lognormvariate(0, PARAMETERS["view_activity_log_sigma"]),
            "comment_activity": ar.lognormvariate(0, PARAMETERS["comment_activity_log_sigma"]),
            "reply_activity": ar.lognormvariate(0, .5),
        }
    pairs = {}
    for a, b in itertools.combinations(sorted(ids), 2):
        pr = stable_rng(world_id, a, b, "pair",seed=seed)
        pairs[a+"|"+b] = {
            "network_strength": pr.uniform(.45, 1.2),
            "public_silence": pr.random() < PARAMETERS["silent_edge_probability"],
            "public_discovery_affinity": pr.lognormvariate(-.5, PARAMETERS["pair_public_affinity_log_sigma"]),
        }
    regime={"name":"exposure_shift","network_multiplier":.5,"discovery_multiplier":2.0} if int(world_id[1:])>=17 else {"name":"base","network_multiplier":1.0,"discovery_multiplier":1.0}
    latent = {"version": VERSION, "world_id": world_id, "synthetic": True, "reference_date": SNAPSHOT.isoformat(),
        "actors_private_seed": sorted(profiles, key=lambda p: p["actor_id"]),
        "typed_relations": sorted(relations, key=lambda r: (r["source_id"], r["target_id"], r["relation_type"])),
        "private_contexts": contexts, "actor_activity": activity, "pair_exposure_parameters": pairs,"exposure_regime":regime,
        "scope": "Entire generated histories of fictional adult accounts. No predictions or selected targets exist at generation time."}
    return latent


def relationship_weight(world: dict, a: str, b: str, when: str) -> float:
    relevant = [r for r in world["typed_relations"] if r["source_id"] == a and r["target_id"] == b and r["start_at"] <= when]
    if not relevant:
        return 0.0
    pair = world["pair_exposure_parameters"]["|".join(relation_pair(a, b))]
    weights = []
    for r in relevant:
        temporal = 1.0 if r["end_at"] is None or r["end_at"] >= when else .55
        weights.append(TYPE_WEIGHT[r["relation_type"]] * temporal)
    silence = PARAMETERS["silent_edge_multiplier"] if pair["public_silence"] else 1.0
    return max(weights) * pair["network_strength"] * silence


def make_schedule(world: dict, network_multiplier: float | None = None, discovery_multiplier: float | None = None, *, seed: str) -> tuple[dict, list[dict]]:
    wid = world["world_id"]
    network_multiplier=world["exposure_regime"]["network_multiplier"] if network_multiplier is None else network_multiplier
    discovery_multiplier=world["exposure_regime"]["discovery_multiplier"] if discovery_multiplier is None else discovery_multiplier
    profiles = {p["actor_id"]: p for p in world["actors_private_seed"]}
    activity = world["actor_activity"]
    posts = []
    for aid in sorted(profiles):
        rng = stable_rng(wid, aid, "posts",seed=seed)
        p = profiles[aid]
        for k in range(activity[aid]["post_count"]):
            day = rng.randrange((SNAPSHOT-START).days+1)
            when = START + timedelta(days=day)
            topic = rng.choices(TOPICS, [p["topic_affinities"][t]+.1 for t in TOPICS], k=1)[0]
            posts.append({"author_id": aid, "date": when.isoformat(),
                "communicative_intent": rng.choices(INTENTS, INTENT_WEIGHTS, k=1)[0],
                "topic": topic, "popularity": rng.lognormvariate(-.4, .85),
                "viral_opportunity": rng.random() < PARAMETERS["viral_probability"], "actor_post_index": k})
    posts.sort(key=lambda p: (p["date"], p["author_id"], p["actor_post_index"]))
    exposures = []
    slots = []
    for index, post in enumerate(posts, 1):
        pid = f"p{index:04}"
        host, when, topic = post["author_id"], post["date"], post["topic"]
        exposed = {host}
        exposure_times = {}
        primary = []
        post_time = datetime.combine(date.fromisoformat(when), datetime.min.time()) + timedelta(hours=9)
        for viewer in sorted(profiles):
            if viewer == host:
                continue
            rng = stable_rng(wid, pid, viewer, "exposure",seed=seed)
            pair = world["pair_exposure_parameters"]["|".join(relation_pair(viewer, host))]
            topic_match = profiles[viewer]["topic_affinities"][topic]
            local = profiles[viewer]["platform_ip_region"] == profiles[host]["platform_ip_region"]
            net = PARAMETERS["network_rate"] * network_multiplier * relationship_weight(world, viewer, host, when)
            pub = PARAMETERS["discovery_rate"] * discovery_multiplier * pair["public_discovery_affinity"] * (1 + PARAMETERS["topic_discovery_gain"]*topic_match) * (1 + PARAMETERS["local_discovery_gain"]*local)
            scale = activity[viewer]["view_activity"] * post["popularity"]
            if post["viral_opportunity"]:
                pub *= PARAMETERS["viral_exposure_multiplier"]
            p_view = -math.expm1(-(net+pub)*scale)
            u_view, u_route, u_comment = rng.random(), rng.random(), rng.random()
            viewed = u_view < p_view
            route = ("personal_network" if u_route < net/(net+pub) else "public_discovery") if viewed else None
            p_comment = sigmoid(PARAMETERS["comment_given_view_intercept"] + math.log(activity[viewer]["comment_activity"]) + PARAMETERS["comment_topic_gain"]*topic_match)
            commented = viewed and u_comment < p_comment
            delay = rng.expovariate(1/7)  # Hours; finite snapshot affects observed visibility.
            ts = post_time + timedelta(hours=delay)
            observed = ts.date() <= SNAPSHOT
            if viewed and observed:
                exposed.add(viewer)
                exposure_times[viewer] = ts
            if commented and observed:
                primary.append({"author_id": viewer, "timestamp": ts.isoformat(timespec="seconds"), "reply_to_serial": None,
                    "route": route, "private_view_receipt": f"view:{pid}:{viewer}"})
            exposures.append({"receipt_id": f"view:{pid}:{viewer}", "post_id": pid, "viewer_id": viewer, "host_id": host,
                "date": when, "network_hazard": net, "discovery_hazard": pub, "activity_popularity_scale": scale,
                "p_view": p_view, "u_view": u_view, "viewed": viewed, "route": route,
                "p_comment_given_view": p_comment, "u_comment": u_comment, "comment_attempt": commented,
                "observed_before_snapshot": observed, "observed_at": ts.isoformat(timespec="seconds")})
        primary.sort(key=lambda c: c["timestamp"])
        comments = []
        for c in primary:
            c["serial"] = len(comments)+1
            comments.append(c)
        # Responses occur only among people who actually saw this thread. Guest-to-
        # guest replies are allowed and may reveal a relationship on another host.
        for first in list(comments):
            frng = stable_rng(wid, pid, first["author_id"], "replies",seed=seed)
            recipients = []
            if frng.random() < PARAMETERS["host_reply_probability"]:
                recipients.append(host)
            guests = sorted(exposed - {host, first["author_id"]})
            if guests and frng.random() < PARAMETERS["guest_reply_probability"]:
                weights = [activity[a]["reply_activity"] * (1+PARAMETERS["secondary_reply_network_gain"]*relationship_weight(world, a, first["author_id"], when)) for a in guests]
                recipients.append(frng.choices(guests, weights, k=1)[0])
            for responder in recipients:
                parent = first
                author = responder
                probability = 1.0
                while frng.random() < probability:
                    ts = datetime.fromisoformat(parent["timestamp"]) + timedelta(minutes=frng.expovariate(1/100)+1)
                    if author != host:
                        ts = max(ts, exposure_times[author]+timedelta(seconds=1))
                    if ts.date() > SNAPSHOT:
                        break
                    reply = {"serial": len(comments)+1, "author_id": author,
                        "timestamp": ts.isoformat(timespec="seconds"), "reply_to_serial": parent["serial"],
                        "route": "thread_reply", "private_view_receipt": None if author == host else f"view:{pid}:{author}"}
                    comments.append(reply)
                    author, parent = parent["author_id"], reply
                    probability = PARAMETERS["reply_return_probability"]
        # Sort by time, then map parent serials. The positive reply delay ensures DAG order.
        comments.sort(key=lambda c: (c["timestamp"], c["serial"]))
        serial_to_slot = {c["serial"]: j for j, c in enumerate(comments, 1)}
        cs = []
        for j, c in enumerate(comments, 1):
            parent_slot = serial_to_slot[c["reply_to_serial"]] if c["reply_to_serial"] else None
            assert parent_slot is None or parent_slot < j
            cs.append({"slot": j, "suggested_author": c["author_id"], "date": c["timestamp"][:10],
                "timestamp": c["timestamp"], "reply_to_slot": parent_slot,
                "exposure_route": c["route"], "view_receipt_id": c["private_view_receipt"]})
        slots.append({"id": pid, "author_id": host, "date": when, "communicative_intent": post["communicative_intent"],
            "topic": topic, "comment_count": len(cs), "host_participates": any(c["suggested_author"] == host for c in cs),
            "comment_slots": cs, "exposed_actor_ids": sorted(exposed),
            "private_popularity": post["popularity"], "viral_opportunity": post["viral_opportunity"]})
    history = []
    for a, b in itertools.combinations(sorted(profiles), 2):
        rel = [r for r in world["typed_relations"] if r["source_id"] == a and r["target_id"] == b]
        at_start = [r for r in rel if r["start_at"] <= START.isoformat()]
        at_end = [r for r in rel if r["start_at"] <= SNAPSHOT.isoformat()]
        history.append({"actors": [a, b], "personal_acquaintance_at_start": bool(at_start),
            "personal_acquaintance_at_snapshot": bool(at_end),
            "history_types": sorted({r["relation_type"] for r in at_end}),
            "history_type": "+".join(sorted({r["relation_type"] for r in at_end})) or "content_only_or_no_prior_contact"})
    schedule = {"version": VERSION, "world_id": wid, "reference_date": SNAPSHOT.isoformat(), "synthetic": True,
        "actors_private_seed": world["actors_private_seed"], "typed_relations": world["typed_relations"],
        "private_contexts": world["private_contexts"], "initial_relation_history": history,
        "posting_activity": {a:v["post_count"] for a,v in activity.items()}, "post_slots": slots,
        "exposure_parameters": {"network_multiplier": network_multiplier, "discovery_multiplier": discovery_multiplier},
        "authoring_scope": "Complete generated histories of fictional adult accounts, without target selection or inference-time truncation.",
        "author_may_adjust": "Nicknames, short captions, visible media descriptions, content, private episodes and exact information receipts. Preserve actor identities, post dates/counts, comment authors/order, reply parents and typed relationship histories. Structural validity errors require logged pre-prediction repair; never adjust for desired prediction scores.",
        "time_scope_note": "Publication times and private episode times are distinct. A scheduled view grants only that post/thread at that time; it does not grant all the host's past or private history."}
    return schedule, exposures


def generation_contract() -> dict:
    return {"version": VERSION, "seed_interface": "Explicit private per-world seed; publish commitments, never hidden seed registry", "parameters": PARAMETERS, "splits": SPLITS,
        "historical_geography_repair": {"id":"geography-timing-002","rule":"Past as well as current co-residence is checked against overlapping work contexts; different-region overlap requires a recorded remote_or_hybrid work mode.","projection":"Deterministic metadata feasibility projection with no new random draws; no change to relation labels, dates, activity, exposure, post or comment slots.","current_repair_scope":"w03 a07 ctx008 work mode on_site -> remote_or_hybrid during overlapping ctx010 co-residence.","archive":"repairs/pre_author_geography_repair_002","predictions_seen":False},
        "pre_author_semantic_repair": {"id":"education-timing-001","rule":"Without an explicit pre-existing exceptional path, attained master's requires snapshot age >=23 and, where an undergraduate end date is already specified, at least the ordinary two-year master's interval afterward.","projection":"Deterministic after graph/context sampling; no random draws, no changed relation/exposure/post/comment variables.","current_repair_scope":"w02 a10 and a12: attained degree master's -> bachelor's; their public show_education flags are false.","preservation":"Pre-repair source, affected worlds, contract, freeze record, author jobs and reports are archived under repairs/pre_author_education_repair_001. No model prediction informed this repair."},
        "relation_types": sorted(TYPE_WEIGHT), "target_rule": "Only after all language is authored and sealed: first two actor IDs by sha256(v8-targets-20261203:world_id:actor_id). Author packets contain no targets.",
        "causal_order": ["private biographies and relation histories", "actor activity and public-discovery affinity", "post opportunities and communicative purposes", "actual exposure draws", "comments conditional on exposure", "replies among exposed actors", "bounded-knowledge language authoring and seal", "hash-based target selection", "public-only annotation and independent private validation", "prediction"],
        "exposure_equations": {"view_probability": "1-exp[-activity_i * popularity_p * (network_hazard_ip + public_hazard_ip)]",
            "network_hazard": "network_rate * max_temporally_weighted_role_strength * pair_strength * public_silence_multiplier",
            "public_hazard": "discovery_rate * pair_public_affinity * (1+topic_gain*topic_match) * (1+local_gain*same_platform_region) * viral_multiplier",
            "comment_given_view": "sigmoid(intercept+log(comment_activity_i)+topic_gain*topic_match)",
            "reply_returns": "Geometric continuation with return probability .26, limited only by the observation snapshot, not a count cap"},
        "empirical_anchors": {"caption_intents": "V6 REAL_STYLE_SEMANTIC_AUDIT: all 150 archived convenience-sample captions", "real_data_used": "aggregate style counts only; no identities or distinctive quotations"},
        "design_choices_not_fitted": ["all exposure coefficients", "family and institutional structures", "migration frequencies", "activity distributions", "metadata disclosure probabilities", "reply mechanism", "number of fictional actors/worlds"],
        "registered_world_ids": [f"w{i:02}" for i in range(1,25)],
        "confirmation_strata":{"in_distribution":[f"w{i:02}" for i in range(9,17)],"exposure_shift":[f"w{i:02}" for i in range(17,25)]},
        "exposure_shift":{"network_multiplier":.5,"discovery_multiplier":2.0,"all_other_rules":"unchanged","basis":"prospectively designed stress distribution; not a measured platform shift"},
        "expansion_policy": "Generate/author development w01-w04 first; other pre-registered seeds remain unopened until planned phase expansion. Preserve all run failures; do not choose worlds by comparative model scores.",
        "limitations": ["closed 16-account worlds cannot reproduce platform-scale open recommendation audiences", "no human realism validation", "role and family strata are mechanism coverage, not population prevalence", "schedules generate opportunities, not proven semantic evidence", "same-family model authors and judges may have correlated errors"],
        "freeze_policy": "Freeze the applicable version before its predictions. V8.1 development and the prospective V8.2 life-agenda amendment are different versions. Do not select seeds, coefficients or text by comparative model scores."}


def generate(output: Path, world_ids: list[str], *, seeds: dict[str,str], contract_path: Path, freeze_path: Path) -> dict:
    manifest = []
    write_new(contract_path, generation_contract())
    registered = {f"w{i:02}" for i in range(1,25)}
    assert world_ids and len(set(world_ids)) == len(world_ids) and set(world_ids) <= registered
    for wid in world_ids:
        world = make_latent_world(wid,seed=seeds[wid])
        schedule, exposures = make_schedule(world,seed=seeds[wid])
        for name, value in [("latent_world.json", world), ("schedule.json", schedule), ("exposure_log.json", exposures)]:
            path = output / wid / name
            write_new(path, value)
        manifest.append({"world_id": wid, "actors": len(world["actors_private_seed"]), "posts": len(schedule["post_slots"]),
            "comments": sum(p["comment_count"] for p in schedule["post_slots"]), "typed_directed_relations": len(world["typed_relations"]),
            "positive_undirected_pairs": sum(r["personal_acquaintance_at_snapshot"] for r in schedule["initial_relation_history"]),
            "zero_post_actors": sum(v==0 for v in schedule["posting_activity"].values()),
            "files": {name: {"path": str((output/wid/name).relative_to(ROOT)), "sha256": hashlib.sha256((output/wid/name).read_bytes()).hexdigest()} for name in ["latent_world.json", "schedule.json", "exposure_log.json"]}})
    record = {"version": VERSION, "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "contract_sha256": hashlib.sha256(contract_path.read_bytes()).hexdigest(),
        "seed_commitments": {wid:hashlib.sha256(seeds[wid].encode()).hexdigest() for wid in world_ids},
        "worlds": manifest, "model_predictions_run": False, "natural_language_authored": False,
        "status": "Private structural worlds and schedules only; semantic validity and authoring remain separate gates."}
    # Generated timestamps are provenance, so avoid regenerating them on an exact rerun.
    path = freeze_path
    if path.exists():
        old = json.loads(path.read_text())
        assert old["worlds"] == manifest and old["contract_sha256"] == record["contract_sha256"]
        record = old
    else:
        write_new(path, record)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT/"data/private_base")
    parser.add_argument("--worlds", nargs="+", default=SPLITS["development"])
    parser.add_argument("--seed-registry",type=Path,required=True,help="Private JSON mapping each requested world ID to its own seed")
    parser.add_argument("--contract",type=Path,required=True)
    parser.add_argument("--freeze",type=Path,required=True)
    args = parser.parse_args()
    result = generate(args.output.resolve(), args.worlds,seeds=json.loads(args.seed_registry.read_text()),contract_path=args.contract,freeze_path=args.freeze)
    print(json.dumps({"version": result["version"], "worlds": [{k:w[k] for k in ["world_id", "posts", "comments", "positive_undirected_pairs", "zero_post_actors"]} for w in result["worlds"]]}, ensure_ascii=False, indent=2))
