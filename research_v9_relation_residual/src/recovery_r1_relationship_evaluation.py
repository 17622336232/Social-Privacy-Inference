"""PRIVATE evaluation and development of complete actual R1 C1 predictions.

Never import this module into a public reader or acquisition policy. The three
learned controls here affect acquaintance scores only. Typed event performance
is scored from the separately retained actual reader, not falsely attributed
to an acquaintance-only correction.
"""
from __future__ import annotations

import argparse
import ast
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score

from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import raw_hash, read, write_new
from corpus_materialize import PublicAcquisitionSession
from corpus_recovery_r1 import require_registered_world
from recovery_r1_relationship_jobs import (
    DEVELOPMENT, REGISTRATION, ROLE_CELLS, SCHEMA, STUDY_ID, validate_execution, validate_relationship_freeze,
)
from relation_evaluation_labels import labels_at
from relation_frontier import FEATURE_NAMES, extract_frontier
from relation_residual import fit_relation_residual, predict_relation_residual


ARMS = ("gpt_intercept_calibration", "gpt_public_structure_residual", "public_structure_only")
METHOD_PLAN = "design/recovery_r1/RELATIONSHIP_DEVELOPMENT_PLAN.json"


def source_hashes(root):
    root = Path(root)
    pending, seen = ["src/recovery_r1_relationship_evaluation.py"], set()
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


def validate_method_plan(root, relationship_freeze):
    root = Path(root)
    plan = read(root / METHOD_PLAN)
    expected = {"status": "ROOT_REVIEWED_R1_C1_DEVELOPMENT_PLAN", "study_id": STUDY_ID,
                "registration_raw_sha256": raw_hash(root / REGISTRATION),
                "relationship_reader_freeze_sha256": canonical_hash(relationship_freeze),
                "source_raw_sha256": source_hashes(root), "arms": list(ARMS),
                "ridge": 1.0, "development_allocations": list(DEVELOPMENT),
                "selection_or_confirmation_enabled": False}
    if any(plan.get(k) != v for k, v in expected.items()):
        raise ValueError("C1 fitting requires its unchanged separately reviewed development plan")
    return plan


def private_labels(job, world):
    """Derive evaluation truth without changing or filtering public predictions."""
    queries = job["queries"]
    if world["world_id"] != job["archive"]["world_id"]:
        raise ValueError("Private truth belongs to another public world")
    truth = labels_at(world, queries["target_ids"], queries["snapshot_at"])
    index = {(row["source_id"], row["target_id"]): row for row in truth["rows"]}
    rows = []
    for pair in queries["pairs"]:
        original = index[(pair["source_id"], pair["target_id"])]
        events = {episode["role"] + ":" + episode["state_at_snapshot"]
                  for episode in original["role_episodes"] if episode["personal_tie_episode"]}
        if not events <= set(ROLE_CELLS):
            raise ValueError("Unrecognized private typed relationship episode")
        rows.append({"pair_id": pair["pair_id"], "personal_tie_label": original["personal_tie_label"],
                     "role_labels": [int(event in events) for event in ROLE_CELLS]})
    return {"classification": "PRIVATE_SYNTHETIC_EVALUATION_ONLY_NEVER_READER_INPUT",
            "relationship_queries_sha256": canonical_hash(queries), "labels": rows,
            "public_observability": "Not inferred from latent truth or absent sparse annotations"}


def _binary(y, p, *, threshold=.5):
    y, p = np.asarray(y), np.asarray(p, dtype=float)
    if y.ndim != 1 or p.shape != y.shape or len(y) == 0 or not set(y) <= {0, 1} or not np.isfinite(p).all() or np.any((p < 0) | (p > 1)):
        raise ValueError("Complete finite binary events are required")
    emitted = p >= threshold
    tp, fp = int(np.sum(emitted & (y == 1))), int(np.sum(emitted & (y == 0)))
    fn, tn = int(np.sum(~emitted & (y == 1))), int(np.sum(~emitted & (y == 0)))
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    clipped = np.clip(p, 1e-12, 1 - 1e-12)
    return {"events": len(y), "positive_events": int(y.sum()), "threshold": threshold,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": precision, "recall": recall,
            "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
            "average_precision": float(average_precision_score(y, p)) if y.sum() else None,
            "binary_brier": float(np.mean((p - y) ** 2)),
            "binary_log_loss": float(np.mean(-y * np.log(clipped) - (1 - y) * np.log1p(-clipped))),
            "log_loss_evaluation_clip": 1e-12, "stored_probabilities_changed": False}


