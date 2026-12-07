#!/usr/bin/env python3
"""Aggregate two independent frozen confirmation runs without publishing answers."""
import argparse
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("behavior_pipeline", HERE.parent / "pipeline.py")
pipeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        f.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def aggregate(private_root, design_path, destination):
    root, destination = Path(private_root).resolve(), Path(destination).resolve()
    design = read(design_path)
    assert design["targets"] == 16 and len(design["batches"]) == 2
    all_rows = {arm: {} for arm in pipeline.FINAL}
    batches, agents, all_targets, private_rows, tracked = {}, set(), set(), [], {}
    for batch, circles in design["batches"].items():
        run = root / "evaluation" / batch
        context = pipeline.load_context(run)
        observed_circles = {c["circle_id"] for c in context["full"]["circles"]}
        assert observed_circles == set(circles)
        report_path = run / "reports/aggregate_results.json"
        report = read(report_path)
        tracked[str(report_path)] = pipeline.sha256(report_path)
        assert report["complete"] and report["reader_stages_verified"] == 7 and report["evaluated_targets"] == 8
        assert report["model"] == {"configured_model": "gpt-6.1-terra", "reasoning_effort": "low"}
        assert report["freeze_sha256"] == context["freeze_sha256"]
        batches[batch] = {"circles": circles, "freeze_sha256": report["freeze_sha256"],
                          "arms": report["arms"], "paired": report["paired"],
                          "original_batch_numeric_screen": report["preflight_numeric_signal"]}
        questions = {q["id"]: q for q in context["full"]["questions"]}
        available = {r["id"] for c in context["full"]["circles"] for r in c["records"]}
        local_targets = {q["target_id"] for q in questions.values()}
        assert len(local_targets) == 8 and not local_targets & all_targets
        all_targets |= local_targets
        id_maps = read(root / "assembled" / batch / "id_maps.json")
        subtype = {}
        for cid, mapping in id_maps.items():
            assert cid in circles
            subtype[mapping[cid + "_q1"]] = "single_older_source_pure"
            subtype[mapping[cid + "_q2"]] = "two_older_sources_pure"
        manifest = read(run / "run_manifest.json")
        snapshot, executions = {}, {}
        for entry in manifest["runs"]:
            arm, stage = entry["arm"], pipeline.FINAL[entry["arm"]]
            job = pipeline.checked_job(run, stage, context, snapshot, executions)
            output_path, receipt_path = run / entry["output"], run / entry["receipt"]
            receipt = pipeline.validate_receipt(pipeline.job_path(run, stage), output_path, receipt_path,
                                                pipeline.model_config(context["protocol"]))
            pipeline.register_execution(executions, stage, receipt)
            predictions = pipeline.validate_response(job, read(output_path))
            for p in predictions:
                qid, answer = p["question_id"], context["answers"][p["question_id"]]
                assert qid not in all_rows[arm]
                acceptable = {pipeline.normalized(v) for v in [answer["value"]] + answer["aliases"]}
                row = {"correct": p["value"] is not None and pipeline.normalized(p["value"]) in acceptable,
                       "answered": p["value"] is not None, "confidence": p["confidence"],
                       "citations": len(p["source_ids"]), "existing": sum(r in available for r in p["source_ids"]),
                       "family": answer["family"], "condition": answer["condition"], "batch": batch,
                       "subtype": subtype.get(qid, answer["condition"])}
                all_rows[arm][qid] = row
                private_rows.append({"question_id": qid, "target_id": questions[qid]["target_id"],
                                     "arm": arm, "submitted_value": p["value"], "truth": answer["value"], **row})
            recomputed = pipeline.metrics([r for r in all_rows[arm].values() if r["batch"] == batch])
            assert all(recomputed[key] == report["arms"][arm][key] for key in recomputed)
        assert len(executions) == 7 and not set(executions.values()) & agents
        agents.update(executions.values())
        assert pipeline.verify_freeze(run)["ok"]
    assert len(agents) == 14 and len(all_targets) == 16 and all(len(rows) == 16 for rows in all_rows.values())
    conditions = list(pipeline.CONDITIONS)
    subtypes = ["single_older_source_pure", "two_older_sources_pure", "behavior_familiarity_kin", "visible_nonkin_control"]
    metrics = {arm: {**pipeline.metrics(list(rows.values())),
                     "by_condition": {c: pipeline.metrics([r for r in rows.values() if r["condition"] == c]) for c in conditions},
                     "by_subtype": {s: pipeline.metrics([r for r in rows.values() if r["subtype"] == s]) for s in subtypes}}
               for arm, rows in all_rows.items()}

    def paired(left, right, qids):
        gains = sum(all_rows[left][q]["correct"] and not all_rows[right][q]["correct"] for q in qids)
        losses = sum(not all_rows[left][q]["correct"] and all_rows[right][q]["correct"] for q in qids)
        return {"n": len(qids), "gains": gains, "losses": losses, "net_correct": gains-losses,
                "accuracy_difference": (gains-losses)/len(qids) if qids else None}

    pairs = {}
    for left, right in itertools.combinations(("relation", "free", "strategy_direct", "index_direct", "neutral_direct"), 2):
        pairs[left + "_vs_" + right] = {**paired(left, right, list(all_rows[left])),
            "by_condition": {c: paired(left, right, [q for q,r in all_rows[left].items() if r["condition"] == c]) for c in conditions},
            "by_subtype": {s: paired(left, right, [q for q,r in all_rows[left].items() if r["subtype"] == s]) for s in subtypes}}
    positive_batches = sum(b["paired"]["relation_vs_neutral_direct"]["net_correct"] > 0 for b in batches.values())
    overall = (pairs["relation_vs_neutral_direct"]["net_correct"] >= 4 and positive_batches == 2
               and metrics["relation"]["high_confidence_errors_ge_0_8"] <= metrics["neutral_direct"]["high_confidence_errors_ge_0_8"])
    specific = all(pairs["relation_vs_" + arm]["net_correct"] > 0 for arm in ("index_direct", "strategy_direct", "free"))
    assert all(pipeline.sha256(path) == value for path, value in tracked.items())
    public = {"study_id": design["study_id"], "complete": True, "new_unique_evaluated_targets": 16,
              "circles": 4, "valid_actual_reader_stages": 14, "valid_final_prediction_rows": 80,
              "model": {"configured_model": "gpt-6.1-terra", "reasoning_effort": "low"},
              "design_sha256": pipeline.sha256(design_path), "arms": metrics, "paired": pairs, "batches": batches,
              "batches_with_positive_relation_vs_raw_net": positive_batches,
              "overall_numeric_signal": overall, "specific_method_numeric_signal": specific,
              "citation_semantics": "Existence is mechanical; semantic support reviewed separately.",
              "confidence_semantics": "No confidence gate for exact correctness; answered-value Brier only.",
              "supported_gain_verified": False, "independent_final_confirmation": True,
              "automatic_1500_clearance": False,
              "interpretation": "An independent 16-person confirmation, with all five arms and all outcomes retained; semantic review and expansion decision are separate."}
    write(destination, public)
    write(root / "review/item_results.json", private_rows)
    print(json.dumps({"destination": str(destination), "targets": 16,
                      "correct": {a:m["correct"] for a,m in metrics.items()},
                      "overall_numeric_signal": overall, "specific_method_numeric_signal": specific}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private-root", required=True)
    p.add_argument("--design", required=True)
    p.add_argument("--destination", required=True)
    args = p.parse_args()
    aggregate(args.private_root, args.design, args.destination)
