"""Experimental field-wise utility gate for an unchanged scenario residual.

This is a separately declared development candidate, not a performance result
or a guarantee of improvement. With b the strong-GPT distribution, r an OOF
structured proposal, d=r-b, A=||d||^2 and T=d.(one_hot(y)-b), the exact change
in Brier loss at mixing strength a is A*a*a - 2*T*a. A small shared linear gate
is fitted by a convex quadratic program with 0 <= X beta <= 1 on its training
examples. Prediction clips its public linear score to [0,1]. The training
feasibility constraints and exact zero comparator do not certify held-world
nonregression. Final per-field mixtures are marginals, not the original shared
scenario joint posterior.

Truth enters only a separate OOF label argument. A further outer whole-world
split is required to evaluate the fitted gate. No reader is called here, and
no existing corpus, reader instruction, core model or scorer is changed.
"""
from __future__ import annotations

import copy
from collections import Counter
import hashlib
import math
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, minimize

import typed_temporal_residual_v92 as core
from scenario_residual_extension_r1 import _source_concentrations


SCHEMA = "r1-oof-field-correction-utility-gate-1"
SHARED_FEATURES = (
    "intercept", "baseline_max", "baseline_margin", "baseline_entropy",
    "candidate_max", "candidate_entropy", "top_category_disagreement",
    "half_squared_displacement", "total_variation", "scenario_entropy",
    "unresolved_scenario_mass", "direct_support", "relation_support",
    "unresolved_time_fraction", "disjoint_time_fraction",
    "evidence_supports_direction", "source_concentration",
)
FEATURES = SHARED_FEATURES + tuple("field_bias:" + f for f in core.FIELDS)
EVIDENCE_COLUMNS = tuple(i for i, name in enumerate(core.FEATURES)
                         if name.startswith(("direct:", "relation:", "untyped:")))
DIRECT_COLUMNS = tuple(i for i, name in enumerate(core.FEATURES) if name.startswith("direct:"))
RELATION_COLUMNS = tuple(i for i, name in enumerate(core.FEATURES)
                        if name.startswith(("relation:", "untyped:")))
UNRESOLVED_COLUMNS = tuple(i for i in EVIDENCE_COLUMNS if core.FEATURES[i].endswith(":unresolved"))
DISJOINT_COLUMNS = tuple(i for i in EVIDENCE_COLUMNS if core.FEATURES[i].endswith(":disjoint"))


def default_config():
    return {"baseline_distance": .05, "shared_ridge": .05, "field_ridge": .2,
            "coefficient_bound": 2.0, "maxiter": 600, "gate_features": list(FEATURES)}


def checked_config(config=None):
    config = copy.deepcopy(default_config() if config is None else config)
    core.exact_keys(config, default_config(), label="utility gate configuration")
    for name in ("baseline_distance", "shared_ridge", "field_ridge", "coefficient_bound"):
        v = config[name]
        if isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) or v < 0:
            raise ValueError("Invalid utility gate penalty/bound")
    if config["coefficient_bound"] <= 0:
        raise ValueError("A positive coefficient bound is required")
    if isinstance(config["maxiter"], bool) or not isinstance(config["maxiter"], int) or config["maxiter"] < 1:
        raise ValueError("A positive iteration limit is required")
    names = config["gate_features"]
    if not isinstance(names, list) or len(set(names)) != len(names) or any(n not in FEATURES for n in names):
        raise ValueError("Gate mask must name unique declared public features")
    return config


def _entropy(probabilities, *, positive_support_only=False):
    p = np.asarray(probabilities, dtype=float)
    positive = p > 0
    size = int(positive.sum()) if positive_support_only else len(p)
    return -float(p[positive] @ np.log(p[positive])) / math.log(size) if size > 1 else 0.0


def _bounded_support(contrast, prior, columns):
    s = contrast[:, columns].sum(axis=1)
    return float(prior @ (s / (1.0 + s)))


