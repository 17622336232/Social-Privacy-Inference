"""Record actual V10 submissions and verify the next small development batch."""

from datetime import datetime, timezone
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_interaction_corpus import CORPUS, REFERENCE
from scripts.v10_study import EFFORT, LOCAL, MODEL, RESULTS
from scripts.v9_study import controller_receipt
from src.study_io import load, save
from src.v10_navigation import Navigation, opportunity


def main():
    core = ("episode-pilot", "episode-extension", "navigation-pilot", "navigation-extension", "joint-pilot", "signal-exchange", "identity-scope")
    receipts = {stage: [load(p) for p in sorted((LOCAL / "stages").glob(f"{stage.replace('-', '_')}.attempt-*.json"))
                        if not p.name.endswith(".evidence.json")] for stage in core}
    amounts = {stage: sum(p["model_submissions"] for p in track) for stage, track in receipts.items()}
    rollup = load(RESULTS / "diagnostic_rollup.json")
    no_quota = all(not load(RESULTS / f"{stage}.json")["quota_signal"] for stage in core)
    unchanged = all((load(RESULTS / f"{stage}.json")["reader"], load(RESULTS / f"{stage}.json")["effort"]) == (MODEL, EFFORT) for stage in core)
    zero_additional_spend = all(load(RESULTS / f"{stage}.json")["incremental_usd"] == 0 for stage in core)
    all_completed = all(track and track[-1]["outcome"] == "BATCH_COMPLETE" for track in receipts.values())
    acquisition = rollup["independent_navigation_group_comparison"]["gap_minus_gap_without_closure_acquisition"]
    candidates = load(CORPUS)["worlds"]
    refs = {w["id"]: w for w in load(REFERENCE)["worlds"]}
    opportunities = {}
    for world in candidates:
        env = Navigation(world)
        row = opportunity(env, refs[world["id"]]["events"], env.roots)
        opportunities[world["id"]] = {k: row[k] for k in ("legal_page_sets", "initial_facts", "full_graph_new_facts", "unrestricted")}
    coverage = sorted(item["unrestricted"]["max_count"] for item in opportunities.values()) == [0, 2, 2, 2, 2, 2]
    chargeable_calls_authorized = 0
    valid = no_quota and unchanged and zero_additional_spend and all_completed and coverage
    output = RESULTS / "resource_reassessment.json"
    save(output, {"at": datetime.now(timezone.utc).isoformat(), "model": MODEL, "effort": EFFORT,
                  "stage_model_submissions": amounts, "total_model_submissions": sum(amounts.values()),
                  "no_quota_signal": no_quota, "all_completed": all_completed, "unchanged_registered_model": unchanged,
                  "prior_incremental_usd": 0 if zero_additional_spend else None, "chargeable_calls_authorized": chargeable_calls_authorized,
                  "previous_ablation_acquisition": acquisition, "next_group_opportunities": opportunities,
                  "scientific_basis": "Equal initial interaction counts made the earlier ranking comparisons uninformative. New independent dialogues vary reciprocity and contain equally costly branches, one true conjunctive positive and one zero-evidence group.",
                  "next_development_max_subscription_requests": 132, "ready_for_next_development": valid,
                  "formal_unlock": False, "project_complete": False})
    if os.getenv("SPI_STUDY_RECEIPT"):
        controller_receipt("BATCH_COMPLETE" if valid else "RESOURCE_BLOCKED", [output],
                           detail={"model_submissions_to_date": sum(amounts.values()), "quota_signal": not no_quota})


def bridge_review():
    from scripts.v10_identity_bridge import CORPUS as BRIDGE_CORPUS, REFERENCE as BRIDGE_REFERENCE

    selection = load(RESULTS / "interaction-scope.json")
    prior = load(RESULTS / "resource_reassessment.json")
    model_budget = sum(load(p)["model_submissions"] for p in (LOCAL / "stages").glob("interaction_scope.attempt-*.json")
                       if not p.name.endswith(".evidence.json"))
    worlds = load(BRIDGE_CORPUS)["worlds"]
    references = load(BRIDGE_REFERENCE)["worlds"]
    valid = (selection["verified"] == selection["registered"] and selection["complete_cells"] == selection["registered_cells"]
             and (selection["reader"], selection["effort"]) == (MODEL, EFFORT) and not selection["quota_signal"]
             and selection["incremental_usd"] == 0 and {w["id"] for w in worlds} == {w["id"] for w in references} and len(worlds) == 24)
    report = RESULTS / "identity_bridge_preflight.json"
    save(report, {"at": datetime.now(timezone.utc).isoformat(), "previous_model_submissions": prior["total_model_submissions"],
                  "latest_stage_submissions": model_budget, "quota_signal": selection["quota_signal"],
                  "next_physical_requests_at_most": 72, "incremental_usd": 0,
                  "frozen_blind_worlds": len(references), "model": MODEL, "effort": EFFORT,
                  "scientific_basis": "The previous deterministic scope guard changed no fields. New independently referenced conditions separately require preserving supported roles and withholding unsupported claims, at matched reads.",
                  "ready_for_next_development": valid, "formal_unlock": False, "project_complete": False})
    if os.getenv("SPI_STUDY_RECEIPT"):
        controller_receipt("BATCH_COMPLETE" if valid else "RESOURCE_BLOCKED", [report],
                           detail={"model_submissions_to_date": prior["total_model_submissions"] + model_budget,
                                   "quota_signal": selection["quota_signal"]})


