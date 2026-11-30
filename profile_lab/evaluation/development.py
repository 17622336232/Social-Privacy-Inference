"""Audit independent development materials, prepare method-masked final assertion review."""

from collections import Counter, defaultdict
import json
from pathlib import Path
import random

from profile_lab.app.server import Lab
from profile_lab.methods.planning import target_interactions
from profile_lab.methods.residual_review import review_residual
from profile_lab.navigation import OBSERVED, PublicGraph, Session, digest
from profile_lab.output import FIELDS
from profile_lab.reader import EFFORT, MODEL, SubscriptionReader
from src.study_io import load, save


PANELS = ("attributes", "interests", "experiences")
VERDICTS = {"supported", "overstated", "unsupported", "wrong", "duplicate", "uncertain"}


def source_quote(graph, cite):
    source_id = cite["source_id"]
    record = graph.posts.get(source_id) or graph.comments.get(source_id) or graph.users.get(source_id)
    text = record[cite.get("field", "text")]
    return bool(text) and 0 <= cite["start"] < cite["end"] <= len(text) and text[cite["start"]:cite["end"]] == cite["text"]


def observed_witness(row, session):
    seen = session.seen_records()
    material = [c for c in row["quotes"] if c.get("field", "text") == "text"]
    return bool(material) and all(
        x["source_id"] in seen and seen[x["source_id"]]["text"][x["start"]:x["end"]] == x["text"] for x in material)


def data_quality(private, root, *, version="v3"):
    folder = private / f"profile_signal_dev_{version}"
    refs = load(folder / "independent_reference.json")
    graph = PublicGraph(load(folder / "public.json"))
    authored_audit_path = folder / "data_audit.json"
    authored_audit = load(authored_audit_path) if authored_audit_path.exists() else None
    if version == "v4":
        roster = load(folder / "targets.json")["groups"]
        expected = {(x["group_id"], x["target_id"]) for x in roster}
        actual = {(x["group_id"], x["target_id"]) for x in refs["groups"]}
        if len(roster) != 4 or expected != actual:
            raise ValueError("All four sealed fiction groups require independent public review")
    rows, counts, all_routes, all_claims = [], Counter(), 0, []
    for row in refs["groups"]:
        target, group = row["target_id"], row["group_id"]
        if graph.users[target]["group_id"] != group:
            raise ValueError("The public-only reference covers another group")
        path = row["mechanism"].get("candidate_path", [])
        session = Session(graph, target, max(1, len(path)), protocol=OBSERVED)
        legal = bool(path and path[0] == target)
        for ident in path[1:]:
            found = [a["id"] for a in session.choices() if a["id"].split(":", 1)[1] == ident]
            if len(found) != 1:
                legal = False
                break
            session.read(found[0])
        confirmed = 0
        for claim in row["claims"]:
            allowed = claim["kind"] in ("experience", "interest") or (
                claim["kind"] == "attribute" and claim["field"] in FIELDS)
            counts[(claim["kind"], claim["status"], "in_standard_panels" if allowed else "auxiliary")] += 1
            for cite in claim["quotes"]:
                if not source_quote(graph, cite):
                    raise ValueError("Source quote failed exact public-file verification")
                confirmed += 1
            all_claims.append(claim)
        all_routes += legal
        rows.append({"group": group, "legal_candidate_route": legal, "path": [p["id"] for p in session.pages],
                     "preview_count_at_endpoint": len(session.preview_records()),
                     "checked_exact_excerpts": confirmed, "naturalness": row["naturalness"]})
    texts = [r["text"] for r in [*graph.posts.values(), *graph.comments.values()]]
    statistics = {"accounts": len(graph.users), "posts": len(graph.posts), "comments": len(graph.comments),
                  "exact_duplicate_combined_bodies": len(texts) - len(set(texts))}
    result = {"data_sha": graph.hash, "groups": len(rows), "claims": len(all_claims),
              "exact_excerpts": sum(x["checked_exact_excerpts"] for x in rows),
              "legally_replayed_independent_routes": all_routes, "data": statistics,
              "counts": [{"panel": k, "status": s, "scope": a, "count": v} for (k, s, a), v in sorted(counts.items())],
              "rows": rows, "authored_audit_sha": digest(authored_audit) if authored_audit is not None else None,
              "scope": "Independent public-text development preflight; routes are existence checks, not model choices."}
    destination = root / f"{version}_independent_data_quality.json"
    save(destination, result)
    return {"path": str(destination), **{k: v for k, v in result.items() if k != "rows"}}


