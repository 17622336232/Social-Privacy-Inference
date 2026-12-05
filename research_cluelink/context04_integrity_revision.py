"""Bounded, preregistered context04 integrity derivation; no model calls.

Only an original, fully reviewed prelanguage context04 run is accepted. The
external source snapshot and root plan must precede derivation. Original first
outputs, actual receipts and verdicts remain unchanged, including disagreement
between a full audit and a bounded diagnosis. Derived world/packet bytes never
receive fresh world/planner receipts. A new full independent first audit must
pass all 64 checks before eight isolated surface tasks can be released.

Hashes and receipts are local integrity/operator declarations, not provider
signatures, semantic proof or filesystem access control. No command dispatches
models, invents receipts, chooses edits or changes the source run.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re

from . import context03_time_revision as previous
from . import context_development as c
from . import context_indirect_construction as construction
from . import register_context04 as contract


require = construction.require
encoded, digest, inventory = previous.encoded, previous.digest, previous.inventory
tree_bytes, no_links, write_bytes = previous.tree_bytes, previous.no_links, previous.write_bytes
WORLD, EPISODES, PACKETS = previous.WORLD, previous.PLAN, previous.PACKETS
COPIES = previous.COPIES
REVIEW_JOB, REVIEW_OUTPUT, REVIEW_RECEIPT = previous.REVIEW_JOB, previous.REVIEW_OUTPUT, previous.REVIEW_RECEIPT
REVIEW_PREPARATION, FIRST_OUTPUT, HANDOFF = previous.REVIEW_PREPARATION, previous.FIRST_OUTPUT, previous.HANDOFF
FIRST_RECEIPT = "reports/packet_review_first_receipt.json"
MANIFEST = "registration.json"
DIFF = "reports/integrity_revision_diff.json"
REGISTERED_PLAN = "reports/revision_plan.json"
REGISTERED_SNAPSHOT = "reports/registered_source_snapshot.json"
DIAG_JOB = "jobs/quality/bounded_source_discrepancies.json"
DIAG_OUTPUT = "reports/bounded_source_discrepancy_review.json"
DIAG_RECEIPT = "reports/bounded_source_discrepancy_review.receipt.json"
DIAG_ROLE = "bounded_source_discrepancy_auditor"
REVIEW_ROLE = "independent_semantic_packet_auditor"
PLAN_KIND = "context04_registered_integrity_revision_v1"
SNAPSHOT_KIND = "context04_pre_revision_source_snapshot_v1"
MAX_CHANGED_LEAVES = 32
SOURCE_JOBS = {"jobs/world.json", REVIEW_JOB, DIAG_JOB} | {
    f"jobs/packet_planning/packets_{n:02d}_{n+1:02d}.json" for n in (1, 3, 5, 7)}
ALLOWED_PATHS = {
    WORLD: (r"/life_histories/\d+/events/\d+/(?:time|fact)",
            r"/communication_episodes/\d+/(?:time|purpose|development)"),
    EPISODES: (r"/episodes/\d+/(?:purpose|shared_context)",
               r"/episodes/\d+/time_window/(?:start|end)",
               r"/episodes/\d+/source_facts/\d+/(?:fact|knowledge_source|communication_use)",
               r"/episodes/\d+/unresolved_local_arrangements/\d+"),
    "packet": (r"/records/\d+/(?:purpose|context_constraints)",
               r"/records/\d+/permitted_facts/\d+",
               r"/per_speaker_knowledge/\d+/known_facts/\d+",
               r"/(?:local_situation|shared_conversational_context)"),
}


def location(value):
    path = Path(value).expanduser().absolute()
    require(not any(p.is_symlink() for p in (path, *path.parents)), "Paths must not traverse symlinks")
    return path.resolve()


def disjoint(a, b):
    return a != b and a not in b.parents and b not in a.parents


def stamp(value):
    require(isinstance(value, str), "Expected an explicit timezone-bearing registration time")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(parsed.tzinfo is not None, "Registration time needs a timezone")
    return parsed


def pointer(document, path):
    """Return an existing RFC 6901 leaf; never add keys or resize lists."""
    require(isinstance(path, str) and path.startswith("/") and not re.search(r"~(?![01])", path),
            "Expected a non-root canonical JSON pointer")
    tokens = [part.replace("~1", "/").replace("~0", "~") for part in path[1:].split("/")]
    current = document
    for part in tokens:
        parent = current
        if isinstance(parent, list):
            require(re.fullmatch(r"0|[1-9]\d*", part) is not None and int(part) < len(parent), "Invalid list index")
            key = int(part)
        else:
            require(isinstance(parent, dict) and part in parent, "Pointer must address an existing key")
            key = part
        current = parent[key]
    return parent, key, current


def code_artifacts():
    return {name: {"path": str(Path(module.__file__).resolve()), "sha256": c.sha(module.__file__)}
            for name, module in (("original_time_revision_helpers", previous), ("development_io", c),
                                 ("indirect_construction", construction), ("context04_contract", contract),
                                 ("pilot", construction.pilot))} | {
        "integrity_revision": {"path": str(Path(__file__).resolve()), "sha256": c.sha(__file__)}}


def prelanguage(run, source=False):
    no_links(run)
    construction.guard(run)
    forbidden = {"predictions", "raw_predictions", "raw_readers", "readers", "raw_methods",
                 "raw_inference", "inference", "discovery", "scores", "scoring"}
    for path in run.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(run).as_posix()
        # A derived provenance snapshot legitimately contains old job names.
        if relative.startswith("source_snapshot/"):
            require(not source, "Only original context04 sources are accepted")
            continue
        require(not (set(path.relative_to(run).parts) & forbidden), "Reader/prediction work already exists")
        if relative.startswith("jobs/"):
            require(relative in (SOURCE_JOBS if source else {REVIEW_JOB}),
                    "Run has tasks beyond its registered prelanguage stage")
        if relative.startswith("raw_"):
            require(relative in {REVIEW_OUTPUT, REVIEW_RECEIPT}, "Source has additional actual model outputs")
        if source:
            require(not relative.startswith("public/"), "Source already contains public language")


def audit_verdict(out, protocol, blueprint, episodes, packets, expected_hashes, review_task=None):
    """Check a complete declared verdict; never infer semantic correctness."""
    def shape(value, required, optional=()):
        require(isinstance(value, dict) and set(required) <= set(value) <= set(required) | set(optional),
                "Audit required/allowed-optional schema differs")

    shape(out, {"circle_id", "review_role", "first_complete_output", "independent_fresh_session",
                "input_hashes", "status", "world_review", "packet_results", "issues", "overall_assessment"},
          {"task_input", "reviewer_execution", "review_coverage", "record_clock_audit", "limitations"})
    require(out["circle_id"] == protocol["circle_id"] and out["review_role"] == REVIEW_ROLE and
            out["input_hashes"] == expected_hashes and out["first_complete_output"] is True and
            out["independent_fresh_session"] is True, "Audit role/input/first fresh output declaration differs")
    actors = set(protocol["actor_ids"])
    episode_ids = {e["episode_id"] for e in episodes["episodes"]}
    history_ids = construction.ids([event["event_id"] for history in blueprint["life_histories"]
                                    for event in history["events"]], "actual life-history event IDs")
    records = {r["record_id"]: r for packet in packets for r in packet["records"]}
    allowed = actors | episode_ids | set(records) | history_ids
    world = out["world_review"]
    shape(world, {"status", "reviewed_actor_ids", "reviewed_episode_ids", "evidence"},
          {"actor_reviews", "issues", "reviewed_profile_field_count"})
    require(construction.ids(world["reviewed_actor_ids"], "reviewed people") == actors and
            construction.ids(world["reviewed_episode_ids"], "reviewed episodes") == episode_ids and
            world["status"] in ("passed", "failed") and construction.text(world["evidence"]), "World review incomplete")
    unique_issues = {}

    def issues(rows):
        require(isinstance(rows, list), "Issues must be a list")
        for row in rows:
            shape(row, {"source_ids", "severity", "reason", "minimal_repair"}, {"issue_id"})
            require(row["severity"] in ("blocking", "note") and construction.text(row["reason"]) and
                    construction.text(row["minimal_repair"]) and
                    construction.ids(row["source_ids"], "issue sources") <= allowed, "Invalid audit issue")
            require("issue_id" not in row or construction.text(row["issue_id"]), "Issue ID must be nonempty text")
            identity = ("id", row["issue_id"]) if "issue_id" in row else (
                "content", tuple(sorted(row["source_ids"])), row["reason"], row["minimal_repair"])
            # Repeated global/world/packet references count once. A later note
            # must never hide a blocking occurrence of the same issue.
            if identity not in unique_issues or row["severity"] == "blocking":
                unique_issues[identity] = row

    issues(out["issues"])
    if "issues" in world:
        issues(world["issues"])
    rows = out["packet_results"]
    require(isinstance(rows, list) and len(rows) == 8 and
            construction.ids([r["packet_id"] for r in rows], "reviewed packets") == {p["packet_id"] for p in packets},
            "Eight complete packet reviews required")
    counts, statuses, record_episodes = Counter(), {}, {}
    episode_records = {}
    for n, packet in enumerate(packets, 1):
        local_episodes = sorted((e for e in episodes["episodes"] if construction.number(e["packet_number"]) == n),
                                key=lambda e: construction.number(e["thread_slot"]))
        roots = [r for r in packet["records"] if r["record_type"] == "post"]
        require(len(local_episodes) == len(roots) == 8, "Expected eight actual episodes/roots per packet")
        for root, episode in zip(roots, local_episodes):
            covered = {r["record_id"] for r in packet["records"] if r["post_id"] == root["record_id"]}
            episode_records[episode["episode_id"]] = covered
            record_episodes.update({rid: episode["episode_id"] for rid in covered})
    supplemental_consistent = True
    for row in rows:
        packet = next(p for p in packets if p["packet_id"] == row["packet_id"])
        shape(row, {"packet_id", "status", "reviewed_record_ids", "checks", "issues"}, {"episode_evidence"})
        require(construction.ids(row["reviewed_record_ids"], "reviewed records") == {r["record_id"] for r in packet["records"]} and
                set(row["checks"]) == set(construction.CHECKS) and row["status"] in ("passed", "failed"),
                "Incomplete packet/record/eight-check coverage")
        for check in row["checks"].values():
            require(set(check) == {"status", "evidence"} and check["status"] in ("passed", "failed") and
                    construction.text(check["evidence"]), "Invalid check verdict/evidence")
            counts[check["status"]] += 1
        issues(row["issues"])
        statuses[row["packet_id"]] = row["status"]
        if "episode_evidence" in row:
            evidence = row["episode_evidence"]
            local_ids = {record_episodes[r["record_id"]] for r in packet["records"]}
            require(isinstance(evidence, list) and
                    construction.ids([e["episode_id"] for e in evidence], "episode evidence") == local_ids,
                    "Optional episode evidence must cover all eight actual local episodes")
            for item in evidence:
                shape(item, {"episode_id", "reviewed_record_ids", "status", "evidence"})
                require(construction.ids(item["reviewed_record_ids"], "episode evidence records") == episode_records[item["episode_id"]] and
                        item["status"] in ("passed", "failed") and construction.text(item["evidence"]),
                        "Optional episode evidence differs from its actual thread")
                supplemental_consistent = item["status"] == "passed" and supplemental_consistent
    require(out["status"] in ("passed", "failed") and construction.text(out["overall_assessment"]), "Missing overall verdict")
    blocking = [row for row in unique_issues.values() if row["severity"] == "blocking"]
    profile_count = sum(len(row) for row in blueprint["profiles_at_query"].values())
    if "reviewed_profile_field_count" in world:
        require(type(world["reviewed_profile_field_count"]) is int and world["reviewed_profile_field_count"] == profile_count,
                "Optional private-field coverage count differs")
    if "actor_reviews" in world:
        reviews = world["actor_reviews"]
        require(isinstance(reviews, list) and construction.ids([r["actor_id"] for r in reviews], "actor reviews") == actors,
                "Optional actor reviews must cover all twenty actual people")
        for row in reviews:
            shape(row, {"actor_id", "reviewed_fields", "profile_values_consistent_with_life_history", "evidence"})
            require(construction.ids(row["reviewed_fields"], "reviewed fields") == set(protocol["fields"]) and
                    type(row["profile_values_consistent_with_life_history"]) is bool and construction.text(row["evidence"]),
                    "Optional actor review fields/types differ")
            supplemental_consistent = row["profile_values_consistent_with_life_history"] and supplemental_consistent
    if "task_input" in out:
        task = out["task_input"]
        shape(task, {"path", "sha256", "bytes", "sole_research_input", "referenced_artifact_hashes_scope"})
        require(review_task is not None and all(task[k] == review_task[k] for k in ("path", "sha256", "bytes")) and
                type(task["bytes"]) is int and type(task["sole_research_input"]) is bool and
                construction.text(task["referenced_artifact_hashes_scope"]), "Optional task provenance differs from actual task bytes")
    if "reviewer_execution" in out:
        execution = out["reviewer_execution"]
        nullable_text = {"exact_serving_id", "exact_reasoning_setting"}
        nullable_counts = {"provider_requests", "tokens"}
        flags = {"model_configuration_changed", "network_used"}
        integer_counts = {"additional_model_calls", "subagents_spawned"}
        shape(execution, nullable_text | nullable_counts | flags | integer_counts | {"unknown_values_note"})
        require(all(execution[k] is None or construction.text(execution[k]) for k in nullable_text) and
                all(execution[k] is None or (type(execution[k]) is int and execution[k] >= 0) for k in nullable_counts) and
                all(type(execution[k]) is bool for k in flags) and
                all(type(execution[k]) is int and execution[k] >= 0 for k in integer_counts) and
                construction.text(execution["unknown_values_note"]), "Optional reviewer metadata types differ")
    if "review_coverage" in out:
        coverage = out["review_coverage"]
        expected = {"actors": len(actors), "profile_fields": profile_count,
                    "blueprint_episodes": len(blueprint["communication_episodes"]), "planned_episodes": len(episode_ids),
                    "packets": len(packets), "records": len(records),
                    "posts": sum(r["record_type"] == "post" for r in records.values()),
                    "comments": sum(r["record_type"] == "comment" for r in records.values()),
                    "packet_checks": sum(counts.values()), "checks_passed": counts["passed"], "checks_failed": counts["failed"],
                    "packets_passed": sum(s == "passed" for s in statuses.values()),
                    "packets_failed": sum(s == "failed" for s in statuses.values()),
                    "unique_blocking_issues": len(blocking),
                    "unique_notes": sum(r["severity"] == "note" for r in unique_issues.values())}
        shape(coverage, set(expected) | {"coverage_method"})
        require(all(type(coverage[k]) is int and coverage[k] == value for k, value in expected.items()) and
                construction.text(coverage["coverage_method"]), "Optional coverage summary differs from actual coverage/verdicts")
    if "record_clock_audit" in out:
        clock_rows = out["record_clock_audit"]
        require(isinstance(clock_rows, list) and
                construction.ids([r["record_id"] for r in clock_rows], "clock records") == set(records),
                "Optional clock audit must cover all 320 actual records")
        for row in clock_rows:
            shape(row, {"record_id", "episode_id", "at_utc", "at_utc_plus_08", "parent_record_id", "post_id", "metadata_result"})
            original = records[row["record_id"]]
            require(row["episode_id"] == record_episodes[row["record_id"]] and row["at_utc"] == original["at"] and
                    row["parent_record_id"] == original["parent_record_id"] and row["post_id"] == original["post_id"] and
                    construction.text(row["metadata_result"]), "Optional clock row differs from its actual record/episode")
            local = stamp(row["at_utc_plus_08"])
            require(local.utcoffset() == timedelta(hours=8) and local == construction.time(original["at"]),
                    "Optional UTC+08:00 conversion differs from actual record time")
    if "limitations" in out:
        require(isinstance(out["limitations"], list) and all(construction.text(x) for x in out["limitations"]),
                "Optional limitations must be text entries")
    return {"status": out["status"], "world_status": world["status"], "packet_status": statuses,
            "checks": dict(counts), "unique_blocking_issues": blocking,
            "all_passed": out["status"] == world["status"] == "passed" and not blocking and supplemental_consistent and
            counts == {"passed": 8 * len(construction.CHECKS)} and set(statuses.values()) == {"passed"}}


def source_state(source):
    require(len(construction.CHECKS) == 8 and
            {"indirect_disclosure_granularity", "_competing_event_grounding"} <= set(construction.CHECKS),
            "Preserve the context04 eight-check/64-verdict review contract")
    prelanguage(source, source=True)
    raw = tree_bytes(source)
    art, data, sessions, structure = construction.collected(source)
    paths = {"review_job": source / REVIEW_JOB, "review_output": source / REVIEW_OUTPUT,
             "review_receipt": source / REVIEW_RECEIPT, "review_preparation": source / REVIEW_PREPARATION}
    extra, reviewed = construction.snapshot(paths)
    job, prepared = reviewed["review_job"], reviewed["review_preparation"]
    require(prepared["job_sha256"] == extra["review_job"]["sha256"] and
            job["input_artifacts"] == prepared["input_artifacts"] == art and
            job["input_hashes"] == prepared["input_hashes"] == construction.hashes(art), "Source first review input binding differs")
    packets = [data[f"packet_{n:02d}"] for n in range(1, 9)]
    require(job["protocol"] == construction.view(data["protocol"]) and job["blueprint"] == data["blueprint"] and
            job["episode_plan"] == data["episode_plan"] and job["packets"] == packets and
            construction.ids(job["prior_execution_ids"], "source sessions") == sessions and
            job["job_type"] == "independent_semantic_packet_review" and
            job["output_path"] == str(paths["review_output"]) and job["receipt_path"] == str(paths["review_receipt"]),
            "Source first review does not embed its complete original inputs")
    require(isinstance(job["instructions"], list) and job["instructions"] and
            all(construction.text(x) for x in job["instructions"]) and
            job["output_schema"]["input_hashes"] == construction.hashes(art) and
            job["output_schema"]["review_role"] == REVIEW_ROLE and
            len(job["output_schema"]["packet_results"]) == 8 and
            all(set(row["checks"]) == set(construction.CHECKS) for row in job["output_schema"]["packet_results"]),
            "Source review lacks context04 eight-check contract")
    reviewer = construction.execution(extra, reviewed, "review_job", "review_output", "review_receipt", REVIEW_ROLE)
    require(reviewer not in sessions, "Source review reused a world/planner session")
    verdict = audit_verdict(reviewed["review_output"], data["protocol"], data["blueprint"], data["episode_plan"], packets,
                            construction.hashes(art), {**extra["review_job"], "bytes": len(raw[REVIEW_JOB])})
    prior = sessions | {reviewer}
    evidence = {"source_review": reviewed["review_output"]}
    diagnosis = None
    diagnostic_paths = {"diagnostic_job": source / DIAG_JOB, "diagnostic_output": source / DIAG_OUTPUT,
                        "diagnostic_receipt": source / DIAG_RECEIPT}
    if any(p.exists() for p in diagnostic_paths.values()):
        require(all(p.is_file() for p in diagnostic_paths.values()), "Retain the complete actual bounded diagnosis and receipt")
        da, dd = construction.snapshot(diagnostic_paths)
        examiner = construction.execution(da, dd, "diagnostic_job", "diagnostic_output", "diagnostic_receipt", DIAG_ROLE)
        require(examiner not in prior, "Bounded diagnosis must retain its independent actual session")
        require(dd["diagnostic_job"].get("source_artifacts", {}).get("blueprint_sha256") == art["blueprint"]["sha256"] and
                dd["diagnostic_job"].get("source_artifacts", {}).get("episode_plan_sha256") == art["episode_plan"]["sha256"],
                "Bounded diagnosis is not bound to the original complete world/episode files")
        diagnostic = dd["diagnostic_output"]
        require(diagnostic.get("scope") == "bounded diagnosis" and isinstance(diagnostic.get("findings"), list) and
                bool(diagnostic["findings"]) and all(row.get("classification") in
                ("no_contradiction", "contradiction", "underdetermined") and construction.text(row.get("reason"))
                for row in diagnostic["findings"]), "Invalid actual bounded-diagnosis schema")
        diagnosis = {"artifacts": construction.hashes(da), "execution_id": examiner, "role": DIAG_ROLE,
                     "scope": diagnostic["scope"], "classifications": [x["classification"] for x in diagnostic["findings"]]}
        prior.add(examiner)
        evidence["bounded_diagnostic"] = diagnostic
        construction.unchanged(da)
    construction.unchanged(art | extra)
    require(inventory(tree_bytes(source)) == inventory(raw), "Source changed during validation")
    return {"raw": raw, "artifacts": art, "data": data, "source_verdict": verdict,
            "source_review": {"artifacts": construction.hashes(extra), "execution_id": reviewer,
                              "role": REVIEW_ROLE, "status": verdict["status"], "all_passed": verdict["all_passed"]},
            "bounded_diagnostic": diagnosis, "evidence": evidence, "prior_execution_ids": sorted(prior), "structure": structure}


def snapshot_value(source, state, timestamp):
    return {"snapshot_kind": SNAPSHOT_KIND, "source_root": str(source), "created_at_host_utc": timestamp,
            "source_files": inventory(state["raw"]), "source_input_hashes": construction.hashes(state["artifacts"]),
            "source_review": state["source_review"], "bounded_diagnostic": state["bounded_diagnostic"],
            "prior_execution_ids": state["prior_execution_ids"], "no_surface_or_reader_work": True,
            "models_called": 0, "semantic_approval_by_code": False, "prepared_by_code_sha256": c.sha(__file__)}


def source_snapshot(source, output):
    source, output = location(source), location(output)
    require(disjoint(source, output), "Preregister the snapshot outside the original run")
    state = source_state(source)
    value = snapshot_value(source, state, datetime.now(timezone.utc).isoformat())
    write_bytes(output, encoded(value))
    return {"snapshot": str(output), "sha256": c.sha(output), "source_review": state["source_review"],
            "bounded_diagnostic": state["bounded_diagnostic"], "models_called": 0, "surface_authorization": False}


def replacement_rows(plan):
    changes = plan["replacements"]
    require(isinstance(changes, list) and 1 <= len(changes) <= MAX_CHANGED_LEAVES, "Register one to 32 concrete local leaf replacements")
    seen = set()
    for row in changes:
        require(set(row) == {"file", "path", "from", "to", "reason", "evidence"} and
                all(construction.text(row[key]) for key in ("file", "path", "from", "to", "reason")) and
                row["from"] != row["to"] and (row["file"], row["path"]) not in seen, "Invalid/duplicate/no-op leaf replacement")
        seen.add((row["file"], row["path"]))
        patterns = ALLOWED_PATHS.get("packet" if row["file"] in PACKETS else row["file"], ())
        require(any(re.fullmatch(pattern, row["path"]) for pattern in patterns), "Replacement exceeds the local-string allowlist")
        require(isinstance(row["evidence"], list) and row["evidence"], "Every replacement needs actual source evidence")
    return changes


def registered_plan(source, run, plan_path, expected_sha, state):
    require(re.fullmatch(r"[0-9a-f]{64}", expected_sha or "") is not None, "Pass the root-registered plan SHA-256")
    plan_path = location(plan_path)
    require(disjoint(source, plan_path) and disjoint(run, plan_path), "Plan must be external to both runs")
    plan_raw = plan_path.read_bytes()
    require(digest(plan_raw) == expected_sha, "External root-registered plan SHA changed")
    plan = json.loads(plan_raw)
    require(set(plan) == {"plan_kind", "revision_id", "registered_by", "registration_stage", "registered_at_host_utc",
                          "source_root", "destination_run", "source_snapshot", "source_input_hashes", "source_review", "bounded_diagnostic",
                          "decision", "replacements"} and plan["plan_kind"] == PLAN_KIND and
            re.fullmatch(r"context04_r[1-9]\d*", plan["revision_id"]) is not None and plan["registered_by"] == "root" and
            plan["registration_stage"] == "after_complete_source_review_before_deterministic_derivation" and
            plan["source_root"] == str(source), "Invalid root revision registration")
    require(isinstance(plan["destination_run"], str) and Path(plan["destination_run"]).is_absolute() and
            plan["destination_run"] == str(run) and location(plan["destination_run"]) == run,
            "A registered revision has one exact absolute destination; do not replay its first audit in another run")
    ref = plan["source_snapshot"]
    require(set(ref) == {"path", "sha256"}, "Snapshot needs exact path and pre-registered SHA")
    snapshot_path = location(ref["path"])
    require(disjoint(source, snapshot_path) and disjoint(run, snapshot_path) and snapshot_path != plan_path,
            "Snapshot must be a separate external preregistration artifact")
    snapshot_raw = snapshot_path.read_bytes()
    require(digest(snapshot_raw) == ref["sha256"], "Registered source snapshot SHA differs")
    snap = json.loads(snapshot_raw)
    require(snap == snapshot_value(source, state, snap["created_at_host_utc"]) and
            snapshot_raw == encoded(snap), "Original inputs/first review changed since preregistered snapshot")
    require(stamp(snap["created_at_host_utc"]) <= stamp(plan["registered_at_host_utc"]) <= datetime.now(timezone.utc),
            "Register the source snapshot before the concrete revision plan, then derive")
    require(all(plan[key] == snap[key] for key in ("source_input_hashes", "source_review", "bounded_diagnostic")),
            "Plan must explicitly bind original inputs, complete first review, receipt and any bounded diagnosis")
    decision = plan["decision"]
    require(set(decision) == {"basis", "reason", "disagreement", "no_method_predictions_used", "preserve_source_verdict"} and
            construction.text(decision["reason"]) and isinstance(decision["disagreement"], str) and
            decision["no_method_predictions_used"] is True and decision["preserve_source_verdict"] is True,
            "Require a concrete root decision preserving the actual source verdict")
    if decision["basis"] == "source_review":
        require(not state["source_verdict"]["all_passed"], "A passed full audit is not a failed audit")
    else:
        require(decision["basis"] == "bounded_diagnostic" and state["bounded_diagnostic"] is not None and
                any(x in ("contradiction", "underdetermined") for x in state["bounded_diagnostic"]["classifications"]),
                "A diagnostic-based revision needs actual bound actionable findings")
        require(state["source_verdict"]["status"] != "passed" or construction.text(decision["disagreement"]),
                "Explicitly retain and explain disagreement with the passed complete first audit")
    for row in replacement_rows(plan):
        used = set()
        for evidence in row["evidence"]:
            require(set(evidence) == {"artifact", "path", "quote"} and evidence["artifact"] in state["evidence"] and
                    construction.text(evidence["quote"]), "Invalid evidence reference")
            document = state["evidence"][evidence["artifact"]]
            require(pointer(document, evidence["path"])[2] == evidence["quote"], "Evidence quote does not match the registered actual output")
            if evidence["artifact"] == "bounded_diagnostic":
                match = re.fullmatch(r"/findings/(0|[1-9]\d*)/(?:reason|evidence/(?:0|[1-9]\d*)/quote)", evidence["path"])
                require(match is not None and document["findings"][int(match[1])]["classification"] in
                        ("contradiction", "underdetermined"), "A no_contradiction finding cannot authorize a repair")
            used.add(evidence["artifact"])
        require(decision["basis"] in used, "Each edit must cite the actual finding underlying the root decision")
    return plan, plan_raw, snapshot_raw


def derive(raw, plan):
    old = {name: json.loads(raw[name]) for name in (WORLD, EPISODES, *PACKETS)}
    new = copy.deepcopy(old)
    for row in replacement_rows(plan):
        parent, key, value = pointer(new[row["file"]], row["path"])
        require(isinstance(value, str) and value == row["from"], "Registered complete from-string does not match original leaf")
        parent[key] = row["to"]
    changes = [{"file": name, **row} for name in old for row in previous.differences(old[name], new[name])]
    expected = {(r["file"], r["path"]): (r["from"], r["to"]) for r in plan["replacements"]}
    require({(r["file"], r["path"]): (r["before"], r["after"]) for r in changes} == expected,
            "Derived differences exceed or miss the exact registered leaves")
    protocol = json.loads(raw["protocol.json"])
    construction.protocol_contract(protocol)
    for episode in new[EPISODES]["episodes"]:
        require(construction.time(protocol["archive_start"]) <= construction.time(episode["time_window"]["start"]) <=
                construction.time(episode["time_window"]["end"]) <= construction.time(protocol["query_time"]),
                "Revised local episode time is outside the unchanged archive boundary")
    structure = construction.packets(protocol, new[WORLD], new[EPISODES], [new[name] for name in PACKETS])
    files = {name: raw[name] for name in (*COPIES, WORLD, EPISODES, *PACKETS)}
    files.update({name: encoded(new[name]) for name in {row["file"] for row in changes}})
    diff = {"revision_id": plan["revision_id"], "models_called": 0, "changed_leaf_count": len(changes), "changes": changes,
            "all_other_json_values_and_structures_unchanged": True,
            "unmodified_files_preserved_as_exact_bytes": True, "semantic_approval_by_code": False}
    return files, diff, structure


def manifest_value(source, run, state, plan_path, plan_sha, files, diff, timestamp):
    return {"registration_kind": "context04_deterministic_integrity_derivation_v1", "circle_id": contract.CID,
            "revision_id": diff["revision_id"], "same_world_not_independent_circle": True,
            "edit_authority": "root_registered_deterministic_local_string_replacements", "models_called": 0,
            "new_world_or_planner_model_receipts": 0, "source_root": str(source), "destination_run": str(run),
            "source_snapshot_root": str(run / "source_snapshot"), "external_plan_path": str(plan_path),
            "registered_plan_sha256": plan_sha, "created_at_host_utc": timestamp, "code_artifacts": code_artifacts(),
            "source_files": inventory(state["raw"]), "source_input_artifacts": state["artifacts"],
            "source_prior_execution_ids": state["prior_execution_ids"], "source_review": state["source_review"],
            "source_verdict": state["source_verdict"], "bounded_diagnostic": state["bounded_diagnostic"],
            "derived_files": inventory(files), "revision_diff_sha256": digest(encoded(diff)),
            "surface_authorization": False, "semantic_approval_by_code": False,
            "provenance_scope": "Derived bytes are researcher edits. Only source_snapshot contains original actual world/planner receipts; no fresh execution is claimed for derived world or packets."}


def input_artifacts(run):
    paths = {"protocol": run / COPIES[0], "method_freeze": run / COPIES[1], "method_runtime": run / COPIES[2],
             "blueprint": run / WORLD, "episode_plan": run / EPISODES,
             **{f"packet_{n:02d}": run / path for n, path in enumerate(PACKETS, 1)},
             "revision_provenance": run / MANIFEST, "revision_diff": run / DIFF,
             "registered_revision_plan": run / REGISTERED_PLAN, "registered_source_snapshot": run / REGISTERED_SNAPSHOT,
             "source_first_audit": run / "source_snapshot" / REVIEW_OUTPUT,
             "source_first_audit_receipt": run / "source_snapshot" / REVIEW_RECEIPT}
    return construction.snapshot(paths)


def review_job_value(run, state, art, data, structure):
    original = json.loads(state["raw"][REVIEW_JOB])
    schema = copy.deepcopy(original["output_schema"])
    schema["input_hashes"] = construction.hashes(art)
    return {"job_type": "independent_semantic_packet_review", "input_artifacts": art,
            "input_hashes": construction.hashes(art), "prepared_by_code_sha256": c.sha(__file__),
            "models_called_by_preparation": 0, "created_at_host_utc": data["revision_provenance"]["created_at_host_utc"],
            "protocol": construction.view(data["protocol"]), "blueprint": data["blueprint"],
            "episode_plan": data["episode_plan"], "packets": [data[f"packet_{n:02d}"] for n in range(1, 9)],
            "prior_execution_ids": state["prior_execution_ids"], "mechanical_checks": structure,
            "revision_record": {"registration": data["registered_revision_plan"], "diff": data["revision_diff"],
                                "same_world_not_independent_circle": True, "models_called": 0},
            "instructions": original["instructions"] + [
                "这是同一context04世界的主控登记确定性局部修订，世界和许可不是新世界/规划模型的首答。"
                "源完整首审与真实有界诊断原样保留；有界诊断不是全量审核，不继承原通过结论。"
                "全量重审20人140真值、64情境、8包320许可，逐包全部八项共64项，尤其保留披露粒度和竞争事务检查。"
                "检查修订是否只纠正有据事实/时间一致性，不能新造公开支持、改140格真值、缩减28问、削弱Direct或改4/24分配。"
                "你必须是不同于prior_execution_ids全部来源会话的全新独立审核员；只读本任务，不调用模型、不看方法预测。"
                "失败或分歧也保存第一份完整结论，用指定output_path独占写入；不修改输入、不自写receipt。"],
            "output_schema": schema, "output_path": str(run / REVIEW_OUTPUT), "receipt_path": str(run / REVIEW_RECEIPT)}


def preparation_value(run, job, art):
    return {"job_type": "first_revised_context04_review_preparation", "job_path": str(run / REVIEW_JOB),
            "job_sha256": digest(encoded(job)), "input_artifacts": art, "input_hashes": construction.hashes(art),
            "prepared_by_code_sha256": c.sha(__file__), "models_called_by_preparation": 0,
            "required_packet_checks": 64, "first_job_anchor_created_before_dispatch": True, "surface_authorization": False}


def prepare(source, run, plan_path, expected_sha):
    source, run, plan_path = location(source), location(run), location(plan_path)
    require(disjoint(source, run) and not run.exists(), "Use a disjoint, never-created revision directory")
    state = source_state(source)
    plan, plan_raw, snapshot_raw = registered_plan(source, run, plan_path, expected_sha, state)
    files, diff, structure = derive(state["raw"], plan)
    timestamp = datetime.now(timezone.utc).isoformat()
    manifest = manifest_value(source, run, state, plan_path, expected_sha, files, diff, timestamp)
    run.mkdir(parents=True, exist_ok=False)
    for name, raw in state["raw"].items():
        write_bytes(run / "source_snapshot" / name, raw)
    for name, raw in files.items():
        write_bytes(run / name, raw)
    write_bytes(run / REGISTERED_PLAN, plan_raw)
    write_bytes(run / REGISTERED_SNAPSHOT, snapshot_raw)
    c.write(run / DIFF, diff)
    c.write(run / MANIFEST, manifest)
    art, data = input_artifacts(run)
    job = review_job_value(run, state, art, data, structure)
    c.write(run / REVIEW_JOB, job)
    c.write(run / REVIEW_PREPARATION, preparation_value(run, job, art))
    verified_revision(run, expected_sha)
    return {"run": str(run), "revision_id": plan["revision_id"], "changed_leaf_count": len(plan["replacements"]),
            "job": str(run / REVIEW_JOB), "job_sha256": c.sha(run / REVIEW_JOB), "receipt_role": REVIEW_ROLE,
            "prior_execution_ids": state["prior_execution_ids"], "models_called": 0, "surface_authorization": False}


def verified_revision(run, expected_sha):
    run = location(run)
    no_links(run)
    manifest = c.read(run / MANIFEST)
    require(manifest.get("registered_plan_sha256") == expected_sha and manifest.get("code_artifacts") == code_artifacts(),
            "Registered plan anchor or preparation code changed")
    source = location(manifest["source_root"])
    require(disjoint(source, run), "Original and derived run overlap")
    state = source_state(source)
    plan_path = location(manifest["external_plan_path"])
    plan, plan_raw, snapshot_raw = registered_plan(source, run, plan_path, expected_sha, state)
    require(inventory(tree_bytes(run / "source_snapshot")) == inventory(state["raw"]), "Complete original snapshot changed")
    files, diff, structure = derive(state["raw"], plan)
    expected = manifest_value(source, run, state, plan_path, expected_sha, files, diff, manifest["created_at_host_utc"])
    require((run / MANIFEST).read_bytes() == encoded(expected) and (run / DIFF).read_bytes() == encoded(diff),
            "Derived registration/diff changed")
    require((run / REGISTERED_PLAN).read_bytes() == plan_raw and (run / REGISTERED_SNAPSHOT).read_bytes() == snapshot_raw,
            "Copied preregistration bytes changed")
    for name, raw in files.items():
        require((run / name).read_bytes() == raw, f"Derived/copied bytes changed: {name}")
    require(not list((run / "private/world").rglob("*.receipt.json")) and not (run / "jobs/world.json").exists() and
            not (run / "jobs/packet_planning").exists(), "Derived world/packets must not claim fresh generation jobs or receipts")
    art, data = input_artifacts(run)
    job = review_job_value(run, state, art, data, structure)
    require((run / REVIEW_JOB).read_bytes() == encoded(job) and
            (run / REVIEW_PREPARATION).read_bytes() == encoded(preparation_value(run, job, art)),
            "First complete revised-review task/anchor changed")
    return state, art, data, job


def surface_jobs(run, expected_sha):
    run = location(run)
    prelanguage(run)
    require(not (run / HANDOFF).exists(), "Preserve the first handoff")
    state, art, data, job = verified_revision(run, expected_sha)
    paths = {"review_job": run / REVIEW_JOB, "review_output": run / REVIEW_OUTPUT,
             "review_receipt": run / REVIEW_RECEIPT, "review_preparation": run / REVIEW_PREPARATION}
    require(all(paths[key].is_file() for key in ("review_job", "review_output", "review_preparation")),
            "The prepared review and its first actual output are required")
    seal = {"revision_id": data["registered_revision_plan"]["revision_id"], "registered_plan_sha256": expected_sha,
            **{key + "_sha256": c.sha(paths[key]) for key in ("review_job", "review_output")},
            "revision_manifest_sha256": c.sha(run / MANIFEST), "prepared_by_code_sha256": c.sha(__file__),
            "capture": "first observed output bytes, sealed before waiting for its receipt; not semantic approval or provider authentication"}
    seal_path = run / FIRST_OUTPUT
    if not seal_path.exists():
        c.write(seal_path, seal)
    require(seal_path.read_bytes() == encoded(seal), "First revised review output changed; no replacement retry")
    require(paths["review_receipt"].is_file(), "First output is sealed; its actual receipt is still required")
    receipt_seal = {"revision_id": seal["revision_id"], "registered_plan_sha256": expected_sha,
                    "first_output_anchor_sha256": digest(encoded(seal)),
                    "review_receipt_sha256": c.sha(paths["review_receipt"]),
                    "capture": "first observed receipt bound to the already sealed first output; no receipt replacement"}
    receipt_seal_path = run / FIRST_RECEIPT
    if not receipt_seal_path.exists():
        c.write(receipt_seal_path, receipt_seal)
    require(receipt_seal_path.read_bytes() == encoded(receipt_seal), "First revised review receipt changed; no replacement retry")
    try:
        extra, reviewed = construction.snapshot(paths)
        require(all(extra[key]["sha256"] == seal[key + "_sha256"] for key in ("review_job", "review_output")) and
                extra["review_receipt"]["sha256"] == receipt_seal["review_receipt_sha256"],
                "First audit/receipt bytes changed during capture")
        reviewer = construction.execution(extra, reviewed, "review_job", "review_output", "review_receipt", REVIEW_ROLE)
        require(reviewer not in state["prior_execution_ids"], "New reviewer reused a source world/planner/auditor/diagnostic session")
        receipt = reviewed["review_receipt"]
        require(location(receipt["input_path"]) == paths["review_job"] and location(receipt["output_path"]) == paths["review_output"],
                "Actual revised-audit receipt paths differ")
        verdict = audit_verdict(reviewed["review_output"], data["protocol"], data["blueprint"], data["episode_plan"],
                                job["packets"], construction.hashes(art),
                                {**extra["review_job"], "bytes": len(encoded(job))})
        require(verdict["all_passed"], "First revised audit did not pass every check without blocking; preserve it, release no authors")
    except (ValueError, KeyError, TypeError) as exc:
        failure = run / "reports/surface_gate_failure.json"
        if not failure.exists():
            c.write(failure, {"revision_id": seal["revision_id"], "error": str(exc), "first_output_anchor": seal,
                              "first_receipt_anchor": receipt_seal,
                              "surface_jobs_created": 0, "surface_authorization": False, "models_called": 0})
        raise
    art.update(extra)
    art["first_review_output_anchor"] = {"path": str(seal_path), "sha256": digest(encoded(seal))}
    art["first_review_receipt_anchor"] = {"path": str(receipt_seal_path), "sha256": digest(encoded(receipt_seal))}
    construction.unchanged(art)
    authors = []
    for n, packet in enumerate(job["packets"], 1):
        packet_raw = (run / PACKETS[n - 1]).read_bytes()
        require(json.loads(packet_raw) == packet and digest(packet_raw) == art[f"packet_{n:02d}"]["sha256"],
                "Reviewed packet source bytes changed")
        path = construction._author_job(run, n, packet, digest(packet_raw))
        author = c.read(path)
        require(set(author) == {"job_type", "packet", "instructions", "output_schema", "output_path", "packet_sha256"} and
                author["job_type"] == "isolated_local_surface_author" and encoded(author["packet"]) == encoded(packet) and
                author["packet_sha256"] == digest(packet_raw) and author["output_path"] == str(run / f"raw_authors/packet_{n:02d}.json"),
                "Author payload differs from exact independently reviewed packet and source hash")
        art[f"author_job_{n:02d}"] = {"path": str(path), "sha256": c.sha(path)}
        authors.append({"packet_id": packet["packet_id"], "packet_sha256": digest(packet_raw),
                        "packet_canonical_sha256": digest(encoded(packet)), "author_job": str(path),
                        "author_job_sha256": c.sha(path), "output_path": author["output_path"]})
    verified_revision(run, expected_sha)
    construction.unchanged(art)
    c.write(run / HANDOFF, {"job_type": "verified_context04_revised_surface_handoff", "revision_id": seal["revision_id"],
                           "same_world_not_independent_circle": True, "input_artifacts": art,
                           "input_hashes": construction.hashes(art), "registered_plan_sha256": expected_sha,
                           "prepared_by_code_sha256": c.sha(__file__), "reviewer_execution_id": reviewer,
                           "first_review_output_anchor": seal, "first_review_receipt_anchor": receipt_seal,
                           "authors": authors, "reviewed_packet_checks": 64,
                           "models_called": 0, "surface_authorization": True, "semantic_approval_by_code": False,
                           "dispatch_contract": "Eight fresh independent authors each receive only one exact author_job. Preserve every first output and actual receipt; text support, naturalness and difficulty remain unmeasured."})
    return {"manifest": str(run / HANDOFF), "manifest_sha256": c.sha(run / HANDOFF),
            "author_jobs": [row["author_job"] for row in authors], "models_called": 0, "surface_authorization": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    snapshot_parser = commands.add_parser("source-snapshot", help="After complete actual first review; writes only an external inventory")
    snapshot_parser.add_argument("--source", required=True)
    snapshot_parser.add_argument("--output", required=True)
    prepare_parser = commands.add_parser("prepare", help="Derive the exact registered leaves and prepare a new full review")
    prepare_parser.add_argument("--source", required=True)
    prepare_parser.add_argument("--plan", required=True)
    for sub in (prepare_parser, commands.add_parser("verify"), commands.add_parser("surface-jobs")):
        sub.add_argument("--run", required=True)
        sub.add_argument("--plan-sha256", required=True)
    args = parser.parse_args()
    if args.command == "source-snapshot":
        result = source_snapshot(args.source, args.output)
    elif args.command == "prepare":
        result = prepare(args.source, args.run, args.plan, args.plan_sha256)
    elif args.command == "surface-jobs":
        result = surface_jobs(args.run, args.plan_sha256)
    else:
        state, _, data, _ = verified_revision(args.run, args.plan_sha256)
        result = {"revision_id": data["registered_revision_plan"]["revision_id"], "integrity_verified": True,
                  "source_review_status": state["source_verdict"]["status"], "models_called": 0,
                  "semantic_approval_by_code": False}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
