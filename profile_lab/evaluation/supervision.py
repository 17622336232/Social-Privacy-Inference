"""Audit the completed 48 Terra branches without re-running a reader or training."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random

from profile_lab.evaluation.development import VERDICTS, observed_witness
from profile_lab.methods.engine import direct
from profile_lab.methods.planning import target_interactions
from profile_lab.navigation import OBSERVED, PublicGraph, Session, digest
from profile_lab.output import FIELDS, report
from profile_lab.reader import EFFORT, LEGACY_MODEL, MODEL, ReaderBlocked, SubscriptionReader
from profile_lab.research import audited_review, frozen_json, walk
from src.study_io import load, save


def recorded(private, ledger):
    result = []
    for entry in ledger["cost"]["receipts"]:
        path = private / "requests" / entry["request_sha"]
        receipt = json.loads((path / "receipt.json").read_text())
        request = json.loads((path / "input.json").read_text())
        answer = json.loads((path / "answer.json").read_text())
        if (receipt["model"], receipt["effort"], receipt["response_sha"]) != (LEGACY_MODEL, EFFORT, digest(answer)):
            raise ValueError("Stored historical supervision receipt failed audit")
        if receipt["request_sha"] != entry["request_sha"] or receipt["response_sha"] != entry["response_sha"]:
            raise ValueError("Historical cost ledger does not identify the stored supervision receipt")
        result.append((entry["role"], request["packet"], answer))
    return result


def run(private):
    private = Path(private)
    truth = json.loads((private / "profile_benchmark_v1/truth.json").read_text())
    people_truth = {p["target_id"]: p for p in truth["users"]}
    frozen = private / "value_pilot_v2"
    rows, all_cells = [], Counter()
    for index in range(1, 9):
        group = json.loads((frozen / f"group_{index:02d}.json").read_text())
        plans = json.loads((frozen / f"plan_{index:02d}.json").read_text())
        graph = PublicGraph(json.loads((private / "review_packets" / f"benchmark_train{index:02d}_blind.json").read_text()))
        if graph.hash != plans["dataset"]:
            raise ValueError("Historical branch data failed integrity check")
        target = plans["target"]
        receipts = recorded(private, group)
        for_review = next((packet, answer) for role, packet, answer in receipts if role == "independent_public_support_v1")
        labels = audited_review(for_review[1], {r["id"]: r for r in for_review[0]["public_observations"]}, people_truth)
        # Joint event processing does not change the normalized attribute panel.
        reads = {tuple(p["id"] for p in packet["opened_pages"]): answer.get("people", {})
                 for role, packet, answer in receipts if role == "open_joint_v1"}
        for branch in group["rows"]:
            view_budget = next(p["view_budget"] for p in plans["plan"] if p["prefix"] == branch["prefix"])
            start = walk(graph, target, view_budget, branch["prefix"])
            end = walk(graph, target, view_budget, branch["prefix"] + branch["branch"])
            seen_start, seen_end = start.seen_records(), end.seen_records()
            before = reads[tuple(p["id"] for p in start.pages)]
            after = reads[tuple(p["id"] for p in end.pages)]
            counts = Counter()
            signed = []
            for person, delta, mask in zip(branch["people"], branch["changes"], branch["mask"]):
                baseline = report(before.get(person, {}), seen_start, person)["attributes"]
                finish = report(after.get(person, {}), seen_end, person)["attributes"]
                for i, (field, first, last) in enumerate(zip(FIELDS, baseline, finish)):
                    flags = (mask[i], mask[i + len(FIELDS)])
                    values = (delta[i], delta[i + len(FIELDS)])
                    counts["adjudicated_signed_components"] += sum(flags)
                    counts["masked_signed_components"] += 2 - sum(flags)
                    novel = False
                    cert = labels.get((person, field))
                    if cert:
                        assert cert["witness"]
                        witnesses = set(cert["witness"])
                        novel = witnesses <= seen_end.keys() and not witnesses <= seen_start.keys()
                        counts["new_certified_complete_field_opportunities"] += int(novel)
                    a = first["status"] in ("supported", "corrected")
                    b = last["status"] in ("supported", "corrected")
                    counts["start_supported_outputs"] += int(a)
                    counts["end_supported_outputs"] += int(b)
                    if all(flags) and not any(values):
                        name = "zeros_abstain_both" if not a and not b else "zeros_with_existing_assertion"
                        counts[name] += 1
                    if not all(flags):
                        counts["field_unadjudicated"] += 1
                    if novel and not b:
                        counts["new_certified_field_but_end_abstains"] += 1
                    for label, valid, value in zip(("C", "E"), flags, values):
                        if valid and value:
                            counts["positive_signed_components" if value > 0 else "negative_signed_components"] += 1
                            signed.append({"person": person, "field": field, "term": label, "difference": value,
                                           "before": first, "after": last,
                                           "new_certified_complete_field_evidence": novel})
            rows.append({"group": index, "target": target, "prefix": branch["prefix"], "actions": branch["branch"],
                         "counts": dict(counts), "signed": signed})
            all_cells.update(counts)
    if len(rows) != 48:
        raise ValueError("The archived diagnostic does not contain all 48 branches")
    output = {"scope": "sealed Terra engineering branches, not independent current model evidence",
              "branches": len(rows), "summary": dict(all_cells), "new_model_calls": 0, "rows": rows,
              "decision": "Retain weights outside the registry. Collect independently supported positive and negative "
                          "opportunities, then use paired start/end readings under the new protocol."}
    destination = private / "current_study" / "bq_supervision_audit.json"
    save(destination, output)
    return {"path": str(destination), **{k: v for k, v in output.items() if k != "rows"}}


def positive_controls(private, root, cli):
    """Measure all independently certified, newly available attribute witnesses on fixed routes."""
    folder = private / "profile_signal_dev_v3"
    graph = PublicGraph(load(folder / "public.json"))
    groups = {row["group_id"]: row for row in load(folder / "independent_reference.json")["groups"]}
    original = load(root / "interest_reading_registration.json")
    budget = original["budget"]

    def replay(target, route):
        s = Session(graph, target, budget, protocol=OBSERVED)
        for action in route[1:]:
            s.read(action)
        return s

    plans = []
    for plan in original["plans"]:
        route = plan["fixed_evidence_route"]
        start, end = replay(plan["target"], route[:2]), replay(plan["target"], route)
        fields = []
        for ref in groups[plan["group"]]["claims"]:
            name = "location" if ref.get("field") == "residence" else ref.get("field")
            if (ref["kind"] == "attribute" and name in FIELDS and ref["status"] == "supported"
                    and not observed_witness(ref, start) and observed_witness(ref, end)):
                fields.append({"field": name, "reference": ref})
        if fields:
            plans.append({"group": plan["group"], "target": plan["target"], "route": route, "fields": fields})
    registration = {"group_selection": "All independently supported canonical fields with complete witnesses newly "
                     "visible on established public-only fixed routes since the two-page prefix.",
                    "scope": "Coverage-conditioned diagnostic only. No unbiased path value or training estimate.",
                    "graph_sha": graph.hash, "model": MODEL, "effort": EFFORT, "calls_per_route_cap": 2, "plans": plans}
    frozen_json(root / "bq_positive_registration.json", registration)

    def read(plan):
        target, route = plan["target"], plan["route"]
        dest = root / "bq_positive_receipts" / f"{plan['group']}.json"
        if dest.exists():
            return load(dest)
        reader = SubscriptionReader(private / "requests", cli, max_calls=2)
        if reader.availability()["state"] != "catalog_verified":
            raise ReaderBlocked("The registered Sol Medium reader is unavailable for C/E positive controls")
        start, end = replay(target, route[:2]), replay(target, route)
        reports = {name: direct(s, reader) for name, s in (("start", start), ("end", end))}
        result = {**plan, "reports": reports, "cost": reader.cost()}
        save(dest, result)
        return result

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(read, plans))
    cases = []
    for result in results:
        for step, route in (("start", result["route"][:2]), ("end", result["route"])):
            session = replay(result["target"], route)
            records = list(session.seen_records().values())
            assertions = [claim for claim in result["reports"][step]["attributes"]
                          if claim["status"] in ("supported", "corrected")]
            cases.append(({"target": session.target, "observed_records": records,
                           "visible_profiles": [p["user"] for p in session.pages if "user" in p],
                           "assertions": assertions}, {"group": result["group"], "step": step}))
    random.Random(20261133).shuffle(cases)
    packet = {f"S{i:02d}": row for i, (row, _) in enumerate(cases, 1)}
    index = {f"S{i:02d}": row for i, (_, row) in enumerate(cases, 1)}
    path = root / "bq_positive_blind_packet.json"
    frozen_json(path, {"cases": packet})
    frozen_json(root / "bq_positive_blind_map.json", {"sha": digest(packet), "cases": index})
    if not any(row["assertions"] for row in packet.values()):
        frozen_json(root / "bq_positive_blind_scores.json", {"cases": dict.fromkeys(packet, [])})
    return {"path": str(path), "groups": len(results), "new_calls": sum(row["cost"]["actual_calls"] for row in results),
            "assertions": sum(len(row["assertions"]) for row in packet.values())}


def positive_control_scores(root):
    packet = load(root / "bq_positive_blind_packet.json")["cases"]
    index = load(root / "bq_positive_blind_map.json")
    scores = load(root / "bq_positive_blind_scores.json")["cases"]
    reg = load(root / "bq_positive_registration.json")
    if scores.keys() != packet.keys() or digest(packet) != index["sha"]:
        raise ValueError("C/E positive control review does not match the frozen packet")
    verdicts, results = {}, []
    for case, judgments in scores.items():
        meta = index["cases"][case]
        assertions = packet[case]["assertions"]
        if [row["index"] for row in judgments] != list(range(len(assertions))):
            raise ValueError("C/E positive control judgments are incomplete")
        for item, row in zip(assertions, judgments):
            if row["status"] not in VERDICTS or not row.get("reason"):
                raise ValueError("Invalid C/E positive control judgment")
            verdicts[(meta["group"], meta["step"], item["field"])] = {"value": item["value"], **row}
    values = {"supported": [1, 0], "wrong": [0, 1], "unsupported": [0, 1], "overstated": [0, 1]}
    for plan in reg["plans"]:
        supported = {row["field"] for row in plan["fields"]}
        for field in FIELDS:
            a, b = (verdicts.get((plan["group"], arm, field)) for arm in ("start", "end"))
            first = [0, 0] if a is None else values.get(a["status"])
            last = [0, 0] if b is None else values.get(b["status"])
            delta = [m - n for m, n in zip(last, first)] if first is not None and last is not None else None
            results.append({"group": plan["group"], "field": field, "qualified_coverage_gain": field in supported,
                            "start": a, "end": b, "delta_ce": delta})
    summary = Counter("masked" if x["delta_ce"] is None else "nonzero" if any(x["delta_ce"]) else
                       "unchanged_assertion" if x["start"] or x["end"] else "double_abstention" for x in results)
    path = root / "bq_positive_controls.json"
    save(path, {"scope": reg["scope"], "rows": results, "summary": dict(summary), "weights_keep_isolated": True})
    return {"path": str(path), "summary": dict(summary)}


def sampling_feasibility(private, root):
    """Exactly enumerate all four-action paths under two label-free sampling rules."""
    folder = private / "profile_signal_dev_v3"
    graph = PublicGraph(load(folder / "public.json"))
    groups = load(folder / "independent_reference.json")["groups"]
    reg = load(root / "interest_reading_registration.json")
    output = []

    def visit(session, references, mass, contact_mass, totals):
        choices = session.choices()
        if not choices:
            totals["paths"] += 1
            totals["uniform_mass"] += mass
            totals["contact_mixture_mass"] += contact_mass
            for i, row in enumerate(references):
                if observed_witness(row, session):
                    totals[f"uniform_{i}"] += mass
                    totals[f"contact_{i}"] += contact_mass
            return
        by_kind = Counter(c["kind"] for c in choices)
        people = {row["author_id"] for row in target_interactions(session)}
        contacts = {x["id"] for x in choices if x.get("author_id") in people}
        for choice in choices:
            base_prob = 1 / (len(by_kind) * by_kind[choice["kind"]])
            bias_prob = (0.5 * base_prob + 0.5 * (choice["id"] in contacts) / len(contacts)) if contacts else base_prob
            session.read(choice["id"])
            visit(session, references, mass * base_prob, contact_mass * bias_prob, totals)
            session.pages.pop()

    for group in groups:
        refs = [r for r in group["claims"] if r["kind"] == "attribute" and r["status"] == "supported"
                and r["field"] in (*FIELDS, "residence")]
        start = Session(graph, group["target_id"], reg["budget"], protocol=OBSERVED)
        totals = Counter()
        visit(start, refs, 1.0, 1.0, totals)
        if any(abs(totals[key] - 1) > 1e-8 for key in ("uniform_mass", "contact_mixture_mass")):
            raise ValueError("Enumerated path probability must sum to 1 for both designs")
        output.append({"group": group["group_id"], "legal_paths": totals["paths"],
                       "reference_visibility": [{"field": r["field"], "uniform": totals[f"uniform_{i}"],
                                                 "contact_mixture": totals[f"contact_{i}"]}
                                                for i, r in enumerate(refs)]})
    destination = root / "bq_sampling_feasibility.json"
    result = {"scope": "Observation-only sampling probabilities followed by independent reference scoring. "
              "All paths retained, no new reader or training.", "budget": reg["budget"], "groups": output,
              "paths": sum(r["legal_paths"] for r in output),
              "expected_known_bundle_coverage": {key: sum(x[key] for g in output for x in g["reference_visibility"])
                                                  for key in ("uniform", "contact_mixture")}}
    save(destination, result)
    return {"path": str(destination), "paths": result["paths"],
            "expected_known_bundle_coverage": result["expected_known_bundle_coverage"]}
