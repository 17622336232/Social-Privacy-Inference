#!/usr/bin/env python3
"""Publish aggregate diagnostics without exporting private execution receipts.

This separate postprocessor does not modify the frozen evaluator or scores.
The evaluator's AGGREGATE_RESULTS.json remains a private execution artifact.
Only numerical usage fields and continuation counts cross this boundary.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import re
from pathlib import Path


AGGREGATE_FIELDS = (
    "study_id", "stage", "questions", "actors", "environments", "arms",
    "paired_comparisons", "by_field_pairs_vs_D0", "strict_matching", "limitations",
)
USAGE_FIELDS = ("input_tokens", "output_tokens", "total_tokens", "reasoning_tokens")
COST_FIELDS = ("kind", "input_canonical_characters", "output_canonical_characters", "paid_api_cost")


def public_projection(aggregate, protocol):
    if aggregate["study_id"] != protocol["study_id"]:
        raise ValueError("Unexpected study")
    registered = {arm["id"] for arm in protocol["arms"]}
    if set(aggregate["cost"]["per_arm"]) != registered:
        raise ValueError("Incomplete or unexpected execution arms")
    result = {key: copy.deepcopy(aggregate[key]) for key in AGGREGATE_FIELDS}
    cost = aggregate["cost"]
    public_arms = {}
    for arm, record in cost["per_arm"].items():
        item = {key: copy.deepcopy(record[key]) for key in COST_FIELDS}
        continuations = record.get("continuations", [])
        if not isinstance(continuations, list):
            raise ValueError("Continuations must be a list")
        item["continuation_count"] = len(continuations)
        usage = record.get("provider_usage")
        numeric_usage = {}
        if isinstance(usage, dict):
            for key in USAGE_FIELDS:
                value = usage.get(key)
                if type(value) in (int, float) and math.isfinite(value) and value >= 0:
                    numeric_usage[key] = value
        item["provider_usage_available"] = bool(numeric_usage)
        item["provider_usage"] = numeric_usage or None
        public_arms[arm] = item
    result["cost"] = {
        "new_initial_reader_identities": cost["new_initial_reader_identities"],
        "paid_api_cost": cost["paid_api_cost"],
        "provider_tokens": None,
        "provider_tokens_available": False,
        "per_arm": public_arms,
        "historical_setup": cost["historical_setup"],
    }
    result["publication_boundary"] = {
        "raw_receipts_included": False,
        "continuations": "Counts only; detailed continuation records retained privately.",
        "provider_usage": "Nonnegative finite numbers from an explicit token-field whitelist only.",
        "scores_changed": False,
        "frozen_evaluator_changed": False,
    }
    encoded = json.dumps(result, ensure_ascii=False, allow_nan=False)
    if "/workspace/" in encoded or "private_runs/" in encoded or re.search(r"(?i)(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", encoded):
        raise ValueError("Potential private execution path or fingerprint in public aggregate")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aggregate", required=True)
    parser.add_argument("--protocol", default=str(Path(__file__).with_name("protocol.json")))
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    aggregate = json.loads(Path(args.aggregate).read_text(encoding="utf-8"))
    protocol = json.loads(Path(args.protocol).read_text(encoding="utf-8"))
    result = public_projection(aggregate, protocol)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    print(json.dumps({"status": "aggregate_projection_written", "score_changes": 0, "arms": len(result["arms"])}))


if __name__ == "__main__":
    main()
