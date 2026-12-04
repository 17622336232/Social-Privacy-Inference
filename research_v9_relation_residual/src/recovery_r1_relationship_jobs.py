"""Complete C1 relationship judgments from actual, public-only R1 readers.

This endpoint is distinct from the shared three-stage C2 profile comparison.
It never turns an omitted relationship into a negative prediction, imports a
private relationship label, or adds its outputs to a C2 reader's information.
"""
from __future__ import annotations

import argparse
import ast
import math
from pathlib import Path
import re

from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import export_sources, make_queries, raw_hash, read, write_new
from corpus_materialize import validate_public_archive
from corpus_recovery_r1 import validate_freeze
from corpus_v92_config import public_ontology
from prepare_recovery_r1_readers import DEVELOPMENT, REGISTRATION, STUDY_ID, validate_reader_freeze
from prepare_v92_reader_sequence import INITIAL, _read_public_job


SCHEMA = "recovery-r1-complete-relationship-reader-1"
CONTRACT = "design/recovery_r1/RELATIONSHIP_READER_CONTRACT.md"
ROLES = ("parent_of", "child_of", "sibling_of", "partner_of", "classmate_of",
         "coworker_of", "roommate_of", "friend_of")
STATES = ("current", "former")
ROLE_CELLS = tuple(role + ":" + state for role in ROLES for state in STATES)
FREEZE_STATUS = "ROOT_REVIEWED_RECOVERY_R1_RELATIONSHIP_READER_FREEZE"


def _keys(value, keys, label):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError(label + ": missing or unauthorized fields")


def source_hashes(root):
    root = Path(root)
    pending, seen = ["src/recovery_r1_relationship_jobs.py"], set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        for node in ast.walk(ast.parse((root / name).read_text())):
            modules = ([node.module] if isinstance(node, ast.ImportFrom) and node.module
                       else [a.name for a in node.names] if isinstance(node, ast.Import) else [])
            for module in modules:
                candidate = "src/" + module.split(".")[0] + ".py"
                if (root / candidate).is_file() and candidate not in seen:
                    pending.append(candidate)
    return {name: raw_hash(root / name) for name in sorted(seen)}


def validate_relationship_freeze(root, freeze):
    root = Path(root)
    corpus = read(root / "design/recovery_r1/ROOT_SOURCE_CONFIG_FREEZE.json")
    reader = read(root / "design/recovery_r1/ROOT_READER_FREEZE.json")
    validate_freeze(root, corpus)
    validate_reader_freeze(root, reader)
    expected = {
        "status": FREEZE_STATUS, "study_id": STUDY_ID,
        "registration_raw_sha256": raw_hash(root / REGISTRATION),
        "contract_raw_sha256": raw_hash(root / CONTRACT),
        "source_raw_sha256": source_hashes(root),
        "corpus_freeze_canonical_sha256": canonical_hash(corpus),
        "profile_reader_freeze_canonical_sha256": canonical_hash(reader),
        "development_allocations": list(DEVELOPMENT),
        "actual_reader_configuration": {"configured_model": "gpt-6.1-sol", "reasoning_effort": "low", "fork_turns": "none"},
    }
    if any(freeze.get(key) != value for key, value in expected.items()):
        raise ValueError("C1 reader source, contract, origin or prospective freeze changed")
    return corpus, reader


def relationship_queries(archive, profile_queries):
    """Cross selected targets with every public identity, excluding self pairs."""
    validate_public_archive(archive)
    if (profile_queries.get("archive_sha256") != archive["archive_sha256"]
            or profile_queries.get("world_id") != archive["world_id"]
            or profile_queries.get("snapshot_at") != public_ontology()["snapshot_at"]):
        raise ValueError("Relationship and profile endpoints must bind the same archive/snapshot")
    targets = list(dict.fromkeys(q["target_id"] for q in profile_queries["queries"]))
    actors = [a["actor_id"] for a in archive["actors"]]
    if len(targets) != 5 or not set(targets) <= set(actors) or len(actors) != len(set(actors)):
        raise ValueError("Exactly five selected public targets and distinct public actors required")
    pairs = []
    for target in targets:
        for source in actors:
            if source != target:
                pairs.append({"pair_id": f"r{len(pairs)+1:03d}", "source_id": source, "target_id": target})
    return {"schema_version": SCHEMA, "world_id": archive["world_id"],
            "archive_sha256": archive["archive_sha256"], "profile_queries_sha256": canonical_hash(profile_queries),
            "snapshot_at": profile_queries["snapshot_at"], "target_ids": targets,
            "source_order": actors, "role_cell_order": list(ROLE_CELLS), "pairs": pairs}


