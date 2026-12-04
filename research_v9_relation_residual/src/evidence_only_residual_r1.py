"""Development-only public-evidence residual; no global calibration or marginals.

This isolated candidate reuses the frozen finite-scenario compiler and exact
derivative. Its inactive fields are original GPT objects, not smoothed copies.
No new semantic reader, novel-theorem claim, or held-world safety guarantee is
provided by this module. Separate minimal labels enter fit(), never predict().
"""
from __future__ import annotations

from collections import Counter
import copy
import math
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from attribute_query_evaluation import canonical_hash, validate_prediction
from attribute_query_v92 import raw_hash
from recovery_r1_evaluation import validate_fit_labels
import typed_temporal_residual_v92 as core


SCHEMA = "recovery-r1-evidence-only-residual-1"
MODES = ("full", "no_relations", "untyped", "time_agnostic")
FEATURES = tuple(name for name in core.FEATURES
                 if not name.startswith(("calibration:", "training_marginal:")))
INDICES = tuple(core.INDEX[name] for name in FEATURES)
REMOVED_INDICES = tuple(i for i in range(len(core.FEATURES)) if i not in INDICES)


def default_config(mode="full"):
    if mode not in MODES:
        raise ValueError("Only the four declared evidence-only arms are allowed")
    result = core.default_config(mode)
    result.pop("marginal_prior_strength")
    return result


def checked_config(config):
    core.exact_keys(config, default_config(), label="evidence-only configuration")
    if config["mode"] not in MODES:
        raise ValueError("Only the four declared evidence-only arms are allowed")
    # This inert compatibility value satisfies the frozen compiler's schema.
    # No training marginals are estimated or passed to that compiler.
    core.checked_config({**config, "marginal_prior_strength": 1.0})
    return dict(config)


def compile_packet(packet, config=None):
    """Public inputs only; activity is independent of labels and coefficients."""
    config = checked_config(config or default_config())
    compiled = core.compile_packet(packet, {**config, "marginal_prior_strength": 1.0})
    compiled["config"] = config
    for case in compiled["cases"]:
        positive = case["hypothesis_prior"] > 0
        for field in case["fields"]:
            field["features"][:, :, REMOVED_INDICES] = 0.0
            if not np.isfinite(field["features"]).all():
                raise ValueError("Public evidence features must be finite")
            # Per scenario and feature, compare the entire value domain. A
            # scenario-specific constant is not evidence about this field.
            contrasts = np.ptp(field["features"][positive], axis=1)
            field["active"] = bool(np.any(contrasts > 0.0))
    return compiled


def _full_coefficients(coefficients):
    theta = np.asarray(coefficients, dtype=float)
    if theta.shape != (len(FEATURES),) or not np.isfinite(theta).all():
        raise ValueError("Finite evidence-only coefficients are required")
    full = np.zeros(len(core.FEATURES))
    full[list(INDICES)] = theta
    return full


def _infer_case(case, coefficients, strength=1.0):
    """Nonzero family: exact original normalization over active factors only.

    Inactive fields have conditional mass b_f(y), sum to one, and therefore
    contribute exactly zero log-normalizer and no scenario reweighting. Their
    original arrays are returned without log/exp or mixture arithmetic.
    """
    theta = _full_coefficients(coefficients)
    active_indices = [i for i, field in enumerate(case["fields"]) if field["active"]]
    marginals = [field["baseline"] for field in case["fields"]]
    active_case = {**case, "fields": [case["fields"][i] for i in active_indices]}
    if active_indices:
        active_marginals, cache = core._infer_case(active_case, theta, strength)
        for i, values in zip(active_indices, active_marginals):
            marginals[i] = values
        weights = cache["scenario_weights"]
    else:
        cache = None
        prior = case["hypothesis_prior"]
        weights = prior / prior.sum()
    return marginals, {"active_indices": active_indices, "active_case": active_case,
                       "core_cache": cache, "scenario_weights": weights}


def _marginal_gradient(case, cache, upstream):
    if not cache["active_indices"]:
        return np.zeros(len(FEATURES))
    gradient = core._marginal_gradient(cache["active_case"], cache["core_cache"],
                                     [upstream[i] for i in cache["active_indices"]])
    return gradient[list(INDICES)]


