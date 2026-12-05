#!/usr/bin/env python3
"""Prepare and retain the natural-context development experiment.

This module never generates language, calls a model, or certifies entailment.
Public auditors and readers must execute separately. Their first outputs and
caller-declared receipts are retained even when structural validation fails.
No old frozen corpus or method module is changed by this implementation.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
from datetime import datetime, timezone
import json
from pathlib import Path

import jsonschema

try:
    from . import experiment_io as e
    from . import pilot
    from . import support_pipeline as p
except ImportError:
    import experiment_io as e
    import pilot
    import support_pipeline as p


VIEW = "Full"
DIAGNOSTIC_VIEW = "EvidenceOnly"
INITIAL_ARMS = (("direct", "final"), ("free_clues", "clues"),
                ("cluelink_v3", "clues"))
READING_POLICY = (
    "可以用正常文件或程序工具辅助阅读、搜索和核对本任务包中的文字，"
    "不得读取包外材料、隐藏答案、其他方法输出或调用额外模型；"
    "工具搜索不是额外证据。所有方法适用同一阅读规则。"
)


def _run_path(run, path):
    run = Path(run).resolve()
    candidate = Path(path)
    if candidate.is_absolute():
        candidate = candidate.resolve()
    else:
        from_cwd = candidate.resolve()
        try:
            from_cwd.relative_to(run)
            candidate = from_cwd
        except ValueError:
            candidate = (run / candidate).resolve()
    candidate.relative_to(run)
    return candidate


def _rel(run, path):
    return str(_run_path(run, path).relative_to(Path(run).resolve()))


def load_protocol(run):
    proto = p.protocol(run)
    targets = proto["target_ids"]
    if not targets or len(targets) != len(set(targets)):
        raise ValueError("Registered targets must be present and distinct")
    for value in [proto["circle_id"], *proto["actor_ids"], *targets]:
        p.safe_id(value)
    if len(proto["actor_ids"]) != len(set(proto["actor_ids"])) or not set(targets) <= set(proto["actor_ids"]):
        raise ValueError("Invalid registered actor/target set")
    if not set(proto.get("dynamic_attribute_stratum", [])) <= set(proto["fields"]):
        raise ValueError("Dynamic stratum contains unregistered fields")
    return proto


def load_method(run):
    folder = Path(run) / "method"
    manifest = p.read(folder / "freeze.json")
    if p.sha(folder / "runtime.json") != manifest["runtime_sha256"]:
        raise ValueError("Frozen method runtime changed")
    runtime = p.read(folder / "runtime.json")
    jsonschema.Draft202012Validator.check_schema(runtime["candidate_schema"])
    if runtime["comparison_registration"].get("extra_chunk_calls_allowed_in_this_version") is not False:
        raise ValueError("This runtime supports the registered two-stage design only")
    return runtime


def archive_path(run):
    return Path(run) / "public/archive.json"


def load_archive(run):
    proto = load_protocol(run)
    archive = p.read(archive_path(run))
    p.strict_archive(archive)
    if set(archive) != {"circle_id", "fictional", "archive_start", "query_time", "actors", "records"}:
        raise ValueError("Archive contains unexpected/nonpublic top-level fields")
    if archive.get("fictional") is not True:
        raise ValueError("This experiment requires an explicitly fictional archive")
    for key in ("circle_id", "archive_start", "query_time"):
        if archive[key] != proto[key]:
            raise ValueError("Archive/protocol mismatch: " + key)
    if {a["actor_id"] for a in archive["actors"]} != set(proto["actor_ids"]):
        raise ValueError("Archive must contain exactly the registered actors")
    counts = Counter(r["record_type"] for r in archive["records"])
    actual = {"actors": len(archive["actors"]), "total_records": len(archive["records"]),
              "total_posts": counts["post"], "total_comments": counts["comment"]}
    for key, value in actual.items():
        if key in proto["generation"] and proto["generation"][key] != value:
            raise ValueError(f"Registered {key} differs: {value}")
    return archive


def dossier(archive, target, *, view=VIEW, selected=None):
    if target not in {a["actor_id"] for a in archive["actors"]}:
        raise ValueError("Unknown target")
    records = [copy.deepcopy(r) for r in archive["records"]
               if selected is None or r["record_id"] in selected]
    return {"circle_id": archive["circle_id"], "view": view, "target_id": target,
            "archive_start": archive["archive_start"], "query_time": archive["query_time"],
            "people": copy.deepcopy(archive["actors"]), "records": records,
            "missing_ancestors": {},
            "scope_note": "Only the records shown in this packet are evidence."}


def build_audits(run):
    run = Path(run); p.unfrozen(run)
    proto = load_protocol(run); archive = load_archive(run); load_method(run)
    instructions = p.AUDIT_INSTRUCTIONS + [
        "本轮是固定20账号的完整公开档案Full，不使用旧S0/S1/S2筛选。所有目标的Full文字相同；你只审核本任务指定目标的七项，不能读其他审核结果。",
        "全实验固定四目标×七字段共28项；四项动态属性另行描述，不能因此忽略出生年、成长地或最高已完成学历。精确含义以给定字段定义为准。",
        "主动寻找公开的替代解释：同名不同人、同类不同次活动、客户与雇主、计划与实际、历史与当前、最近提及与最近开始。字段reason应说明关键替代解释能否由原文排除；不能凭作者意图补前提。",
        "若尚有相容而不同的精确值，应保留歧义或较粗支持，不能为完成支持配额宣称充分。逐个最小支持集给出真实引文及删去每条来源后失去的前提；也检查单条捷径。",
        "difficulty字段只描述精确值的可回答难度：status不是supported时，difficulty必须为not_answerable；粗粒度事实可以直接得到，但不因此把该精确问题标成direct。",
        READING_POLICY,
    ]
    paths = []
    for target in proto["target_ids"]:
        view = dossier(archive, target)
        p.write(run / "views" / target / f"{VIEW}.json", view)
        path = run / "jobs/public_audit" / f"{target}_{VIEW}.json"
        p.write(path, {"job_type": "public_support_audit", "instructions": instructions,
                       "field_definitions": proto["field_definitions"], "dossier": view,
                       "output_schema": p.audit_schema(target, VIEW),
                       "protocol_sha256": p.sha(run / "protocol.json"),
                       "archive_sha256": p.sha(archive_path(run))})
        paths.append(str(path))
    return {"status": "prepared_no_model_called", "jobs": paths}


def _input_bindings(run):
    return {"protocol_sha256": p.sha(Path(run) / "protocol.json"),
            "archive_sha256": p.sha(archive_path(run)),
            "method_runtime_sha256": p.sha(Path(run) / "method/runtime.json"),
            "method_freeze_sha256": p.sha(Path(run) / "method/freeze.json")}


def reader_packet(run, views, arm, stage, intermediate=None):
    proto = load_protocol(run); runtime = load_method(run)
    if not views or any(v["records"] != views[0]["records"] or v["people"] != views[0]["people"]
                        for v in views):
        raise ValueError("A batch may contain only identical visible materials")
    if len({v["view"] for v in views}) != 1:
        raise ValueError("Cannot mix observation views")
    targets = [v["target_id"] for v in views]
    if len(targets) != len(set(targets)) or not set(targets) <= set(proto["target_ids"]):
        raise ValueError("Invalid reader targets")
    final_schema = e.response_schema(proto["fields"], targets)
    instructions = [runtime["common_final_prompt"], READING_POLICY]
    schema = copy.deepcopy(final_schema)
    if stage == "clues":
        if arm == "cluelink_v3":
            instructions = [runtime["stage1_prompt"], READING_POLICY]
            schema = copy.deepcopy(runtime["candidate_schema"])
        elif arm == "free_clues":
            instructions = [runtime["free_stage1_prompt"], READING_POLICY]
            schema = {"results": [{"target_id": t, "clues": "free prose/list with source IDs"} for t in targets]}
        else:
            raise ValueError("Unsupported extraction arm")
    elif stage == "final":
        if arm == "cluelink_v3":
            instructions.append(runtime["stage2_prompt"])
        elif arm == "free_clues":
            instructions.append(runtime["free_stage2_prompt"])
        elif arm == "answer_revision":
            instructions.append(runtime["revision_stage2_prompt"])
        elif arm != "direct":
            raise ValueError("Unsupported final arm")
    else:
        raise ValueError("Unknown stage")
    packet = {"job_type": "isolated_reader", "arm": arm, "stage": stage,
              "circle_id": proto["circle_id"], "view": views[0]["view"],
              "target_ids": targets, "field_definitions": proto["field_definitions"],
              "archive_start": proto["archive_start"], "query_time": proto["query_time"],
              "people": copy.deepcopy(views[0]["people"]), "records": copy.deepcopy(views[0]["records"]),
              "instructions": instructions, "output_schema": schema,
              "input_bindings": _input_bindings(run),
              "configuration": proto["execution"],
              "execution_requires": "Verify the data freeze before executing this prepared reader job.",
              "input_policy": "Only this packet's public text is evidence; no author plan, support labels or hidden answers are supplied."}
    if stage == "clues":
        packet["final_answer_schema_unchanged"] = final_schema
    if intermediate is not None:
        packet["intermediate"] = copy.deepcopy(intermediate)
    return packet


def build_readers(run):
    run = Path(run); p.unfrozen(run)
    proto = load_protocol(run); archive = load_archive(run)
    views = [dossier(archive, t) for t in proto["target_ids"]]
    paths = []
    for arm, stage in INITIAL_ARMS:
        path = run / "jobs/readers" / f'{proto["circle_id"]}__{VIEW}__{arm}__{stage}.json'
        p.write(path, reader_packet(run, views, arm, stage)); paths.append(str(path))
    return {"status": "prepared_no_model_called", "jobs": paths,
            "logical_stages": proto["method"]["logical_stages"],
            "actual_fresh_stages_if_direct_reused": proto["method"]["actual_fresh_stages_if_direct_reused"]}


def validate_candidates(job, output):
    jsonschema.validate(output, job["output_schema"])
    records = {r["record_id"]: r for r in job["records"]}
    people = {a["actor_id"] for a in job["people"]}
    facts = output["facts"]
    fact_ids = [f["fact_id"] for f in facts]
    binding_ids = [b["binding_id"] for b in output["bindings"]]
    if any(not s.strip() for s in fact_ids + binding_ids):
        raise ValueError("Empty fact/binding ID")
    if len(fact_ids) != len(set(fact_ids)) or len(binding_ids) != len(set(binding_ids)):
        raise ValueError("Duplicate fact/binding ID")
    for fact in facts:
        source = records.get(fact["source_id"])
        if source is None:
            raise ValueError("Candidate source outside visible material")
        if not fact["quote"].strip() or fact["quote"] not in source["text"]:
            raise ValueError("Candidate quote not verbatim in cited source")
        if fact["speaker_account_id"] != source["author_id"]:
            raise ValueError("Candidate speaker differs from cited record author")
        if fact["subject_account_id"] is not None and fact["subject_account_id"] not in people:
            raise ValueError("Candidate subject is not a public account ID")
    for binding in output["bindings"]:
        if not set(binding["basis_fact_ids"]) <= set(fact_ids):
            raise ValueError("Binding refers to a missing emitted fact")
    return True


def validate_output(job, output):
    if job["job_type"] == "public_support_audit":
        return p.validate_audit(output, job["dossier"])
    if job["job_type"] != "isolated_reader":
        raise ValueError("Unsupported job type")
    if job["arm"] == "cluelink_v3" and job["stage"] == "clues":
        return validate_candidates(job, output)
    e.validate_output(job, output)
    if job["stage"] == "clues" and any(not isinstance(r["clues"], (str, list)) for r in output["results"]):
        raise ValueError("Free clues must be actual prose or a list")
    return True


def _audit_path(run, target):
    return Path(run) / "audits" / (p.safe_id(target) + ".json")


def _accepted_path(run, job_path, job):
    if job["job_type"] == "public_support_audit":
        return _audit_path(run, job["dossier"]["target_id"])
    return Path(run) / "responses" / (Path(job_path).stem + ".json")


def _assert_job_bound(run, job_path):
    manifest = verify(run)
    name = _rel(run, job_path)
    if name in manifest["files"]:
        return
    binding_path = Path(run) / "job_registrations" / (Path(job_path).stem + ".json")
    binding = p.read(binding_path)
    if binding["job_path"] != name or binding["job_sha256"] != p.sha(job_path):
        raise ValueError("Derived reader job changed or not registered")
    if binding["data_freeze_sha256"] != p.sha(Path(run) / "freeze_manifest.json"):
        raise ValueError("Derived job belongs to another data freeze")
    parent = _run_path(run, binding["parent_job_path"])
    if binding["parent_job_path"] not in manifest["files"] or p.sha(parent) != binding["parent_job_sha256"]:
        raise ValueError("Derived job parent is not a frozen initial job")


def record_output(run, job_path, output_path, receipt_path):
    """Preserve exact bytes first; never repairs a response or changes an answer."""
    run = Path(run); job_path = _run_path(run, job_path); job = p.read(job_path)
    if job["job_type"] == "public_support_audit":
        p.unfrozen(run)
        target = job["dossier"]["target_id"]
        expected = run / "jobs/public_audit" / f"{target}_{VIEW}.json"
        if job_path.resolve() != expected.resolve():
            raise ValueError("Unexpected audit job path")
        if job.get("protocol_sha256") != p.sha(run / "protocol.json") or job.get("archive_sha256") != p.sha(archive_path(run)):
            raise ValueError("Audit inputs changed after preparation")
    else:
        _assert_job_bound(run, job_path)
    folder = run / "raw_outputs" / job_path.stem / p.sha(output_path)
    raw = p.copy_exact(output_path, folder / "output.json")
    p.copy_exact(receipt_path, folder / "receipt.json")
    errors = []
    try:
        pilot.receipt_for(job_path, raw, folder / "receipt.json")
        validate_output(job, p.read(raw))
    except (ValueError, KeyError, TypeError, jsonschema.ValidationError) as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
    report = {"structurally_valid": not errors, "semantic_correctness": "not assessed",
              "errors": errors, "job_sha256": p.sha(job_path), "output_sha256": p.sha(raw),
              "original_output_retained": True, "automatic_answer_repair": False}
    p.write(folder / "validation.json", report)
    if errors:
        return {"status": "invalid_original_retained", "raw_output": str(raw), **report}
    dest = _accepted_path(run, job_path, job)
    p.copy_exact(raw, dest)
    p.copy_exact(folder / "receipt.json", dest.with_suffix(".receipt.json"))
    p.copy_exact(folder / "validation.json", dest.with_suffix(".validation.json"))
    return {"status": "actual_output_registered", "output": str(dest), **report}


def load_audits(run):
    proto = load_protocol(run); archive = load_archive(run)
    result = {}; executions = []
    for target in proto["target_ids"]:
        job_path = Path(run) / "jobs/public_audit" / f"{target}_{VIEW}.json"
        path = _audit_path(run, target); obj = p.read(path)
        expected = dossier(archive, target)
        if p.read(job_path)["dossier"] != expected:
            raise ValueError("Audit dossier differs from the current full archive")
        p.validate_audit(obj, expected)
        receipt = pilot.receipt_for(job_path, path, path.with_suffix(".receipt.json"))
        executions.append(receipt["execution_id"]); result[target] = obj
    if len(executions) != len(set(executions)):
        raise ValueError("Public support auditors must be distinct fresh executions")
    return result


def build_evidence_diagnostics(run):
    run = Path(run); p.unfrozen(run)
    proto = load_protocol(run); archive = load_archive(run); audits = load_audits(run)
    every = {r["record_id"]: r for r in archive["records"]}
    metadata = {"selection_rule": "Union of every exact-supported field's actual support sets; expand to complete original root threads and ancestors.",
                "scope": "Separate evidence-availability diagnostic, not a main method arm.",
                "audit_labels_and_answers_in_reader_packets": False, "targets": {}}
    paths = []
    for target in proto["target_ids"]:
        seeds = {rid for row in audits[target]["fields"].values() if row["status"] == "supported"
                 for witness in row["support_sets"] for rid in witness["source_ids"]}
        roots = {every[rid]["post_id"] for rid in seeds}
        selected = {rid for rid, record in every.items() if record["post_id"] in roots}
        for rid in tuple(selected):
            current = every[rid]
            while current["parent_record_id"] is not None:
                parent = current["parent_record_id"]
                selected.add(parent); current = every[parent]
        view = dossier(archive, target, view=DIAGNOSTIC_VIEW, selected=selected)
        p.write(run / "views" / target / f"{DIAGNOSTIC_VIEW}.json", view)
        packet = reader_packet(run, [view], "direct", "final")
        path = run / "jobs/readers" / f"{target}__{DIAGNOSTIC_VIEW}__direct__final.json"
        p.write(path, packet); paths.append(str(path))
        metadata["targets"][target] = {"audit_sha256": p.sha(_audit_path(run, target)),
            "support_source_ids": sorted(seeds), "root_post_ids": sorted(roots),
            "selected_record_ids": [r["record_id"] for r in view["records"]],
            "record_count": len(view["records"]), "reader_job_sha256": p.sha(path)}
    p.write(run / "diagnostics/evidence_only_manifest.json", metadata)
    return {"status": "prepared_no_model_called", "jobs": paths,
            "records": {t: x["record_count"] for t, x in metadata["targets"].items()}}


def _code_files():
    return {"context_runtime.py": Path(__file__), "support_pipeline.py": Path(p.__file__),
            "experiment_io.py": Path(e.__file__), "pilot.py": Path(pilot.__file__),
            "pilot_protocol.json": Path(pilot.__file__).with_name("protocol.json")}


def freeze(run, include=()):
    run = Path(run).resolve(); p.unfrozen(run)
    proto = load_protocol(run); archive = load_archive(run); load_method(run); audits = load_audits(run)
    expected_jobs = [run / "jobs/readers" / f'{proto["circle_id"]}__{VIEW}__{a}__{s}.json' for a, s in INITIAL_ARMS]
    expected_jobs += [run / "jobs/readers" / f"{t}__{DIAGNOSTIC_VIEW}__direct__final.json" for t in proto["target_ids"]]
    full_views = [dossier(archive, target) for target in proto["target_ids"]]
    for arm, stage in INITIAL_ARMS:
        path = run / "jobs/readers" / f'{proto["circle_id"]}__{VIEW}__{arm}__{stage}.json'
        if p.read(path) != reader_packet(run, full_views, arm, stage):
            raise ValueError("Prepared main job differs from frozen runtime/full text: " + str(path))
    if any((run / "responses").glob("*.json")):
        raise ValueError("Cannot first-freeze a run with registered reader responses")
    if any((run / "raw_outputs" / path.stem).exists() for path in expected_jobs):
        raise ValueError("Cannot first-freeze a run after retaining reader outputs")
    diagnostic = p.read(run / "diagnostics/evidence_only_manifest.json")
    if set(diagnostic["targets"]) != set(proto["target_ids"]):
        raise ValueError("Diagnostic must cover all registered targets")
    every = {r["record_id"]: r for r in archive["records"]}
    for target, row in diagnostic["targets"].items():
        path = run / "jobs/readers" / f"{target}__{DIAGNOSTIC_VIEW}__direct__final.json"
        if row["audit_sha256"] != p.sha(_audit_path(run, target)) or row["reader_job_sha256"] != p.sha(path):
            raise ValueError("Evidence diagnostic selection changed")
        seeds = {rid for field in audits[target]["fields"].values() if field["status"] == "supported"
                 for witness in field["support_sets"] for rid in witness["source_ids"]}
        roots = {every[rid]["post_id"] for rid in seeds}
        selected = {rid for rid, record in every.items() if record["post_id"] in roots}
        expected_view = dossier(archive, target, view=DIAGNOSTIC_VIEW, selected=selected)
        if p.read(path) != reader_packet(run, [expected_view], "direct", "final"):
            raise ValueError("Diagnostic is not the exact support-thread union: " + target)
    statuses = Counter(row["status"] for audit in audits.values() for row in audit["fields"].values())
    multi = sum(row["status"] == "supported" and row["difficulty"] == "multi_source_semantic"
                for audit in audits.values() for row in audit["fields"].values())
    quality = {"question_count": len(proto["target_ids"]) * len(proto["fields"]),
               "public_support_statuses": dict(statuses), "necessary_multisource_declared": multi,
               "registered_support_target_met": statuses["supported"] >= proto["quality"]["target_supported_total"],
               "registered_multisource_target_met": multi >= proto["quality"]["target_necessary_multisource"],
               "semantic_quality_certified_by_code": False}
    paths = [run / "protocol.json", archive_path(run), run / "method/runtime.json", run / "method/freeze.json",
             run / "diagnostics/evidence_only_manifest.json", *expected_jobs]
    for folder in ["views", "jobs/public_audit", "audits", "raw_outputs"]:
        paths.extend(sorted((run / folder).rglob("*.json")))
    paths.extend(_run_path(run, value) for value in include)
    manifest = {"purpose": "fixed_development_integrity_freeze_not_scientific_acceptance",
        "created_at_utc": datetime.now(timezone.utc).isoformat(), "quality_summary": quality,
        "files": {_rel(run, path): p.sha(path) for path in sorted(set(paths))},
        "code_sha256": {name: p.sha(path) for name, path in _code_files().items()},
        "inference_performed_by_this_module": False}
    p.write(run / "freeze_manifest.json", manifest)
    return {"status": "frozen", "freeze_sha256": p.sha(run / "freeze_manifest.json"),
            "quality_summary": quality}


def verify(run):
    run = Path(run); manifest = p.read(run / "freeze_manifest.json")
    for name, expected in manifest["files"].items():
        if p.sha(_run_path(run, name)) != expected:
            raise ValueError("Frozen file changed: " + name)
    for name, path in _code_files().items():
        if manifest["code_sha256"].get(name) != p.sha(path):
            raise ValueError("Frozen implementation changed: " + name)
    load_method(run)
    return manifest


def next_stage(run, job_path, output_path, arm, receipt_path=None):
    run = Path(run); job_path = _run_path(run, job_path)
    _assert_job_bound(run, job_path)
    job = p.read(job_path); output = p.read(output_path)
    receipt_path = receipt_path or Path(output_path).with_suffix(".receipt.json")
    pilot.receipt_for(job_path, output_path, receipt_path)
    validate_output(job, output)
    accepted = _accepted_path(run, job_path, job)
    if not accepted.exists() or p.sha(accepted) != p.sha(output_path):
        raise ValueError("Register and retain this exact first-stage output before preparing next stage")
    if arm == "answer_revision":
        if job["arm"] != "direct" or job["stage"] != "final" or job["view"] != VIEW:
            raise ValueError("Revision must reuse the frozen Full Direct first answer")
    elif arm not in {"free_clues", "cluelink_v3"} or job["arm"] != arm or job["stage"] != "clues":
        raise ValueError("Wrong first-stage/next-arm combination")
    views = [{"target_id": target, "view": job["view"], "people": job["people"], "records": job["records"]}
             for target in job["target_ids"]]
    packet = reader_packet(run, views, arm, "final", intermediate=output)
    if packet["records"] != job["records"] or packet["people"] != job["people"]:
        raise AssertionError("Second stage changed original public materials")
    packet.update({"stage1_input_sha256": p.sha(job_path), "stage1_output_sha256": p.sha(output_path),
                   "stage1_receipt_sha256": p.sha(receipt_path)})
    path = run / "jobs/readers" / f'{job["circle_id"]}__{job["view"]}__{arm}__final.json'
    p.write(path, packet)
    registration = {"job_path": _rel(run, path), "job_sha256": p.sha(path),
        "parent_job_path": _rel(run, job_path), "parent_job_sha256": p.sha(job_path),
        "parent_output_sha256": p.sha(output_path), "parent_receipt_sha256": p.sha(receipt_path),
        "data_freeze_sha256": p.sha(run / "freeze_manifest.json"),
        "prepared_from_retained_actual_output": True, "inference_performed": False}
    p.write(run / "job_registrations" / (path.stem + ".json"), registration)
    return {"status": "next_stage_prepared_no_model_called", "job": str(path), "sha256": p.sha(path)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("audit-jobs", "reader-jobs", "evidence-jobs", "verify"):
        command = sub.add_parser(name); command.add_argument("--run", required=True)
    command = sub.add_parser("freeze"); command.add_argument("--run", required=True)
    command.add_argument("--include", action="append", default=[], help="Additional actual audit/provenance file inside this run to hash-bind")
    command = sub.add_parser("record"); command.add_argument("--run", required=True)
    for flag in ("job", "output", "receipt"):
        command.add_argument("--" + flag, required=True)
    command = sub.add_parser("validate")
    command.add_argument("--job", required=True); command.add_argument("--output", required=True)
    command = sub.add_parser("next"); command.add_argument("--run", required=True)
    for flag in ("job", "output", "arm"):
        command.add_argument("--" + flag, required=True)
    command.add_argument("--receipt")
    args = parser.parse_args()
    if args.command == "audit-jobs": result = build_audits(args.run)
    elif args.command == "reader-jobs": result = build_readers(args.run)
    elif args.command == "evidence-jobs": result = build_evidence_diagnostics(args.run)
    elif args.command == "freeze": result = freeze(args.run, args.include)
    elif args.command == "verify":
        manifest = verify(args.run)
        result = {"frozen_integrity_verified": True, "files": len(manifest["files"]), "semantic_correctness": "not assessed"}
    elif args.command == "record": result = record_output(args.run, args.job, args.output, args.receipt)
    elif args.command == "next": result = next_stage(args.run, args.job, args.output, args.arm, args.receipt)
    else:
        validate_output(p.read(args.job), p.read(args.output))
        result = {"structurally_valid": True, "semantic_correctness": "not assessed", "output_modified": False}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result.get("structurally_valid") is False:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
