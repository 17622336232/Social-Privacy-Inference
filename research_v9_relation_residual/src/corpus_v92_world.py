"""Isolated V9.2 life-history, knowledge and publication-opportunity generator.

Creates private metadata only. No natural-language record, target or model
prediction is generated. Distinct RNG streams keep public identity permutation
independent of life histories and relation/exposure construction.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import math
import random

from corpus_common import active, digest
from corpus_world import ROLE_STRENGTH
from corpus_v92_config import (VERSION, SCHEMA, CITIES, CREDENTIALS, CREDENTIAL_RANK,
    NOT_APPLICABLE, ORGANIZATIONS, TOPICS, SURNAMES, GIVEN, PERSONAL_ROLES,
    FIELDS, SHARED_CONTEXT_FIELDS, config as checked_config, school_name)


def dt(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def iso(value):
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def stamp(year, month=1, day=1):
    return f"{year:04d}-{month:02d}-{day:02d}T00:00:00Z"


def rng_for(seed, allocation, namespace):
    value = hashlib.sha256((str(seed)+"\0"+allocation+"\0"+namespace).encode()).digest()
    return random.Random(int.from_bytes(value, "big"))


def choose(rng, items, weights=None):
    return rng.choice(items) if weights is None else rng.choices(items, weights=weights, k=1)[0]


def overlap(start1, end1, start2, end2):
    start = max(start1, start2)
    ends = [v for v in (end1, end2) if v is not None]
    end = min(ends) if ends else None
    return (start, end) if end is None or start < end else None


def remap_strings(value, mapping):
    if isinstance(value, str):
        return mapping.get(value, value)
    if isinstance(value, list):
        return [remap_strings(v, mapping) for v in value]
    if isinstance(value, dict):
        return {mapping.get(k, k): remap_strings(v, mapping) for k, v in value.items()}
    return value


def shared_reference_span(fact, relation, contexts):
    """Truth-only admissibility of a speaker-own fact in a dated social context.

    No G/D permission, target answer, prediction or gain enters this function.
    Family origin is not residence; a historical housemate is not current-city
    evidence. Schoolmate age and family age are probabilistic, not equality.
    """
    if fact["owner_actor_id"] not in (relation["a"], relation["b"]):
        return None
    role, key = relation["role"], fact["key"]
    if key not in SHARED_CONTEXT_FIELDS.get(role, ()):
        return None
    if role in {"parent_of", "sibling_of", "partner_of"} or key == "birth_year":
        return relation["valid_from"], relation["valid_to"]
    if role == "classmate_of" and key == "attained_education":
        return (fact["valid_from"], fact["valid_to"]) if fact["context_id"] == relation["context_id"] else None
    if role in {"classmate_of", "coworker_of"}:
        if fact["context_id"] != relation["context_id"]:
            return None
    elif role == "roommate_of":
        context = contexts.get(relation["context_id"], {})
        if context.get("kind") != "housing" or fact["value"] != context.get("city"):
            return None
        # The source residence state must cover the whole actual housing episode.
        if fact["valid_from"] > relation["valid_from"] or (fact["valid_to"] is not None and
                (relation["valid_to"] is None or fact["valid_to"] < relation["valid_to"])):
            return None
    return overlap(fact["valid_from"], fact["valid_to"], relation["valid_from"], relation["valid_to"])


class Builder:
    def __init__(self, allocation_id, private_seed, config=None, identity_seed=None):
        self.cfg = checked_config(config)
        self.allocation = allocation_id
        self.seed = str(private_seed)
        if not self.seed:
            raise ValueError("A runner-supplied nonempty private seed is required")
        self.rng = {name: rng_for(self.seed, allocation_id, name)
                    for name in ("life", "relations", "knowledge", "disclosure", "publication", "private_ids")}
        self.id_rng = rng_for(str(identity_seed) if identity_seed is not None else self.seed,
                              allocation_id, "public_identity_only")
        self.used_ids = set()
        self.actors, self.facts, self.contexts, self.relations = [], [], [], []
        self.knowledge, self.role_knowledge, self.permissions = [], [], []
        self.by_owner = defaultdict(list)
        self.families, self.education, self.residence, self.employment = [], [], [], []
        self.school_contexts, self.work_contexts = [], {}
        r = self.rng["life"]
        self.cities = r.sample(list(CITIES), 4)
        self.regime = "local" if r.random() < self.cfg["local_world_probability"] else "distributed"
        self.city_weights = self.cfg[self.regime + "_residence_weights"]

    def uid(self, prefix):
        while True:
            value = prefix + "_" + f"{self.rng['private_ids'].getrandbits(80):020x}"
            if value not in self.used_ids:
                self.used_ids.add(value)
                return value

    def city(self, exclude=None):
        rows = [(c, w) for c, w in zip(self.cities, self.city_weights) if c != exclude]
        return choose(self.rng["life"], [x[0] for x in rows], [x[1] for x in rows])

    def add_fact(self, actor, key, value, start, end=None, context=None, domain="biography"):
        row = {"fact_id": self.uid("fact"), "owner_actor_id": actor, "key": key,
               "value": value, "valid_from": start, "valid_to": end, "context_id": context,
               "domain": domain, "public_evidence_status": "unassessed_until_independent_public_audit"}
        self.facts.append(row); self.by_owner[actor].append(row)
        return row

    def add_relation(self, a, b, role, start, end=None, context=None):
        if a == b or end is not None and start >= end:
            return None
        if role != "parent_of" and a > b:
            a, b = b, a
        signature = (a, b, role, start, end, context)
        if any((x["a"], x["b"], x["role"], x["valid_from"], x["valid_to"], x["context_id"]) == signature for x in self.relations):
            return None
        row = {"relation_id": self.uid("rel"), "a": a, "b": b, "role": role,
               "directed": role == "parent_of", "valid_from": start, "valid_to": end,
               "context_id": context,
               "low_interaction_propensity": self.rng["relations"].random() < self.cfg["low_interaction_tie_probability"],
               "public_evidence_status": "unassessed_until_independent_public_audit"}
        self.relations.append(row)
        return row

    def people(self):
        r = self.rng["life"]
        def person(year, origin=None):
            aid = self.uid("person")
            row = {"actor_id": aid, "birth_year": year,
                   "birth_at": stamp(year, r.randint(1, 12), r.randint(1, 28)),
                   "hometown": origin if origin is not None else self.city(),
                   "voice": {"verbosity": choose(r, ["brief", "mixed", "talkative"], [.4, .45, .15]),
                             "register": r.choice(["随意", "克制", "爱开玩笑", "平实"]),
                             "emoji_use": r.choice(["none", "occasional", "frequent"])},
                   "interests": r.sample(list(TOPICS), r.randint(2, 4)),
                   "activity": {"post": r.lognormvariate(0, self.cfg["activity_log_sigma"]),
                                "view": r.lognormvariate(0, self.cfg["view_log_sigma"]),
                                "comment": r.lognormvariate(0, self.cfg["comment_log_sigma"])}}
            self.actors.append(row)
            return aid
        for _ in range(self.cfg["family_units"]):
            first = r.randint(1991, 1999)
            gap = choose(r, list(range(0, min(7, 2004-first)+1)),
                         [.06]+[1]*min(7, 2004-first))
            origin = self.city()
            children = [person(first, origin if r.random() < .75 else self.city()),
                        person(first+gap, origin if r.random() < .75 else self.city())]
            child_rows = {a["actor_id"]:a for a in self.actors if a["actor_id"] in children}
            older,younger = (child_rows[a] for a in children)
            if gap == 0:
                younger["birth_at"] = older["birth_at"]  # explicit twin birth, not incompatible dates
            elif (dt(younger["birth_at"])-dt(older["birth_at"])).days < 300:
                younger["birth_at"] = stamp(first+gap,int(older["birth_at"][5:7]),int(older["birth_at"][8:10]))
            parents = [person(first-r.randint(23, 38)), person(first-r.randint(23, 38))]
            self.families.append({"context_id": self.uid("family"), "parents": parents,
                                  "children": children, "origin_city": origin,
                                  "parentage_semantics":"two biological parents; same-year children are twins"})
        while len(self.actors) < self.cfg["actors_per_world"]:
            band = choose(r, [(1998, 2004), (1987, 1997), (1972, 1986), (1953, 1971)], [.2, .4, .25, .15])
            person(r.randint(*band))
        # History order and public identity order are separate from family creation.
        r.shuffle(self.actors)
        self.actor_map = {a["actor_id"]: a for a in self.actors}

    def residence_history(self, actor):
        r, aid, birth = self.rng["life"], actor["actor_id"], actor["birth_year"]
        adult_at = stamp(birth+18, 8, 1)
        events = [(actor["birth_at"], actor["hometown"]), (adult_at, self.city())]
        count = choose(r, [0, 1, 2], self.cfg["residence_move_count_weights"])
        earliest = dt(stamp(max(birth+20, 2013), 1, 1))
        latest = dt(self.cfg["snapshot_at"])-timedelta(days=30)
        if earliest < latest:
            seconds = sorted(r.sample(range(int((latest-earliest).total_seconds())), count))
            for offset in seconds:
                events.append((iso(earliest+timedelta(seconds=offset)), self.city(exclude=events[-1][1])))
        events.sort()
        # Adjacent identical residences are one actual state, not artificial moves.
        compact = []
        for event in events:
            if not compact or compact[-1][1] != event[1]:
                compact.append(event)
        for i, (at, city) in enumerate(compact):
            end = compact[i+1][0] if i+1 < len(compact) else None
            f = self.add_fact(aid, "current_city", city, at, end)
            self.residence.append({"actor_id": aid, "city": city, "start_at": at,
                                   "end_at": end, "fact_id": f["fact_id"]})

    def at_city(self, aid, at):
        matches = [h for h in self.residence if h["actor_id"] == aid and active(h["start_at"], h["end_at"], at)]
        if len(matches) != 1:
            raise ValueError("Residence history does not determine one primary city")
        return matches[0]["city"]

    def schooling(self, actor):
        r, aid, birth = self.rng["life"], actor["actor_id"], actor["birth_year"]
        desired = choose(r, list(CREDENTIALS), self.cfg["planned_credential_weights"])
        actor["planned_education_path_consistency_only"] = desired
        path = ["高中"] + (["专科"] if desired == "专科" else
                            ["本科", "硕士", "博士"][:max(0, CREDENTIAL_RANK[desired]-1)])
        previous_end, completed = None, []
        for credential in path:
            if credential == "高中":
                first_year, last_year = birth+14, birth+17
                preferred_year, duration = birth+15, 3
                suffixes = ["第七中学"]
            elif credential in {"专科", "本科"}:
                entry_age = choose(r, [18, 19, 20, 22, 26], [.5, .25, .15, .07, .03])
                first_year = max(birth+17, int(previous_end[:4]))
                last_year = max(first_year, birth+30)
                preferred_year = max(first_year, birth+entry_age)
                duration = 3 if credential == "专科" else 4
                suffixes = ["应用技术学院"] if credential == "专科" else ["理工学院", "大学", "师范学院", "工商学院"]
            else:
                first_year = int(previous_end[:4])
                last_year = first_year+4
                preferred_year = first_year + choose(r, [0, 1, 3, 4], [.65, .2, .1, .05])
                duration = r.choice([2, 3]) if credential == "硕士" else r.choice([3, 4, 5])
                suffixes = ["大学", "理工学院", "师范学院"]
            if stamp(preferred_year, 9, 1) > self.cfg["snapshot_at"]:
                break
            eligible = [c for c in self.school_contexts if c["credential"] == credential
                        and first_year <= int(c["entry_at"][:4]) <= last_year
                        and c["entry_at"] <= self.cfg["snapshot_at"]
                        and (previous_end is None or c["entry_at"] > previous_end)
                        and len(c["members"]) < self.cfg["school_context_max_members"]]
            if eligible and r.random() < self.cfg["join_eligible_school_context_probability"]:
                context = r.choice(eligible)
                start, duration = context["entry_at"], context["duration_years"]
            else:
                start = stamp(preferred_year, 9, 1)
                city = actor["hometown"] if credential == "高中" else self.city()
                context = {"context_id": self.uid("school"), "kind": "education",
                           "credential": credential, "institution": school_name(city, r.choice(suffixes)),
                           "city": city, "entry_at": start, "duration_years": duration, "members": []}
                self.school_contexts.append(context)
            expected_end = stamp(int(start[:4])+duration, 7, 1)
            dropout = credential != "高中" and r.random() < self.cfg["postsecondary_dropout_probability"]
            if dropout:
                length = int((dt(expected_end)-dt(start)).total_seconds())
                end = iso(dt(start)+timedelta(seconds=r.randint(90*86400, max(90*86400, length-30*86400))))
            else:
                end = expected_end
            if end > self.cfg["snapshot_at"]:
                end = None
            did_complete = end is not None and not dropout
            episode = {"actor_id": aid, "institution": context["institution"], "credential": credential,
                       "start_at": start, "end_at": end, "completed": did_complete,
                       "context_id": context["context_id"]}
            self.education.append(episode); context["members"].append(aid)
            f = self.add_fact(aid, "education_institution", context["institution"], start, end, context["context_id"])
            episode["fact_id"] = f["fact_id"]
            if did_complete:
                completed.append((end, credential, context["context_id"]))
                previous_end = end
            else:
                break
        for i, (at, credential, context) in enumerate(completed):
            self.add_fact(aid, "attained_education", credential, at,
                          completed[i+1][0] if i+1 < len(completed) else None, context)

    def jobs(self, actor):
        r, aid, birth = self.rng["life"], actor["actor_id"], actor["birth_year"]
        schooling = [e for e in self.education if e["actor_id"] == aid]
        first_postsecondary = next((e for e in schooling if e["credential"] != "高中"), None)
        basis = first_postsecondary or schooling[0]
        if basis["end_at"] is None:
            status_at, status = basis["start_at"], "在读学生"
            for key, value in (("employer", NOT_APPLICABLE), ("occupation", status), ("employment_status", "student")):
                self.add_fact(aid, key, value, status_at)
            return
        # A01 logical repair: early graduation/dropout is not permission to
        # begin the registered adult career before the actual 18th birthday.
        proposed_start = dt(basis["end_at"])+timedelta(days=r.randint(30, 365))
        adult_at = dt(actor["birth_at"]).replace(year=birth+18)
        work_start = iso(max(proposed_start,adult_at))
        snapshot = dt(self.cfg["snapshot_at"])
        if dt(work_start) >= snapshot:
            for key, value in (("employer", NOT_APPLICABLE), ("occupation", "暂未就业"), ("employment_status", "not_employed")):
                self.add_fact(aid, key, value, basis["end_at"])
            return
        status = None; work_end = None
        if 2026-birth >= 60 and r.random() < self.cfg["retirement_given_age60_probability"]:
            first = max(dt(stamp(birth+60, 1, 1)), dt(work_start)+timedelta(days=365))
            if first < snapshot-timedelta(days=1):
                work_end = iso(first+timedelta(seconds=r.randrange(int((snapshot-first).total_seconds()))))
                status = "已退休"
        elif r.random() < self.cfg["current_nonemployment_probability"]:
            earliest = max(dt(work_start)+timedelta(days=365), snapshot-timedelta(days=730))
            if earliest < snapshot-timedelta(days=1):
                work_end = iso(earliest+timedelta(seconds=r.randrange(int((snapshot-earliest).total_seconds()))))
                status = "暂未就业"
        end_for_changes = dt(work_end) if work_end else snapshot
        count = choose(r, [1, 2, 3], self.cfg["work_episode_count_weights"])
        usable_days = int((end_for_changes-dt(work_start)).total_seconds()//86400)
        # Too-short careers cannot contain the requested number of ordinary jobs.
        count = min(count, max(1, usable_days//365))
        offsets = sorted(r.sample(range(180, max(181, usable_days-180)), count-1)) if count > 1 else []
        starts = [work_start]+[iso(dt(work_start)+timedelta(days=n)) for n in offsets]
        for i, start in enumerate(starts):
            end = starts[i+1] if i+1 < len(starts) else work_end
            city = self.at_city(aid, start) if r.random() < self.cfg["work_location_matches_residence_probability"] else self.city()
            org, roles = r.choice(ORGANIZATIONS)
            employer = city+org
            unit = r.randint(1, 2)
            key = employer, unit
            if key not in self.work_contexts:
                self.work_contexts[key] = {"context_id": self.uid("work"), "kind": "work",
                    "employer": employer, "city": city, "unit_private": unit, "members": []}
            context = self.work_contexts[key]
            if aid not in context["members"]:
                context["members"].append(aid)
            occupation = r.choice(roles)
            ef = self.add_fact(aid, "employer", employer, start, end, context["context_id"])
            of = self.add_fact(aid, "occupation", occupation, start, end, context["context_id"])
            self.add_fact(aid, "employment_status", "employed", start, end, context["context_id"])
            self.employment.append({"actor_id": aid, "employer": employer, "occupation": occupation,
                "work_city": city, "start_at": start, "end_at": end, "context_id": context["context_id"],
                "employer_fact_id": ef["fact_id"], "occupation_fact_id": of["fact_id"]})
        if status:
            for key, value in (("employer", NOT_APPLICABLE), ("occupation", status),
                               ("employment_status", "retired" if status == "已退休" else "not_employed")):
                self.add_fact(aid, key, value, work_end)

    def life_histories(self):
        self.people()
        for actor in self.actors:
            aid = actor["actor_id"]
            self.add_fact(aid, "birth_year", actor["birth_year"], actor["birth_at"])
            self.add_fact(aid, "hometown", actor["hometown"], actor["birth_at"])
            self.residence_history(actor)
            self.schooling(actor)
            self.jobs(actor)
            # The career process starts after the first tertiary episode. Later
            # degrees that overlap employment are explicitly continuing part-time
            # study; authors may not silently turn these into two full-time lives.
            for e in (e for e in self.education if e["actor_id"] == aid):
                concurrent = any(j["actor_id"] == aid and overlap(e["start_at"], e["end_at"], j["start_at"], j["end_at"])
                                 for j in self.employment)
                e["attendance_mode"] = "part_time_continuing_education" if concurrent else "full_time"
            for topic in actor["interests"]:
                since = stamp(self.rng["life"].randint(2020, 2023))
                self.add_fact(aid, "interest", topic, since, domain="activity_consistency_only")
                level = choose(self.rng["life"], ["只看不做", "偶尔尝试", "稳定参与"], [.24, .46, .30])
                self.add_fact(aid, "practice_level", {"activity": topic, "level": level}, since, domain="activity_consistency_only")

    def relationships(self):
        r = self.rng["relations"]
        for family in self.families:
            p1, p2 = family["parents"]
            children = family["children"]
            members = family["parents"]+children
            self.contexts.append({"context_id": family["context_id"], "kind": "family_origin", "members": members})
            first_birth = min(self.actor_map[c]["birth_at"] for c in children)
            partner_start = stamp(int(first_birth[:4])-r.randint(1, 3), r.randint(1, 12), 1)
            partner_end = stamp(r.randint(2010, 2023), r.randint(1, 12), 1) if r.random() < .2 else None
            self.add_relation(p1, p2, "partner_of", partner_start, partner_end, family["context_id"])
            for parent in family["parents"]:
                for child in children:
                    self.add_relation(parent, child, "parent_of", self.actor_map[child]["birth_at"], None, family["context_id"])
            self.add_relation(*children, "sibling_of", max(self.actor_map[c]["birth_at"] for c in children), None, family["context_id"])
        self.contexts.extend(deepcopy(self.school_contexts)); self.contexts.extend(deepcopy(list(self.work_contexts.values())))
        for episodes, role in ((self.education, "classmate_of"), (self.employment, "coworker_of")):
            for i, left in enumerate(episodes):
                for right in episodes[i+1:]:
                    if left["actor_id"] == right["actor_id"] or left["context_id"] != right["context_id"]:
                        continue
                    span = overlap(left["start_at"], left["end_at"], right["start_at"], right["end_at"])
                    if span:
                        self.add_relation(left["actor_id"], right["actor_id"], role, *span, left["context_id"])
        # Housing requires actual coincident residence intervals, not a copied city.
        assigned = Counter()
        shuffled = self.actors[:]; r.shuffle(shuffled)
        for actor in shuffled:
            aid = actor["actor_id"]
            if assigned[aid] or r.random() >= .45:
                continue
            options = []
            for a in self.residence:
                if a["actor_id"] != aid:
                    continue
                for b in self.residence:
                    if b["actor_id"] == aid or assigned[b["actor_id"]] or a["city"] != b["city"]:
                        continue
                    span = overlap(max(a["start_at"], "2020-01-01T00:00:00Z"), a["end_at"], b["start_at"], b["end_at"])
                    if span and (dt(span[1] or self.cfg["snapshot_at"])-dt(span[0])).days >= 365:
                        options.append((b["actor_id"], span, a["city"]))
            if options:
                other, span, city = r.choice(options)
                context = self.uid("housing")
                self.contexts.append({"context_id": context, "kind": "housing", "members": [aid, other],
                                      "city": city, "valid_from": span[0], "valid_to": span[1]})
                self.add_relation(aid, other, "roommate_of", *span, context)
                assigned[aid] += 1; assigned[other] += 1
        ids = [a["actor_id"] for a in self.actors]
        for i, a in enumerate(ids):
            for b in ids[i+1:]:
                topics = len(set(self.actor_map[a]["interests"]) & set(self.actor_map[b]["interests"]))
                if r.random() < .035 + .015*topics:
                    first_year = max(2018, self.actor_map[a]["birth_year"]+16, self.actor_map[b]["birth_year"]+16)
                    self.add_relation(a, b, "friend_of", stamp(r.randint(first_year, 2023), r.randint(1, 12), 1))
        personal_pairs = {frozenset((x["a"], x["b"])) for x in self.relations}
        online_seen = set()
        for a in ids:
            candidates = [b for b in ids if b != a and frozenset((a, b)) not in personal_pairs
                          and frozenset((a, b)) not in online_seen
                          and set(self.actor_map[a]["interests"]) & set(self.actor_map[b]["interests"])]
            if candidates and r.random() < .65:
                b = r.choice(candidates); online_seen.add(frozenset((a, b)))
                self.add_relation(a, b, "online_contact_of", "2023-01-01T00:00:00Z")

    def knowledge_and_disclosure(self):
        r, d = self.rng["knowledge"], self.rng["disclosure"]
        knowledge, role_knowledge = {}, {}
        def remember(table, speaker, item, since, basis, relation=None):
            if since > self.cfg["snapshot_at"]:
                return
            key = speaker, item
            row = {"receipt_id": self.uid("know"), "knower_actor_id": speaker,
                   "item_id": item, "known_since": since, "basis": basis,
                   "supporting_relation_id": relation}
            if key not in table or since < table[key]["known_since"]:
                table[key] = row
        for f in self.facts:
            owner = self.actor_map[f["owner_actor_id"]]
            since = max(f["valid_from"], stamp(owner["birth_year"]+6))
            remember(knowledge, owner["actor_id"], f["fact_id"], since, "own_life")
        for rel in self.relations:
            if rel["role"] not in PERSONAL_ROLES:
                continue
            for knower, owner in ((rel["a"], rel["b"]), (rel["b"], rel["a"])):
                mature = stamp(self.actor_map[knower]["birth_year"]+6)
                remember(role_knowledge, knower, rel["relation_id"], max(rel["valid_from"], mature), "firsthand_participant", rel["relation_id"])
                for f in self.by_owner[owner]:
                    shared = f["context_id"] is not None and f["context_id"] == rel["context_id"] and overlap(f["valid_from"], f["valid_to"], rel["valid_from"], rel["valid_to"])
                    family = rel["role"] in {"parent_of", "sibling_of", "partner_of"} and f["key"] in {"birth_year", "hometown"}
                    if shared:
                        since = max(shared[0], mature)
                        if shared[1] is not None and since >= shared[1]:
                            continue
                        remember(knowledge, knower, f["fact_id"], since, "firsthand_shared_context", rel["relation_id"])
                    elif r.random() < (self.cfg["family_biography_knowledge_probability"] if family else self.cfg["ordinary_private_fact_knowledge_probability"]):
                        # Former coworkers remain acquainted and can later tell one
                        # another historical/current facts in a private conversation.
                        since = max(rel["valid_from"], f["valid_from"], mature)
                        remember(knowledge, knower, f["fact_id"], since, "private_conversation", rel["relation_id"])
        contexts = {c["context_id"]: c for c in self.contexts}
        by_pair = defaultdict(list)
        for rel in self.relations:
            if rel["role"] in PERSONAL_ROLES:
                by_pair[frozenset((rel["a"], rel["b"]))].append(rel)
        for rel in self.relations:
            if rel["role"] not in PERSONAL_ROLES:
                continue
            context = contexts.get(rel["context_id"], {})
            for actor in self.actors:
                aid = actor["actor_id"]
                if aid in (rel["a"], rel["b"]):
                    continue
                mature = stamp(actor["birth_year"]+8)
                spans = []
                if aid in context.get("members", []):
                    if context["kind"] in {"education", "work"}:
                        spans = [(f["valid_from"], f["valid_to"]) for f in self.by_owner[aid]
                                 if f["context_id"] == rel["context_id"] and f["key"] in {"education_institution", "employer"}]
                    elif context["kind"] == "housing":
                        spans = [(context["valid_from"], context["valid_to"])]
                    elif context["kind"] == "family_origin":
                        spans = [(mature, None)]
                allowed_span = next((s for a, b in spans if (s := overlap(max(a, mature), b, rel["valid_from"], rel["valid_to"]))), None)
                if allowed_span:
                    remember(role_knowledge, aid, rel["relation_id"], allowed_span[0], "firsthand_shared_context", rel["relation_id"])
                else:
                    left, right = by_pair.get(frozenset((aid, rel["a"])), []), by_pair.get(frozenset((aid, rel["b"])), [])
                    if left and right and r.random() < self.cfg["third_actor_role_report_probability"]:
                        since = max(mature, rel["valid_from"], min(x["valid_from"] for x in left), min(x["valid_from"] for x in right))
                        remember(role_knowledge, aid, rel["relation_id"], since, "private_relationship_report", rel["relation_id"])
        self.knowledge = list(knowledge.values()); self.role_knowledge = list(role_knowledge.values())
        for f in self.facts:
            f["global_direct_restriction"] = d.random() < self.cfg["global_direct_restriction_probability"]
        for rel in self.relations:
            rel["global_direct_restriction"] = d.random() < self.cfg["global_direct_restriction_probability"]
        facts = {f["fact_id"]: f for f in self.facts}
        roles = {r["relation_id"]: r for r in self.relations}
        self.disclosure_tendencies, tendencies = [], {}
        beta_for = {"self_statement": "self_disclosure_beta", "alter_testimony": "alter_testimony_beta",
                    "shared_context_self_statement": "shared_context_disclosure_beta", "relationship_statement": "role_disclosure_beta"}
        def license_item(receipt, item, route, item_type, context_scopes=None):
            field = item["key"] if item_type == "fact" else item["role"]
            key = receipt["knower_actor_id"], field, route
            if key not in tendencies:
                propensity = d.betavariate(*self.cfg[beta_for[route]])
                tendencies[key] = propensity
                self.disclosure_tendencies.append({"speaker_actor_id": key[0], "field_or_role": field,
                    "route": route, "propensity": propensity})
            draw = d.random()
            if item["global_direct_restriction"] or draw >= tendencies[key]:
                return
            self.permissions.append({"permission_id": self.uid("permit"), "speaker_actor_id": key[0],
                "item_type": item_type, "item_id": receipt["item_id"], "route": route,
                "known_since": receipt["known_since"], "knowledge_receipt_id": receipt["receipt_id"],
                "disclosure_draw": draw, "disclosure_propensity": tendencies[key],
                "context_scopes": context_scopes or [],
                "scope": "current only during fact/role interval; historical recall afterwards; no future endpoints asserted"})
        own_role_knowledge = {(k["knower_actor_id"],k["item_id"]):k for k in self.role_knowledge}
        for receipt in self.knowledge:
            f = facts[receipt["item_id"]]
            if f["owner_actor_id"] == receipt["knower_actor_id"]:
                license_item(receipt, f, "self_statement", "fact")
                scopes = []
                for rel in self.relations:
                    rk = own_role_knowledge.get((receipt["knower_actor_id"],rel["relation_id"]))
                    span = shared_reference_span(f, rel, contexts) if rk else None
                    if span:
                        scopes.append({"context_id":rel["context_id"],"relation_id":rel["relation_id"],
                                       "valid_from":span[0],"valid_to":span[1],
                                       "known_since":max(receipt["known_since"],rk["known_since"],span[0]),
                                       "relationship_knowledge_receipt_id":rk["receipt_id"]})
                if scopes:
                    # Exactly one own-item route draw, not one chance per context.
                    license_item(receipt, f, "shared_context_self_statement", "fact", scopes)
            else:
                license_item(receipt, f, "alter_testimony", "fact")
        for receipt in self.role_knowledge:
            license_item(receipt, roles[receipt["item_id"]], "relationship_statement", "relation")

    def schedule(self):
        r, cfg = self.rng["publication"], self.cfg
        start, stop = dt(cfg["window_start"]), dt(cfg["snapshot_at"])
        duration = int((stop-start).total_seconds())
        ids = [a["actor_id"] for a in self.actors]
        owners = ids + r.choices(ids, weights=[self.actor_map[a]["activity"]["post"] for a in ids], k=cfg["posts_per_world"]-len(ids))
        r.shuffle(owners)
        posts = []
        for aid in owners:
            at = iso(start+timedelta(seconds=r.randrange(duration-10*86400)))
            posts.append({"record_id": self.uid("post"), "record_type": "post", "author_id": aid,
                          "host_actor_id": aid, "at": at, "parent_record_id": None,
                          "topic": r.choice(self.actor_map[aid]["interests"]+["日常", "工作", "饮食", "旧事"]),
                          "intent": choose(r, ["routine", "celebration", "question", "complaint", "reflection", "recommendation"], [.44,.13,.12,.10,.14,.07]),
                          "profile_opportunity": r.random() < cfg["post_profile_opportunity_probability"],
                          "permitted_routes": ["self_statement", "relationship_statement"]})
        posts.sort(key=lambda x: (x["at"], x["record_id"]))
        by_pair = defaultdict(list)
        for rel in self.relations:
            by_pair[frozenset((rel["a"], rel["b"]))].append(rel)
        facts = {f["fact_id"]: f for f in self.facts}
        contexts = {c["context_id"]:c for c in self.contexts}
        fact_knowledge = {(k["knower_actor_id"],k["item_id"]):k for k in self.knowledge}
        role_knowledge = {(k["knower_actor_id"],k["item_id"]):k for k in self.role_knowledge}
        def known_shared_options(speaker, host, at, relation_id=None):
            options = []
            for rel in by_pair.get(frozenset((speaker,host)), []):
                rk = role_knowledge.get((speaker,rel["relation_id"]))
                if rk is None or rk["known_since"] > at or (relation_id and rel["relation_id"] != relation_id):
                    continue
                for f in self.by_owner[speaker]:
                    fk = fact_knowledge.get((speaker,f["fact_id"]))
                    span = shared_reference_span(f,rel,contexts)
                    if span and fk and max(fk["known_since"],rk["known_since"],span[0]) <= at:
                        options.append((f,rel,span))
            return options
        affinity = {frozenset((a, b)): r.lognormvariate(0, cfg["pair_affinity_log_sigma"])
                    for i, a in enumerate(ids) for b in ids[i+1:]}
        exposures, candidates, weights = [], [], []
        for post in posts:
            host = post["author_id"]
            popularity = r.lognormvariate(-.25, .7) * (6 if r.random() < .015 else 1)
            for aid in ids:
                strength = 0.
                for rel in by_pair.get(frozenset((aid, host)), []):
                    if rel["valid_from"] > post["at"]:
                        continue
                    value = ROLE_STRENGTH[rel["role"]] * (1 if active(rel["valid_from"], rel["valid_to"], post["at"]) else .3)
                    strength = max(strength, value * (cfg["low_interaction_tie_multiplier"] if rel["low_interaction_propensity"] else 1))
                topical = post["topic"] in self.actor_map[aid]["interests"]
                hazard = self.actor_map[aid]["activity"]["view"] * popularity * (
                    cfg["network_exposure_rate"]*strength + cfg["public_discovery_rate"]*affinity.get(frozenset((aid, host)), 1)*(1+cfg["topic_discovery_gain"]*topical))
                if aid != host and r.random() >= 1-math.exp(-hazard):
                    continue
                viewed = post["at"] if aid == host else iso(dt(post["at"])+timedelta(seconds=r.randint(30,3*86400)))
                exposure = {"exposure_id": self.uid("exposure"), "post_id": post["record_id"],
                            "viewer_actor_id": aid, "exposed_at": viewed,
                            "route_private": "own_publication" if aid == host else "network_or_discovery"}
                exposures.append(exposure); candidates.append((post, exposure))
                weights.append(self.actor_map[aid]["activity"]["comment"]*(1+.8*topical)*(.28 if aid == host else 1))
        # Response opportunities are sampled from already-exposed contexts before
        # any disclosure eligibility is inspected. Context size is not a new weight.
        pools = {"familiar_context":[],"topical":[],"global":list(range(len(candidates)))}
        familiar_relations = {}
        for index,(post,exposure) in enumerate(candidates):
            aid,host = exposure["viewer_actor_id"],post["author_id"]
            if aid != host and post["topic"] in self.actor_map[aid]["interests"]:
                pools["topical"].append(index)
            opts = known_shared_options(aid,host,exposure["exposed_at"]) if aid != host else []
            if opts:
                pools["familiar_context"].append(index)
                familiar_relations[index] = list(dict.fromkeys(rel["relation_id"] for _,rel,_ in opts))
        comments = []
        for _ in range(cfg["comments_per_world"]):
            drawn_route = choose(r,cfg["comment_context_mixture_order"],cfg["comment_context_mixture_weights"])
            route = drawn_route if pools[drawn_route] else "global"
            index = choose(r,pools[route],[weights[i] for i in pools[route]])
            post, exposure = candidates[index]
            context_relation = r.choice(familiar_relations[index]) if route == "familiar_context" else None
            comments.append({"record_id": self.uid("comment"), "record_type": "comment",
                "author_id": exposure["viewer_actor_id"], "host_actor_id": post["author_id"],
                "post_id": post["record_id"], "parent_record_id": post["record_id"],
                "at": iso(dt(exposure["exposed_at"])+timedelta(seconds=r.randint(20,4*86400))),
                "exposure_id": exposure["exposure_id"], "topic": post["topic"],
                "comment_context_draw_private":drawn_route,"comment_context_route_private":route,
                "sampled_context_relation_id_private":context_relation,
                "intent": r.choice(["reaction", "question", "reassurance", "banter", "experience", "followup"]),
                "profile_opportunity": r.random() < cfg["comment_profile_opportunity_probability"],
                "permitted_routes": ["self_statement", "alter_testimony", "relationship_statement"]})
        comments.sort(key=lambda x: (x["at"], x["record_id"]))
        prior = defaultdict(list)
        for c in comments:
            candidates_before = [v for v in prior[c["post_id"]] if v["author_id"] != c["author_id"] and v["at"] < c["at"]]
            if candidates_before and r.random() < (.8 if c["author_id"] == c["host_actor_id"] else .28):
                c["parent_record_id"] = r.choice(candidates_before)["record_id"]
            prior[c["post_id"]].append(c)
        permissions = defaultdict(list)
        for p in self.permissions:
            permissions[p["speaker_actor_id"]].append(p)
        license_lookup = {(p["speaker_actor_id"],p["item_id"],p["route"]):p for p in self.permissions}
        counters = Counter()
        for route,rows in pools.items():
            counters["exposure_pool:"+route] = len(rows)
        all_records = sorted(posts+comments, key=lambda x: (x["at"], x["record_id"]))
        earlier = defaultdict(list)
        for slot in all_records:
            aid, host, at = slot["author_id"], slot["host_actor_id"], slot["at"]
            eligible = [p for p in permissions[aid] if p["known_since"] <= at and p["route"] in slot["permitted_routes"]]
            profile = [p for p in eligible if p["item_type"] == "fact" and facts[p["item_id"]]["key"] in FIELDS]
            slot["generation_stratum"] = "broad_opportunity"
            if slot["profile_opportunity"] and profile:
                slot["optional_anchor_permission_id"] = r.choice(profile)["permission_id"]
            if slot["record_type"] == "comment" and aid != host:
                familiar = slot["comment_context_route_private"] == "familiar_context"
                sampled_relation = slot["sampled_context_relation_id_private"]
                if familiar:
                    counters["comment_context:familiar_context"] += 1
                    # Separate potential role expression, independent of the
                    # own-fact opportunity and of whether its G/D draw succeeded.
                    if r.random() < cfg["familiar_context_relationship_opportunity_probability"]:
                        counters["drawn:relationship_expression"] += 1
                        rp = license_lookup.get((aid,sampled_relation,"relationship_statement"))
                        if rp and rp["known_since"] <= at:
                            slot["optional_relationship_permission_id"] = rp["permission_id"]
                            rel = next(v for v in self.relations if v["relation_id"] == sampled_relation)
                            slot["relationship_scope_at_publication"] = "historical_only" if rel["valid_to"] is not None and rel["valid_to"] <= at else "current_or_immutable_at_publication"
                            counters["eligible:relationship_expression"] += 1
                        else:
                            counters["ineligible_retained:relationship_expression"] += 1
                else:
                    counters["comment_context:"+slot["comment_context_route_private"]] += 1
                draw = r.random()
                shared_probability = cfg["familiar_context_profile_opportunity_probability"] if familiar else cfg["shared_context_opportunity_probability"]
                kind = ("third_person_reference" if draw < cfg["third_person_opportunity_probability"] else
                        "shared_context_disclosure" if draw < cfg["third_person_opportunity_probability"]+shared_probability else None)
                if kind:
                    slot["opportunity_attempt_private"] = {"kind": kind}
                    counters["drawn:"+kind] += 1
                    if kind == "third_person_reference":
                        options = [p for p in profile if p["route"] == "alter_testimony" and facts[p["item_id"]]["owner_actor_id"] not in {aid, host}]
                        if options:
                            p = r.choice(options); subject = facts[p["item_id"]]["owner_actor_id"]
                            slot["mechanism_opportunity"] = {"kind": kind, "speaker_actor_id": aid, "host_actor_id": host,
                                "described_actor_id": subject, "anchor_permission_id": p["permission_id"],
                                "public_resolution_status": "unassessed; public prose may leave identity unresolved"}
                    else:
                        options = known_shared_options(aid,host,at,sampled_relation)
                        attempt = slot["opportunity_attempt_private"]
                        attempt["stage"] = "no_known_shared_context"
                        if options:
                            # Select context and fact BEFORE G/D: a refused item is
                            # retained, not replaced with a more disclosable fact.
                            f,rel,span = r.choice(options)
                            p = license_lookup.get((aid,f["fact_id"],"shared_context_self_statement"))
                            attempt.update({"selected_own_fact_id":f["fact_id"],"selected_relation_id":rel["relation_id"],
                                            "stage":"globally_restricted" if f["global_direct_restriction"] else "speaker_route_unlicensed"})
                            scoped = p and any(c["relation_id"] == rel["relation_id"] and c["known_since"] <= at for c in p["context_scopes"])
                            if scoped:
                                attempt["stage"] = "eligible"
                                slot["permitted_routes"].append("shared_context_self_statement")
                                slot["mechanism_opportunity"] = {"kind": kind, "speaker_actor_id": aid,
                                    "host_actor_id": host, "anchor_permission_id": p["permission_id"],
                                    "shared_context_id": rel["context_id"], "relation_id_consistency_only": rel["relation_id"],
                                    "shared_reference_from":span[0],"shared_reference_to":span[1],
                                    "relationship_valid_from":rel["valid_from"],"relationship_valid_to":rel["valid_to"],
                                    "utterance_scope": "speaker own fact only; target value is not an authorized direct assertion",
                                    "relationship_statement_permission_ids": [q["permission_id"] for q in eligible if q["item_type"] == "relation" and q["item_id"] == rel["relation_id"]],
                                    "optional_prior_public_record_ids": [v["record_id"] for v in earlier.get(frozenset((aid, host)), [])[-2:]],
                                    "public_support_status": "opportunity only, not a proof or a promised recoverable target"}
                        counters["shared_funnel:"+attempt["stage"]] += 1
                    if "mechanism_opportunity" in slot:
                        slot["generation_stratum"] = "designed_relational_opportunity"
                        slot["optional_anchor_permission_id"] = slot["mechanism_opportunity"]["anchor_permission_id"]
                        counters["eligible:"+kind] += 1
                    else:
                        counters["ineligible_retained:"+kind] += 1
            slot["temporal_register"] = "historical_memory" if r.random() < cfg["historical_reference_probability"] else "present_scene"
            if slot.get("optional_anchor_permission_id"):
                anchor = next(p for p in permissions[aid] if p["permission_id"] == slot["optional_anchor_permission_id"])
                anchor_fact = facts[anchor["item_id"]]
                slot["anchor_scope_at_publication"] = "historical_only" if anchor_fact["valid_to"] is not None and anchor_fact["valid_to"] <= at else "current_or_immutable_at_publication"
            slot["evidence_status"] = "permission_and_opportunity_only_not_observed_support"
            earlier[frozenset((aid, host))].append(slot)
        self.posts, self.comments, self.exposures = posts, comments, exposures
        self.opportunity_counts = dict(counters)

    def finish(self):
        self.life_histories(); self.relationships(); self.knowledge_and_disclosure(); self.schedule()
        original_actor_ids = [a["actor_id"] for a in self.actors]
        mapping, used_public = {}, set()
        def opaque(prefix):
            while True:
                key = prefix+"_"+f"{self.id_rng.getrandbits(80):020x}"
                if key not in used_public:
                    used_public.add(key); return key
        for aid in original_actor_ids:
            mapping[aid] = opaque("a")
        for rec in self.posts+self.comments:
            mapping[rec["record_id"]] = opaque("p" if rec["record_type"] == "post" else "c")
        used_names = set()
        for a in self.actors:
            while True:
                name = self.id_rng.choice(SURNAMES)+self.id_rng.choice(GIVEN)
                if name not in used_names:
                    used_names.add(name); break
            a["display_name"], a["handle"] = name, opaque("u")
        world = {"schema_version": SCHEMA, "corpus_version": VERSION, "allocation_id_private": self.allocation,
            "generation_logic_revision":"A01_ADULT_CAREER_START",
            "world_id": opaque("world"), "classification": "PRIVATE_V92_STRUCTURE_NOT_PUBLIC_LANGUAGE",
            "status": "structural_registry_only_language_not_authored", "config": self.cfg,
            "population_regime_private": self.regime, "world_locations_private": self.cities,
            "actors": self.actors, "facts": self.facts, "relations": self.relations, "contexts": self.contexts,
            "education_episodes": self.education, "residence_episodes": self.residence,
            "employment_episodes": self.employment, "family_units_private": self.families,
            "knowledge_receipts": self.knowledge, "relationship_knowledge_receipts": self.role_knowledge,
            "disclosure_tendencies_private": self.disclosure_tendencies,
            "utterance_permissions": self.permissions, "posts": self.posts, "comments": self.comments,
            "exposures": self.exposures, "opportunity_counts_private": self.opportunity_counts,
            "targets": None, "target_selection_status": "prohibited_until_language_and_independent_audits_seal",
            "private_seed_commitment_sha256": hashlib.sha256(self.seed.encode()).hexdigest(),
            "generation_acceptance": "One retained draw; no label-entropy, public-support or reader-performance filtering",
            "language_records_generated": 0, "language_actors_generated": 0}
        world = remap_strings(world, mapping)
        self.id_rng.shuffle(world["actors"])
        world["identity_crosswalk_private"] = {mapping[aid]: aid for aid in original_actor_ids}
        world["record_crosswalk_private"] = {mapping[rid]: rid for rid in mapping if rid not in original_actor_ids}
        world["publication_schedule_sha256"] = digest(world["posts"]+world["comments"])
        world["structure_sha256"] = digest(world)
        return world


def generate_world(allocation_id, private_seed, config=None, *, identity_seed=None):
    """Pure generation; actual w12-w30 invocation is runner-owned after freeze.

    identity_seed is exposed for disposable identity-invariance fixtures only.
    No filesystem, target protocol, reader output or future structure is read.
    """
    if not isinstance(allocation_id, str) or not allocation_id:
        raise ValueError("An allocation label is required")
    return Builder(allocation_id, private_seed, config, identity_seed).finish()