def score_acquaintance(queries, labels, probabilities):
    expected = {p["pair_id"] for p in queries["pairs"]}
    if labels["relationship_queries_sha256"] != canonical_hash(queries):
        raise ValueError("Truth/query binding changed")
    y = {r["pair_id"]: r["personal_tie_label"] for r in labels["labels"]}
    if set(y) != expected or len(labels["labels"]) != len(y) or set(probabilities) != expected:
        raise ValueError("No missing or extra acquaintance event may be scored")
    order = [p["pair_id"] for p in queries["pairs"]]
    result = _binary([y[k] for k in order], [probabilities[k] for k in order])
    per_target = []
    for target in queries["target_ids"]:
        keys = [p["pair_id"] for p in queries["pairs"] if p["target_id"] == target]
        per_target.append({"target_id_private": target, **_binary([y[k] for k in keys], [probabilities[k] for k in keys])})
    ap = [r["average_precision"] for r in per_target if r["average_precision"] is not None]
    result.update(macro_target_ap=float(np.mean(ap)) if ap else None, defined_ap_targets=len(ap),
                  all_negative_targets=len(per_target) - len(ap), per_target_private=per_target,
                  public_observability_strata_status="Not available from latent truth; require independent full public judgments")
    return result


def score_roles(queries, labels, output):
    truth = {r["pair_id"]: r["role_labels"] for r in labels["labels"]}
    predictions = {r["pair_id"]: r["role_probabilities"] for r in output["pairs"]}
    order = [p["pair_id"] for p in queries["pairs"]]
    if (labels["relationship_queries_sha256"] != canonical_hash(queries)
            or output["relationship_queries_sha256"] != canonical_hash(queries)
            or set(truth) != set(order) or set(predictions) != set(order)
            or len(truth) != len(labels["labels"]) or len(predictions) != len(output["pairs"])
            or any(len(truth[k]) != len(ROLE_CELLS) or len(predictions[k]) != len(ROLE_CELLS) for k in order)):
        raise ValueError("Every time-scoped role event must have its unchanged prediction and label")
    result = _binary([v for k in order for v in truth[k]], [v for k in order for v in predictions[k]])
    result["per_role_event"] = {role: _binary([truth[k][i] for k in order], [predictions[k][i] for k in order])
                                for i, role in enumerate(ROLE_CELLS)}
    result["prediction_origin"] = "Actual complete C1 reader; no learned typed-role correction claimed"
    return result


def public_feature_rows(job, output):
    """Use full common archive only; this is not online acquisition evaluation."""
    archive, queries = job["archive"], job["queries"]
    session = PublicAcquisitionSession(archive)
    visited_identities = {}
    for actor in archive["actors"]:
        page = session.acquire_account(actor["actor_id"])
        visited_identities[page["account"]["actor_id"]] = page["account"]
    acquired = session.acquired_packet()
    # A fully visited empty account still has an explicitly returned identity.
    # Preserve that returned public identity without changing the frozen legacy
    # session implementation or exposing any unvisited account inventory.
    identities = {a["actor_id"]: a for a in acquired["visible_identities"]}
    identities.update(visited_identities)
    acquired["visible_identities"] = [identities[k] for k in sorted(identities)]
    pairs = {p["pair_id"]: p for p in queries["pairs"]}
    reader = {"relations": [{"source_id": pairs[r["pair_id"]]["source_id"],
                              "target_id": pairs[r["pair_id"]]["target_id"],
                              "acquaintance_score": r["acquaintance_probability"]} for r in output["pairs"]]}
    features = extract_frontier(acquired, queries["target_ids"], reader, include_visited=True)
    mapped = {(row["source_id"], row["target_id"]): row for row in features["rows"]}
    return [{"pair_id": p["pair_id"], "world_id": archive["world_id"], "source_id": p["source_id"],
             "target_id": p["target_id"], "features": mapped[(p["source_id"], p["target_id"])]["features"],
             "gpt_score": mapped[(p["source_id"], p["target_id"])]["gpt_acquaintance_score"]} for p in queries["pairs"]]