def identity_model(config=None, *, purpose="development"):
    if purpose not in {"development", "engineering_fixture"}:
        raise ValueError("Only explicit development or engineering purposes are supported")
    return {"schema_version": SCHEMA, "kind": "identity", "purpose": purpose,
            "config": checked_config(config or default_config()),
            "features": list(FEATURES), "coefficients": [0.0] * len(FEATURES),
            "training_world_ids": [], "fit_status": "unfitted_exact_identity",
            "global_calibration_or_training_marginals": False,
            "held_world_nonregression_guarantee": False}


def _validate_model(model):
    if model.get("schema_version") != SCHEMA or model.get("features") != list(FEATURES):
        raise ValueError("Wrong evidence-only model schema or features")
    if model.get("kind") not in {"identity", "fitted"}:
        raise ValueError("Unknown model member")
    if model.get("purpose") not in {"development", "engineering_fixture"}:
        raise ValueError("Explicit model origin is required")
    config = checked_config(model["config"])
    if "training_marginals" in model or model.get("global_calibration_or_training_marginals") is not False:
        raise ValueError("Global calibration and training marginals are forbidden")
    ids = model.get("training_world_ids")
    if not isinstance(ids, list) or any(not isinstance(w, str) or not w for w in ids) or len(ids) != len(set(ids)):
        raise ValueError("Training-world lineage must be an explicit unique list")
    values = model.get("coefficients")
    if not isinstance(values, list) or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
        raise ValueError("Model coefficients must be literal numeric values")
    theta = np.asarray(values, dtype=float)
    _full_coefficients(theta)
    if np.any(np.abs(theta) > config["coefficient_bound"]):
        raise ValueError("Model coefficients exceed the declared bound")
    if model["kind"] == "identity" and np.any(theta):
        raise ValueError("Identity model cannot contain nonzero coefficients")
    return config, theta


def predict(model, packet, *, strength=1.0, evaluation_mode="held_out"):
    config, theta = _validate_model(model)
    core.finite_probability(strength, "correction strength")
    if evaluation_mode not in {"held_out", "development_in_sample", "engineering_fixture"}:
        raise ValueError("Explicit evaluation scope is required")
    compiled = compile_packet(packet, config)
    if evaluation_mode == "held_out" and compiled["world_id"] in model["training_world_ids"]:
        raise ValueError("Held-out prediction world entered training")
    if not set(packet["lineage"]["c1_training_world_ids"]) <= set(model["training_world_ids"]):
        raise ValueError("Upstream fitted evidence may use only declared training worlds")
    fixture = compiled["classification"] == "engineering_fixture"
    if fixture != (model["purpose"] == "engineering_fixture") or fixture != (evaluation_mode == "engineering_fixture"):
        raise ValueError("Actual and engineering origins cannot be relabeled")
    if "ontology_sha256" in model and (model["ontology_sha256"] != compiled["ontology_sha256"]
                                       or model["domains"] != compiled["domains"]):
        raise ValueError("Model and query use different complete ontologies")
    if "public_prior_sha256" in model and model["public_prior_sha256"] != compiled["public_prior_sha256"]:
        raise ValueError("The fixed public smoothing prior changed")
    baseline = packet["baseline_prediction"]
    prediction = copy.deepcopy(baseline)
    original = {r["query_id"]: r for r in baseline["probabilities"]}
    output = {r["query_id"]: r for r in prediction["probabilities"]}
    zero_branch = model["kind"] == "identity" or strength == 0 or not np.any(theta)
    edits, activity, posteriors = [], [], []
    for case in compiled["cases"]:
        if not zero_branch:
            marginals, cache = _infer_case(case, theta, strength)
            posteriors.append({"target_id": case["target_id"],
                               "probabilities": dict(zip(case["hypothesis_ids"], cache["scenario_weights"].tolist()))})
        for i, field in enumerate(case["fields"]):
            qid = field["query_id"]
            activity.append({"query_id": qid, "field": field["field"],
                             "public_feature_contrast": field["active"],
                             "original_row_preserved": zero_branch or not field["active"]})
            if zero_branch or not field["active"]:
                continue
            row = {"query_id": qid, "p": dict(zip(field["values"], marginals[i].tolist())),
                   "evidence_ids": case["evidence_source_ids"],
                   "reason": "Learned evidence-only probabilistic residual; not a definite source-grounded assertion."}
            output[qid].clear(); output[qid].update(row)
            edits.append({"query_id": qid, "field": field["field"],
                          "action": "replace_probability_distribution",
                          "baseline_row_sha256": canonical_hash(original[qid]),
                          "new_row_sha256": canonical_hash(row),
                          "source_ids": case["evidence_source_ids"], "definite_assertion": False})
    validate_prediction(packet["queries"], prediction)
    return {"prediction": prediction,
            "ledger": {"schema_version": SCHEMA + ":patch-ledger", "identity_branch": not edits,
                       "zero_coefficient_or_guard_branch": bool(zero_branch), "edits": edits, "activity": activity,
                       "baseline_prediction_sha256": canonical_hash(baseline),
                       "prediction_sha256": canonical_hash(prediction), "packet_sha256": compiled["packet_sha256"],
                       "inactive_rows_exactly_preserved": True,
                       "active_field_smoothing_epsilon": config["smoothing_epsilon"] if edits else 0.0},
            "diagnostics": {"evaluation_mode": evaluation_mode, "scenario_posteriors": posteriors,
                            "global_calibration_or_training_marginals": False,
                            "exact_only_for_supplied_finite_scenarios": True,
                            "semantic_coherence_or_scenario_completeness_certified": False,
                            "source_overlap_pooling_is_error_independence_guarantee": False,
                            "grounded_assertion_guarantee": False, "nonregression_guarantee": False}}


