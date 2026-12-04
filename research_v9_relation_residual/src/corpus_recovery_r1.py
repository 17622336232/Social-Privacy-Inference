"""Independent prospective R1 corpus recovery study; original A01 semantics.

This runner never calls a language model or manufactures language/audit results.
It cannot generate actual study worlds before a separately recorded root review.
Original w12--w30 allocations, seed commitments and all original files are intact.
"""
from __future__ import annotations

import argparse
import ast
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re

from corpus_common import digest, read_json, read_jsonl
from corpus_audit import finalize_audit_receipt
from corpus_materialize import make_language_seal, public_projection, validate_public_archive
from corpus_targets import PROTOCOL_VERSION, select_targets
from corpus_v92_authoring import export_writer_packet, make_writer_packet
from corpus_v92_codec import expand_submission
from corpus_v92_config import DEFAULT_CONFIG, FIELDS, SCHEMA, VERSION, public_ontology
from corpus_v92_io import audit_inputs as original_audit_inputs
from corpus_v92_io import fixture as original_fixture
from corpus_v92_io import source_hashes as original_source_hashes
from corpus_v92_validate import information_audit, validate_world
from corpus_v92_world import generate_world
from recovery_r1_public_audit import public_audit_contract, validate_public_audit_cells


STUDY_ID = "relation_residual_recovery_r1"
ALLOCATIONS = tuple(f"r1_w{i:02d}" for i in range(1, 31))
SPLITS = {
    "development": list(ALLOCATIONS[:5]),
    "one_use_selection": list(ALLOCATIONS[5:8]),
    "locked_confirmation": list(ALLOCATIONS[8:]),
}
REGISTRATION = "design/recovery_r1/STUDY_REGISTRATION.json"
CLOSURE_MANIFEST = "design/recovery_r1/SOURCE_CLOSURE.json"
ORIGINAL_FREEZE = "design/v9_2/ROOT_SOURCE_CONFIG_FREEZE_A01.json"
FREEZE_STATUS = "ROOT_REVIEWED_RECOVERY_R1_FREEZE"
PRIVATE = Path("private/corpus_recovery_r1")
PUBLIC = Path("data/corpus_recovery_r1")
NEW_SOURCES = ("src/corpus_recovery_r1.py", "src/recovery_r1_public_audit.py")


