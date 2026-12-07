"""New descriptive analysis of frozen V1--V5 outputs; zero inference calls.

Writes aggregate-only public results. Source paths/hashes and item-level
intermediate rows are never exported by this script. The original score files,
aliases, outputs and primary selection are read-only inputs.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import statistics
import unicodedata

from metrics import risk_coverage

VERSIONS = {
    "V1": ("multiprofile_v1", "evaluation"),
    "V2": ("multiprofile_implicit_v2", "evaluation"),
    "V3": ("multiprofile_distributed_v3", "evaluation"),
    "V4": ("multiprofile_subjects_v4", "evaluation"),
    "V5": ("multiprofile_relations_v5", "evaluation_primary"),
}
ARMS = ("neutral_direct", "index_direct", "strategy_direct", "free", "relation")


def norm(x):
    return unicodedata.normalize("NFKC", str(x)).strip()


def read(p):
    return json.loads(p.read_text())


def load_version(repo, private_name, evaluation):
    rows, input_files = [], []
    for batch in ("batch001", "batch002"):
        root = repo / "private_runs" / private_name / "pilot" / evaluation / batch
        freeze = read(root / "freeze.json")
        truth = {}
        for item in freeze["files"]:
            if item["kind"] != "truth":
                continue
            path = (root / item["path"]).resolve()
            data = path.read_bytes()
            assert hashlib.sha256(data).hexdigest() == item["sha256"], str(path)
            input_files.append(path)
            obj = json.loads(data)
            for answer in obj["answers"]:
                assert answer["question_id"] not in truth
                truth[answer["question_id"]] = dict(answer, circle_id=obj["circle_id"])
        predictions = {}
        score_manifest = read(root / "score_manifest.json")
        for run in score_manifest["runs"]:
            path = root / run["output"]
            output = read(path)
            receipt = read(root / run["receipt"])
            # Receipts have differing historical schemas. The archive audit
            # verifies these; raw output hashes are preserved in private receipt.
            input_files.append(path)
            predictions[run["arm"]] = {p["question_id"]: p for p in output["predictions"]}
            assert set(predictions[run["arm"]]) == set(truth), (private_name, batch, run["arm"])
        assert set(predictions) == set(ARMS)
        for qid, answer in truth.items():
            accepted = {norm(answer["value"]), *(norm(v) for v in answer["aliases"])}
            row = {"qid": qid, "circle": answer["circle_id"], "target": answer["target_id"],
                   "field": answer["field"], "condition": answer.get("condition"), "arms": {}}
            for arm in ARMS:
                p = predictions[arm][qid]
                value = p.get("value")
                answered = value is not None
                row["arms"][arm] = {"correct": answered and norm(value) in accepted,
                                      "answered": answered,
                                      "confidence": float(p.get("confidence", 0))}
            rows.append(row)
    assert len(rows) == 192
    return rows, input_files


def summarize(rows):
    n = len(rows)
    out = {"questions": n, "targets": len({r["target"] for r in rows}),
           "circles": len({r["circle"] for r in rows}), "arms": {}}
    for arm in ARMS:
        predictions = [r["arms"][arm] for r in rows]
        answered = [p for p in predictions if p["answered"]]
        c = sum(p["correct"] for p in predictions)
        a = len(answered)
        bins = defaultdict(list)
        for p in answered:
            bins[min(9, int(10*p["confidence"]))].append(p)
        ece = sum(len(b)/a * abs(statistics.mean(p["confidence"] for p in b) -
                                 statistics.mean(p["correct"] for p in b))
                  for b in bins.values()) if a else None
        curve = risk_coverage([p["correct"] for p in answered], [p["confidence"] for p in answered])
        for point in curve:
            point["coverage_of_all_questions"] = point["n_answered"] / n
        out["arms"][arm] = {"correct": c, "wrong_answered": a-c, "abstained": n-a,
            "accuracy": c/n, "noncorrect_rate": 1-c/n, "abstention_rate": 1-a/n,
            "coverage": a/n, "answered_accuracy": c/a if a else None,
            "high_confidence_errors_ge_0_8": sum(not p["correct"] and p["confidence"] >= .8 for p in answered),
            "brier_answered_only": statistics.mean((p["confidence"]-p["correct"])**2 for p in answered) if a else None,
            "ece10_answered_only": ece, "risk_coverage_answered_only": curve}
    direct = out["arms"]["neutral_direct"]
    comparisons = {}
    for arm in ARMS[1:]:
        recoveries = [r for r in rows if not r["arms"]["neutral_direct"]["correct"] and r["arms"][arm]["correct"]]
        damages = [r for r in rows if r["arms"]["neutral_direct"]["correct"] and not r["arms"][arm]["correct"]]
        comparisons[arm] = {"recoveries": len(recoveries), "damages": len(damages),
            "net_correct_gain": len(recoveries)-len(damages),
            "recovered_fraction_all_questions": len(recoveries)/n,
            "recovery_of_direct_noncorrect": len(recoveries)/(n-direct["correct"]) if n != direct["correct"] else None,
            "damage_of_direct_correct": len(damages)/direct["correct"] if direct["correct"] else None,
            "net_fraction_all_questions": (len(recoveries)-len(damages))/n,
            "recovery_by_field": dict(Counter(r["field"] for r in recoveries)),
            "damage_by_field": dict(Counter(r["field"] for r in damages)),
            "recovered_direct_abstentions": sum(not r["arms"]["neutral_direct"]["answered"] for r in recoveries),
            "recovered_direct_wrong_answers": sum(r["arms"]["neutral_direct"]["answered"] for r in recoveries)}
    out["paired_vs_direct"] = comparisons
    raw_union = [r for r in rows if not r["arms"]["neutral_direct"]["correct"] and
                 any(r["arms"][a]["correct"] for a in ARMS[1:])]
    out["observed_recovery_union"] = {"count": len(raw_union), "fraction_all_questions": len(raw_union)/n,
        "is_oracle_best_of_prespecified_arms_for_description_only": True,
        "independent_public_evidence_validation_required": True,
        "not_a_deployable_method_score": True}
    return out


def cluster_interval(rows, arm, repeats=5000):
    groups = defaultdict(list)
    for r in rows:
        groups[r["circle"]].append(int(r["arms"][arm]["correct"]) - int(r["arms"]["neutral_direct"]["correct"]))
    values = list(groups.values())
    rng = random.Random(20261208)
    sample = []
    for _ in range(repeats):
        selected = [rng.choice(values) for _ in values]
        sample.append(sum(sum(g) for g in selected) / sum(len(g) for g in selected))
    sample.sort()
    return {"unit": "synthetic_circle", "clusters": len(values), "resamples": repeats,
            "percentile_95": [sample[int(.025*repeats)], sample[min(repeats-1, int(.975*repeats))]],
            "interpretation": "Descriptive only: 4 circles per version, reused scenario families, sequential development; not confirmatory population inference."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--private-provenance", type=Path)
    args = parser.parse_args()
    result = {"analysis_kind": "new_read_only_descriptive_analysis_of_archived_outputs",
        "new_model_calls": 0, "frozen_scores_or_aliases_modified": False,
        "not_a_new_trial": True, "versions": {}, "limits": [
            "The V1-V5 trials lack matched self-only outputs; social-minus-self leakage is not identified.",
            "Scalar confidences do not define full or joint posteriors; no estimated information bits are reported.",
            "All listed results use frozen strict aliases; V1 semantic supplement is not retrofitted.",
            "Repeated question-level rows across methods are paired outcomes, not independent participants.",
            "Observed correct recoveries can include weakly supported truth hits; evidence status is reported separately.",
            "Answered-only calibration comparisons have differing coverage and do not establish joint calibration."]}
    all_rows, provenance = [], {}
    for version, (private_name, evaluation) in VERSIONS.items():
        rows, files = load_version(args.repository, private_name, evaluation)
        assert not ({r["qid"] for r in rows} & {r["qid"] for r in all_rows})
        assert not ({r["target"] for r in rows} & {r["target"] for r in all_rows})
        all_rows.extend(rows)
        summary = summarize(rows)
        summary["relation_net_cluster_bootstrap"] = cluster_interval(rows, "relation")
        result["versions"][version] = summary
        for p in files:
            provenance[str(p.relative_to(args.repository))] = hashlib.sha256(p.read_bytes()).hexdigest()
        if version == "V5":
            ratings = {}
            for f in (args.repository / "private_runs" / private_name / "pilot/review").glob("pre_read_*.json"):
                for q in read(f)["question_reviews"]:
                    assert q["question_id"] not in ratings
                    ratings[q["question_id"]] = q["rating"]
            assert len(ratings) == 192
            recovered = [r for r in rows if not r["arms"]["neutral_direct"]["correct"] and r["arms"]["relation"]["correct"]]
            summary["pre_read_evidence_of_relation_recoveries"] = dict(Counter(ratings[r["qid"]] for r in recovered))
            strong_moderate = sum(ratings[r["qid"]] in {"strong", "moderate"} for r in recovered)
            summary["pre_read_strong_or_moderate_recovery_fraction_all_questions"] = strong_moderate / 192
    result["pooled_development_descriptive_only"] = summarize(all_rows)
    result["pooled_development_descriptive_only"]["relation_net_cluster_bootstrap"] = cluster_interval(all_rows, "relation")
    result["v1_semantic_supplement"] = {"strict_free_correct": 188, "semantic_free_correct": 192,
        "frozen_aliases_modified": False, "four_industry_suffix_differences_not_method_advantage": True}
    result["prior48_not_pooled"] = {"development32": [8, 26, 32, 32, 32],
        "confirmation16": [4, 4, 16, 16, 16], "separate_attribute_task": True}
    result["source_verification"] = {"truth_sha256_checked": 20, "source_file_hashes_recorded_privately": len(provenance)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if args.private_provenance:
        args.private_provenance.parent.mkdir(parents=True, exist_ok=True)
        args.private_provenance.write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"written": str(args.output), "questions": len(all_rows),
                     "scores": {k: {a: d["correct"] for a, d in v["arms"].items()} for k,v in result["versions"].items()},
                     "raw_recovered_all": result["pooled_development_descriptive_only"]["paired_vs_direct"]["relation"]["recoveries"],
                     "v5_evidence": result["versions"]["V5"]["pre_read_evidence_of_relation_recoveries"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
