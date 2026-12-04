"""Experimental public-feature calibration of the supplied scenario mixture.

NOT FITTED ON ACTUAL READERS; NOT CONFIRMED; NO PERFORMANCE CLAIM.

This is an isolated alternative to the published partition-weighted joint
energy model, not a bug fix to it. Each scenario's field expert is normalized
first; a six-parameter gate calibrates the reader's scenario masses. A scalar
convex mixture anchors the result to the exact strong-GPT distribution.

Fit inputs must be whole-world out-of-fold predictions of the *published*
residual. All truth enters separate label ledgers. This module does not change
the public generator, core residual, study registration or reader prompts.
"""
from __future__ import annotations

import copy
from collections import Counter, defaultdict
import hashlib
import math
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

import typed_temporal_residual_v92 as core


SCHEMA = "r1-public-scenario-calibration-extension-1"
FEATURES = (
    "clipped_log_reader_mass",
    "unresolved_remainder",
    "evidence_field_coverage",
    "baseline_evidence_agreement",
    "unresolved_time_fraction",
    "source_component_concentration",
)
EVIDENCE_COLUMNS = tuple(i for i, name in enumerate(core.FEATURES)
                         if name.startswith(("direct:", "relation:", "untyped:")))
UNRESOLVED_COLUMNS = tuple(i for i in EVIDENCE_COLUMNS
                           if core.FEATURES[i].endswith(":unresolved"))


def default_config():
    return {"ridge": .1, "baseline_distance": .05, "gate_bound": 2.0,
            "maxiter": 300, "alpha_initializations": [.25, .75, 1.0],
            "gate_features": list(FEATURES)}


def _config(config):
    result = copy.deepcopy(config or default_config())
    core.exact_keys(result, default_config(), label="extension configuration")
    for key in ("ridge", "baseline_distance", "gate_bound"):
        if isinstance(result[key], bool) or not isinstance(result[key], (int, float)) or not math.isfinite(result[key]) or result[key] < 0:
            raise ValueError("Invalid extension penalty or bound")
    if result["gate_bound"] <= 0:
        raise ValueError("Positive gate bound required")
    if isinstance(result["maxiter"], bool) or not isinstance(result["maxiter"], int) or result["maxiter"] < 1:
        raise ValueError("Positive iteration limit required")
    if not isinstance(result["alpha_initializations"], list) or not result["alpha_initializations"]:
        raise ValueError("Declare nonzero optimizer starts")
    for value in result["alpha_initializations"]:
        if core.finite_probability(value, "alpha start") == 0:
            raise ValueError("Zero is an exact comparator, not an informative optimizer start")
    names = result["gate_features"]
    if not isinstance(names, list) or any(name not in FEATURES for name in names) or len(set(names)) != len(names):
        raise ValueError("Gate ablation must name unique declared public features")
    return result


def _source_concentrations(packet, case, mode):
    """Public source-overlap proxy; not a statistical independence estimate.

    Routes are counted once per (component, field, channel), not per repeated
    observation. Components have the same target-local/positive-mass scope as
    the published compiler. IDs link records but their names are not features.
    """
    family = next(row["hypotheses"] for row in packet["evidence"]["target_hypotheses"]
                  if row["target_id"] == case["target_id"])
    observations = {row["observation_id"]: row for row in packet["evidence"]["observations"]}
    parent = {}
    routes = []
    snapshot = core.timestamp(packet["queries"]["snapshot_at"])

    def find(sid):
        parent.setdefault(sid, sid)
        while parent[sid] != sid:
            parent[sid] = parent[parent[sid]]
            sid = parent[sid]
        return sid

    if mode != "calibration_only":
        for hi, hypothesis in enumerate(family):
            if hypothesis["probability"] == 0:
                continue
            for oid, subject in hypothesis["bindings"].items():
                if subject is None:
                    continue
                observation = observations[oid]
                source_ids = {row["source_id"] for row in observation["evidence"]}
                candidates = []
                if subject == case["target_id"]:
                    name = "direct:" + observation["field"] + ":" + core._direct_channel(observation, snapshot, mode)
                    candidates.append((name, source_ids))
                if mode not in {"calibration_only", "no_relations"}:
                    for edge in hypothesis["relations"]:
                        if edge["source_actor_id"] != subject:
                            continue
                        name = core._relation_feature(observation, edge, snapshot, mode)
                        if name is not None:
                            candidates.append((name, source_ids | {r["source_id"] for r in edge["evidence"]}))
                for name, ids in candidates:
                    ordered = sorted(ids)
                    for sid in ordered:
                        find(sid)
                    for sid in ordered[1:]:
                        parent[find(sid)] = find(ordered[0])
                    routes.append((hi, observation["field"], name, ordered[0]))
    groups = [defaultdict(set) for _ in family]
    for hi, field, name, sid in routes:
        groups[hi][find(sid)].add((field, name))
    values = []
    for row in groups:
        counts = [len(channels) for channels in row.values()]
        total = sum(counts)
        values.append(sum((count / total) ** 2 for count in counts) if total else 0.0)
    return np.asarray(values)