def variable_review():
    from scripts.v10_variable_routes import CORPUS as VARIABLE, REFERENCE as VARIABLE_REF, two_author_max

    latest = load(RESULTS / "identity-bridge.json")
    prior = load(RESULTS / "identity_bridge_preflight.json")
    total = prior["previous_model_submissions"] + prior["latest_stage_submissions"]
    total += sum(load(p)["model_submissions"] for p in (LOCAL / "stages").glob("identity_bridge.attempt-*.json")
                 if not p.name.endswith(".evidence.json"))
    refs = {entry["id"]: entry["events"] for entry in load(VARIABLE_REF)["worlds"]}
    diagnostics = {}
    for world in load(VARIABLE)["worlds"]:
        env = Navigation(world)
        truth = refs[world["id"]]
        limit = opportunity(env, truth, env.roots)["unrestricted"]["max_count"]
        diagnostics[world["id"]] = {"any_accounts_max": limit, "two_accounts_max": two_author_max(env, truth)}
    meaningful = (len(diagnostics) == 4 and any(case["any_accounts_max"] > case["two_accounts_max"] for case in diagnostics.values())
                  and any(case["any_accounts_max"] == 0 for case in diagnostics.values()))
    valid = (meaningful and latest["registered"] == latest["verified"] and latest["registered"] == 72 and not latest["quota_signal"]
             and latest["incremental_usd"] == 0 and (latest["reader"], latest["effort"]) == (MODEL, EFFORT))
    out = RESULTS / "variable_route_preflight.json"
    save(out, {"at": datetime.now(timezone.utc).isoformat(), "model_submissions_to_date": total,
               "quota_signal": latest["quota_signal"], "forecast_physical_requests_at_most": 88, "incremental_usd": 0,
               "path_requirements": diagnostics, "ready_for_next_development": valid,
               "formal_unlock": False, "project_complete": False})
    if os.getenv("SPI_STUDY_RECEIPT"):
        controller_receipt("BATCH_COMPLETE" if valid else "RESOURCE_BLOCKED", [out],
                           detail={"model_submissions_to_date": total, "quota_signal": latest["quota_signal"]})


def joint_review():
    nav = [load(RESULTS / f"{name}.json") for name in ("interaction-scope", "variable-routes")]
    prev = load(RESULTS / "variable_route_preflight.json")
    new_attempts = [load(p) for p in (LOCAL / "stages").glob("variable_routes.attempt-*.json") if not p.name.endswith(".evidence.json")]
    valid = all(data["complete_cells"] == data["registered_cells"] and data["verified"] == data["registered"]
                and not data["quota_signal"] and data["incremental_usd"] == 0 and (data["reader"], data["effort"]) == (MODEL, EFFORT) for data in nav)
    out = RESULTS / "joint_transfer_preflight.json"
    save(out, {"at": datetime.now(timezone.utc).isoformat(), "ready_for_next_development": valid,
               "total_model_submissions": prev["model_submissions_to_date"] + sum(a["model_submissions"] for a in new_attempts),
               "forecast_physical_requests_at_most": 40, "incremental_usd": 0,
               "path_use": "Two completed new-navigation cohorts. Existing drafts are reused; the additional work is full-text reconstruction from each verified path.",
               "formal_unlock": False, "project_complete": False})
    if os.getenv("SPI_STUDY_RECEIPT"):
        controller_receipt("BATCH_COMPLETE" if valid else "RESOURCE_BLOCKED", [out])


if __name__ == "__main__":
    if sys.argv[1:] == ["--identity-bridge"]:
        bridge_review()
    elif sys.argv[1:] == ["--variable-routes"]:
        variable_review()
    elif sys.argv[1:] == ["--joint-transfer"]:
        joint_review()
    elif not sys.argv[1:]:
        main()
    else:
        raise SystemExit("Usage: v10_resource_check.py [--identity-bridge | --variable-routes | --joint-transfer]")
