"""Paired intervention at publicly observable prefixes with genuinely repeated interlocutors."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import permutations

from profile_lab.evaluation.development import observed_witness
from profile_lab.methods.engine import choose_observed
from profile_lab.methods.joint import joint_read
from profile_lab.methods.planning import target_interactions
from profile_lab.navigation import OBSERVED, PublicGraph, Session, digest
from profile_lab.reader import EFFORT, MODEL, ReaderBlocked, SubscriptionReader
from profile_lab.research import frozen_json
from src.study_io import load, save


BUDGET = 4
SEED = 20261130
PROMPT = "The interlocutor records are either in time order or grouped by already visible account."


def _source(private):
    folder = private / "profile_signal_dev_v3"
    return PublicGraph(load(folder / "public.json")), load(folder / "independent_reference.json")


def register(private, root):
    graph, references = _source(private)
    paired = load(root / "paired_registration.json")
    previous = load(root / "m1_feedback_trace.json")["counts"]
    plans, eligibility = [], []
    for group in sorted(references["groups"], key=lambda row: row["group_id"]):
        target, ident = group["target_id"], group["group_id"]
        start = Session(graph, target, BUDGET, protocol=OBSERVED)
        posts = [a["id"] for a in start.choices() if a["kind"] == "post"]
        options = []
        for actions in permutations(posts, 2):
            s = Session(graph, target, BUDGET, protocol=OBSERVED)
            for action in actions:
                s.read(action)
            repeated = {contact["author_id"] for contact in target_interactions(s) if contact["distinct_roots"] > 1}
            new_entries = [a["id"] for a in s.choices() if a.get("author_id") in repeated]
            if new_entries and len(s.choices()) > 1:
                options.append({"group": ident, "target": target, "prefix": [p["id"] for p in s.pages],
                                "eligible_repeated_contact_entries": sorted(new_entries)})
        reused = ident in paired["groups"]
        eligibility.append({"group": ident, "count": len(options), "used_in_prior_navigation": reused})
        if options and not reused and len(plans) < 2:
            plans.append(min(options, key=lambda x: digest([SEED, x["prefix"]])))
    info = {"scope": "Two earliest eligible new groups by fixed opaque ID; same legal menu, same visible text, "
                     "one pick per arm, same shared opening report. Only interaction presentation differs.",
            "trigger": {"prior_decisions": previous["decisions"], "prior_cross_root_options": previous["cross_root_available"]},
            "budget": BUDGET, "seed": SEED, "graph_sha": graph.hash, "model": MODEL, "effort": EFFORT,
            "prompt_sha": digest(PROMPT), "eligibility": eligibility, "plans": plans, "formal_confirmation": "locked"}
    dest = root / "cross_thread_registration.json"
    frozen_json(dest, info)
    return {"path": str(dest), "planned": len(plans), "eligible": sum(row["count"] > 0 for row in eligibility)}


def run(private, root, cli):
    graph, reference = _source(private)
    plan = load(root / "cross_thread_registration.json")
    if plan["graph_sha"] != graph.hash or plan["prompt_sha"] != digest(PROMPT):
        raise ValueError("Frozen cross-thread control materials changed")
    refs = {r["group_id"]: r for r in reference["groups"]}

    def one(row):
        dest = root / "cross_thread_receipts" / (row["group"] + ".json")
        if dest.exists():
            return load(dest)
        reader = SubscriptionReader(private / "requests", cli, max_calls=5)
        if reader.availability()["state"] != "catalog_verified":
            raise ReaderBlocked("The registered Sol Medium reader is unavailable for the feedback ablation")
        def session(actions):
            s = Session(graph, row["target"], BUDGET, protocol=OBSERVED)
            for action in actions[1:]:
                s.read(action)
            return s
        s = session(row["prefix"])
        accepted = [c for c in refs[row["group"]]["claims"] if c["status"] == "supported"
                    and c.get("field") not in ("name", "alias") and c["kind"] != "interest"]
        try:
            reports, gaps, stats = joint_read(s, reader, "rj")
            arms = {}
            for name, grouped in (("chronological", False), ("grouped", True)):
                action, verdict = choose_observed(s, {"selector": "a"}, reader, PROMPT, gaps,
                                                  reports[s.target], group_interactions=grouped)
                end = session([*row["prefix"], action])
                new = [c for c in accepted if not observed_witness(c, s) and observed_witness(c, end)]
                arms[name] = {"action": action, "planner": verdict, "new_independent_witnesses": new,
                              "repeat_source_entry": action in row["eligible_repeated_contact_entries"]}
        except ReaderBlocked as exc:
            failure = {**row, "state": "blocked", "reason": str(exc), "cost": reader.cost()}
            save(dest.with_suffix(".blocked.json"), failure)
            return failure
        result = {**row, "state": "complete", "arms": arms, "joint": stats, "cost": reader.cost()}
        save(dest, result)
        return result

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(one, plan["plans"]))
    data = {"states": dict(Counter(row["state"] for row in results)), "groups": results,
            "new_calls": sum(row["cost"]["actual_calls"] for row in results),
            "scope": "Source acquisition on the shared prefix; no claim about terminal factual recovery."}
    dest = root / "cross_thread_ablation.json"
    save(dest, data)
    return {"path": str(dest), **{key: val for key, val in data.items() if key != "groups"}}