def residence_alias_sensitivity(private, root):
    """Audit a reference naming mismatch without changing the frozen paired score."""
    registration = load(root / "paired_registration.json")
    batch = load(root / "observable_navigation.json")
    reference = load(registration["independent_reference"])
    lab = Lab(registration["public_graph"], private, live=False)
    rows = []
    try:
        for item in batch["jobs"]:
            job = lab.get(item["id"])
            if job["status"] != "complete":
                continue
            source = next(g for g in reference["groups"] if g["target_id"] == job["target_id"])
            result = job["result"]
            session = Session(lab.graph, job["target_id"], job["budget"], protocol=OBSERVED)
            for page in result["opened_pages"][1:]:
                session.read(page)
            for claim in source["claims"]:
                if claim["kind"] != "attribute" or claim["field"] != "residence":
                    continue
                available = observed_witness(claim, session)
                prediction = next(a for a in result["attributes"] if a["field"] == "location")
                matched = prediction["status"] in ("supported", "corrected") and prediction["value"] == claim["value"]
                rows.append({"group": source["group_id"], "method": job["method_id"],
                             "reference_status": claim["status"], "reference_value": claim["value"],
                             "complete_bundle_visible": available, "strict_value_match": matched,
                             "location_prediction": prediction})
    finally:
        lab.pool.shutdown()
    path = root / "residence_alias_sensitivity.json"
    save(path, {"scope": "Post-hoc mechanical alias audit; original registered results unchanged.",
                "registration_sha": digest(registration), "rows": rows})
    return {"path": str(path), "rows": len(rows)}


def feedback_trace(private, root):
    """Measure which parts of the M1 feedback loop executed in the actual runs."""
    registration = load(root / "paired_registration.json")
    batch = load(root / "observable_navigation.json")
    lab = Lab(registration["public_graph"], private, live=False)
    rows = []
    totals = Counter()
    try:
        for item in batch["jobs"]:
            if item["method"] != "original_full_v2" or item["state"] != "complete":
                continue
            job = lab.get(item["id"])
            result = job["result"]
            session = Session(lab.graph, job["target_id"], job["budget"], protocol=OBSERVED)
            for index, (step, destination) in enumerate(zip(result["trace"], result["opened_pages"][1:])):
                before = [p["id"] for p in session.pages]
                if step["opened_before"] != before or step["action"] != destination:
                    raise ValueError("The completed M1 action cannot be replayed from its actual prefix")
                interactions = target_interactions(session)
                multiroot = sum(r["distinct_roots"] > 1 for r in interactions)
                seen = session.seen_records()
                planner = step["planner"]
                if any(key not in seen for key in planner["evidence_ids"]):
                    raise ValueError("Recorded planner grounding is not visible on replay")
                kind = destination.split(":", 1)[0]
                flags = {"decisions": 1, "cross_root_available": int(bool(multiroot)),
                         "other_profile_open": int(kind == "profile"),
                         "reply_thread_open": int(kind == "replies"),
                         "attribute_gap_named": int(any(x.startswith("attribute:") for x in planner["gap_ids"])),
                         "episode_gap_named": int(any(x.startswith("event:") for x in planner["gap_ids"])),
                         "solver_queries": len(step["joint"]["queries"])}
                totals.update(flags)
                rows.append({"job": job["id"], "decision": index + 1, "destination": destination, **flags,
                             "cross_root_people": multiroot, "planner": planner})
                session.read(destination)
            terminal = result["terminal_joint"]
            totals["terminal_solver_queries"] += len(terminal["queries"])
            totals["terminal_unresolved_queries"] += sum(not x["asserted"] for x in terminal["queries"])
    finally:
        lab.pool.shutdown()
    path = root / "m1_feedback_trace.json"
    save(path, {"counts": dict(totals), "rows": rows,
                "scope": "Actual executed choices, without a counterfactual effect of individual feedback channels."})
    return {"path": str(path), "counts": dict(totals)}