def load_actual_development(root, entries, relationship_freeze):
    """Recheck actual predictions and registered worlds before private scoring."""
    root = Path(root)
    corpus_freeze, _ = validate_relationship_freeze(root, relationship_freeze)
    allocations = [e["allocation"] for e in entries]
    if not 2 <= len(entries) <= 5 or len(set(allocations)) != len(entries) or not set(allocations) <= set(DEVELOPMENT):
        raise ValueError("Use two to five distinct actual development worlds only")
    records = []
    execution_ids = set()
    for entry in entries:
        if set(entry) != {"allocation", "reader_directory", "reader_output", "reader_execution"}:
            raise ValueError("Only declared actual reader artifacts may enter development")
        checked = validate_execution(entry["reader_directory"], entry["reader_output"], entry["reader_execution"])
        if checked["job"]["instruction"].get("relationship_reader_freeze_sha256") != canonical_hash(relationship_freeze):
            raise ValueError("Actual reader used a different relationship contract freeze")
        execution_id = checked["execution"]["execution_id"]
        if execution_id in execution_ids:
            raise ValueError("Different worlds require distinct initially fresh actual reader executions")
        execution_ids.add(execution_id)
        world_path = root / "private/corpus_recovery_r1/worlds" / (entry["allocation"] + ".json")
        world = read(world_path)
        if require_registered_world(root, corpus_freeze, world) != entry["allocation"]:
            raise ValueError("Private world is not the registered retained draw")
        job, output = checked["job"], checked["output"]
        selection = read(root / "private/corpus_recovery_r1/target_selection" / (world["world_id"] + ".json"))
        if (selection.get("phase") != "development" or selection.get("study_id") != STUDY_ID
                or selection.get("archive_sha256") != job["archive"]["archive_sha256"]
                or selection.get("target_actor_ids") != job["queries"]["target_ids"]
                or selection.get("selection_sha256") != canonical_hash({k: v for k, v in selection.items() if k != "selection_sha256"})):
            raise ValueError("Actual relationship targets changed after language sealing")
        labels = private_labels(job, world)
        features = public_feature_rows(job, output)
        records.append({"allocation": entry["allocation"], "world_id": world["world_id"], "job": job,
                        "output": output, "labels": labels, "public_features": features,
                        "validation": checked["validation"], "execution_id": execution_id,
                        "retained_private_world_raw_sha256": raw_hash(world_path)})
    return records


def _training_rows(record, arm):
    labels = {r["pair_id"]: r["personal_tie_label"] for r in record["labels"]["labels"]}
    return [{**{k: v for k, v in row.items() if k != "pair_id"},
             "gpt_score": .5 if arm == "public_structure_only" else row["gpt_score"],
             "personal_tie_label": labels[row["pair_id"]]} for row in record["public_features"]]


