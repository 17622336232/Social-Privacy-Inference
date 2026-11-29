"""Measure the value of visible reply and time information on a fictional page fork."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_core_transfer_corpus import BLIND
from scripts.v10_episode_extension import view
from scripts.v10_navigation_pilot import choose
from scripts.v10_reading_length import target_fields
from scripts.v10_replay import inputs
from scripts.v10_study import EFFORT, LOCAL, MODEL, RESEARCH, RESULTS, StudyReader
from scripts.v10_variable_routes import grade, packet
from scripts.v10_withdrawal_study import DRAFT, summarize_world
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired, controller_receipt
from src.study_io import digest, load, save
from src.v10_episodes import reference_for_pages
from src.v10_navigation import Navigation, available_facts


TRACK = "interaction-channels"
ARMS = ("frequency", "single_root", "all_text", "replies", "times", "full", "linked", "frequency_rank")
CONTRASTS = (("single_root", "frequency"), ("all_text", "single_root"), ("replies", "all_text"),
             ("times", "all_text"), ("full", "all_text"), ("linked", "full"))
PROTOCOL = RESEARCH / "interaction_channels_registration.md"
REFERENCE_PARTS = tuple(RESEARCH / f"core_transfer_reference_{lang}.json" for lang in ("zh", "en"))
REFERENCE = RESEARCH / "core_transfer_independent_reference.json"
PREFLIGHT = RESULTS / "interaction_channels_preflight.json"
REPLAY = RESULTS / "interaction_channels_replay.json"
LIMIT = 4 * (7 * 2 + 8)


def linked_history(pages):
    lines = {line["id"]: line for page in pages for line in page["lines"]}
    timelines = defaultdict(list)
    for page in pages:
        for line in page["lines"]:
            if line.get("speaker") and line.get("date"):
                timelines[line["speaker"]].append((line["date"], page["id"], line["id"]))
    return {
        "explicit_replies": [{"reply": key, "parent": line["reply_to"]} for key, line in sorted(lines.items())
                             if line.get("reply_to") in lines],
        "same_author_across_pages": {
            author: [{"time": date, "page": page, "line": key} for date, page, key in sorted(rows)]
            for author, rows in sorted(timelines.items()) if len({page for _, page, _ in rows}) > 1
        },
    }


def action_packet(state, arm, roots):
    output = packet(state, "generic")
    reply = arm in {"replies", "full", "linked"}
    time = arm in {"times", "full", "linked"}
    active = {edge["author"] for edge in state["choices"]}
    counts = {author: {"target_posts_commented_on": 0, "target_post_comments": 0} for author in sorted(active)}
    for page in state["pages"]:
        if page["id"] in roots:
            occurrences = Counter(line["speaker"] for line in page["lines"] if line.get("speaker"))
            for author in counts:
                counts[author]["target_posts_commented_on"] += int(bool(occurrences[author]))
                counts[author]["target_post_comments"] += occurrences[author]
    keys = {"id", "speaker", "text"} | ({"reply_to"} if reply else set()) | ({"date"} if time else set())
    rows = []
    for page in state["pages"]:
        item = {k: v for k, v in page.items() if k != "lines"}
        omitted = arm == "frequency" or (arm == "single_root" and page["id"] in roots[1:])
        item["lines"] = [] if omitted else [
            {k: v for k, v in line.items() if k in keys}
            for line in sorted(page["lines"], key=lambda line: digest(["interaction-order", line["id"]]))
        ]
        rows.append(item)
    output["pages"] = rows
    output["visible_interaction_frequency"] = counts
    if arm == "linked":
        output["interaction_index"] = linked_history(rows)
        output["instructions"] += ("结合附带的可见行索引，比较同一人物在各帖提到的事项、前后跟进"
                                   "以及回复究竟接的是哪条语句。区分仅表示熟悉的往来、与待验证事项相关的往来。"
                                   "索引为空或不能区分时直接按原文和菜单判断。")
    return output


def common_prefix(env):
    # Pick from geometry and the presence of visible metadata only, before any scores or labels.
    prefixes = []
    for path in env.search():
        if len(path) - len(env.roots) != env.budget - 2 or len(env.options(path)) < 2:
            continue
        state = env.observation(path)
        linked = linked_history(state["pages"])
        if linked["explicit_replies"] and linked["same_author_across_pages"]:
            prefixes.append(path)
    if not prefixes:
        raise ValueError("No legal two-step prefix with visible interaction fields")
    return min(prefixes, key=lambda path: digest(["v10-interaction-channels", path]))


def cases_and_refs():
    cases, refs = {}, {}
    for part, language in zip(REFERENCE_PARTS, ("zh", "en"), strict=True):
        packet = load(BLIND / f"{language}.json")
        rows = load(part)["worlds"]
        labels = {row["id"]: row for row in rows}
        if len(labels) != len(rows) or labels.keys() != {world["id"] for world in packet["worlds"]}:
            raise ValueError(f"Independent references do not match {language} blind packet")
        for world in packet["worlds"]:
            env, label = Navigation(world), labels[world["id"]]
            all_lines = env.lines(env.public)
            facts = label["events"]
            if len(reference_for_pages(facts, all_lines)) != len(facts) or any(
                (set(event["member_lines"]) | {line for field in event["fields"].values()
                                              for support in field["supports"] for line in support}) - all_lines
                for event in facts
            ):
                raise ValueError(f"Out-of-packet citation: {world['id']}")
            names = {choice["author"] for choice in env.options(env.roots)}
            relations = label["relations"]
            if (len(relations) != len(names) or {r["name"] for r in relations} != names or any(
                    r["strength"] not in {"strong", "weak", "insufficient"}
                    or not set(r["root_cites"]) <= env.lines(env.roots) for r in relations)):
                raise ValueError(f"Invalid root relation reference: {world['id']}")
            cases[world["id"]] = {"world": world, "prefix": list(common_prefix(env))}
            refs[world["id"]] = label
    if len(cases) != 4:
        raise ValueError("This registration requires all four independently authored worlds")
    return cases, refs


def preflight():
    cases, refs = cases_and_refs()
    report = {}
    for key, case in cases.items():
        env, prefix = Navigation(case["world"]), tuple(case["prefix"])
        state = env.observation(prefix)
        arms = {a: action_packet(state, a, env.roots) for a in ARMS[:-1]}
        if any(p["choices"] != state["choices"] or p["remaining_visits"] != 2 for p in arms.values()):
            raise ValueError("Legal choices and budget must be matched")
        for name in ("replies", "times", "full", "linked"):
            stripped = [[{k: v for k, v in row.items() if k not in {"reply_to", "date"}} for row in page["lines"]]
                        for page in arms[name]["pages"]]
            if stripped != [page["lines"] for page in arms["all_text"]["pages"]]:
                raise ValueError("Structural ablation changed visible semantics or text order")
        events = target_fields(refs[key]["events"])
        gained = lambda path: len(available_facts(events, env.lines(path)) - available_facts(events, env.lines(prefix)))
        options = {}
        for option in state["choices"]:
            first = (*prefix, option["to"])
            options[option["to"]] = max([gained(first), *(gained((*first, edge["to"])) for edge in env.options(first))])
        report[key] = {"prefix": prefix, "optimistic_gains_by_first_legal_choice": options,
                       "first_action_can_change_opportunity": len(set(options.values())) > 1}
    previous = load(RESULTS / "reading-length.json")
    ready = ((previous["reader"], previous["effort"]) == (MODEL, EFFORT)
             and previous["registered"] == previous["verified"] and not previous["quota_signal"]
             and previous["incremental_usd"] == 0)
    save(REFERENCE, {"worlds": list(refs.values()), "registered_cases_sha": digest(cases)})
    save(PREFLIGHT, {"worlds": report, "max_submissions": LIMIT, "resource_ready": ready, "formal_unlocked": False})
    controller_receipt("BATCH_COMPLETE" if ready else "RESOURCE_BLOCKED", [REFERENCE, PREFLIGHT],
                       detail={"worlds": len(cases), "first_action_changes_opportunity": sum(
                           row["first_action_can_change_opportunity"] for row in report.values())})


def run(replay=False):
    cases, refs = cases_and_refs()
    locked = load(REFERENCE)
    if (locked["registered_cases_sha"] != digest(cases) or locked["worlds"] != list(refs.values())
            or not load(PREFLIGHT)["resource_ready"]):
        raise ValueError("The exact registered packets and references must pass preflight")
    study = StudyReader(TRACK)
    if not replay:
        study.seal(cases, [Path(__file__), PROTOCOL, REFERENCE, PREFLIGHT, *REFERENCE_PARTS,
                           ROOT / "scripts/v10_navigation_pilot.py", ROOT / "scripts/v10_episode_extension.py",
                           ROOT / "scripts/v10_variable_routes.py", ROOT / "src/v10_episodes.py",
                           ROOT / "src/v10_navigation.py"])
    rows, cache = {}, {}
    logical = 0
    for key, item in cases.items():
        env, prefix = Navigation(item["world"]), tuple(item["prefix"])
        reference = refs[key]["events"]
        targets = target_fields(reference)
        initial = available_facts(targets, env.lines(prefix))
        rows[key] = {}

        def read(kind, supplied, truth, evaluator):
            nonlocal logical
            logical += 1
            job = f"{kind}-{digest(supplied)[:20]}"
            if (key, job) not in cache:
                if replay:
                    obj = inputs(LOCAL / TRACK / key / job)
                    if obj is None:
                        return job, None, None
                    receipt, stored, answer = obj
                    if stored != supplied or receipt["reference_sha"] != digest(truth) or receipt["metrics"] != evaluator(answer):
                        raise ValueError(f"Archived input or score changed: {key}/{job}")
                    cache[key, job] = receipt, answer
                else:
                    cache[key, job] = study.run_packet(key, job, supplied, truth, evaluator)
            return job, *cache[key, job]

        for arm in sorted(ARMS, key=lambda a: digest([key, a])):
            path, visits = prefix, []
            while (state := env.observation(path))["choices"]:
                job, answer = None, None
                if arm != "frequency_rank":
                    job, receipt, answer = read("visit", action_packet(state, arm, env.roots), {}, lambda _: {})
                    if receipt is None:
                        break
                next_page, source, _ = choose("interaction" if arm == "frequency_rank" else "generic", answer, state)
                visits.append({"request": job, "next": next_page, "source": source})
                path = (*path, next_page)
            if state["choices"]:
                continue
            # Identical content sets get one common report input even when click order differs.
            terminal = state | {"pages": [env.public[k] for k in sorted(path)]}
            job, receipt, _ = read("report", view(terminal, None, DRAFT), reference,
                                   lambda answer: grade(answer, reference, terminal["pages"]))
            if receipt is None:
                continue
            metrics = receipt["metrics"]
            acquired = available_facts(targets, env.lines(path)) - initial
            recovered = {(row["reference"], field) for row in metrics["records"]
                         for field, outcome in row["field_outcomes"].items() if outcome == "supported"}
            quality = summarize_world({DRAFT: metrics}, reference, terminal["pages"])[DRAFT]
            rows[key][arm] = {"path": path, "decisions": visits, "report": job, "acquired": sorted(acquired),
                              "reported_new": sorted(acquired & recovered), "quality": quality}
    metrics = {"acquired": lambda r: len(r["acquired"]), "reported_new": lambda r: len(r["reported_new"]),
               "target_f1": lambda r: r["quality"]["supported_target_fields"]["f1"] or 0,
               "unsupported_target": lambda r: r["quality"]["unsupported_target_claims"]}
    paired = {f"{a}_minus_{b}": {name: _paired([fn(row[a]) - fn(row[b]) for row in rows.values()
                                               if a in row and b in row])
                               for name, fn in metrics.items()} for a, b in CONTRASTS}
    receipts = [receipt for receipt, _ in cache.values() if receipt]
    complete = sum(map(len, rows.values()))
    count = len(receipts)
    if count > LIMIT:
        raise ValueError("The fixed study limit was exceeded")
    analysis = {"worlds": rows, "paired": paired, "logical_requests": logical, "complete_cells": complete,
                "expected_cells": len(cases) * len(ARMS), "resource": cost_by_arm(receipts),
                "formal_unlocked": False, "project_complete": False}
    if replay:
        frozen = load(RESULTS / f"{TRACK}.json")
        if complete != analysis["expected_cells"] or count != frozen["verified"] or any(
                digest(frozen[k]) != digest(v) for k, v in analysis.items()):
            raise ValueError("Incomplete independent replay or changed score")
        save(REPLAY, {"verified_packets": count, "verified_cells": complete, "new_reader_calls": 0})
        controller_receipt("BATCH_COMPLETE", [REPLAY])
    else:
        study.finish(count if complete == analysis["expected_cells"] else len(study.receipts) + 1, analysis)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.preflight:
        preflight()
    else:
        run(replay=args.replay)
