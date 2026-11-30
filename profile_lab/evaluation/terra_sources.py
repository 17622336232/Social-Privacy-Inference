"""Measure fixed-panel source filtering inside isolated synthetic worlds."""

from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from pathlib import Path
import random

from profile_lab.evaluation.terra_events import reader, run_batch
from profile_lab.methods.engine import direct, interactions
from profile_lab.navigation import OBSERVED, PublicGraph, Session, digest
from profile_lab.research import frozen_json
from src.study_io import load


SCREEN = """This is a fixed synthetic source-screening benchmark. The reader already knows the
prefix. Examine each candidate page's material, including replies, and rank ALL eligible candidates
by expected addition of a public, supportable fact about the target: a basic attribute, an interest,
or an experience. Separate confirmation of a fact from general plausibility. Do not treat generic
chatter, ambiguous identity, plans as attendance, or repetition of a known fact as a new fact.
Distinguish the evidence value of the page from the apparent familiarity of the page author and
target in the prefix. Comment count, popularity, name similarity and an implicit relationship alone
may be misleading. Return {ranked:[{page_id,value,prior_interaction,reason,evidence:[{source_id,quote}]}]}.
Use value distinct, ambiguous, or no_gain. Use prior_interaction recurring, limited, or unknown,
based on observed interaction only. Give a concise reason and cite literal excerpts as applicable.
Return each of the listed page IDs exactly once, highest evidence value first."""


def replay(graph, plan, pages=()):
    prefix = plan["observation_prefix"]
    start = f"profile:{plan['target']}"
    session = Session(graph, plan["target"], max(plan["budget"], len(prefix) + len(pages) + 1), protocol=OBSERVED)
    for page in (prefix[1:] if prefix and prefix[0] == start else prefix):
        session.read(page)
    for page in pages:
        session.read(page)
    return session


def panel_data(root):
    relative = {"source_transfer": "transfer_panels", "source_format_control": "format_panels",
                "source_format_control_v2": "format_panels_v2"}.get(root.name)
    return root.parent / relative if relative else root / "panels"


def make_cases(root):
    cases = []
    for folder in sorted(panel_data(root).glob("world_*")):
        plan = load(folder / "plan.json")
        graph = PublicGraph(load(folder / "public.json"))
        if plan["protocol"] != OBSERVED:
            raise ValueError("Source screening requires the common observed-menu protocol")
        session = replay(graph, plan)
        candidates = sorted(plan["candidate_post_ids"], key=lambda x: digest([folder.name, x]))
        if len(candidates) < 2 or len(set(candidates)) != len(candidates) or any(
                not key.startswith("post:") or key not in session.available() for key in candidates):
            raise ValueError("The fixed candidates must be distinct posts reachable from the same visible prefix")
        k = session.remaining
        if not 0 < k < len(candidates):
            raise ValueError("The common post selection budget must be smaller than the panel")
        packet = {"target": plan["target"], "prefix": session.pages,
                  "candidates": [replay(graph, plan, [key]).pages[-1] for key in candidates]}
        engagement = interactions(session)
        frequency = {}
        for key in candidates:
            author = graph.posts[key.partition(":")[2]]["author_id"]
            records = engagement.get(author, [])
            frequency[key] = [len({row["post_id"] for row in records}), len(records)]
        cases.append({"id": folder.name, "packet": packet, "graph_sha": graph.hash, "frequency": frequency,
                      "plan": plan, "candidates": candidates, "k": k})
    if len(cases) < 4:
        raise ValueError("Generate the independent worlds before freezing the screening study")
    return cases


def register(root):
    cases = make_cases(root)
    frozen_json(root / "source_study_plan.json", {"cases": cases, "screen_prompt_sha": digest(SCREEN),
                "scope": "fixed synthetic development panels, all selectors have a common cutoff",
                "threshold": "whole-world splits; no formal promotion; use all outputs including invalid",
                "formal_confirmation": "locked"})
    frozen_json(root / "source_blind_reference_packet.json", {"cases": {
        case["id"]: case["packet"] for case in cases}})
    return cases


def normalized_selection(answer, candidates):
    rows = answer.get("ranked")
    known = set(candidates)
    if not isinstance(rows, list) or len(rows) != len(known):
        return None
    order = []
    for row in rows:
        key = row.get("page_id") if isinstance(row, dict) else None
        if not isinstance(key, str) or key not in known:
            return None
        known.remove(key)
        order.append(key)
    return order


def screen(private, root, workers):
    cases = register(root)

    def measure(case):
        frequency = case["frequency"]
        heuristic = sorted(case["candidates"], key=lambda key: (-frequency[key][0], -frequency[key][1],
                                                               case["candidates"].index(key)))
        output = {"frequency": {"order": heuristic, "cost": {"calls": 0, "actual_calls": 0}}}
        for effort in ("low", "max"):
            active = reader(private, effort)
            result = active.ask("fixed_source_screening_v1", SCREEN, case["packet"])
            output[effort] = {"order": normalized_selection(result, case["candidates"]),
                              "answer": result, "cost": active.cost()}
        return {"arms": output}

    return run_batch(root, "source_screening", cases, measure, workers)