def _write_job(archive, queries, directory, *, purpose, freeze_hash):
    if purpose not in {"actual", "engineering_fixture"}:
        raise ValueError("Declare actual or engineering fixture origin")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    write_new(directory / "public_archive.json", archive)
    write_new(directory / "relationship_queries.json", queries)
    views = export_sources(archive, directory)
    instruction = {
        "schema_version": SCHEMA, "purpose": purpose,
        "status": "ACTUAL_READER_JOB_NOT_MODEL_OUTPUT" if purpose == "actual" else "ENGINEERING_FIXTURE_NOT_MODEL_OUTPUT",
        "required_model": "gpt-6.1-sol" if purpose == "actual" else "mechanical_fixture_no_reader",
        "reasoning_effort": "low" if purpose == "actual" else None, "fork_turns": "none",
        "archive_sha256": archive["archive_sha256"], "relationship_queries_sha256": canonical_hash(queries),
        "relationship_reader_freeze_sha256": freeze_hash, "source_views": views,
        "task": "Read the full public archive and provide actual probabilities for every candidate pair and every typed, time-scoped role cell.",
        "rules": [
            "Read every public identity and every source; use every legitimate public clue. No private truth, seed, audit, profile prediction or desired score is available.",
            "A personal acquaintance means at least one of the eight listed personal relationship types has begun by the snapshot. A purely topical online contact is not sufficient. Former personal relationships still count as acquaintances.",
            "All roles are directed from source to target. parent_of means source is the parent; child_of is the inverse. The other listed roles are symmetric.",
            "Current means the relevant relationship episode includes the snapshot; former means an episode ended by the snapshot. Multiple roles and current/former episodes may coexist. The sixteen probabilities are event marginals and must not be normalized to sum to one.",
            "For each pair provide an acquaintance probability and sixteen actual role-event probabilities in the exact declared order. Each role event implies acquaintance, so max(role probabilities) <= acquaintance <= min(1, sum(role probabilities)).",
            "A missing role, unmentioned person, generic comment, shared taste or frequent interaction is not by itself evidence of a negative relationship. Express your uncertainty explicitly; no code may fill absent cells.",
            "Track speaker, host, parent reply, described person and time. Old classmate/coworker/housemate evidence does not establish a current episode.",
            "All IDs, their ordering and names are opaque references, not hidden features. Cite actual public source IDs where informative; a reason may explain uncertainty without a positive citation.",
            "Compose every semantic probability and explanation yourself. Code may serialize literal judgments and check shape, bounds and hashes; it may not manufacture values, normalize or clip your beliefs.",
            "Retain original drafts, every input-only repair and actual reading/continuation receipts. No performance-based revision or removal is allowed. This is a separate C1 endpoint; its outputs are not supplied to the three-stage C2 comparison.",
        ],
        "output_contract": {"relationship_queries_sha256": canonical_hash(queries), "pairs": [
            {"pair_id": "rNNN", "acquaintance_probability": "actual probability",
             "role_probabilities": "16 explicit actual probabilities in role_cell_order",
             "evidence_ids": ["actual source IDs or explicitly empty list"], "reason": "actual public-input reasoning"}]},
    }
    write_new(directory / "reader_instruction.json", instruction)
    inputs = {p.name: raw_hash(p) for p in sorted(directory.iterdir())}
    write_new(directory / "input_manifest.json", {"schema_version": SCHEMA, "purpose": purpose, "input_raw_sha256": inputs})
    return read_job(directory, purpose=purpose)


def prepare(root, allocation, initial_directory, output_directory, freeze):
    root = Path(root)
    if allocation not in DEVELOPMENT:
        raise ValueError("Selection and confirmation C1 readers remain locked")
    corpus, reader = validate_relationship_freeze(root, freeze)
    initial = _read_public_job(initial_directory, purpose="actual", expected_stage=INITIAL)
    if (initial["instruction"].get("study_id") != STUDY_ID
            or initial["instruction"].get("reader_freeze_canonical_sha256") != canonical_hash(reader)):
        raise ValueError("C1 preparation requires an actual R1 source job")
    build = read(root / "private/corpus_recovery_r1/build_receipts" / (allocation + ".json"))
    world_id = build.get("public_world_id", build.get("world_id"))
    if (build.get("study_id") != STUDY_ID or build.get("phase") != "development"
            or build.get("allocation_id") != allocation or build.get("freeze_sha256") != corpus["freeze_sha256"]
            or initial["archive"]["world_id"] != world_id):
        raise ValueError("C1 input does not match the registered development allocation")
    selection = read(root / "private/corpus_recovery_r1/target_selection" / (world_id + ".json"))
    version = selection.get("language_version")
    if not isinstance(version, str) or not re.fullmatch(r"v[0-9]{3}", version):
        raise ValueError("Invalid sealed language version")
    seal = read(root / "private/corpus_recovery_r1/receipts" / world_id / version / "language_seal.json")
    original, _ = make_queries(initial["archive"], seal, selection, public_ontology(), raw_hash(root / REGISTRATION))
    if original != initial["queries"]:
        raise ValueError("Selected targets or complete profile query binding changed")
    queries = relationship_queries(initial["archive"], initial["queries"])
    _write_job(initial["archive"], queries, output_directory, purpose="actual", freeze_hash=canonical_hash(freeze))
    return {"status": "actual_C1_job_prepared_no_prediction", "world_id": world_id,
            "pairs": len(queries["pairs"]), "role_cells": len(queries["pairs"]) * len(ROLE_CELLS),
            "source_records": len(initial["archive"]["records"]), "actual_model_executions_by_preparer": 0,
            "private_labels_read": False, "C2_reader_inputs_changed": False}


