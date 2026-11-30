"""Current Profile Lab research entry point. Historical experiment CLIs remain isolated."""

from collections import Counter
import csv
import fcntl
from functools import partial
import json
from pathlib import Path
import time

from profile_lab.app.server import Lab
from profile_lab.evaluation import cross_thread_probe, development, fixed_route, fresh_transfer, funnel, interest_probe, supervision
from profile_lab.navigation import OBSERVED, PublicGraph, Session, digest
from profile_lab.output import FIELDS
from profile_lab.reader import EFFORT, MODEL, ReaderBlocked, SubscriptionReader, utc_now
from profile_lab.registry import Registry
from src.study_io import load, save


SCHEMA = "profile-lab-current-v1"
STAGES = ("six_group_funnel", "historical_interest_packet", "historical_interest_sensitivity",
          "bq_supervision", "independent_data_quality", "development_preflight",
          "observable_navigation", "residence_alias_sensitivity", "m1_feedback_trace", "verified_residual",
          "prepare_independent_review", "independent_scoring", "residual_date_replay",
          "fixed_route", "prepare_fixed_route_review", "independent_fixed_route_scoring",
          "interest_registration", "interest_reading", "prepare_interest_review",
          "independent_interest_scoring", "cross_thread_registration", "cross_thread_ablation",
          "interest_followup", "independent_interest_followup", "bq_positive_control",
          "independent_bq_control_scoring", "bq_sampling_feasibility", "v4_data_qualification",
          "v4_transfer", "v4_joint_policy_replay", "independent_v4_transfer", "explicit_attribute_control",
          "independent_joint_policy_scoring", "reader_receipt_audit")
REQUIRES = {"historical_interest_packet": ("six_group_funnel",),
            "historical_interest_sensitivity": ("historical_interest_packet",),
            "observable_navigation": ("development_preflight",),
            "residence_alias_sensitivity": ("observable_navigation",),
            "m1_feedback_trace": ("observable_navigation",),
            "cross_thread_registration": ("m1_feedback_trace", "independent_data_quality"),
            "cross_thread_ablation": ("cross_thread_registration",),
            "verified_residual": ("development_preflight", "observable_navigation"),
            "prepare_independent_review": ("observable_navigation", "verified_residual"),
            "independent_scoring": ("prepare_independent_review",),
            "residual_date_replay": ("verified_residual",),
            "fixed_route": ("observable_navigation", "verified_residual"),
            "prepare_fixed_route_review": ("fixed_route",),
            "independent_fixed_route_scoring": ("prepare_fixed_route_review",),
            "interest_registration": ("independent_data_quality",),
            "interest_reading": ("interest_registration",),
            "prepare_interest_review": ("interest_reading",),
            "independent_interest_scoring": ("prepare_interest_review",),
            "interest_followup": ("independent_interest_scoring",),
            "independent_interest_followup": ("interest_followup",),
            "bq_positive_control": ("independent_interest_scoring",),
            "independent_bq_control_scoring": ("bq_positive_control",),
            "bq_sampling_feasibility": ("independent_interest_scoring",),
            "v4_data_qualification": ("bq_sampling_feasibility",),
            "v4_transfer": ("v4_data_qualification", "independent_bq_control_scoring"),
            "v4_joint_policy_replay": ("v4_transfer",),
            "independent_joint_policy_scoring": ("v4_joint_policy_replay",),
            "independent_v4_transfer": ("v4_transfer",),
            "explicit_attribute_control": ("independent_v4_transfer",),
            "reader_receipt_audit": ("v4_transfer", "interest_followup", "cross_thread_ablation",
                                     "fixed_route", "bq_positive_control", "explicit_attribute_control")}
METHODS = {"observable_navigation": ("gpt_baseline_v2", "original_full_v2"),
           "verified_residual": ("gpt_continue_verified_v2", "residual_semantic_v3")}
PAGE_BUDGET = 4
MAXIMUM_NEW_CALLS_PER_JOB = 10


def initial():
    return {
        "schema": SCHEMA, "status": "DIAGNOSIS_READY", "started_at": utc_now(),
        "reader": {"model": MODEL, "effort": EFFORT, "incremental_fees_limit": 0},
        "source_checkpoints": {"public": "6fba5ea"},
        "formal_confirmation": "locked", "project_complete": False,
        "milestones": {"platform": "APK preserved; current backend regression",
                       "data": "independent development material; confirmation locked",
                       "source_selection": "current protocol, comparative evidence pending",
                       "residual": "semantic development protocol",
                       "bq": "held outside registry pending informative supervision"},
        "stages": {}, "next_actions": list(STAGES), "excluded_history": "V5–V10 archived controls",
    }


