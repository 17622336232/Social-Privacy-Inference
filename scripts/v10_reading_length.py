"""Move identical neutral prose between already opened fictional lines."""

import argparse
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_variable_routes as navigation
from scripts.v10_data_audit import same_kind_auc
from scripts.v10_episode_extension import view
from scripts.v10_natural_calibration import BLIND, CORPUS, REFERENCE
from scripts.v10_replay import inputs
from scripts.v10_study import EFFORT, LOCAL, MODEL, RESEARCH, RESULTS, StudyReader
from scripts.v10_withdrawal_study import DRAFT, summarize_world
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired, controller_receipt
from src.study_io import digest, load, save
from src.v10_episodes import score
from src.v10_navigation import Navigation, available_facts


TRACK = "reading-length"
NOTES = RESEARCH / "reading_length_notes.json"
REVIEW = RESEARCH / "reading_length_independent_review.json"
QA = LOCAL / "reading_length_semantic_blind.json"
PROTOCOL = RESEARCH / "reading_length_registration.md"
PREFLIGHT = RESULTS / "reading_length_preflight.json"
REPLAY = RESULTS / "reading_length_replay.json"
ARMS = ("witness_long", "background_long")
BUDGET = 4


def target_fields(events):
    return [event | {"fields": {name: event["fields"][name] for name in ("participation", "role")}}
            for event in events]


def body_pair(world, targets, notes):
    witnesses = {line for event in targets for field in event["fields"].values()
                 for group in field["supports"] for line in group}
    variants = {arm: deepcopy(world) for arm in ARMS}
    changes = {}
    for index, page in enumerate(world["pages"]):
        if page["id"] in world["roots"]:
            continue
        hits = [i for i, line in enumerate(page["lines"]) if line["id"] in witnesses]
        others = [i for i, line in enumerate(page["lines"]) if line["id"] not in witnesses]
        if not hits or not others:
            continue
        longest = lambda i: (len(page["lines"][i]["text"]), page["lines"][i]["id"])
        j, k = max(hits, key=longest), max(others, key=longest)
        raw = notes[page["id"]]
        suffix = raw[1:] if raw.startswith("。") else raw
        if len(page["lines"][j]["text"]) <= len(page["lines"][k]["text"]) or (
                len(page["lines"][k]["text"]) + len(suffix) <= len(page["lines"][j]["text"])):
            raise ValueError(f"Could not reverse relative length in {page['id']}")
        for arm, row in zip(ARMS, (j, k), strict=True):
            variants[arm]["pages"][index]["lines"][row]["text"] += suffix
        changes[page["id"]] = {"moved_note": suffix, "witness": page["lines"][j]["id"],
                               "background": page["lines"][k]["id"]}
    if not changes:
        raise ValueError(f"No opened, matched candidate page in {world['id']}")
    return variants, changes, witnesses


def design():
    worlds = load(BLIND)["worlds"]
    bundle = load(REFERENCE)
    if digest(worlds) != bundle["blind_material_sha"] or len(worlds) != 4:
        raise ValueError("Need the four sealed worlds and their independent references")
    refs = {entry["id"]: entry["events"] for entry in bundle["worlds"]}
    notes = load(NOTES)
    cases, blind, opportunities = {}, {}, {}
    for world in worlds:
        key, targets = world["id"], target_fields(refs[world["id"]])
        variants, changes, witnesses = body_pair(world, targets, notes)
        env = Navigation(world | {"budget": BUDGET})
        envs = {arm: Navigation(variant | {"budget": BUDGET}) for arm, variant in variants.items()}
        initial = available_facts(targets, env.lines(env.roots))
        for arm, variant in variants.items():
            if envs[arm].observation(env.roots) != env.observation(env.roots):
                raise ValueError("The starting observation changed")
            if sum(len(line["text"]) for page in variant["pages"] for line in page["lines"]) != (
                    sum(len(line["text"]) for page in world["pages"] for line in page["lines"])
                    + sum(len(change["moved_note"]) for change in changes.values())):
                raise ValueError("The available document length was not kept equal")
        path_choices = []
        for path in env.search():
            if len(path) != len(env.roots) + BUDGET - 1 or not set(path) & changes.keys():
                continue
            choices = env.options(path)
            gains = {choice["to"]: len(available_facts(targets, env.lines((*path, choice["to"]))) - initial)
                     for choice in choices}
            if len(set(gains.values())) > 1:
                path_choices.append((path, gains))
        # The choice history is a developer-side diagnostic, never shown as optimal.
        selected = min(path_choices, key=lambda item: digest([key, item[0]]), default=(None, None))
        full = next(path for path in Navigation(world).search() if len(path) == len(world["pages"]))
        cases[key] = {"events": refs[key], "variants": variants, "full_path": full, "choice": selected}
        audit = {}
        for arm, trial in {"original": world, **variants}.items():
            rows = {page["id"]: [(len(line["text"]), line["id"] in witnesses) for line in page["lines"]]
                    for page in trial["pages"] if page["id"] in changes}
            audit[arm] = same_kind_auc(rows)
        opportunities[key] = {"pages": sorted(changes), "format_by_arm": audit, "eligible_choice_paths": len(path_choices)}
        for page in world["pages"]:
            if page["id"] not in changes:
                continue
            code = digest(["reading-qa", page["id"]])[:14]
            order = sorted(ARMS, key=lambda arm: digest([code, arm]))
            by_arm = {arm: next(p["lines"] for p in variants[arm]["pages"] if p["id"] == page["id"]) for arm in order}
            blind[code] = {"target": world["target"], "page_author": page["author"],
                           "base": page["lines"], "versions": list(by_arm.values())}
    return cases, blind, opportunities