def _scenario_features(packet, case, mode):
    prior = case["hypothesis_prior"]
    family = next(row["hypotheses"] for row in packet["evidence"]["target_hypotheses"]
                  if row["target_id"] == case["target_id"])
    z = np.zeros((len(prior), len(FEATURES)))
    positive = prior > 0
    z[positive, 0] = np.maximum(np.log(prior[positive]), -12.0) / 12.0
    z[:, 1] = [float(h["kind"] == "unresolved_remainder") for h in family]
    denominator = np.zeros(len(prior)); unresolved = np.zeros(len(prior))
    for field in case["fields"]:
        features = field["features"]
        evidence = features[:, :, EVIDENCE_COLUMNS]
        # Constants across all candidate values are not discriminating support.
        contrast = evidence - evidence.min(axis=1, keepdims=True)
        support = contrast.sum(axis=2)
        maximum = support.max(axis=1)
        covered = maximum > 0
        normalized = np.divide(support, maximum[:, None], out=np.zeros_like(support), where=covered[:, None])
        z[:, 2] += covered / len(case["fields"])
        # Agreement with GPT is only a learnable diagnostic, never a fact check.
        z[:, 3] += ((normalized @ field["baseline"]) - normalized.mean(axis=1)) / len(case["fields"])
        denominator += np.ptp(evidence, axis=1).sum(axis=1)
        unresolved += np.ptp(features[:, :, UNRESOLVED_COLUMNS], axis=1).sum(axis=1)
    z[:, 4] = np.divide(unresolved, denominator, out=np.zeros_like(unresolved), where=denominator > 0)
    z[:, 5] = _source_concentrations(packet, case, mode)
    z[~positive, :] = 0.0
    return z


def compile_cases(packet, base_model, *, evaluation_mode="held_out"):
    """Compile only the verified public packet and a previously fitted model."""
    # This invokes all public packet, ontology, origin and held-world guards;
    # strength=0 does not change the original baseline or rerun a reader.
    core.predict(base_model, packet, strength=0, evaluation_mode=evaluation_mode)
    compiled = core.compile_packet(packet, base_model["config"], training_marginals=base_model.get("training_marginals"))
    theta = np.asarray(base_model["coefficients"], dtype=float)
    for case in compiled["cases"]:
        case["scenario_features"] = _scenario_features(packet, case, base_model["config"]["mode"])
        conditionals = []
        zero = base_model["kind"] == "identity" or not np.any(theta)
        for field in case["fields"]:
            if zero:
                conditional = np.repeat(field["baseline"][None, :], len(case["hypothesis_prior"]), axis=0)
            else:
                logits = np.log(field["smooth"])[None, :] + field["features"] @ theta
                conditional = np.exp(logits - logsumexp(logits, axis=1)[:, None])
            conditionals.append(conditional)
        case["conditionals"] = conditionals
        case["base_identity"] = bool(zero)
    return compiled


def infer_case(case, gate_coefficients, alpha):
    """Exact supplied-family mixture; no product of field partitions."""
    eta = np.asarray(gate_coefficients, dtype=float)
    if eta.shape != (len(FEATURES),) or not np.isfinite(eta).all():
        raise ValueError("Invalid scenario calibration coefficients")
    core.finite_probability(alpha, "baseline mixture strength")
    prior = np.asarray(case["hypothesis_prior"], dtype=float)
    logw = np.full_like(prior, -np.inf)
    np.log(prior, out=logw, where=prior > 0)
    logw += case["scenario_features"] @ eta
    weights = np.exp(logw - logsumexp(logw))
    mixture = [weights @ conditional for conditional in case["conditionals"]]
    probabilities = [(1 - alpha) * field["baseline"] + alpha * value
                     for field, value in zip(case["fields"], mixture)]
    return probabilities, {"scenario_weights": weights, "mixture": mixture, "alpha": alpha}


