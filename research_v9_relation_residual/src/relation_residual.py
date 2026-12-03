"""Fit a public-feature correction to an actual GPT acquaintance score.

The GPT log-odds are an offset, not discarded by a replacement classifier. The
zero correction is the exact baseline. Empirical objective improvement does not
guarantee held-out ranking, precision, recall, or F1 improvement.
"""
from __future__ import annotations
from collections import Counter
import math
import numpy as np
from scipy.optimize import minimize

ALLOWED_FEATURES = {
    "host_threads", "addressed_reply_threads", "reverse_reply_threads", "reciprocity",
    "persistence_months", "host_excess", "reply_excess", "visible_target_references",
    "visible_copresence_cues", "visible_role_cues", "independent_visible_threads",
    "host_reciprocity", "reply_reciprocity", "time_persistence",
}


def checked_score(value):
    p = float(value)
    if not math.isfinite(p) or not 0 <= p <= 1:
        raise ValueError("An actual finite GPT score in [0,1] is required")
    return p


def logit(value):
    p = min(1 - 1e-8, max(1e-8, checked_score(value)))
    return math.log(p / (1 - p))


def vector(features, names):
    if set(features) - ALLOWED_FEATURES or not set(names) <= set(features):
        raise ValueError("Only declared available public relation features are permitted")
    x = np.asarray([features[name] for name in names], dtype=float)
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite public features")
    return x


def fit_relation_residual(rows, declared_world_ids, feature_names, *, ridge=1., purpose="development"):
    if purpose not in {"development", "historical_diagnostic"} or not rows:
        raise ValueError("Need actual declared development or historical diagnostic rows")
    names = list(feature_names)
    if len(names) != len(set(names)) or not set(names) <= ALLOWED_FEATURES:
        raise ValueError("Invalid public feature selection")
    if not math.isfinite(ridge) or ridge <= 0:
        raise ValueError("Positive regularization is required")
    declared = set(declared_world_ids)
    keys = set()
    for row in rows:
        if set(row) != {"world_id", "source_id", "target_id", "features", "gpt_score", "personal_tie_label"}:
            raise ValueError("Unexpected training fields")
        if row["world_id"] not in declared or row["personal_tie_label"] not in (0, 1):
            raise ValueError("Undeclared world or invalid label")
        key = row["world_id"], row["source_id"], row["target_id"]
        if key in keys:
            raise ValueError("Duplicate pair")
        keys.add(key)
    counts = Counter(r["world_id"] for r in rows)
    weights = np.asarray([1 / counts[r["world_id"]] for r in rows]); weights /= weights.sum()
    x = np.asarray([vector(r["features"], names) for r in rows]).reshape(len(rows), len(names))
    means = (x * weights[:, None]).sum(0)
    scales = np.sqrt(((x - means) ** 2 * weights[:, None]).sum(0))
    scales = np.where(scales > 1e-9, scales, 1)
    design = np.column_stack([np.ones(len(rows)), (x - means) / scales])
    offset = np.asarray([logit(r["gpt_score"]) for r in rows])
    labels = np.asarray([r["personal_tie_label"] for r in rows])

    def objective(beta):
        z = offset + design @ beta
        loss = np.sum(weights * (np.logaddexp(0, z) - labels * z))
        penalty = ridge * (beta @ beta) / (2 * len(rows))
        probability = 1 / (1 + np.exp(-np.clip(z, -700, 700)))
        gradient = design.T @ ((probability - labels) * weights) + ridge * beta / len(rows)
        return float(loss + penalty), gradient

    zero = np.zeros(design.shape[1]); base_objective = objective(zero)[0]
    opt = minimize(objective, zero, method="L-BFGS-B", jac=True,
                   options={"maxiter": 1000, "gtol": 1e-9, "ftol": 1e-12})
    usable = bool(opt.success and np.isfinite(opt.x).all() and objective(opt.x)[0] <= base_objective + 1e-10)
    beta = opt.x if usable else zero
    return {"schema_version": "v9-gpt-residual-logit-v1", "purpose": purpose,
            "feature_names": names, "means": means.tolist(), "scales": scales.tolist(),
            "coefficients": beta.tolist(), "ridge": ridge,
            "training_world_ids": sorted(counts), "declared_world_ids": sorted(declared),
            "training_rows": len(rows), "zero_correction_feasible": True,
            "baseline_penalized_objective": base_objective, "fitted_penalized_objective": objective(beta)[0],
            "optimizer_success": bool(opt.success), "optimizer_message": str(opt.message),
            "fallback_to_zero": not usable, "calibrated_probability_verified": False,
            "true_nonregression_guaranteed": False,
            "scope": "Actual GPT-score offset plus fitted public correction; no future profile gain, private role or true exposure feature"}


def predict_relation_residual(model, gpt_score, features, *, strength=1.):
    p = checked_score(gpt_score)
    if not math.isfinite(strength) or not 0 <= strength <= 1:
        raise ValueError("Correction strength must lie in [0,1]")
    if model.get("schema_version") != "v9-gpt-residual-logit-v1":
        raise ValueError("Wrong residual model")
    x = vector(features, model["feature_names"])
    mean, scale, beta = (np.asarray(model[key], dtype=float) for key in ("means", "scales", "coefficients"))
    if len(mean) != len(x) or len(scale) != len(x) or len(beta) != len(x) + 1 or np.any(scale <= 0):
        raise ValueError("Malformed model dimensions/scales")
    correction = strength * float(beta[0] + beta[1:] @ ((x - mean) / scale))
    if not math.isfinite(correction):
        raise ValueError("Nonfinite residual correction")
    # Preserve endpoints too: the identity member returns the actual original score,
    # rather than a numerically clipped approximation to 0 or 1.
    if correction == 0:
        return p
    z = logit(p) + correction
    return float(1 / (1 + math.exp(-max(-700, min(700, z)))))