def scoped_references(public, reference):
    graph = PublicGraph(load(public))
    result = []
    for row in load(reference)["groups"][:2]:
        target, group = row["target_id"], row["group_id"]
        if graph.users[target]["group_id"] != group:
            raise ValueError("Independent reference targets another group")
        sources = {**graph.users, **graph.posts, **graph.comments}
        claims = []
        for i, item in enumerate(row["claims"]):
            kind = item["kind"]
            if kind == "attribute" and item.get("field") not in FIELDS:
                continue
            for cite in item["quotes"]:
                text = sources[cite["source_id"]][cite.get("field", "text")]
                if text[cite["start"]:cite["end"]] != cite["text"]:
                    raise ValueError("A blind reference citation did not match its public text")
            claims.append(dict(item, id=f"{group}/{i+1}"))
        result.append({"target": target, "group": group, "claims": claims,
                       "mechanism": row["mechanism"], "naturalness": row["naturalness"]})
    if len(result) != 2:
        raise ValueError("The first paired diagnostic requires two blind-reviewed groups")
    return graph, result


def preflight(private, root):
    folder = private / "profile_signal_dev_v3"
    public, reference = folder / "public.json", folder / "independent_reference_partial.json"
    manifest = root / "paired_registration.json"
    if not (public.exists() and reference.exists()):
        raise FileNotFoundError("The first two public-only blind references or their public graph are pending")
    graph, groups = scoped_references(public, reference)
    paths = []
    for group in groups:
        # A blind author specifies raw source IDs. Resolve against the actual current protocol, not a global graph shortcut.
        s = Session(graph, group["target"], PAGE_BUDGET, protocol=OBSERVED)
        path = group["mechanism"].get("candidate_path", [group["target"]])
        for key in path[1:]:
            candidates = [link["id"] for link in s.choices() if link["id"].split(":", 1)[1] == key]
            if len(candidates) != 1:
                raise ValueError("An independently proposed route is not legally reproducible")
            s.read(candidates[0])
        paths.append({"group": group["group"], "pages": [p["id"] for p in s.pages],
                      "observed_reference_sources": sorted({source for claim in group["claims"]
                          for source in claim["witness_ids"] if source in s.seen_records()})})
    methods = Registry(private / "methods", True)
    registration = {
        "schema": SCHEMA, "development_only": True, "frozen_scope": "first two independently reviewed v3 groups",
        "reader": {"model": MODEL, "effort": EFFORT}, "protocol": OBSERVED, "dataset_sha": graph.hash,
        "independent_reference_sha": digest(groups), "groups": [g["group"] for g in groups],
        "public_graph": str(public), "independent_reference": str(reference),
        "budgets": {"pages": PAGE_BUDGET, "max_new_calls_per_job": MAXIMUM_NEW_CALLS_PER_JOB,
                    "job_concurrency": 2, "incremental_fees_limit": 0},
        "methods": {m: methods.version(methods.get(m)) for names in METHODS.values() for m in names},
        "common_measures": ["read reference witness", "matching field/event output", "independent review of final assertions"],
        "qualification": "Exploratory machine/solver/mechanical score only; semantic efficacy needs fresh blind review.",
        "independent_route_preflight": paths,
    }
    if manifest.exists() and load(manifest) != registration:
        raise ValueError("Current registration changed. Preserve it and use a new batch version.")
    if not manifest.exists():
        save(manifest, registration)
    return {"registration": str(manifest), "groups": len(groups), "data_sha": graph.hash, "paths": paths}


def operational_rows(lab, work, jobs, groups):
    graph = lab.graph
    for job in jobs:
        if job["status"] != "complete":
            continue
        result = job["result"]
        session = Session(graph, job["target_id"], job["budget"], protocol=OBSERVED)
        for page in result["opened_pages"][1:]:
            session.read(page)
        visible = session.seen_records()
        group = next(r for r in groups if r["target"] == job["target_id"])
        for claim in group["claims"]:
            kind = "event" if claim["kind"] == "experience" else claim["kind"]
            panel = {"attribute": "attributes", "interest": "interests", "event": "experiences"}.get(kind)
            if panel is None:
                continue
            witnesses = {key for key in claim["witness_ids"] if key not in graph.users}
            possible_quotes = [c for c in claim["quotes"] if c["source_id"] in witnesses]
            visible_bundle = all(c["source_id"] in visible and
                                 visible[c["source_id"]]["text"][c["start"]:c["end"]] == c["text"]
                                 for c in possible_quotes)
            options = [item for item in result[panel] if item["status"] in ("supported", "corrected")]
            if panel == "attributes":
                options = [x for x in options if x["field"] == claim["field"]]
            options = [{"id": item["id"], "value_or_title": item.get("value", item.get("title")),
                        "state": item.get("state"), "role": item.get("role"),
                        "occurrence_start": item.get("occurrence_start"), "participation": item.get("participation"),
                        "witness_overlap": sorted(witnesses & {c["source_id"] for c in item["evidence"]})}
                       for item in options]
            yield {"method": job["method_id"], "job": job["id"], "stage": work, "group": group["group"],
                   "fact": claim["id"], "kind": kind, "field": claim.get("field"),
                   "reference_status": claim["status"], "value_or_event": claim.get("value") or claim.get("title"),
                   "visible_bundle": visible_bundle, "matching_assertions_pending_semantic_review": options}