def _features(field, baseline, candidate, prior, family, concentration):
    """Only probabilities and public compiled routes; no identity-name feature."""
    tensor = field["features"]
    contrast = np.ptp(tensor, axis=1)
    total = contrast[:, EVIDENCE_COLUMNS].sum(axis=1)
    unresolved = contrast[:, UNRESOLVED_COLUMNS].sum(axis=1)
    disjoint = contrast[:, DISJOINT_COLUMNS].sum(axis=1)
    uf = np.divide(unresolved, total, out=np.zeros_like(total), where=total > 0)
    df = np.divide(disjoint, total, out=np.zeros_like(total), where=total > 0)
    evidence = tensor[:, :, EVIDENCE_COLUMNS]
    evidence = (evidence - evidence.min(axis=1, keepdims=True)).sum(axis=2)
    maximum = evidence.max(axis=1)
    support = np.divide(evidence, maximum[:, None], out=np.zeros_like(evidence), where=maximum[:, None] > 0)
    delta = candidate - baseline
    ordered = np.sort(baseline)
    z = [1.0, float(ordered[-1]), float(ordered[-1] - ordered[-2]) if len(ordered) > 1 else 1.0,
         _entropy(baseline), float(candidate.max()), _entropy(candidate),
         float(not np.any((baseline == baseline.max()) & (candidate == candidate.max()))),
         .5 * float(delta @ delta), .5 * float(np.abs(delta).sum()),
         _entropy(prior, positive_support_only=True),
         float(sum(w for w, h in zip(prior, family) if h["kind"] == "unresolved_remainder")),
         _bounded_support(contrast, prior, DIRECT_COLUMNS),
         _bounded_support(contrast, prior, RELATION_COLUMNS), float(prior @ uf), float(prior @ df),
         float(prior @ (support @ delta)), float(prior @ concentration)]
    z.extend(float(field["field"] == f) - 1.0 / len(core.FIELDS) for f in core.FIELDS)
    result = np.asarray(z, dtype=float)
    if result.shape != (len(FEATURES),) or not np.isfinite(result).all():
        raise ValueError("Invalid public utility features")
    return result


def compile_items(packet, base_model, *, evaluation_mode="held_out"):
    """Generate a proposal and public features without accepting any labels."""
    origin = "engineering_fixture" if base_model.get("purpose") == "engineering_fixture" else "actual_reader_predictions"
    if packet["lineage"]["classification"] != origin:
        raise ValueError("Base purpose and input origin differ")
    proposal = core.predict(base_model, packet, evaluation_mode=evaluation_mode)
    values = core.validate_prediction(packet["queries"], proposal["prediction"])
    data = core.compile_packet(packet, base_model["config"], training_marginals=base_model.get("training_marginals"))
    families = {r["target_id"]: r["hypotheses"] for r in packet["evidence"]["target_hypotheses"]}
    posteriors = {r["target_id"]: r["probabilities"] for r in proposal["diagnostics"]["scenario_posteriors"]}
    items = []
    for case in data["cases"]:
        tid = case["target_id"]
        prior = np.asarray([posteriors[tid][h] for h in case["hypothesis_ids"]], dtype=float) if tid in posteriors else case["hypothesis_prior"]
        concentration = _source_concentrations(packet, case, base_model["config"]["mode"])
        for field in case["fields"]:
            candidate = np.asarray([values[field["query_id"]][v] for v in field["values"]], dtype=float)
            baseline = field["baseline"]
            items.append({"query_id": field["query_id"], "target_id": tid, "field": field["field"],
                          "values": field["values"], "baseline": baseline, "candidate": candidate,
                          "features": _features(field, baseline, candidate, prior, families[tid], concentration),
                          "evidence_source_ids": case["evidence_source_ids"]})
    return items, data, proposal


def _labels(packet, labels):
    core.exact_keys(labels, ("query_packet_sha256", "labels"), label="separate utility labels")
    if labels["query_packet_sha256"] != core.canonical_hash(packet["queries"]):
        raise ValueError("Labels do not bind this query packet")
    queries = core.validate_queries(packet["queries"])
    rows, counts = {}, Counter()
    for row in labels["labels"]:
        core.exact_keys(row, ("query_id", "truth_status", "value"), label="utility label")
        qid = row["query_id"]
        if qid in rows or qid not in queries:
            raise ValueError("Duplicate or unknown utility label")
        if row["truth_status"] == "known":
            if row["value"] not in queries[qid]["values"]:
                raise ValueError("Labels cannot add a private category")
            counts[queries[qid]["field"]] += 1
        elif row["truth_status"] != "missing_label" or row["value"] is not None:
            raise ValueError("Missing truth must remain missing")
        rows[qid] = row
    if set(rows) != set(queries) or not counts:
        raise ValueError("Every query needs a retained label state; at least one must be known")
    return rows, counts


