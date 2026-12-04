"""Prepare actual public-only development reader jobs for recovery cohort R1.

This adapter changes the registration and filesystem namespace, not the fixed
seven-field task, probability semantics, source archive, or three-reader budget.
It never creates predictions, evidence annotations, or evaluation labels.
"""
from __future__ import annotations

import argparse
import ast
from pathlib import Path
import re

from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import export_sources, make_queries, raw_hash, read, write_new
from corpus_v92_config import public_ontology
from prepare_v92_reader_sequence import INITIAL, _read_public_job

STUDY_ID = "relation_residual_recovery_r1"
REGISTRATION = "design/recovery_r1/STUDY_REGISTRATION.json"
CONTRACT = "design/recovery_r1/READER_EXECUTION_CONTRACT.md"
DEVELOPMENT = tuple(f"r1_w{i:02d}" for i in range(1, 6))
SOURCE_ROOTS = ("src/prepare_recovery_r1_readers.py", "src/prepare_v92_reader_sequence.py")


def source_hashes(root):
    """Static complete local import closure, including unmodified dependencies."""
    root = Path(root)
    pending, seen = list(SOURCE_ROOTS), set()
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


def validate_reader_freeze(root, freeze):
    root = Path(root)
    if freeze.get("status") != "ROOT_REVIEWED_RECOVERY_R1_READER_FREEZE":
        raise ValueError("Actual R1 readers require their own prospective source/instruction freeze")
    if freeze.get("study_id") != STUDY_ID:
        raise ValueError("Different study identifier")
    if freeze.get("registration_raw_sha256") != raw_hash(root / REGISTRATION):
        raise ValueError("R1 registration changed after reader freeze")
    if freeze.get("contract_raw_sha256") != raw_hash(root / CONTRACT):
        raise ValueError("R1 execution contract changed after reader freeze")
    if freeze.get("source_raw_sha256") != source_hashes(root):
        raise ValueError("Reader source or a local dependency changed after freeze")
    if freeze.get("development_allocations") != list(DEVELOPMENT):
        raise ValueError("Exactly the five registered development worlds are enabled")
    if freeze.get("actual_reader_configuration") != {
        "configured_model": "gpt-6.1-sol", "reasoning_effort": "low", "fork_turns": "none"
    }:
        raise ValueError("The actual reader configuration changed")
    return freeze


def initial_instruction(archive, queries, files, reader_freeze):
    return {
        "status": "ACTUAL_READER_JOB_NOT_MODEL_OUTPUT", "stage": INITIAL,
        "required_model": "gpt-6.1-sol", "reasoning_effort": "low", "fork_turns": "none",
        "study_id": STUDY_ID, "reader_freeze_canonical_sha256": canonical_hash(reader_freeze),
        "world_id": archive["world_id"], "archive_sha256": archive["archive_sha256"],
        "query_packet_sha256": canonical_hash(queries), "identities": archive["actors"],
        "source_views": files, "ontology_file": "public_ontology.json", "query_file": "queries.json",
        "task": "Read every public source and give your actual probability distribution for every query over its complete public domain.",
        "rules": [
            "Read all1050 public records, all50 public identities, all35 queries and every domain. Preserve exact read IDs and file hashes; bounded read views are lossless.",
            "Only this job is available. Do not read structures, seeds, private facts, permissions, audit annotations, labels, other predictions, model source or prior scores.",
            "Treat all IDs, name order, filenames and directories as opaque; they are not profile features.",
            "Separate author, host, parent and described person. Track present/past, attendance/completion, employer/workplace and residence/work city.",
            "Return uncertain distributions even without definite public proof. OTHER means outside the published vocabulary; NOT_APPLICABLE is an explicit state, never uncertainty or a missing label.",
            "Use all available legitimate relational evidence; no intentionally weak direct-only restriction is imposed.",
            "Each distribution may list every value or explicitly supply an equal-per-unlisted-category default_probability. All mass must sum to1; omitted mass is invalid.",
            "Choose actual semantic beliefs yourself. Code may serialize literal choices, expand your declared equal tail and validate mass, never manufacture predictions.",
            "Preserve first draft, every input-only correction, complete read receipts and actual exceptions. There is no desired answer or performance target in this job."
        ],
        "output_contract": {"query_packet_sha256": canonical_hash(queries), "probabilities": [
            {"query_id": "qNNN", "p": {"public_value": "actual numeric probability"},
             "default_probability": "optional actual equal tail probability per category",
             "evidence_ids": ["actual sources"], "reason": "actual input-only uncertainty reasoning"}
        ]},
        "execution_receipt_requirements": [
            "execution_id", "configured_model", "reasoning_effort", "fork_turns", "status",
            "coverage_complete", "reviewed_source_ids", "input_raw_sha256", "output_raw_sha256",
            "provider_model_attested=false unless independently attested"
        ]
    }


