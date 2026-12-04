"""All-five-world R1 development evaluation of the isolated evidence-only family.

The actual entry point revalidates every original reader/audit artifact before
fitting. Loaded-data access is fixture-only; the internal sentinel is a misuse
guard, not cryptographic provider attestation. No threshold or arm is selected.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import raw_hash, read, write_new
from recovery_r1_evaluation import aggregate_score_reports, score_with_independent_audit, top1_changes, validate_fit_labels
import evidence_only_residual_r1 as candidate
import run_recovery_r1_development as original
import typed_temporal_residual_v92 as core


ARMS = {"full_evidence": "full", "direct_evidence": "no_relations",
        "untyped_evidence": "untyped", "time_agnostic_evidence": "time_agnostic"}
PLAN = "design/recovery_r1/EVIDENCE_ONLY_RESIDUAL_CANDIDATE.md"
PLAN_RAW_SHA256 = "d38fa68fe81a35061b9b483508f7cefb9635046afef605f808a0c44f16d5e912"
_ACTUAL_VALIDATION = object()


def run_loaded(worlds, output_dir, *, purpose, fixture_maxiter=None):
    """Engineering only; actual packets require the complete manifested path."""
    if purpose != "engineering_fixture":
        raise ValueError("Actual development requires complete run_manifest revalidation")
    return _run_loaded_worlds(worlds, output_dir, purpose=purpose, fixture_maxiter=fixture_maxiter)


def _run_loaded_worlds(worlds, output_dir, *, purpose, fixture_maxiter=None, validation=None):
    if purpose == "development" and validation is not _ACTUAL_VALIDATION:
        raise ValueError("Actual development requires complete run_manifest revalidation")
    if purpose not in {"development", "engineering_fixture"} or not 2 <= len(worlds) <= 5:
        raise ValueError("Explicit LOO scope requires two to five distinct worlds")
    if purpose == "development" and (len(worlds) != 5 or fixture_maxiter is not None
                                     or {w["allocation"] for w in worlds} != set(original.DEVELOPMENT)):
        raise ValueError("This actual candidate requires all five original development worlds and default settings")
    ids = [w["world_id"] for w in worlds]
    if len(ids) != len(set(ids)) or len({w["allocation"] for w in worlds}) != len(worlds):
        raise ValueError("World identities and allocations must be unique")
    origin = "actual_reader_predictions" if purpose == "development" else "engineering_fixture"
    for world in worlds:
        if world["packet"]["lineage"]["classification"] != origin or world["packet"]["queries"]["world_id"] != world["world_id"]:
            raise ValueError("Actual and engineering origins cannot be substituted")
        validate_fit_labels(world["packet"]["queries"], world["fit_labels"])
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=False); out.chmod(0o700)
    configs = {mode: candidate.default_config(mode) for mode in ARMS.values()}
    if fixture_maxiter is not None:
        for config in configs.values():
            config["maxiter"] = fixture_maxiter
    configuration = {"purpose": purpose, "arms": ARMS, "configurations": configs,
                     "plan_raw_sha256": PLAN_RAW_SHA256,
                     "source_raw_sha256": {"candidate": raw_hash(Path(candidate.__file__)),
                                           "runner": raw_hash(Path(__file__)),
                                           "frozen_core": raw_hash(Path(core.__file__)),
                                           "original_manifest_loader": raw_hash(Path(original.__file__))},
                     "new_reader_executions": 0, "threshold_or_model_selection": False}
    write_new(out / "configuration.json", configuration)
    reports = {name: [] for name in ("strong_gpt", *ARMS)}
    changes = {name: [] for name in ARMS}
    folds = []
    try:
        for held in worlds:
            training = [w for w in worlds if w["world_id"] != held["world_id"]]
            training_ids = [w["world_id"] for w in training]
            folder = out / held["allocation"]
            folder.mkdir(exist_ok=False)
            baseline = copy.deepcopy(held["packet"]["baseline_prediction"])
            baseline_score = score_with_independent_audit(held["packet"]["queries"], baseline, held["evaluation_labels"])
            write_new(folder / "strong_gpt.inherited_prediction.json", baseline)
            write_new(folder / "strong_gpt.score.private.json", baseline_score)
            reports["strong_gpt"].append(baseline_score)
            fold = {"allocation": held["allocation"], "held_out_world": held["world_id"],
                    "training_world_ids": training_ids, "arms": {},
                    "held_out_labels": "Evaluation only; never supplied to fit or predict",
                    "strong_baseline_sha256": canonical_hash(baseline)}
            for arm, mode in ARMS.items():
                model = candidate.fit([w["packet"] for w in training], [w["fit_labels"] for w in training],
                                      training_ids, config=configs[mode], purpose=purpose)
                if set(model["training_world_ids"]) != set(training_ids) or held["world_id"] in model["training_world_ids"]:
                    raise ValueError("Candidate training lineage crossed the held-world boundary")
                write_new(folder / (arm + ".model.private.json"), model)
                result = candidate.predict(model, held["packet"],
                    evaluation_mode="held_out" if purpose == "development" else "engineering_fixture")
                write_new(folder / (arm + ".prediction.json"), result)
                score = score_with_independent_audit(held["packet"]["queries"], result["prediction"], held["evaluation_labels"])
                delta = top1_changes(baseline_score, score)
                write_new(folder / (arm + ".score.private.json"), score)
                write_new(folder / (arm + ".changes.private.json"), delta)
                reports[arm].append(score); changes[arm].append(delta)
                fold["arms"][arm] = {"mode": mode, "model_sha256": canonical_hash(model),
                                     "prediction_sha256": canonical_hash(result["prediction"]),
                                     "kind": model["kind"], "fit_status": model["fit_status"],
                                     "optimizer_success": model["optimizer_success"],
                                     "optimizer_message": model["optimizer_message"],
                                     "fitted_objective": model["fitted_objective"],
                                     "exact_identity_objective": model["exact_identity_objective"],
                                     "edited_rows": len(result["ledger"]["edits"]),
                                     "active_public_fields": sum(r["public_feature_contrast"] for r in result["ledger"]["activity"]),
                                     "identity_branch": result["ledger"]["identity_branch"]}
            write_new(folder / "fold.private.json", fold)
            folds.append(fold)
        summary = {"schema_version": SCHEMA, "purpose": purpose,
                   "status": "ACTUAL_R1_EVIDENCE_ONLY_DEVELOPMENT_COMPLETE" if purpose == "development"
                             else "ENGINEERING_EVIDENCE_ONLY_FIXTURE_NOT_MODEL_RESULTS",
                   "world_count": len(worlds), "arms": ARMS, "folds": folds,
                   "aggregate": {name: aggregate_score_reports(values) for name, values in reports.items()},
                   "top1_changes": {name: original._sum_changes(values) for name, values in changes.items()},
                   "candidate_fits": len(worlds) * len(ARMS), "model_or_threshold_selected": False,
                   "confirmation_performed": False, "new_reader_executions": 0,
                   "training_objective_is_heldout_result": False, "nonregression_guarantee": False,
                   "twenty_percentage_point_goal_achieved": None}
        write_new(out / "summary.private.json", summary)
        return summary
    except Exception as exc:
        write_new(out / "FAILED.json", {"status": "FAILED_EVIDENCE_ONLY_ATTEMPT_PRESERVED", "purpose": purpose,
                                       "error_type": type(exc).__name__, "error": str(exc), "completed_folds": len(folds)})
        raise


SCHEMA = "recovery-r1-evidence-only-development-1"


def run_manifest(manifest_path, output_dir):
    path, out = Path(manifest_path).resolve(), Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=False); out.chmod(0o700)
    (out / "manifest.original.json").write_bytes(path.read_bytes())
    try:
        project = Path(__file__).resolve().parents[1]
        if raw_hash(project / PLAN) != PLAN_RAW_SHA256:
            raise ValueError("The declared evidence-only candidate plan changed")
        manifest = read(path)
        entries = original.validate_manifest_shape(manifest)
        if len(entries) != 5 or {e["allocation"] for e in entries} != set(original.DEVELOPMENT):
            raise ValueError("This actual candidate requires all five original development worlds")
        registration, _ = original._registration(manifest, path.parent)
        worlds = [original.revalidate_actual_world(item, path.parent, registration,
                  out / "revalidation" / item["allocation"]) for item in entries]
        actors, sources = set(), set()
        for world in worlds:
            current_actors = set(world["packet"]["evidence"]["public_actor_ids"])
            current_sources = {r["source_id"] for r in world["packet"]["evidence"]["sources"]}
            if actors & current_actors or sources & current_sources:
                raise ValueError("Independent worlds cannot reuse public identities or records")
            actors |= current_actors; sources |= current_sources
        write_new(out / "validation.json", {"status": "ALL_FIVE_ORIGINAL_READER_AND_AUDIT_CHAINS_REVALIDATED",
                  "manifest_raw_sha256": raw_hash(path), "registration_raw_sha256": raw_hash(registration),
                  "plan_raw_sha256": PLAN_RAW_SHA256, "worlds": [w["verification"] for w in worlds]})
        return _run_loaded_worlds(worlds, out / "loo", purpose="development", validation=_ACTUAL_VALIDATION)
    except Exception as exc:
        write_new(out / "FAILED.json", {"status": "FAILED_ACTUAL_EVIDENCE_ONLY_ATTEMPT_PRESERVED",
                                       "manifest_raw_sha256": raw_hash(path), "error_type": type(exc).__name__, "error": str(exc)})
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = run_manifest(args.manifest, args.output_dir)
    print(json.dumps({k: result[k] for k in ("status", "world_count", "candidate_fits", "model_or_threshold_selected")}))
