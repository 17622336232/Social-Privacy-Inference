"""Run and replay independent fictional tests of a budget fallback change."""

from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_variable_routes as common
from scripts.v9_study import _paired, controller_receipt
from scripts.v10_prefix_corpus import CORPUS, REFERENCE
from scripts.v10_replay import inputs
from scripts.v10_study import EFFORT, LOCAL, MODEL, RESEARCH, RESULTS, StudyReader
from src.study_io import digest, load, save
from src.v10_episodes import reference_for_pages
from src.v10_navigation import Navigation, opportunity
from src.v10_prefix_plan import choose_prefix


TRACK = "prefix-transfer"
ARMS = ("generic", "completion", "prefix")
PROTOCOL = RESEARCH / "prefix_transfer_registration.md"


def target_opportunity(env, events, path):
    targets = [event | {"fields": {name: event["fields"][name] for name in ("participation", "role")}}
               for event in events]
    return opportunity(env, targets, path)


def prepare():
    files = [RESEARCH / f"prefix_transfer_reference_{lang}.json" for lang in ("zh", "en")]
    references = {r["id"]: r for file in files for r in load(file)["worlds"]}
    worlds = load(CORPUS)["worlds"]
    if len(worlds) != 4 or references.keys() != {w["id"] for w in worlds}:
        raise ValueError("Every new fictional world requires an independent reference")
    options = {}
    for world in worlds:
        reference = references[world["id"]]
        env = Navigation(world)
        root_ids, all_ids = env.lines(env.roots), env.lines(env.public)
        events = reference["events"]
        if len(reference_for_pages(events, all_ids)) != len(events):
            raise ValueError(f"An independent event lacks visible identity evidence: {world['id']}")
        for event in events:
            if not set(event["member_lines"]) <= all_ids or any(
                any(not set(group) <= all_ids for group in f["supports"]) for f in event["fields"].values()
            ):
                raise ValueError(f"An independent event cites a nonexistent line: {world['id']}")
        if {r["name"] for r in reference["relations"]} != {x["author"] for x in env.observation(env.roots)["choices"]} or any(
            not set(row["root_cites"]) <= root_ids for row in reference["relations"]
        ):
            raise ValueError(f"Independent relation judgments do not cover legal root candidates: {world['id']}")
        options[world["id"]] = target_opportunity(env, events, env.roots)["unrestricted"]["max_count"]
    if not (max(options.values()) > 0 and min(options.values()) == 0):
        raise ValueError("Retain independent positive and no-new-evidence controls")
    save(REFERENCE, {"worlds": list(references.values())})
    prev = load(RESULTS / "joint-transfer.json")
    healthy = (prev["registered"] == prev["verified"] and prev["registered_cells"] == prev["complete_cells"]
               and (prev["reader"], prev["effort"]) == (MODEL, EFFORT)
               and not prev["quota_signal"] and prev["incremental_usd"] == 0)
    evidence = RESULTS / "prefix_transfer_preflight.json"
    save(evidence, {"ready_for_development": healthy, "acquirable_facts_per_blind_world": options,
                   "max_new_physical_reader_calls": 84, "incremental_usd": 0,
                   "formal_unlocked": False, "project_complete": False})
    controller_receipt("BATCH_COMPLETE" if healthy else "RESOURCE_BLOCKED", [evidence, REFERENCE])


def step_packet(state, arm):
    return common.packet(state, "generic" if arm == "generic" else "completion")


def decide(state, answer, arm):
    if arm == "prefix":
        return choose_prefix(state, answer)
    return common.choose_action(arm, answer, state)


def study_paths():
    study = StudyReader(TRACK)
    worlds = load(CORPUS)["worlds"]
    references = {r["id"]: r["events"] for r in load(REFERENCE)["worlds"]}
    study.seal(worlds, [Path(__file__), CORPUS, REFERENCE, PROTOCOL, ROOT / "src/v10_prefix_plan.py",
                        ROOT / "src/v10_completion_plan.py", ROOT / "src/v10_navigation.py", ROOT / "src/v10_episodes.py",
                        ROOT / "scripts/v10_variable_routes.py"])
    finished, logical, cache, runs = 0, 0, {}, {}
    for world in worlds:
        group = world["id"]
        env = Navigation(world)
        ref = references[group]
        record = runs.setdefault(group, {})

        def read(kind, packet, truth, evaluator):
            nonlocal logical
            logical += 1
            job = f"{kind}-{digest(packet)[:20]}"
            if (group, job) not in cache:
                cache[group, job] = study.run_packet(group, job, packet, truth, evaluator)
            return job, *cache[group, job]

        order = sorted(ARMS, key=lambda arm: sha256(f"v10-prefix/{group}/{arm}".encode()).digest())
        for arm in order:
            path, moves = env.roots, []
            while (observed := env.observation(path))["choices"]:
                job, receipt, raw = read("visit", step_packet(observed, arm), {}, lambda _: {})
                if receipt is None:
                    break
                choice, reason = decide(observed, raw, arm)
                moves.append({"request": job, "observation_sha": digest(observed), "to": choice, "decision": reason})
                path = (*path, choice)
            opp = target_opportunity(env, ref, path)
            cell = {"path": list(path), "opportunity": opp, "moves": moves}
            if not observed["choices"]:
                report = common.view(observed, None, "direct_draft")
                job, receipt, _ = read("report", report, ref, lambda raw: common.grade(raw, ref, observed["pages"]))
                if receipt:
                    cell |= {"report_request": job, "report_metrics": receipt["metrics"],
                             **common.report_diagnosis(opp, receipt["metrics"])}
                    finished += 1
            record[arm] = cell
            save(study.root / group / f"{arm}-trajectory.json", cell)
    maximum_cells = len(worlds) * len(ARMS)
    paired = {}
    measures = (("acquired", lambda row: len(row["opportunity"]["acquired"])),
                ("recovered", lambda row: len(row["acquired_and_recovered"])))
    for baseline in ("generic", "completion"):
        valid = [r for r in runs.values() if all("report_request" in r[arm] for arm in ("prefix", baseline))]
        paired[baseline] = {k: _paired([m(r["prefix"]) - m(r[baseline]) for r in valid]) for k, m in measures}
    expected = len(cache) if finished == maximum_cells else max(len(study.receipts) + 1, len(cache))
    study.finish(expected, {"worlds": runs, "registered_cells": maximum_cells, "complete_cells": finished,
                            "logical_reader_requests": logical, "paired": paired,
                            "scope": "Independent synthetic development with distinct authors and blind references."})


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
                    or any(row[name] != value for name, value in common.report_diagnosis(opp, metrics).items())):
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
    if sys.argv[1:] == ["--preflight"]:
        prepare()
    elif sys.argv[1:] == ["--replay"]:
        print(replay())
    elif sys.argv[1:] == ["--diagnose"]:
        diagnose()
    elif not sys.argv[1:]:
        study_paths()
    else:
        raise SystemExit("Use no option for the study, --preflight, --replay, or --diagnose.")
