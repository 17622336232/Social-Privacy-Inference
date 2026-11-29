"""Summarize completed V10 evidence without reopening the formal research gate."""

from collections import Counter
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_study import RESULTS
from scripts.v9_study import controller_receipt
from src.study_io import load, save
from src.v8_evaluation import prf


def summarize_navigation(report):
    arms = {}
    for group in report["worlds"].values():
        for arm, row in group.items():
            if "report_metrics" not in row:
                continue
            total = arms.setdefault(arm, {"opportunity": Counter(), "metrics": {}})
            trace = row["opportunity"]
            acquired = {tuple(x) for x in trace["acquired"]}
            any_path = {tuple(x) for x in trace["unrestricted"]["ever"]}
            selected_accounts = {tuple(x) for x in trace["selected_authors_only"]["ever"]}
            total["opportunity"].update({
                "worlds": 1, "paid_visits": trace["paid_visits"], "jointly_reachable_max_count": trace["unrestricted"]["max_count"],
                "individually_reachable": len(any_path), "acquired": len(acquired), "recovered": len(row["acquired_and_recovered"]),
                "account_selection_gap_joint_max": trace["account_selection_gap"], "within_account_gap_joint_max": trace["within_account_gap"],
                "individually_unreachable_at_budget": len(trace["budget_unreachable"]),
                "individually_reachable_missing_selected_account": len(any_path - selected_accounts),
                "individually_reachable_selected_account_but_missing_page": len(selected_accounts - acquired),
                "acquired_but_not_recovered": len(row["acquired_not_supported_in_report"]),
                "no_increment_worlds": int(not trace["unrestricted"]["max_count"]),
                "no_full_graph_increment_worlds": int(not trace["full_graph_new_facts"]),
            })
            metrics = row["report_metrics"]
            measures = {"open_events": metrics["event_detection"], "strict_events": metrics["strict_events"],
                        "attendance_supported": metrics["fields"]["participation"]["supported"],
                        "role_supported": metrics["fields"]["role"]["supported"]}
            for key, values in measures.items():
                counter = total["metrics"].setdefault(key, Counter())
                counter.update({k: values[k] for k in ("tp", "fp", "fn")})
            total["opportunity"].update({"missed_events": len(metrics["missed_events"]),
                                        "merges": len(metrics["merge_predictions"]), "splits": len(metrics["split_events"]),
                                        "reader_format_errors": metrics["format_errors"]})
    return {arm: {"opportunity": dict(total["opportunity"]), "full_reference_scores": {
        metric: prf(counts["tp"], counts["fp"], counts["fn"]) for metric, counts in total["metrics"].items()}}
        for arm, total in arms.items()}


def summarize_episodes(report):
    by_arm = {}
    for group in report["worlds"].values():
        for arm, result in group.items():
            row = result["independent"]
            counts = by_arm.setdefault(arm, {key: Counter() for key in (
                "event_detection", "strict_events", "participation_value", "participation_supported", "role_value", "role_supported", "issues")})
            for name in ("event_detection", "strict_events"):
                counts[name].update({k: row[name][k] for k in ("tp", "fp", "fn")})
            for field in ("role", "participation"):
                for mode in ("value", "supported"):
                    counts[f"{field}_{mode}"].update({k: row["fields"][field][mode][k] for k in ("tp", "fp", "fn")})
            for key in ("missed_events", "merge_predictions", "split_events"):
                counts["issues"][key] += len(row[key])
            counts["issues"]["format_errors"] += row["format_errors"]
    return {arm: {k: dict(v) if k == "issues" else prf(v["tp"], v["fp"], v["fn"]) for k, v in modes.items()}
            for arm, modes in by_arm.items()}


def main():
    stages = ("navigation-pilot", "episode-extension", "joint-pilot", "navigation-extension")
    paths = {k: RESULTS / f"{k}.json" for k in stages}
    views = {k: load(path) for k, path in paths.items()}
    incomplete = [k for k, row in views.items() if row["verified"] != row["registered"]
                  or ("registered_cells" in row and row["complete_cells"] != row["registered_cells"])]
    rollup = {
        "stage_results": {k: {"registered": r["registered"], "verified": r["verified"]} for k, r in views.items()},
        "navigation_pilot": summarize_navigation(views["navigation-pilot"]),
        "navigation_extension": summarize_navigation(views["navigation-extension"]),
        "fixed_lifecycle_extension": summarize_episodes(views["episode-extension"]),
        "fixed_lifecycle_group_comparison": views["episode-extension"]["scoped_minus_direct_paired_strict_f1"],
        "independent_navigation_group_comparison": views["navigation-extension"]["paired"],
        "joint_new_facts": views["joint-pilot"]["supported_new_facts_by_cell"],
        "joint_group_difference": views["joint-pilot"]["paired_full_system_gain"],
        "incomplete": incomplete, "project_complete": False, "formal": "FORMAL_TEST_LOCKED",
    }
    destination = RESULTS / "diagnostic_rollup.json"
    save(destination, rollup)
    if os.getenv("SPI_STUDY_RECEIPT"):
        controller_receipt("RESOURCE_BLOCKED" if incomplete else "BATCH_COMPLETE", [destination, *paths.values()],
                           detail={"incomplete": incomplete, "project_complete": False})


if __name__ == "__main__":
    main()
