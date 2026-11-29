"""Replay and diagnose prefix development while preserving the original execution seal."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_prefix_transfer import (
    ARMS, CORPUS, LOCAL, REFERENCE, RESULTS, TRACK, common, decide, step_packet, target_opportunity,
)
from scripts.v10_replay import inputs
from scripts.v9_study import controller_receipt
from src.study_io import digest, load, save
from src.v10_navigation import Navigation


def replay():
    physical, completed = set(), 0
    refs = {row["id"]: row["events"] for row in load(REFERENCE)["worlds"]}
    for world in load(CORPUS)["worlds"]:
        key = world["id"]
        env = Navigation(world)
        local = LOCAL / TRACK / key
        for arm in ARMS:
            file = local / f"{arm}-trajectory.json"
            if not file.is_file():
                continue
            row = load(file)
            path = env.roots
            for move in row["moves"]:
                state = env.observation(path)
                job = move["request"]
                receipt, prompt, raw = inputs(local / job)
                to, decision = decide(state, raw, arm)
                if ((to, decision, digest(state)) != (move["to"], move["decision"], move["observation_sha"])
                    or prompt != step_packet(state, arm) or receipt["reference_sha"] != digest({})):
                    raise ValueError(f"A registered path no longer replays: {key}/{arm}")
                path = (*path, to)
                physical.add((key, job))
            opp = target_opportunity(env, refs[key], path)
            if list(path) != row["path"] or digest(opp) != digest(row["opportunity"]):
                raise ValueError(f"Changed archived opportunity: {key}/{arm}")
            if "report_request" not in row:
                continue
            job = row["report_request"]
            receipt, prompt, raw = inputs(local / job)
            state = env.observation(path)
            metrics = common.grade(raw, refs[key], state["pages"])
            if (prompt != common.view(state, None, "direct_draft") or receipt["reference_sha"] != digest(refs[key])
                    or metrics != receipt["metrics"] or metrics != row["report_metrics"]
                    or any(digest(row[name]) != digest(value) for name, value in common.report_diagnosis(opp, metrics).items())):
                raise ValueError(f"A registered end report no longer replays: {key}/{arm}")
            completed += 1
            physical.add((key, job))
    return {"recomputed_model_receipts": len(physical), "complete_policy_worlds": completed}


def diagnose():
    from scripts.v10_joint_diagnosis import combine, tally_path

    source = RESULTS / f"{TRACK}.json"
    frozen = load(source)
    reproduced = replay()
    if (frozen["registered_cells"], frozen["registered"]) != (
        reproduced["complete_policy_worlds"], reproduced["recomputed_model_receipts"]
    ):
        raise ValueError("Every newly registered path and report must replay")
    totals = {}
    for arm in ARMS:
        rows = [w[arm] for w in frozen["worlds"].values()]
        totals[arm] = combine([tally_path(row, row | {"metrics": row["report_metrics"]}) for row in rows])
        totals[arm]["prefix_actions_taken"] = sum(move["decision"]["source"] == "forecast_prefix"
                                                 for row in rows for move in row["moves"])
    changes = {}
    for key, rows in frozen["worlds"].items():
        hard, prefix = rows["completion"], rows["prefix"]
        differing = [(i, a, b) for i, (a, b) in enumerate(zip(hard["moves"], prefix["moves"]), 1) if a["to"] != b["to"]]
        if not differing:
            changes[key] = None
            continue
        i, a, b = differing[0]
        if a["request"] != b["request"] or b["decision"]["source"] != "forecast_prefix":
            raise ValueError("First difference is not attributable to the new same-input fallback")
        changes[key] = {"first_paid_step": i, "same_request": True,
                        "acquired_difference": len(prefix["opportunity"]["acquired"]) - len(hard["opportunity"]["acquired"]),
                        "recovered_difference": len(prefix["acquired_and_recovered"]) - len(hard["acquired_and_recovered"])}
    output = RESULTS / "prefix_transfer_diagnosis.json"
    save(output, {"totals": totals, "first_route_differences": changes, "paired": frozen["paired"], "replayed": reproduced,
                  "scope": "Independent development. The raw strict fields are retained. Target participation and role define the new facts.",
                  "formal_unlocked": False, "project_complete": False})
    controller_receipt("BATCH_COMPLETE", [output, source], detail={"project_complete": False, **reproduced})


if __name__ == "__main__":
    if sys.argv[1:] == ["--diagnose"]:
        diagnose()
    elif not sys.argv[1:]:
        print(replay())
    else:
        raise SystemExit("Use no option for playback, or --diagnose for a complete archive.")