def objective(parameters, examples, config):
    """Exact gradient of equal-world Brier + baseline drift + gate ridge.

    ``examples`` is an internal list made by fit_oof. Each entry has a compiled
    public case, separate one-hot label vectors, weights, and a drift weight.
    """
    eta, alpha = parameters[:-1], float(parameters[-1])
    loss = .5 * config["ridge"] * float(eta @ eta)
    gradient = np.zeros(len(FEATURES) + 1)
    gradient[:-1] = config["ridge"] * eta
    for case, targets, label_weights, drift_weight in examples:
        probabilities, cache = infer_case(case, eta, alpha)
        scenario_upstream = np.zeros(len(case["hypothesis_prior"]))
        for field, conditional, p, r, truth, weight in zip(case["fields"], case["conditionals"], probabilities, cache["mixture"], targets, label_weights):
            delta, drift = p - truth, p - field["baseline"]
            loss += weight * float(delta @ delta) + config["baseline_distance"] * drift_weight * float(drift @ drift)
            upstream = 2 * weight * delta + 2 * config["baseline_distance"] * drift_weight * drift
            scenario_upstream += conditional @ upstream
            gradient[-1] += float(upstream @ (r - field["baseline"]))
        weights = cache["scenario_weights"]
        centered = case["scenario_features"] - (weights @ case["scenario_features"])[None, :]
        gradient[:-1] += alpha * ((weights * scenario_upstream) @ centered)
    return float(loss), gradient


def identity_model(*, purpose="development", config=None):
    if purpose not in {"development", "engineering_fixture"}:
        raise ValueError("Invalid extension purpose")
    return {"schema_version": SCHEMA, "kind": "identity", "features": list(FEATURES),
            "gate_coefficients": [0.0] * len(FEATURES), "alpha": 0.0,
            "training_world_ids": [], "purpose": purpose, "config": _config(config),
            "fit_status": "unfitted_exact_identity", "actual_performance_claim": False,
            "held_world_nonregression_guarantee": False}