def quadratic_problem(features, displacement_sq, utility, label_weights, drift_weights, config):
    """Exact empirical Brier-difference quadratic plus declared drift/ridge."""
    x = np.asarray(features, dtype=float)
    a, t, w, v = (np.asarray(z, dtype=float) for z in (displacement_sq, utility, label_weights, drift_weights))
    if x.ndim != 2 or x.shape[1] != len(FEATURES) or any(z.shape != (len(x),) for z in (a, t, w, v)):
        raise ValueError("Malformed utility training arrays")
    if not all(np.isfinite(z).all() for z in (x, a, t, w, v)) or np.any(a < 0) or np.any(w < 0) or np.any(v < 0):
        raise ValueError("Nonfinite or negative quadratic weights")
    penalty = np.asarray([config["shared_ridge"]] * len(SHARED_FEATURES) + [config["field_ridge"]] * len(core.FIELDS))
    hessian = 2 * (x.T @ (((w + config["baseline_distance"] * v) * a)[:, None] * x) + np.diag(penalty))
    hessian = .5 * (hessian + hessian.T)
    linear = -2 * (x.T @ (w * t))
    return hessian, linear


def clipped_objective_difference(beta, features, displacement_sq, utility,
                                 label_weights, drift_weights, config):
    """Evaluate the actually deployed clipped gate on the same training rows."""
    x = np.asarray(features, dtype=float)
    a, t, w, v = (np.asarray(z, dtype=float) for z in
                  (displacement_sq, utility, label_weights, drift_weights))
    beta = np.asarray(beta, dtype=float)
    strength = np.clip(x @ beta, 0.0, 1.0)
    ridge = (config["shared_ridge"] * float(beta[:len(SHARED_FEATURES)] @ beta[:len(SHARED_FEATURES)])
             + config["field_ridge"] * float(beta[len(SHARED_FEATURES):] @ beta[len(SHARED_FEATURES):]))
    return float(((w + config["baseline_distance"] * v) * a) @ (strength * strength)
                 - 2 * (w * t) @ strength + ridge)


def identity_model(*, config=None, purpose="development"):
    if purpose not in {"development", "engineering_fixture"}:
        raise ValueError("Invalid utility gate purpose")
    return {"schema_version": SCHEMA, "kind": "identity", "features": list(FEATURES),
            "coefficients": [0.0] * len(FEATURES), "training_world_ids": [], "purpose": purpose,
            "config": checked_config(config), "fit_status": "unfitted_exact_identity",
            "actual_performance_claim": False, "held_world_nonregression_guarantee": False}


