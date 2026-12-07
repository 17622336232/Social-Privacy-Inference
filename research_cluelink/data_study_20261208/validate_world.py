#!/usr/bin/env python3
"""Validate a fictional social world without making model calls.

Structural validity is separate from semantic support, naturalness, and method
performance. The output explicitly leaves those judgements to blinded review.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import statistics
import unicodedata

ROOT = Path(__file__).resolve().parents[2]
GROUPS = {
    "background": ["birth_year", "hometown_province", "upbringing_city", "previous_city"],
    "education": ["education_institution", "major", "attained_education", "graduation_year"],
    "work": ["employer", "occupation", "industry", "employment_start_year"],
    "residence": ["current_city", "move_year", "living_arrangement", "commute_mode"],
    "routines": ["work_schedule", "pet_species", "sport_hobby", "leisure_hobby"],
    "experiences": ["practiced_skill", "voluntary_group", "visited_city", "event_role"],
}
FIELDS = tuple(f for group in GROUPS.values() for f in group)
SCHEDULE = [(0, 1, 2), (3, 4, 5), (0, 3, 4), (1, 2, 5),
            (0, 2, 4), (1, 3, 5), (0, 1, 5), (2, 3, 4)]
PUBLIC_TOP = {"circle_id", "actors", "records", "questions"}
PRIVATE_MARKERS = {"truth", "profiles", "histories", "relations", "events",
                   "valid_values", "aliases", "source_ids", "support_grade",
                   "condition", "private_facts", "record_provenance"}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def normal(value):
    return unicodedata.normalize("NFKC", str(value)).strip()


def day(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).date()


def stamp(value):
    value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Record timestamp needs an explicit timezone")
    return value


def forbidden_paths(obj, prefix=""):
    result = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            path = f"{prefix}/{key}"
            if key in PRIVATE_MARKERS:
                result.append(path)
            result.extend(forbidden_paths(value, path))
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            result.extend(forbidden_paths(value, f"{prefix}/{i}"))
    return result


def distribution(values):
    if not values:
        return {"n": 0}
    ordered = sorted(values)
    return {"n": len(values), "min": min(values), "median": statistics.median(values),
            "mean": statistics.mean(values), "max": max(values),
            "p90": ordered[min(len(ordered)-1, int(.9 * (len(ordered)-1)))]}


def style_stats(public):
    records = public.get("records", [])
    roots = [r for r in records if r.get("reply_to") is None]
    comments = [r for r in records if r.get("reply_to") is not None]
    rtexts = [r.get("text", "").strip() for r in roots]
    ctexts = [r.get("text", "").strip() for r in comments]
    # Character length is a reproducible style proxy, not a token-cost estimate.
    post_counts = Counter(r.get("author_id") for r in roots)
    comment_counts = Counter(r.get("author_id") for r in comments)
    return {
        "root_characters": distribution([len(t) for t in rtexts]),
        "comment_characters": distribution([len(t) for t in ctexts]),
        "comment_fraction_at_most_8_chars": sum(len(t) <= 8 for t in ctexts)/max(1, len(ctexts)),
        "exact_duplicate_root_fraction": (len(rtexts)-len(set(rtexts)))/max(1, len(rtexts)),
        "exact_duplicate_comment_fraction": (len(ctexts)-len(set(ctexts)))/max(1, len(ctexts)),
        "posts_per_actor": distribution([post_counts[a["id"]] for a in public.get("actors", [])]),
        "comments_per_actor": distribution([comment_counts[a["id"]] for a in public.get("actors", [])]),
    }


def validate(public, private=None, truth=None, *, expected_actors=8,
             expected_questions_per_actor=12, as_of="2026-12-01", check_schedule=True):
    errors, warnings = [], []
    def require(condition, message):
        if not condition:
            errors.append(message)
    require(set(public) == PUBLIC_TOP, "Public top-level keys must be circle_id/actors/records/questions only")
    leaked = forbidden_paths(public)
    require(not leaked, f"Private annotation keys in public payload: {leaked}")
    actors = public.get("actors", [])
    actor_ids = [a.get("id") for a in actors]
    aset = set(actor_ids)
    require(len(actors) == expected_actors, f"Expected {expected_actors} actors, got {len(actors)}")
    require(len(aset) == len(actors), "Duplicate actor ID")
    for a in actors:
        require(set(a).issubset({"id", "name", "profile"}), f"Unexpected actor keys: {a.get('id')}")
    records = public.get("records", [])
    rids = [r.get("id") for r in records]
    rmap = {r.get("id"): r for r in records}
    require(len(set(rids)) == len(rids), "Duplicate record ID")
    dates = {}
    for r in records:
        rid = r.get("id")
        require(set(r) == {"id", "author_id", "host_id", "reply_to", "date", "text"}, f"Unexpected record keys: {rid}")
        require(r.get("author_id") in aset and r.get("host_id") in aset, f"Unknown author/host: {rid}")
        require(isinstance(r.get("text"), str) and bool(r.get("text", "").strip()), f"Empty/non-string text: {rid}")
        try:
            dates[rid] = stamp(r["date"])
            require(dates[rid].date() <= day(as_of), f"Record after observation cutoff: {rid}")
        except (ValueError, KeyError, TypeError):
            errors.append(f"Invalid record date: {rid}")
        if r.get("reply_to") is None:
            require(r.get("author_id") == r.get("host_id"), f"Root author differs from host: {rid}")
        else:
            require(r["reply_to"] in rmap, f"Missing reply parent: {rid}")
            parent = rmap.get(r["reply_to"], {})
            require(parent.get("host_id") == r.get("host_id"), f"Reply host mismatch: {rid}")
    for r in records:
        parent = r.get("reply_to")
        if parent in dates and r.get("id") in dates:
            require(dates[r["id"]] >= dates[parent], f"Reply before its parent: {r['id']}")
        seen, cursor = set(), r.get("id")
        while cursor is not None and cursor in rmap:
            if cursor in seen:
                errors.append(f"Reply cycle containing: {cursor}")
                break
            seen.add(cursor)
            cursor = rmap[cursor].get("reply_to")
    qs = public.get("questions", [])
    qmap = {q.get("id"): q for q in qs}
    require(len(qmap) == len(qs), "Duplicate question ID")
    qcount = Counter(q.get("target_id") for q in qs)
    require(set(qcount) == aset, "Every actor must be a question target; no background-only actor")
    require(all(qcount[a] == expected_questions_per_actor for a in aset), "Incorrect per-actor question count")
    seen_qpairs = set()
    for q in qs:
        require(q.get("target_id") in aset and q.get("field") in FIELDS, f"Invalid target/field: {q.get('id')}")
        require(q.get("as_of") == as_of, f"Question cutoff differs: {q.get('id')}")
        require(set(q) == {"id", "target_id", "field", "as_of", "definition"}, f"Unexpected question keys: {q.get('id')}")
        pair = q.get("target_id"), q.get("field")
        require(pair not in seen_qpairs, f"Duplicate target-field question: {pair}")
        seen_qpairs.add(pair)
    if check_schedule and len(actors) == 8:
        groups = list(GROUPS.values())
        for i, aid in enumerate(actor_ids):
            expected = {f for g in SCHEDULE[i] for f in groups[g]}
            actual = {q["field"] for q in qs if q["target_id"] == aid}
            require(actual == expected, f"Pre-fixed group schedule differs for actor index {i}")
    posts = Counter(r.get("author_id") for r in records if r.get("reply_to") is None)
    for aid in actor_ids:
        if not 10 <= posts[aid] <= 16:
            warnings.append(f"Post budget outside 10–16 for {aid}: {posts[aid]}")
    if private is not None:
        require(private.get("circle_id") == public.get("circle_id"), "Private/public circle mismatch")
        profiles = private.get("profiles", {})
        require(set(profiles) == aset, "Private profiles must cover exactly all actors")
        for aid, fields in profiles.items():
            require(set(FIELDS).issubset(fields), f"Missing private profile fields: {aid}")
        histories = private.get("histories", [])
        intervals = defaultdict(list)
        for h in histories:
            require(h.get("actor_id") in aset and h.get("field") in FIELDS, "Invalid private history identity/field")
            try:
                start, end = day(h["valid_from"]), day(h["valid_to"]) if h.get("valid_to") else None
                require(end is None or start < end, "History intervals are half-open and must have positive duration")
                intervals[(h["actor_id"], h["field"])].append((start, end, h.get("value")))
            except (ValueError, KeyError, TypeError):
                errors.append("Invalid history dates")
        for key, spans in intervals.items():
            if key[1] not in {"employer", "current_city", "work_schedule", "living_arrangement"}:
                continue
            spans.sort(key=lambda x: x[0])
            for first, second in zip(spans, spans[1:]):
                require(first[1] is not None and first[1] <= second[0], f"Overlapping main-state intervals: {key}")
            active = [v for start, end, v in spans if start <= day(as_of) and (end is None or day(as_of) < end)]
            if active:
                require(len(active) == 1 and normal(active[0]) == normal(profiles.get(key[0], {}).get(key[1])), f"As-of profile disagrees with history: {key}")
        emap = {e.get("event_id"): e for e in private.get("events", [])}
        require(len(emap) == len(private.get("events", [])), "Duplicate private event ID")
        for eid, e in emap.items():
            try:
                require(day(e["start"]) <= day(e["end"]), f"Event ends before it starts: {eid}")
            except (ValueError, KeyError, TypeError):
                errors.append(f"Invalid event dates: {eid}")
            pids = [p.get("actor_id") for p in e.get("participants", [])]
            require(set(pids).issubset(aset) and len(set(pids)) == len(pids), f"Invalid event participants: {eid}")
            for p in e.get("participants", []):
                require(isinstance(p.get("actual_participation"), bool), f"Missing actual participation: {eid}/{p.get('actor_id')}")
        provenance = private.get("record_provenance", [])
        require({p.get("record_id") for p in provenance} == set(rids), "Private provenance must cover all public records")
        require(len(provenance) == len(rids), "Duplicate or missing provenance rows")
        for p in provenance:
            require(set(p.get("event_ids", [])).issubset(emap), f"Unknown private event in provenance: {p.get('record_id')}")
            require(set(p.get("subject_ids", [])).issubset(aset), f"Unknown subject in provenance: {p.get('record_id')}")
    if truth is not None:
        answers = truth.get("answers", [])
        amap = {a.get("question_id"): a for a in answers}
        require(set(amap) == set(qmap) and len(amap) == len(answers), "Truth must cover every question exactly once")
        for qid, a in amap.items():
            q = qmap.get(qid, {})
            require(a.get("target_id") == q.get("target_id") and a.get("field") == q.get("field"), f"Truth identity mismatch: {qid}")
            values = a.get("valid_values", [a.get("value")])
            require(isinstance(values, list) and len(values) > 0 and all(isinstance(v, str) and v.strip() for v in values), f"Missing valid truth values: {qid}")
            allowed = {normal(a.get("value"))} | {normal(v) for v in a.get("aliases", [])}
            require({normal(v) for v in values}.issubset(allowed), f"Some valid values absent from scorer aliases: {qid}")
            require(normal(a.get("value")) in {normal(v) for v in values}, f"Canonical value is not legitimate: {qid}")
            require(set(a.get("source_ids", [])).issubset(rmap), f"Unknown source IDs: {qid}")
            require(a.get("support_grade") in {"unreviewed", "strong", "moderate", "weak", "insufficient", "contradiction"}, f"Invalid support grade: {qid}")
    return {"status": "pass" if not errors else "fail", "errors": errors, "warnings": warnings,
            "actors": len(actors), "questions": len(qs), "records": len(records),
            "field_counts": dict(sorted(Counter(q.get("field") for q in qs).items())),
            "style": style_stats(public),
            "not_validated": ["semantic evidentiary support", "naturalness", "private-role inference from public text", "method advantage", "population representativeness"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public", required=True)
    p.add_argument("--private")
    p.add_argument("--truth")
    p.add_argument("--report")
    p.add_argument("--actors", type=int, default=8)
    p.add_argument("--as-of", default="2026-12-01")
    p.add_argument("--no-schedule-check", action="store_true")
    a = p.parse_args()
    result = validate(read(a.public), read(a.private) if a.private else None,
                      read(a.truth) if a.truth else None, expected_actors=a.actors,
                      as_of=a.as_of, check_schedule=not a.no_schedule_check)
    result["input_sha256"] = {str(Path(v)): hashlib.sha256(Path(v).read_bytes()).hexdigest()
                              for v in [a.public, a.private, a.truth] if v}
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text(text, encoding="utf-8")
    print(text)
    raise SystemExit(0 if result["status"] == "pass" else 1)


if __name__ == "__main__":
    main()