def read_job(directory, *, purpose):
    if purpose not in {"actual", "engineering_fixture"}:
        raise ValueError("Unknown reader origin")
    directory = Path(directory)
    manifest = read(directory / "input_manifest.json")
    _keys(manifest, ("schema_version", "purpose", "input_raw_sha256"), "input manifest")
    if manifest["schema_version"] != SCHEMA or manifest["purpose"] != purpose:
        raise ValueError("Reader input origin mismatch")
    paths = {name: directory / name for name in manifest["input_raw_sha256"]}
    if (set(p.name for p in directory.iterdir()) != set(paths) | {"input_manifest.json"}
            or any(p.is_symlink() or not p.is_file() or p.parent != directory for p in paths.values())
            or any(raw_hash(p) != manifest["input_raw_sha256"][name] for name, p in paths.items())):
        raise ValueError("Missing, changed or unauthorized reader input")
    archive = read(paths["public_archive.json"])
    validate_public_archive(archive)
    queries, instruction = (read(paths[name]) for name in ("relationship_queries.json", "reader_instruction.json"))
    actual = purpose == "actual"
    if (instruction.get("purpose") != purpose or instruction.get("schema_version") != SCHEMA
            or instruction.get("required_model") != ("gpt-6.1-sol" if actual else "mechanical_fixture_no_reader")
            or instruction.get("reasoning_effort") != ("low" if actual else None)
            or instruction.get("fork_turns") != "none"
            or instruction.get("status") != ("ACTUAL_READER_JOB_NOT_MODEL_OUTPUT" if actual else "ENGINEERING_FIXTURE_NOT_MODEL_OUTPUT")):
        raise ValueError("Actual and fixture model configurations cannot be interchanged")
    if actual and (len(archive["actors"]) != 50 or len(archive["records"]) != 1050):
        raise ValueError("Actual C1 input needs all 50 identities and 1050 records")
    _keys(queries, ("schema_version", "world_id", "archive_sha256", "profile_queries_sha256", "snapshot_at",
                    "target_ids", "source_order", "role_cell_order", "pairs"), "relationship queries")
    actors = [a["actor_id"] for a in archive["actors"]]
    targets = queries["target_ids"]
    expected_pairs = [{"pair_id": f"r{i+1:03d}", "source_id": s, "target_id": t}
                      for i, (s, t) in enumerate((s, t) for t in targets for s in actors if s != t)]
    if (len(targets) != 5 or len(targets) != len(set(targets)) or not set(targets) <= set(actors)
            or queries["source_order"] != actors or queries["pairs"] != expected_pairs
            or queries["role_cell_order"] != list(ROLE_CELLS) or queries["schema_version"] != SCHEMA
            or queries["world_id"] != archive["world_id"] or queries["archive_sha256"] != archive["archive_sha256"]
            or queries["snapshot_at"] != public_ontology()["snapshot_at"]
            or instruction.get("archive_sha256") != archive["archive_sha256"]
            or instruction.get("relationship_queries_sha256") != canonical_hash(queries)):
        raise ValueError("Incomplete, reordered or mismatched candidate/role grid")
    restored, names = [], set()
    for view in instruction.get("source_views", []):
        _keys(view, ("file", "raw_sha256", "record_count"), "source view")
        name = view["file"]
        if not isinstance(name, str) or not re.fullmatch(r"sources_[0-9]+\.json", name) or name in names or name not in paths:
            raise ValueError("Invalid lossless source view")
        names.add(name)
        payload = read(paths[name])
        _keys(payload, ("columns", "rows"), "source table")
        if (raw_hash(paths[name]) != view["raw_sha256"] or len(payload["rows"]) != view["record_count"]
                or len(payload["columns"]) != len(set(payload["columns"]))
                or any(len(row) != len(payload["columns"]) for row in payload["rows"])):
            raise ValueError("Source table does not preserve its complete content")
        restored.extend(dict(zip(payload["columns"], row)) for row in payload["rows"])
    if restored != archive["records"] or set(paths) != names | {"public_archive.json", "relationship_queries.json", "reader_instruction.json"}:
        raise ValueError("All complete public sources and only authorized inputs are required")
    return {"directory": directory, "archive": archive, "queries": queries, "instruction": instruction,
            "input_paths": {**paths, "input_manifest.json": directory / "input_manifest.json"}}


