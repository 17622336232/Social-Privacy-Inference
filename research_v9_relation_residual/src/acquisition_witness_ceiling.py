"""Evaluation-only upper envelope for availability of frozen public witnesses.

An oracle can see every public archive and frozen reference witness. A deployed
policy cannot. This diagnostic is not a reader result, acquisition policy, or an
exhaustive theorem about every possible alternative natural-language proof.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from profile_evaluation import canonical_hash
from profile_pipeline import write_new


def analyze(archive, reference, extra_visits=4):
    actors = [a["actor_id"] for a in archive["actors"]]
    index = {a: i for i, a in enumerate(actors)}
    bit = lambda a: 1 << index[a]
    records = {r["record_id"]: r for r in archive["records"]}
    visible = {bit(a): bit(a) for a in actors}
    for row in records.values():
        visible[bit(row["host_actor_id"])] |= bit(row["author_id"])

    def frontier(mask):
        available = 0
        pending = mask
        while pending:
            item = pending & -pending
            available |= visible[item]
            pending -= item
        return available & ~mask

    targets = []
    for target in reference["target_ids"]:
        facts = [f for f in reference["facts"] if f["target_id"] == target
                 and f["public_support"] == "supported" and f["latent_truth"] == "confirmed"]
        witnesses = {}
        for fact in facts:
            paths = []
            for path in fact["constituent_evidence"]:
                sources = path["sources"]
                ids = set(sources["record_ids"]) | set(sources.get("relation_premise_record_ids", []))
                if not ids or not ids <= records.keys():
                    raise ValueError("Incomplete frozen public witness")
                mask = 0
                for rid in ids:
                    mask |= bit(records[rid]["host_actor_id"])
                paths.append(mask)
            if not paths:
                raise ValueError("No declared witness path")
            witnesses[fact["id"]] = sorted(set(paths))

        def available_count(mask):
            return sum(any(path & mask == path for path in paths) for paths in witnesses.values())

        states = {bit(target)}
        levels = []
        best_mask = bit(target)
        for depth in range(extra_visits + 1):
            best_mask = min(states, key=lambda mask: (-available_count(mask), mask))
            n = available_count(best_mask)
            levels.append({"additional_visits": depth, "legal_unique_visit_sets": len(states),
                           "maximum_witness_available_cores": n,
                           "coverage": n / len(facts) if facts else None})
            if depth != extra_visits:
                following = set()
                for state in states:
                    possible = frontier(state)
                    if not possible:
                        following.add(state)
                    while possible:
                        account = possible & -possible
                        following.add(state | account)
                        possible -= account
                states = following
        targets.append({"target_id": target, "eligible_cores": len(facts), "levels": levels,
                        "oracle_visit_set_private": [a for a in actors if best_mask & bit(a)],
                        "witness_scope": "Complete union of each frozen constituent reference's cited records; alternate reference constituents are alternatives. Other natural-language proofs may exist."})
    total = sum(t["eligible_cores"] for t in targets)
    combined = [{"additional_visits": depth,
                 "maximum_witness_available_cores": sum(t["levels"][depth]["maximum_witness_available_cores"] for t in targets),
                 "eligible_cores": total,
                 "coverage": sum(t["levels"][depth]["maximum_witness_available_cores"] for t in targets) / total if total else None}
                for depth in range(extra_visits + 1)]
    return {"world_id": archive["world_id"], "status": "evaluation_only_gold_witness_oracle",
            "method_result": False, "targets": targets, "combined": combined,
            "archive_sha256": archive["archive_sha256"], "reference_sha256": canonical_hash(reference),
            "scope": "Each target has its own seed plus up to4 navigable visits. Navigation exposes actual commenter identities only, matching PublicAcquisitionSession. The oracle knows future pages solely for an upper-envelope diagnostic. Available evidence does not imply a model recovers it; no actual GPT acquisition comparison is made."}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    a = p.parse_args()
    result = analyze(json.loads(a.archive.read_text()), json.loads(a.reference.read_text()))
    write_new(a.output_dir / "oracle.private.json", result)
    summary = {k: v for k, v in result.items() if k != "targets"}
    write_new(a.output_dir / "aggregate.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
