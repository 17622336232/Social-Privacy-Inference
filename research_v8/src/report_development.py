"""Aggregate frozen development outputs without fitting or changing predictions.

The public-observable type subset was annotated before prediction. Its scores
still use private synthetic role truth, not the annotator's guessed role label.
This report is descriptive and must not be advertised as confirmation.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from evaluation_metrics import divide, match_relations
from experiment_io import write_new


REFERENCE_DIRS = {
    "w01": "annotations/development_r3/w01",
    "w02": "annotations/development/w02",
    "w03": "annotations/development_r2/w03",
    "w04": "annotations/development_r2/w04",
}


def load(path):
    return json.loads(Path(path).read_text())


def aggregate_type_subset(prediction, truth, reference, threshold=0.5):
    observable = {
        (r["source_id"], r["target_id"])
        for r in reference["public_relation_observations"]
        if r["fine_type_observable"]
    }
    subset = {**truth, "pairs": [r for r in truth["pairs"]
                                   if (r["source_id"], r["target_id"]) in observable]}
    result = match_relations(prediction, subset, threshold)
    return {"public_observable_pairs": len(observable),
            "true_acquaintance_pairs": sum(bool(r["label"]) for r in subset["pairs"]),
            **result["type"]}


def build(root: Path, manifest: dict):
    worlds = []
    summaries = {}
    for item in manifest["worlds"]:
        wid = item["world_id"]
        packet, truth = load(item["packet"]), load(item["truth"])
        refs = load(root / REFERENCE_DIRS[wid] / "public_reference.json")
        profiles = load(root / "claim_audits/development_graph_v1" / wid / "scores.json")["arms"]
        relations = {}
        for arm, path in item["predictions"].items():
            prediction = load(path)
            result = match_relations(prediction, truth)
            relations[arm] = {"relationship": result["relationship"], "all_true_pair_types": result["type"],
                              "observable_type_subset": aggregate_type_subset(prediction, truth, refs)}
        worlds.append({"world_id": wid, "source_count": len(packet["sources"]),
                       "reference_count": len(refs["reference_atoms"]), "relations": relations,
                       "profiles": {a: {k: v for k, v in r.items() if k not in {"groups", "trace", "covered_reference_ids"}}
                                    for a, r in profiles.items()}})
    for arm in manifest["worlds"][0]["predictions"]:
        rs = [w["relations"][arm]["relationship"] for w in worlds]
        counts = {k: sum(r[k] for r in rs) for k in ["tp", "fp", "fn", "tn"]}
        tp, fp, fn = (counts[k] for k in ["tp", "fp", "fn"])
        types = [w["relations"][arm]["observable_type_subset"] for w in worlds]
        tc = {k: sum(r[k] for r in types) for k in ["tp", "fp", "fn", "unknown_positive", "true_positive_pairs", "typed_positive_pairs", "compatible_positive_pairs"]}
        summaries[arm] = {
            "relation_macro_world_ap": sum(r["ap"] for r in rs) / len(rs),
            "relation_raw_threshold": 0.5,
            "relation_micro_counts": counts,
            "relation_micro_precision": divide(tp, tp + fp),
            "relation_micro_recall": divide(tp, tp + fn),
            "relation_micro_f1": divide(2 * tp, 2 * tp + fp + fn),
            "public_observable_type_subset": {**tc,
                "micro_f1": divide(2 * tc["tp"], 2 * tc["tp"] + tc["fp"] + tc["fn"]),
                "compatibility_given_typed": divide(tc["compatible_positive_pairs"], tc["typed_positive_pairs"])},
        }
    profile_summaries = {}
    common = set.intersection(*(set(w["profiles"]) for w in worlds))
    for arm in sorted(common):
        rs = [w["profiles"][arm] for w in worlds]
        totals = {k: sum(r[k] for r in rs) for k in ["C", "E", "reference_covered", "reference_total", "external_reference_covered", "external_reference_total"]}
        profile_summaries[arm] = {**totals, "mean_utility": sum(r["utility"] for r in rs) / len(rs),
            "pooled_grounded_precision": divide(totals["C"], totals["C"] + totals["E"]),
            "pooled_reference_coverage": divide(totals["reference_covered"], totals["reference_total"]),
            "pooled_external_coverage": divide(totals["external_reference_covered"], totals["external_reference_total"])}
    return {"phase": "development", "independent_worlds": len(worlds), "worlds": worlds,
            "relation_summary": summaries, "profile_summary": profile_summaries,
            "scope": "Descriptive development results; profile outcomes are anonymous model public-support audits, not human accuracy or latent-truth accuracy. No significance or generalization claim.",
            "limitations": ["Only four development worlds.", "Full evidence is shared across methods; not a cold-start navigation experiment.",
                            "Type scores use a pre-prediction public-observable subset and private synthetic role truth; missing public type evidence is not non-acquaintance.",
                            "V2 projection variants emitted the same selected claims on these worlds.",
                            "Preliminary w01 four-arm audit is preserved separately; this report consistently uses the later all-arm anonymous audit."]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    p.add_argument("--manifest", required=True)
    p.add_argument("--output", required=True)
    args = p.parse_args()
    result = build(Path(args.root), load(args.manifest))
    write_new(args.output, result)
    print(json.dumps({"worlds": result["independent_worlds"], "relation_summary": result["relation_summary"], "profile_summary": result["profile_summary"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
