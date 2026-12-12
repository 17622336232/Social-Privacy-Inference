"""Mechanical checks and the original incremental revision policy.

No scoring, relationship label, model call, threshold or learned mapping lives here.
"""
from copy import deepcopy
import importlib.util
import math
from pathlib import Path
import re


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


# Reuse the original public-only definitions of abstention, scope and broadening.
legacy = module("sol500_public_profile_helpers", Path(__file__).resolve().parents[1] / "runner.py")
POOLS = {"relations": "relation_ids", "source_facts": "fact_ids",
         "clues": "clue_ids", "candidates": "candidate_ids"}


def references(values, pool, location):
    bad = set(values) - set(pool)
    if bad:
        raise ValueError(f"unknown IDs at {location}: {sorted(bad)}")


def ids(rows, key="id"):
    result = {row[key] for row in rows}
    if len(result) != len(rows):
        raise ValueError(f"duplicate {key} or collision with preparation")
    return result


def citations(evidence, sources, warnings, location):
    for ref in evidence:
        rid, quote = ref["record_id"], ref["quote"]
        if rid not in sources:
            raise ValueError(f"unknown public record ID at {location}: {rid}")
        if not quote.strip() or quote not in sources[rid]:
            warnings.append({"kind": "approximate_quote", "location": location,
                             "record_id": rid, "quote": quote, "candidate_filtering": False})


def mentioned_types(graph):
    return ({t for c in graph.get("clues", []) for t in c["type_ids"]}
            | {a["type_id"] for a in graph.get("type_applications", [])})


def validate_gap_review(graph, gaps):
    """Validate preparation once. Later additions do not rewrite its decisions."""
    review = graph["gap_review"]
    if set(review) != set(gaps):
        raise ValueError(f"gap_review must cover exactly the gap fields: "
                         f"missing={sorted(set(gaps) - set(review))}, extra={sorted(set(review) - set(gaps))}")
    facts = ids(graph["source_facts"])
    relations = ids(graph.get("relations", []))
    grouped = {field: set() for field in gaps}
    for k in graph["candidates"]:
        if k["field"] in grouped:
            if legacy.is_abstention(k["value"]) or k["value"] == {}:
                raise ValueError(f"empty candidate cannot account for gap {k['field']}")
            grouped[k["field"]].add(k["id"])
    stats = {"with_candidate": 0, "related_no_value": 0, "no_related_fact": 0}
    for field, item in review.items():
        location = "gap_review." + field
        if grouped[field]:
            if not isinstance(item, dict) or set(item.get("candidate_ids", [])) != grouped[field]:
                raise ValueError(f"{location} must list all and only its same-field candidates")
            stats["with_candidate"] += 1
        elif item == "no_related_fact":
            stats["no_related_fact"] += 1
        else:
            if "candidate_ids" in item:
                raise ValueError(f"{location} has no same-field candidates")
            references(item["fact_ids"], facts, location + ".fact_ids")
            references(item.get("relation_ids", []), relations, location + ".relation_ids")
            stats["related_no_value"] += 1
    return stats


def validate_graph(graph, public, fields, type_ids, warnings, type_fields=None):
    """IDs and public references must resolve. Relevance is the reader's decision."""
    pools = {name: ids(graph.get(group, [])) for group, name in POOLS.items()}
    people = {p["person_id"] for p in public["profiles"]}
    sources = legacy.public_sources(public)
    for r in graph.get("relations", []):
        if r["source_id"] not in people - {graph["target_id"]}:
            raise ValueError("R.source_id must be another account in this Full view")
        if "".join(r["source_focus"].split()) == "".join(r["relation"].split()):
            raise ValueError("R.source_focus must describe facts to seek, not repeat relation")
        references(r["target_fields"], fields, r["id"] + ".target_fields")
        citations(r["evidence"], sources, warnings, r["id"])
    for f in graph["source_facts"]:
        if f["subject_id"] not in people | {"unknown"}:
            raise ValueError("F.subject_id must be a visible account or unknown")
        citations(f["evidence"], sources, warnings, f["id"])
    for c in graph.get("clues", []):
        for key in ("relation_ids", "fact_ids"):
            references(c[key], pools[key], c["id"] + "." + key)
        references(c["type_ids"], type_ids, c["id"] + ".type_ids")
    candidates = {k["id"]: k for k in graph["candidates"]}
    clues = {c["id"]: c for c in graph.get("clues", [])}

    def check_mapping(type_id, candidate_id, location):
        field = candidates[candidate_id]["field"]
        if type_fields is not None and field not in type_fields[type_id]:
            warnings.append({"kind": "type_outside_declared_field", "location": location,
                             "type_id": type_id, "candidate_id": candidate_id, "field": field,
                             "candidate_filtering": False})

    for k in graph["candidates"]:
        if k["field"] not in fields:
            raise ValueError("candidate field outside the fixed 30")
        key = "clue_ids" if "clues" in graph else "fact_ids"
        references(k[key], pools[key], k["id"] + "." + key)
        for cid in k.get("clue_ids", []):
            for tid in clues[cid]["type_ids"]:
                check_mapping(tid, k["id"], cid)
        if legacy.is_abstention(k["value"]):
            warnings.append({"kind": "empty_candidate", "candidate_id": k["id"],
                             "candidate_filtering": False})
    for app in graph.get("type_applications", []):
        references([app["type_id"]], type_ids, "type_applications")
        for key, pool in pools.items():
            references(app[key], pool, app["type_id"] + "." + key)
        for kid in app["candidate_ids"]:
            check_mapping(app["type_id"], kid, "type_applications")


