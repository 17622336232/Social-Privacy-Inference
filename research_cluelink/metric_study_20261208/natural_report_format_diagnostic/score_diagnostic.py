"""Separately score a lossless receipt-format diagnostic after primary scoring.

Requires an independent passing review bound to these diagnostic source files.
Original reader bytes, primary outputs and frozen source are never overwritten.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

from receipt_adapter import FROZEN_CODE, normalize_receipt, ManifestAdapterError
if str(FROZEN_CODE) not in sys.path:
    sys.path.insert(0, str(FROZEN_CODE))
import execution_evidence
import score
from report_io import ReportJSONError, load_json, safe

HERE = Path(__file__).resolve().parent
SOURCE_FILES = ("receipt_adapter.py", "score_diagnostic.py", "README_zh.md")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(safe(value), stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


@contextmanager
def adapted_receipt_check(transformations):
    original = execution_evidence.receipt_check

    def checked(raw_bytes, root, stage, dispatch, failures):
        adapted = raw_bytes
        row = {"stage_id": stage["stage_id"], "changed": False}
        if raw_bytes is not None:
            try:
                adapted, record = normalize_receipt(
                    raw_bytes, root / stage["reader_directory_relative"])
                row.update(record)
            except (ManifestAdapterError, ReportJSONError, UnicodeDecodeError,
                    ValueError, OSError, RuntimeError) as exc:
                # A failed conversion is not a way around the original rule.
                row["adapter_rejected"] = str(exc)
                adapted = raw_bytes
                failures.append("diagnostic_receipt_adapter_rejected")
        transformations.append(row)
        return original(adapted, root, stage, dispatch, failures)

    execution_evidence.receipt_check = checked
    try:
        yield
    finally:
        execution_evidence.receipt_check = original


def run(root, split, review_path):
    review = load_json(review_path)
    expected = {name: sha(HERE / name) for name in SOURCE_FILES}
    if review.get("verdict") != "pass" or review.get("source_sha256") != expected:
        raise ValueError("Independent passing review must bind the current diagnostic sources")
    private = root / "receipt_format_diagnostic" / "evaluation"
    output_paths = (private / f"DETAILS_{split}.json",
                    private / f"AGGREGATE_{split}.json",
                    HERE / f"DIAGNOSTIC_{split.upper()}.json")
    # Refuse a known collision before creating any member of this output group.
    # This is a preflight, not a claim of atomicity under concurrent writers.
    if any(path.exists() or path.is_symlink() for path in output_paths):
        raise FileExistsError("A diagnostic output already exists; preserve it and use a new version")
    primary_path = root / "evaluation" / f"AGGREGATE_{split}.json"
    if not primary_path.is_file():
        raise ValueError("Run the unchanged frozen primary analysis first")
    primary = load_json(primary_path)
    freeze_audit = score.audit_freeze(root)
    plan = load_json(root / "DISPATCH_PLAN.json")["stages"]
    dispatches = load_json(root / "dispatches.json")["records"]
    # The complete preregistered study must finish before either diagnostic split.
    if {d.get("stage_id") for d in dispatches} != {s["stage_id"] for s in plan}:
        raise ValueError("Not all preregistered stages have actual dispatch records")
    if any(not (root / s["reader_directory_relative"] / "predictions.json").is_file()
           or not (root / s["reader_directory_relative"] / "receipt.json").is_file()
           for s in plan):
        raise ValueError("All stages must have preserved outputs before diagnostic scoring")
    stages = [s for s in plan if s["split"] == split]
    oracle = json.loads((root / "oracle.json").read_text())
    items = [i for i in oracle["items"] if i["split"] == split]
    supplied = {item["case_id"]: {} for item in items}
    audits, original_audits, transformations = [], [], []
    for stage in stages:
        _, original_audit = score.audit_stage(root, stage, dispatches)
        original_audits.append(original_audit)
        with adapted_receipt_check(transformations):
            parsed, audit = score.audit_stage(root, stage, dispatches)
        audits.append(audit)
        for case_id, value in parsed.items():
            supplied[case_id][f"{stage['report']}_{stage['view']}"] = value
    rows = [score.analyze_case(item, supplied[item["case_id"]]) for item in items]
    aggregate = {
        "schema": "natural-event-report-receipt-format-diagnostic-v1",
        "split": split, "posthoc_diagnostic_only": True,
        "frozen_primary_replaced": False,
        "source_sha256": expected,
        "primary_status": primary["status"],
        "primary_numeric_usable_records": primary["numeric_usable_records_with_parent_artifact_binding"],
        "primary_execution_failure_counts": primary["execution_failure_counts"],
        "planned_records": len(items) * 4,
        "diagnostic_numeric_usable_records": sum(len(row["reports"]) for row in rows),
        "initial_identities_in_split": len(stages),
        "adapted_receipts": sum(row["changed"] for row in transformations),
        "manifest_format_counts": dict(Counter(row.get("source_format", "rejected") for row in transformations)),
        "adapter_rejection_counts": dict(Counter(row["adapter_rejected"] for row in transformations if "adapter_rejected" in row)),
        "remaining_execution_failure_counts": dict(Counter(f for a in audits for f in a["audit_failures"])),
        "remaining_case_failure_counts": dict(Counter(f for a in audits for errors in a["case_errors"].values() for f in errors)),
        "probability_values_modified": False,
        "complete_file_access_audit": "unavailable; receipts remain self-report",
        "all_planned": score.aggregate(rows),
        "by_fixed_batch": {str(b): score.aggregate([r for r in rows if r["batch"] == b]) for b in sorted({r["batch"] for r in rows})},
        "by_attribution": {g: score.aggregate([r for r in rows if r["attribution"] == g]) for g in ("target", "other")},
        "population_oracle": oracle["population"],
        "scope": "One artificial four-state language generator. Format compatibility is post hoc; hidden-channel oracle comparison is secondary, not natural calibration or a new mutual-information estimate."
    }
    save_new(private / f"DETAILS_{split}.json", {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "review_sha256": sha(review_path), "primary_sha256": sha(primary_path),
        "freeze_audit": freeze_audit, "transformations": transformations,
        "frozen_audits": original_audits, "diagnostic_audits": audits, "rows": rows})
    save_new(private / f"AGGREGATE_{split}.json", aggregate)
    # Aggregate only: raw receipts, identities, per-case predictions and truth stay private.
    save_new(HERE / f"DIAGNOSTIC_{split.upper()}.json", aggregate)
    return {key: aggregate[key] for key in (
        "split", "posthoc_diagnostic_only", "primary_numeric_usable_records",
        "diagnostic_numeric_usable_records", "adapted_receipts",
        "adapter_rejection_counts", "remaining_execution_failure_counts")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--split", choices=("dev", "test"), required=True)
    parser.add_argument("--review-file", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.root.resolve(), args.split, args.review_file.resolve()), ensure_ascii=False))
