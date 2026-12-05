"""The single registered context04_r1 -> context04_r2 life-date derivation.

No model calls or receipt creation. The frozen r1 helper remains untouched;
complete failed outputs and provenance are copied byte-for-byte. Only existing
life-history time strings may change. A new independent full 64-check first
audit must pass before author tasks are released. Local hashes/receipts are
integrity and operator declarations, not provider authentication.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from . import context04_integrity_revision as r1

c, construction, require = r1.c, r1.construction, r1.require
FROZEN_R1_SHA256 = "c42678cbade6e30da13f4d34ecc1fe5a78853a1a3d539fc4c8916c8e67ac0a51"
REVISION_ID = "context04_r2"
PLAN_KIND = "context04_r1_r2_registered_time_revision_v1"
SNAPSHOT_KIND = "context04_r1_complete_source_snapshot_v1"


def code_artifacts():
    require(c.sha(r1.__file__) == FROZEN_R1_SHA256, "The registered r1 helper must remain frozen")
    return r1.code_artifacts() | {"followup_revision": {"path": str(Path(__file__).resolve()), "sha256": c.sha(__file__)}}


def prelanguage(run, source=False):
    r1.no_links(run)
    construction.guard(run)
    require(not (run / r1.HANDOFF).exists(), "Preserve existing author authorization")
    for path in run.rglob("*"):
        name = path.relative_to(run).as_posix()
        if not path.is_file() or name.startswith("source_snapshot/"):
            continue
        if name.startswith("jobs/"):
            require(name in ({r1.REVIEW_JOB, r1.DIAG_JOB} if source else {r1.REVIEW_JOB}), "Non-review work exists")
        if name.startswith("raw_"):
            require(name in {r1.REVIEW_OUTPUT, r1.REVIEW_RECEIPT}, "Additional actual model output exists")
        require(not name.startswith("public/") and not (set(path.relative_to(run).parts) &
                {"predictions", "readers", "inference", "discovery", "scores", "scoring"}), "Language/reader work exists")


def audit_verdict(out, data, job, hashes, task):
    """Read-only compatibility view; never serialize a replacement first output."""
    view = dict(out)
    for key in ("audit_execution", "coverage_summary"):
        if key in view:
            require(isinstance(view.pop(key), dict), "Supplemental telemetry must be an object")
    world = dict(view["world_review"])
    if "reviewed_truth_field_count" in world:
        count = world.pop("reviewed_truth_field_count")
        require(type(count) is int and count == sum(len(v) for v in data["blueprint"]["profiles_at_query"].values()) == 140,
                "Supplemental truth coverage differs")
    if "reviewed_history_event_ids" in world:
        actual = {e["event_id"] for h in data["blueprint"]["life_histories"] for e in h["events"]}
        require(construction.ids(world.pop("reviewed_history_event_ids"), "reviewed history events") == actual,
                "Supplemental history coverage differs from the actual blueprint")
    view["world_review"] = world
    return r1.audit_verdict(view, data["protocol"], data["blueprint"], data["episode_plan"], job["packets"], hashes, task)


def read_audit(run, art, data, job, prior_ids):
    paths = {"review_job": run / r1.REVIEW_JOB, "review_output": run / r1.REVIEW_OUTPUT,
             "review_receipt": run / r1.REVIEW_RECEIPT, "review_preparation": run / r1.REVIEW_PREPARATION}
    extra, actual = construction.snapshot(paths)
    require(actual["review_job"] == job and actual["review_preparation"]["job_sha256"] == extra["review_job"]["sha256"] and
            actual["review_preparation"]["input_hashes"] == construction.hashes(art), "Actual first review/preparation binding differs")
    reviewer = construction.execution(extra, actual, "review_job", "review_output", "review_receipt", r1.REVIEW_ROLE)
    receipt = actual["review_receipt"]
    require(reviewer not in prior_ids and r1.location(receipt["input_path"]) == paths["review_job"] and
            r1.location(receipt["output_path"]) == paths["review_output"], "Actual review independence/paths differ")
    verdict = audit_verdict(actual["review_output"], data, job, construction.hashes(art),
                            {**extra["review_job"], "bytes": len((run / r1.REVIEW_JOB).read_bytes())})
    construction.unchanged(extra)
    return extra, actual, reviewer, verdict


def source_state(source, source_plan_sha):
    code_artifacts()
    prelanguage(source, source=True)
    raw = r1.tree_bytes(source)
    ancestors, art, data, job = r1.verified_revision(source, source_plan_sha)
    require(data["registered_revision_plan"]["revision_id"] == "context04_r1", "Only the registered r1 source is accepted")
    extra, actual, reviewer, verdict = read_audit(source, art, data, job, ancestors["prior_execution_ids"])
    require(verdict["status"] == "failed" and not verdict["all_passed"] and verdict["unique_blocking_issues"],
            "This follow-up requires r1's complete actual failed audit with its blocking issues")
    for name in (r1.FIRST_OUTPUT, r1.FIRST_RECEIPT):
        require(name in raw, "Retain r1's actual first-output and receipt anchors")
    output_anchor, receipt_anchor = (json.loads(raw[k]) for k in (r1.FIRST_OUTPUT, r1.FIRST_RECEIPT))
    require(output_anchor["registered_plan_sha256"] == receipt_anchor["registered_plan_sha256"] == source_plan_sha and
            output_anchor["review_job_sha256"] == extra["review_job"]["sha256"] and
            output_anchor["review_output_sha256"] == extra["review_output"]["sha256"] and
            output_anchor["revision_manifest_sha256"] == r1.digest(raw[r1.MANIFEST]) and
            receipt_anchor["first_output_anchor_sha256"] == r1.digest(raw[r1.FIRST_OUTPUT]) and
            receipt_anchor["review_receipt_sha256"] == extra["review_receipt"]["sha256"], "r1 first-output/receipt anchors changed")
    prior = set(ancestors["prior_execution_ids"]) | {reviewer}
    evidence = {"source_review": actual["review_output"]}
    diagnosis = None
    paths = {"diagnostic_job": source / r1.DIAG_JOB, "diagnostic_output": source / r1.DIAG_OUTPUT,
             "diagnostic_receipt": source / r1.DIAG_RECEIPT}
    if any(p.exists() for p in paths.values()):
        require(all(p.is_file() for p in paths.values()), "Finish the actual source diagnosis before closing the source snapshot")
        da, dd = construction.snapshot(paths)
        examiner = construction.execution(da, dd, "diagnostic_job", "diagnostic_output", "diagnostic_receipt", r1.DIAG_ROLE)
        require(examiner not in prior and dd["diagnostic_job"]["source_artifacts"]["blueprint_sha256"] == art["blueprint"]["sha256"] and
                dd["diagnostic_job"]["source_artifacts"]["episode_plan_sha256"] == art["episode_plan"]["sha256"],
                "Source diagnosis independence or full-file bindings differ")
        report = dd["diagnostic_output"]
        require(report.get("scope") == "bounded diagnosis" and isinstance(report.get("findings"), list) and report["findings"] and
                all(x.get("classification") in ("contradiction", "underdetermined", "no_contradiction") and
                    construction.text(x.get("reason")) for x in report["findings"]), "Invalid bounded time diagnosis")
        diagnosis = {"artifacts": construction.hashes(da), "execution_id": examiner, "role": r1.DIAG_ROLE,
                     "scope": report["scope"], "classifications": [x["classification"] for x in report["findings"]]}
        evidence["bounded_diagnostic"] = report
        prior.add(examiner)
        construction.unchanged(da)
    require(r1.inventory(r1.tree_bytes(source)) == r1.inventory(raw), "r1 changed during source collection")
    return {"raw": raw, "artifacts": art, "data": data, "source_plan_sha256": source_plan_sha,
            "source_verdict": verdict, "source_review": {"artifacts": construction.hashes(extra), "execution_id": reviewer,
            "role": r1.REVIEW_ROLE, "status": verdict["status"], "all_passed": verdict["all_passed"]},
            "bounded_diagnostic": diagnosis, "evidence": evidence, "prior_execution_ids": sorted(prior)}


def snapshot_value(source, state, timestamp):
    return r1.snapshot_value(source, state, timestamp) | {"snapshot_kind": SNAPSHOT_KIND,
            "source_revision_id": "context04_r1", "source_plan_sha256": state["source_plan_sha256"],
            "prepared_by_code_sha256": c.sha(__file__)}


def source_snapshot(source, source_plan_sha, output):
    source, output = r1.location(source), r1.location(output)
    require(r1.disjoint(source, output), "Snapshot must be outside r1")
    state = source_state(source, source_plan_sha)
    r1.write_bytes(output, r1.encoded(snapshot_value(source, state, datetime.now(timezone.utc).isoformat())))
    return {"snapshot": str(output), "sha256": c.sha(output), "models_called": 0, "surface_authorization": False}


def time_replacements(plan):
    rows = r1.replacement_rows(plan)
    require(all(row["file"] == r1.WORLD and re.fullmatch(r"/life_histories/\d+/events/\d+/time", row["path"]) for row in rows),
            "r1 -> r2 may change only existing life-history time strings; all other fields/files stay unchanged")
    return rows


def registered_plan(source, run, path, sha, state):
    path = r1.location(path)
    require(r1.disjoint(source, path) and r1.disjoint(run, path), "Register the plan outside both runs")
    raw = path.read_bytes()
    require(re.fullmatch(r"[0-9a-f]{64}", sha or "") and r1.digest(raw) == sha, "Root-registered plan SHA differs")
    plan = json.loads(raw)
    require(set(plan) == {"plan_kind", "revision_id", "registered_by", "registration_stage", "registered_at_host_utc",
            "source_root", "source_plan_sha256", "destination_run", "source_snapshot", "source_input_hashes", "source_review",
            "bounded_diagnostic", "decision", "replacements"} and plan["plan_kind"] == PLAN_KIND and
            plan["revision_id"] == REVISION_ID and plan["registered_by"] == "root" and
            plan["registration_stage"] == "after_complete_source_review_before_deterministic_derivation" and
            plan["source_root"] == str(source) and plan["source_plan_sha256"] == state["source_plan_sha256"] and
            plan["destination_run"] == str(run) and Path(plan["destination_run"]).is_absolute(), "Invalid single r1 -> r2 registration")
    ref = plan["source_snapshot"]
    require(set(ref) == {"path", "sha256"}, "Register the complete external source snapshot")
    snap_path = r1.location(ref["path"])
    require(r1.disjoint(source, snap_path) and r1.disjoint(run, snap_path) and snap_path != path, "Snapshot must be separate and external")
    snap_raw = snap_path.read_bytes(); snap = json.loads(snap_raw)
    require(r1.digest(snap_raw) == ref["sha256"] and snap_raw == r1.encoded(snapshot_value(source, state, snap["created_at_host_utc"])) and
            all(plan[k] == snap[k] for k in ("source_input_hashes", "source_review", "bounded_diagnostic")),
            "r1 inputs/failed audit/diagnosis differ from the preregistered complete snapshot")
    require(r1.stamp(snap["created_at_host_utc"]) <= r1.stamp(plan["registered_at_host_utc"]) <= datetime.now(timezone.utc),
            "Snapshot must precede the concrete root plan")
    decision = plan["decision"]
    require(set(decision) == {"basis", "reason", "disagreement", "no_method_predictions_used", "preserve_source_verdict"} and
            decision["basis"] in ("source_review", "bounded_diagnostic") and construction.text(decision["reason"]) and
            isinstance(decision["disagreement"], str) and decision["no_method_predictions_used"] is True and
            decision["preserve_source_verdict"] is True, "Record the concrete root decision without changing the failed verdict")
    for row in time_replacements(plan):
        used = set()
        for ref in row["evidence"]:
            require(set(ref) == {"artifact", "path", "quote"} and ref["artifact"] in state["evidence"] and
                    construction.text(ref["quote"]) and r1.pointer(state["evidence"][ref["artifact"]], ref["path"])[2] == ref["quote"],
                    "Register exact actual evidence for each time leaf")
            if ref["artifact"] == "bounded_diagnostic":
                match = re.fullmatch(r"/findings/(0|[1-9]\d*)/(?:reason|evidence/(?:0|[1-9]\d*)/quote)", ref["path"])
                require(match and state["evidence"][ref["artifact"]]["findings"][int(match[1])]["classification"] in
                        ("contradiction", "underdetermined"), "A no_contradiction finding cannot authorize revision")
            used.add(ref["artifact"])
        require(decision["basis"] in used, "Each leaf must cite the decision basis")
    return plan, raw, snap_raw


def derive(raw, plan):
    time_replacements(plan)
    files, diff, structure = r1.derive(raw, plan)
    require(all(value == raw[name] for name, value in files.items() if name != r1.WORLD), "Only blueprint time leaves may change")
    return files, diff, structure


def manifest_value(source, run, state, path, sha, files, diff, timestamp):
    return r1.manifest_value(source, run, state, path, sha, files, diff, timestamp) | {
        "registration_kind": "context04_r1_r2_deterministic_time_derivation_v1", "source_revision_id": "context04_r1",
        "source_plan_sha256": state["source_plan_sha256"], "code_artifacts": code_artifacts()}


def review_job_value(run, state, art, data, structure):
    job = r1.review_job_value(run, state, art, data, structure)
    job["prepared_by_code_sha256"] = c.sha(__file__)
    job["instructions"].append(
        "这是context04_r1真实失败后的context04_r2时间派生；重新核读全部20人/140真值/64情境/320许可，八项64检查不减。"
        "指定output_path必须保存与output_schema一致的EXACT core JSON：不得新增audit_execution、coverage_summary、"
        "task_input、时钟表或其他metadata；遥测、操作说明与额外覆盖记录只在最后聊天回复中说明。"
        "world_review只用schema四键，packet_results只用schema五键，issue只用schema四键；"
        "生活史问题可在source_ids引用蓝图实际event_id，具体事实和时间证据写在已有evidence/reason中。"
        "必须保存第一份完整结论，failed也保留；不修改数据，不写receipt。")
    return job


def preparation_value(run, job, art):
    return r1.preparation_value(run, job, art) | {"prepared_by_code_sha256": c.sha(__file__)}


def prepare(source, source_plan_sha, run, path, sha):
    source, run, path = r1.location(source), r1.location(run), r1.location(path)
    require(r1.disjoint(source, run) and not run.exists(), "Use the uniquely registered, never-created r2 directory")
    state = source_state(source, source_plan_sha)
    plan, plan_raw, snap_raw = registered_plan(source, run, path, sha, state)
    files, diff, structure = derive(state["raw"], plan)
    manifest = manifest_value(source, run, state, path, sha, files, diff, datetime.now(timezone.utc).isoformat())
    run.mkdir(parents=True, exist_ok=False)
    for name, raw in state["raw"].items(): r1.write_bytes(run / "source_snapshot" / name, raw)
    for name, raw in files.items(): r1.write_bytes(run / name, raw)
    r1.write_bytes(run / r1.REGISTERED_PLAN, plan_raw)
    r1.write_bytes(run / r1.REGISTERED_SNAPSHOT, snap_raw)
    c.write(run / r1.DIFF, diff); c.write(run / r1.MANIFEST, manifest)
    art, data = r1.input_artifacts(run)
    job = review_job_value(run, state, art, data, structure)
    c.write(run / r1.REVIEW_JOB, job); c.write(run / r1.REVIEW_PREPARATION, preparation_value(run, job, art))
    verified_revision(run, sha)
    return {"run": str(run), "revision_id": REVISION_ID, "changed_leaf_count": len(plan["replacements"]),
            "job": str(run / r1.REVIEW_JOB), "job_sha256": c.sha(run / r1.REVIEW_JOB),
            "prior_execution_ids": state["prior_execution_ids"], "models_called": 0, "surface_authorization": False}


def verified_revision(run, sha):
    run = r1.location(run); r1.no_links(run)
    manifest = c.read(run / r1.MANIFEST)
    require(manifest["registered_plan_sha256"] == sha and manifest["code_artifacts"] == code_artifacts(), "r2 plan/code changed")
    source = r1.location(manifest["source_root"]); path = r1.location(manifest["external_plan_path"])
    require(r1.disjoint(source, run), "r1/r2 directories overlap")
    state = source_state(source, manifest["source_plan_sha256"])
    plan, plan_raw, snap_raw = registered_plan(source, run, path, sha, state)
    files, diff, structure = derive(state["raw"], plan)
    require(r1.inventory(r1.tree_bytes(run / "source_snapshot")) == r1.inventory(state["raw"]), "Complete r1 snapshot changed")
    expected = manifest_value(source, run, state, path, sha, files, diff, manifest["created_at_host_utc"])
    require((run / r1.MANIFEST).read_bytes() == r1.encoded(expected) and (run / r1.DIFF).read_bytes() == r1.encoded(diff) and
            (run / r1.REGISTERED_PLAN).read_bytes() == plan_raw and (run / r1.REGISTERED_SNAPSHOT).read_bytes() == snap_raw,
            "r2 registration or exact differences changed")
    require(all((run / name).read_bytes() == raw for name, raw in files.items()), "Derived/copied bytes changed")
    require(not list((run / "private/world").rglob("*.receipt.json")) and not (run / "jobs/world.json").exists() and
            not (run / "jobs/packet_planning").exists(), "Derived bytes cannot claim fresh world/planner jobs or receipts")
    art, data = r1.input_artifacts(run); job = review_job_value(run, state, art, data, structure)
    require((run / r1.REVIEW_JOB).read_bytes() == r1.encoded(job) and
            (run / r1.REVIEW_PREPARATION).read_bytes() == r1.encoded(preparation_value(run, job, art)), "First r2 review job/anchor changed")
    return state, art, data, job


def surface_jobs(run, sha):
    run = r1.location(run); prelanguage(run)
    state, art, data, job = verified_revision(run, sha)
    require((run / r1.REVIEW_OUTPUT).is_file(), "A real first complete r2 audit is required")
    seal = {"revision_id": REVISION_ID, "registered_plan_sha256": sha, "review_job_sha256": c.sha(run / r1.REVIEW_JOB),
            "review_output_sha256": c.sha(run / r1.REVIEW_OUTPUT), "revision_manifest_sha256": c.sha(run / r1.MANIFEST),
            "prepared_by_code_sha256": c.sha(__file__), "capture": "first observed output, before receipt availability"}
    sp = run / r1.FIRST_OUTPUT
    if not sp.exists(): c.write(sp, seal)
    require(sp.read_bytes() == r1.encoded(seal), "First r2 output changed; no replacement retry")
    require((run / r1.REVIEW_RECEIPT).is_file(), "First output is sealed; its actual receipt is still required")
    receipt_seal = {"first_output_anchor_sha256": c.sha(sp), "review_receipt_sha256": c.sha(run / r1.REVIEW_RECEIPT)}
    rp = run / r1.FIRST_RECEIPT
    if not rp.exists(): c.write(rp, receipt_seal)
    require(rp.read_bytes() == r1.encoded(receipt_seal), "First r2 receipt changed; no replacement retry")
    try:
        extra, _, reviewer, verdict = read_audit(run, art, data, job, state["prior_execution_ids"])
        require(extra["review_output"]["sha256"] == seal["review_output_sha256"] and
                extra["review_receipt"]["sha256"] == receipt_seal["review_receipt_sha256"], "Audit bytes changed during capture")
        require(verdict["all_passed"], "First r2 audit failed; preserve it and release no authors")
    except (ValueError, KeyError, TypeError) as exc:
        fp = run / "reports/surface_gate_failure.json"
        if not fp.exists(): c.write(fp, {"revision_id": REVISION_ID, "error": str(exc), "first_output_anchor": seal,
                                        "first_receipt_anchor": receipt_seal, "surface_authorization": False, "models_called": 0})
        raise
    art.update(extra)
    art.update({"first_output_anchor": {"path": str(sp), "sha256": c.sha(sp)},
                "first_receipt_anchor": {"path": str(rp), "sha256": c.sha(rp)}})
    construction.unchanged(art)
    authors = []
    for n, packet in enumerate(job["packets"], 1):
        packet_raw = (run / r1.PACKETS[n - 1]).read_bytes()
        packet_sha = r1.digest(packet_raw)
        require(packet_sha == art[f"packet_{n:02d}"]["sha256"] and json.loads(packet_raw) == packet, "Reviewed packet changed")
        path = construction._author_job(run, n, packet, packet_sha); author = c.read(path)
        require(r1.encoded(author["packet"]) == r1.encoded(packet) and author["packet_sha256"] == packet_sha,
                "Author packet differs from exact audited bytes/content")
        art[f"author_job_{n:02d}"] = {"path": str(path), "sha256": c.sha(path)}
        authors.append({"packet_id": packet["packet_id"], "packet_sha256": packet_sha, "author_job": str(path),
                        "author_job_sha256": c.sha(path), "output_path": author["output_path"]})
    verified_revision(run, sha); construction.unchanged(art)
    c.write(run / r1.HANDOFF, {"job_type": "verified_context04_r2_surface_handoff", "revision_id": REVISION_ID,
            "input_artifacts": art, "input_hashes": construction.hashes(art), "registered_plan_sha256": sha,
            "prepared_by_code_sha256": c.sha(__file__), "reviewer_execution_id": reviewer,
            "first_output_anchor": seal, "first_receipt_anchor": receipt_seal, "authors": authors,
            "reviewed_packet_checks": 64, "models_called": 0, "surface_authorization": True, "semantic_approval_by_code": False,
            "dispatch_contract": "Eight fresh isolated authors, one exact author_job each; preserve every first output and actual receipt."})
    return {"manifest": str(run / r1.HANDOFF), "author_jobs": [a["author_job"] for a in authors],
            "models_called": 0, "surface_authorization": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    snap = commands.add_parser("source-snapshot"); snap.add_argument("--output", required=True)
    prep = commands.add_parser("prepare"); prep.add_argument("--plan", required=True)
    for sub in (snap, prep):
        sub.add_argument("--source", required=True); sub.add_argument("--source-plan-sha256", required=True)
    for sub in (prep, commands.add_parser("verify"), commands.add_parser("surface-jobs")):
        sub.add_argument("--run", required=True); sub.add_argument("--plan-sha256", required=True)
    args = parser.parse_args()
    if args.command == "source-snapshot": result = source_snapshot(args.source, args.source_plan_sha256, args.output)
    elif args.command == "prepare": result = prepare(args.source, args.source_plan_sha256, args.run, args.plan, args.plan_sha256)
    elif args.command == "surface-jobs": result = surface_jobs(args.run, args.plan_sha256)
    else:
        verified_revision(args.run, args.plan_sha256)
        result = {"revision_id": REVISION_ID, "integrity_verified": True, "semantic_approval_by_code": False, "models_called": 0}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
