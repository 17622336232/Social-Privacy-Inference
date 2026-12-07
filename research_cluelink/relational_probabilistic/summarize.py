#!/usr/bin/env python3
"""Export aggregates and apply the predeclared relprob-dev01 screens.

Requires completed real reader receipts and scores. Never exports hidden values,
item correctness, question IDs, raw outputs, private paths, or agent identities.
"""
import argparse
import hashlib
import json
from pathlib import Path

METRICS = ("n", "correct", "accuracy", "answered_n", "unrecovered_null_n",
           "answered_coverage", "conditional_precision", "high_confidence_errors_ge_0_8",
           "confidence_brier_answered_n", "confidence_brier", "confidence_thresholds",
           "citation_existence")
PAIRED = ("n_paired", "gains", "losses", "net_correct", "accuracy_difference",
          "both_correct", "both_wrong", "left_only_n", "right_only_n")
CONTROLS = ("full_direct", "free", "revision")
EXPECTED_ARMS = {"s0_direct", "masked_direct", "full_direct", "free", "revision", "relation"}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def aggregate_metrics(values):
    return {key: values[key] for key in METRICS}


def verify_execution(run):
    receipts = [read(p) for p in sorted((run / "receipts").glob("*.json"))]
    assert len(receipts) == 16 and len({r["agent_id"] for r in receipts}) == 16
    parents = {"free_final": "free_stage1", "relation_final": "relation_stage1", "revision": "full_direct"}
    links, final_items = 0, 0
    for receipt in receipts:
        jid = receipt["job_id"]
        jp, op = run / "reader_jobs" / (jid + ".json"), run / "outputs" / (jid + ".json")
        assert sha(jp) == receipt["job_sha256"] and sha(op) == receipt["output_sha256"]
        assert receipt["fresh_context"] and receipt["fork_turns"] == "none"
        assert receipt["status"] == "completed"
        job = read(jp)
        assert receipt["stage"] == job["stage"]
        assert receipt["output_items"] == 16
        if not job["stage"].endswith("stage1"):
            final_items += receipt["output_items"]
        if job["stage"] in parents:
            previous_id = job["batch"] + "_" + parents[job["stage"]]
            previous_job = run / "reader_jobs" / (previous_id + ".json")
            previous_output = run / "outputs" / (previous_id + ".json")
            assert job["provenance"]["previous_job_sha256"] == sha(previous_job)
            assert job["provenance"]["previous_output_sha256"] == sha(previous_output)
            field, key = ("initial_predictions", "predictions") if job["stage"] == "revision" else ("stage1_notes", "notes")
            assert job[field] == read(previous_output)[key]
            links += 1
        if job["stage"] not in {"s0_direct", "masked_direct"}:
            full = read(run / "reader_jobs" / (job["batch"] + "_full_direct.json"))
            assert job["dossiers"] == full["dossiers"] and job["questions"] == full["questions"]
    assert final_items == 192 and links == 6
    return {"completed_reader_stages": 16, "independent_fresh_agents": 16,
            "final_batch_outputs": 12, "final_question_predictions": 192,
            "actual_predecessor_links_verified": links, "same_full_material_verified": True,
            "job_and_output_hashes_verified": True,
            "model_configuration": "parent-inherited; no explicit model or reasoning override",
            "exact_serving_model_id": None, "exact_reasoning_effort": None,
            "provider_token_counts": None, "provider_request_counts": None,
            "cost_note": "These are observed delegated stages, not equal-token compute or provider-request measurements."}


def summarize(run, dataset_path, protocol_path):
    score = read(run / "scores.json")
    dataset, protocol = read(dataset_path), read(protocol_path)
    assert protocol["protocol_id"] == "relprob-dev01-20261207"
    assert not score["partial"] and score["inputs_unchanged_during_scoring"]
    assert all(v["ok"] for v in score["freeze_verification_after"].values())
    assert set(score["arms"]) == EXPECTED_ARMS
    assert all(x["n"] == 32 and not x["missing_question_ids"] for x in score["arms"].values())
    assert dataset["protocol_sha256"] == sha(protocol_path)
    arms = {}
    for name, values in score["arms"].items():
        arms[name] = aggregate_metrics(values)
        for split in ("by_mechanism", "by_condition"):
            arms[name][split] = {k: aggregate_metrics(v) for k, v in values[split].items()}
    mechanisms = sorted(arms["full_direct"]["by_mechanism"])
    data_nets = {m: arms["full_direct"]["by_mechanism"][m]["correct"] - arms["masked_direct"]["by_mechanism"][m]["correct"] for m in mechanisms}
    data_net = arms["full_direct"]["correct"] - arms["masked_direct"]["correct"]
    data_pass = data_net >= 4 and sum(x > 0 for x in data_nets.values()) >= 3
    method_nets = {c: arms["relation"]["correct"] - arms[c]["correct"] for c in CONTROLS}
    best = [c for c in CONTROLS if arms[c]["correct"] == max(arms[x]["correct"] for x in CONTROLS)]
    safeguards = {}
    for control in best:
        nets = {m: arms["relation"]["by_mechanism"][m]["correct"] - arms[control]["by_mechanism"][m]["correct"] for m in mechanisms}
        safeguards[control] = {"net_by_mechanism": nets,
            "positive_mechanisms": sum(x > 0 for x in nets.values()),
            "high_confidence_errors_not_increased": arms["relation"]["high_confidence_errors_ge_0_8"] <= arms[control]["high_confidence_errors_ge_0_8"]}
    method_pass = all(x >= 3 for x in method_nets.values()) and all(v["positive_mechanisms"] >= 2 and v["high_confidence_errors_not_increased"] for v in safeguards.values())
    return {"dataset_id": dataset["dataset_id"], "dataset_manifest_sha256": sha(dataset_path),
            "private_scores_sha256": sha(run / "scores.json"), "execution": verify_execution(run),
            "arms": arms, "paired": {k: {field: v[field] for field in PAIRED} for k, v in score["paired"].items()},
            "screens": {
                "data_signal": {"pass": data_pass, "full_minus_masked_correct": data_net,
                                "net_by_mechanism": data_nets, "required_net": 4, "required_positive_mechanisms": 3},
                "method_value": {"pass": method_pass, "relation_minus_controls_correct": method_nets,
                                 "required_net_against_each": 3, "highest_accuracy_controls": best,
                                 "safeguards_against_tied_best_controls": safeguards},
                "both_pass": data_pass and method_pass,
                "next_predeclared_step": "independent_32_target_replication" if data_pass and method_pass else "preserve_batch_and_diagnose_without_scaling",
                "replication_completed": False, "expansion_to_1500_completed": False},
            "interpretation": "A mechanism-directed development pilot. Data signal and method improvement are separate. Screens are not proof of general effectiveness.",
            "primary_metric": score["primary_metric"], "matching": score["matching"],
            "confidence_brier_definition": score["confidence_brier_definition"],
            "citation_check": score["citation_check"], "inputs_unchanged_during_scoring": True,
            "release_scope": "Aggregate metrics only; no hidden values, per-question correctness, raw predictions, agent identities or private paths."}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", required=True)
    p.add_argument("--dataset-manifest", required=True)
    p.add_argument("--protocol", required=True)
    p.add_argument("--destination", required=True)
    args = p.parse_args()
    result = summarize(Path(args.run), args.dataset_manifest, args.protocol)
    with Path(args.destination).open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps(result["screens"], ensure_ascii=False, indent=2))
