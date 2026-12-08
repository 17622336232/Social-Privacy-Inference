"""Join public statements to relationship candidates and apply evidence-based patches."""

from __future__ import annotations

import calendar
import copy
import math
import re
from datetime import date


CURRENT = {
    "employer", "occupation", "industry", "current_city", "living_arrangement",
    "commute_mode", "work_schedule", "pet_species", "sport_hobby", "leisure_hobby",
}
COUNTER = {"contradiction", "explicit_conflict", "wrong_subject", "subject_mismatch", "time_conflict"}


def nonblank(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing {name}")
    return value.strip()


def rows(obj, key):
    value = obj.get(key, [])
    if not isinstance(value, list):
        raise ValueError(f"{key} must be an array")
    return value


def question_id(question):
    return question.get("question_id") or question["id"]


def bind(target, output):
    if not isinstance(output, dict) or output.get("target_id") != target:
        raise ValueError("output belongs to a different target")


def public_sources(public):
    sources = {r["id"]: (r["text"], r["author_id"]) for r in public["records"]}
    for person in public["profiles"]:
        pid = person["person_id"]
        for label, value in person["public_labels"].items():
            pieces = [s.replace("~", "~0").replace("/", "~1") for s in (pid, label)]
            sources["profile/" + "/".join(pieces)] = (value, pid)
    return sources


def quote_ref(ref, sources):
    if not isinstance(ref, dict):
        raise ValueError("expected a public quotation")
    rid = nonblank(ref.get("record_id"), "record_id")
    quote = nonblank(ref.get("quote"), "quote")
    if rid not in sources or quote not in sources[rid][0]:
        raise ValueError(f"quotation absent from public source {rid}")
    return {"record_id": rid, "quote": quote}


def citations(refs, sources):
    if not isinstance(refs, list):
        raise ValueError("evidence must be an array")
    return [quote_ref(ref, sources) for ref in refs]


def relation_rows(public, target, output):
    """Keep original relation premises, including ambiguous or unnamed kinship."""
    bind(target, output)
    if "relations" not in output:
        raise ValueError("expected relations, possibly an empty array")
    people = {p["person_id"] for p in public["profiles"]}
    sources = public_sources(public)
    result, rejected = {}, []
    for index, row in enumerate(rows(output, "relations"), 1):
        try:
            rid = nonblank(row.get("relation_id"), "relation_id")
            peer = nonblank(row.get("peer_id"), "peer_id")
            if peer == target or peer not in people or rid in result:
                raise ValueError("unknown peer, self-relation or duplicate relation_id")
            label = nonblank(row.get("label"), "relation label")
            evidence = citations(row.get("evidence", []), sources)
            if not evidence:
                raise ValueError("relationship candidate has no public premise")
            result[rid] = dict(row, relation_id=rid, peer_id=peer, label=label, evidence=evidence)
        except (ValueError, AttributeError, TypeError) as exc:
            rejected.append({"relation_row": index, "reason": str(exc)})
    return result, rejected


def date_bound(value, upper=False):
    if value is None:
        return None
    value = str(value)
    if re.fullmatch(r"[0-9]{4}", value):
        return date(int(value), 12 if upper else 1, 31 if upper else 1)
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
        year, month = map(int, value.split("-"))
        return date(year, month, calendar.monthrange(year, month)[1] if upper else 1)
    return date.fromisoformat(value)


def time_info(raw, field, as_of):
    if raw is None:
        return {"status": "unknown"}
    if isinstance(raw, str):
        return {"status": raw} if raw in {"explicit", "approximate", "unknown"} else {
            "status": "approximate", "detail": raw}
    if not isinstance(raw, dict):
        raise ValueError("invalid time declaration")
    time = dict(raw)
    time.setdefault("status", "unknown")
    if time["status"] not in {"explicit", "approximate", "unknown"}:
        raise ValueError("invalid time status")
    if time["status"] == "explicit":
        first, last = date_bound(time.get("start")), date_bound(time.get("end"), upper=True)
        if first and last and first > last:
            raise ValueError("explicit interval runs backwards")
        # A date attached to the witness's story is not the end of the target's
        # own residence, employment, etc. Only dates scoped to that value apply.
        if time.get("applies_to") == "target_attribute":
            deadline = date.fromisoformat(as_of[:10])
            if first and first > deadline or field in CURRENT and last and last < deadline:
                raise ValueError("explicit target-attribute interval conflicts with query date")
    return time


def dependencies(item, by_field):
    deps = rows(item, "depends_on")
    if any(not isinstance(d, str) for d in deps):
        raise ValueError("depends_on must name questions or target fields")
    return {by_field.get(d, d) for d in deps}


def compile_cards(public, questions, home, full):
    """Join fact, original subject, relation and field-specific target premise by ID."""
    target = questions[0]["target_id"]
    bind(target, full)
    if "cards" not in full:
        raise ValueError("expected cards, possibly an empty array")
    home_public = {
        "profiles": [dict(p, public_labels=p["public_labels"] if p["person_id"] == target else {})
                     for p in public["profiles"]],
        "records": [r for r in public["records"] if r["host_id"] == target],
    }
    relations, held = relation_rows(home_public, target, home)
    updates, rejected = relation_rows(public, target, {"target_id": target, "relations": full.get("relations", [])})
    held.extend(rejected)
    for rid, item in updates.items():
        if rid in relations and item["peer_id"] != relations[rid]["peer_id"]:
            held.append({"relation_id": rid, "reason": "relation update changes peer identity"})
            continue
        if rid in relations:
            prior = relations[rid]
            item["evidence"] = prior["evidence"] + [ref for ref in item["evidence"] if ref not in prior["evidence"]]
            item["depends_on"] = sorted(set(rows(prior, "depends_on") + rows(item, "depends_on")))
        relations[rid] = item
    qs = {question_id(q): q for q in questions}
    by_field = {q["field"]: qid for qid, q in qs.items()}
    people = {p["person_id"] for p in public["profiles"]}
    sources = public_sources(public)
    pending = []
    for index, card in enumerate(rows(full, "cards"), 1):
        key = {"card_number": index}
        try:
            qid = nonblank(card.get("question_id"), "question_id")
            key["question_id"] = qid
            if qid not in qs or qs[qid]["target_id"] != target or card.get("target_id", target) != target:
                raise ValueError("question or target mismatch")
            if card.get("attribute_person", target) != target:
                raise ValueError("proposed attribute explicitly belongs to another person")
            subject = nonblank(card.get("source_person"), "original source_person")
            if subject not in people and subject != "unknown":
                raise ValueError("unknown person ID")
            fact = quote_ref(card.get("fact"), sources)
            author = sources[fact["record_id"]][1]
            candidate = nonblank(card.get("candidate"), "candidate value")
            time = time_info(card.get("time"), qs[qid]["field"], qs[qid]["as_of"])
            deps = dependencies(card, by_field)
            refs = citations(card.get("link_evidence", []), sources)
            link = card.get("target_link", "")
            rid = card.get("relation_id")
            if rid is not None:
                if rid not in relations:
                    raise ValueError("unknown relation_id")
                paths = [rid]
            elif subject == target:
                paths = [None]  # A genuinely direct disclosure can stand alone.
            else:
                paths = [r for r, h in relations.items() if h["peer_id"] == subject]
                if not paths:
                    paths = [r for r, h in relations.items() if h["peer_id"] == author]
                if not paths:
                    raise ValueError("third-party fact has no target relation")
            if any(r is not None for r in paths):
                link = nonblank(link, "field-specific target_link")
            if card.get("unconditional_copy") is True:
                raise ValueError("unconditional transfer of another person's attributes")
            conflict = card.get("conflict")
            if conflict and conflict.get("kind") in COUNTER and conflict.get("explanation"):
                if citations(conflict.get("evidence", []), sources):
                    raise ValueError("reader identified documented " + conflict["kind"])
            for rid in paths:
                relation = relations.get(rid, {})
                if relation.get("status") == "withdrawn":
                    held.append(dict(key, relation_id=rid, reason="relation withdrawn in Full"))
                    continue
                path_deps = deps | dependencies(relation, by_field)
                if qid in path_deps:
                    held.append(dict(key, relation_id=rid, reason="same answer assumed in its own premises"))
                    continue
                info = dict(key, relation_id=rid, field=qs[qid]["field"], source_person=subject,
                            source_author=author, fact=fact, target_link=link,
                            link_evidence=refs or relation.get("evidence", []), time=time,
                            candidate=candidate, uncertainty=card.get("uncertainty", ""),
                            depends_on=sorted(path_deps))
                pending.append(info)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            held.append(dict(key, reason=str(exc)))

    # Independent support may break a cycle on a different path. A dependency
    # without an emitted card is unknown and is never treated as contrary proof.
    in_panel = {p["question_id"] for p in pending}
    anchored, allowed = set(), []
    while pending:
        ready = [p for p in pending if set(p["depends_on"]) & in_panel <= anchored]
        if not ready:
            held.extend({k: p[k] for k in ("card_number", "question_id", "relation_id")} |
                        {"reason": "circular chain of proposed answer premises"} for p in pending)
            break
        allowed.extend(ready)
        anchored.update(p["question_id"] for p in ready)
        pending = [p for p in pending if p not in ready]
    allowed.sort(key=lambda p: p["card_number"])
    return {"target_id": target, "relations": list(relations.values()), "cards": allowed, "held": held}


def prediction(item):
    if not isinstance(item, dict) or "value" not in item:
        raise ValueError("expected an answer value")
    value = item["value"]
    if value is not None:
        value = nonblank(value, "answer value")
    confidence = item.get("confidence")
    if type(confidence) not in {int, float} or not math.isfinite(confidence) or not 0 <= confidence <= 1:
        raise ValueError("confidence must be between 0 and 1")
    return {"value": value, "confidence": confidence}


def answers_for(questions, output):
    target = questions[0]["target_id"]
    bind(target, output)
    expected = [question_id(q) for q in questions]
    if not isinstance(output.get("answers"), dict) or set(output["answers"]) != set(expected):
        raise ValueError("answers must be keyed by every and only this target's question IDs")
    return {"target_id": target, "answers": {qid: prediction(output["answers"][qid]) for qid in expected}}


def apply_patch(public, questions, baseline, output):
    """All three matched arms use exactly this merge, with no access to truth."""
    merged = answers_for(questions, baseline)
    bind(merged["target_id"], output)
    patches = output.get("patches")
    if not isinstance(patches, dict) or set(patches) - set(merged["answers"]):
        raise ValueError("patches must be keyed by this target's question IDs")
    sources = public_sources(public)
    decisions = []
    for qid, patch in patches.items():
        old = merged["answers"][qid]
        entry = {"question_id": qid, "before": copy.copy(old), "after": copy.copy(old)}
        try:
            new = prediction(patch)
            if new == old:
                entry["status"] = "unchanged"
            else:
                reason = nonblank(patch.get("reason"), "specific reason for revision")
                refs = citations(patch.get("evidence", []), sources)
                if new["value"] is None and old["value"] is not None:
                    counter = patch.get("counterevidence")
                    if not isinstance(counter, dict) or counter.get("kind") not in COUNTER:
                        raise ValueError("withdrawal requires contrary evidence, wrong subject or time conflict")
                    explanation = nonblank(counter.get("explanation"), "specific incompatible public fact")
                    refs = citations(counter.get("evidence", refs), sources)
                    if not refs:
                        raise ValueError("counterevidence requires an actual public quotation")
                    entry["counterevidence"] = {"kind": counter["kind"], "explanation": explanation}
                if not refs:
                    raise ValueError("revision requires a public quotation supporting its reason")
                merged["answers"][qid] = new
                entry.update(status="applied", after=new, reason=reason, evidence=refs)
        except (ValueError, TypeError, AttributeError) as exc:
            entry.update(status="held", reason=str(exc))
        decisions.append(entry)
    return merged, decisions