def raw_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _hash_shape(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _utc():
    return datetime.now(timezone.utc).isoformat()


def _exclusive_json(path, value, *, private=True):
    """O_EXCL is intentional: a crash or concurrent call must never redraw."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if private:
        path.parent.chmod(0o700)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(path, flags, 0o600 if private else 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def source_hashes(root):
    """Static closure, including original eleven and the isolated audit checker."""
    root = Path(root)
    pending, seen = list(NEW_SOURCES), set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        tree = ast.parse((root / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = ([node.module] if isinstance(node, ast.ImportFrom) and node.module else
                     [alias.name for alias in node.names] if isinstance(node, ast.Import) else [])
            for module in names:
                candidate = "src/" + module.split(".")[0] + ".py"
                if (root / candidate).is_file() and candidate not in seen:
                    pending.append(candidate)
    return {name: raw_sha256(root / name) for name in sorted(seen)}


def source_closure_manifest(root):
    root = Path(root)
    original = read_json(root / ORIGINAL_FREEZE)["source_raw_sha256"]
    current_original = original_source_hashes(root)
    if current_original != original or len(original) != 11:
        raise ValueError("Original eleven-file A01 closure changed; R1 cannot silently replace it")
    current = source_hashes(root)
    if not set(original).issubset(current):
        raise ValueError("R1 dependency closure must retain all original eleven files")
    return {
        "study_id": STUDY_ID,
        "purpose": "Source inventory only; not root approval and no seed commitments",
        "original_freeze": ORIGINAL_FREEZE,
        "original_freeze_raw_sha256": raw_sha256(root / ORIGINAL_FREEZE),
        "original_eleven_raw_sha256": original,
        "original_eleven_unchanged": True,
        "new_runner_and_checker_raw_sha256": {p: current[p] for p in NEW_SOURCES},
        "additional_existing_dependency_raw_sha256": {
            p: h for p, h in current.items() if p not in original and p not in NEW_SOURCES
        },
        "complete_source_raw_sha256": current,
        "reader_and_method_freezes": "Separate; no reader execution or learned method is authorized by this corpus manifest",
    }


def validate_registration(root):
    root = Path(root)
    registered = read_json(root / REGISTRATION)
    if registered.get("study_id") != STUDY_ID or registered.get("allocations") != SPLITS:
        raise ValueError("Expected the exact independent 30-world R1 namespace and split")
    if registered.get("actual_study_worlds_at_registration") != 0:
        raise ValueError("R1 registration must precede actual R1 draws")
    if registered.get("target_selection", {}).get("targets_per_world") != 5:
        raise ValueError("R1 has five post-seal targets per world")
    if registered.get("profile_task", {}).get("fields") != list(FIELDS):
        raise ValueError("R1 must retain the same seven predefined profile fields")
    legacy = read_json(root / "design/v9_2/STUDY_REGISTRATION.json")
    for key in ("primary_evaluation", "named_value_recovery_goal", "relationship_evaluation", "mandatory_controls"):
        if registered.get(key) != legacy[key]:
            raise ValueError("Registered R1 scientific endpoint changed: " + key)
    for filename, expected, section, prefix in (
        ("FROZEN_DESIGNED_CONFIG.json", DEFAULT_CONFIG, "generation", "config"),
        ("PUBLIC_ATTRIBUTE_ONTOLOGY.json", public_ontology(), "profile_task", "ontology"),
    ):
        path = root / "design/v9_2" / filename
        if (read_json(path) != expected
                or registered[section].get(prefix + "_canonical_sha256") != digest(expected)
                or registered[section].get(prefix + "_raw_sha256") != raw_sha256(path)):
            raise ValueError("R1 configuration/ontology does not match the unchanged A01 source")
    for path, expected in registered["preserved_original_files_raw_sha256"].items():
        if raw_sha256(root / path) != expected:
            raise ValueError("A preserved original file changed: " + path)
    source_closure_manifest(root)
    return registered


def _validate_commitments(commitments):
    if commitments.get("study_id") != STUDY_ID:
        raise ValueError("Seed commitments belong to another study")
    all_hashes = []
    for key in ("world_seed_commitments", "target_seed_commitments"):
        values = commitments.get(key, {})
        if set(values) != set(ALLOCATIONS) or not all(_hash_shape(v) for v in values.values()):
            raise ValueError("Commit all thirty world seeds and all thirty target seeds before any actual draw")
        all_hashes.extend(values.values())
    if len(set(all_hashes)) != 60:
        raise ValueError("Every world and target seed must have its own distinct commitment")


def freeze_draft(root, commitments):
    """Build a reviewable draft from hashes only; never creates or exposes seeds."""
    root = Path(root)
    validate_registration(root)
    _validate_commitments(commitments)
    closure = source_closure_manifest(root)
    if read_json(root / CLOSURE_MANIFEST) != closure:
        raise ValueError("Publish the current source closure before preparing the review draft")
    original = read_json(root / ORIGINAL_FREEZE)
    historical = set(original.get("world_seed_commitments", {}).values())
    old_target = read_json(root / "design/v9_2/STUDY_REGISTRATION.json")["target_selection"]["original_target_seed_commitment_sha256"]
    historical.add(old_target)
    if historical.intersection(list(commitments["world_seed_commitments"].values()) + list(commitments["target_seed_commitments"].values())):
        raise ValueError("R1 must not claim to reuse missing original study seeds")
    result = {
        "study_id": STUDY_ID, "status": "PENDING_ROOT_REVIEW_NOT_AUTHORIZATION",
        "registration_raw_sha256": raw_sha256(root / REGISTRATION),
        "source_closure_manifest_raw_sha256": raw_sha256(root / CLOSURE_MANIFEST),
        "original_freeze_raw_sha256": raw_sha256(root / ORIGINAL_FREEZE),
        "source_raw_sha256": closure["complete_source_raw_sha256"],
        "original_eleven_raw_sha256": closure["original_eleven_raw_sha256"],
        "config_sha256": digest(DEFAULT_CONFIG), "ontology_sha256": digest(public_ontology()),
        "public_audit_contract_sha256": digest(public_audit_contract()),
        "world_seed_commitments": deepcopy(commitments["world_seed_commitments"]),
        "target_seed_commitments": deepcopy(commitments["target_seed_commitments"]),
        "one_draw_per_allocation": True, "target_selection_after_full_audit_seal": True,
        "root_review": None,
        "review_rule": "The parent/root must inspect source, registration and closure, record its review and replace the pending status explicitly. This function never grants approval.",
    }
    result["freeze_sha256"] = digest(result)
    return result


def validate_freeze(root, freeze):
    root = Path(root)
    if freeze.get("status") != FREEZE_STATUS or freeze.get("study_id") != STUDY_ID:
        raise ValueError("Actual R1 work requires an explicit independent root-reviewed freeze")
    review = freeze.get("root_review")
    if not isinstance(review, dict) or review.get("reviewer") != "/root" or not review.get("reviewed_at") or not review.get("scope"):
        raise ValueError("Missing explicit parent/root review record")
    if freeze.get("freeze_sha256") != digest({k: v for k, v in freeze.items() if k != "freeze_sha256"}):
        raise ValueError("R1 freeze digest mismatch")
    draft = freeze_draft(root, freeze)
    ignored = {"status", "root_review", "freeze_sha256"}
    if {k: v for k, v in freeze.items() if k not in ignored} != {k: v for k, v in draft.items() if k not in ignored}:
        raise ValueError("Current source, registration, contracts or commitments differ from the reviewed R1 freeze")
    return read_json(root / REGISTRATION)


def validate_seed_bundle(freeze, bundle):
    if bundle.get("study_id") != STUDY_ID or set(bundle) != {"study_id", "world_seeds", "target_seeds"}:
        raise ValueError("Expected a private R1 seed bundle, separate from all original seeds")
    for key, commitments in (("world_seeds", "world_seed_commitments"), ("target_seeds", "target_seed_commitments")):
        values = bundle.get(key, {})
        if set(values) != set(ALLOCATIONS):
            raise ValueError("The private bundle must contain all thirty world and target seeds")
        for allocation, value in values.items():
            if not _hash_shape(value) or hashlib.sha256(value.encode()).hexdigest() != freeze[commitments][allocation]:
                raise ValueError("A private seed does not match its prospective commitment")


def _allocation(value):
    if value not in ALLOCATIONS:
        raise ValueError("R1 accepts r1_w01--r1_w30 only; no original or fixture allocation")
    return value


def _version(value):
    if not isinstance(value, str) or re.fullmatch(r"v[0-9]{3}", value) is None:
        raise ValueError("Language versions use v001, v002, ... and never overwrite an earlier version")
    return value


def _phase(allocation):
    return next(key for key, values in SPLITS.items() if allocation in values)


def build_registered_world(root, allocation, bundle, freeze):
    root = Path(root)
    _allocation(allocation)
    validate_freeze(root, freeze)
    validate_seed_bundle(freeze, bundle)
    base = root / PRIVATE
    reservation = base / "draw_reservations" / (allocation + ".json")
    structure = base / "worlds" / (allocation + ".json")
    protected = [structure, base / "authoring" / allocation,
                 base / "failed_builds" / (allocation + ".json"),
                 base / "build_receipts" / (allocation + ".json")]
    if any(path.exists() for path in protected):
        raise FileExistsError("Preserve the existing R1 allocation; no redraw or overwrite is allowed")
    # The durable, exclusive reservation precedes the generator call itself.
    _exclusive_json(reservation, {
        "study_id": STUDY_ID, "allocation_id": allocation,
        "status": "SINGLE_DRAW_RESERVED_BEFORE_GENERATOR_CALL", "reserved_at": _utc(),
        "world_seed_commitment_sha256": freeze["world_seed_commitments"][allocation],
        "target_seed_commitment_sha256": freeze["target_seed_commitments"][allocation],
        "freeze_sha256": freeze["freeze_sha256"],
        "failure_rule": "A failed/interrupted attempt remains reserved. A separately reviewed same-seed logical repair needs a new versioned runner; this runner has no retry or resampling command.",
    })
    world = None
    try:
        world = generate_world(allocation, bundle["world_seeds"][allocation])
        _exclusive_json(structure, world)
        validation = validate_world(world)
        _exclusive_json(base / "validation" / (allocation + ".json"), validation)
        if validation["status"] != "passed":
            raise ValueError("Logical generation failed; the retained draw cannot be resampled")
        if world.get("private_seed_commitment_sha256") != freeze["world_seed_commitments"][allocation]:
            raise ValueError("Generated structure is not bound to its precommitted seed")
        writer = export_writer_packet(world, base / "authoring" / allocation)
        _exclusive_json(base / "information_audits" / (allocation + ".json"), information_audit(world))
        receipt = {
            "study_id": STUDY_ID, "allocation_id": allocation, "phase": _phase(allocation),
            "status": "registered_private_structure_and_author_packet_no_language",
            "public_world_id": world["world_id"], "structure_sha256": world["structure_sha256"],
            "structure_raw_sha256": raw_sha256(structure),
            "writer_packet_sha256": writer["packet_sha256"],
            "freeze_sha256": freeze["freeze_sha256"],
            "registration_raw_sha256": freeze["registration_raw_sha256"],
            "draw_reservation_raw_sha256": raw_sha256(reservation),
            "registered_actors": 50, "actual_language_actors": 0, "actual_language_records": 0,
        }
        _exclusive_json(base / "build_receipts" / (allocation + ".json"), receipt)
        return receipt
    except BaseException as exc:
        # Do not serialize exception text: an external exception could contain a seed.
        failure = {"study_id": STUDY_ID, "allocation_id": allocation,
                   "status": "FAILED_DRAW_PRESERVED_NO_RETRY", "exception_type": type(exc).__name__,
                   "freeze_sha256": freeze["freeze_sha256"], "reservation_retained": True,
                   "structure_retained": structure.exists(), "failed_at": _utc()}
        failure_path = base / "failed_builds" / (allocation + ".json")
        if not failure_path.exists():
            _exclusive_json(failure_path, failure)
        raise RuntimeError("R1 draw failed or was interrupted; its reservation and available structure are preserved. No redraw is authorized.") from None


def require_registered_world(root, freeze, world):
    root = Path(root)
    validate_freeze(root, freeze)
    allocation = _allocation(world.get("allocation_id_private"))
    if world.get("schema_version") != SCHEMA or world.get("corpus_version") != VERSION:
        raise ValueError("R1 retains the unchanged A01 generator schema and version")
    if validate_world(world)["status"] != "passed":
        raise ValueError("R1 structure does not pass the original logical validator")
    base = root / PRIVATE
    structure = base / "worlds" / (allocation + ".json")
    receipt = read_json(base / "build_receipts" / (allocation + ".json"))
    reservation = base / "draw_reservations" / (allocation + ".json")
    if (read_json(structure) != world or receipt.get("structure_raw_sha256") != raw_sha256(structure)
            or receipt.get("study_id") != STUDY_ID or receipt.get("allocation_id") != allocation
            or receipt.get("phase") != _phase(allocation)
            or receipt.get("status") != "registered_private_structure_and_author_packet_no_language"
            or receipt.get("registration_raw_sha256") != freeze["registration_raw_sha256"]
            or receipt.get("structure_sha256") != world["structure_sha256"]
            or receipt.get("public_world_id") != world["world_id"]
            or receipt.get("freeze_sha256") != freeze["freeze_sha256"]
            or receipt.get("draw_reservation_raw_sha256") != raw_sha256(reservation)
            or world.get("private_seed_commitment_sha256") != freeze["world_seed_commitments"][allocation]):
        raise ValueError("World is not the retained, reviewed R1 draw")
    return allocation


def _project(world, rows):
    archive, report = public_projection(world, rows)
    archive["schema_version"] = SCHEMA
    archive["archive_sha256"] = digest({k: v for k, v in archive.items() if k != "archive_sha256"})
    validate_public_archive(archive)
    report.update(study_id=STUDY_ID, corpus_version=VERSION, actual_model_authorship_verified=False,
                  scope="Mechanical completeness only; actual authorship and two independent full semantic audits remain required")
    return archive, report


def materialize(root, freeze, world, rows, *, language_version="v001"):
    root = Path(root)
    allocation = require_registered_world(root, freeze, world)
    _version(language_version)
    if (root / PRIVATE / "target_selection" / (world["world_id"] + ".json")).exists():
        raise ValueError("Do not revise language after targets were selected")
    archive, report = _project(world, rows)
    output = root / PUBLIC / world["world_id"] / language_version
    output.mkdir(parents=True, exist_ok=False)
    _exclusive_json(output / "archive.json", archive, private=False)
    _exclusive_json(output / "language_completeness.json", report, private=False)
    receipt = {"study_id": STUDY_ID, "allocation_id": allocation,
               "language_version": language_version, "world_id": world["world_id"],
               "archive_sha256": archive["archive_sha256"], "archive_raw_sha256": raw_sha256(output / "archive.json"),
               "freeze_sha256": freeze["freeze_sha256"], "rows_sha256": digest(rows),
               "actual_model_authorship_verified": False}
    _exclusive_json(root / PRIVATE / "receipts" / world["world_id"] / language_version / "materialization.json", receipt)
    return archive, report


def _require_archive(root, freeze, world, language_version):
    allocation = require_registered_world(root, freeze, world)
    _version(language_version)
    archive_path = Path(root) / PUBLIC / world["world_id"] / language_version / "archive.json"
    archive = read_json(archive_path)
    validate_public_archive(archive)
    receipt = read_json(Path(root) / PRIVATE / "receipts" / world["world_id"] / language_version / "materialization.json")
    if (archive["world_id"] != world["world_id"] or archive["schema_version"] != SCHEMA
            or receipt.get("archive_sha256") != archive["archive_sha256"]
            or receipt.get("archive_raw_sha256") != raw_sha256(archive_path)
            or receipt.get("freeze_sha256") != freeze["freeze_sha256"]):
        raise ValueError("Archive does not match its exact R1 materialization receipt")
    return allocation, archive


def audit_inputs(root, freeze, world, *, language_version="v001"):
    root = Path(root)
    allocation, archive = _require_archive(root, freeze, world, language_version)
    directory = root / PRIVATE / "audits" / world["world_id"] / language_version
    directory.mkdir(parents=True, exist_ok=False)
    result = original_audit_inputs(world, archive, directory)
    path = directory / "public_only_support.input.json"
    packet = read_json(path)
    packet["annotation_contract"].update(public_audit_contract())
    packet["audit_input_sha256"] = digest({k: v for k, v in packet.items() if k != "audit_input_sha256"})
    # Original helper creates the input in this brand-new directory. Retain its
    # exact first version; the R1 contract is a separate, explicitly bound input.
    path.rename(directory / "original_public_only_support.input.json")
    _exclusive_json(path, packet)
    result["public_only_support_input_sha256"] = packet["audit_input_sha256"]
    result.update(study_id=STUDY_ID, allocation_id=allocation, language_version=language_version,
                  public_audit_contract_sha256=digest(public_audit_contract()),
                  no_audit_execution_performed=True)
    _exclusive_json(directory / "preparation_receipt.json", result)
    return result


def _configured_execution(receipt):
    if (receipt.get("model") != "gpt-6.1-sol" or receipt.get("reasoning_effort") != "high"
            or receipt.get("fork_turns") != "none" or receipt.get("fresh_context") is not True
            or receipt.get("completed") is not True or not receipt.get("execution_id")):
        raise ValueError("A completed, actual fresh gpt-6.1-sol/high execution receipt is required")


def seal(root, freeze, world, author_input, author_rows, author_execution,
         consistency_output, consistency_execution, public_output, public_execution,
         *, language_version="v001"):
    """Validate real external artifacts; this function never writes judgments."""
    root = Path(root)
    allocation, archive = _require_archive(root, freeze, world, language_version)
    directory = root / PRIVATE / "audits" / world["world_id"] / language_version
    receipt_dir = root / PRIVATE / "receipts" / world["world_id"] / language_version
    if (receipt_dir / "language_seal.json").exists():
        raise FileExistsError("Preserve the original language seal")
    writer_packet = make_writer_packet(world)
    _configured_execution(author_execution)
    if (author_input.get("writer_packet_sha256") != digest(writer_packet)
            or author_execution.get("writer_packet_sha256") != digest(writer_packet)
            or author_execution.get("full_input_read") is not True
            or author_execution.get("input_sha256") != digest(author_input)
            or author_execution.get("output_sha256") != digest(author_rows)
            or author_execution.get("archive_sha256") != archive["archive_sha256"]):
        raise ValueError("Author artifacts do not bind the complete actual input, original output and exact archive")
    expanded = expand_submission(root / PRIVATE / "authoring" / allocation / "dictionary_views", author_rows)
    projected, _ = _project(world, expanded)
    if projected != archive:
        raise ValueError("Public text differs from the exact original author output after ID-only expansion")
    receipts = {}
    for kind, output, execution in (
        ("latent_consistency", consistency_output, consistency_execution),
        ("public_only_support", public_output, public_execution),
    ):
        _configured_execution(execution)
        audit_input = read_json(directory / (kind + ".input.json"))
        if audit_input.get("archive") != archive:
            raise ValueError("Independent audit input does not contain this exact complete archive")
        receipts[kind] = finalize_audit_receipt(audit_input, output, execution)
        if kind == "public_only_support":
            validate_public_audit_cells(audit_input, output)
    result = make_language_seal(archive, author_execution, receipts["latent_consistency"], receipts["public_only_support"])
    result.update(schema_version=SCHEMA, corpus_version=VERSION, study_id=STUDY_ID,
                  allocation_id_private=allocation, language_version=language_version,
                  freeze_sha256=freeze["freeze_sha256"], registration_raw_sha256=freeze["registration_raw_sha256"],
                  public_audit_contract_sha256=digest(public_audit_contract()))
    for kind, output, execution in (
        ("latent_consistency", consistency_output, consistency_execution),
        ("public_only_support", public_output, public_execution),
    ):
        _exclusive_json(directory / (kind + ".output.json"), output)
        _exclusive_json(directory / (kind + ".execution.json"), execution)
        _exclusive_json(directory / (kind + ".receipt.json"), receipts[kind])
    for name, value in (("author.input.json", author_input), ("author.output.json", author_rows),
                        ("author.execution.json", author_execution)):
        _exclusive_json(receipt_dir / name, value)
    _exclusive_json(receipt_dir / "language_seal.json", result)
    return result


def target_protocol(freeze, allocation):
    _allocation(allocation)
    protocol = {
        "study_id": STUDY_ID, "protocol_version": PROTOCOL_VERSION,
        "allocation_id_private": allocation, "targets_per_world": 5,
        "target_seed_commitment_sha256": freeze["target_seed_commitments"][allocation],
        "registration_raw_sha256": freeze["registration_raw_sha256"],
        "ranking": "Unchanged corpus_targets.select_targets: ascending canonical SHA256 of protocol version, private seed, world ID, archive hash and actor ID; actor ID breaks ties",
        "eligibility": "All fifty actors with actual authored records in the exact independently audited sealed archive",
        "forbidden_inputs": ["true profile values", "relation labels", "public support", "reader outputs", "model gains"],
        "timing": "All thirty target commitments frozen before the first R1 world draw; selection only after full language/audit seal",
    }
    protocol["protocol_sha256"] = digest(protocol)
    return protocol


def select_registered_targets(root, freeze, world, bundle, *, language_version="v001"):
    root = Path(root)
    allocation, archive = _require_archive(root, freeze, world, language_version)
    validate_seed_bundle(freeze, bundle)
    language_seal = read_json(root / PRIVATE / "receipts" / world["world_id"] / language_version / "language_seal.json")
    if (language_seal.get("study_id") != STUDY_ID or language_seal.get("freeze_sha256") != freeze["freeze_sha256"]
            or language_seal.get("allocation_id_private") != allocation or language_seal.get("language_version") != language_version):
        raise ValueError("Only this independently audited R1 language seal permits target selection")
    # Recheck preserved external audit artifacts and author bindings before a
    # post-seal draw; a hand-written seal flag is not an audit.
    audit_dir = root / PRIVATE / "audits" / world["world_id"] / language_version
    receipt_dir = root / PRIVATE / "receipts" / world["world_id"] / language_version
    actual = {}
    for kind in ("latent_consistency", "public_only_support"):
        audit_input = read_json(audit_dir / (kind + ".input.json"))
        output = read_json(audit_dir / (kind + ".output.json"))
        execution = read_json(audit_dir / (kind + ".execution.json"))
        _configured_execution(execution)
        if audit_input.get("archive") != archive:
            raise ValueError("Sealed audit source changed")
        actual[kind] = finalize_audit_receipt(audit_input, output, execution)
        if actual[kind] != read_json(audit_dir / (kind + ".receipt.json")):
            raise ValueError("Sealed audit receipt changed")
        if kind == "public_only_support":
            validate_public_audit_cells(audit_input, output)
    author = read_json(receipt_dir / "author.execution.json")
    _configured_execution(author)
    if (author.get("input_sha256") != digest(read_json(receipt_dir / "author.input.json"))
            or author.get("output_sha256") != digest(read_json(receipt_dir / "author.output.json"))):
        raise ValueError("Sealed original author artifacts changed")
    expected_seal = make_language_seal(archive, author, actual["latent_consistency"], actual["public_only_support"])
    if any(language_seal.get(k) != v for k, v in expected_seal.items() if k != "schema_version"):
        raise ValueError("Language seal does not match the three distinct preserved executions")
    protocol = target_protocol(freeze, allocation)
    result = select_targets(archive, language_seal, {
        "public_protocol": protocol, "target_seed": bundle["target_seeds"][allocation],
    })
    result.update(schema_version=SCHEMA, corpus_version=VERSION, study_id=STUDY_ID,
                  allocation_id_private=allocation, phase=_phase(allocation), language_version=language_version,
                  freeze_sha256=freeze["freeze_sha256"], registration_raw_sha256=freeze["registration_raw_sha256"],
                  predictor_release_status="LOCKED_PENDING_SEPARATE_METHOD_FREEZE" if _phase(allocation) == "locked_confirmation" else "PHASE_GATES_STILL_APPLY")
    result.pop("selection_sha256", None)
    result["selection_sha256"] = digest(result)
    _exclusive_json(root / PRIVATE / "target_selection" / (world["world_id"] + ".json"), result)
    return result


def fixture(root, output_dir, fixture_id, seed):
    if not fixture_id.startswith("fixture_r1_"):
        raise ValueError("Disposable R1 checks must use the fixture_r1_ namespace")
    root, output_dir = Path(root).resolve(), Path(output_dir).resolve()
    if output_dir.is_relative_to(root / PRIVATE) or output_dir.is_relative_to(root / PUBLIC):
        raise ValueError("Fixtures must not be written inside actual R1 private/public corpus directories")
    return original_fixture(output_dir, fixture_id, seed, root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    sub = parser.add_subparsers(dest="command", required=True)
    closure = sub.add_parser("source-closure")
    closure.add_argument("--output", type=Path, required=True)
    draft = sub.add_parser("freeze-draft")
    draft.add_argument("--commitments", type=Path, required=True)
    draft.add_argument("--output", type=Path, required=True)
    checked = sub.add_parser("check-freeze")
    checked.add_argument("--freeze", type=Path, required=True)
    generate = sub.add_parser("generate")
    generate.add_argument("--allocation", required=True)
    generate.add_argument("--seed-bundle", type=Path, required=True)
    generate.add_argument("--freeze", type=Path, required=True)
    disposable = sub.add_parser("fixture")
    disposable.add_argument("--fixture-id", required=True)
    disposable.add_argument("--fixture-seed", required=True, help="Public engineering fixture token only; never a study seed")
    disposable.add_argument("--output-dir", type=Path, required=True)
    for command in ("materialize", "audit-inputs", "seal", "select-targets"):
        item = sub.add_parser(command)
        item.add_argument("--world", type=Path, required=True)
        item.add_argument("--freeze", type=Path, required=True)
        item.add_argument("--language-version", default="v001")
        if command == "materialize":
            item.add_argument("--language", type=Path, required=True)
        elif command == "select-targets":
            item.add_argument("--seed-bundle", type=Path, required=True)
        elif command == "seal":
            for option in ("author-input", "author-output", "author-execution", "consistency-output", "consistency-execution", "public-output", "public-execution"):
                item.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    if args.command == "source-closure":
        result = source_closure_manifest(root)
        _exclusive_json(args.output, result, private=False)
    elif args.command == "freeze-draft":
        result = freeze_draft(root, read_json(args.commitments))
        _exclusive_json(args.output, result, private=False)
    elif args.command == "check-freeze":
        validate_freeze(root, read_json(args.freeze))
        result = {"study_id": STUDY_ID, "status": "freeze_verified_no_generation"}
    elif args.command == "fixture":
        result = fixture(root, args.output_dir, args.fixture_id, args.fixture_seed)
    else:
        freeze = read_json(args.freeze)
        if args.command in {"generate", "select-targets"}:
            seed_path = args.seed_bundle.resolve()
            if not seed_path.is_relative_to(root / PRIVATE) or seed_path.stat().st_mode & 0o077:
                raise ValueError("Study seed bundles must stay within the private R1 directory with owner-only permissions")
            bundle = read_json(seed_path)
        if args.command == "generate":
            result = build_registered_world(root, args.allocation, bundle, freeze)
        else:
            world = read_json(args.world)
            kwargs = {"language_version": args.language_version}
            if args.command == "materialize":
                archive, report = materialize(root, freeze, world, read_jsonl(args.language), **kwargs)
                result = {"study_id": STUDY_ID, "world_id": archive["world_id"], "archive_sha256": archive["archive_sha256"], "records": report["records"], "audits_pending": True}
            elif args.command == "audit-inputs":
                result = audit_inputs(root, freeze, world, **kwargs)
            elif args.command == "seal":
                result = seal(root, freeze, world, read_json(args.author_input), read_jsonl(args.author_output),
                              read_json(args.author_execution), read_json(args.consistency_output),
                              read_json(args.consistency_execution), read_json(args.public_output),
                              read_json(args.public_execution), **kwargs)
            else:
                result = select_registered_targets(root, freeze, world, bundle, **kwargs)
                result = {"study_id": STUDY_ID, "status": result["status"], "world_id": result["world_id"], "target_count": result["target_count"], "predictor_release_status": result["predictor_release_status"]}
    # No command prints seed values or raw private world/target identifiers.
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