def fit_oof(records, declared_world_ids, *, config=None, purpose="development"):
    """Fit a seven-parameter gate/mixture from whole-world OOF base models.

    A record contains exactly packet, base_model, and labels. Its base model
    must have used exactly the other declared development worlds. This does
    not treat reusing these OOF labels to fit the gate as an unbiased evaluation
    of the *gate*: a nested outer-world evaluation is still required.
    """
    config = _config(config)
    model = identity_model(purpose=purpose, config=config)
    worlds = list(declared_world_ids)
    if len(worlds) < 2 or len(worlds) != len(set(worlds)) or len(records) != len(worlds):
        raise ValueError("Need at least two distinct declared development worlds")
    expected_origin = "engineering_fixture" if purpose == "engineering_fixture" else "actual_reader_predictions"
    compiled_records = []; seen = set(); reference = None
    for record in records:
        core.exact_keys(record, ("packet", "base_model", "labels"), label="OOF training record")
        packet, base = record["packet"], record["base_model"]
        wid = packet["queries"]["world_id"]
        if wid in seen or wid not in worlds:
            raise ValueError("Duplicate or undeclared OOF world")
        seen.add(wid)
        if set(base.get("training_world_ids", [])) != set(worlds) - {wid}:
            raise ValueError("OOF base must train on exactly the other declared worlds")
        if base.get("purpose") != purpose or packet["lineage"]["classification"] != expected_origin:
            raise ValueError("Actual and fixture origins cannot be mixed or relabeled")
        data = compile_cases(packet, base, evaluation_mode="engineering_fixture" if purpose == "engineering_fixture" else "held_out")
        binding = (data["ontology_sha256"], data["public_prior_sha256"], core.canonical_hash(base["config"]))
        if reference is None:
            reference = binding
        elif binding != reference:
            raise ValueError("OOF models must share ontology, fixed prior and core configuration")
        label = record["labels"]
        core.exact_keys(label, ("query_packet_sha256", "labels"), label="separate OOF labels")
        if label["query_packet_sha256"] != core.canonical_hash(packet["queries"]):
            raise ValueError("Label ledger does not bind this query packet")
        qmap = {q["query_id"]: q for q in packet["queries"]["queries"]}
        byid = {}; counts = Counter()
        for row in label["labels"]:
            core.exact_keys(row, ("query_id", "truth_status", "value"), label="separate OOF label row")
            qid = row["query_id"]
            if qid not in qmap or qid in byid:
                raise ValueError("Unknown or duplicate OOF label")
            if row["truth_status"] == "known":
                if row["value"] not in qmap[qid]["values"]:
                    raise ValueError("Truth cannot introduce a private category")
                counts[qmap[qid]["field"]] += 1
            elif row["truth_status"] != "missing_label" or row["value"] is not None:
                raise ValueError("Missing truth must remain missing")
            byid[qid] = row
        if set(byid) != set(qmap) or not counts:
            raise ValueError("All OOF cells must be retained; each world needs a known label")
        compiled_records.append((record, data, byid, counts))
    examples = []
    for record, data, byid, counts in compiled_records:
        for case in data["cases"]:
            targets, weights = [], []
            for field in case["fields"]:
                row = byid[field["query_id"]]; target = np.zeros(len(field["values"]))
                known = row["truth_status"] == "known"
                if known:
                    target[field["values"].index(row["value"])] = 1.0
                targets.append(target)
                weights.append(1 / (len(worlds) * len(counts) * counts[field["field"]]) if known else 0.0)
            examples.append((case, targets, weights, 1 / (len(worlds) * len(data["cases"]) * len(core.FIELDS))))
    identity_loss = objective(np.zeros(len(FEATURES) + 1), examples, config)[0]
    attempts = []; best = None
    bounds = [(-config["gate_bound"], config["gate_bound"]) if name in config["gate_features"] else (0.0, 0.0)
              for name in FEATURES] + [(0.0, 1.0)]
    for alpha0 in config["alpha_initializations"]:
        start = np.zeros(len(FEATURES) + 1); start[-1] = alpha0
        try:
            opt = minimize(objective, start, args=(examples, config), method="L-BFGS-B", jac=True,
                           bounds=bounds, options={"maxiter": config["maxiter"], "ftol": 1e-12, "gtol": 1e-8})
            candidate = np.asarray(opt.x, dtype=float)
            finite = candidate.shape == start.shape and np.isfinite(candidate).all()
            value = objective(candidate, examples, config)[0] if finite else None
            valid = bool(opt.success and value is not None and math.isfinite(value))
            attempts.append({"alpha_start": alpha0, "success": bool(opt.success), "message": str(opt.message),
                             "iterations": int(opt.nit), "objective": value,
                             "candidate": candidate.tolist() if finite else None})
            if valid and (best is None or value < best[0]):
                best = (value, candidate)
        except (ValueError, FloatingPointError, RuntimeError, OverflowError) as exc:
            attempts.append({"alpha_start": alpha0, "success": False, "message": type(exc).__name__ + ": " + str(exc)})
    usable = best is not None and best[0] < identity_loss - 1e-12 and best[1][-1] > 0
    model.update(kind="fitted" if usable else "identity",
                 gate_coefficients=best[1][:-1].tolist() if usable else [0.0] * len(FEATURES),
                 alpha=float(best[1][-1]) if usable else 0.0,
                 fit_status="fitted_on_whole_world_oof_development" if usable else "oof_training_guard_identity_fallback",
                 training_world_ids=sorted(worlds), ontology_sha256=reference[0], public_prior_sha256=reference[1],
                 base_config_sha256=reference[2], optimizer_attempts=attempts,
                 exact_identity_objective=identity_loss, fitted_objective=best[0] if best is not None else None,
                 training_records=[{"world_id": d["world_id"], "packet_sha256": d["packet_sha256"],
                                    "label_sha256": core.canonical_hash(r["labels"]), "base_model_sha256": core.canonical_hash(r["base_model"])}
                                   for r, d, _, _ in compiled_records],
                 implementation_raw_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                 evaluation_note="Gate fitting uses OOF labels; gate training loss is not held-out gate performance. Use another whole-world outer split.",
                 actual_performance_claim=False)
    return model


