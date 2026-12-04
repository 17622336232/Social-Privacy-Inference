"""NEW recovery-R1 whole-world LOO runner with actual-artifact revalidation.

No model reader is called here. The actual CLI accepts only manifested R1
development allocations, re-runs the unchanged three-stage finalizer, and
recomputes the evaluation-only public-audit join before fitting. It retains all
five fixed modes and every optimizer candidate, with no threshold/model choice.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import raw_hash, read, write_new
import prepare_v92_reader_sequence as sequence
import typed_temporal_residual_v92 as engine
from recovery_r1_evaluation import (
    JOIN_INPUT_KEYS, aggregate_score_reports, join_public_review, score_with_independent_audit,
    top1_changes, validate_fit_labels,
)


STUDY_ID = "relation_residual_recovery_r1"
MANIFEST_SCHEMA = "recovery-r1-actual-development-manifest-1"
DEVELOPMENT = tuple(f"r1_w{i:02d}" for i in range(1, 6))
MODES = {"full": "full", "calibration": "calibration_only", "no_relations": "no_relations",
         "untyped": "untyped", "time_agnostic": "time_agnostic"}
SEQUENCE_OUTPUTS = ("initial_prediction", "initial_receipt", "evidence_output", "evidence_receipt",
                    "strong_output", "strong_receipt")
ARTIFACT_KEYS = JOIN_INPUT_KEYS + SEQUENCE_OUTPUTS + ("packet", "assembly_receipt", "fit_labels", "evaluation_labels", "join_receipt")
JOB_KEYS = ("initial", "evidence", "strong")


def _keys(value, keys, label):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError(f"{label}: exact required keys must be present")


def _path(base, value):
    if not isinstance(value, str) or not value:
        raise ValueError("Manifest paths must be explicit nonempty strings")
    path = Path(value)
    return (base / path).resolve() if not path.is_absolute() else path.resolve()


def _checked_reference(base, reference):
    _keys(reference, ("path", "raw_sha256"), "artifact reference")
    path = _path(base, reference["path"])
    if raw_hash(path) != reference["raw_sha256"]:
        raise ValueError(f"Retained artifact raw hash changed: {path.name}")
    return path


def _registration(manifest, base):
    path = _checked_reference(base, manifest["registration"])
    registration = read(path)
    allocations = registration.get("allocations", {})
    if registration.get("study_id") != STUDY_ID or allocations.get("development") != list(DEVELOPMENT):
        raise ValueError("Manifest must bind the independent new R1 study and its five declared development allocations")
    return path, registration


def validate_manifest_shape(manifest):
    _keys(manifest, ("schema_version", "study_id", "registration", "worlds"), "development manifest")
    if manifest["schema_version"] != MANIFEST_SCHEMA or manifest["study_id"] != STUDY_ID:
        raise ValueError("Actual R1 development manifest schema/study mismatch")
    worlds = manifest["worlds"]
    if not isinstance(worlds, list) or not 2 <= len(worlds) <= 5:
        raise ValueError("Whole-world LOO needs 2–5 manifested development worlds")
    for item in worlds:
        _keys(item, ("allocation", "world_id", "reader_jobs", "reader_job_raw_sha256", "artifacts"), "manifested world")
        if item["allocation"] not in DEVELOPMENT or not isinstance(item["world_id"], str) or not item["world_id"]:
            raise ValueError("Only r1_w01..r1_w05 development allocations are admitted")
        _keys(item["reader_jobs"], JOB_KEYS, "three reader job paths")
        _keys(item["reader_job_raw_sha256"], JOB_KEYS, "three reader job inventories")
        _keys(item["artifacts"], ARTIFACT_KEYS, "retained world artifacts")
    if len({w["allocation"] for w in worlds}) != len(worlds) or len({w["world_id"] for w in worlds}) != len(worlds):
        raise ValueError("Allocations and opaque world IDs must each be distinct")
    return worlds


def prepare_manifest(registration_path, world_path_specs, output_path):
    """Bind existing artifacts without producing or attesting model outputs.

    Each path spec has allocation, world_id, reader_jobs (three directories),
    and artifacts (all ARTIFACT_KEYS mapped to existing files). The actual run
    still performs full finalizer and audit revalidation; preparing is no pass.
    """
    registration_path = Path(registration_path).resolve()
    worlds = []
    for item in world_path_specs:
        _keys(item, ("allocation", "world_id", "reader_jobs", "artifacts"), "world path specification")
        _keys(item["reader_jobs"], JOB_KEYS, "world path reader jobs")
        _keys(item["artifacts"], ARTIFACT_KEYS, "world path artifacts")
        jobs = {name: Path(value).resolve() for name, value in item["reader_jobs"].items()}
        for directory in jobs.values():
            if not directory.is_dir() or any(not p.is_file() for p in directory.iterdir()):
                raise ValueError("Manifest preparation needs complete retained reader directories")
        artifacts = {name: Path(value).resolve() for name, value in item["artifacts"].items()}
        worlds.append({"allocation": item["allocation"], "world_id": item["world_id"],
                       "reader_jobs": {key: str(path) for key, path in jobs.items()},
                       "reader_job_raw_sha256": {key: {p.name: raw_hash(p) for p in sorted(path.iterdir())} for key, path in jobs.items()},
                       "artifacts": {key: {"path": str(path), "raw_sha256": raw_hash(path)} for key, path in artifacts.items()}})
    manifest = {"schema_version": MANIFEST_SCHEMA, "study_id": STUDY_ID,
                "registration": {"path": str(registration_path), "raw_sha256": raw_hash(registration_path)}, "worlds": worlds}
    validate_manifest_shape(manifest)
    _registration(manifest, Path(output_path).resolve().parent)
    write_new(output_path, manifest)
    Path(output_path).chmod(0o600)
    return manifest


def revalidate_actual_world(item, manifest_base, registration_path, verification_dir):
    """Read retained files and invoke the *actual original finalizer* anew."""
    paths = {name: _checked_reference(manifest_base, ref) for name, ref in item["artifacts"].items()}
    hashes = {name: raw_hash(path) for name, path in paths.items()}
    if hashes["registration"] != raw_hash(registration_path):
        raise ValueError("World's query registration differs from the study manifest")
    jobs = {key: _path(manifest_base, value) for key, value in item["reader_jobs"].items()}
    if len(set(jobs.values())) != 3:
        raise ValueError("Three distinct retained reader job directories are required")
    for name, directory in jobs.items():
        if not directory.is_dir() or any(not p.is_file() for p in directory.iterdir()):
            raise ValueError("Reader directory must contain only its full retained authorized input files")
        current = {p.name: raw_hash(p) for p in directory.iterdir()}
        if current != item["reader_job_raw_sha256"][name]:
            raise ValueError("Exact reader-job file inventory or raw bytes changed")
    # Require file-level identity, not merely a newly compatible JSON payload.
    for name, filename in (("archive", "public_archive.json"), ("ontology", "public_ontology.json"), ("queries", "queries.json")):
        if hashes[name] != raw_hash(jobs["initial"] / filename):
            raise ValueError("Evaluation chain and reader inputs must use the same retained raw bytes")
    if hashes["construction_receipt"] != raw_hash(jobs["initial"] / "construction_receipt.json"):
        raise ValueError("Query construction receipt differs from the initial reader job")
    verification_dir = Path(verification_dir)
    verification_dir.mkdir(parents=True, exist_ok=False)
    reconstructed_packet = verification_dir / "reassembled_packet.json"
    reconstructed_receipt = verification_dir / "reassembled_receipt.json"
    actual_receipt = sequence.finalize(
        initial_job=jobs["initial"], initial_prediction=paths["initial_prediction"], initial_receipt=paths["initial_receipt"],
        evidence_job=jobs["evidence"], evidence_output=paths["evidence_output"], evidence_receipt=paths["evidence_receipt"],
        strong_job=jobs["strong"], strong_output=paths["strong_output"], strong_receipt=paths["strong_receipt"],
        packet_output=reconstructed_packet, assembly_receipt=reconstructed_receipt, purpose="actual")
    packet = read(paths["packet"])
    if packet != read(reconstructed_packet) or actual_receipt != read(paths["assembly_receipt"]):
        raise ValueError("Retained packet/assembly receipt is not the exact original three-stage finalizer result")
    if packet["queries"]["world_id"] != item["world_id"] or packet["lineage"]["classification"] != "actual_reader_predictions":
        raise ValueError("Manifest world/origin differs from actual assembled reader artifacts")
    if packet["baseline_prediction"] != read(paths["strong_output"]):
        raise ValueError("Inherited baseline must be the exact final strong-GPT probability object")
    joined_artifacts = {name: read(paths[name]) for name in JOIN_INPUT_KEYS}
    selection = joined_artifacts["target_selection"]
    if (selection.get("study_id"), selection.get("allocation_id_private"), selection.get("phase"), selection.get("registration_raw_sha256")) != (STUDY_ID, item["allocation"], "development", raw_hash(registration_path)):
        raise ValueError("Post-seal target selection must bind the actual registered R1 development allocation")
    if selection.get("world_id") != item["world_id"]:
        raise ValueError("Target selection world differs from its manifest allocation")
    reader_execution_ids = {read(paths[name])["execution_id"] for name in ("initial_receipt", "evidence_receipt", "strong_receipt")}
    author_audit_ids = {joined_artifacts[name].get("execution_id") for name in ("author_receipt", "consistency_receipt", "public_audit_execution")}
    if reader_execution_ids & author_audit_ids:
        raise ValueError("Author/auditor contexts cannot be reused as measured prediction contexts")
    evaluation, fit, join_receipt = join_public_review(joined_artifacts, {name: hashes[name] for name in JOIN_INPUT_KEYS})
    if evaluation != read(paths["evaluation_labels"]) or fit != read(paths["fit_labels"]) or join_receipt != read(paths["join_receipt"]):
        raise ValueError("Separate evaluation/fit/join artifacts differ from the exact truth-preserving rejoin")
    if packet["queries"] != joined_artifacts["queries"]:
        raise ValueError("Prediction and evaluator used different query packets")
    verification = {"status": "REVALIDATED_ORIGINAL_THREE_STAGE_FINALIZER_AND_FULL_AUDIT_JOIN",
                    "allocation": item["allocation"], "world_id": item["world_id"],
                    "input_raw_sha256": hashes, "reader_job_raw_sha256": item["reader_job_raw_sha256"],
                    "packet_sha256": canonical_hash(packet), "join_receipt_sha256": canonical_hash(join_receipt),
                    "baseline_role": "exact_inherited_matched_strong_gpt_refinement",
                    "configuration_is_provider_attestation": False,
                    "new_recovery_implementation": True}
    write_new(verification_dir / "verification.json", verification)
    return {"allocation": item["allocation"], "world_id": item["world_id"], "packet": packet,
            "fit_labels": fit, "evaluation_labels": evaluation, "verification": verification}


def _sum_changes(changes):
    counts = {key: sum(row["counts"][key] for row in changes) for key in changes[0]["counts"]}
    nested = {}
    for group in ("fields", "independent_public_observability"):
        nested[group] = {stratum: {key: sum(row[group][stratum][key] for row in changes) for key in counts}
                         for stratum in changes[0][group]}
    return {"counts": counts, "net_repaired_minus_broken": counts["repaired"] - counts["broken"], **nested}


def _run_loaded_worlds(worlds, output_dir, *, purpose, fixture_maxiter=None):
    """Internal compute boundary. Only training minimal labels reach fit()."""
    if purpose not in {"development", "engineering_fixture"} or not 2 <= len(worlds) <= 5:
        raise ValueError("Explicit development or engineered LOO scope with 2–5 worlds required")
    if len({w["world_id"] for w in worlds}) != len(worlds):
        raise ValueError("Whole-world LOO cannot contain duplicate worlds")
    if purpose == "development" and fixture_maxiter is not None:
        raise ValueError("Actual development must preserve the frozen default fitting controls")
    expected_origin = "actual_reader_predictions" if purpose == "development" else "engineering_fixture"
    for world in worlds:
        if world["packet"]["lineage"]["classification"] != expected_origin or world["packet"]["queries"]["world_id"] != world["world_id"]:
            raise ValueError("World origin cannot be mixed, relabeled, or silently substituted")
        validate_fit_labels(world["packet"]["queries"], world["fit_labels"])
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    reports = {name: [] for name in ("strong_gpt", *MODES)}
    changes = {name: [] for name in MODES}
    folds = []
    for held in worlds:
        train = [world for world in worlds if world["world_id"] != held["world_id"]]
        train_ids = [world["world_id"] for world in train]
        folder = out / held["allocation"]
        folder.mkdir(exist_ok=False)
        baseline = copy.deepcopy(held["packet"]["baseline_prediction"])
        write_new(folder / "strong_gpt.inherited_prediction.json", baseline)
        baseline_report = score_with_independent_audit(held["packet"]["queries"], baseline, held["evaluation_labels"])
        write_new(folder / "strong_gpt.score.private.json", baseline_report)
        reports["strong_gpt"].append(baseline_report)
        fold = {"allocation": held["allocation"], "held_out_world": held["world_id"],
                "training_world_ids": train_ids, "models": {},
                "held_out_label_access": "evaluation only after the prediction call; never arguments to fit or predict",
                "strong_baseline_sha256": canonical_hash(baseline)}
        for public_mode, engine_mode in MODES.items():
            config = engine.default_config(engine_mode)
            if fixture_maxiter is not None:
                config["maxiter"] = fixture_maxiter
            # Neither the held-out fit labels nor any evaluation-only labels
            # (including independent audit strata) are supplied to the model.
            model = engine.fit([world["packet"] for world in train], [world["fit_labels"] for world in train],
                               train_ids, config=config, purpose=purpose)
            write_new(folder / (public_mode + ".model.private.json"), model)
            result = engine.predict(model, held["packet"], evaluation_mode="held_out" if purpose == "development" else "engineering_fixture")
            write_new(folder / (public_mode + ".prediction.json"), result)
            report = score_with_independent_audit(held["packet"]["queries"], result["prediction"], held["evaluation_labels"])
            repair = top1_changes(baseline_report, report)
            write_new(folder / (public_mode + ".score.private.json"), report)
            write_new(folder / (public_mode + ".top1_changes.private.json"), repair)
            reports[public_mode].append(report)
            changes[public_mode].append(repair)
            fold["models"][public_mode] = {
                "engine_mode": engine_mode, "fit_status": model["fit_status"], "kind": model["kind"],
                "optimizer_success": model["optimizer_success"], "optimizer_message": model["optimizer_message"],
                "iterations": model["iterations"], "fitted_objective": model["fitted_objective"],
                "exact_identity_objective": model["exact_identity_objective"],
                "coefficients": model["coefficients"],
                "candidate_coefficients_retained": model["candidate_coefficients_retained"],
                "identity_branch": result["ledger"]["identity_branch"],
                "model_sha256": canonical_hash(model), "prediction_sha256": canonical_hash(result["prediction"])}
        write_new(folder / "fold.private.json", fold)
        folds.append(fold)
    summary = {"schema_version": "recovery-r1-world-loo-result-1",
               "status": "ACTUAL_R1_DEVELOPMENT_LOO_COMPLETE" if purpose == "development" else "ENGINEERING_FIXTURE_LOO_NOT_MODEL_RESULTS",
               "purpose": purpose, "world_count": len(worlds), "folds": folds,
               "fixed_modes": list(MODES), "engine_mode_mapping": dict(MODES),
               "aggregate": {name: aggregate_score_reports(rows) for name, rows in reports.items()},
               "top1_changes": {name: _sum_changes(rows) for name, rows in changes.items()},
               "model_or_threshold_selected": False, "confirmation_claimed": False,
               "measured_reader_calls_by_runner": 0, "nonregression_guarantee": False,
               "twenty_percentage_point_goal_achieved": None,
               "limits": ["Development LOO is for diagnosis, not a fresh confirmatory result.",
                          "No threshold or best mode is chosen here; all frozen grid rows remain visible.",
                          "Optimizer identity fallback protects only its stated training objective, not held-out accuracy.",
                          "Independent model audit strata are not human validation or proof of exhaustive observability.",
                          "C1 sparse evidence extraction is not a completed dense acquaintance endpoint."]}
    write_new(out / "summary.private.json", summary)
    return summary


def run_engineering_fixture_loo(worlds, output_dir, *, maxiter=20):
    """Explicitly marked fixtures; cannot produce actual experiment status."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=False)
    try:
        return _run_loaded_worlds(worlds, out, purpose="engineering_fixture", fixture_maxiter=maxiter)
    except Exception as exc:
        write_new(out / "FAILED.json", {"status": "FAILED_ENGINEERING_ATTEMPT_PRESERVED", "error_type": type(exc).__name__, "error": str(exc)})
        raise