def run_paired(private, root, stage, cli):
    registration = load(root / "paired_registration.json")
    public, reference = (registration[key] for key in ("public_graph", "independent_reference"))
    graph, groups = scoped_references(public, reference)
    if (graph.hash, digest(groups)) != (registration["dataset_sha"], registration["independent_reference_sha"]):
        raise ValueError("Registered development inputs changed")
    reader = SubscriptionReader(private / "requests", cli)
    if reader.availability()["state"] != "catalog_verified" or not reader.status():
        raise ReaderBlocked("The separately registered Sol Medium subscription probe or login is unavailable")
    with_jobs = []
    lab = Lab(public, private, reader_cli=cli, workers=2, max_calls=MAXIMUM_NEW_CALLS_PER_JOB)
    try:
        for row in groups:
            for method in METHODS[stage]:
                value = lab.registry().get(method)
                if Registry.version(value) != registration["methods"][method]:
                    raise ValueError("A registered paired method changed")
                key = digest([SCHEMA, graph.hash, row["target"], stage, method, MODEL, OBSERVED])
                request = {"target_id": row["target"], "method_id": method,
                           "budget": PAGE_BUDGET, "idempotency_key": key}
                job = lab.submit(request)
                transient_reader = (
                    "subscription login is unavailable", "The registered reader did not return an accepted JSON receipt",
                    "This exact request may already have run")
                if job["status"] == "blocked" and any(x in (job["error"] or "") for x in transient_reader):
                    # The reader checks the exact request lock and refuses to redispatch an uncertain turn.
                    job = lab.submit(request, resume=True)
                with_jobs.append(job["id"])
                save(root / f"{stage}.queue.json", {"jobs": with_jobs, "registration_sha": digest(registration)})
        while any(lab.get(j)["status"] in ("queued", "running") for j in with_jobs):
            time.sleep(1)
        jobs = [lab.get(j) for j in with_jobs]
        rows = list(operational_rows(lab, stage, jobs, groups))
    finally:
        lab.pool.shutdown()
    costs = {
        j["id"]: j["result"]["cost"] if j["status"] == "complete" else {"error": j["error"], "state": j["status"]}
        for j in jobs
    }
    paths = {j["id"]: j["result"]["opened_pages"] for j in jobs if j["status"] == "complete"}
    for kind in ("attribute", "interest", "event"):
        table = [r for r in rows if r["kind"] == kind]
        if table:
            with (root / f"{stage}.{kind}.csv").open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(table[0]))
                writer.writeheader()
                writer.writerows(table)
    supported = [r for r in rows if r["reference_status"] == "supported"]
    step = "Compare M0 continuation and M2 on this fixed protocol; both can submit to the common verifier."
    if stage == "verified_residual":
        step = "Blind-adjudicate original assertion and proposal outputs, then reassess independent data and B/Q eligibility."
    followup = {
        "supported_fact_access": dict(Counter(r["method"] for r in supported if r["visible_bundle"])),
        "visible_support_without_any_assertion": dict(Counter(r["method"] for r in supported if r["visible_bundle"]
            and not r["matching_assertions_pending_semantic_review"])),
        "next_reason": step,
    }
    out = {
        "registration_sha": digest(registration), "jobs": [{"id": j["id"], "method": j["method_id"],
            "target": j["target_id"], "state": j["status"], "method_version": j["method_version"]} for j in jobs],
        "states": dict(Counter(j["status"] for j in jobs)), "paths": paths, "actual_resources_by_job": costs,
        "reference_observation": rows, "follow_up": followup, "independent_scores": "pending",
        "formal_confirmation": "locked",
    }
    dest = root / f"{stage}.json"
    save(dest, out)
    return {"path": str(dest), "states": out["states"], "jobs": with_jobs, "follow_up": followup}