def predict(model, base_model, packet, *, evaluation_mode="held_out"):
    """Apply a frozen extension to an identically configured refitted base."""
    if model.get("schema_version") != SCHEMA or model.get("features") != list(FEATURES) or model.get("kind") not in {"identity", "fitted"}:
        raise ValueError("Unrecognized scenario extension")
    config = _config(model["config"])
    if model.get("purpose") != base_model.get("purpose"):
        raise ValueError("Extension and base origin purposes differ")
    data = compile_cases(packet, base_model, evaluation_mode=evaluation_mode)
    training_worlds = set(model.get("training_world_ids", []))
    if evaluation_mode == "held_out" and data["world_id"] in training_worlds:
        raise ValueError("Held-out world was used to fit this gate")
    if training_worlds and set(base_model.get("training_world_ids", [])) != training_worlds:
        raise ValueError("Prediction base must be refitted on exactly the gate's declared development worlds")
    for key, actual in (("ontology_sha256", data["ontology_sha256"]),
                        ("public_prior_sha256", data["public_prior_sha256"]),
                        ("base_config_sha256", core.canonical_hash(base_model["config"]))):
        if key in model and model[key] != actual:
            raise ValueError("Prediction differs from the frozen extension " + key)
    eta = np.asarray(model["gate_coefficients"], dtype=float)
    if eta.shape != (len(FEATURES),) or not np.isfinite(eta).all():
        raise ValueError("Invalid gate coefficients")
    if any(eta[i] != 0 for i, name in enumerate(FEATURES) if name not in config["gate_features"]):
        raise ValueError("Ablated gate feature cannot have a fitted coefficient")
    alpha = core.finite_probability(model["alpha"], "mixture alpha")
    identity = model["kind"] == "identity" or alpha == 0 or all(c["base_identity"] for c in data["cases"])
    baseline = packet["baseline_prediction"]; prediction = copy.deepcopy(baseline)
    output_rows = {row["query_id"]: row for row in prediction["probabilities"]}
    original_rows = {row["query_id"]: row for row in baseline["probabilities"]}
    edits, posteriors = [], []
    if not identity:
        for case in data["cases"]:
            probabilities, cache = infer_case(case, eta, alpha)
            posteriors.append({"target_id": case["target_id"],
                               "probabilities": dict(zip(case["hypothesis_ids"], cache["scenario_weights"].tolist()))})
            for field, p in zip(case["fields"], probabilities):
                qid = field["query_id"]
                row = {"query_id": qid, "p": dict(zip(field["values"], p.tolist())),
                       "evidence_ids": case["evidence_source_ids"],
                       "reason": "Experimental calibrated scenario mixture; not a definite source-grounded assertion."}
                output_rows[qid].clear(); output_rows[qid].update(row)
                edits.append({"query_id": qid, "field": field["field"], "target_id": case["target_id"],
                              "action": "replace_probability_distribution", "baseline_row_sha256": core.canonical_hash(original_rows[qid]),
                              "new_row_sha256": core.canonical_hash(row), "source_ids": case["evidence_source_ids"], "definite_assertion": False})
    core.validate_prediction(packet["queries"], prediction)
    return {"prediction": prediction,
            "ledger": {"schema_version": "r1-calibrated-scenario-ledger-1", "identity_branch": bool(identity),
                       "baseline_prediction_sha256": core.canonical_hash(baseline), "prediction_sha256": core.canonical_hash(prediction),
                       "packet_sha256": data["packet_sha256"], "extension_model_sha256": core.canonical_hash(model),
                       "base_model_sha256": core.canonical_hash(base_model), "alpha": 0.0 if identity else alpha,
                       "nonzero_smoothing_epsilon": 0.0 if identity else base_model["config"]["smoothing_epsilon"],
                       "edits": edits, "new_fields": []},
            "diagnostics": {"scenario_weights": posteriors, "explicit_gate_not_partition_weighted": True,
                            "statistical_independence_certified": False, "scenario_truth_calibration_certified": False,
                            "nonregression_guarantee": False, "actual_performance_claim": False}}