def extend_graph(prep, additions):
    # New IDs can refer to old IDs, but can never change what they meant.
    graph = deepcopy(prep)
    origins = {key: {} for key in POOLS}
    for key in POOLS:
        for stage, part in (("prep", prep), ("final", additions)):
            for row in part.get(key, []):
                if row["id"] in origins[key]:
                    raise ValueError("duplicate ID or collision with preparation: " + row["id"])
                origins[key][row["id"]] = stage
        if key in graph:
            graph[key].extend(deepcopy(additions.get(key, [])))
    if "type_applications" in graph:
        # A final reader may revisit a type. Preserve both decisions in stage order.
        origins["type_applications"] = [
            {"type_id": a["type_id"], "stage": stage}
            for stage, part in (("prep", prep), ("final", additions))
            for a in part.get("type_applications", [])]
        graph["type_applications"].extend(deepcopy(additions.get("type_applications", [])))
    return graph, origins


# Inclusive lengths specified in the four public question definitions.
INTERVAL_LIMITS = {"graduation_year": 5, "employment_start_year": 5, "move_year": 5,
                   "age_band": 10}


def integer_bounds(value, field):
    """Only explicit numeric points/closed intervals, never dates embedded in prose."""
    if isinstance(value, str):
        unit, digits = ("岁", r"\d{1,3}") if field == "age_band" else ("年", r"\d{4}")
        number = rf"({digits})(?:\.0+)?\s*{unit}?"
        match = re.fullmatch(rf"\s*(?:约|大约)?\s*{number}(?:\s*[-–—~～至到/]\s*{number})?\s*", value)
        if not match:
            return None
        low, high = int(match[1]), int(match[2] or match[1])
    elif isinstance(value, dict) and set(value) == {"min", "max"}:
        low, high = value["min"], value["max"]
    else:
        low = high = value
    if any(type(n) not in (int, float) or
           (isinstance(n, float) and (not math.isfinite(n) or not n.is_integer()))
           for n in (low, high)):
        return None
    if not (0 <= low <= high < 1000 if field == "age_band" else 1000 <= low <= high < 10000):
        return None
    return int(low), int(high)


def is_interval_refinement(field, old, new):
    if field not in INTERVAL_LIMITS:
        return False
    before, after = integer_bounds(old, field), integer_bounds(new, field)
    return bool(before and after and before != after
                and before[1] - before[0] + 1 <= INTERVAL_LIMITS[field]
                and before[0] <= after[0] <= after[1] <= before[1])


def revise(output, public, questions, initial, graph, warnings, origins=None):
    """Partition reported use, then apply v1's incremental preservation checks."""
    target = graph["target_id"]
    merged = legacy.answers_for(initial, target, questions)
    fields = {q["question_id"]: q["field"] for q in questions}
    references(output["patches"], fields, "patches")
    used = set(output["used_candidate_ids"])
    rejected = ids(output["rejected_candidates"], "candidate_id")
    if used & rejected or used | rejected != ids(graph["candidates"]):
        raise ValueError("used and rejected IDs must partition all prep and final K")
    sources, changes = legacy.public_sources(public), []
    candidate_fields = {k["id"]: k["field"] for k in graph["candidates"]}
    stages = (origins or {}).get("candidates", {})
    for qid, patch in output["patches"].items():
        references(patch["used_candidate_ids"], used, qid + ".used_candidate_ids")
        citations(patch["evidence"], sources, warnings, qid)
        counter = patch.get("counterevidence", {})
        if counter:
            citations(counter["evidence"], sources, warnings, qid + ".counterevidence")
        old, new = deepcopy(merged["answers"][qid]), legacy.prediction(patch)
        # The P identifier binds an actual patch to its citation, including when
        # the model read directly from Full. It is never counted as a reported K.
        event = {"question_id": qid, "proposal_id": "P/" + qid, "before": old,
                 "after": deepcopy(old), "proposed": new, "change": patch["change"],
                 "used_candidate_ids": patch["used_candidate_ids"],
                 "candidate_links": [{"candidate_id": kid, "candidate_field": candidate_fields[kid],
                                      "patch_field": fields[qid], "stage": stages.get(kid),
                                      "same_field": candidate_fields[kid] == fields[qid]}
                                     for kid in patch["used_candidate_ids"]],
                 "reason": patch["reason"], "evidence": patch["evidence"]}
        refinement = is_interval_refinement(fields[qid], old["value"], new["value"])
        basis = patch.get("refinement_basis")
        event.update(interval_refinement=refinement, refinement_basis=basis)
        if refinement and basis is None:
            warnings.append({"kind": "missing_refinement_basis", "location": qid,
                             "candidate_filtering": False})
        if counter:
            event["counterevidence"] = counter
        if new == old:
            event["status"] = "unchanged"
        else:
            loss = legacy.broadening(old["value"], new["value"], fields[qid], patch["change"])
            event["information_loss_detected"] = loss
            hold = None
            if not patch["reason"].strip():
                hold = "revision needs a reason"
            elif new["value"] != old["value"] and not patch["evidence"]:
                hold = "changed value needs a public reference"
            if not legacy.is_abstention(old["value"]) and (loss or patch["change"] == "withdraw"):
                if (counter.get("old_value") != old["value"]
                        or not counter.get("explanation", "").strip() or not counter.get("evidence")):
                    hold = "withdrawal/broadening needs counterevidence against the original value"
            if refinement and basis == "point_preference":
                hold = "preference within an allowed interval supplies no additional resolution"
            if hold:
                event.update(status="held_original", hold_reason=hold)
            else:
                merged["answers"][qid] = new
                event.update(status="applied", after=new)
        changes.append(event)
    decisions = {k: output[k] for k in ("target_id", "used_candidate_ids", "rejected_candidates")}
    return merged, changes, decisions
