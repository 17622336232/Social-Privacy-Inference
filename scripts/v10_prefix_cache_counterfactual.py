"""Reconstruct an alternative only along byte-verified previously seen packets."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_variable_routes as old
from scripts.v10_replay import inputs, variable_replay
from scripts.v10_study import LOCAL, RESULTS
from src.study_io import digest, load, save
from src.v10_navigation import Navigation, opportunity
from src.v10_prefix_plan import choose_prefix


def from_existing_packets(world, reference, old_cell):
    env = Navigation(world)
    group = world["id"]
    archive = LOCAL / "variable-routes" / group
    path, actions = env.roots, []
    while (state := env.observation(path))["choices"]:
        expected = old.packet(state, "completion")
        request = f"visit-{digest(expected)[:20]}"
        data = inputs(archive / request)
        if data is None:
            return {"complete": False, "last_path": list(path), "matched_actions": actions,
                    "unavailable": "next_exact_same_packet", "first_missing_step": len(actions) + 1}
        receipt, packet, raw = data
        if expected != packet or receipt["reference_sha"] != digest({}):
            raise ValueError(f"Changed captured decision context in {group}")
        selection, detail = choose_prefix(state, raw)
        path = (*path, selection)
        actions.append({"recorded_request": request, "selection": selection, "decision_source": detail["source"]})
    expected = old.view(state, None, "direct_draft")
    request = f"report-{digest(expected)[:20]}"
    data = inputs(archive / request)
    if data is None:
        return {"complete": False, "last_path": list(path), "matched_actions": actions,
                "unavailable": "exact_same_terminal_packet"}
    receipt, packet, raw = data
    measures = old.grade(raw, reference, state["pages"])
    if expected != packet or receipt["reference_sha"] != digest(reference) or measures != receipt["metrics"]:
        raise ValueError(f"Changed captured terminal context in {group}")
    ledger = opportunity(env, reference, path)
    original_path = old_cell["path"]
    return {
        "complete": True, "matched_actions": actions, "terminal_request": request, "path": list(path),
        "same_as_old_hard_plan": original_path == list(path),
        "newly_acquired": len(ledger["acquired"]),
        "strictly_reported": len(old.report_diagnosis(ledger, measures)["acquired_and_recovered"]),
    }


def main():
    frozen = load(RESULTS / "variable-routes.json")
    verified = variable_replay()
    if (frozen["registered"], frozen["registered_cells"]) != (
        verified["recomputed_model_receipts"], verified["complete_policy_worlds"]
    ):
        raise ValueError("The original variable-route experiment must replay")
    refs = {world["id"]: world["events"] for world in load(old.REFERENCE)["worlds"]}
    cases = {}
    for world in load(old.CORPUS)["worlds"]:
        key = world["id"]
        hard = frozen["worlds"][key]["policies"]["completion"]
        cases[key] = {"hard_acquired": len(hard["opportunity"]["acquired"]),
                      "hard_strictly_reported": len(hard["acquired_and_recovered"]),
                      "prefix_from_exact_old_packets": from_existing_packets(world, refs[key], hard)}
    save(RESULTS / "variable_prefix_cached_continuation.json", {
        "by_world": cases, "old_experiment_verified": verified, "new_reader_calls": 0,
        "scope": "Retrospective reuse on the old development worlds. Paths stop at the first missing exact archived packet. This is not an independent test or a new model run.",
    })


if __name__ == "__main__":
    main()
