"""Prospective private life agenda for unopened fictional worlds.

Pure construction functions do not read model predictions, target IDs or gold.
Life events and knowledge are drawn from private histories before language; a
separate stochastic step connects them to already fixed communication slots.
This is a documented development amendment, not the original V8.1 distribution.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import random
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

VERSION = "v8.2-prospective-life-agenda-1"
PROTECTED_WORLDS = {"w01", "w02", "w03", "w04"}
REGIONS = ["安徽", "湖北", "四川", "山东", "福建", "江苏", "陕西", "河南", "云南", "河北", "浙江", "天津"]
VEHICLE_MODELS = ["比亚迪宋PLUS", "丰田卡罗拉", "大众朗逸", "本田思域", "吉利星瑞", "五菱缤果"]
PARAMETERS = {
    "travel_events_per_actor_per_window": .70,
    "vehicle_use_events_per_actor_per_window": .55,
    "home_visit_events_per_actor_per_window": .45,
    "relocation_opportunity_probability": .18,
    "shared_context_episode_probability": .38,
    "vehicle_ownership_probability": .25,
    "private_driving_eligibility_probability": .72,
    "companions_probability": .48,
    "additional_companion_poisson_mean": .60,
    "private_report_probability": .28,
    "origin_profile_disclosure_probability": .16,
    "additional_domain_coverage_probability": .35,
    "post_scene_probability_given_eligible_memory": .22,
    "comment_memory_probability_given_known_event": .28,
    "spontaneous_comment_memory_probability": .025,
    "memory_lag_half_life_days": 240.0,
    "event_status_weights": {"completed": .70, "planned": .20, "cancelled": .10},
    "disclosure_weights": {"attitude_only": .55, "one_fragment": .35, "substantive_fragment": .10},
}
DOMAIN_ATOMS = {
    "摄影": ["光线方向与反差", "快门与运动模糊", "构图取舍"],
    "健身": ["常见动作姿势", "负重与动作稳定性", "热身和休息安排"],
    "烘焙": ["搅拌状态", "温度时间变化", "常见配料作用"],
    "骑行": ["骑行准备", "简单车辆调整", "路线与体力分配"],
    "游戏": ["常见操作机制", "团队配合", "资源分配"],
    "园艺": ["浇水与土壤状态", "光照需求", "常见养护步骤"],
    "音乐": ["演奏或节奏常识", "音色与风格偏好", "练习片段"],
    "篮球": ["基础动作", "场上配合", "投篮与运球常识"],
    "手工": ["材料选择", "组装步骤", "简单工具使用"],
    "徒步": ["路线准备", "装备使用", "行程节奏"],
    "日常饮食": ["一般食材处理", "烹饪步骤", "口味差异"],
    "工作学习": ["常见任务组织", "材料整理", "协作反馈"],
    "车辆使用": ["日常驾驶操作", "常见用车现象", "车辆功能使用"],
}
DOMAIN_OPERATIONAL_SCOPE = {
    "摄影": "实际尝试拍摄并选择参数或构图；不要求专业设备",
    "健身": "亲自尝试力量或体能练习；不要求长期训练",
    "烘焙": "实际制作烘焙食品；不等于观看制作视频",
    "骑行": "实际骑乘自行车；不要求竞技或长途",
    "游戏": "实际参与游戏；不等于仅观看直播",
    "园艺": "实际照料植物；不等于仅欣赏照片",
    "音乐": "主动演奏、演唱或节奏练习；单纯听歌另计兴趣",
    "篮球": "实际打球或练习基本动作；不等于仅观赛",
    "手工": "实际使用材料完成手工步骤；不要求成品熟练",
    "徒步": "有目的地进行徒步活动；不等于所有日常步行",
    "日常饮食": "亲自准备或烹饪食物；不等于仅吃过某食物",
    "工作学习": "实际组织、整理或协作完成任务；不指定学历和职业",
    "车辆使用": "实际驾驶机动车；拥有车辆、乘车或看驾驶视频不等同",
}
COMPATIBLE_TOPICS = {
    "travel": {"摄影", "徒步", "日常饮食", "音乐"},
    "vehicle_use": {"摄影", "工作学习", "日常饮食"},
    "home_visit": {"日常饮食", "摄影", "园艺"},
    "relocation": {"日常饮食", "工作学习", "手工"},
    "school_memory": {"工作学习", "摄影", "篮球", "音乐"},
    "co_residence_memory": {"日常饮食", "烘焙", "游戏", "园艺", "手工"},
    "work_collaboration": {"工作学习", "摄影", "手工"},
}


def rng_for(*parts: object, seed: str) -> random.Random:
    if not isinstance(seed,str) or not seed:
        raise ValueError("Inject a private seed; no study seed is embedded in public code")
    raw = ":".join(map(str, (seed,) + parts)).encode()
    return random.Random(int(hashlib.sha256(raw).hexdigest(), 16))


def canonical_hash(obj: object) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def poisson(rng: random.Random, mean: float) -> int:
    threshold, product, n = math.exp(-mean), 1.0, 0
    while product > threshold:
        product *= rng.random()
        n += 1
    return n - 1


def random_day(rng: random.Random, start: date, end: date) -> date:
    if start > end:
        raise ValueError("Empty event time interval")
    return start + timedelta(days=rng.randrange((end-start).days+1))


def birthday_at_age(profile: dict, years: int) -> date:
    d = date.fromisoformat(profile["birth_date"])
    return date(d.year+years, d.month, min(d.day, 28) if d.month == 2 else d.day)


def related(world: dict, a: str, b: str, when: str) -> bool:
    return any(r["source_id"] == a and r["target_id"] == b and r["start_at"] <= when for r in world["typed_relations"])


def known_group(world: dict, candidates: list[str], rng: random.Random, when: str,
                maximum: int, initial: list[str] | None = None) -> list[str]:
    """No shared private event may quietly create a new frozen acquaintance edge."""
    members = list(initial or [])
    pool = [a for a in candidates if a not in members]
    rng.shuffle(pool)
    for a in pool:
        if len(members) >= maximum:
            break
        if all(related(world, a, b, when) and related(world, b, a, when) for b in members):
            members.append(a)
    return members


def time_spec(rng: random.Random, snapshot: date, earliest: date, duration: int = 1) -> dict:
    weights = PARAMETERS["event_status_weights"]
    status = rng.choices(list(weights), list(weights.values()), k=1)[0]
    if status == "planned":
        begin = snapshot + timedelta(days=rng.randint(7, 100))
        decision = max(earliest, snapshot - timedelta(days=rng.randint(0, 45)))
        cancel = None
    else:
        begin = random_day(rng, earliest, snapshot-timedelta(days=duration))
        decision = max(earliest, begin - timedelta(days=rng.randint(1, 35)))
        cancel = (begin-timedelta(days=rng.randint(0, min(7, (begin-decision).days)))).isoformat() if status == "cancelled" else None
    end = begin + timedelta(days=duration)
    return {"status": status, "decision_at": decision.isoformat(), "planned_start_at": begin.isoformat(),
        "planned_end_at": end.isoformat(), "actual_start_at": begin.isoformat() if status == "completed" else None,
        "actual_end_at": end.isoformat() if status == "completed" else None, "cancelled_at": cancel}


def make_domain_states(world: dict, *, seed: str) -> list[dict]:
    """Finite prospective truth coverage; unlisted domains stay undetermined."""
    records = []
    for p in world["actors_private_seed"]:
        aid = p["actor_id"]
        rng = rng_for(world["world_id"], aid, "domain-state",seed=seed)
        habit = p.get("habit", {})
        covered = {p.get("interest"), p.get("practice"), p.get("skill"), habit.get("activity")} - {None}
        remaining = sorted(set(DOMAIN_ATOMS)-covered)
        if remaining and rng.random() < PARAMETERS["additional_domain_coverage_probability"]:
            covered.add(rng.choice(remaining))
        for domain in sorted(covered):
            dr = rng_for(world["world_id"], aid, domain, "domain-values",seed=seed)
            practiced = domain in {p.get("practice"), p.get("skill"), habit.get("activity")}
            practice = "repeated" if domain == habit.get("activity") and habit.get("frequency") == "经常" else "some" if practiced else dr.choice(["none", "none", "some"])
            if domain == p.get("skill"):
                familiarity = "informed"
            elif practice != "none":
                familiarity = dr.choice(["basic", "basic", "informed"])
            else:
                familiarity = dr.choices(["unfamiliar", "basic", "informed"], [.20, .60, .20], k=1)[0]
            knowledge_source = "own_practice_and_public_material" if practice != "none" else "public_material_or_observation"
            atoms = DOMAIN_ATOMS.get(domain, ["一般领域常识"])
            known_atoms = dr.sample(atoms, min(len(atoms), 2 if familiarity == "informed" else 0 if familiarity == "unfamiliar" else 1))
            records.append({"actor_id": aid, "domain": domain, "familiarity": familiarity,
                "practice": practice, "competence": "basic_task_capability" if domain == p.get("skill") else "undetermined",
                "interest": True if domain == p.get("interest") else None,
                "habit": copy.deepcopy(habit) if domain == habit.get("activity") else None,
                "valid_from": max(birthday_at_age(p, 18), date(2023, 7, 1)).isoformat(),
                "valid_until": None, "knowledge_atoms": known_atoms, "knowledge_source": knowledge_source,
                "practice_definition": DOMAIN_OPERATIONAL_SCOPE.get(domain),
                "practice_time_scope": "Ever personally practised by a queried date within the stated validity interval; none is a defined state only for this covered domain",
                "scope": "Coarse predeclared domain state; not exhaustive possession of every specific technical fact"})
    return records


def fixed_place_records(world: dict, aid: str) -> list[dict]:
    p = next(p for p in world["actors_private_seed"] if p["actor_id"] == aid)
    records = [dict(s, basis_kind="school") for s in p.get("school_history", [])
               if s.get("study_mode", "full_time") not in {"remote", "online"}]
    records += [dict(w, basis_kind="work") for w in p.get("work_history", [])
                if w.get("location_mode") == "on_site"]
    records += [dict(c, basis_kind="co_residence") for c in world["private_contexts"]
                if c["kind"] == "co_residence" and aid in c["member_ids"]]
    records += [dict(h, basis_kind="residence_history") for h in p.get("residence_history", [])
                if h.get("region") and h.get("start_at")]
    return records


def migration_interval(world: dict, aid: str, snapshot: date) -> tuple[date, date] | None:
    """Find a historical move interval compatible with explicit location records."""
    p = next(p for p in world["actors_private_seed"] if p["actor_id"] == aid)
    destination = p["residence_coarse"]
    lower = max(birthday_at_age(p, 18), date(2017, 1, 1))
    upper = snapshot - timedelta(days=30)
    for c in fixed_place_records(world, aid):
        if c.get("region") == destination and c.get("end_at") is None:
            upper = min(upper, date.fromisoformat(c["start_at"]))
        elif c.get("region") != destination:
            if c.get("end_at") is None:
                return None
            lower = max(lower, date.fromisoformat(c["end_at"])+timedelta(days=1))
    return (lower, upper) if lower <= upper else None


def build_private_agenda(world: dict, *, seed: str) -> dict:
    if {"targets", "prediction_scores", "gold", "selected_method"} & set(world):
        raise ValueError("Life agenda must be constructed without target/gold/prediction inputs")
    wid = world["world_id"]
    if wid in PROTECTED_WORLDS:
        raise ValueError("Existing authored development worlds cannot be retrospectively augmented")
    snapshot = date.fromisoformat(world["reference_date"])
    pm = {p["actor_id"]: p for p in world["actors_private_seed"]}
    actors = sorted(pm)
    events, skipped, vehicles, receipts, profile_additions = [], [], [], [], []
    domain_states = make_domain_states(world,seed=seed)
    can_drive = {a: rng_for(wid, a, "driving-background",seed=seed).random() < PARAMETERS["private_driving_eligibility_probability"] for a in actors}
    for a in actors:
        r = rng_for(wid, a, "vehicle-state",seed=seed)
        if r.random() < PARAMETERS["vehicle_ownership_probability"]:
            vehicles.append({"id": f"vehicle:{a}", "model": r.choice(VEHICLE_MODELS), "owner_id": a,
                "ownership_kind": "personal", "acquired_at": random_day(r, birthday_at_age(pm[a], 18), snapshot-timedelta(days=45)).isoformat(),
                "owned_as_of": snapshot.isoformat(), "usual_driver_id": None})
        if rng_for(wid, a, "origin-profile-disclosure",seed=seed).random() < PARAMETERS["origin_profile_disclosure_probability"]:
            profile_additions.append({"actor_id": a, "field": "self_declared_hometown", "value": pm[a]["origin_region"],
                "source_type": "self_declared", "observed_at": snapshot.isoformat(),
                "semantics": "self-identified childhood home; not birthplace, lineage origin, residence or IP"})
    vehicles.append({"id": "vehicle:rental", "model": rng_for(wid, "rental-model",seed=seed).choice(VEHICLE_MODELS),
        "owner_id": None, "ownership_kind": "rental_company", "acquired_at": "2017-01-01", "owned_as_of": snapshot.isoformat(), "usual_driver_id": None})

    reservations = defaultdict(list)

    def add_event(kind: str, focal: str, timing: dict, roles: dict, facts: dict, basis: list[str] | None = None) -> None:
        # Date-level feasibility only; it does not assert that ordinary work or
        # study excludes leave, weekends, or every short personal journey.
        physical = set(roles) if facts.get("interaction_mode") != "remote" else set()
        if kind == "vehicle_use":
            physical = {a for a, rr in roles.items() if {"driver", "passenger"} & set(rr)}
        if timing["status"] == "completed":
            begin, end = timing["actual_start_at"], timing["actual_end_at"]
            conflict = any(begin <= previous_end and previous_start <= end
                           for a in physical for previous_start, previous_end in reservations[a])
            if conflict:
                skipped.append({"actor_id": focal, "kind": kind, "reason": "Conflicting predeclared physical event interval; no resampling for public usefulness"})
                return
            for a in physical:
                reservations[a].append((begin, end))
        eid = f"le{len(events)+1:04}"
        event = {"id": eid, "event_type": kind, "focal_actor_id": focal, **timing,
            "intended_roles": roles, "actual_roles": copy.deepcopy(roles) if timing["status"] == "completed" else {},
            "facts": facts, "basis_context_ids": basis or [], "public_disclosure_required": False}
        events.append(event)

    for a in actors:
        p = pm[a]
        earliest = max(date(2024, 1, 1), birthday_at_age(p, 18))
        for kind, rate_key in [("travel", "travel_events_per_actor_per_window"), ("vehicle_use", "vehicle_use_events_per_actor_per_window"), ("home_visit", "home_visit_events_per_actor_per_window")]:
            r = rng_for(wid, a, kind,seed=seed)
            for _ in range(poisson(r, PARAMETERS[rate_key])):
                timing = time_spec(r, snapshot, earliest, r.randint(1, 5) if kind == "travel" else 1)
                decision = timing["decision_at"]
                acquaintances = [b for b in actors if b != a and related(world, a, b, decision)]
                if kind == "travel":
                    destination = r.choice([x for x in REGIONS if x != p["residence_coarse"]])
                    roles = {a: ["traveler"]}
                    if acquaintances and r.random() < PARAMETERS["companions_probability"]:
                        n = min(len(acquaintances), 1+poisson(r, PARAMETERS["additional_companion_poisson_mean"]))
                        for b in known_group(world, acquaintances, r, decision, n+1, [a]):
                            roles[b] = ["traveler"]
                    add_event(kind, a, timing, roles, {"destination_region": destination, "purpose": r.choice(["短途休闲", "参加展览或演出", "拜访熟人", "户外活动"]), "photo_identity_not_automatically_public": True})
                elif kind == "vehicle_use":
                    possible_drivers = [b for b in [a]+acquaintances if can_drive[b]]
                    if not possible_drivers:
                        skipped.append({"actor_id": a, "kind": kind, "reason": "No defined driver in this event's known participants"});continue
                    driver = a if can_drive[a] and r.random() < .72 else r.choice(possible_drivers)
                    available = [v for v in vehicles if v["acquired_at"] <= decision and
                        (v["owner_id"] is None or v["owner_id"] == driver or
                         (v["owner_id"] in {a, *acquaintances} and related(world, v["owner_id"], driver, decision)))]
                    vehicle = r.choice(available)
                    roles = {driver: ["driver"]}
                    if a != driver: roles[a] = ["passenger"]
                    owner = vehicle["owner_id"]
                    mode = "own_vehicle" if owner == driver else "rental" if owner is None else "borrowed_vehicle"
                    if owner and owner != driver:
                        roles.setdefault(owner, []).append("lender")
                        roles[driver].append("borrower")
                    add_event(kind, a, timing, roles, {"vehicle_id": vehicle["id"], "vehicle_model": vehicle["model"], "owner_id": owner,
                        "driver_id": driver, "use_mode": mode, "lender_id": owner if mode == "borrowed_vehicle" else None,
                        "destination_region": r.choice(REGIONS), "one_event_does_not_imply_usual_driver": True})
                else:
                    family = [c for c in world["private_contexts"] if c["kind"] == "family" and a in c["member_ids"]]
                    ancestral = family and r.random() < .35
                    destination = r.choice(family)["family_origin_region"] if ancestral else p["origin_region"]
                    roles = {a: ["visitor"]}
                    add_event(kind, a, timing, roles, {"destination_region": destination,
                        "destination_meaning": "family_lineage_region" if ancestral else "self_identified_childhood_home",
                        "visit_does_not_establish_birthplace": True, "reason": "探望亲友或家庭事务"})
        r = rng_for(wid, a, "relocation",seed=seed)
        if p["origin_region"] != p["residence_coarse"] and r.random() < PARAMETERS["relocation_opportunity_probability"]:
            bounds = migration_interval(world, a, snapshot)
            if bounds is None:
                skipped.append({"actor_id": a, "kind": "relocation", "reason": "No unambiguous interval compatible with existing on-site residence/work constraints"})
            else:
                moved = random_day(r, *bounds)
                decision = max(birthday_at_age(p, 18), moved-timedelta(days=20))
                timing = {"status": "completed", "decision_at": decision.isoformat(), "planned_start_at": moved.isoformat(),
                    "planned_end_at": moved.isoformat(), "actual_start_at": moved.isoformat(), "actual_end_at": moved.isoformat(), "cancelled_at": None}
                previous = sorted((h for h in fixed_place_records(world, a) if h.get("end_at") and
                                   h["end_at"] < moved.isoformat() and h.get("region") != p["residence_coarse"]),
                                  key=lambda h:h["end_at"])
                # A missing prior address remains unknown; childhood home is
                # never silently substituted for the last place of residence.
                from_region = previous[-1]["region"] if previous else None
                add_event("relocation", a, timing, {a:["person_relocating"]}, {"from_region": from_region, "to_region": p["residence_coarse"],
                    "prior_place_basis": previous[-1].get("context_id", previous[-1].get("id")) if previous else None,
                    "reason": r.choice(["个人生活安排", "搬入新的住处", "家庭生活安排"]), "current_ip_not_used_as_move_destination": True})

    for c in world["private_contexts"]:
        kind = {"school":"school_memory", "co_residence":"co_residence_memory", "work":"work_collaboration"}.get(c["kind"])
        if kind is None: continue
        r = rng_for(wid, c["id"], "shared-context-episode",seed=seed)
        if r.random() >= PARAMETERS["shared_context_episode_probability"]: continue
        start = max(date.fromisoformat(c["start_at"]), max(birthday_at_age(pm[a],18) for a in c["member_ids"]))
        end = min(date.fromisoformat(c["end_at"] or snapshot.isoformat()), snapshot)
        if start>end:
            skipped.append({"context_id":c["id"],"kind":kind,"reason":"No adult event interval within context"});continue
        when = random_day(r,start,end)
        decision = max(start, when-timedelta(days=3)).isoformat()
        members = known_group(world, c["member_ids"], r, decision, min(len(c["member_ids"]),2+poisson(r,.5)))
        if len(members) < 2:
            skipped.append({"context_id":c["id"],"kind":kind,"reason":"No already-acquainted adult group at this private event time"});continue
        roles = {a:["participant"] for a in members}
        interaction = "remote" if kind == "work_collaboration" and any(c.get("member_work_modes", {}).get(a, {}).get("location_mode") != "on_site" for a in members) else "in_person"
        facts = {"context_kind":c["kind"], "region":c.get("region") if interaction == "in_person" else None,
            "organisation_region":c.get("region") if kind == "work_collaboration" else None, "school":c.get("school"),
            "interaction_mode":interaction,
            "activity":r.choice({"school_memory":["共同准备一次课程展示","一次校内活动"],"co_residence_memory":["一起整理搬运物品","共同布置住处"],"work_collaboration":["共同完成一次项目交接","协作准备一次演示或交付"]}[kind]),
            "historical_context_does_not_imply_current_role":True}
        timing={"status":"completed","decision_at":decision,"planned_start_at":when.isoformat(),"planned_end_at":when.isoformat(),"actual_start_at":when.isoformat(),"actual_end_at":when.isoformat(),"cancelled_at":None}
        add_event(kind,members[0],timing,roles,facts,[c["id"]])

    # Actual participants receive event-specific knowledge. Mere public exposure
    # will later grant only the text that was actually published, not this truth.
    def receipt(event, receiver, stage, when, route, payload, sender=None, source_receipts=None):
        item={"id":f"lk{len(receipts)+1:05}","event_id":event["id"],"receiver_id":receiver,"sender_id":sender,
            "stage":stage,"received_at":when,"route_type":route,
            "private_scene_id":f'private:{event["id"]}:{stage}' if route in {"direct_coordination","third_party_report"} else None,
            "channel":"个人安排/亲历" if sender is None else "私下协调或短消息",
            "payload":payload,"source_receipt_ids":source_receipts or []}
        receipts.append(item);return item
    for e in events:
        for aid,roles in e["intended_roles"].items():
            visible_facts={k:v for k,v in e["facts"].items() if v is not None and not isinstance(v,bool)}
            known_roles=copy.deepcopy(e["intended_roles"])
            if e["event_type"]=="vehicle_use":
                if not {"driver","passenger"} & set(roles):
                    visible_facts.pop("destination_region",None)
                    known_roles={a:rr for a,rr in known_roles.items() if a==aid or "driver" in rr}
                if e["facts"].get("owner_id")!=aid and "borrower" not in roles:
                    visible_facts.pop("owner_id",None)
                    visible_facts.pop("lender_id",None)
                    known_roles={a:[role for role in rr if role!="lender"] for a,rr in known_roles.items() if a==aid or {"driver","passenger"} & set(rr)}
            others=[a for a in e["intended_roles"] if a!=aid]
            sender=e["focal_actor_id"] if e["focal_actor_id"]!=aid else (others[0] if others else None)
            route="direct_coordination" if sender else "self_planning"
            common={"event_type":e["event_type"],"known_participant_roles":known_roles,"facts":visible_facts}
            receipt(e,aid,"planned",e["decision_at"],route,{**common,"status":"planned","own_intended_roles":roles,
                "planned_start_at":e["planned_start_at"],"planned_end_at":e["planned_end_at"]},sender)
            if e["status"]=="completed":
                # Lenders know the lending/return, not every detail of a trip.
                # Dates are coarse: completed knowledge is conservatively
                # available for public use from the following calendar day.
                available=(date.fromisoformat(e["actual_end_at"])+timedelta(days=1)).isoformat()
                receipt(e,aid,"completed",available,"self_participation",{**common,"status":"completed","own_actual_roles":roles,
                    "actual_start_at":e["actual_start_at"],"actual_end_at":e["actual_end_at"]})
            elif e["status"]=="cancelled":
                receipt(e,aid,"cancelled",e["cancelled_at"],route,{**common,"status":"cancelled","own_intended_roles":roles,
                    "planned_start_at":e["planned_start_at"],"cancelled_at":e["cancelled_at"]},sender)
        rr=rng_for(wid,e["id"],"private-report",seed=seed)
        if rr.random()<PARAMETERS["private_report_probability"]:
            sources=[x for x in receipts if x["event_id"]==e["id"]]
            src=rr.choice(sources)
            when=(date.fromisoformat(src["received_at"])+timedelta(days=rr.randint(0,5))).isoformat()
            outsiders=[a for a in actors if a not in e["intended_roles"] and related(world,a,src["receiver_id"],when)]
            if outsiders and when<=snapshot.isoformat():
                receiver=rr.choice(outsiders)
                payload={"event_type":e["event_type"],"status":src["payload"]["status"],"reported_actor":src["receiver_id"],
                    "reported_roles":src["payload"].get("own_actual_roles",src["payload"].get("own_intended_roles")),
                    "facts":{k:v for k,v in src["payload"]["facts"].items() if k in {"destination_region","vehicle_model","use_mode","school","region","activity","to_region","from_region"}}}
                payload.update({k:v for k,v in src["payload"].items() if k.endswith("_at")})
                receipt(e,receiver,src["stage"],when,"third_party_report",payload,src["receiver_id"],[src["id"]])

    # Vehicle practice is a prospective consequence of completed driving events,
    # not a label reconstructed from future wording.
    for a in actors:
        drove=[e for e in events if e["status"]=="completed" and "driver" in e["actual_roles"].get(a,[])]
        if drove:
            prior=next((x for x in domain_states if x["actor_id"]==a and x["domain"]=="车辆使用"),None)
            if prior is None:
                domain_states.append({"actor_id":a,"domain":"车辆使用","familiarity":"basic","practice":"some","competence":"undetermined","interest":None,"habit":None,
                    "valid_from":min(e["actual_start_at"] for e in drove),"valid_until":None,"knowledge_atoms":["日常驾驶操作"],"knowledge_source":"predeclared_completed_driving_events","basis_event_ids":[e["id"] for e in drove],"scope":"Driving experience only; no ownership or habitual-use inference"})
            elif prior["practice"]=="none":
                prior["prior_state"]=copy.deepcopy(prior)
                prior["prior_state"]["valid_until"]=min(e["actual_start_at"] for e in drove)
                prior["practice"]="some";prior["valid_from"]=min(e["actual_start_at"] for e in drove)
                if prior["familiarity"]=="unfamiliar":prior["familiarity"]="basic"
                prior["knowledge_atoms"]=sorted(set(prior["knowledge_atoms"]+["日常驾驶操作"]))
                prior["knowledge_source"]="prior_background_and_predeclared_completed_driving_events"
                prior["basis_event_ids"]=[e["id"] for e in drove]
    return {"version":VERSION,"seed_commitment":canonical_hash([VERSION,seed]),"world_id":wid,"snapshot_at":snapshot.isoformat(),"base_world_canonical_sha256":canonical_hash(world),
        "parameters":copy.deepcopy(PARAMETERS),"events":events,"information_receipts":receipts,"vehicles":vehicles,
        "driving_event_eligibility":can_drive,"domain_states":domain_states,"public_profile_additions":profile_additions,"skipped_opportunities":skipped,
        "truth_scope":{"closed_attributes":["predeclared domain familiarity/practice at their stated time","agenda event actual participation and completion status","managed vehicle ownership and specific-event driver/passenger/lender/borrower","pre-existing base personal attributes"],
            "open_support_only":["unlisted narrow technical knowledge","unlisted temporary preferences","unmanaged incidental acts","events absent from the managed agenda","ownership of unmanaged vehicles"],
            "unlisted_means":"undetermined, never false","driving_eligibility_is_not_practice_truth":"Eligibility only selects who is available to drive in a new event; false does not assert never having driven"},
        "no_targets":True,"no_prediction_inputs":True,"public_disclosure_required":False}


def latest_receipts(agenda:dict, actor_id:str, when:str)->dict:
    found={}
    for r in agenda["information_receipts"]:
        if r["receiver_id"]==actor_id and r["received_at"]<=when:
            old=found.get(r["event_id"])
            if old is None or (r["received_at"],r["id"])>(old["received_at"],old["id"]):found[r["event_id"]]=r
    return found


def bind_agenda_to_schedule(agenda:dict,schedule:dict,exposures:list[dict], *, seed:str)->dict:
    assert agenda["world_id"]==schedule["world_id"]
    assert agenda["seed_commitment"]==canonical_hash([VERSION,seed]),"Binding must use the agenda seed"
    wid=agenda["world_id"];events={e["id"]:e for e in agenda["events"]}
    er={e["receipt_id"]:e for e in exposures};posts=[];comments=[]
    for p in schedule["post_slots"]:
        candidates=[];weights=[]
        known=latest_receipts(agenda,p["author_id"],p["date"])
        for eid,r in known.items():
            e=events[eid]
            if p.get("topic") not in COMPATIBLE_TOPICS[e["event_type"]]:continue
            lag=max(0,(date.fromisoformat(p["date"])-date.fromisoformat(r["received_at"])).days)
            candidates.append(r);weights.append(math.exp(-math.log(2)*lag/PARAMETERS["memory_lag_half_life_days"]))
        rng=rng_for(wid,p["id"],"post-event-scene",seed=seed)
        chosen=None
        if candidates and rng.random()<PARAMETERS["post_scene_probability_given_eligible_memory"]:
            chosen=rng.choices(candidates,weights,k=1)[0]
            dw=PARAMETERS["disclosure_weights"]
            posts.append({"post_id":p["id"],"author_id":p["author_id"],"event_id":chosen["event_id"],"receipt_id":chosen["id"],
                "knowledge_payload":copy.deepcopy(chosen["payload"]),"disclosure_intent":rng.choices(list(dw),list(dw.values()),k=1)[0],
                "instruction":"A natural communicative occasion; disclose no more than this actor's knowledge. An attitude-only caption/media may reveal no profile fact. Never print private event IDs."})
        for c in p["comment_slots"]:
            if c["suggested_author"]!=p["author_id"]:
                ev=er[c["view_receipt_id"]]
                assert ev["viewed"] and ev["observed_before_snapshot"] and ev["observed_at"]<=c["timestamp"]
            cr=rng_for(wid,p["id"],c["slot"],"comment-event-scene",seed=seed)
            ck=latest_receipts(agenda,c["suggested_author"],c["date"])
            eligible=[ck[chosen["event_id"]]] if chosen and chosen["event_id"] in ck else []
            probability=PARAMETERS["comment_memory_probability_given_known_event"]
            if not eligible and ck:
                eligible=[r for eid,r in ck.items() if p.get("topic") in COMPATIBLE_TOPICS[events[eid]["event_type"]]]
                probability=PARAMETERS["spontaneous_comment_memory_probability"]
            if eligible and cr.random()<probability:
                receipt=cr.choice(eligible)
                comments.append({"source_id":f'{p["id"]}_c{c["slot"]:02}',"post_id":p["id"],"author_id":c["suggested_author"],
                    "event_id":receipt["event_id"],"receipt_id":receipt["id"],"knowledge_payload":copy.deepcopy(receipt["payload"]),
                    "instruction":"A brief reaction, question or shared-memory fragment is permitted. No forced identity label or completed-event claim beyond this payload."})
    disclosed={x["event_id"] for x in posts+comments}
    by_event=defaultdict(set)
    for x in posts+comments:by_event[x["event_id"]].add(x["author_id"])
    return {"version":VERSION,"world_id":wid,"agenda_sha256":canonical_hash(agenda),"schedule_sha256":canonical_hash(schedule),
        "post_scene_bindings":posts,"comment_memory_bindings":comments,
        "coverage":{"latent_events":len(events),"events_with_a_communicative_opportunity":len(disclosed),"silent_events":len(events)-len(disclosed),
            "events_with_multiple_speakers":sum(len(v)>1 for v in by_event.values()),"post_bindings":len(posts),"comment_bindings":len(comments)},
        "not_guaranteed":["any specific target appears","a bound scene produces recoverable facts","two references are publicly identifiable as one event","any method outperforms another"]}


def query_domain_truth(agenda:dict,actor_id:str,domain:str,facet:str,as_of:str|None=None)->dict:
    if facet not in {"familiarity","practice","competence","interest","habit"}:
        return {"status":"undetermined","value":None}
    when=as_of or agenda["snapshot_at"]
    for r in agenda["domain_states"]:
        if r["actor_id"]==actor_id and r["domain"]==domain:
            if r.get("prior_state") and r["prior_state"]["valid_from"]<=when<r["prior_state"]["valid_until"]:
                r=r["prior_state"]
            if r["valid_from"]>when or r.get("valid_until") and r["valid_until"]<=when:return {"status":"undetermined","value":None}
            value=r.get(facet)
            return {"status":"undetermined","value":None} if value is None or value=="undetermined" else {"status":"defined","value":value}
    return {"status":"undetermined","value":None}


def validate_agenda(world:dict,agenda:dict,schedule:dict|None=None,bindings:dict|None=None)->dict:
    """Mechanical invariants; this is not a semantic or real-platform audit."""
    if canonical_hash(world)!=agenda["base_world_canonical_sha256"]:
        raise ValueError("Base world differs from the frozen agenda input")
    actors={a["actor_id"]:a for a in world["actors_private_seed"]}
    events={e["id"]:e for e in agenda["events"]}
    receipts={r["id"]:r for r in agenda["information_receipts"]}
    vehicles={v["id"]:v for v in agenda["vehicles"]}
    assert len(events)==len(agenda["events"]) and len(receipts)==len(agenda["information_receipts"])
    assert agenda["no_targets"] and agenda["no_prediction_inputs"] and not agenda["public_disclosure_required"]
    for e in events.values():
        assert e["status"] in {"completed","planned","cancelled"}
        assert e["decision_at"]<=e["planned_start_at"]<=e["planned_end_at"]
        assert not e["public_disclosure_required"] and set(e["intended_roles"])<=set(actors)
        if e["status"]=="completed":
            assert e["actual_roles"]==e["intended_roles"]
            assert e["decision_at"]<=e["actual_start_at"]<=e["actual_end_at"]<=agenda["snapshot_at"]
        else:
            assert not e["actual_roles"] and e["actual_start_at"] is None and e["actual_end_at"] is None
        if e["status"]=="cancelled":assert e["decision_at"]<=e["cancelled_at"]<=e["planned_start_at"]
        if e["status"]=="planned":assert e["planned_start_at"]>agenda["snapshot_at"]
        for a in e["intended_roles"]:
            assert birthday_at_age(actors[a],18).isoformat()<=e["decision_at"]
            for b in e["intended_roles"]:
                if a!=b:assert related(world,a,b,e["decision_at"]),"Event would silently create a new acquaintance"
        for cid in e["basis_context_ids"]:
            c=next(c for c in world["private_contexts"] if c["id"]==cid)
            assert set(e["intended_roles"])<=set(c["member_ids"])
            assert c["start_at"]<=e["decision_at"]<=e["actual_start_at"]<=(c["end_at"] or agenda["snapshot_at"])
        if e["event_type"]=="vehicle_use":
            facts=e["facts"];v=vehicles[facts["vehicle_id"]];d=facts["driver_id"]
            assert v["owner_id"]==facts["owner_id"] and v["acquired_at"]<=e["decision_at"]
            assert "driver" in e["intended_roles"][d] and agenda["driving_event_eligibility"][d]
            if facts["use_mode"]=="borrowed_vehicle":
                assert v["owner_id"]!=d and "borrower" in e["intended_roles"][d]
                assert "lender" in e["intended_roles"][v["owner_id"]]
            if facts["use_mode"]=="own_vehicle":assert v["owner_id"]==d
            if facts["use_mode"]=="rental":assert v["owner_id"] is None
        if e["event_type"]=="relocation":
            assert e["facts"]["to_region"]==actors[e["focal_actor_id"]]["residence_coarse"]
            assert e["facts"]["from_region"]!=e["facts"]["to_region"]
            bounds=migration_interval(world,e["focal_actor_id"],date.fromisoformat(agenda["snapshot_at"]))
            assert bounds and bounds[0].isoformat()<=e["actual_start_at"]<=bounds[1].isoformat()
        if e["facts"].get("interaction_mode")=="remote":assert e["facts"].get("region") is None
    for r in receipts.values():
        e=events[r["event_id"]]
        assert r["receiver_id"] in actors and r["stage"]==r["payload"]["status"]
        assert r["payload"]["event_type"]==e["event_type"]
        assert e["decision_at"]<=r["received_at"]
        if r["stage"]=="completed":assert e["status"]=="completed" and e["actual_end_at"]<r["received_at"]
        if r["stage"]=="cancelled":assert e["status"]=="cancelled" and e["cancelled_at"]<=r["received_at"]
        if r["route_type"] in {"direct_coordination","third_party_report"}:
            assert r["sender_id"] and r["private_scene_id"]
            assert related(world,r["receiver_id"],r["sender_id"],r["received_at"])
        if r["route_type"]=="self_participation":assert r["receiver_id"] in e["actual_roles"]
        if r["route_type"]=="self_planning":assert r["receiver_id"] in e["intended_roles"]
        if r["route_type"]=="third_party_report":
            assert len(r["source_receipt_ids"])==1
            source=receipts[r["source_receipt_ids"][0]]
            assert source["event_id"]==e["id"] and source["receiver_id"]==r["sender_id"]
            assert source["received_at"]<=r["received_at"] and source["stage"]==r["stage"]
            assert r["payload"]["reported_actor"]==source["receiver_id"]
            assert r["payload"]["reported_roles"]==source["payload"].get("own_actual_roles",source["payload"].get("own_intended_roles"))
            assert all(source["payload"]["facts"].get(k)==v for k,v in r["payload"]["facts"].items())
        else:
            assert not r["source_receipt_ids"]
            own=e["intended_roles"][r["receiver_id"]]
            assert r["payload"].get("own_actual_roles",r["payload"].get("own_intended_roles"))==own
            for a,known in r["payload"]["known_participant_roles"].items():
                assert a in e["intended_roles"] and set(known)<=set(e["intended_roles"][a])
            if "lender" in own and not {"driver","passenger"}&set(own):
                assert "destination_region" not in r["payload"]["facts"]
    domain_keys=set()
    for state in agenda["domain_states"]:
        key=(state["actor_id"],state["domain"])
        assert key not in domain_keys;domain_keys.add(key)
        assert state["familiarity"] in {"unfamiliar","basic","informed"}
        assert state["practice"] in {"none","some","repeated"}
        assert state["competence"] in {"basic_task_capability","undetermined"}
        assert state["knowledge_atoms"] or state["familiarity"]=="unfamiliar"
        if state["practice"]!="none":assert state["familiarity"]!="unfamiliar"
    for addition in agenda["public_profile_additions"]:
        assert addition["field"]=="self_declared_hometown"
        assert addition["value"]==actors[addition["actor_id"]]["origin_region"]
    binding_count=0
    if bindings is not None:
        assert schedule is not None and bindings["agenda_sha256"]==canonical_hash(agenda)
        assert bindings["schedule_sha256"]==canonical_hash(schedule)
        source_slots={}
        for p in schedule["post_slots"]:
            source_slots[p["id"]]=(p["author_id"],p["date"])
            for c in p["comment_slots"]:source_slots[f'{p["id"]}_c{c["slot"]:02}']=(c["suggested_author"],c["date"])
        for b in bindings["post_scene_bindings"]+bindings["comment_memory_bindings"]:
            sid=b.get("source_id",b["post_id"]);a,when=source_slots[sid];r=receipts[b["receipt_id"]]
            assert b["author_id"]==a==r["receiver_id"] and r["received_at"]<=when
            assert b["event_id"]==r["event_id"] and b["knowledge_payload"]==r["payload"]
            binding_count+=1
    return {"status":"passed","events":len(events),"information_receipts":len(receipts),
            "covered_actor_domains":len(domain_keys),"checked_scene_bindings":binding_count,
            "scope":"Mechanical chronology, ownership, fixed acquaintance and source-provenance invariants; no language realism or prediction test"}


def legacy_plan_fragments(agenda:dict)->dict:
    """Adapter for future author_io plans; does not edit any existing plan."""
    episodes=[];receipts=[]
    for e in agenda["events"]:
        episodes.append({"id":e["id"],"start_at":e["actual_start_at"] or e["planned_start_at"],
            "end_at":e["actual_end_at"] or e["planned_end_at"],"status":e["status"],
            "participant_roles":e["intended_roles"],"description":json.dumps(e["facts"],ensure_ascii=False),
            "actual_participant_roles":e["actual_roles"],"generated_agenda_version":VERSION})
    for r in agenda["information_receipts"]:
        receipts.append({"id":r["id"],"receiver_id":r["receiver_id"],"sender_id":r["sender_id"],
            "route_type":"background_knowledge" if r["route_type"]=="self_planning" else r["route_type"],
            "knowledge_basis":r["route_type"],"episode_id":r["event_id"],"private_scene_id":r["private_scene_id"],
            "channel":r["channel"],"received_at":r["received_at"],"payload":json.dumps(r["payload"],ensure_ascii=False),
            "source_ids":[],"source_receipt_ids":r["source_receipt_ids"]})
    for i,s in enumerate(agenda["domain_states"],1):
        for suffix,state in [("",s),("_prior",s.get("prior_state"))]:
            if state is None:continue
            payload={k:v for k,v in state.items() if k!="prior_state"}
            receipts.append({"id":f"ld{i:04}{suffix}","receiver_id":state["actor_id"],"sender_id":None,
                "route_type":"background_knowledge","knowledge_basis":"predeclared_domain_state","episode_id":None,
                "channel":"私有领域背景","received_at":state["valid_from"],"valid_until":state.get("valid_until"),
                "payload":json.dumps(payload,ensure_ascii=False),"source_ids":[]})
    return {"episodes":episodes,"information_receipts":receipts,"contact_transitions":[],
        "agenda_version":VERSION,"agenda_sha256":canonical_hash(agenda)}


def author_packet(agenda:dict,bindings:dict,schedule:dict)->dict:
    """One private supplement, without targets/scores or any generated language."""
    assert agenda["world_id"]==bindings["world_id"]==schedule["world_id"]
    assert bindings["agenda_sha256"]==canonical_hash(agenda) and bindings["schedule_sha256"]==canonical_hash(schedule)
    return {"version":VERSION,"world_id":agenda["world_id"],"private":True,
        "domain_states":copy.deepcopy(agenda["domain_states"]),
        "public_profile_additions":copy.deepcopy(agenda["public_profile_additions"]),
        "post_scene_bindings":copy.deepcopy(bindings["post_scene_bindings"]),
        "comment_memory_bindings":copy.deepcopy(bindings["comment_memory_bindings"]),
        "plan_fragments":legacy_plan_fragments(agenda),
        "constraints":["Keep all existing slots, authors, dates, reply parents and exposure unchanged",
            "A bound scene allows a short expression; it does not require disclosure of every payload item",
            "Unbound technical corrections need an active declared knowledge atom or an explicit visible public source",
            "Common questions, reactions, uncertainty and everyday nontechnical advice remain allowed without domain experience",
            "Do not invent additional scoped travel/vehicle/move/historical-institution events after this freeze",
            "An expired planned report is an old plan, never automatic evidence of completion or continued non-completion",
            "Unbound everyday incidental details remain outside closed latent-truth scoring",
            "No event IDs, relationship labels, private knowledge receipts or truth statuses enter public records"]}


def attach_public_profile_additions(public:dict,agenda:dict)->dict:
    """Future compile adapter; preserves all posts/comments and base metadata."""
    assert public["world_id"]==agenda["world_id"] and public["world_id"] not in PROTECTED_WORLDS
    result=copy.deepcopy(public);actors={a["id"]:a for a in result["actors"]}
    for item in agenda["public_profile_additions"]:
        fields=actors[item["actor_id"]].setdefault("profile_fields",[])
        assert not any(f["field"]==item["field"] for f in fields),"Do not overwrite existing public metadata"
        fields.append({k:item[k] for k in ["field","value","source_type","observed_at"]})
    return result


def validate_imported_receipt_uses(rows:list[dict],agenda:dict,schedule:dict)->dict:
    """Future text compilation gate for receipt timing, including expired states.

    Extra author-declared public-read receipts remain the base compiler's job;
    this function does not pretend to validate textual meaning or attribution.
    """
    receipts={r["id"]:r for r in legacy_plan_fragments(agenda)["information_receipts"]}
    slots={p["id"]:p for p in schedule["post_slots"]};uses=0;historical_scope_checks=[]
    for row in rows:
        slot=slots[row["id"]]
        utterances=[(slot["author_id"],slot["date"],row.get("uses",[]))]
        assert len(row["comments"])==len(slot["comment_slots"])
        for written,c in zip(row["comments"],slot["comment_slots"]):
            assert written[0]==c["suggested_author"] and written[1]==c["reply_to_slot"]
            utterances.append((c["suggested_author"],c["date"],written[3]))
        for actor,when,ids in utterances:
            for rid in ids:
                if rid not in receipts:continue
                receipt=receipts[rid]
                assert receipt["receiver_id"]==actor and receipt["received_at"]<=when
                if receipt.get("valid_until") and when>=receipt["valid_until"]:
                    historical_scope_checks.append({"post_id":row["id"],"receipt_id":rid,
                        "required_check":"A later post may describe the old state, but may not present it as current; inspect the actual temporal wording"})
                uses+=1
    return {"status":"passed","imported_receipt_uses":uses,
            "historical_scope_checks":historical_scope_checks,
            "scope":"Known supplement receipt ownership and temporal validity; semantic output audit remains separate"}


def protocol()->dict:
    return {"version":VERSION,"seed_policy":"Explicit private seed injection; public source contains no study seed; use high-entropy private per-world registry and publish only commitments until release","parameters":PARAMETERS,
        "amendment_basis":"Coverage gap discovered during V8.1 development. Existing authored/predicted w01-w04 remain unchanged; this is prospective only for unopened worlds.",
        "distribution_status":"A new documented generating distribution, not the original V8.1 preregistration.",
        "chronological_order":["unchanged base biographies/typed histories/exposure opportunities","independent latent life events and finite domain states","specific knowledge receipts","probabilistic scene-to-opportunity binding","freeze sidecars before language","natural-language authoring without targets or scores and language seal","hash-based target selection under the existing protocol","public-only support annotation and independent latent-truth alignment","prediction under the separately frozen experiment protocol"],
        "main_vs_diagnostic":{"main":"Natural opportunity process; no minimum event/relation-route recovery quota and no rejection sampling by targets/scores.",
            "diagnostic":"Separately labelled controlled mechanism cases may guarantee role/time/ownership contrasts; never pool them into the main natural-language score."},
        "non_interference":["No edits to base role/network/age/exposure parameters","No edits to base post/comment counts, authors, reply parents or timestamps","No reopening w01-w04","No metadata copied between relatives","No generated targets/gold/predictions"],
        "scope":"Mechanism implementation and mechanical fixture checks only until future world sidecars and their language are actually instantiated/audited.",
        "truth_query_facets":["familiarity","practice","competence","interest","habit"],
        "domain_operational_scope":DOMAIN_OPERATIONAL_SCOPE,
        "limitations":["Rates are explicit design assumptions, not estimated platform prevalence","Binding a scene is not proof of public identifiability","No full-biography truth guarantee outside the predeclared coverage","Knowledge payloads constrain author output but do not isolate an LLM author's cognition","Keeping current slots means this supplement tests memory disclosure, not event-caused changes to posting activity"]}


def new_json(path:Path,value:object)->None:
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf-8") as h:json.dump(value,h,ensure_ascii=False,indent=2);h.write("\n")


def main()->None:
    parser=argparse.ArgumentParser();parser.add_argument("--base-world",type=Path,required=True)
    parser.add_argument("--schedule",type=Path,required=True);parser.add_argument("--exposures",type=Path,required=True)
    parser.add_argument("--outdir",type=Path,required=True)
    parser.add_argument("--seed-file",type=Path,required=True,help="Private per-world seed file; never publish this file")
    args=parser.parse_args()
    seed=args.seed_file.read_text().strip()
    world=json.loads(args.base_world.read_text());schedule=json.loads(args.schedule.read_text());exposures=json.loads(args.exposures.read_text())
    if world["world_id"] in PROTECTED_WORLDS:raise ValueError("Existing V8.1 development worlds are protected; no retrospective augmentation")
    agenda=build_private_agenda(world,seed=seed);bindings=bind_agenda_to_schedule(agenda,schedule,exposures,seed=seed)
    validation=validate_agenda(world,agenda,schedule,bindings)
    new_json(args.outdir/"private_life_agenda.json",agenda);new_json(args.outdir/"private_scene_bindings.json",bindings)
    new_json(args.outdir/"private_author_supplement.json",author_packet(agenda,bindings,schedule))
    new_json(args.outdir/"mechanical_validation.json",validation)
    new_json(args.outdir/"agenda_freeze.json",{"version":VERSION,"frozen_at_utc":datetime.now(timezone.utc).isoformat(),
        "input_files":{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [args.base_world,args.schedule,args.exposures]},
        "implementation_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "protocol_sha256":canonical_hash(protocol()),"agenda_sha256":canonical_hash(agenda),"bindings_sha256":canonical_hash(bindings),
        "targets_selected":False,"language_authored":False,"models_run":False})
    print(json.dumps({"world_id":world["world_id"],"coverage":bindings["coverage"]},ensure_ascii=False))


if __name__=="__main__":main()
