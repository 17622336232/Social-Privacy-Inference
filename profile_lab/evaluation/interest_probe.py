"""Equal-call interest-reading intervention and no-label route sampling."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random

from profile_lab.evaluation.development import VERDICTS, observed_witness, source_quote
from profile_lab.methods.engine import direct
from profile_lab.navigation import OBSERVED, PublicGraph, Session, digest
from profile_lab.output import FIELDS
from profile_lab.reader import EFFORT, MODEL, ReaderBlocked, SubscriptionReader
from profile_lab.research import frozen_json
from src.study_io import load, save


BUDGET = 5
SEED = 20261130
BASE = "Look for all supportable interests as well as the eight attributes and episodes. Keep the full report concise."
SWEEP = (
    BASE + " Before forming the final unified report, separately scan the observations for directly expressed "
    "preferences or established repeated target activities. Check explicit target binding and exact "
    "quote spans. Passing an object, one attendance, or a one-time chore is not on its own a hobby. "
    "Then fill the same report schema. Do not emit the private scan."
)


def _walk(graph, target, route):
    session = Session(graph, target, BUDGET, protocol=OBSERVED)
    for action in route[1:]:
        session.read(action)
    return session


def _sample(graph, target, group):
    s = _walk(graph, target, ())
    rng = random.Random(digest([SEED, group]))
    steps = []
    while s.choices():
        menu = defaultdict(list)
        for action in s.choices():
            menu[action["kind"]].append(action["id"])
        kind = rng.choice(sorted(menu))
        choices = sorted(menu[kind])
        chosen = rng.choice(choices)
        steps.append({"action": chosen, "kind": kind,
                      "probability": 1 / (len(menu) * len(choices)), "remaining": s.remaining})
        s.read(chosen)
    return [p["id"] for p in s.pages], steps


def _audited_path(graph, target, route):
    s = _walk(graph, target, ())
    for ident in route[1:]:
        available = [a["id"] for a in s.choices() if a["id"].split(":", 1)[1] == ident]
        if len(available) != 1:
            raise ValueError("The blind fixed-evidence path is invalid under the shared protocol")
        s.read(available[0])
    return [p["id"] for p in s.pages]


def _witness_overlap(left, right):
    return bool({c["source_id"] for c in left["quotes"]} & {c["source_id"] for c in right["quotes"]})


def _references(primary, second, graph):
    items = {}
    other = {g["group_id"]: g for g in second["groups"]}
    for first in primary["groups"]:
        group, target = first["group_id"], first["target_id"]
        independent = other[group]
        if target != independent["target_id"]:
            raise ValueError("Interest reviewers did not answer about the same target")
        a = [c for c in first["claims"] if c["kind"] == "interest"]
        b = independent["claims"]
        for item in a + b:
            if any(not source_quote(graph, c) for c in item["quotes"]):
                raise ValueError("A documented interest witness is not a literal source span")
        joined = []
        for row in a:
            match = [item for item in b if _witness_overlap(row, item)]
            agreed = row["status"] == "supported" and any(item["status"] == "supported" for item in match)
            joined.append({"reference": row, "second_review": match, "consensus_supported": agreed})
        items[group] = joined
    return items


def register(private, root):
    folder = private / "profile_signal_dev_v3"
    graph = PublicGraph(load(folder / "public.json"))
    primary = load(folder / "independent_reference.json")
    plans = []
    for group in primary["groups"]:
        key, target = group["group_id"], group["target_id"]
        route, steps = _sample(graph, target, key)
        fixed = _audited_path(graph, target, group["mechanism"]["candidate_path"])
        plans.append({"group": key, "target": target, "random_route": route,
                      "random_steps": steps, "fixed_evidence_route": fixed})
    meta = {"scope": "all six authored v3 development worlds; exact same opened material within each pair",
            "random_allocation": "deterministic seed; uniform on legal page types and then within type; no fact labels",
            "fixed_diagnostic_if_no_consensus_support_on_random_paths": True,
            "model": MODEL, "effort": EFFORT, "graph_sha": graph.hash, "seed": SEED,
            "budget": BUDGET, "plans": plans, "prompt_sha": [digest(BASE), digest(SWEEP)],
            "bq": "No weight training in this probe. Audit frozen-reader transitions on the random paths only.",
            "max_new_calls_per_group": 3, "formal_confirmation": "locked"}
    dest = root / "interest_reading_registration.json"
    frozen_json(dest, meta)
    return {"path": str(dest), "groups": len(plans), "random_branches": sum(len(x["random_steps"]) for x in plans)}


def run(private, root, cli):
    folder = private / "profile_signal_dev_v3"
    graph = PublicGraph(load(folder / "public.json"))
    primary = load(folder / "independent_reference.json")
    second = load(folder / "independent_interests_b.json")
    plans = load(root / "interest_reading_registration.json")
    references = _references(primary, second, graph)
    if plans["graph_sha"] != graph.hash or plans["prompt_sha"] != [digest(BASE), digest(SWEEP)]:
        raise ValueError("The frozen interest reading protocol has changed")
    state = SubscriptionReader(private / "requests", cli)
    if state.availability()["state"] != "catalog_verified" or not state.status():
        raise ReaderBlocked("Registered Sol Medium is unavailable")
    by_route = {}
    for route_key in ("random_route", "fixed_evidence_route"):
        totals = Counter()
        for plan in plans["plans"]:
            session = _walk(graph, plan["target"], plan[route_key])
            for item in references[plan["group"]]:
                if item["consensus_supported"]:
                    totals["consensus_visible"] += int(observed_witness(item["reference"], session))
        by_route[route_key] = dict(totals)
    route_key = "random_route" if by_route["random_route"].get("consensus_visible", 0) else "fixed_evidence_route"
    decision_path = root / "interest_reading_material_decision.json"
    decision = {"reference_sha": digest(references), "chosen": route_key, "opportunities": by_route,
                "rule": "use random routes when at least one consensus interest is visible; otherwise assess "
                        "all six fixed paths as a non-navigation comparison"}
    frozen_json(decision_path, decision)
    if not by_route[route_key].get("consensus_visible", 0):
        return {"state": "no_consensus_interest_evidence_in_frozen_inputs", **decision, "model_calls": 0}
    run_folder = root / "interest_reading_receipts"

    def one(plan):
        destination = run_folder / (plan["group"] + ".json")
        if destination.exists():
            return load(destination)
        s = _walk(graph, plan["target"], plan[route_key])
        reader = SubscriptionReader(private / "requests", cli, max_calls=plans["max_new_calls_per_group"])
        try:
            first = None
            if route_key == "random_route":
                prefix = _walk(graph, plan["target"], plan[route_key][:2])
                first = direct(prefix, reader, BASE, role="interest_diagnostic_direct_v1")
            arms = {"direct": direct(s, reader, BASE, role="interest_diagnostic_direct_v1"),
                    "sweep": direct(s, reader, SWEEP, role="interest_diagnostic_sweep_v1")}
        except ReaderBlocked as exc:
            result = {"group": plan["group"], "target": plan["target"], "status": "blocked",
                      "reason": str(exc), "pages": plan[route_key], "cost": reader.cost()}
            save(destination.with_suffix(".blocked.json"), result)
            return result
        facts = references[plan["group"]]
        report = {"group": plan["group"], "target": plan["target"], "status": "complete",
                  "pages": plan[route_key], "observation": list(s.seen_records().values()),
                  "profiles": [p["user"] for p in s.pages if "user" in p],
                  "prefix_report": first, "arms": arms, "cost": reader.cost(),
                  "reference_checks": [{"value": x["reference"].get("value"),
                      "consensus_supported": x["consensus_supported"],
                      "complete_witness_observed": observed_witness(x["reference"], s)} for x in facts]}
        save(destination, report)
        return report

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(one, plans["plans"]))
    summary = {"route_mode": route_key, "states": dict(Counter(item["status"] for item in results)),
               "model_calls": sum(item["cost"]["actual_calls"] for item in results), **decision,
               "reports": [{"group": r["group"], "target": r["target"], "status": r["status"],
                            "pages": r["pages"], "cost": r["cost"],
                            "interest_asserted": {name: sum(x["status"] in ("supported", "corrected")
                                for x in report["interests"]) for name, report in r.get("arms", {}).items()}}
                           for r in results]}
    path = root / "interest_reading_diagnostic.json"
    save(path, summary)
    return {"path": str(path), **{k: v for k, v in summary.items() if k != "reports"}}


def prepare_review(private, root, *, followup=False):
    """Blind both report arms and the start/end reports used for supervision."""
    plans = load(root / "interest_reading_registration.json")
    mode = load(root / "interest_reading_material_decision.json")["chosen"]
    stem = "interest"
    folder = root / "interest_reading_receipts"
    if followup:
        plans = load(root / "interest_followup_registration.json")
        stem, folder = "interest_followup", root / "interest_followup_receipts"
    graph = PublicGraph(load(private / "profile_signal_dev_v3" / "public.json"))
    cases = []
    for plan in plans["plans"]:
        entry = load(folder / f"{plan['group']}.json")
        readings = [(arm, entry["pages"], report) for arm, report in entry["arms"].items()]
        if entry["prefix_report"] is not None:
            readings.append(("prefix", plan[mode][:2], entry["prefix_report"]))
        for arm, pages, report in readings:
            session = _walk(graph, entry["target"], pages)
            claims = [{"panel": panel, "claim": {k: v for k, v in item.items() if k not in ("id", "status")}}
                      for panel in ("attributes", "interests") for item in report[panel]
                      if item["status"] in ("supported", "corrected")]
            cases.append((
                {"target": entry["target"], "assertions": claims,
                 "visible_profiles": [p["user"] for p in session.pages if "user" in p],
                 "observed_records": list(session.seen_records().values())},
                {"group": plan["group"], "arm": arm},
            ))
    random.Random(SEED + 1).shuffle(cases)
    packet = {f"I{i:02d}": case for i, (case, _) in enumerate(cases, 1)}
    mapping = {f"I{i:02d}": meta for i, (_, meta) in enumerate(cases, 1)}
    path = root / f"{stem}_blind_packet.json"
    frozen_json(path, {"cases": packet})
    frozen_json(root / f"{stem}_blind_map.json", {"sha": digest(packet), "cases": mapping})
    return {"path": str(path), "cases": len(packet),
            "assertions": sum(len(case["assertions"]) for case in packet.values())}


def score_review(private, root, *, followup=False):
    """Record independent semantic precision and actually adjudicated C/E transitions."""
    stem = "interest_followup" if followup else "interest"
    packet = load(root / f"{stem}_blind_packet.json")["cases"]
    index = load(root / f"{stem}_blind_map.json")
    reviewed = load(root / f"{stem}_blind_scores.json")["cases"]
    if digest(packet) != index["sha"] or reviewed.keys() != packet.keys():
        raise ValueError("Blind interest review does not cover the frozen packet")
    groups, interest = defaultdict(dict), defaultdict(Counter)
    for key, case in packet.items():
        verdicts = reviewed[key]
        if [row["index"] for row in verdicts] != list(range(len(case["assertions"]))):
            raise ValueError("Each assertion needs exactly one ordered verdict")
        group, arm = index["cases"][key]["group"], index["cases"][key]["arm"]
        fields, interests = {}, []
        for item, judge in zip(case["assertions"], verdicts):
            status = judge["status"]
            if status not in VERDICTS or not judge.get("reason"):
                raise ValueError("Invalid independent verdict")
            if item["panel"] == "attributes":
                fields[item["claim"]["field"]] = status
            else:
                interest[arm][status] += 1
                interests.append({"value": item["claim"]["value"], "status": status,
                                  "sources": [row["source_id"] for row in item["claim"]["evidence"]]})
        groups[group][arm] = {"fields": fields, "interests": interests}
    values = {"supported": (1, 0), "wrong": (0, 1), "unsupported": (0, 1), "overstated": (0, 1)}
    counts, transitions = Counter(), []
    for group, arms in sorted(groups.items()):
        if "prefix" not in arms:
            continue
        for field in FIELDS:
            start = arms["prefix"]["fields"].get(field)
            finish = arms["direct"]["fields"].get(field)
            a = (0, 0) if start is None else values.get(start)
            b = (0, 0) if finish is None else values.get(finish)
            delta = [b[0] - a[0], b[1] - a[1]] if a is not None and b is not None else None
            if delta is None:
                counts["masked"] += 1
            elif not any(delta):
                counts["double_abstention" if start is None and finish is None else "assertion_no_change"] += 1
            else:
                counts["informative_nonzero"] += 1
            transitions.append({"group": group, "field": field, "start": start, "end": finish, "delta_ce": delta})
    result = {"interest_verdicts": {k: dict(v) for k, v in interest.items()}, "bq": dict(counts),
              "scope": "Only random-route direct start/end comparisons; semantic judgments use actually seen material.",
              "groups": groups, "attribute_transitions": transitions}
    if not followup:
        result["reference_opportunities"] = field_opportunities(private, root)
    path = root / f"{stem}_blind_analysis.json"
    save(path, result)
    return {key: val for key, val in {"path": str(path), **result}.items()
            if key not in ("groups", "attribute_transitions")}


def field_opportunities(private, root):
    folder = private / "profile_signal_dev_v3"
    graph = PublicGraph(load(folder / "public.json"))
    groups = {row["group_id"]: row for row in load(folder / "independent_reference.json")["groups"]}
    plans = load(root / "interest_reading_registration.json")["plans"]
    fields = []
    for plan in plans:
        group = groups[plan["group"]]
        s = _walk(graph, plan["target"], plan["random_route"][:2])
        t = _walk(graph, plan["target"], plan["random_route"])
        u = _walk(graph, plan["target"], plan["fixed_evidence_route"])
        for row in group["claims"]:
            name = "location" if row.get("field") == "residence" else row.get("field")
            if row["kind"] != "attribute" or name not in FIELDS or row["status"] != "supported":
                continue
            if any(not source_quote(graph, item) for item in row["quotes"]):
                raise ValueError("Field opportunity lacks a valid independent source quote")
            fields.append({"group": plan["group"], "field": name,
                           "random_prefix": observed_witness(row, s), "random_end": observed_witness(row, t),
                           "fixed_evidence_end": observed_witness(row, u)})
    return {"known_supported_fields": len(fields), "rows": fields,
            "limit": "Independent reference is scoped. Missing opportunities outside it remain unknown."}


def run_followup(private, root, cli):
    """Make the consensus interest unavailable on the random route visible in both arms."""
    folder = private / "profile_signal_dev_v3"
    graph = PublicGraph(load(folder / "public.json"))
    original = load(root / "interest_reading_registration.json")
    references = _references(load(folder / "independent_reference.json"),
                             load(folder / "independent_interests_b.json"), graph)
    plans = []
    for plan in original["plans"]:
        s = _walk(graph, plan["target"], plan["random_route"])
        t = _walk(graph, plan["target"], plan["fixed_evidence_route"])
        eligible = [item["reference"] for item in references[plan["group"]] if item["consensus_supported"]
                    and not observed_witness(item["reference"], s) and observed_witness(item["reference"], t)]
        if eligible:
            plans.append({"group": plan["group"], "target": plan["target"],
                          "route": plan["fixed_evidence_route"], "eligible_references": eligible})
    meta = {"plans": plans, "graph_sha": graph.hash, "model": MODEL, "effort": EFFORT,
            "prompt_sha": [digest(BASE), digest(SWEEP)], "actual_call_cap": 2 * len(plans),
            "scope": "All dual-reviewed interests absent from the original random route and visible on the "
                     "original independently proposed route; frozen without screening on model output."}
    frozen_json(root / "interest_followup_registration.json", meta)
    if not plans:
        frozen_json(root / "interest_followup_blind_scores.json", {"cases": {}})
    reader = SubscriptionReader(private / "requests", cli, max_calls=meta["actual_call_cap"])
    if plans and reader.availability()["state"] != "catalog_verified":
        raise ReaderBlocked("The registered Sol Medium reader is unavailable for fixed-interest follow-up")
    results = []
    for item in plans:
        dest = root / "interest_followup_receipts" / (item["group"] + ".json")
        if dest.exists():
            results.append(load(dest))
            continue
        s = _walk(graph, item["target"], item["route"])
        count = len(reader.usage)
        arms = {"direct": direct(s, reader, BASE, role="interest_diagnostic_direct_v1"),
                "sweep": direct(s, reader, SWEEP, role="interest_diagnostic_sweep_v1")}
        entry = {**item, "pages": item["route"], "arms": arms, "prefix_report": None,
                 "observations_sha": digest(s.pages), "receipts": reader.usage[count:]}
        save(dest, entry)
        results.append(entry)
    review = prepare_review(private, root, followup=True)
    return {"groups": len(results), "new_calls": sum(not x["cached"] for item in results for x in item["receipts"]),
            **review}
