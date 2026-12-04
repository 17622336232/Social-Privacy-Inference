"""Five-world R1 ingestion for the added public-completion reader sequence.

This runner invokes no reader. Actual fitting requires both the original
reader/audit chain and the added ledger/completion/strong chain to revalidate.
The unchanged evidence-only computational loop receives the *new* strong output.
Recorded hashes and context identifiers are not provider/semantic attestations.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import raw_hash, read, write_new
import prepare_v92_reader_sequence as sequence
import public_pair_completion_r1 as completion
import run_recovery_r1_development as original
import run_recovery_r1_evidence_only_development as compute


PROJECT = Path(__file__).resolve().parents[1]
SCHEMA = "recovery-r1-public-completion-development-1"
MANIFEST_SCHEMA = "recovery-r1-public-completion-manifest-1"
PLAN = "design/recovery_r1/PUBLIC_COMPLETION_DEVELOPMENT_RUNNER_V1.md"
PLAN_RAW_SHA256 = "ad031bfacb97a9394ea906d8eb097c311b9b6d4b87fb1a5a2ef54303b7d89441"
JOB_KEYS = ("ledger", "completion", "strong")
ARTIFACT_KEYS = ("ledger_output", "ledger_receipt", "completion_output", "completion_receipt",
                 "strong_output", "strong_receipt", "packet", "assembly_receipt")
AUTHORITY_RECEIPTS = ("author_receipt", "consistency_receipt", "public_audit_execution")
ORIGINAL_READER_RECEIPTS = ("initial_receipt", "evidence_receipt", "strong_receipt")

# These local source/plan versions are explicit, not an environment attestation.
# The completion module also verifies its frozen six direct dependencies.
PINNED_LOCAL_FILES = {
    "src/public_pair_completion_r1.py": "6cc8a28f084dd5190b3c5dcb7230739771c21a1d3db63695bc12ac40f5fea52b",
    "src/prepare_v92_reader_sequence.py": "f867ecefd60915ee0a2a3d7542c555ee0f2274e2ea225c3c862eec06a12510ec",
    "src/typed_temporal_residual_v92.py": "4e71f0c75a238e094dffab6e952d8ad0e80811cbc878e5b873ce89d57f8d32b9",
    "src/attribute_query_evaluation.py": "4ae7dc5808f620d3d6ca94fcb19d486aa661081b17aa5e41f1c3ed91648c84f2",
    "src/attribute_query_v92.py": "feeec0b981a8319724622451b4fd0ca8f2c6e83e312c4352157ebae170c14877",
    "src/corpus_materialize.py": "08b90d89c88e76522bdb3dc6f17ef6d0f72ada69dc0296c8f5a45ee15298929f",
    "src/corpus_v92_config.py": "bc1edb72d790b731b03da13cb5e7707d938a501da5274472180a3a2a6cef3021",
    "src/run_recovery_r1_development.py": "95630ca86efe7accbcfa46e9cca847215371989e6ee40b475165623698b8da71",
    "src/recovery_r1_evaluation.py": "f47083ca15d88635413ec4bfb57a5f9c3db27b189c45ea97106a3cbe0f94eaf2",
    "src/evidence_only_residual_r1.py": "5f0e289a2e2c5138f17626bac3e3222b2590601e0f8de1e23e7bb67e86698b19",
    "src/run_recovery_r1_evidence_only_development.py": "3f2ff6e41c0abaeb1139fefa05f6d798dbde6978fe977201038dbc8584f03ebf",
    "src/corpus_audit.py": "701f04dcee0d1150998cf59545f112a7fa15decf1558ee05f08972f2ba198a8a",
    "src/recovery_r1_public_audit.py": "68f8832a9025486a60c855c29de4a16568ea6e06277abee6a0456a61390a7e71",
    "design/recovery_r1/EVIDENCE_ONLY_RESIDUAL_CANDIDATE.md": "d38fa68fe81a35061b9b483508f7cefb9635046afef605f808a0c44f16d5e912",
    "design/recovery_r1/PUBLIC_PAIR_COMPLETION_V1.md": "8b9a720b504d376b837f8bbbe931615fa0f79ef78a16041a26c47e50f895d342",
    "design/recovery_r1/ROOT_PUBLIC_PAIR_COMPLETION_FREEZE_20261204.json": "7c67e0636a22b9c1755e9621ba1c1be5b2f189a059ea0b997f333d88f00bed1a",
}


def source_bindings():
    expected = {**PINNED_LOCAL_FILES, PLAN: PLAN_RAW_SHA256}
    for name, digest in expected.items():
        if raw_hash(PROJECT / name) != digest:
            raise ValueError(f"Pinned public-completion dependency or plan changed: {name}")
    return {**expected, "src/" + Path(__file__).name: raw_hash(__file__)}


def _inventory(directory):
    directory = Path(directory)
    if not directory.is_dir() or any(not path.is_file() for path in directory.iterdir()):
        raise ValueError("Closed reader jobs must contain only their retained input files")
    return {path.name: raw_hash(path) for path in sorted(directory.iterdir())}


def validate_manifest_shape(manifest):
    original._keys(manifest, ("schema_version", "study_id", "purpose", "original_manifest",
                              "source_raw_sha256", "worlds"), "public-completion manifest")
    if (manifest["schema_version"], manifest["study_id"], manifest["purpose"]) != (
            MANIFEST_SCHEMA, original.STUDY_ID, "development"):
        raise ValueError("Only the actual R1 development manifest schema is admitted")
    entries = manifest["worlds"]
    if not isinstance(entries, list) or len(entries) != 5:
        raise ValueError("Actual public completion requires all five development worlds")
    for item in entries:
        original._keys(item, ("allocation", "world_id", "reader_jobs", "reader_job_raw_sha256", "artifacts"),
                       "added-stage world")
        if item["allocation"] not in original.DEVELOPMENT or not isinstance(item["world_id"], str) or not item["world_id"]:
            raise ValueError("Only r1_w01..r1_w05 development allocations are admitted")
        original._keys(item["reader_jobs"], JOB_KEYS, "added reader jobs")
        original._keys(item["reader_job_raw_sha256"], JOB_KEYS, "added reader job inventories")
        original._keys(item["artifacts"], ARTIFACT_KEYS, "added reader artifacts")
    if ({item["allocation"] for item in entries} != set(original.DEVELOPMENT)
            or len({item["world_id"] for item in entries}) != 5):
        raise ValueError("All five development allocations and world identities must be distinct")
    return entries


def _original_manifest(reference, base):
    path = original._checked_reference(base, reference)
    manifest = read(path)
    entries = original.validate_manifest_shape(manifest)
    if len(entries) != 5 or {item["allocation"] for item in entries} != set(original.DEVELOPMENT):
        raise ValueError("The original manifest must contain all five development worlds")
    registration, _ = original._registration(manifest, path.parent)
    return path, {item["allocation"]: item for item in entries}, registration


def prepare_manifest(original_manifest_path, world_path_specs, output_path):
    """Hash existing complete references; do not read labels, attest, or fit."""
    old_path = Path(original_manifest_path).resolve()
    original_ref = {"path": str(old_path), "raw_sha256": raw_hash(old_path)}
    _, old_entries, _ = _original_manifest(original_ref, Path(output_path).resolve().parent)
    worlds = []
    for item in world_path_specs:
        original._keys(item, ("allocation", "world_id", "reader_jobs", "artifacts"), "added world path specification")
        original._keys(item["reader_jobs"], JOB_KEYS, "added world job specification")
        original._keys(item["artifacts"], ARTIFACT_KEYS, "added world artifact specification")
        if item["allocation"] not in old_entries or old_entries[item["allocation"]]["world_id"] != item["world_id"]:
            raise ValueError("Added allocation/world must equal its original registered manifest entry")
        jobs = {name: Path(value).resolve() for name, value in item["reader_jobs"].items()}
        paths = {name: Path(value).resolve() for name, value in item["artifacts"].items()}
        worlds.append({"allocation": item["allocation"], "world_id": item["world_id"],
                       "reader_jobs": {name: str(path) for name, path in jobs.items()},
                       "reader_job_raw_sha256": {name: _inventory(path) for name, path in jobs.items()},
                       "artifacts": {name: {"path": str(path), "raw_sha256": raw_hash(path)} for name, path in paths.items()}})
    manifest = {"schema_version": MANIFEST_SCHEMA, "study_id": original.STUDY_ID,
                "purpose": "development", "original_manifest": original_ref,
                "source_raw_sha256": source_bindings(), "worlds": worlds}
    validate_manifest_shape(manifest)
    write_new(output_path, manifest)
    Path(output_path).chmod(0o600)
    return manifest


def _verify_parent_binding(old_job, old_output, old_receipt, ledger_job):
    """Byte/ID consistency only; actual callers first validate both origins."""
    sequence._same_files(old_job["common_files"], ledger_job["common_files"])
    if raw_hash(ledger_job["directory"] / "inherited_probabilities.json") != raw_hash(old_output):
        raise ValueError("Added ledger must inherit the exact original strong output bytes")
    old_execution = read(old_receipt)
    if ledger_job["manifest"]["upstream_execution_ids"] != [old_execution["execution_id"]]:
        raise ValueError("Added ledger upstream identity must be the original strong execution")
    if ledger_job["manifest"]["inherited_execution_receipt_raw_sha256"] != raw_hash(old_receipt):
        raise ValueError("Added ledger must bind the exact original strong receipt bytes")


def _verify_new_baseline(packet, new_strong_output, new_strong_receipt):
    """This invariant also works on explicitly tagged engineering fixtures."""
    new_prediction = read(new_strong_output)
    if packet["baseline_prediction"] != new_prediction:
        raise ValueError("Residual baseline must be the exact NEW matched strong probability object")
    if (packet["lineage"]["baseline_prediction_sha256"] != canonical_hash(new_prediction)
            or packet["lineage"]["baseline_execution_receipt_sha256"] != raw_hash(new_strong_receipt)):
        raise ValueError("Residual baseline lineage must bind the NEW strong prediction and receipt")


def revalidate_added_world(item, manifest_base, old_item, old_base, old_world, verification_dir):
    """Reassemble all added actual stages after original revalidation."""
    if ((item["allocation"], item["world_id"]) != (old_item["allocation"], old_item["world_id"])
            or (old_world["allocation"], old_world["world_id"]) != (item["allocation"], item["world_id"])):
        raise ValueError("Added world must be the exact previously revalidated allocation/world")
    paths = {name: original._checked_reference(manifest_base, ref) for name, ref in item["artifacts"].items()}
    jobs = {name: original._path(manifest_base, value) for name, value in item["reader_jobs"].items()}
    old_jobs = {name: original._path(old_base, value) for name, value in old_item["reader_jobs"].items()}
    if len(set(jobs.values())) != 3 or set(jobs.values()) & set(old_jobs.values()):
        raise ValueError("Added reader stages require three distinct new closed input directories")
    for name, directory in jobs.items():
        if _inventory(directory) != item["reader_job_raw_sha256"][name]:
            raise ValueError("Added reader job inventory or raw input bytes changed")
    old_paths = {name: original._checked_reference(old_base, old_item["artifacts"][name])
                 for name in (*ORIGINAL_READER_RECEIPTS, *AUTHORITY_RECEIPTS, "strong_output")}
    old_job = sequence._read_public_job(old_jobs["strong"], purpose="actual", expected_stage=sequence.STRONG)
    ledger_job = completion._read_job(jobs["ledger"], purpose="actual")
    if ledger_job["instruction"]["stage"] != completion.LEDGER:
        raise ValueError("First added job must be the complete public ledger")
    _verify_parent_binding(old_job, old_paths["strong_output"], old_paths["strong_receipt"], ledger_job)
    destination = Path(verification_dir)
    destination.mkdir(parents=True, exist_ok=False)
    reconstructed_packet = destination / "reassembled_packet.json"
    reconstructed_receipt = destination / "reassembled_receipt.json"
    assembly = completion.finalize(
        ledger_job=jobs["ledger"], ledger_output=paths["ledger_output"], ledger_receipt=paths["ledger_receipt"],
        completion_job=jobs["completion"], completion_output=paths["completion_output"], completion_receipt=paths["completion_receipt"],
        strong_job=jobs["strong"], strong_output=paths["strong_output"], strong_receipt=paths["strong_receipt"],
        packet_output=reconstructed_packet, assembly_receipt=reconstructed_receipt, purpose="actual")
    packet = read(paths["packet"])
    if (packet != read(reconstructed_packet) or assembly != read(paths["assembly_receipt"])
            or raw_hash(paths["packet"]) != raw_hash(reconstructed_packet)
            or raw_hash(paths["assembly_receipt"]) != raw_hash(reconstructed_receipt)):
        raise ValueError("Retained added packet/receipt differs from the exact unchanged finalizer output")
    if (packet["lineage"]["classification"] != "actual_reader_predictions"
            or packet["queries"] != old_world["packet"]["queries"]
            or packet["queries"]["world_id"] != item["world_id"]):
        raise ValueError("Added actual reader origin or fixed queries differ from the original chain")
    _verify_new_baseline(packet, paths["strong_output"], paths["strong_receipt"])
    contexts = {"original_readers": [read(old_paths[name])["execution_id"] for name in ORIGINAL_READER_RECEIPTS],
                "added_readers": [read(paths[name + "_receipt"])["execution_id"] for name in JOB_KEYS],
                "authors_auditors": [read(old_paths[name])["execution_id"] for name in AUTHORITY_RECEIPTS]}
    verification = {"status": "ORIGINAL_CHAIN_AND_ADDED_ACTUAL_FINALIZER_REVALIDATED",
                    "allocation": item["allocation"], "world_id": item["world_id"],
                    "original_verification": old_world["verification"],
                    "added_artifact_raw_sha256": {name: raw_hash(path) for name, path in paths.items()},
                    "added_job_raw_sha256": item["reader_job_raw_sha256"],
                    "packet_sha256": canonical_hash(packet),
                    "baseline_role": completion.STRONG,
                    "old_strong_output_raw_sha256": raw_hash(old_paths["strong_output"]),
                    "new_strong_output_raw_sha256": raw_hash(paths["strong_output"]),
                    "query_packet_unchanged": True, "fit_and_evaluation_truth_unchanged": True,
                    "provider_model_attested": False, "semantic_reading_certified": False}
    write_new(destination / "verification.json", verification)
    return {"allocation": item["allocation"], "world_id": item["world_id"], "packet": packet,
            "fit_labels": old_world["fit_labels"], "evaluation_labels": old_world["evaluation_labels"],
            "verification": verification, "execution_contexts": contexts}


def _verify_world_isolation(worlds):
    readers, authority_ids, actors, sources = [], set(), set(), set()
    for world in worlds:
        contexts = world["execution_contexts"]
        original._keys(contexts, ("original_readers", "added_readers", "authors_auditors"), "world execution identities")
        for names in contexts.values():
            if (not isinstance(names, list) or len(names) != 3 or len(set(names)) != 3
                    or any(not isinstance(name, str) or not name for name in names)):
                raise ValueError("Every world requires three distinct nonempty identities per execution group")
        readers.extend(contexts["original_readers"] + contexts["added_readers"])
        authority_ids.update(contexts["authors_auditors"])
        current_actors = set(world["packet"]["evidence"]["public_actor_ids"])
        current_sources = {row["source_id"] for row in world["packet"]["evidence"]["sources"]}
        if actors & current_actors or sources & current_sources:
            raise ValueError("Independent worlds cannot reuse public identities or records")
        actors.update(current_actors); sources.update(current_sources)
    if len(set(readers)) != len(readers):
        raise ValueError("Original and added reader contexts cannot be reused within or across worlds")
    if set(readers) & authority_ids:
        raise ValueError("Reader contexts cannot reuse any world's author or auditor context")
    return {"original_logical_reader_stages": 3 * len(worlds),
            "added_shared_logical_reader_stages": 3 * len(worlds),
            "distinct_recorded_reader_execution_ids": len(readers),
            "distinct_recorded_author_auditor_execution_ids": len(authority_ids),
            "public_identity_and_source_disjointness_checked": True,
            "configuration_or_id_checks_are_provider_attestation": False}


def run_manifest(manifest_path, output_dir):
    path, out = Path(manifest_path).resolve(), Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=False); out.chmod(0o700)
    stage = "manifest"
    try:
        (out / "manifest.original.json").write_bytes(path.read_bytes())
        manifest = read(path)
        entries = validate_manifest_shape(manifest)
        if manifest["source_raw_sha256"] != source_bindings():
            raise ValueError("Manifest does not bind the exact current pinned runner sources")
        old_path, old_entries, registration = _original_manifest(manifest["original_manifest"], path.parent)
        by_allocation = {item["allocation"]: item for item in entries}
        worlds = []
        for allocation in original.DEVELOPMENT:
            item, old_item = by_allocation[allocation], old_entries[allocation]
            stage = allocation + ":original_chain"
            old_world = original.revalidate_actual_world(old_item, old_path.parent, registration,
                out / "revalidation" / allocation / "original")
            stage = allocation + ":added_chain"
            worlds.append(revalidate_added_world(item, path.parent, old_item, old_path.parent, old_world,
                out / "revalidation" / allocation / "added"))
        stage = "global_isolation"
        context_report = _verify_world_isolation(worlds)
        if manifest["source_raw_sha256"] != source_bindings():
            raise ValueError("Pinned runner sources changed during validation")
        validation = {"status": "ALL_FIVE_ORIGINAL_AND_ADDED_CHAINS_REVALIDATED",
                      "manifest_raw_sha256": raw_hash(path), "original_manifest_raw_sha256": raw_hash(old_path),
                      "registration_raw_sha256": raw_hash(registration), "source_raw_sha256": source_bindings(),
                      "contexts": context_report, "worlds": [world["verification"] for world in worlds],
                      "model_calls_by_runner": 0, "token_or_cost_equality_claim": False,
                      "old_results_replaced": False, "provider_model_attested": False,
                      "semantic_reading_certified": False}
        write_new(out / "validation.private.json", validation)
        stage = "unchanged_evidence_only_loo"
        # The imported sentinel is a misuse guard, not a security boundary.
        # Reuse is permitted only here, after BOTH complete chains and all-world
        # isolation passed. No new loaded-data actual shortcut is exposed.
        result = compute._run_loaded_worlds(worlds, out / "loo", purpose="development",
                                           validation=compute._ACTUAL_VALIDATION)
        summary = {"schema_version": SCHEMA, "status": "ACTUAL_R1_PUBLIC_COMPLETION_DEVELOPMENT_COMPLETE",
                   "purpose": "development", "world_count": len(worlds),
                   "fixed_query_count": sum(len(world["packet"]["queries"]["queries"]) for world in worlds),
                   "comparison_baseline": completion.STRONG, "arms": dict(compute.ARMS),
                   "candidate_fits": result["candidate_fits"], "aggregate": result["aggregate"],
                   "top1_changes": result["top1_changes"], "contexts": context_report,
                   "compute_summary_relative_path": "loo/summary.private.json",
                   "compute_summary_raw_sha256": raw_hash(out / "loo/summary.private.json"),
                   "model_or_threshold_selected": False, "confirmation_performed": False,
                   "new_reader_executions_by_runner": 0, "token_or_cost_equality_claim": False,
                   "original_results_replaced": False, "nonregression_guarantee": False,
                   "twenty_percentage_point_goal_achieved": None,
                   "provider_model_attested": False, "semantic_reading_certified": False}
        write_new(out / "summary.private.json", summary)
        return summary
    except Exception as exc:
        write_new(out / "FAILED.json", {"status": "FAILED_PUBLIC_COMPLETION_ATTEMPT_PRESERVED",
                  "stage": stage, "manifest_raw_sha256": raw_hash(path) if path.is_file() else None,
                  "error_type": type(exc).__name__, "error": str(exc), "actual_reader_calls": 0})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    prepare = commands.add_parser("prepare-manifest")
    prepare.add_argument("--spec", required=True, type=Path,
                         help="JSON with original_manifest_path, world_path_specs and output_path")
    run = commands.add_parser("run")
    run.add_argument("--manifest", required=True, type=Path)
    run.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    if args.operation == "prepare-manifest":
        result = prepare_manifest(**read(args.spec))
        print(json.dumps({"status": "MANIFEST_PREPARED_NOT_READER_ATTESTATION", "world_count": len(result["worlds"]),
                          "actual_model_calls": 0, "fits_executed": 0}))
    else:
        result = run_manifest(args.manifest, args.output_dir)
        print(json.dumps({key: result[key] for key in ("status", "world_count", "fixed_query_count", "candidate_fits")}))


if __name__ == "__main__":
    main()
