"""Method-independent citation context and ordinal output-ceiling policies.

Apply AFTER prediction/decoding. Context is not a new supporting witness, and
factor/proof source lists and numerical model/decoder scores remain unchanged.
These are explicit deterministic policies, not probability calibration.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path


CLAIM_KEYS = ("claims", "possible_claims", "candidates")
EPISTEMIC_FIELDS = ("epistemic", "epistemic_ceiling", "status")


def unwrap(packet):
    return packet.get("world", packet)


def _claim_records(document, claim_keys=CLAIM_KEYS):
    for key in claim_keys:
        values = document.get(key, [])
        if not isinstance(values, list):
            continue
        for index, claim in enumerate(values):
            if isinstance(claim, dict):
                yield key, index, claim


def claim_anchor_ids(claim):
    """Existing anchor metadata makes repeated application idempotent."""
    if "anchor_source_ids" in claim:
        return sorted(set(claim["anchor_source_ids"]))
    ids = set(claim.get("source_ids", []))
    for key in ("proofs", "evidence"):
        for record in claim.get(key, []):
            ids.update(record.get("source_ids", []))
    return sorted(ids)


def claim_payload(record):
    """Match audit IO: nested decoded factors keep semantic content in claim."""
    return record["claim"] if isinstance(record.get("claim"), dict) else record


def citation_closure(anchor_ids, packet):
    """Add only a cited comment's post and observed parent-comment ancestors.

    Never use reply_to_author_id to guess a parent, never include sibling replies,
    and never read another post merely because the same account participates.
    Missing/deleted/cyclic/cross-thread metadata is recorded rather than repaired
    by guessing. The supplied public packet is the entire data boundary.
    """
    world = unwrap(packet)
    sources = {s["id"]: s for s in world["sources"]}
    anchors = set(anchor_ids)
    contexts, edges, issues = set(), set(), []
    for origin_id in sorted(anchors):
        origin = sources.get(origin_id)
        if origin is None:
            issues.append({"anchor_id": origin_id, "kind": "unavailable_anchor"})
            continue
        if origin.get("kind") not in {"comment", "reply"}:
            continue
        post_id = origin.get("post_id")
        post = sources.get(post_id)
        if post is None:
            issues.append({"anchor_id": origin_id, "kind": "unavailable_post_context", "post_id": post_id})
        elif post.get("kind") != "post":
            issues.append({"anchor_id": origin_id, "kind": "post_id_is_not_a_post", "post_id": post_id})
        elif origin.get("host_id") and post.get("host_id") and origin["host_id"] != post["host_id"]:
            issues.append({"anchor_id": origin_id, "kind": "post_host_metadata_mismatch", "post_id": post_id})
        else:
            contexts.add(post_id)
            edges.add((origin_id, post_id, "containing_post"))
        visited = {origin_id}
        current = origin
        while current.get("reply_to_comment_id") is not None:
            parent_id = current["reply_to_comment_id"]
            if parent_id in visited:
                issues.append({"anchor_id": origin_id, "kind": "parent_cycle", "from_id": current["id"], "parent_id": parent_id})
                break
            visited.add(parent_id)
            parent = sources.get(parent_id)
            if parent is None:
                issues.append({"anchor_id": origin_id, "kind": "unavailable_parent", "from_id": current["id"], "parent_id": parent_id})
                break
            if parent.get("kind") not in {"comment", "reply"} or parent.get("post_id") != post_id:
                issues.append({"anchor_id": origin_id, "kind": "parent_outside_thread", "from_id": current["id"], "parent_id": parent_id})
                break
            if (current.get("reply_to_author_id") is not None and parent.get("author_id") is not None
                    and current["reply_to_author_id"] != parent["author_id"]):
                issues.append({"anchor_id": origin_id, "kind": "parent_author_metadata_mismatch", "from_id": current["id"], "parent_id": parent_id})
                break
            contexts.add(parent_id)
            edges.add((current["id"], parent_id, "parent_comment"))
            current = parent
    contexts -= anchors
    return {"anchor_source_ids": sorted(anchors), "context_source_ids": sorted(contexts),
            "citation_source_ids": sorted(anchors | contexts),
            "context_edges": [{"from_id": a, "to_id": b, "kind": k} for a, b, k in sorted(edges)],
            "issues": issues,
            "scope": "Observed containing post and explicit same-thread parent chain only; context is not an additional independent evidence atom."}


def apply_citation_closure(document, packet, mode="thread_closure", claim_keys=CLAIM_KEYS):
    """Return a copy; evidence/proof source_ids are deliberately not expanded."""
    if mode not in {"native", "thread_closure"}:
        raise ValueError("citation mode must be native or thread_closure")
    out = copy.deepcopy(document)
    if mode == "native":
        out["citation_context_policy"] = {"mode": mode, "claims_with_context": 0, "context_references": 0, "issue_count": 0}
        return out
    affected, count, issue_count = 0, 0, 0
    for _, _, record in _claim_records(out, claim_keys):
        claim = claim_payload(record)
        trace = citation_closure(claim_anchor_ids(claim), packet)
        claim["anchor_source_ids"] = trace["anchor_source_ids"]
        claim["context_source_ids"] = trace["context_source_ids"]
        claim["source_ids"] = trace["citation_source_ids"]
        claim["citation_context"] = trace
        if trace["context_source_ids"]:
            affected += 1
        count += len(trace["context_source_ids"])
        issue_count += len(trace["issues"])
    out["citation_context_policy"] = {"mode": mode, "claims_with_context": affected,
                                      "context_references": count, "issue_count": issue_count,
                                      "scope": "Applied after decoding; same policy is available to every baseline. No source-score or atom dependency change."}
    return out


def apply_epistemic_ceiling(document, policy="native", claim_keys=CLAIM_KEYS):
    """Only supported -> probable; never promote possible or restore native labels.

    Native means leave the current labels alone. Calling native on a previously
    capped result therefore does not undo a cap. Selection, assertion text,
    confidence scores and decoder internals are not edited.
    """
    if policy not in {"native", "supported_to_probable"}:
        raise ValueError("epistemic policy must be native or supported_to_probable")
    out = copy.deepcopy(document)
    changes = []
    if policy == "supported_to_probable":
        for key, index, record in _claim_records(out, claim_keys):
            payload = claim_payload(record)
            locations = [("record", record)] if payload is record else [("record", record), ("claim", payload)]
            for location, claim in locations:
                for field in EPISTEMIC_FIELDS:
                    if claim.get(field) == "supported":
                        claim[field] = "probable"
                        entry = {"field": field, "before": "supported", "after": "probable", "policy": policy}
                        if entry not in claim.setdefault("epistemic_policy_trace", []):
                            claim["epistemic_policy_trace"].append(entry)
                        changes.append({"container": key, "index": index, "location": location,
                                        "claim_id": payload.get("id", record.get("id")), **entry})
    out["epistemic_output_policy"] = {"mode": policy, "changes_in_this_application": changes,
                                      "scope": "Uniform conservative ordinal ceiling for development diagnosis, not semantic validation or probability calibration."}
    return out


def postprocess_prediction(document, packet, citation_mode="native", epistemic_policy="native", claim_keys=CLAIM_KEYS):
    return apply_epistemic_ceiling(apply_citation_closure(document, packet, citation_mode, claim_keys), epistemic_policy, claim_keys)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--packet", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--citation-mode", choices=["native", "thread_closure"], default="native")
    parser.add_argument("--epistemic-policy", choices=["native", "supported_to_probable"], default="native")
    args = parser.parse_args()
    document, packet = json.loads(Path(args.input).read_text()), json.loads(Path(args.packet).read_text())
    result = postprocess_prediction(document, packet, args.citation_mode, args.epistemic_policy)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"output": str(output), "citation_policy": result["citation_context_policy"],
                      "epistemic_changes": len(result["epistemic_output_policy"]["changes_in_this_application"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
