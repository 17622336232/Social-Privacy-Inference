"""Diagnose where frozen unequal-route policies lose attainable evidence."""

from collections import Counter
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_variable_routes as variable
from scripts.v10_replay import variable_replay
from scripts.v10_study import RESULTS
from scripts.v9_study import controller_receipt
from src.study_io import load, save
from src.v10_navigation import Navigation, available_facts


def analyze(world, reference, policies):
    env = Navigation(world)
    initial = available_facts(reference, env.lines(env.roots))
    paths = [(set(path), len(available_facts(reference, env.lines(path)) - initial)) for path in env.search()]

    def eligible_max(path):
        return max(value for allowed, value in paths if set(path) <= allowed)

    details = {}
    for arm, row in policies.items():
        path = env.roots
        diagnostics = []
        for index, step in enumerate(row["moves"], 1):
            now = eligible_max(path)
            path = (*path, step["selected"])
            after = eligible_max(path)
            decision = step["decision"]
            diagnostics.append({"paid_step": index, "selection": step["selected"], "method_decision": decision["source"],
                                "fallback_reason": decision.get("reason"), "remaining_strict_opportunity_lost": now - after,
                                "counterfactual_cost_choice_on_same_input": decision.get("same_packet_other_cost_setting")})
        archive = row["opportunity"]
        if list(path) != row["path"] or eligible_max(path) != len(archive["acquired"]):
            raise ValueError(f"Terminal acquired evidence does not match the enumerated graph: {world['id']}/{arm}")
        details[arm] = {"moves": diagnostics, "acquired": len(archive["acquired"]),
                        "recovered": len(row["acquired_and_recovered"]), "acquire_then_miss": len(row["acquired_not_supported_in_report"]),
                        "first_opportunity_loss": next((m["paid_step"] for m in diagnostics if m["remaining_strict_opportunity_lost"]), None)}
    full, ablated = (details[name]["moves"] for name in ("completion", "cost_blind"))
    first_difference = next((i for i, (a, b) in enumerate(zip(full, ablated), 1) if a["selection"] != b["selection"]), None)
    if first_difference is not None:
        a, b = full[first_difference - 1], ablated[first_difference - 1]
        same_request = (policies["completion"]["moves"][first_difference - 1]["request"] ==
                        policies["cost_blind"]["moves"][first_difference - 1]["request"])
        if (not same_request or a["counterfactual_cost_choice_on_same_input"] != b["selection"] or
                b["counterfactual_cost_choice_on_same_input"] != a["selection"]):
            raise ValueError("First cost contrast was not from the same observed packet")
    return {"two_author_only_oracle": variable.two_author_max(env, reference), "any_author_oracle": eligible_max(env.roots),
            "first_cost_ablation_difference": first_difference, "policies": details}


def main():
    frozen = RESULTS / "variable-routes.json"
    report = load(frozen)
    replayed = variable_replay()
    if report["registered_cells"] != replayed["complete_policy_worlds"] or report["verified"] != replayed["recomputed_model_receipts"]:
        raise ValueError("Every frozen trajectory and unique read must replay before diagnosing it")
    refs = {r["id"]: r["events"] for r in load(variable.REFERENCE)["worlds"]}
    cases = {w["id"]: analyze(w, refs[w["id"]], report["worlds"][w["id"]]["policies"])
             for w in load(variable.CORPUS)["worlds"]}
    sums = {}
    for arm in variable.ARMS:
        rows = [case["policies"][arm] for case in cases.values()]
        sums[arm] = {"total_acquired": sum(r["acquired"] for r in rows), "total_recovered": sum(r["recovered"] for r in rows),
                     "loss_first_step": [r["first_opportunity_loss"] for r in rows],
                     "fallback_reasons": Counter(m["fallback_reason"] for r in rows for m in r["moves"] if m["fallback_reason"])}
    dest = RESULTS / "variable_route_diagnosis.json"
    save(dest, {"by_arm": sums, "worlds": cases, "paired": report["paired"], "replayed": replayed,
                "scope": "A post hoc perfect-information opportunity ledger. It describes where the action exhausted options, not whether hidden evidence was distinguishable in advance.",
                "project_complete": False, "formal_unlocked": False})
    if os.getenv("SPI_STUDY_RECEIPT"):
        controller_receipt("BATCH_COMPLETE", [dest, frozen], detail={"worlds": len(cases), "project_complete": False})


if __name__ == "__main__":
    main()