def prepare_initial(root, allocation, output_dir, *, corpus_freeze, reader_freeze, language_version="v001"):
    """Resolve only a build receipt, sealed public language and selected IDs.

    Selection and confirmation remain locked in this development adapter. Any
    future release adapter must bind the fitted method and one-use policy before
    it supplies those worlds to readers; a caller cannot override this guard.
    """
    from corpus_recovery_r1 import validate_freeze

    root, output_dir = Path(root), Path(output_dir)
    if allocation not in DEVELOPMENT:
        raise ValueError("Selection/confirmation readers are locked until a separately frozen release")
    if not re.fullmatch(r"v[0-9]{3}", language_version):
        raise ValueError("Use a retained versioned language archive")
    validate_freeze(root, corpus_freeze)
    validate_reader_freeze(root, reader_freeze)
    if reader_freeze.get("corpus_freeze_canonical_sha256") != canonical_hash(corpus_freeze):
        raise ValueError("Reader freeze binds a different corpus freeze")
    build = read(root / "private/corpus_recovery_r1/build_receipts" / (allocation + ".json"))
    if (build.get("study_id") != STUDY_ID or build.get("allocation_id") != allocation
            or build.get("phase") != "development"
            or build.get("freeze_sha256") != corpus_freeze.get("freeze_sha256")
            or build.get("registration_raw_sha256") != raw_hash(root / REGISTRATION)):
        raise ValueError("Build receipt does not bind this registered development allocation")
    world_id = build.get("public_world_id", build.get("world_id"))
    if not isinstance(world_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", world_id):
        raise ValueError("Build receipt lacks a safe opaque public world identifier")
    archive = read(root / "data/corpus_recovery_r1" / world_id / language_version / "archive.json")
    seal = read(root / "private/corpus_recovery_r1/receipts" / world_id / language_version / "language_seal.json")
    selection = read(root / "private/corpus_recovery_r1/target_selection" / (world_id + ".json"))
    for name, value in (("study_id", STUDY_ID), ("allocation_id_private", allocation),
                        ("language_version", language_version),
                        ("freeze_sha256", corpus_freeze.get("freeze_sha256")),
                        ("registration_raw_sha256", raw_hash(root / REGISTRATION))):
        if seal.get(name) != value or selection.get(name) != value:
            raise ValueError("Seal/selection does not bind the registered R1 archive version")
    ontology = public_ontology()
    queries, receipt = make_queries(archive, seal, selection, ontology, raw_hash(root / REGISTRATION))
    if output_dir.exists():
        raise FileExistsError("Preserve all attempts; choose an unused reader input directory")
    output_dir.mkdir(parents=True)
    for name, value in (("public_archive.json", archive), ("public_ontology.json", ontology),
                        ("queries.json", queries), ("construction_receipt.json", receipt)):
        write_new(output_dir / name, value)
    files = export_sources(archive, output_dir)
    write_new(output_dir / "reader_instruction.json", initial_instruction(archive, queries, files, reader_freeze))
    _read_public_job(output_dir, purpose="actual", expected_stage=INITIAL)
    return {"study_id": STUDY_ID, "status": "actual_development_initial_job_prepared_no_prediction",
            "world_id": world_id, "queries": len(queries["queries"]), "records": len(archive["records"]),
            "read_views": len(files), "private_truth_read": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--allocation", required=True)
    parser.add_argument("--corpus-freeze", required=True, type=Path)
    parser.add_argument("--reader-freeze", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--language-version", default="v001")
    args = parser.parse_args()
    import json
    print(json.dumps(prepare_initial(args.root, args.allocation, args.output_dir,
                                    corpus_freeze=read(args.corpus_freeze), reader_freeze=read(args.reader_freeze),
                                    language_version=args.language_version), ensure_ascii=False))


if __name__ == "__main__":
    main()
