"""Evaluation-only acquaintance metrics for actual completed fictional reader jobs.

Latent relationship truth is not a statement of public identifiability. Do not
import this scorer into a reader, feature extractor, or acquisition policy.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from sklearn.metrics import average_precision_score
from relation_evaluation_labels import labels_at
from residual_relation_diagnostic import metrics


def evaluate(world, archive, target_ids, jobs):
    snapshot = max(row["at"] for row in archive["records"])
    truth = labels_at(world, target_ids, snapshot)
    labels = {(row["source_id"], row["target_id"]): row["personal_tie_label"] for row in truth["rows"]}
    results = {}
    for name, path in jobs.items():
        job = json.loads((path / "job.json").read_text())
        receipt = json.loads((path / "response/receipt.json").read_text())
        if not receipt.get("measured_result_eligible") or job["target_ids"] != target_ids:
            raise ValueError("Need an actual completed reader with the complete frozen target set")
        packet = json.loads((path / "acquired_packet.json").read_text())
        if {r["record_id"] for r in packet["records"]} != {r["record_id"] for r in archive["records"]}:
            raise ValueError("This comparison requires identical complete common archives")
        relations = json.loads((path / "response/normalized_relations.json").read_text())["relations"]
        scores = {(r["source_id"], r["target_id"]): r["acquaintance_score"] for r in relations}
        if set(scores) != set(labels):
            raise ValueError("Incomplete/extra candidate pairs")
        ordered = sorted(labels)
        y = np.asarray([labels[k] for k in ordered]); p = np.asarray([scores[k] for k in ordered])
        result = metrics(y, p, p >= .5)
        per_target = []
        for target in target_ids:
            keys = [k for k in ordered if k[1] == target]
            ys, ps = np.asarray([labels[k] for k in keys]), np.asarray([scores[k] for k in keys])
            per_target.append(metrics(ys, ps, ps >= .5))
        defined = [m["ap"] for m in per_target if m["ap"] is not None]
        result.update(macro_target_ap=float(np.mean(defined)) if defined else None,
                      defined_ap_targets=len(defined), all_negative_targets=len(target_ids) - len(defined),
                      threshold=.5, assessed_role_pairs=sum(r["role_status"] == "assessed" for r in relations),
                      raw_prediction_sha256=receipt["raw_output_sha256"], input_sha256=job["input_sha256"])
        results[name] = result
    return {"world_id": world["world_id"], "status": "actual_development_reader_diagnostic",
            "snapshot_at": snapshot, "target_count": len(target_ids), "pair_count": len(labels),
            "positive_pairs": sum(labels.values()), "results": results,
            "limitations": ["One development world cannot establish superiority or generalization.",
                           "Labels include former personal relationships; purely topical online contact is not a personal tie.",
                           "Latent ties may be unobservable. These metrics are not public-supported profile recovery.",
                           "Typed-role correctness is not inferred from acquaintance scores or number of role outputs.",
                           "The shared baseline attempt and retry costs remain in the actual execution ledger."]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--world", required=True)
    parser.add_argument("--version", choices=("corpus_v9", "corpus_v9_1"), required=True)
    parser.add_argument("--arms", nargs="+", required=True)
    args = parser.parse_args(); root = args.root
    read = lambda p: json.loads(p.read_text())
    world = read(root / "private" / args.version / "structures" / (args.world + ".json"))
    archive = read(root / "data" / args.version / args.world / "archive.json")
    targets = read(root / "private" / args.version / "target_selection" / (args.world + ".json"))["target_actor_ids"]
    jobs = {arm: root / "private/reader_jobs/v9" / args.world / arm for arm in args.arms}
    result = evaluate(world, archive, targets, jobs)
    output = root / "reports" / f"RELATION_READERS_{args.world.upper()}_DEVELOPMENT.json"
    with output.open("x") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2); handle.write("\n")
    print(json.dumps({"world": args.world, "positive_pairs": result["positive_pairs"], "results": result["results"]}))
