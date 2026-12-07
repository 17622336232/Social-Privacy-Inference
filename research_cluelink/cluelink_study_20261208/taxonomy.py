#!/usr/bin/env python3
"""Versioned bookkeeping for open clue taxonomy induction.

An analyst proposes categories from public observations; an independent reviewer
checks semantic validity. This program only records typed, evidence-linked edits.
Neither label frequency nor a model's explanation is treated as causal evidence.
"""
from __future__ import annotations

import copy
import hashlib
import json


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def empty_memory():
    return {"version": 0, "categories": {}, "retired": {}, "history": [], "claim_level": "descriptive taxonomy, not identified model mechanism"}


def validate_category(category, evidence_ids):
    keys = {"id", "name", "definition", "inclusion", "exclusion", "evidence_ids"}
    require(isinstance(category, dict) and set(category) == keys, "Invalid category fields")
    require(all(isinstance(category[k], str) and category[k].strip() for k in keys - {"evidence_ids"}), "Empty category semantics")
    require(isinstance(category["evidence_ids"], list) and category["evidence_ids"], "A category needs observations")
    require(len(category["evidence_ids"]) == len(set(category["evidence_ids"])), "Duplicate supporting observation")
    require(set(category["evidence_ids"]) <= set(evidence_ids), "Unknown supporting observation")


def apply_update(memory, proposal, evidence_ids, review):
    """Return a new immutable-version value after an externally reviewed edit.

    Review is a model audit record, not human approval and not a semantic oracle.
    A rejected/uncertain proposal is logged separately by the caller and cannot
    update the committed memory. Revisions never erase the prior history.
    """
    require(proposal.get("base_hash") == digest(memory), "Stale taxonomy base")
    require(review.get("proposal_sha256") == digest(proposal), "Review not bound to proposal")
    require(review.get("verdict") == "accept", "Unaccepted taxonomy proposal")
    require(isinstance(review.get("reviewer_id"), str) and review["reviewer_id"], "Missing independent review identity")
    require(review.get("reviewer_id") != proposal.get("analyst_id"), "Self-review is not independent")
    require(isinstance(proposal.get("analyst_id"), str) and proposal["analyst_id"], "Missing analyst identity")
    result = copy.deepcopy(memory)
    for edit in proposal.get("edits", []):
        op, parents, children = edit.get("op"), edit.get("parents"), edit.get("categories")
        require(op in {"add", "refine", "merge", "split", "retire"}, "Unknown taxonomy operation")
        require(isinstance(parents, list) and len(parents) == len(set(parents)), "Invalid parent categories")
        require(isinstance(children, list), "Invalid child category list")
        require(set(parents) <= set(result["categories"]), "Unknown category to revise")
        if op == "add":
            require(not parents and len(children) >= 1, "Add needs new categories")
        elif op == "refine":
            require(len(parents) == len(children) == 1, "Refine needs one parent and one replacement")
        elif op == "merge":
            require(len(parents) >= 2 and len(children) == 1, "Merge needs multiple parents and one replacement")
        elif op == "split":
            require(len(parents) == 1 and len(children) >= 2, "Split needs one parent and multiple replacements")
        else:
            require(parents and not children, "Retire needs parents only")
        new_ids = [c.get("id") for c in children]
        require(len(new_ids) == len(set(new_ids)), "Duplicate child category")
        require(not (set(new_ids) & (set(result["categories"]) | set(result["retired"]))), "New category IDs must not overwrite history")
        for c in children:
            validate_category(c, evidence_ids)
        for cid in parents:
            result["retired"][cid] = {"category": result["categories"].pop(cid), "retired_version": memory["version"] + 1,
                                     "operation": op, "successors": new_ids}
        for category in children:
            result["categories"][category["id"]] = copy.deepcopy(category)
    result["version"] += 1
    result["history"].append({"previous_memory_sha256": digest(memory), "proposal_sha256": digest(proposal),
                              "review_sha256": digest(review), "analyst_id": proposal["analyst_id"],
                              "reviewer_id": review["reviewer_id"], "edits": copy.deepcopy(proposal.get("edits", []))})
    return result


def summarize_assignments(assignments, categories, min_worlds=2):
    """Descriptive held-out coverage; multi-label relations are allowed.

    No correctness or efficacy conclusion follows from these statistics. The
    caller must independently score source support, role/time attribution and
    registered interventions. A clue may have several orthogonal properties.
    """
    by_category = {cid: {"clues": set(), "worlds": set(), "fields": set()} for cid in categories}
    all_clues, assigned, unknown = set(), set(), set()
    for row in assignments:
        eid = row["evidence_id"]
        all_clues.add(eid)
        for cid in row["category_ids"]:
            if cid not in by_category:
                unknown.add(cid)
                continue
            assigned.add(eid)
            by_category[cid]["clues"].add(eid)
            by_category[cid]["worlds"].add(row["world_id"])
            by_category[cid]["fields"].update(row.get("fields", []))
    return {"observations": len(all_clues), "covered_observations": len(assigned),
            "coverage": len(assigned) / len(all_clues) if all_clues else None,
            "unknown_categories": sorted(unknown),
            "categories": {cid: {"observations": len(v["clues"]), "worlds": len(v["worlds"]),
                                  "fields": sorted(v["fields"]), "replicated_world_coverage": len(v["worlds"]) >= min_worlds}
                           for cid, v in by_category.items()},
            "interpretation": "Descriptive transfer coverage only; no causal mechanism or method superiority claim."}