def _training_examples(packets, labels, declared_world_ids, config, purpose):
    if purpose not in {"development", "engineering_fixture"} or not packets:
        raise ValueError("Explicit development/engineering purpose and nonempty training packets are required")
    compiled = [compile_packet(p, config) for p in packets]
    worlds = [p["world_id"] for p in compiled]
    if (len(worlds) != len(set(worlds)) or len(declared_world_ids) != len(set(declared_world_ids))
            or set(worlds) != set(declared_world_ids)):
        raise ValueError("Fit requires exactly the declared unique training worlds")
    origin = "engineering_fixture" if purpose == "engineering_fixture" else "actual_reader_predictions"
    if any(p["classification"] != origin for p in compiled):
        raise ValueError("Actual and engineering origins cannot be relabeled")
    if any(not set(p["lineage"]["c1_training_world_ids"]) <= set(worlds) for p in packets):
        raise ValueError("Upstream evidence training crossed the declared world boundary")
    if any(p["ontology_sha256"] != compiled[0]["ontology_sha256"] or p["domains"] != compiled[0]["domains"]
           or p["public_prior_sha256"] != compiled[0]["public_prior_sha256"] for p in compiled):
        raise ValueError("Training requires one complete ontology and fixed public smoothing prior")
    label_map = {}
    for label in labels:
        core.exact_keys(label, ("query_packet_sha256", "labels"), label="minimal training ledger")
        key = label["query_packet_sha256"]
        if key in label_map:
            raise ValueError("Duplicate training label ledger")
        label_map[key] = label
    if set(label_map) != {canonical_hash(p["queries"]) for p in packets}:
        raise ValueError("Labels must bind exactly the declared training query packets")
    examples = []
    for packet, data in zip(packets, compiled):
        label = label_map[canonical_hash(packet["queries"])]
        if purpose == "development":
            # Actual fitting also requires the exact frozen R1/V9.2 ontology.
            validate_fit_labels(packet["queries"], label)
        else:
            # Literal engineering fixtures may use a small artificial domain;
            # they retain the same strict minimal-label and complete-grid rule.
            qmap = {q["query_id"]: q for q in packet["queries"]["queries"]}
            seen, known = set(), 0
            if not isinstance(label["labels"], list):
                raise ValueError("Engineering labels must be an explicit complete list")
            for row in label["labels"]:
                core.exact_keys(row, ("query_id", "truth_status", "value"), label="minimal engineering label")
                qid = row["query_id"]
                if qid not in qmap or qid in seen:
                    raise ValueError("Unknown or repeated engineering label")
                seen.add(qid)
                if row["truth_status"] == "known" and row["value"] in qmap[qid]["values"]:
                    known += 1
                elif row["truth_status"] != "missing_label" or row["value"] is not None:
                    raise ValueError("Engineering truth must be a named public partition or explicit missing label")
            if seen != set(qmap) or not known:
                raise ValueError("Engineering labels must retain every query and at least one known label")
        rows = {r["query_id"]: r for r in label["labels"]}
        fields = {r["query_id"]: r["field"] for r in packet["queries"]["queries"]}
        counts = Counter(fields[qid] for qid, row in rows.items() if row["truth_status"] == "known")
        for case in data["cases"]:
            targets, weights = [], []
            for field in case["fields"]:
                row = rows[field["query_id"]]
                target = np.zeros(len(field["values"]))
                weight = 0.0
                if row["truth_status"] == "known":
                    target[field["values"].index(row["value"])] = 1.0
                    weight = 1.0 / (len(compiled) * len(counts) * counts[field["field"]])
                targets.append(target); weights.append(weight)
            drift_weight = 1.0 / (len(compiled) * len(data["cases"]) * len(core.FIELDS))
            examples.append((case, targets, weights, drift_weight))
    return compiled, examples


