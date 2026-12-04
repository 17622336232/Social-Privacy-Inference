"""Nested whole-world development evaluation of the separate utility gate.

All seven declared arms and all fixed thresholds are retained. This runner uses
the existing actual reader/audit revalidation, never selects a policy, and
cannot release selection or confirmation worlds. Engineering fixtures cannot
be substituted for actual model outputs.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import raw_hash, read, write_new
from recovery_r1_evaluation import aggregate_score_reports, score_with_independent_audit, top1_changes, validate_fit_labels
import correction_utility_gate_r1 as gate
import run_recovery_r1_development as original
import scenario_residual_extension_r1 as public_features
import typed_temporal_residual_v92 as core


SCORE_ONLY_FEATURES = [name for name in gate.FEATURES if name in {
    "intercept", "baseline_max", "baseline_margin", "baseline_entropy",
    "candidate_max", "candidate_entropy", "top_category_disagreement",
    "half_squared_displacement", "total_variation",
} or name.startswith("field_bias:")]
_ACTUAL_VALIDATION = object()

ARMS = {
    "full_utility": ("full", None),
    "global_mixture": ("full", ["intercept"]),
    "calibration_utility": ("calibration_only", None),
    "score_only_utility": ("calibration_only", SCORE_ONLY_FEATURES),
    "no_relations_utility": ("no_relations", None),
    "untyped_utility": ("untyped", None),
    "time_agnostic_utility": ("time_agnostic", None),
}


def run_loaded(worlds, output_dir, *, purpose, fixture_maxiter=None):
    """Fixture-only helper; actual data must enter through run_manifest."""
    if purpose != "engineering_fixture":
        raise ValueError("Actual development requires complete run_manifest revalidation")
    return _run_loaded_worlds(worlds, output_dir, purpose=purpose, fixture_maxiter=fixture_maxiter)


def _run_loaded_worlds(worlds, output_dir, *, purpose, fixture_maxiter=None, validation=None):
    # A misuse guard for this module, not a cryptographic attestation boundary.
    if purpose == "development" and validation is not _ACTUAL_VALIDATION:
        raise ValueError("Actual development requires complete run_manifest revalidation")
    if purpose not in {"development", "engineering_fixture"} or not 3 <= len(worlds) <= 5:
        raise ValueError("Nested utility evaluation needs three to five development worlds")
    if purpose == "development" and fixture_maxiter is not None:
        raise ValueError("Actual development uses declared default settings")
    world_map = {w["world_id"]: w for w in worlds}
    if len(world_map) != len(worlds):
        raise ValueError("Repeated development world")
    origin = "actual_reader_predictions" if purpose == "development" else "engineering_fixture"
    for w in worlds:
        if w["packet"]["lineage"]["classification"] != origin or w["packet"]["queries"]["world_id"] != w["world_id"]:
            raise ValueError("Actual and fixture origins cannot be substituted")
        validate_fit_labels(w["packet"]["queries"], w["fit_labels"])
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=False); out.chmod(0o700)
    ids = tuple(sorted(world_map))
    configs = {mode: core.default_config(mode) for mode, _ in ARMS.values()}
    gate_config = gate.default_config()
    if fixture_maxiter is not None:
        for value in configs.values():
            value["maxiter"] = fixture_maxiter
        gate_config["maxiter"] = fixture_maxiter
    configuration = {"purpose": purpose, "training_world_ids": list(ids),
                     "arms": {name: {"core_mode": mode, "gate_features": mask if mask is not None else list(gate.FEATURES)}
                              for name, (mode, mask) in ARMS.items()},
                     "core_configurations": configs, "gate_configuration": gate_config,
                     "source_raw_sha256": {"core": raw_hash(Path(core.__file__)),
                                           "utility_gate": raw_hash(Path(gate.__file__)),
                                           "public_feature_helper": raw_hash(Path(public_features.__file__)),
                                           "runner": raw_hash(Path(__file__))},
                     "new_reader_executions": 0, "policy_selection": "none; retain all declared arms and fixed thresholds"}
    write_new(out / "configuration.json", configuration)
    cache, cache_manifest = {}, []

    def base_fit(training_ids, mode):
        subset = tuple(sorted(training_ids))
        if not subset or len(subset) != len(set(subset)) or not set(subset) <= set(ids):
            raise ValueError("Invalid training-world subset")
        key = (subset, mode)
        if key not in cache:
            packets = [world_map[wid]["packet"] for wid in subset]
            labels = [world_map[wid]["fit_labels"] for wid in subset]
            model = core.fit(packets, labels, list(subset), config=configs[mode], purpose=purpose)
            if sorted(model["training_world_ids"]) != list(subset):
                raise ValueError("Base fitter returned a different training lineage")
            identifier = canonical_hash({"worlds": subset, "mode": mode, "config": configs[mode],
                                         "packets": [canonical_hash(p) for p in packets],
                                         "labels": [canonical_hash(y) for y in labels]})
            path = out / "core_models" / (identifier + ".private.json")
            write_new(path, model)
            cache[key] = model
            cache_manifest.append({"training_world_ids": list(subset), "mode": mode,
                                   "model_file": str(path.relative_to(out)), "model_sha256": canonical_hash(model),
                                   "fit_status": model["fit_status"]})
        return cache[key]

    def fit_gate(training_ids, mode, mask):
        subset = tuple(sorted(training_ids))
        records = [{"packet": world_map[wid]["packet"], "labels": world_map[wid]["fit_labels"],
                    "base_model": base_fit([other for other in subset if other != wid], mode)} for wid in subset]
        config = copy.deepcopy(gate_config)
        if mask is not None:
            config["gate_features"] = list(mask)
        return gate.fit_oof(records, list(subset), config=config, purpose=purpose)

    reports = {name: [] for name in ("strong_gpt", *ARMS)}
    changes = {name: [] for name in ARMS}
    folds = []
    try:
        for held_id in ids:
            held = world_map[held_id]
            training_ids = [wid for wid in ids if wid != held_id]
            folder = out / "outer_worlds" / held["allocation"]
            folder.mkdir(parents=True, exist_ok=False)
            baseline = copy.deepcopy(held["packet"]["baseline_prediction"])
            score0 = score_with_independent_audit(held["packet"]["queries"], baseline, held["evaluation_labels"])
            write_new(folder / "strong_gpt.prediction.json", baseline)
            write_new(folder / "strong_gpt.score.private.json", score0)
            reports["strong_gpt"].append(score0)
            fold = {"held_out_world": held_id, "training_world_ids": training_ids, "arms": {},
                    "held_label_use": "scoring only; absent from every base and gate fit"}
            for arm, (mode, mask) in ARMS.items():
                model = fit_gate(training_ids, mode, mask)
                base = base_fit(training_ids, mode)
                write_new(folder / (arm + ".gate.private.json"), model)
                result = gate.predict(model, base, held["packet"],
                    evaluation_mode="held_out" if purpose == "development" else "engineering_fixture")
                score = score_with_independent_audit(held["packet"]["queries"], result["prediction"], held["evaluation_labels"])
                delta = top1_changes(score0, score)
                write_new(folder / (arm + ".prediction.json"), result)
                write_new(folder / (arm + ".score.private.json"), score)
                write_new(folder / (arm + ".changes.private.json"), delta)
                reports[arm].append(score); changes[arm].append(delta)
                strengths = [row["clipped_strength"] for row in result["diagnostics"]["strengths"]]
                fold["arms"][arm] = {"base_model_sha256": canonical_hash(base), "gate_sha256": canonical_hash(model),
                                     "prediction_sha256": canonical_hash(result["prediction"]),
                                     "kind": model["kind"], "fit_status": model["fit_status"],
                                     "mean_strength": sum(strengths) / len(strengths),
                                     "strength_range": [min(strengths), max(strengths)],
                                     "edited_rows": len(result["ledger"]["edits"]),
                                     "identity_branch": result["ledger"]["identity_branch"]}
            write_new(folder / "fold.private.json", fold)
            folds.append(fold)
        final = {}
        for arm, (mode, mask) in ARMS.items():
            model, base = fit_gate(ids, mode, mask), base_fit(ids, mode)
            write_new(out / "final_candidates" / (arm + ".gate.private.json"), model)
            write_new(out / "final_candidates" / (arm + ".base.private.json"), base)
            final[arm] = {"training_world_ids": list(ids), "gate_sha256": canonical_hash(model),
                          "base_model_sha256": canonical_hash(base), "selection_or_confirmation_performed": False}
        summary = {"schema_version": "recovery-r1-nested-utility-development-1", "purpose": purpose,
                   "status": "ACTUAL_R1_NESTED_UTILITY_DEVELOPMENT_COMPLETE" if purpose == "development" else "ENGINEERING_NESTED_UTILITY_FIXTURE_NOT_MODEL_RESULTS",
                   "world_count": len(worlds), "arms": list(ARMS), "folds": folds,
                   "aggregate": {name: aggregate_score_reports(values) for name, values in reports.items()},
                   "top1_changes": {name: original._sum_changes(values) for name, values in changes.items()},
                   "core_fits": len(cache), "core_model_manifest": cache_manifest, "final_candidates": final,
                   "cache_rule": "Identical training subset, packets, labels, mode and configuration within this retained run only",
                   "gate_training_losses_are_heldout_results": False, "model_or_threshold_selected": False,
                   "confirmation_performed": False, "new_reader_executions": 0,
                   "nonregression_guarantee": False, "twenty_percentage_point_goal_achieved": None}
        write_new(out / "summary.private.json", summary)
        return summary
    except Exception as exc:
        write_new(out / "FAILED.json", {"status": "FAILED_NESTED_UTILITY_ATTEMPT_PRESERVED", "purpose": purpose,
                                       "error_type": type(exc).__name__, "error": str(exc), "completed_folds": len(folds),
                                       "core_model_manifest": cache_manifest})
        raise


def run_manifest(manifest_path, output_dir):
    path, out = Path(manifest_path).resolve(), Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=False); out.chmod(0o700)
    (out / "manifest.original.json").write_bytes(path.read_bytes())
    try:
        manifest = read(path)
        entries = original.validate_manifest_shape(manifest)
        if len(entries) < 3:
            raise ValueError("Nested utility evaluation needs at least three actual development worlds")
        registration, _ = original._registration(manifest, path.parent)
        worlds = [original.revalidate_actual_world(item, path.parent, registration, out / "revalidation" / item["allocation"])
                  for item in entries]
        actors, sources = set(), set()
        for world in worlds:
            a = set(world["packet"]["evidence"]["public_actor_ids"])
            s = {row["source_id"] for row in world["packet"]["evidence"]["sources"]}
            if actors & a or sources & s:
                raise ValueError("Independent development worlds cannot share identities or records")
            actors |= a; sources |= s
        return _run_loaded_worlds(worlds, out / "nested", purpose="development", validation=_ACTUAL_VALIDATION)
    except Exception as exc:
        write_new(out / "FAILED.json", {"status": "FAILED_ACTUAL_NESTED_UTILITY_ATTEMPT_PRESERVED",
                                       "manifest_raw_sha256": raw_hash(path), "error_type": type(exc).__name__, "error": str(exc)})
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    a = parser.parse_args()
    result = run_manifest(a.manifest, a.output_dir)
    print(json.dumps({k: result[k] for k in ("status", "world_count", "core_fits", "model_or_threshold_selected")}))
