"""Summarize verified independent crossed runs with explicit denominators."""

from collections import Counter, defaultdict
import os
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v9_study import controller_receipt
from scripts.v10_joint_transfer import READERS, TRACKS
from scripts.v10_replay import inputs, joint_transfer_replay
from scripts.v10_study import LOCAL, RESULTS
from src.study_io import load, save
from src.v10_episodes import prf


def tally_path(path, cell):
    metrics, opportunity = cell["metrics"], path["opportunity"]
    acquired = len(opportunity["acquired"])
    recovered = len(cell["acquired_and_recovered"])
    if recovered + len(cell["acquired_not_supported_in_report"]) != acquired:
        raise ValueError("Path-specific acquired facts do not match the archived report ledger")
    target_errors = Counter(
        record["field_outcomes"][field]
        for record in metrics["records"]
        for field in ("participation", "role")
    )
    return {
        "paid_visits": opportunity["paid_visits"], "budget_max_acquired": opportunity["unrestricted"]["max_count"],
        "acquired": acquired, "acquired_and_recovered": recovered,
        "acquired_but_missing_or_unsupported": acquired - recovered,
        "event_detection": metrics["event_detection"], "complete_records": metrics["strict_events"],
        "strict_supported_facts_on_visible_reference": [metrics["fields"][name]["supported"] for name in metrics["fields"]],
        "target_outcomes": dict(target_errors), "merge_predictions": len(metrics["merge_predictions"]),
        "split_events": len(metrics["split_events"]), "format_errors": metrics["format_errors"],
    }


def combine(rows):
    def micro(measures):
        return prf(*(sum(row[name] for row in measures) for name in ("tp", "fp", "fn")))

    target = Counter()
    for row in rows:
        target.update(row["target_outcomes"])
    sums = {name: sum(row[name] for row in rows) for name in (
        "paid_visits", "budget_max_acquired", "acquired", "acquired_and_recovered", "acquired_but_missing_or_unsupported",
        "merge_predictions", "split_events", "format_errors"
    )}
    asserted = sum(target[k] for k in ("supported", "bad_citations", "wrong_or_unsupported_value"))
    target_errors = target["bad_citations"] + target["wrong_or_unsupported_value"]
    return {
        **sums, "worlds": len(rows), "target_field_outcomes": target, "target_assertions": asserted,
        "target_strict_assertion_failure_rate": target_errors / asserted if asserted else None,
        "event_detection_micro": micro([row["event_detection"] for row in rows]),
        "complete_records_micro": micro([row["complete_records"] for row in rows]),
        "all_supported_facts_visible_reference_micro": micro([
            field for row in rows for field in row["strict_supported_facts_on_visible_reference"]
        ]),
        "acquired_fact_reporting_rate": sums["acquired_and_recovered"] / sums["acquired"] if sums["acquired"] else None,
    }


def main():
    source = RESULTS / "joint-transfer.json"
    result = load(source)
    replayed = joint_transfer_replay()
    if (result["registered_cells"], result["registered"]) != (
        replayed["recomputed_policy_reader_cells"], replayed["recomputed_model_receipts"]
    ):
        raise ValueError("All independent crossed cells and original reports must replay before diagnosis")
    evidence = [source]
    cohorts = {}
    for track, _, candidate in TRACKS:
        prior = RESULTS / f"{track}.json"
        evidence.append(prior)
        prior_worlds = load(prior)["worlds"]
        cells = defaultdict(list)
        cost = defaultdict(dict)
        for group, prior_world in prior_worlds.items():
            for selector in ("generic", candidate):
                row = result["worlds"][group]["cells"][selector]
                path = prior_world["policies"][selector]
                for reader, cell in row["readers"].items():
                    receipt, _, _ = inputs(LOCAL / "joint-transfer" / group / cell["request"])
                    if row["path"] != path["path"] or receipt["metrics"] != cell["metrics"]:
                        raise ValueError("A crossed-path summary does not match archived source and receipt")
                    cells[selector, reader].append(tally_path(path, cell))
                    cost[reader][group, cell["request"]] = receipt
        if set(cells) != {(selector, reader) for selector in ("generic", candidate) for reader in READERS}:
            raise ValueError("A registered selector-reader combination is missing")
        resources = {}
        for reader, jobs in cost.items():
            times = [r["wall_seconds"] for r in jobs.values() if r["wall_seconds"] is not None]
            resources[reader] = {
                "unique_requests": len(jobs), "requests_with_timing": len(times),
                "median_response_seconds": median(times) if times else None,
                "total_response_seconds": sum(times),
                "average_packet_bytes": sum(row["input_bytes"] for row in jobs.values()) / len(jobs),
                "observed_tokens": {k: sum((row["cli_usage"] or {}).get(k, 0) for row in jobs.values())
                                    for k in ("input_tokens", "output_tokens", "reasoning_output_tokens")},
            }
        cohorts[track] = {"selectors": {selector: {reader: combine(cells[selector, reader]) for reader in READERS}
                                        for selector in ("generic", candidate)},
                          "paired": result["reader_method_pairs_by_cohort"][track], "resources": resources}
    destination = RESULTS / "joint_transfer_diagnosis.json"
    save(destination, {
        "cohorts": cohorts, "replayed": replayed, "project_complete": False, "formal_unlocked": False,
        "scope": ("Fictional development. Visible-reference event and fact metrics use the route-specific reference. "
                  "Strict target assertion failures can include unrecognized wording and do not by themselves show mistaken identity. "
                  "Costs here count unique crossed-reader requests; navigation was already archived."),
    })
    if os.getenv("SPI_STUDY_RECEIPT"):
        controller_receipt("BATCH_COMPLETE", [destination, *evidence],
                           detail={"project_complete": False, **replayed})


if __name__ == "__main__":
    main()
