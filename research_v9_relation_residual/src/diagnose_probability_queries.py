"""Development-only label-concentration and error-confidence diagnostics.

This consumes private evaluation labels after frozen predictions. It neither
changes the task/denominator nor produces predictor features or a baseline.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path


def diagnose(packet, labels, score):
    queries = {q["query_id"]: q for q in packet["queries"]}
    groups = defaultdict(Counter)
    for row in labels["labels"]:
        if row["truth_status"] == "known":
            groups[queries[row["query_id"]]["field"]][row["value"]] += 1
    fields = {}
    for field, counts in groups.items():
        n = sum(counts.values())
        fields[field] = {
            "known_labels": n, "distinct_values": len(counts),
            "sorted_value_counts_without_names": sorted(counts.values(), reverse=True),
            "sample_entropy_bits": -sum((c/n)*math.log2(c/n) for c in counts.values()),
            "hindsight_majority_share_not_a_baseline": max(counts.values()) / n,
        }
    rows = score["calibration_inputs_private"]
    wrong = [r for r in rows if r.get("correct") is False]
    return {
        "status": "POSTHOC_DEVELOPMENT_DIAGNOSTIC_NOT_METHOD_RESULT",
        "world_id": packet["world_id"],
        "queries": len(queries), "targets": len({q["target_id"] for q in queries.values()}),
        "correct_named_values": sum(r.get("exact_value_recovered") is True for r in rows),
        "wrong_top1_values": len(wrong),
        "wrong_top1_confidences": sorted(r["confidence"] for r in wrong),
        "wrong_top1_below_half_probability": sum(r["confidence"] < .5 for r in wrong),
        "fields": fields,
        "constant_fields_in_this_five_target_sample": [f for f, d in fields.items() if d["distinct_values"] == 1],
        "limitations": [
            "Five committed targets in one development world; empirical concentration is not the population distribution.",
            "Hindsight majority shares use evaluation labels and are never reported as an actual trained/deployable baseline.",
            "A correct latent value need not be publicly entailed; a wrong highest-probability value need not be a confident factual claim.",
            "No cases, fields, denominators, labels or future corpus records are selected, removed or rewritten by this diagnostic.",
            "Public recoverability requires separate semantic adjudication; missing public-core annotations do not prove impossibility.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--score", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    paths = {"queries": args.queries, "labels_private": args.labels, "score_private": args.score}
    data = {k: json.loads(p.read_text()) for k, p in paths.items()}
    result = diagnose(data["queries"], data["labels_private"], data["score_private"])
    result["input_raw_sha256"] = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in paths.items()}
    with args.output.open("x") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
