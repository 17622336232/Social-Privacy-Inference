"""Recompute V10 receipt identities, legal paths and scores with zero model calls."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_episode_extension as extension, v10_episode_pilot as pilot, v10_navigation_extension as extra_nav
from scripts import v10_identity_trial as identity, v10_joint_pilot as joint
from scripts import v10_identity_bridge as bridge
from scripts import v10_interaction_study as interaction
from scripts import v10_navigation_pilot as nav, v10_signal_exchange as signal
from scripts import v10_variable_routes as variable
from scripts.v10_study import EFFORT, LOCAL, MODEL, RESULTS
from src.study_io import digest, load, save
from src.v10_episodes import score
from src.v10_identity_guard import guard
from src.v10_navigation import Navigation, opportunity


def inputs(directory):
    path = directory / "receipt.json"
    if not path.is_file():
        return None
    r = load(path)
    supplied = load(directory / "input.json")
    raw = load(directory / r["answer_path"])
    if (r["model"], r["effort"], r["input_sha"], r["response_sha"]) != (MODEL, EFFORT, digest(supplied), digest(raw)):
        raise ValueError(f"Receipt identity mismatch for {directory}")
    return r, supplied, raw


def fixed_events(cohort, module, packet_fn):
    worlds = load(module.CORPUS)["worlds"]
    blind = {w["id"]: w["events"] for w in load(module.REFERENCE)["worlds"]}
    verified = 0
    for world in worlds:
        key = world["id"]
        truth = {"independent": blind[key], "author": world["events"]}
        snapshot = list(truth.values()) if cohort == "episode-pilot" else truth
        draft = None
        for arm in ("direct_draft", *module.REVIEW_ARMS):
            found = inputs(LOCAL / cohort / key / arm)
            if found is None:
                continue
            row, stored, raw = found
            if stored != packet_fn(world, draft, arm) or row["reference_sha"] != digest(snapshot):
                raise ValueError(f"Changed episode packet or reference for {key}/{arm}")
            if row["metrics"] != {k: score(raw, reference, world["pages"]) for k, reference in truth.items()}:
                raise ValueError(f"Changed episode score for {key}/{arm}")
            if arm == "direct_draft":
                draft = raw
            verified += 1
    return verified


def navigation():
    worlds = load(nav.CORPUS)["worlds"]
    truth = {r["id"]: r["events"] for r in load(nav.REFERENCE)["worlds"]}
    recorded_moves, reports = 0, 0
    for world in worlds:
        group = world["id"]
        root = LOCAL / "navigation-pilot" / group
        env = Navigation(world)
        for arm in nav.POLICIES:
            path = env.roots
            history = root / f"{arm}-trajectory.json"
            trail = load(history) if history.is_file() else None
            for index in range(env.budget):
                observation = env.observation(path)
                if not observation["choices"]:
                    break
                raw = None
                if arm in nav.MODEL_POLICIES:
                    found = inputs(root / f"{arm}-visit{index}")
                    if found is None:
                        break
                    row, stored, raw = found
                    if stored != nav.policy_packet(observation, arm) or row["reference_sha"] != digest({}):
                        raise ValueError(f"Unverified policy input {group}/{arm}/{index}")
                    recorded_moves += 1
                to, reason, scores = nav.choose(arm, raw, observation)
                if trail and index < len(trail["moves"]):
                    move = trail["moves"][index]
                    if (move["selected"], move["legal_menu"], move["observation_sha"], move["decision"], move["optional_scores"]) != (
                            to, observation["choices"], digest(observation), reason, scores):
                        raise ValueError(f"Archived action is not the legal policy move {group}/{arm}/{index}")
                path = (*path, to)
            result = inputs(root / f"{arm}-report")
            if result is None:
                continue
            entry, stored, body = result
            observation = env.observation(path)
            refs = truth[group]
            if (not trail or list(path) != trail["path"] or digest(opportunity(env, refs, path)) != digest(trail["opportunity"])
                    or stored != pilot.packet(observation) or entry["reference_sha"] != digest(refs)
                    or entry["metrics"] != score(body, refs, observation["pages"])):
                raise ValueError(f"Changed navigation terminal state or report {group}/{arm}")
            reports += 1
    return {"decision_receipts": recorded_moves, "report_receipts": reports}


def navigation_extension():
    refs = {row["id"]: row["events"] for row in load(extra_nav.REFERENCE)["worlds"]}
    ids = set()
    complete = 0
    for world in load(extra_nav.CORPUS)["worlds"]:
        group = world["id"]
        base = LOCAL / "navigation-extension" / group
        env = Navigation(world)
        for arm in extra_nav.ARMS:
            file = base / f"{arm}-trajectory.json"
            if not file.is_file():
                continue
            row = load(file)
            path = env.roots
            for move in row["moves"]:
                observed = env.observation(path)
                code = move["source_request"]
                if code is None:
                    body = None
                    if arm != "interaction":
                        raise ValueError("A model strategy is missing its navigation receipt")
                else:
                    identity, packet, body = inputs(base / code)
                    policy = "generic" if arm == "generic" else "gap"
                    if packet != nav.policy_packet(observed, policy) or identity["reference_sha"] != digest({}):
                        raise ValueError("Independent navigation used a changed read")
                    ids.add((group, code))
                effective = "gap" if arm == "gap_without_closure" else arm
                if arm == "gap_without_closure":
                    body = extra_nav.ablated(body)
                selected, reason, rank = nav.choose(effective, body, observed)
                if (selected, reason, rank, digest(observed)) != (move["selected"], move["reason"], move["ranked"], move["observation_sha"]):
                    raise ValueError("Changed independent navigation action")
                path = (*path, selected)
            if list(path) != row["path"] or digest(opportunity(env, refs[group], path)) != digest(row["opportunity"]):
                raise ValueError("Changed navigation world, terminal state or independent reference")
            if "report_request" in row:
                code = row["report_request"]
                receipt, packet, body = inputs(base / code)
                observed = env.observation(path)
                if (packet != extension.view(observed, None, "direct_draft") or receipt["reference_sha"] != digest(refs[group])
                        or receipt["metrics"] != score(body, refs[group], observed["pages"])):
                    raise ValueError("Changed independent cohort report")
                ids.add((group, code))
                complete += 1
    return {"unique_receipts_replayed": len(ids), "complete_policy_worlds": complete}


def joint_replay():
    reference = {row["id"]: row["events"] for row in load(joint.REFERENCE)["worlds"]}
    summary_path = RESULTS / "joint-pilot.json"
    cells = load(summary_path)["worlds"] if summary_path.exists() else {}
    requests = set()
    checks = 0
    for world in load(joint.CORPUS)["worlds"]:
        key = world["id"]
        env = Navigation(world)
        for selector in joint.POLICIES:
            root = LOCAL / "navigation-pilot" / key
            trail_file = root / f"{selector}-trajectory.json"
            original = inputs(root / f"{selector}-report")
            if not trail_file.exists() or original is None:
                continue
            trail = load(trail_file)
            pages = env.observation(trail["path"])["pages"]
            visible = {"target": env.target, "pages": pages}
            for arm in joint.READERS:
                expected = extension.view(visible, original[2], arm)
                job = f"{arm}-{digest(expected)[:18]}"
                result = inputs(LOCAL / "joint-pilot" / key / job)
                if result is None:
                    continue
                receipt, packet, raw = result
                metrics = score(raw, reference[key], pages)
                if (packet != expected or receipt["reference_sha"] != digest(reference[key]) or receipt["metrics"] != metrics):
                    raise ValueError(f"Changed joint draft, visible sources, reference or score: {key}/{selector}/{arm}")
                archived = cells.get(key, {}).get(selector, {}).get(arm)
                diagnosis = nav.report_diagnosis(trail["opportunity"], metrics)
                if archived and digest(archived) != digest({"receipt_arm": job, "metrics": metrics, **diagnosis}):
                    raise ValueError(f"Changed crossed-pipeline diagnosis: {key}/{selector}/{arm}")
                requests.add((key, job))
                checks += 1
    return {"recomputed_model_receipts": len(requests), "recomputed_policy_reader_cells": checks}


def identity_replay():
    reference = {row["id"]: row["events"] for row in load(identity.REFERENCE)["worlds"]}
    verified = 0
    for world in load(identity.CORPUS)["worlds"]:
        key = world["id"]
        pages = world["pages"]
        refs = {"independent": reference[key], "author": world["events"]}
        previous = None
        for arm in ("direct_draft", "direct_review"):
            record = inputs(LOCAL / "identity-scope" / key / arm)
            if record is None:
                continue
            receipt, packet, raw = record
            guarded, actions = guard({"target": world["target"], "pages": pages}, raw)
            metrics = {"scope_changes": actions, **{name: {"direct": score(raw, ref, pages),
                       "guarded": score(guarded, ref, pages)} for name, ref in refs.items()}}
            if (packet != extension.view(world, previous, arm) or receipt["reference_sha"] != digest(refs)
                    or receipt["metrics"] != metrics):
                raise ValueError(f"Changed challenge reference, packet or guard result: {key}/{arm}")
            previous = raw
            verified += 1
    return verified


def interaction_replay():
    refs = {row["id"]: row["events"] for row in load(interaction.REFERENCE)["worlds"]}
    physical = set()
    finished = 0
    for world in load(interaction.CORPUS)["worlds"]:
        key = world["id"]
        env = Navigation(world)
        directory = LOCAL / "interaction-scope" / key
        for arm in interaction.POLICIES:
            record = directory / f"{arm}-trajectory.json"
            if not record.exists():
                continue
            trail = load(record)
            path = env.roots
            for move in trail["moves"]:
                observed = env.observation(path)
                job = move["raw_request"]
                raw = None
                if arm != "interaction":
                    receipt, packet, raw = inputs(directory / job)
                    if packet != interaction.read_packet(observed, arm) or receipt["reference_sha"] != digest({}):
                        raise ValueError(f"Changed interaction reader input: {key}/{arm}/{job}")
                    physical.add((key, job))
                expected, reason, rankings, allowed = interaction.route_choice(arm, raw, observed)
                if (expected, reason, rankings, allowed, observed["choices"], digest(observed)) != (
                        move["selected"], move["reason"], move["ranked"], move["reserves_remaining_route"],
                        move["legal_menu"], move["observation_sha"]):
                    raise ValueError(f"Changed registered interaction path: {key}/{arm}")
                path = (*path, expected)
            terminal = env.observation(path)
            ledger = opportunity(env, refs[key], path)
            if list(path) != trail["path"] or digest(ledger) != digest(trail["opportunity"]):
                raise ValueError(f"Changed budget or evidence opportunity: {key}/{arm}")
            if "report_request" in trail:
                job = trail["report_request"]
                receipt, packet, raw = inputs(directory / job)
                scores = score(raw, refs[key], terminal["pages"])
                if (packet != extension.view(terminal, None, "direct_draft") or receipt["reference_sha"] != digest(refs[key])
                        or receipt["metrics"] != scores or trail["report_metrics"] != scores):
                    raise ValueError(f"Changed interaction terminal report or reference: {key}/{arm}")
                physical.add((key, job))
                finished += 1
    return {"recomputed_model_receipts": len(physical), "complete_policy_worlds": finished}


def bridge_replay():
    if not bridge.REFERENCE.is_file():
        return 0
    refs = {row["id"]: row for row in load(bridge.REFERENCE)["worlds"]}
    checked = 0
    for world in load(bridge.CORPUS)["worlds"]:
        key = world["id"]
        draft = None
        for arm in bridge.ARMS:
            found = inputs(LOCAL / "identity-bridge" / key / arm)
            if found is None:
                continue
            receipt, packet, raw = found
            if (packet != bridge.prompt(world, draft, arm) or receipt["reference_sha"] != digest(refs[key])
                    or receipt["metrics"] != bridge.grade(raw, refs[key], world["pages"])):
                raise ValueError(f"Changed identity bridge answer, packet or metadata: {key}/{arm}")
            if arm == "direct_draft":
                draft = raw
            checked += 1
    return checked


def variable_replay():
    refs = {row["id"]: row["events"] for row in load(variable.REFERENCE)["worlds"]} if variable.REFERENCE.is_file() else {}
    unique, complete = set(), 0
    for world in load(variable.CORPUS)["worlds"] if refs else []:
        key = world["id"]
        env = Navigation(world)
        root = LOCAL / "variable-routes" / key
        for arm in variable.ARMS:
            file = root / f"{arm}-trajectory.json"
            if not file.exists():
                continue
            trace, path = load(file), env.roots
            for move in trace["moves"]:
                state = env.observation(path)
                raw, request = None, move["request"]
                if arm != "interaction":
                    reading, packet, raw = inputs(root / request)
                    if packet != variable.packet(state, arm) or reading["reference_sha"] != digest({}):
                        raise ValueError(f"Changed variable-route navigation packet {key}/{arm}")
                    unique.add((key, request))
                action, recorded = variable.choose_action(arm, raw, state)
                if arm in ("completion", "cost_blind"):
                    other = "completion" if arm == "cost_blind" else "cost_blind"
                    recorded["same_packet_other_cost_setting"] = variable.choose_action(other, raw, state)[0]
                if (action, recorded, state["choices"], digest(state)) != (
                        move["selected"], move["decision"], move["legal_menu"], move["observation_sha"]):
                    raise ValueError(f"Changed variable route, cost forecast or shared-menu contrast {key}/{arm}")
                path = (*path, action)
            if list(path) != trace["path"] or digest(opportunity(env, refs[key], path)) != digest(trace["opportunity"]):
                raise ValueError(f"Changed variable-route evidence opportunities {key}/{arm}")
            if "report_request" in trace:
                request = trace["report_request"]
                reading, packet, raw = inputs(root / request)
                state = env.observation(path)
                grade = variable.grade(raw, refs[key], state["pages"])
                if (packet != extension.view(state, None, "direct_draft") or reading["reference_sha"] != digest(refs[key])
                        or reading["metrics"] != grade or trace["report_metrics"] != grade):
                    raise ValueError(f"Changed final variable-route reader scores {key}/{arm}")
                unique.add((key, request))
                complete += 1
    return {"recomputed_model_receipts": len(unique), "complete_policy_worlds": complete}


def joint_transfer_replay():
    from scripts.v10_joint_transfer import READERS, TRACKS

    count, keys = 0, set()
    for track, module, candidate in TRACKS:
        sealed = RESULTS / f"{track}.json"
        if not sealed.is_file():
            continue
        summaries = load(sealed)["worlds"]
        references = {row["id"]: row["events"] for row in load(module.REFERENCE)["worlds"]}
        for world in load(module.CORPUS)["worlds"]:
            key = world["id"]
            env = Navigation(world)
            for selector in ("generic", candidate):
                first = summaries[key]["policies"][selector]
                original_receipt, original_packet, draft = inputs(LOCAL / track / key / first["report_request"])
                pages = env.observation(first["path"])["pages"]
                shared = {"target": world["target"], "pages": pages}
                ref = references[key]
                if original_packet != bridge.prompt(shared, None, "direct_draft") or original_receipt["reference_sha"] != digest(ref):
                    raise ValueError(f"Changed terminal draft before joint cross-over {key}/{selector}")
                for reader in READERS:
                    expected = bridge.prompt(shared, draft, reader)
                    job = f"{reader}-{digest(expected)[:16]}"
                    response = inputs(LOCAL / "joint-transfer" / key / job)
                    if response is None:
                        continue
                    receipt, packet, raw = response
                    scorer = variable.grade if track == "variable-routes" else score
                    if packet != expected or receipt["reference_sha"] != digest(ref) or receipt["metrics"] != scorer(raw, ref, pages):
                        raise ValueError(f"Changed independent crossed pipeline input or score {key}/{selector}/{reader}")
                    keys.add((key, job))
                    count += 1
    return {"recomputed_model_receipts": len(keys), "recomputed_policy_reader_cells": count}


def special_tracks():
    counts = {}
    for key in ("joint-pilot", "signal-exchange", "identity-scope"):
        paths = sorted((LOCAL / key).glob("*/*/receipt.json"))
        for receipt in paths:
            inputs(receipt.parent)
        counts[key] = {"raw_identity_verified": len(paths)}
    counts["joint-pilot"].update(joint_replay())
    counts["identity-scope"]["recomputed_model_receipts"] = identity_replay()
    result = RESULTS / "signal-exchange.json"
    if result.is_file():
        saved = load(result)
        for seed in load(signal.CORPUS)["seeds"]:
            key = seed["id"]
            for cue, snapshot in saved["worlds"][key].items():
                env, profiles, _ = signal.synthetic_case(seed, int(cue), 0)
                state = env.observation(env.roots)
                if digest(state) != snapshot["initial_observation_sha"]:
                    raise ValueError("Changed signal-exchange initial state")
                for arm, take in snapshot["methods"].items():
                    receipt, packet, raw = inputs(LOCAL / "signal-exchange" / key / f"{arm}-cue{cue}")
                    expected, reason, ranking = nav.choose(arm, raw, state)
                    if (packet != nav.policy_packet(state, arm) or expected != profiles[take["branch"]]
                            or receipt["reference_sha"] != digest({}) or reason != take["decision"] or ranking != take["scores"]):
                        raise ValueError("Changed randomized cue-swap decision")
                    result = []
                    for hidden in (0, 1):
                        trial, _, works = signal.synthetic_case(seed, int(cue), hidden)
                        if trial.observation(trial.roots) != state:
                            raise ValueError("The hidden variant was visible early")
                        terminal = (*trial.roots, expected, works[take["branch"]])
                        trial.replay(terminal)
                        if list(terminal) != take["path"]:
                            raise ValueError("Changed chosen work in the hidden variant")
                        result.append(trial.public[terminal[-1]]["lines"][0]["text"] == seed["proof_text"])
                    if result != take["hidden_disclosure_recovered"]:
                        raise ValueError("Changed hidden-disclosure score")
        counts["signal-exchange"]["decision_replayed"] = counts["signal-exchange"]["raw_identity_verified"]
    return counts


def main():
    report = {"episode_pilot": fixed_events("episode-pilot", pilot, pilot.packet),
              "episode_extension": fixed_events("episode-extension", extension, extension.view),
              "navigation_pilot": navigation(), "navigation_extension": navigation_extension(),
              "additional_conditions": special_tracks(), "interaction_scope": interaction_replay(),
              "identity_bridge": bridge_replay(), "variable_routes": variable_replay(), "joint_transfer": joint_transfer_replay()}
    from scripts.v10_prefix_result import REFERENCE as PREFIX_REFERENCE, replay as prefix_replay

    if PREFIX_REFERENCE.is_file():
        report["prefix_transfer"] = prefix_replay()
        archived = RESULTS / "prefix-transfer.json"
        report["prefix_transfer"]["sealed"] = archived.is_file() and (
            load(archived)["complete_cells"] == load(archived)["registered_cells"]
        )
    combination = RESULTS / "evidence_combination_replay.json"
    if combination.is_file():
        report["evidence_combination"] = load(combination)
    if (RESULTS / "withdrawal-review.json").is_file():
        from scripts.v10_withdrawal_study import run as withdrawal_replay

        withdrawal_replay(replay=True)
        report["withdrawal_review"] = load(RESULTS / "withdrawal_review_replay.json")
    if (RESULTS / "reading-length.json").is_file():
        from scripts.v10_reading_length import run as reading_length_replay

        reading_length_replay(replay=True)
        report["reading_length"] = load(RESULTS / "reading_length_replay.json")
    if (RESULTS / "interaction_channels_replay.json").is_file():
        from scripts.v10_interaction_channels import run as interaction_channels_replay

        interaction_channels_replay(replay=True)
        report["interaction_channels"] = load(RESULTS / "interaction_channels_replay.json")
    if (RESULTS / "open_occurrences_replay.json").is_file():
        from scripts.v10_open_occurrences import run as open_occurrences_replay

        open_occurrences_replay(replay=True)
        report["open_occurrences"] = load(RESULTS / "open_occurrences_replay.json")
    save(RESULTS / "offline_replay.json", report)
    print(report)


if __name__ == "__main__":
    main()