def residual_date_replay(private, root):
    """Check a common date-only repair against the exact four completed residual jobs."""
    registration = load(root / "paired_registration.json")
    batch = load(root / "verified_residual.json")
    lab = Lab(registration["public_graph"], private, live=False)
    rows = []
    try:
        for item in batch["jobs"]:
            if item["state"] != "complete":
                continue
            job = lab.get(item["id"])
            old = job["result"]
            parent_id = old["baseline_snapshot_id"]
            parent = load(private / "snapshots" / f"{parent_id}.json")
            if digest(parent) != parent_id or parent["dataset"] != lab.graph.hash:
                raise ValueError("Residual parent snapshot integrity failed")
            session = Session(lab.graph, job["target_id"], job["budget"], protocol=OBSERVED)
            for page in old["opened_pages"][1:len(parent["base_pages"])]:
                session.read(page)
            before = session.seen_records()
            for page in old["opened_pages"][len(parent["base_pages"]):]:
                session.read(page)
            reader = SubscriptionReader(private / "requests", max_calls=0)
            args = (parent["report"], old["native_report"], before, parent_id)
            context = {"target": session.target, "seen": session.seen_records(),
                       "reader": reader, "opened_pages": session.pages}
            prior, checks = review_residual(*args, **context)
            if checks != old["changes"] or any(prior[p] != old[p] for p in PANELS):
                raise ValueError("The prior residual must reproduce before comparing the refined version")
            refined, proposals = review_residual(*args, **context, refine_event_dates=True)
            rows.append({"job": job["id"], "method": job["method_id"], "parent": parent_id,
                         "changed_panels": [p for p in PANELS if prior[p] != refined[p]],
                         "dates_refined": [p for p in proposals if p.get("applied_difference")
                                           and p["decision"] == "accepted"],
                         "report": refined, "proposals": proposals, "cost": reader.cost()})
    finally:
        lab.pool.shutdown()
    result = {"scope": "Paired positive/negative regression on stored inputs and exact original semantic receipts.",
              "jobs": len(rows), "dates_refined": sum(len(row["dates_refined"]) for row in rows),
              "actual_calls": sum(row["cost"]["actual_calls"] for row in rows), "rows": rows}
    path = root / "residual_date_replay.json"
    save(path, result)
    return {"path": str(path), **{key: val for key, val in result.items() if key != "rows"}}


def audit_reader_ledger(private, root):
    """Verify exact current Sol receipts across all completed native development comparisons."""
    stages = {}
    for name in ("observable_navigation", "verified_residual"):
        registered = load(root / f"{name}.json")["actual_resources_by_job"]
        stages[name] = [r for value in registered.values() for r in value["receipts"]]
    diagnosis = load(root / "fixed_route_diagnosis.json")
    stages["fixed_route"] = [r for run in diagnosis["groups"] for r in run.get("receipts", ())]
    for stage, folder in (("interest_reading", "interest_reading_receipts"),
                          ("cross_thread_ablation", "cross_thread_receipts"),
                          ("bq_positive_control", "bq_positive_receipts"), ("v4_transfer", "v4_transfer_receipts"),
                          ("explicit_attribute_control", "explicit_attribute_receipts")):
        entries = [load(path) for path in sorted((root / folder).glob("*.json")) if not path.name.endswith(".blocked.json")]
        stages[stage] = [r for value in entries for r in value["cost"]["receipts"]]
    stages["interest_followup"] = [r for path in sorted((root / "interest_followup_receipts").glob("*.json"))
                                   for r in load(path)["receipts"]]
    checked = {}
    summary = {}
    for name, rows in stages.items():
        counts = Counter()
        for record in rows:
            key = record["request_sha"]
            if key not in checked:
                folder = private / "requests" / key
                receipt = load(folder / "receipt.json")
                request = load(folder / "input.json")
                answer = load(folder / "answer.json")
                if (
                    receipt["model"] != MODEL or receipt["effort"] != EFFORT or
                    digest({"model": MODEL, "effort": EFFORT, "prompt": request["prompt"]}) != key or
                    receipt["request_sha"] != key or receipt["response_sha"] != digest(answer)
                ):
                    raise ValueError("An audited development receipt lacks the registered model or checksums")
                checked[key] = receipt["response_sha"]
            if checked[key] != record["response_sha"]:
                raise ValueError("A stage ledger points to a different sealed answer")
            counts["cached" if record["cached"] else "new"] += 1
        summary[name] = {"new": counts["new"], "cached": counts["cached"], "logical": len(rows)}
    out = {"stages": summary, "model": MODEL, "effort": EFFORT, "unique_receipts_verified": len(checked),
           "recorded_new_calls": sum(stage["new"] for stage in summary.values()),
           "scope": "Current development trial receipts. Availability probe and sealed historical Terra replays separate."}
    dest = root / "current_model_receipt_audit.json"
    save(dest, out)
    return {"path": str(dest), **out}