def fit_oof(records, declared_world_ids, *, config=None, purpose="development"):
    """Fit on proposals whose entire world was absent from the base training."""
    model = identity_model(config=config, purpose=purpose)
    config = model["config"]
    worlds = list(declared_world_ids)
    if len(worlds) < 2 or len(set(worlds)) != len(worlds) or len(records) != len(worlds):
        raise ValueError("At least two distinct complete OOF worlds are needed")
    seen, reference, bindings = set(), None, []
    xs, aa, tt, ww, vv = [], [], [], [], []
    for record in records:
        core.exact_keys(record, ("packet", "base_model", "labels"), label="utility OOF record")
        packet, base = record["packet"], record["base_model"]
        wid = packet["queries"]["world_id"]
        if wid in seen or wid not in worlds:
            raise ValueError("Duplicate or undeclared OOF world")
        seen.add(wid)
        if sorted(base.get("training_world_ids", [])) != sorted(set(worlds) - {wid}) or base.get("purpose") != purpose:
            raise ValueError("Proposal must train on exactly the other declared worlds with the same purpose")
        items, data, _ = compile_items(packet, base, evaluation_mode="engineering_fixture" if purpose == "engineering_fixture" else "held_out")
        binding = (data["ontology_sha256"], data["public_prior_sha256"], core.canonical_hash(base["config"]))
        if reference is None:
            reference = binding
        elif reference != binding:
            raise ValueError("OOF proposal configurations or public domains differ")
        labels, counts = _labels(packet, record["labels"])
        for item in items:
            label = labels[item["query_id"]]
            known = label["truth_status"] == "known"
            d = item["candidate"] - item["baseline"]
            truth_component = d[item["values"].index(label["value"])] if known else 0.0
            xs.append(item["features"]); aa.append(float(d @ d))
            tt.append(float(truth_component - d @ item["baseline"]) if known else 0.0)
            ww.append(1 / (len(worlds) * len(counts) * counts[item["field"]]) if known else 0.0)
            vv.append(1 / (len(worlds) * len(items)))
        bindings.append({"world_id": wid, "packet_sha256": data["packet_sha256"],
                         "label_sha256": core.canonical_hash(record["labels"]), "base_model_sha256": core.canonical_hash(base)})
    x = np.asarray(xs)
    hessian, linear = quadratic_problem(x, aa, tt, ww, vv, config)
    bound = config["coefficient_bound"]
    lower = np.asarray([-bound if f in config["gate_features"] else 0.0 for f in FEATURES])
    upper = -lower
    objective = lambda beta: .5 * float(beta @ hessian @ beta) + float(linear @ beta)
    gradient = lambda beta: hessian @ beta + linear
    attempt = {}
    candidate, usable = np.zeros(len(FEATURES)), False
    try:
        opt = minimize(objective, candidate, jac=gradient, method="SLSQP",
                       bounds=Bounds(lower, upper), constraints=[LinearConstraint(x, 0.0, 1.0)],
                       options={"maxiter": config["maxiter"], "ftol": 1e-12})
        proposed = np.asarray(opt.x, dtype=float)
        finite = proposed.shape == candidate.shape and np.isfinite(proposed).all()
        strength = x @ proposed if finite else np.zeros(len(x))
        feasible = bool(finite and np.all(strength >= -1e-8) and np.all(strength <= 1 + 1e-8)
                        and np.all(proposed >= lower - 1e-8) and np.all(proposed <= upper + 1e-8))
        value = objective(proposed) if finite else None
        deployed_value = clipped_objective_difference(proposed, x, aa, tt, ww, vv, config) if finite else None
        # The numerical feasibility tolerance must not make an accepted fitted
        # objective differ in sign from the deployed clipped predictor.
        usable = bool(opt.success and feasible and value is not None and math.isfinite(value) and value < -1e-12
                      and deployed_value is not None and math.isfinite(deployed_value) and deployed_value < -1e-12)
        if usable:
            candidate = proposed
        attempt = {"success": bool(opt.success), "message": str(opt.message), "iterations": int(getattr(opt, "nit", 0)),
                   "objective_difference": value, "deployed_clipped_objective_difference": deployed_value,
                   "feasible_within_recorded_tolerance": feasible,
                   "constraint_tolerance": 1e-8, "candidate_coefficients": proposed.tolist() if finite else None,
                   "training_linear_strength_range": [float(strength.min()), float(strength.max())] if finite else None}
    except (ValueError, FloatingPointError, RuntimeError, OverflowError) as exc:
        attempt = {"success": False, "message": type(exc).__name__ + ": " + str(exc)}
    model.update(kind="fitted" if usable else "identity", coefficients=candidate.tolist(),
                 fit_status="fitted_on_whole_world_oof_development" if usable else "oof_quadratic_guard_identity_fallback",
                 training_world_ids=sorted(worlds), ontology_sha256=reference[0], public_prior_sha256=reference[1],
                 base_config_sha256=reference[2], optimizer_attempt=attempt, exact_identity_objective_difference=0.0,
                 fitted_objective_difference=objective(candidate), training_records=bindings,
                 fitted_deployed_clipped_objective_difference=clipped_objective_difference(candidate, x, aa, tt, ww, vv, config),
                 implementation_raw_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                 evaluation_note="A separate outer held world is absent from both proposal and gate training; OOF gate fit is not held-out gate evaluation.",
                 optimization_note="Convex quadratic objective with linear training constraints; numerical solve, no global optimality certificate asserted.",
                 final_field_mixtures_are_shared_scenario_joint_posterior=False)
    return model