def history_ablation(private, root, workers):
    """Mask timing and nesting metadata only, retaining page and comment text."""
    cases = register(root)
    plans = []
    for case in cases:
        packet = deepcopy(case["packet"])
        for page in packet["prefix"]:
            for row in page["records"]:
                if "post_id" in row:
                    for key in ("created_at", "reply_to", "parent_id"):
                        row.pop(key, None)
        plans.append({"id": case["id"], "packet": packet, "candidates": case["candidates"]})
    frozen_json(root / "history_ablation_plan.json", {"plans": plans, "screen_prompt_sha": digest(SCREEN),
                "removed": "per-comment timestamps and reply metadata in visible prefix only",
                "formal_confirmation": "locked"})

    def measure(case):
        active = reader(private, "low")
        raw = active.ask("fixed_source_screening_masked_history_v1", SCREEN, case["packet"])
        return {"order": normalized_selection(raw, case["candidates"]), "answer": raw, "cost": active.cost()}

    return run_batch(root, "history_ablation", plans, measure, workers)


def downstream(private, root, workers):
    cases = register(root)
    for case in cases:
        case["ranking"] = load(root / "source_screening" / f"{case['id']}.json")["arms"]
    frozen_json(root / "source_downstream_plan.json", {"inputs": digest(cases),
                "scope": "same Terra Max reporter, shared prefix and source count across screened arms",
                "ceilings": ["prefix_only", "all_sources"], "formal_confirmation": "locked"})

    def measure(case):
        plan = case["plan"]
        graph = PublicGraph(load(panel_data(root) / case["id"] / "public.json"))
        if graph.hash != case["graph_sha"]:
            raise ValueError("Frozen source graph changed")
        stages = {"prefix_only": [], "all_sources": case["candidates"], **{
            arm: row["order"][:case["k"]] if row["order"] else None for arm, row in case["ranking"].items()}}
        output = {}
        unique = {}
        for arm, pages in stages.items():
            if pages is None:
                output[arm] = {"state": "INVALID_SELECTION"}
                continue
            key = tuple(pages)
            if key not in unique:
                session = replay(graph, plan, pages)
                active = reader(private)
                outcome = direct(session, active)
                assertions = [{"panel": name, "claim": row} for name in ("attributes", "interests", "experiences")
                              for row in outcome[name] if row["status"] in ("supported", "corrected")]
                unique[key] = {"report": outcome, "assertions": assertions, "pages": pages,
                               "seen_records": list(session.seen_records().values()),
                               "visible_profiles": [page["user"] for page in session.pages if "user" in page],
                               "cost": active.cost()}
            output[arm] = unique[key]
        return {"arms": output, "new_calls": sum(item["cost"]["actual_calls"] for item in unique.values())}

    return run_batch(root, "source_downstream", cases, measure, workers)


def blind_downstream(root):
    rows = []
    for case in register(root):
        outcome = load(root / "source_downstream" / f"{case['id']}.json")
        unique = {}
        for arm, result in outcome["arms"].items():
            if "assertions" not in result:
                continue
            packet = {"target": case["plan"]["target"], **{key: result[key]
                      for key in ("assertions", "seen_records", "visible_profiles")}}
            key = digest(packet)
            if key not in unique:
                unique[key] = {"case": case["id"], "arms": [], "packet": packet}
            unique[key]["arms"].append(arm)
        rows.extend(unique.values())
    random.Random(20261201).shuffle(rows)
    packet = {f"R{i:02d}": row["packet"] for i, row in enumerate(rows, 1)}
    frozen_json(root / "source_downstream_blind_packet.json", {"cases": packet})
    frozen_json(root / "source_downstream_blind_map.json", {"packet_sha": digest(packet), "cases": {
        f"R{i:02d}": {k: row[k] for k in ("case", "arms")} for i, row in enumerate(rows, 1)}})
    return len(rows), Counter(len(row["packet"]["assertions"]) for row in rows)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("register", "screen", "history-ablation", "downstream", "blind"))
    parser.add_argument("--private", type=Path, default=Path("artifacts/local/profile_lab"))
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=2)
    track = parser.add_mutually_exclusive_group()
    track.add_argument("--transfer", action="store_true", help="New developer worlds, never formal confirmation")
    track.add_argument("--format-control", action="store_true", help="Development worlds with varied source layouts")
    track.add_argument("--format-redesign", action="store_true", help="Separate version after an unresolved format cue")
    args = parser.parse_args()
    root = args.private / "terra_screen_v1"
    if args.transfer:
        root = root / "source_transfer"
    if args.format_control:
        root = root / "source_format_control"
    if args.format_redesign:
        root = root / "source_format_control_v2"
    if args.stage == "register":
        print(f"{len(register(root))} fixed source panels registered")
        return 0
    if args.stage == "blind":
        print(blind_downstream(root))
        return 0
    run = {"screen": screen, "history-ablation": history_ablation, "downstream": downstream}[args.stage]
    outcome = run(args.private, root, args.workers)
    for row in outcome:
        print(row["id"], row.get("state", "saved"), row.get("message", ""))
    return any(row.get("state") == "RESOURCE_BLOCKED" for row in outcome)


if __name__ == "__main__":
    raise SystemExit(main())