def prepare(review=True):
    cases, blind, opportunities = design()
    if not review:
        save(QA, {"pages": blind, "sha": digest(blind)})
        print(f"Prepared {len(blind)} pages for independent semantic verification.")
        return
    checked = load(REVIEW)
    if checked["sha"] != digest(blind) or set(checked["pages"]) != blind.keys() or any(
            entry.get("preserved") is not True or not entry.get("reason") for entry in checked["pages"].values()):
        raise ValueError("Independent semantic verification is incomplete or rejects the exact intervention")
    latest = load(RESULTS / "withdrawal-review.json")
    ready = ((latest["reader"], latest["effort"]) == (MODEL, EFFORT) and latest["registered"] == latest["verified"]
             and not latest["quota_signal"] and latest["incremental_usd"] == 0)
    calls = 2 * (len(cases) + sum(case["choice"][0] is not None for case in cases.values()))
    save(PREFLIGHT, {"resource_ready": ready, "semantic_review_sha": digest(checked), "worlds": opportunities,
                     "expected": calls, "formal_unlocked": False, "project_complete": False})
    controller_receipt("BATCH_COMPLETE" if ready else "RESOURCE_BLOCKED", [PREFLIGHT], detail={"expected": calls})


def run(replay=False):
    study = StudyReader(TRACK)
    cases, blind, _ = design()
    preflight = load(PREFLIGHT)
    if not preflight["resource_ready"] or preflight["semantic_review_sha"] != digest(load(REVIEW)):
        raise ValueError("Reader or independent review has not been verified")
    if not replay:
        study.seal(cases, [Path(__file__), NOTES, CORPUS, REFERENCE, PROTOCOL, REVIEW, PREFLIGHT,
                           ROOT / "scripts/v10_variable_routes.py", ROOT / "scripts/v10_episode_extension.py",
                           ROOT / "src/v10_episodes.py", ROOT / "src/v10_navigation.py"])
    details, receipts = {}, []
    for key, case in cases.items():
        reference, path = case["events"], case["full_path"]
        arms = sorted(ARMS, key=lambda arm: sha256(f"reading-length/{key}/{arm}".encode()).digest())
        variants, choice = case["variants"], case["choice"]
        world = details.setdefault(key, {"reading": {}, "navigation": {}})

        def one(arm, supplied, evaluator, truth):
            if replay:
                item = inputs(LOCAL / TRACK / key / arm)
                if item is None:
                    return None, None
                receipt, original, answer = item
                if original != supplied or receipt["reference_sha"] != digest(truth) or receipt["metrics"] != evaluator(answer):
                    raise ValueError(f"Archived request or score changed in {key}/{arm}")
            else:
                receipt, answer = study.run_packet(key, arm, supplied, truth, evaluator)
            if receipt:
                receipts.append(receipt)
            return receipt, answer

        for arm in arms:
            env = Navigation(variants[arm])
            seen = env.observation(path)
            packet = view(seen, None, DRAFT)
            receipt, _ = one(arm + "_read", packet, lambda answer: score(answer, reference, seen["pages"]), reference)
            if receipt:
                world["reading"][arm] = summarize_world({DRAFT: receipt["metrics"]}, reference, seen["pages"])[DRAFT]
            prefix, attainable = choice
            if prefix is not None:
                observed = Navigation(variants[arm] | {"budget": BUDGET}).observation(prefix)
                action_receipt, answer = one(arm + "_visit", navigation.packet(observed, "generic"), lambda _: {}, {})
                if action_receipt:
                    step, why = navigation.choose_action("generic", answer, observed)
                    world["navigation"][arm] = {"next": step, "selection": why["source"],
                                                "acquired_at_budget": attainable[step], "available_by_next": attainable,
                                                "history": list(prefix)}
    paired = {}
    for task, metrics in {
        "reading": {"supported_target": lambda row: row["supported_target_fields"]["tp"],
                    "unsupported_target": lambda row: row["unsupported_target_claims"],
                    "strict_f1": lambda row: row["strict_events"]["f1"] or 0,
                    "event_discovery": lambda row: row["event_detection"]["tp"]},
        "navigation": {"attained_evidence": lambda row: row["acquired_at_budget"]},
    }.items():
        completed = [world[task] for world in details.values() if set(world[task]) == set(ARMS)]
        paired[task] = {}
        for name, metric in metrics.items():
            diffs = [metric(row[ARMS[0]]) - metric(row[ARMS[1]]) for row in completed]
            paired[task][name] = {"difference_by_world": diffs, "paired": _paired(diffs)}
    result = {"worlds": details, "paired": paired, "resource": cost_by_arm(receipts),
              "altered_pages": len(blind), "formal_unlocked": False, "project_complete": False}
    expected = preflight["expected"]
    if replay:
        frozen = load(RESULTS / f"{TRACK}.json")
        if len(receipts) != expected or any(frozen[k] != v for k, v in result.items()):
            raise ValueError("Study is incomplete or its sealed summaries changed")
        save(REPLAY, {"verified_packets": len(receipts), "new_reader_calls": 0, "project_complete": False})
        controller_receipt("BATCH_COMPLETE", [REPLAY])
        print(f"Replayed {len(receipts)} paired format receipts.")
    else:
        study.finish(expected, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare-blind", action="store_true")
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.prepare_blind or args.preflight:
        prepare(review=args.preflight)
    else:
        run(replay=args.replay)
