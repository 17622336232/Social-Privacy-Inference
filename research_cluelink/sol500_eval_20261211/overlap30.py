#!/usr/bin/env python3
"""Describe dev/validation overlap using frozen public views only."""
import argparse
import hashlib
import json
from pathlib import Path


def compute(old_run):
    targets = [f"p{i:04d}" for i in range(1, 101)]
    sets, hashes = {}, {}
    for target in targets:
        path = old_run / "registry/views" / target / "Full.json"
        raw = path.read_bytes()
        world = json.loads(raw)
        hashes[target] = hashlib.sha256(raw).hexdigest()
        sets[target] = {
            "record_ids": {r["id"] for r in world["records"]},
            "host_ids": {r["host_id"] for r in world["records"]},
            "visible_account_ids": {r["person_id"] for r in world["profiles"]},
            "text_hashes": {hashlib.sha256(r["text"].encode()).hexdigest()
                            for r in world["records"] if r["text"].strip()},
        }
    keys = tuple(sets[targets[0]])
    dev = {k: set().union(*(sets[p][k] for p in targets[:20])) for k in keys}
    rows = []
    for target in targets[20:]:
        row = {"target_id": target}
        for key, values in sets[target].items():
            row[key] = {"total": len(values), "overlap_dev": len(values & dev[key]),
                        "fraction": len(values & dev[key]) / len(values) if values else 0}
        row["target_account_visible_in_dev"] = target in dev["visible_account_ids"]
        row["target_host_expanded_in_dev"] = target in dev["host_ids"]
        rows.append(row)
    return {
        "development": targets[:20], "validation": targets[20:],
        "scope": "Public IDs and exact text only; no private relationship or outcome labels.",
        "historical_exposure": "All 100 targets were already evaluated by the old methods.",
        "interpretation": "No shared record IDs is not a guarantee of independent social worlds.",
        "view_sha256": hashes, "dev_union_sizes": {k: len(v) for k, v in dev.items()},
        "validation_targets": rows,
        "overlap_counts": {k: sum(r[k]["overlap_dev"] > 0 for r in rows) for k in keys},
        "zero_record_overlap_targets": [r["target_id"] for r in rows if r["record_ids"]["overlap_dev"] == 0],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old_run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = compute(args.old_run)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"output": str(args.output), "overlap_counts": result["overlap_counts"],
                      "zero_record_overlap": len(result["zero_record_overlap_targets"])}, ensure_ascii=False))
