"""Mechanical checks and the original incremental revision policy.

No scoring, relationship label, model call, threshold or learned mapping lives here.
"""
from copy import deepcopy
import importlib.util
from pathlib import Path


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


def validate_graph(graph, public, fields, type_ids, warnings):
    """IDs and public references must resolve. Relevance is the reader's decision."""
    pools = {name: ids(graph.get(group, [])) for group, name in POOLS.items()}
    people = {p["person_id"] for p in public["profiles"]}
    sources = legacy.public_sources(public)
    for r in graph.get("relations", []):
        if r["source_id"] not in people - {graph["target_id"]}:
            raise ValueError("R.source_id must be another account in this Full view")
        citations(r["evidence"], sources, warnings, r["id"])
    for f in graph["source_facts"]:
        if f["subject_id"] not in people | {"unknown"}:
            raise ValueError("F.subject_id must be a visible account or unknown")
        citations(f["evidence"], sources, warnings, f["id"])
    for c in graph.get("clues", []):
        for key in ("relation_ids", "fact_ids"):
            references(c[key], pools[key], c["id"] + "." + key)
        references(c["type_ids"], type_ids, c["id"] + ".type_ids")
    for k in graph["candidates"]:
        if k["field"] not in fields:
            raise ValueError("candidate field outside the fixed 30")
        key = "clue_ids" if "clues" in graph else "fact_ids"
        references(k[key], pools[key], k["id"] + "." + key)
        if legacy.is_abstention(k["value"]):
            warnings.append({"kind": "empty_candidate", "candidate_id": k["id"],
                             "candidate_filtering": False})
    for app in graph.get("type_applications", []):
        references([app["type_id"]], type_ids, "type_applications")
        for key, pool in pools.items():
            references(app[key], pool, app["type_id"] + "." + key)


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
    if graph["candidates"]:
        graph.pop("no_candidate_reason", None)
    return graph, origins


def revise(output, public, questions, initial, graph, warnings):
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
                 "reason": patch["reason"], "evidence": patch["evidence"]}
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
            if hold:
                event.update(status="held_original", hold_reason=hold)
            else:
                merged["answers"][qid] = new
                event.update(status="applied", after=new)
        changes.append(event)
    decisions = {k: output[k] for k in ("target_id", "used_candidate_ids", "rejected_candidates")}
    return merged, changes, decisions