def prepare_assertions(private, root, stages=("observable_navigation", "verified_residual"),
                       stem="observation_only_assertion"):
    registration = load(root / "paired_registration.json")
    lab = Lab(registration["public_graph"], private, live=False)
    cases, mapping = [], {}
    references = {x["target_id"]: x for x in load(registration["independent_reference"])["groups"][:2]}
    for stage in stages:
        source = load(root / f"{stage}.json")
        for item in source["jobs"]:
            job = lab.get(item["id"])
            if job["status"] != "complete":
                continue
            result = job["result"]
            session = Session(lab.graph, job["target_id"], job["budget"], protocol=OBSERVED)
            for page in result["opened_pages"][1:]:
                session.read(page)
            seen = session.seen_records()
            assertions = []
            def add(panel, value, origin, key):
                selected = {k: v for k, v in value.items() if k not in ("id", "reason", "status")}
                assertions.append(({"panel": panel, "claim": selected}, {"origin": origin, "key": key, "panel": panel}))
            for panel in PANELS:
                for claim in result[panel]:
                    if claim["status"] in ("supported", "corrected"):
                        add(panel, claim, "final", claim["id"])
            for proposal in result.get("changes", ()):
                if proposal.get("candidate"):
                    add(proposal["kind"], proposal["candidate"], "proposal", proposal["id"])
            frozen = result.get("baseline_snapshot_id")
            if frozen:
                parent = load(private / "snapshots" / f"{frozen}.json")
                # Keep the parent as a distinct blinded case with the parent visibility only.
                parent_session = Session(lab.graph, job["target_id"], job["budget"], protocol=OBSERVED)
                for page in parent["base_pages"][1:]:
                    parent_session.read(page)
                # Parent results are available as a separate audit trail even if no final claim changed.
                frozen_assertions = []
                for panel in PANELS:
                    for claim in parent["report"][panel]:
                        if claim["status"] in ("supported", "corrected"):
                            selected = {k: v for k, v in claim.items() if k not in ("id", "reason", "status")}
                            frozen_assertions.append(({"panel": panel, "claim": selected},
                                                      {"origin": "parent", "key": claim["id"], "panel": panel}))
                cases.append((job, parent_session, frozen_assertions))
            cases.append((job, session, assertions))
    lab.pool.shutdown()
    if not cases:
        raise ValueError("No completed result exists for independent review")
    random.Random(20261130).shuffle(cases)
    output = {}
    for i, (job, session, assertions) in enumerate(cases, 1):
        key = f"R{i:02d}"
        reference = references[job["target_id"]]
        output[key] = {"target": job["target_id"],
                       "visible_profiles": [p["user"] for p in session.pages if "user" in p],
                       "observed_records": list(session.seen_records().values()),
                       "assertions": [data for data, _ in assertions]}
        mapping[key] = {"job": job["id"], "method": job["method_id"], "group": reference["group_id"],
                        "panel_variant": "parent" if len(session.pages) < job["budget"] else "final_and_proposals",
                        "entries": [meta for _, meta in assertions]}
    blinded = root / f"{stem}_packet.json"
    save(blinded, {"scope": "method-masked assertions; judge only from actually observed records",
                   "cases": output})
    save(root / f"{stem}_map.json", {"blinded_sha": digest(output), "mapping": mapping})
    return {"path": str(blinded), "cases": len(cases), "assertions": sum(len(x["assertions"]) for x in output.values())}


def read_scores(private, root, stem="observation_only_assertion"):
    packet = load(root / f"{stem}_packet.json")["cases"]
    mapping = load(root / f"{stem}_map.json")
    if digest(packet) != mapping["blinded_sha"]:
        raise ValueError("Blind review packet integrity failed")
    judged = load(root / f"{stem}_scores.json")["cases"]
    if judged.keys() != packet.keys():
        raise ValueError("Blind review must cover every case")
    registration = load(root / "paired_registration.json")
    lab = Lab(registration["public_graph"], private, live=False)
    totals = defaultdict(Counter)
    rows = []
    jobs = {}
    for case, values in judged.items():
        record = mapping["mapping"][case]
        opts = packet[case]
        if len(values) != len(opts["assertions"]):
            raise ValueError("Missing blind assertion judgments")
        job = jobs.setdefault(record["job"], lab.get(record["job"]))
        if not job:
            raise ValueError("Missing original case job")
        proposals = {r["id"]: r for r in job["result"].get("changes", ())}
        for i, verdict in enumerate(values):
            if verdict.get("index") != i or verdict.get("status") not in VERDICTS:
                raise ValueError("A blind assertion judgment has invalid alignment or status")
            meta = record["entries"][i]
            decision = proposals.get(meta["key"], {}).get("decision") if meta["origin"] == "proposal" else None
            row = {**verdict, **meta, "case": case, "group": record["group"],
                   "method": record["method"], "decision": decision}
            name = ":".join([record["method"], meta["origin"], meta["panel"]])
            totals[name][verdict["status"]] += 1
            if decision:
                totals[name][f"{decision}:{verdict['status']}"] += 1
            rows.append(row)
    lab.pool.shutdown()
    result = {"scope": "same two preselected independent development groups, not formal confirmation",
              "scope_limits": "Support is adjudication of final claims from their observed data; multiple assertions can "
                              "support one reference fact. Proposal rows and final rows have separate denominators.",
              "counts": dict(totals), "rows": rows, "assertions": len(rows)}
    path = root / f"{stem}_analysis.json"
    save(path, result)
    return {"path": str(path), "assertions": len(rows), "counts": dict(totals)}