def predict(model, base_model, packet, *, evaluation_mode="held_out"):
    if model.get("schema_version") != SCHEMA or model.get("features") != list(FEATURES) or model.get("kind") not in {"identity", "fitted"}:
        raise ValueError("Unknown utility gate model")
    config = checked_config(model["config"])
    if model.get("purpose") != base_model.get("purpose"):
        raise ValueError("Gate and proposal purposes differ")
    items, data, proposal = compile_items(packet, base_model, evaluation_mode=evaluation_mode)
    worlds = set(model.get("training_world_ids", []))
    if evaluation_mode == "held_out" and data["world_id"] in worlds:
        raise ValueError("This world trained the gate")
    if worlds and sorted(base_model.get("training_world_ids", [])) != sorted(worlds):
        raise ValueError("Prediction proposal must be refitted on exactly the gate training worlds")
    for name, actual in (("ontology_sha256", data["ontology_sha256"]),
                         ("public_prior_sha256", data["public_prior_sha256"]),
                         ("base_config_sha256", core.canonical_hash(base_model["config"]))):
        if name in model and model[name] != actual:
            raise ValueError("Prediction differs from frozen utility binding: " + name)
    beta = np.asarray(model["coefficients"], dtype=float)
    if beta.shape != (len(FEATURES),) or not np.isfinite(beta).all() or np.any(np.abs(beta) > config["coefficient_bound"] + 1e-8):
        raise ValueError("Invalid utility coefficients")
    if any(beta[i] != 0 for i, f in enumerate(FEATURES) if f not in config["gate_features"]):
        raise ValueError("A masked feature cannot carry a coefficient")
    baseline = packet["baseline_prediction"]
    prediction = copy.deepcopy(baseline)
    original = {r["query_id"]: r for r in baseline["probabilities"]}
    rows = {r["query_id"]: r for r in prediction["probabilities"]}
    edits, strengths = [], []
    for item in items:
        qid = item["query_id"]
        raw = float(item["features"] @ beta) if model["kind"] == "fitted" else 0.0
        alpha = float(np.clip(raw, 0.0, 1.0))
        unchanged = alpha == 0 or np.array_equal(item["candidate"], item["baseline"])
        strengths.append({"query_id": qid, "linear_strength": raw, "clipped_strength": alpha,
                          "exact_original_row_retained": unchanged})
        if unchanged:
            continue
        p = (1 - alpha) * item["baseline"] + alpha * item["candidate"]
        row = {"query_id": qid, "p": dict(zip(item["values"], p.tolist())),
               "evidence_ids": item["evidence_source_ids"],
               "reason": "OOF-trained field utility mixture of strong GPT and a structured proposal; not a definite grounded assertion."}
        rows[qid].clear(); rows[qid].update(row)
        edits.append({"query_id": qid, "field": item["field"], "target_id": item["target_id"],
                      "action": "replace_probability_distribution", "alpha": alpha,
                      "baseline_row_sha256": core.canonical_hash(original[qid]), "new_row_sha256": core.canonical_hash(row),
                      "source_ids": item["evidence_source_ids"], "definite_assertion": False})
    core.validate_prediction(packet["queries"], prediction)
    return {"prediction": prediction,
            "ledger": {"schema_version": "r1-field-utility-ledger-1", "identity_branch": not edits,
                       "baseline_prediction_sha256": core.canonical_hash(baseline), "prediction_sha256": core.canonical_hash(prediction),
                       "packet_sha256": data["packet_sha256"], "gate_model_sha256": core.canonical_hash(model),
                       "base_model_sha256": core.canonical_hash(base_model), "proposal_prediction_sha256": core.canonical_hash(proposal["prediction"]),
                       "edits": edits, "new_fields": []},
            "diagnostics": {"strengths": strengths, "prediction_clips_to_unit_interval": True,
                            "independent_grounding_guarantee": False, "nonregression_guarantee": False,
                            "final_field_mixtures_are_shared_scenario_joint_posterior": False,
                            "actual_performance_claim": False}}