def stage_handlers(private, root, cli):
    return {
        "six_group_funnel": partial(funnel.run, private),
        "historical_interest_packet": partial(funnel.prepare_interest_sensitivity, private, root),
        "historical_interest_sensitivity": partial(funnel.score_interest_sensitivity, root),
        "bq_supervision": partial(supervision.run, private),
        "independent_data_quality": partial(development.data_quality, private, root),
        "development_preflight": partial(preflight, private, root),
        **{stage: partial(run_paired, private, root, stage, cli) for stage in METHODS},
        "residence_alias_sensitivity": partial(development.residence_alias_sensitivity, private, root),
        "m1_feedback_trace": partial(development.feedback_trace, private, root),
        "prepare_independent_review": partial(development.prepare_assertions, private, root),
        "independent_scoring": partial(development.read_scores, private, root),
        "residual_date_replay": partial(development.residual_date_replay, private, root),
        "fixed_route": partial(fixed_route.run, private, root, cli),
        "prepare_fixed_route_review": partial(fixed_route.prepare_review, private, root),
        "independent_fixed_route_scoring": partial(fixed_route.score_review, root),
        "interest_registration": partial(interest_probe.register, private, root),
        "interest_reading": partial(interest_probe.run, private, root, cli),
        "prepare_interest_review": partial(interest_probe.prepare_review, private, root),
        "independent_interest_scoring": partial(interest_probe.score_review, private, root),
        "cross_thread_registration": partial(cross_thread_probe.register, private, root),
        "cross_thread_ablation": partial(cross_thread_probe.run, private, root, cli),
        "interest_followup": partial(interest_probe.run_followup, private, root, cli),
        "independent_interest_followup": partial(interest_probe.score_review, private, root, followup=True),
        "bq_positive_control": partial(supervision.positive_controls, private, root, cli),
        "independent_bq_control_scoring": partial(supervision.positive_control_scores, root),
        "bq_sampling_feasibility": partial(supervision.sampling_feasibility, private, root),
        "v4_data_qualification": partial(development.data_quality, private, root, version="v4"),
        "v4_transfer": partial(fresh_transfer.run, private, root, cli),
        "v4_joint_policy_replay": partial(fresh_transfer.joint_policy_replay, private, root),
        "independent_v4_transfer": partial(fixed_route.score_review, root, stem="v4_transfer", scope=fresh_transfer.SCOPE),
        "explicit_attribute_control": partial(fresh_transfer.explicit_attribute_review, private, root, cli),
        "independent_joint_policy_scoring": partial(fixed_route.score_review, root, stem="v4_joint_policy",
                                                    scope="Only admissions that changed on the same frozen joint input."),
        "reader_receipt_audit": partial(development.audit_reader_ledger, private, root),
    }


def advance(private, *, live=False, cli=None):
    private = Path(private)
    root = private / "current_study"
    root.mkdir(parents=True, exist_ok=True)
    state_file = root / "state.json"
    handlers = stage_handlers(private, root, cli)
    with (root / "runner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = load(state_file) if state_file.exists() else initial()
        if state.get("schema") != SCHEMA:
            raise ValueError("Current research state schema differs")
        for stage in STAGES:
            prior = state["stages"].get(stage, {})
            prior_output_valid = (stage != "prepare_independent_review" or
                                  Path(prior.get("path", ".")).name == "observation_only_assertion_packet.json")
            if prior.get("status") == "recorded" and prior_output_valid:
                continue
            if (stage in METHODS or stage in ("fixed_route", "interest_reading", "cross_thread_ablation",
                                               "interest_followup", "bq_positive_control", "v4_transfer",
                                               "explicit_attribute_control")) and not live:
                continue
            if any(state["stages"].get(d, {}).get("status") != "recorded" for d in REQUIRES.get(stage, ())):
                continue
            state["stages"][stage] = {"status": "running", "at": utc_now()}
            save(state_file, state)
            try:
                result = handlers[stage]()
            except (FileNotFoundError, ReaderBlocked) as exc:
                state["stages"][stage] = {"status": "resource_pending", "reason": str(exc), "at": utc_now()}
            except (ValueError, OSError, RuntimeError) as exc:
                state["stages"][stage] = {"status": "review_required", "reason": str(exc), "at": utc_now()}
            else:
                job_states = result.get("states", {})
                complete = not any(n for kind, n in job_states.items() if kind != "complete")
                state["stages"][stage] = {"status": "recorded" if complete else "partial_blocked",
                                          **result, "at": utc_now()}
            save(state_file, state)
        state["next_actions"] = [s for s in STAGES if state["stages"].get(s, {}).get("status") != "recorded"]
        state["status"] = "DEVELOPMENT_CONTINUES" if state["next_actions"] else "DEVELOPMENT_BATCH_RECORDED"
        state["updated_at"] = utc_now()
        save(state_file, state)
        return state


def status(private):
    path = Path(private) / "current_study" / "state.json"
    return load(path) if path.exists() else initial()