def validate_output(job, output):
    _keys(output, ("relationship_queries_sha256", "pairs"), "relationship output")
    queries = job["queries"]
    if output["relationship_queries_sha256"] != canonical_hash(queries) or not isinstance(output["pairs"], list):
        raise ValueError("Output binds another candidate query grid")
    expected = {p["pair_id"] for p in queries["pairs"]}
    seen, sources = set(), {r["record_id"] for r in job["archive"]["records"]}
    for row in output["pairs"]:
        _keys(row, ("pair_id", "acquaintance_probability", "role_probabilities", "evidence_ids", "reason"), "pair probability")
        if row["pair_id"] not in expected or row["pair_id"] in seen:
            raise ValueError("Unknown or repeated pair judgment")
        seen.add(row["pair_id"])
        role = row["role_probabilities"]
        if not isinstance(role, list) or len(role) != len(ROLE_CELLS):
            raise ValueError("Every pair requires sixteen actual role-event judgments; missing is not zero")
        values = [row["acquaintance_probability"]] + role
        if any(isinstance(p, bool) or not isinstance(p, (int, float)) or not math.isfinite(p) or not 0 <= p <= 1 for p in values):
            raise ValueError("Actual finite event probabilities in [0,1] required")
        p = row["acquaintance_probability"]
        if max(role) > p + 1e-9 or sum(role) < p - 1e-9:
            raise ValueError("Role events and their acquaintance union have inconsistent probability bounds")
        evidence = row["evidence_ids"]
        if not isinstance(evidence, list) or any(not isinstance(s, str) for s in evidence) or len(evidence) != len(set(evidence)) or not set(evidence) <= sources:
            raise ValueError("Evidence must cite distinct available public source IDs")
        if not isinstance(row["reason"], str) or not row["reason"].strip():
            raise ValueError("Actual reader reasoning is required")
    if seen != expected:
        raise ValueError("Every candidate pair requires an actual judgment; no default filling")
    return {"pairs": len(seen), "role_cells": len(seen) * len(ROLE_CELLS), "probabilities_changed": False}


def validate_execution(directory, output_path, receipt_path, *, purpose="actual"):
    job = read_job(directory, purpose=purpose)
    output, receipt = read(output_path), read(receipt_path)
    check = validate_output(job, output)
    actual = purpose == "actual"
    if (receipt.get("classification") != ("actual_reader_execution" if actual else "engineering_fixture")
            or receipt.get("configured_model") != ("gpt-6.1-sol" if actual else "mechanical_fixture_no_reader")
            or receipt.get("reasoning_effort") != ("low" if actual else None)
            or receipt.get("fork_turns") != "none" or not receipt.get("execution_id")
            or receipt.get("status") != "complete" or receipt.get("coverage_complete") is not True):
        raise ValueError("Complete actual fresh configured C1 execution required")
    expected = {name: raw_hash(path) for name, path in job["input_paths"].items()}
    if receipt.get("input_raw_sha256") != expected or receipt.get("output_raw_sha256") != raw_hash(output_path):
        raise ValueError("C1 execution must bind exact original input and output bytes")
    covered = receipt.get("reviewed_source_ids")
    wanted = {r["record_id"] for r in job["archive"]["records"]}
    if not isinstance(covered, list) or any(not isinstance(s, str) for s in covered) or len(covered) != len(set(covered)) or set(covered) != wanted:
        raise ValueError("Actual complete source reading must be recorded without duplicate IDs")
    return {"job": job, "output": output, "execution": receipt,
            "validation": {**check, "classification": receipt["classification"],
                           "input_hashes_verified": True, "output_raw_sha256": raw_hash(output_path),
                           "execution_raw_sha256": raw_hash(receipt_path),
                           "provider_identity_independently_attested": False,
                           "mechanical_read_receipt_is_not_semantic_understanding_proof": True}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    for name in ("root", "initial-directory", "output-directory", "freeze"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--allocation", required=True)
    v = sub.add_parser("validate")
    for name in ("directory", "output", "receipt"):
        v.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    import json
    result = (prepare(args.root, args.allocation, args.initial_directory, args.output_directory, read(args.freeze))
              if args.command == "prepare" else validate_execution(args.directory, args.output, args.receipt)["validation"])
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