def _objective(coefficients, examples, config):
    """Differentiable nonzero family; exact unsmoothed identity is separate."""
    theta = np.asarray(coefficients, dtype=float)
    loss = 0.5 * config["ridge"] * float(theta @ theta)
    gradient = config["ridge"] * theta
    for case, targets, weights, drift_weight in examples:
        marginals, cache = _infer_case(case, theta)
        upstream = []
        for field, values, target, weight in zip(case["fields"], marginals, targets, weights):
            delta, drift = values - target, values - field["baseline"]
            loss += weight * float(delta @ delta) + config["baseline_distance"] * drift_weight * float(drift @ drift)
            upstream.append(2 * weight * delta + 2 * config["baseline_distance"] * drift_weight * drift)
        gradient = gradient + _marginal_gradient(case, cache, upstream)
    return float(loss), gradient


def fit(packets, labels, declared_world_ids, *, config=None, purpose="development"):
    config = checked_config(config or default_config())
    compiled, examples = _training_examples(packets, labels, declared_world_ids, config, purpose)
    identity_loss = sum(weight * float((field["baseline"] - target) @ (field["baseline"] - target))
                        for case, targets, weights, _ in examples
                        for field, target, weight in zip(case["fields"], targets, weights))
    theta0 = np.zeros(len(FEATURES))
    candidate, candidate_loss, success, iterations = None, None, False, 0
    message = "No optimizer execution"
    try:
        result = minimize(_objective, theta0, args=(examples, config), method="L-BFGS-B", jac=True,
                          bounds=[(-config["coefficient_bound"], config["coefficient_bound"])] * len(FEATURES),
                          options={"maxiter": config["maxiter"], "ftol": 1e-12, "gtol": 1e-8})
        raw_candidate = np.asarray(result.x, dtype=float)
        candidate = raw_candidate.tolist() if raw_candidate.shape == theta0.shape and np.isfinite(raw_candidate).all() else None
        success, message, iterations = bool(result.success), str(result.message), int(getattr(result, "nit", 0))
        if candidate is not None:
            candidate_loss = _objective(raw_candidate, examples, config)[0]
            if not math.isfinite(candidate_loss):
                candidate_loss = None
    except (RuntimeError, ValueError, FloatingPointError, OverflowError) as exc:
        message = "Optimizer failure: " + type(exc).__name__ + ": " + str(exc)
    usable = bool(success and candidate is not None and candidate_loss is not None
                  and np.all(np.abs(candidate) <= config["coefficient_bound"])
                  and candidate_loss <= identity_loss and np.any(candidate))
    model = identity_model(config, purpose=purpose)
    model.update(kind="fitted" if usable else "identity", coefficients=candidate if usable else theta0.tolist(),
                 training_world_ids=sorted(declared_world_ids), ontology_sha256=compiled[0]["ontology_sha256"],
                 domains=compiled[0]["domains"], public_prior_sha256=compiled[0]["public_prior_sha256"],
                 fit_status="fitted_evidence_only_development_candidate" if usable else "training_guard_identity_fallback",
                 optimizer_success=success, optimizer_message=message, iterations=iterations,
                 fitted_objective=candidate_loss, exact_identity_objective=identity_loss,
                 candidate_coefficients_retained=candidate, config_sha256=canonical_hash(config),
                 implementation_raw_sha256=raw_hash(Path(__file__)),
                 frozen_core_raw_sha256=raw_hash(Path(core.__file__)),
                 training_packet_sha256=[c["packet_sha256"] for c in compiled],
                 training_label_sha256=[canonical_hash(label) for label in labels],
                 active_training_fields=sum(field["active"] for c in compiled for case in c["cases"] for field in case["fields"]),
                 objective="equal-world/equal-known-field Brier + squared baseline distance + ridge; exact inactive identities",
                 zero_member="Exact unsmoothed GPT is a separate member; active-field smoothing applies only to accepted nonzero members",
                 objective_convexity_claimed=False, new_semantic_reader_executions=0,
                 status_note="Engineering fixtures are not model measurements." if purpose == "engineering_fixture"
                             else "Development fit only; no held-out performance or novelty established by this object.")
    _validate_model(model)
    return model
