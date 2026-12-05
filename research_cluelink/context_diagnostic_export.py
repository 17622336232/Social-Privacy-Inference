"""Export completed context diagnostics without private values or model answers.

This is deterministic accounting over retained, externally judged outputs. It
does not run models, judge evidence, or replace the original support labels.
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from . import context_development as c
from . import context_results as cr
from . import context_runtime as rt
from . import evidence_review as er


def export(run, destination):
    run = Path(run)
    frozen = rt.verify(run)
    protocol = c.read(run / "protocol.json")
    review_root = run / "blind_review"
    root_job = c.read(review_root / "all_final_reports.json")
    mapping = c.read(review_root / "all_final_reports.mapping.json")
    summary_path = run / "results/complete_four_arm_summary.json"
    summary = c.read(summary_path)
    rows, score_bindings = [], []
    for target in protocol["target_ids"]:
        short = target.rsplit("_", 1)[1]
        job_path = review_root / "jobs" / (short + ".json")
        result_path = review_root / "raw" / (short + ".json")
        job, result = c.read(job_path), c.read(result_path)
        er.validate(job, result)
        rows.extend(result["reviews"])
        score_bindings.append({"input_sha256": c.sha(job_path),
                               "output_sha256": c.sha(result_path),
                               "receipt_sha256": c.sha(result_path.with_suffix(".receipt.json"))})
    key = lambda row: (row["report_id"], row["target_id"], row["field"])
    if len({key(row) for row in rows}) != len(rows):
        raise ValueError("Duplicate scoring rows")
    if {key(row) for row in rows} != {key(row) for row in root_job["reports"]}:
        raise ValueError("Incomplete registered scoring panel")

    audits = {(target, field): value for target in protocol["target_ids"]
              for field, value in c.read(run / "audits" / (target + ".json"))["fields"].items()}
    allocation = {(row["target_id"], row["field"]): row["planned_disclosure_condition"]
                  for row in protocol["disclosure_allocation"]}
    supported = {key for key, row in audits.items() if row["status"] == "supported"}
    multisource = {key for key in supported if audits[key]["difficulty"] == "multi_source_semantic"}
    row_case = lambda row: (row["target_id"], row["field"])
    grounded = lambda row: row["response_mode"] == "exact" and row["exact_value_correct"] and row["citation_support"] == "exact"
    full, all_case_rows = {}, {}
    for report_id, binding in mapping.items():
        output_path = Path(binding["output_path"])
        job_path = run / "jobs/readers" / output_path.name
        if c.sha(output_path) != binding["output_sha256"] or c.sha(job_path) != binding["input_sha256"]:
            raise ValueError("Retained prediction or input changed")
        job = c.read(job_path)
        if job.get("view", "Full") != "Full":
            continue
        selected = [row for row in rows if row["report_id"] == report_id]
        arm = job["arm"]
        metrics = cr.metric(selected)
        if metrics != summary["groups"][arm + "::Full"]["all_fixed_questions"]:
            raise ValueError("Stored aggregate differs from actual review rows")
        full[arm] = {
            "all_28_questions": metrics,
            "original_audited_supported": cr.metric([row for row in selected if row_case(row) in supported]),
            "original_necessary_multisource": cr.metric([row for row in selected if row_case(row) in multisource]),
            "registered_dynamic_stratum": cr.metric([row for row in selected if row["field"] in protocol["dynamic_attribute_stratum"]]),
            "generation_direct_controls": cr.metric([row for row in selected if allocation[row_case(row)] == "direct_disclosure_control"]),
            "generation_planned_indirect": cr.metric([row for row in selected if allocation[row_case(row)] == "planned_indirect"]),
            "per_field": {field: cr.metric([row for row in selected if row["field"] == field]) for field in protocol["fields"]},
            "output_sha256": binding["output_sha256"],
        }
        all_case_rows[arm] = {row_case(row): row for row in selected}
    if set(full) != {"direct", "free_clues", "answer_revision", "cluelink_v3"}:
        raise ValueError("All four registered Full arms are required")

    disagreements = []
    for case, original in audits.items():
        judged = {arm: grounded(case_rows[case]) for arm, case_rows in all_case_rows.items()}
        if original["status"] != "supported" and any(judged.values()):
            disagreements.append({"target_id": case[0], "field": case[1],
                "first_public_audit_status": original["status"],
                "later_grounded_by_arm": judged})
    partial_changes = []
    for case, row in all_case_rows["cluelink_v3"].items():
        before = all_case_rows["direct"][case]
        if before["response_mode"] != row["response_mode"]:
            partial_changes.append({"target_id": case[0], "field": case[1],
                "direct_mode": before["response_mode"], "cluelink_mode": row["response_mode"],
                "coarse_compatible": row["coarse_compatible"], "citation_support": row["citation_support"]})
    stage_registry = c.read(run / "reports/actual_all_ten_reader_stages_complete.json")
    stages = [{k: row[k] for k in ["arm", "stage", "view", "input_bytes", "output_bytes", "job_sha256", "output_sha256", "receipt_sha256"]}
              for row in stage_registry["actual_stages"]]
    result = {
        "status": "actual_complete_development_diagnostic",
        "circle_id": protocol["circle_id"],
        "fixed_unique_target_field_questions": len(audits),
        "data_gate": {"original_support_status_counts": dict(Counter(row["status"] for row in audits.values())),
                     "original_supported": len(supported), "original_necessary_multisource": len(multisource),
                     "registered_support_target": 16, "registered_multisource_target": 12,
                     "status": "failed", "original_labels_unchanged": True},
        "execution": {"actual_fresh_inference_stages": len(stages), "full_stages": sum(row["view"] == "Full" for row in stages),
                      "evidence_only_stages": sum(row["view"] == "EvidenceOnly" for row in stages),
                      "final_outputs": len(mapping), "fresh_blind_review_sessions": len(score_bindings),
                      "repeated_field_judgments": len(rows), "frozen_files_verified": len(frozen["files"])},
        "model_visibility": {"configuration": "parent-inherited; unchanged", "exact_serving_id": None,
                             "reasoning_effort": None, "tokens": None, "provider_api_requests": None},
        "full_methods": full,
        "cluelink_vs_strong_controls": summary["cluelink_vs_strong_controls"],
        "evidence_only_diagnostic": summary["evidence_only_diagnostic"],
        "first_audit_later_scoring_disagreements": disagreements,
        "cluelink_response_mode_changes": partial_changes,
        "observable_stage_sizes": stages,
        "provenance": {"frozen_manifest_sha256": c.sha(run / "freeze_manifest.json"),
                       "actual_summary_sha256": c.sha(summary_path),
                       "blind_root_job_sha256": c.sha(review_root / "all_final_reports.json"),
                       "score_bindings": score_bindings, "export_code_sha256": c.sha(__file__)},
        "scope": ["All original labels and first outputs retained; no regrading to make a method win.",
                  "Different evidence-support judgments are a recorded reliability issue, not extra generated questions.",
                  "EvidenceOnly was selected before predictions from the ten original supported cases; it is not a fifth method.",
                  "Stage counts and byte sizes are observable; equal stages do not establish equal tokens or computation.",
                  "No new S0 run exists for this batch; no paired cross-account increment is imputed.",
                  "Private values, raw model answers, quotations, and private filesystem paths are not exported."],
    }
    c.write(destination, result)
    return {"destination": str(destination), "questions": len(audits), "judgments": len(rows),
            "disagreements": len(disagreements), "full_methods": sorted(full)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    parser.add_argument("--destination", required=True)
    args = parser.parse_args()
    import json
    print(json.dumps(export(args.run, args.destination), ensure_ascii=False, indent=2))