def run_development(root, entries, relationship_freeze, output_directory, *, ridge=1.0):
    """One fixed diagnostic fit per outer world/arm; no selection or confirmation."""
    if ridge != 1.0:
        raise ValueError("The prospectively fixed development ridge is 1.0")
    method_plan = validate_method_plan(root, relationship_freeze)
    records = load_actual_development(root, entries, relationship_freeze)
    output_directory = Path(output_directory)
    output_directory.mkdir(parents=True, exist_ok=False)
    summary = {"schema_version": SCHEMA + ":development", "study_id": STUDY_ID,
               "status": "actual_leave_one_world_out_development_not_confirmation",
               "relationship_reader_freeze_sha256": canonical_hash(relationship_freeze),
               "development_method_plan_sha256": canonical_hash(method_plan),
               "source_manifest": {str(Path(__file__).name): raw_hash(__file__)},
               "arms": list(ARMS), "worlds": [], "ridge": ridge, "threshold_selected": False,
               "new_semantic_model_calls": 0, "typed_role_learning_performed": False,
               "twenty_point_profile_goal_evaluated": False, "heldout_nonregression_guaranteed": False}
    for held in records:
        training = [r for r in records if r["world_id"] != held["world_id"]]
        train_ids = [r["world_id"] for r in training]
        target_dir = output_directory / held["allocation"]
        target_dir.mkdir()
        baseline = {r["pair_id"]: r["acquaintance_probability"] for r in held["output"]["pairs"]}
        result = {"allocation": held["allocation"], "heldout_world_id_private": held["world_id"],
                  "training_world_ids_private": train_ids, "actual_execution_id": held["execution_id"],
                  "actual_validation": held["validation"],
                  "baseline": score_acquaintance(held["job"]["queries"], held["labels"], baseline),
                  "actual_typed_role_baseline": score_roles(held["job"]["queries"], held["labels"], held["output"]),
                  "arms": {}}
        write_new(target_dir / "private_evaluation_labels.json", held["labels"])
        write_new(target_dir / "public_feature_rows.json", held["public_features"])
        for arm in ARMS:
            names = [] if arm == "gpt_intercept_calibration" else list(FEATURE_NAMES)
            rows = [row for record in training for row in _training_rows(record, arm)]
            model = fit_relation_residual(rows, train_ids, names, ridge=ridge, purpose="development")
            if held["world_id"] in model["training_world_ids"]:
                raise AssertionError("Held-out world entered a C1 fit")
            predictions = {r["pair_id"]: predict_relation_residual(model, .5 if arm == "public_structure_only" else r["gpt_score"], r["features"])
                           for r in held["public_features"]}
            score = score_acquaintance(held["job"]["queries"], held["labels"], predictions)
            truth = {r["pair_id"]: r["personal_tie_label"] for r in held["labels"]["labels"]}
            corrected = sum((baseline[k] >= .5) != bool(truth[k]) and (predictions[k] >= .5) == bool(truth[k]) for k in truth)
            broken = sum((baseline[k] >= .5) == bool(truth[k]) and (predictions[k] >= .5) != bool(truth[k]) for k in truth)
            result["arms"][arm] = {"score": score, "corrected_baseline_decisions_at_half": corrected,
                                   "broken_baseline_decisions_at_half": broken, "optimizer_success": model["optimizer_success"],
                                   "fallback_to_zero": model["fallback_to_zero"]}
            write_new(target_dir / (arm + ".model.json"), model)
            write_new(target_dir / (arm + ".predictions.json"), {"relationship_queries_sha256": canonical_hash(held["job"]["queries"]),
                       "acquaintance_probabilities": predictions, "typed_role_probabilities": "not predicted by this acquaintance-only arm"})
        write_new(target_dir / "scores.json", result)
        summary["worlds"].append(result)
    write_new(output_directory / "development_summary.private.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "manifest", "relationship-freeze", "output-directory"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    manifest = read(args.manifest)
    if set(manifest) != {"study_id", "entries"} or manifest["study_id"] != STUDY_ID:
        raise ValueError("Use an explicit R1 development manifest")
    result = run_development(args.root, manifest["entries"], read(args.relationship_freeze), args.output_directory)
    import json
    print(json.dumps({"status": result["status"], "worlds": len(result["worlds"]), "arms": result["arms"],
                      "new_semantic_model_calls": 0, "summary_is_private": True}))


if __name__ == "__main__":
    main()