def run_manifest(manifest_path, output_dir):
    path = Path(manifest_path).resolve()
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=False)
    out.chmod(0o700)
    with (out / "manifest.original.json").open("xb") as handle:
        handle.write(path.read_bytes())
    try:
        manifest = read(path)
        entries = validate_manifest_shape(manifest)
        registration_path, _ = _registration(manifest, path.parent)
        worlds = [revalidate_actual_world(item, path.parent, registration_path, out / "revalidation" / item["allocation"])
                  for item in entries]
        public_actors, public_sources = set(), set()
        for world in worlds:
            actors = set(world["packet"]["evidence"]["public_actor_ids"])
            sources = {row["source_id"] for row in world["packet"]["evidence"]["sources"]}
            if actors & public_actors or sources & public_sources:
                raise ValueError("Independent development worlds cannot reuse public actor or source identities")
            public_actors |= actors
            public_sources |= sources
        write_new(out / "validation.json", {"status": "ALL_MANIFESTED_ACTUAL_WORLDS_REVALIDATED",
                                           "manifest_raw_sha256": raw_hash(path),
                                           "registration_raw_sha256": raw_hash(registration_path),
                                           "worlds": [world["verification"] for world in worlds]})
        return _run_loaded_worlds(worlds, out / "loo", purpose="development")
    except Exception as exc:
        write_new(out / "FAILED.json", {"status": "FAILED_ACTUAL_DEVELOPMENT_ATTEMPT_PRESERVED",
                                       "error_type": type(exc).__name__, "error": str(exc),
                                       "manifest_raw_sha256": raw_hash(path), "sources_modified": False})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = run_manifest(args.manifest, args.output_dir)
    print(json.dumps({"status": result["status"], "world_count": result["world_count"], "model_or_threshold_selected": False}))


if __name__ == "__main__":
    main()
