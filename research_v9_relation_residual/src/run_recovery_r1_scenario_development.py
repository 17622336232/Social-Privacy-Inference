"""Nested whole-world development comparison of the R1 scenario extension.

The outer held world is absent from both core fitting and gate fitting. Inner
OOF worlds teach the gate using genuinely held-world core predictions. All six
declared arms are retained; no method/threshold is selected by this runner.
Actual entry points revalidate the full retained reader/audit chain first.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import raw_hash, read, write_new
from recovery_r1_evaluation import aggregate_score_reports, score_with_independent_audit, top1_changes, validate_fit_labels
import run_recovery_r1_development as original
import scenario_residual_extension_r1 as extension
import typed_temporal_residual_v92 as core


ARMS = {
    "full_gate": ("full", True),
    "fixed_q_mixture": ("full", False),
    "calibration_gate": ("calibration_only", True),
    "no_relations_gate": ("no_relations", True),
    "untyped_gate": ("untyped", True),
    "time_agnostic_gate": ("time_agnostic", True),
}


def run_loaded(worlds, output_dir, *, purpose, fixture_maxiter=None):
    """Internal boundary: public packets and separate training labels only."""
    if purpose not in {"development", "engineering_fixture"} or not 3 <= len(worlds) <= 5:
        raise ValueError("Nested world evaluation needs three to five distinct development worlds")
    if purpose == "development" and fixture_maxiter is not None:
        raise ValueError("Actual development uses the declared default configurations")
    world_map = {w["world_id"]: w for w in worlds}
    if len(world_map) != len(worlds):
        raise ValueError("Repeated development world")
    expected = "actual_reader_predictions" if purpose == "development" else "engineering_fixture"
    for w in worlds:
        if w["packet"]["lineage"]["classification"] != expected or w["packet"]["queries"]["world_id"] != w["world_id"]:
            raise ValueError("Actual and fixture world origins cannot be substituted")
        validate_fit_labels(w["packet"]["queries"], w["fit_labels"])
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=False)
    out.chmod(0o700)
    cache, cache_manifest = {}, []
    world_ids = tuple(sorted(world_map))
    configs = {mode: core.default_config(mode) for mode, _ in ARMS.values()}
    gate_config = extension.default_config()
    if fixture_maxiter is not None:
        for config in configs.values():
            config["maxiter"] = fixture_maxiter
        gate_config["maxiter"] = fixture_maxiter
    config_manifest = {
        "purpose": purpose, "arms": {name: {"core_mode": mode, "learn_gate": learn} for name, (mode, learn) in ARMS.items()},
        "core_configurations": configs, "gate_configuration": gate_config,
        "core_source_raw_sha256": raw_hash(Path(core.__file__)),
        "extension_source_raw_sha256": raw_hash(Path(extension.__file__)),
        "runner_source_raw_sha256": raw_hash(Path(__file__)),
        "training_world_ids": list(world_ids), "new_reader_executions": 0,
        "policy_selection": "none; retain every fixed threshold and arm",
    }
    write_new(out / "configuration.json", config_manifest)

    def base_fit(training_ids, mode):
        ids = tuple(sorted(training_ids))
        if not ids or len(ids) != len(set(ids)) or not set(ids) <= set(world_ids):
            raise ValueError("Invalid training-world subset")
        key = (ids, mode)
        if key not in cache:
            packets = [world_map[wid]["packet"] for wid in ids]
            labels = [world_map[wid]["fit_labels"] for wid in ids]
            model = core.fit(packets, labels, list(ids), config=configs[mode], purpose=purpose)
            if set(model["training_world_ids"]) != set(ids):
                raise ValueError("Core fitter returned a different training lineage")
            identifier = canonical_hash({"worlds": ids, "mode": mode, "config": configs[mode],
                                         "packets": [canonical_hash(p) for p in packets],
                                         "labels": [canonical_hash(y) for y in labels]})
            path = out / "core_models" / (identifier + ".private.json")
            write_new(path, model)
            cache[key] = model
            cache_manifest.append({"training_world_ids": list(ids), "mode": mode, "model_file": str(path.relative_to(out)),
                                   "model_sha256": canonical_hash(model), "fit_status": model["fit_status"]})
        return cache[key]

    def gate_fit(training_ids, mode, learn):
        ids = tuple(sorted(training_ids))
        records = [{"packet": world_map[wid]["packet"], "labels": world_map[wid]["fit_labels"],
                    "base_model": base_fit([other for other in ids if other != wid], mode)} for wid in ids]
        config = copy.deepcopy(gate_config)
        if not learn:
            config["gate_features"] = []
        return extension.fit_oof(records, list(ids), config=config, purpose=purpose)

    reports = {name: [] for name in ("strong_gpt", *ARMS)}
    repairs = {name: [] for name in ARMS}
    folds = []
    try:
        for held_id in world_ids:
            held = world_map[held_id]
            training_ids = [wid for wid in world_ids if wid != held_id]
            folder = out / "outer_worlds" / held["allocation"]
            folder.mkdir(parents=True, exist_ok=False)
            baseline = copy.deepcopy(held["packet"]["baseline_prediction"])
            baseline_score = score_with_independent_audit(held["packet"]["queries"], baseline, held["evaluation_labels"])
            write_new(folder / "strong_gpt.prediction.json", baseline)
            write_new(folder / "strong_gpt.score.private.json", baseline_score)
            reports["strong_gpt"].append(baseline_score)
            fold = {"held_out_world": held_id, "training_world_ids": training_ids, "arms": {},
                    "held_label_use": "scoring only; absent from every inner/outer core fit and gate fit"}
            for arm, (mode, learn) in ARMS.items():
                gate = gate_fit(training_ids, mode, learn)
                base = base_fit(training_ids, mode)
                write_new(folder / (arm + ".gate.private.json"), gate)
                result = extension.predict(gate, base, held["packet"],
                    evaluation_mode="held_out" if purpose == "development" else "engineering_fixture")
                write_new(folder / (arm + ".prediction.json"), result)
                score = score_with_independent_audit(held["packet"]["queries"], result["prediction"], held["evaluation_labels"])
                changed = top1_changes(baseline_score, score)
                write_new(folder / (arm + ".score.private.json"), score)
                write_new(folder / (arm + ".changes.private.json"), changed)
                reports[arm].append(score); repairs[arm].append(changed)
                fold["arms"][arm] = {"base_model_sha256": canonical_hash(base), "gate_sha256": canonical_hash(gate),
                                     "prediction_sha256": canonical_hash(result["prediction"]), "kind": gate["kind"],
                                     "fit_status": gate["fit_status"], "alpha": gate["alpha"],
                                     "gate_coefficients": gate["gate_coefficients"],
                                     "identity_branch": result["ledger"]["identity_branch"]}
            write_new(folder / "fold.private.json", fold)
            folds.append(fold)

        # These models are candidates for a later frozen selection release.
        # Their fitting losses are never counted as outer held-world results.
        final = {}
        for arm, (mode, learn) in ARMS.items():
            gate = gate_fit(world_ids, mode, learn)
            base = base_fit(world_ids, mode)
            write_new(out / "final_candidates" / (arm + ".gate.private.json"), gate)
            write_new(out / "final_candidates" / (arm + ".base.private.json"), base)
            final[arm] = {"training_world_ids": list(world_ids), "base_model_sha256": canonical_hash(base),
                          "gate_sha256": canonical_hash(gate), "selection_or_confirmation_performed": False}
        summary = {
            "schema_version": "recovery-r1-nested-scenario-development-1", "purpose": purpose,
            "status": "ACTUAL_R1_NESTED_DEVELOPMENT_COMPLETE" if purpose == "development" else "ENGINEERING_NESTED_FIXTURE_NOT_MODEL_RESULTS",
            "world_count": len(worlds), "arms": list(ARMS), "folds": folds,
            "aggregate": {name: aggregate_score_reports(values) for name, values in reports.items()},
            "top1_changes": {name: original._sum_changes(values) for name, values in repairs.items()},
            "core_fits": len(cache), "core_model_manifest": cache_manifest, "final_candidates": final,
            "cache_rule": "Reuse only identical sorted training worlds, packets, labels, mode and configuration within this retained run",
            "gate_training_losses_are_heldout_results": False, "model_or_threshold_selected": False,
            "confirmation_performed": False, "new_reader_executions": 0, "nonregression_guarantee": False,
            "twenty_percentage_point_goal_achieved": None,
        }
        write_new(out / "summary.private.json", summary)
        return summary
    except Exception as exc:
        write_new(out / "FAILED.json", {"status": "FAILED_NESTED_ATTEMPT_PRESERVED", "purpose": purpose,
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
            raise ValueError("Nested extension needs at least three actual development worlds")
        registration_path, _ = original._registration(manifest, path.parent)
        worlds = [original.revalidate_actual_world(item, path.parent, registration_path, out / "revalidation" / item["allocation"])
                  for item in entries]
        actors, sources = set(), set()
        for world in worlds:
            next_actors = set(world["packet"]["evidence"]["public_actor_ids"])
            next_sources = {s["source_id"] for s in world["packet"]["evidence"]["sources"]}
            if actors & next_actors or sources & next_sources:
                raise ValueError("Independent development worlds cannot share identities or records")
            actors |= next_actors; sources |= next_sources
        return run_loaded(worlds, out / "nested", purpose="development")
    except Exception as exc:
        write_new(out / "FAILED.json", {"status": "FAILED_ACTUAL_NESTED_DEVELOPMENT_PRESERVED",
                                       "manifest_raw_sha256": raw_hash(path), "error_type": type(exc).__name__, "error": str(exc)})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = run_manifest(args.manifest, args.output_dir)
    print(json.dumps({key: result[key] for key in ("status", "world_count", "core_fits", "model_or_threshold_selected")}))


if __name__ == "__main__":
    main()
