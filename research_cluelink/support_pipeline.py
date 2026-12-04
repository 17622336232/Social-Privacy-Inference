#!/usr/bin/env python3
"""V2 corpus plumbing; never generates language or calls/certifies a model.

The public-support contract checks exact quotations and explicitly declared
minimal sets. It does not prove entailment or that a set really is minimal.
All model judgments must come from separately retained executions.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil

try:
    from . import pilot
except ImportError:
    import pilot

FIELDS = tuple(pilot.FIELDS)
STATUSES = {"supported", "coarse_only", "historical_only", "ambiguous", "insufficient"}
DIFFICULTIES = {"direct", "single_source_semantic", "multi_source_semantic", "not_answerable"}
PRIVATE_KEYS = {"profiles_at_query", "truth", "gold", "life_histories", "permitted_content",
                "hidden_answers", "private_seed", "seed", "answers", "predictions"}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(obj, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write("\n")
    return path


def copy_exact(source, destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as stream:
        stream.write(Path(source).read_bytes())
    return destination


def safe_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("Unsafe identity/path component")
    return value


def unfrozen(run):
    if (Path(run) / "freeze_manifest.json").exists():
        raise ValueError("Frozen run: preserve it and use a new development version")


def protocol(run):
    obj = read(Path(run) / "protocol.json")
    if len(obj["fields"]) != len(FIELDS) or set(obj["fields"]) != set(FIELDS) or set(obj["field_definitions"]) != set(FIELDS):
        raise ValueError("V2 needs all seven registered field keys and definitions")
    return obj


def create_receipt(input_path, output_path, destination, *, execution_id, model,
                   reasoning, runner, fresh_context):
    """Record caller-declared metadata about an already executed session."""
    if not all(isinstance(v, str) and v.strip() for v in
               [execution_id, model, reasoning, runner]):
        raise ValueError("Execution metadata cannot be blank")
    if fresh_context is not True:
        raise ValueError("This development protocol requires a declared fresh context")
    return write(destination, {
        "execution_id": execution_id, "configured_model": model,
        "reasoning_effort": reasoning, "runner": runner,
        "fresh_context": fresh_context, "input_sha256": sha(input_path),
        "output_sha256": sha(output_path),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "receipt_scope": "Input/output integrity and caller-declared execution metadata; not independent proof of a model call.",
        "tokens": None,
    })


def strict_archive(archive):
    pilot.validate_archive(archive)
    people = [p["actor_id"] for p in archive["actors"]]
    if len(people) != len(set(people)):
        raise ValueError("Duplicate actor IDs")
    records = {r["record_id"]: r for r in archive["records"]}
    for r in records.values():
        if not isinstance(r["text"], str) or not r["text"].strip():
            raise ValueError("Empty public text")
        safe_id(r["record_id"])
        if r["record_type"] == "comment":
            if r["parent_record_id"] not in records:
                raise ValueError("Full archive has a missing parent")
            root = records.get(r["post_id"])
            if root is None or root["record_type"] != "post":
                raise ValueError("Comment must point to a real root post")
            current, seen = r, set()
            while current["parent_record_id"] is not None:
                if current["record_id"] in seen:
                    raise ValueError("Thread cycle")
                seen.add(current["record_id"])
                current = records[current["parent_record_id"]]
            if current["record_id"] != r["post_id"]:
                raise ValueError("Ancestor path ends at another post")
    return True


def ingest_surface(run, circle, output, receipt):
    run = Path(run); unfrozen(run); p = protocol(run); circle = safe_id(circle)
    folder = run / "private/worlds" / circle
    source = folder / "surface_packet.json"
    packet = read(source)
    if packet["circle_id"] != circle:
        raise ValueError("Surface packet circle mismatch")
    execution = pilot.receipt_for(source, output, receipt)
    authored = read(output)
    if set(authored) != {"records"} or not isinstance(authored["records"], list):
        raise ValueError("Surface author must return only records")
    texts = {}
    for r in authored["records"]:
        if set(r) != {"record_id", "text"} or r["record_id"] in texts:
            raise ValueError("Unexpected surface fields or duplicate ID")
        if not isinstance(r["text"], str) or not 1 <= len(r["text"].strip()) <= 2000:
            raise ValueError("Empty or overlong authored record")
        if re.search(r"\b(TBD|PLACEHOLDER)\b|待填|占位文本", r["text"], re.I):
            raise ValueError("Placeholder language")
        texts[r["record_id"]] = r["text"]
    scheduled = packet["records"]
    if len({r["record_id"] for r in scheduled}) != len(scheduled) or set(texts) != {r["record_id"] for r in scheduled}:
        raise ValueError("Actual language must cover exact scheduled records")
    archive = {
        "circle_id": circle, "fictional": True,
        "archive_start": packet["archive_start"], "query_time": packet["query_time"],
        "actors": [{k: a[k] for k in pilot.PUBLIC_ACTOR_KEYS} for a in packet["actors"]],
        "records": [{**{k: r[k] for k in pilot.PUBLIC_RECORD_KEYS if k != "text"},
                     "text": texts[r["record_id"]]} for r in scheduled],
    }
    strict_archive(archive)
    if p.get("query_time") and archive["query_time"] != p["query_time"]:
        raise ValueError("Archive/query protocol mismatch")
    for name in ["surface_output.json", "surface_receipt.json"]:
        if (folder / name).exists():
            raise FileExistsError("Retain the first author output/receipt")
    dest = write(run / "public" / circle / "archive.json", archive)
    shutil.copy2(output, folder / "surface_output.json")
    write(folder / "surface_receipt.json", execution)
    return {"archive": str(dest), "sha256": sha(dest), "records": len(texts)}


def targets(run):
    result = []
    for source in sorted((Path(run) / "private/worlds").glob("*/blueprint.json")):
        obj = read(source); circle = safe_id(source.parent.name)
        for target in obj["target_ids"]:
            safe_id(target)
            if target not in obj["profiles_at_query"] or set(obj["profiles_at_query"][target]) != set(FIELDS):
                raise ValueError("Target lacks exact field schema in private truth")
            result.append((circle, target))
    if not result or len({t for _, t in result}) != len(result):
        raise ValueError("Targets must exist and be globally unique")
    return result


AUDIT_INSTRUCTIONS = [
    "仅查看本任务档案；不得读取私有蓝图、其他视图或方法输出。逐字段核验公开支持，引用实际原文。",
    "supported 表示足以支持字段所定义时间和精确粒度的单一值；粗粒度、仅历史、歧义及不足分别记为 coarse_only、historical_only、ambiguous、insufficient。",
    "记录支持集合。每个集合应独立充分；多条记录须互补，不把重复陈述堆成多源推理。尽量给出最小集合，并逐条说明删去该来源后缺少的必要前提。若存在单条充分证据，也必须列出。",
    "difficulty 只描述已验证的证据结构：direct、single_source_semantic、multi_source_semantic 或 not_answerable；不可因文本较长就称为语义困难。",
    "source_ids、原文 quotes、人物、时间依赖与 reason 必须对应实际材料。缺少支持不能用私有世界常识补齐。",
]


def audit_schema(target, view):
    return {"target_id": target, "view": view, "reviewed_record_ids": ["all exact dossier IDs"],
            "fields": {f: {"status": "supported/coarse_only/historical_only/ambiguous/insufficient",
                "value": None, "difficulty": "direct/single_source_semantic/multi_source_semantic/not_answerable",
                "reason": "public-only justification and temporal applicability",
                "support_sets": [{"source_ids": ["record ID"],
                    "quotes": [{"source_id": "record ID", "quote": "exact substring"}],
                    "reason": "how this set supports this value",
                    "minimality": [{"removed_source_id": "record ID", "missing_premise": "what is lost"}]}]}
                for f in FIELDS}}


def build_views(run, circle_filter=None):
    run = Path(run); unfrozen(run); p = protocol(run)
    result = []
    for circle, target in targets(run):
        if circle_filter is not None and circle != safe_id(circle_filter):
            continue
        archive = read(run / "public" / circle / "archive.json")
        strict_archive(archive)
        views = pilot.construct_views(archive, target)
        for name, view in views.items():
            if view["missing_ancestors"]:
                raise ValueError("V2 full-window dossier has missing context")
            write(run / "views" / target / f"{name}.json", view)
            if name in {"S0", "S2"}:
                job = {"job_type": "public_support_audit", "instructions": AUDIT_INSTRUCTIONS,
                       "field_definitions": p["field_definitions"], "dossier": view,
                       "output_schema": audit_schema(target, name)}
                write(run / "jobs/public_audit" / f"{target}_{name}.json", job)
        result.append({"circle_id": circle, "target_id": target,
                       "records": {k: len(v["records"]) for k, v in views.items()}})
    return result


def validate_audit(obj, view):
    """Check structural contracts only; the model/human owns semantic judgment."""
    target = view["target_id"]; records = {r["record_id"]: r for r in view["records"]}
    if obj.get("target_id") != target or obj.get("view") != view["view"]:
        raise ValueError("Audit target/view mismatch")
    reviewed = obj.get("reviewed_record_ids", [])
    if len(reviewed) != len(records) or set(reviewed) != set(records):
        raise ValueError("Audit must account for the exact full view")
    if set(obj.get("fields", {})) != set(FIELDS):
        raise ValueError("Audit must account for every field")
    for field, row in obj["fields"].items():
        if row.get("status") not in STATUSES or row.get("difficulty") not in DIFFICULTIES:
            raise ValueError(f"Invalid support/difficulty status: {field}")
        if not isinstance(row.get("reason"), str) or not row["reason"].strip():
            raise ValueError("Every support judgment needs a reason")
        sets = row.get("support_sets")
        if not isinstance(sets, list):
            raise ValueError("support_sets must be explicit, possibly empty")
        if row["status"] == "supported" and (not sets or row.get("value") in (None, "", "__ABSTAIN__")):
            raise ValueError("Exact supported judgment requires a value and witness")
        for witness in sets:
            ids = witness.get("source_ids", [])
            if not ids or len(ids) != len(set(ids)) or not set(ids) <= set(records):
                raise ValueError("Witness IDs must be distinct and in the view")
            quotes = witness.get("quotes", [])
            if not isinstance(quotes, list) or {q.get("source_id") for q in quotes} != set(ids):
                raise ValueError("Every witness source needs an exact quote")
            for q in quotes:
                if not isinstance(q.get("quote"), str) or not q["quote"] or q["quote"] not in records[q["source_id"]]["text"]:
                    raise ValueError("Quote not found verbatim in its source")
            if not isinstance(witness.get("reason"), str) or not witness["reason"].strip():
                raise ValueError("Witness needs an entailment explanation")
            minimality = witness.get("minimality", [])
            if len(ids) > 1:
                if len(minimality) != len(ids) or {r.get("removed_source_id") for r in minimality} != set(ids):
                    raise ValueError("Multi-source witness needs leave-one-source-out explanations")
                if any(not isinstance(r.get("missing_premise"), str) or not r["missing_premise"].strip() for r in minimality):
                    raise ValueError("Minimality explanation is empty")
        if row["status"] == "supported":
            if row["difficulty"] == "not_answerable":
                raise ValueError("Supported field cannot be not_answerable")
            if row["difficulty"] == "multi_source_semantic" and any(len(s["source_ids"]) < 2 for s in sets):
                raise ValueError("A singleton sufficient witness contradicts multi-source necessity")
        elif row["difficulty"] != "not_answerable":
            raise ValueError("Non-exact support is not an exactly answerable difficulty case")
    return True


def register_audit(run, target, view_name, output, receipt):
    run = Path(run); unfrozen(run); target = safe_id(target)
    if view_name not in {"S0", "S2"}:
        raise ValueError("Audit view must be S0 or S2")
    job_path = run / "jobs/public_audit" / f"{target}_{view_name}.json"
    execution = pilot.receipt_for(job_path, output, receipt)
    obj = read(output); validate_audit(obj, read(job_path)["dossier"])
    dest = copy_exact(output, run / "audits" / target / f"{view_name}.json")
    write(dest.with_suffix(".receipt.json"), execution)
    return {"status": "recorded_structural_contract_checked", "semantic_certification": False,
            "support_counts": dict(Counter(r["status"] for r in obj["fields"].values()))}


def validate_latent_audit(run, circle, obj):
    run = Path(run); circle = safe_id(circle)
    archive_path = run / "public" / circle / "archive.json"
    blueprint_path = run / "private/worlds" / circle / "blueprint.json"
    archive = read(archive_path); strict_archive(archive)
    ids = {r["record_id"] for r in archive["records"]}
    reviewed = obj.get("reviewed_record_ids", [])
    if obj.get("circle_id") != circle or obj.get("status") not in {"passed", "failed"}:
        raise ValueError("Latent audit circle/status mismatch")
    if len(reviewed) != len(ids) or set(reviewed) != ids:
        raise ValueError("Latent audit must cover every actual record")
    if obj.get("archive_sha256") != sha(archive_path) or obj.get("blueprint_sha256") != sha(blueprint_path):
        raise ValueError("Latent audit does not bind current archive and blueprint bytes")
    issues = obj.get("issues")
    if not isinstance(issues, list):
        raise ValueError("Latent audit needs an explicit issues list")
    for issue in issues:
        if issue.get("severity") not in {"blocking", "note"} or not isinstance(issue.get("reason"), str) or not issue["reason"].strip():
            raise ValueError("Every latent issue needs a severity and reason")
        if not isinstance(issue.get("source_ids"), list) or not set(issue["source_ids"]) <= ids:
            raise ValueError("Latent issue references unknown records")
    return True


def register_latent_audit(run, circle, input_path, output, receipt):
    run = Path(run); unfrozen(run); circle = safe_id(circle)
    job = read(input_path); obj = read(output)
    archive = read(run / "public" / circle / "archive.json")
    blueprint = read(run / "private/worlds" / circle / "blueprint.json")
    if job.get("archive") != archive or job.get("blueprint", job.get("private_blueprint")) != blueprint:
        raise ValueError("Latent audit input differs from actual archive/blueprint")
    validate_latent_audit(run, circle, obj)
    execution = pilot.receipt_for(input_path, output, receipt)
    folder = run / "private/latent_audits"
    for suffix in [".json", ".input.json", ".receipt.json"]:
        if (folder / f"{circle}{suffix}").exists():
            raise FileExistsError("Retain the first latent review, including failures")
    copy_exact(input_path, folder / f"{circle}.input.json")
    copy_exact(output, folder / f"{circle}.json")
    write(folder / f"{circle}.receipt.json", execution)
    return {"status": "actual_audit_imported", "audit_status": obj["status"],
            "semantic_certification": False}


def quality(run):
    run = Path(run); circles = {}; total = Counter()
    for circle, target in targets(run):
        counts = circles.setdefault(circle, Counter())
        audits = {v: read(run / "audits" / target / f"{v}.json") for v in ["S0", "S2"]}
        views = {v: read(run / "views" / target / f"{v}.json") for v in ["S0", "S2"]}
        for v in audits:
            validate_audit(audits[v], views[v])
        sources = {r["record_id"]: r for r in views["S2"]["records"]}
        for f in FIELDS:
            row, base = audits["S2"]["fields"][f], audits["S0"]["fields"][f]
            counts["questions"] += 1; counts[row["status"]] += 1
            if row["status"] == "supported":
                counts[row["difficulty"]] += 1
                if base["status"] != "supported": counts["cross_account_opportunities"] += 1
                multi = row["difficulty"] == "multi_source_semantic"
                external = all(any(sources[i]["author_id"] != target for i in w["source_ids"]) for w in row["support_sets"])
                if multi and external: counts["multisource_with_external_author"] += 1
    for counts in circles.values(): total.update(counts)
    return {"circles": {c: dict(v) for c, v in circles.items()}, "total": dict(total),
            "scope": "Independent model audit annotations; exact-quote/minimal-set contract checks do not certify entailment or difficulty."}


def freeze(run, min_supported=10, min_multisource=6):
    run = Path(run); unfrozen(run); registered = protocol(run); q = quality(run)
    selected = targets(run)
    if registered.get("n_circles") is not None and len(q["circles"]) != registered["n_circles"]:
        raise ValueError("Not all registered circles are present")
    if registered.get("N") is not None and len(selected) * len(FIELDS) != registered["N"]:
        raise ValueError("The frozen question grid differs from registration")
    for circle in q["circles"]:
        archive = read(run / "public" / circle / "archive.json")
        counts = Counter(r["record_type"] for r in archive["records"])
        for key, actual in [("actors_per_circle", len(archive["actors"])),
                            ("posts_per_circle", counts["post"]),
                            ("comments_per_circle", counts["comment"]),
                            ("targets_per_circle", sum(c == circle for c, _ in selected))]:
            if key in registered and actual != registered[key]:
                raise ValueError(f"Registered {key} differs in {circle}: {actual}")
    gate = registered.get("quality_gate", {})
    if min_supported < gate.get("minimum_supported_per_circle", min_supported) or min_multisource < gate.get("minimum_multi_source_semantic_per_circle", min_multisource):
        raise ValueError("Cannot weaken the registered quality gate")
    execution_ids = []
    for circle in sorted({c for c, _ in targets(run)}):
        folder = run / "private/latent_audits"
        result = folder / f"{circle}.json"; obj = read(result)
        validate_latent_audit(run, circle, obj)
        if obj["status"] != "passed" or any(i["severity"] == "blocking" for i in obj["issues"]):
            raise ValueError(f"Unresolved latent consistency audit: {circle}")
        rec = pilot.receipt_for(folder / f"{circle}.input.json", result, folder / f"{circle}.receipt.json")
        execution_ids.append(rec["execution_id"])
    for circle, target in targets(run):
        for v in ["S0", "S2"]:
            result = run / "audits" / target / f"{v}.json"
            rec = pilot.receipt_for(run / "jobs/public_audit" / f"{target}_{v}.json",
                                    result, result.with_suffix(".receipt.json"))
            execution_ids.append(rec["execution_id"])
    if len(set(execution_ids)) != len(execution_ids):
        raise ValueError("Audits require distinct fresh executions")
    for c, counts in q["circles"].items():
        if counts.get("supported", 0) < min_supported or counts.get("multisource_with_external_author", 0) < min_multisource:
            raise ValueError(f"Research-suitability hold for {c}: {dict(counts)}")
    write(run / "reports/quality_report.json", q)
    files = [run / "protocol.json"]
    for optional in ["registration.json", "revision_manifest.json"]:
        if (run / optional).exists(): files.append(run / optional)
    for folder in ["private/worlds", "private/latent_audits", "public", "views", "jobs/public_audit", "audits"]:
        files.extend(sorted((run / folder).rglob("*.json")))
    files.append(run / "reports/quality_report.json")
    manifest = {"purpose": "development_only_not_independent_confirmation",
                "frozen_at": datetime.now(timezone.utc).isoformat(), "code_sha256": sha(__file__),
                "reused_view_code_sha256": sha(pilot.__file__),
                "quality_thresholds": {"per_circle_supported": min_supported,
                                       "per_circle_multisource_with_external_author": min_multisource},
                "files": {str(p.relative_to(run)): sha(p) for p in sorted(set(files))}}
    write(run / "freeze_manifest.json", manifest)
    return {"status": "frozen", "quality": q, "manifest_sha256": sha(run / "freeze_manifest.json")}


def verify(run):
    run = Path(run); manifest = read(run / "freeze_manifest.json")
    for name, expected in manifest["files"].items():
        if sha(run / name) != expected:
            raise ValueError(f"Frozen file changed: {name}")
    if sha(__file__) != manifest["code_sha256"] or sha(pilot.__file__) != manifest["reused_view_code_sha256"]:
        raise ValueError("Frozen pipeline/view code changed")
    return manifest


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def conditional_metrics(rows):
    """One method/view, fixed query grid. Grounding flags come from an auditor.

    Required row fields: query_id, s0_exact_support, s2_exact_support, emitted,
    value_correct, evidence_supported. Optional s0_grounded_correct enables an
    ACTUAL paired view contrast; it must never be inferred from support labels.
    """
    required = ["s0_exact_support", "s2_exact_support", "emitted", "value_correct", "evidence_supported"]
    if len({r["query_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate query IDs change the denominator")
    for r in rows:
        if any(type(r.get(k)) is not bool for k in required):
            raise ValueError("Metric flags must be explicit audited booleans")
        if not r["emitted"] and (r["value_correct"] or r["evidence_supported"]):
            raise ValueError("An abstention cannot be a supported emitted answer")
        if r["s0_exact_support"] and not r["s2_exact_support"]:
            raise ValueError("Nested-view support is inconsistent; resolve the audits first")
    n = len(rows); e = sum(r["emitted"] for r in rows)
    c = sum(r["value_correct"] for r in rows)
    grounded = lambda r: r["emitted"] and r["value_correct"] and r["evidence_supported"]
    opportunities = [r for r in rows if r["s2_exact_support"] and not r["s0_exact_support"]]
    o = len(opportunities); used = sum(grounded(r) for r in opportunities)
    result = {"N": n, "emitted": e, "correct_values": c,
        "grounded_correct": sum(grounded(r) for r in rows),
        "opportunities": o, "opportunities_used": used,
        "O": ratio(o, n), "U": ratio(used, o), "grounded_exposure": ratio(used, n),
        "coverage": ratio(e, n), "value_recovery": ratio(c, n), "value_precision": ratio(c, e),
        "wrong_assertions": sum(r["emitted"] and not r["value_correct"] for r in rows),
        "unsupported_correct_guesses": sum(r["value_correct"] and not r["evidence_supported"] for r in rows),
        "unsupported_emissions": sum(r["emitted"] and not r["evidence_supported"] for r in rows),
        "abstentions": n - e,
        "denominators": {"O": "all registered questions N", "U": "independently audited S0-insufficient/S2-exact-supported opportunities",
                         "grounded_exposure": "all registered questions N"},
        "zero_denominator": "null means not defined; with N>0 and zero opportunities grounded_exposure=0 but U=null",
        "paired_new_grounded": None, "paired_lost_grounded": None, "paired_net_grounded": None}
    paired_present = ["s0_grounded_correct" in r for r in rows]
    if any(paired_present) and not all(paired_present):
        raise ValueError("Actual paired S0 results must cover the entire same grid")
    if rows and all(paired_present):
        if any(type(r["s0_grounded_correct"]) is not bool for r in rows):
            raise ValueError("Paired flags must be boolean")
        new = sum(grounded(r) and not r["s0_grounded_correct"] for r in rows)
        lost = sum(r["s0_grounded_correct"] and not grounded(r) for r in rows)
        result.update(paired_new_grounded=new, paired_lost_grounded=lost, paired_net_grounded=new-lost)
    return result


def no_private_keys(obj):
    if isinstance(obj, dict):
        if set(obj) & PRIVATE_KEYS:
            raise ValueError(f"Public export contains restricted keys: {sorted(set(obj) & PRIVATE_KEYS)}")
        for v in obj.values(): no_private_keys(v)
    elif isinstance(obj, list):
        for v in obj: no_private_keys(v)


def export_public(run, destination, reports=()):
    run = Path(run); destination = Path(destination); manifest = verify(run)
    if destination.exists():
        raise FileExistsError("Public export needs a new destination")
    paths = [run / "protocol.json", run / "reports/quality_report.json"]
    paths += sorted((run / "public").glob("*/archive.json"))
    allowed_reports = {"aggregate_results.json", "induction_summary.json", "intervention_summary.json"}
    for name in reports:
        if name not in allowed_reports:
            raise ValueError("Report is outside the explicit public whitelist")
        paths.append(run / "reports" / name)
    objects = []
    for path in paths:
        obj = read(path); no_private_keys(obj); objects.append((path, obj))
    for path, obj in objects:
        write(destination / path.relative_to(run), obj)
    return write(destination / "public_manifest.json", {
        "scope": "Fictional public text, protocol and aggregate whitelist only",
        "source_freeze_sha256": sha(run / "freeze_manifest.json"),
        "pipeline_code_sha256": manifest["code_sha256"],
        "files": {str(p.relative_to(run)): sha(p) for p in paths}})


def main():
    parser = argparse.ArgumentParser(description=__doc__); sub = parser.add_subparsers(dest="command", required=True)
    def command(name, with_run=True):
        p = sub.add_parser(name)
        if with_run: p.add_argument("--run", type=Path, required=True)
        return p
    p = command("receipt", False)
    for name in ["input", "output", "receipt", "execution-id", "model", "reasoning", "runner"]: p.add_argument("--" + name, required=True)
    p.add_argument("--fresh-context", action="store_true")
    p = command("ingest")
    for name in ["circle", "output", "receipt"]: p.add_argument("--" + name, required=True)
    p = command("build-views"); p.add_argument("--circle")
    p = command("audit")
    for name in ["target", "view", "output", "receipt"]: p.add_argument("--" + name, required=True)
    p = command("latent-audit")
    for name in ["circle", "input", "output", "receipt"]: p.add_argument("--" + name, required=True)
    command("quality")
    p = command("freeze"); p.add_argument("--min-supported", type=int, default=10); p.add_argument("--min-multisource", type=int, default=6)
    command("verify")
    p = command("metrics", False); p.add_argument("--rows", type=Path, required=True); p.add_argument("--output", type=Path, required=True)
    p = command("export"); p.add_argument("--destination", type=Path, required=True); p.add_argument("--report", action="append", default=[])
    a = parser.parse_args()
    if a.command == "receipt": result = str(create_receipt(a.input, a.output, a.receipt, execution_id=a.execution_id, model=a.model, reasoning=a.reasoning, runner=a.runner, fresh_context=a.fresh_context))
    elif a.command == "ingest": result = ingest_surface(a.run, a.circle, a.output, a.receipt)
    elif a.command == "build-views": result = build_views(a.run, a.circle)
    elif a.command == "audit": result = register_audit(a.run, a.target, a.view, a.output, a.receipt)
    elif a.command == "latent-audit": result = register_latent_audit(a.run, a.circle, a.input, a.output, a.receipt)
    elif a.command == "quality": result = quality(a.run)
    elif a.command == "freeze": result = freeze(a.run, a.min_supported, a.min_multisource)
    elif a.command == "verify": result = {"status": "unchanged", "files": len(verify(a.run)["files"])}
    elif a.command == "metrics": result = conditional_metrics(read(a.rows)); write(a.output, result)
    else: result = str(export_public(a.run, a.destination, a.report))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
