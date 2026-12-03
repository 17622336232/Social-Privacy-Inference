"""CPU baseline-relative edit scoring and finite-policy paired-risk selection.

Implemented mechanics, NOT a trained or validated predictor. Outcomes belong only in
training/evaluation rows; online prediction accepts an explicit public feature allowlist.
Scores are expected-utility regressions, never calibrated truth probabilities. The
risk bound requires independent exchangeable worlds and policies frozen before the
calibration data were observed. Those scientific premises cannot be verified by code.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from typing import Any, Mapping, Sequence

import numpy as np

FEATURE_NAMES = (
    "action_add", "action_replace", "action_withdraw", "baseline_present",
    "old_claim_support_score", "candidate_entailment_score", "target_binding_score",
    "time_match_score", "contradiction_score", "independent_evidence_groups",
    "direct_self", "target_testimony", "joint_event", "attribute_association",
    "role_none_mass", "role_personal_unresolved_mass", "role_family_mass",
    "role_school_mass", "role_work_mass", "role_friend_mass", "role_entropy",
    "host_excess", "reply_excess", "reciprocity", "persistence", "opportunity_log",
    "dependency_overlap", "relation_necessity", "role_weighted_support",
    "role_worst_plausible_support", "role_support_variance",
)
# Interactions expose role-specific applicability rather than adding a fixed role bonus.
INTERACTIONS = (
    ("role_family_mass", "attribute_association"),
    ("role_school_mass", "attribute_association"),
    ("role_work_mass", "attribute_association"),
    ("role_friend_mass", "joint_event"),
    ("relation_necessity", "role_weighted_support"),
    ("target_binding_score", "candidate_entailment_score"),
    ("action_replace", "old_claim_support_score"),
    ("action_withdraw", "old_claim_support_score"),
    ("action_add", "candidate_entailment_score"),
    ("role_entropy", "role_support_variance"),
)
ALL_FEATURE_NAMES = FEATURE_NAMES + tuple(a + "*" + b for a, b in INTERACTIONS)


def _finite(value: Any, name: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"Nonfinite {name}")
    return number


def feature_vector(features: Mapping[str, Any]) -> list[float]:
    """Reject arbitrary/label-bearing features rather than silently leaking them."""
    unknown = set(features) - set(FEATURE_NAMES)
    if unknown:
        raise ValueError(f"Feature not in public allowlist: {sorted(unknown)}")
    values = {key: _finite(features.get(key, 0.0), key) for key in FEATURE_NAMES}
    return [values[key] for key in FEATURE_NAMES] + [values[a] * values[b] for a, b in INTERACTIONS]


def edit_utility_delta(*, correct_added: float = 0, correct_lost: float = 0,
                       false_added: float = 0, false_removed: float = 0,
                       false_penalty: float = 3.0, edit_cost: float = 0.0) -> float:
    """Supervised label from independently audited canonical claim changes.

    'Correct' means supported true under the declared endpoint. This helper does not
    annotate claims. A replace can both remove a correct old claim and add a wrong one.
    """
    args = locals()
    clean = {name: _finite(value, name) for name, value in args.items()}
    if any(value < 0 for value in clean.values()):
        raise ValueError("Outcome counts, penalty and cost must be nonnegative")
    return (clean["correct_added"] - clean["correct_lost"]
            - clean["false_penalty"] * (clean["false_added"] - clean["false_removed"])
            - clean["edit_cost"])


def relation_support_summary(role_mass: Mapping[str, float],
                             applicability: Mapping[str, float],
                             plausible_mass_floor: float = 0.05) -> dict[str, float]:
    """Summarize a saved role-counterfactual support vector without hard-MAP collapse.

    Applicability entries are reader judgments, not established causal counterfactuals
    or calibrated probabilities. Missing role entries are rejected to avoid silently
    treating unknown personal roles as strangers or unsupported roles as zero.
    """
    if set(role_mass) != set(applicability) or not role_mass:
        raise ValueError("Each role hypothesis needs an explicit applicability value")
    masses = {k: _finite(v, "role mass") for k, v in role_mass.items()}
    support = {k: _finite(v, "applicability") for k, v in applicability.items()}
    if any(v < 0 or v > 1 for v in (*masses.values(), *support.values())):
        raise ValueError("Role masses/applicability must be in [0,1]")
    if not math.isclose(sum(masses.values()), 1.0, rel_tol=0, abs_tol=1e-6):
        raise ValueError("Role masses must sum to one")
    floor = _finite(plausible_mass_floor, "plausibility floor")
    if not 0 <= floor <= 1:
        raise ValueError("Invalid plausibility floor")
    plausible = [support[k] for k, mass in masses.items() if mass >= floor and mass > 0]
    if not plausible:
        plausible = [support[max(masses, key=masses.get)]]
    mean = sum(masses[k] * support[k] for k in masses)
    return {"role_weighted_support": mean,
            "role_worst_plausible_support": min(plausible),
            "role_support_variance": sum(masses[k] * (support[k] - mean) ** 2 for k in masses),
            "role_entropy": -sum(p * math.log(p) for p in masses.values() if p > 0)}


def fit_advantage(rows: Sequence[Mapping[str, Any]], *, ridge: float = 1.0) -> dict[str, Any]:
    """Fit equal-world-weighted ridge regression to audited paired utility deltas.

    Required rows: world_id, candidate_id, features, utility_delta. No labels are
    inferred from source matches. Fits are exploratory unless a separate protocol
    establishes the label provenance, world split and unbiased outcome assessment.
    """
    if not rows:
        raise ValueError("No training rows")
    ridge = _finite(ridge, "ridge")
    if ridge <= 0:
        raise ValueError("ridge must be positive")
    seen = set()
    counts = defaultdict(int)
    for row in rows:
        key = (str(row["world_id"]), str(row["candidate_id"]))
        if key in seen:
            raise ValueError("Repeated world/candidate training row")
        seen.add(key)
        counts[key[0]] += 1
    x = np.asarray([feature_vector(row["features"]) for row in rows], dtype=float)
    y = np.asarray([_finite(row["utility_delta"], "utility delta") for row in rows])
    weights = np.asarray([1.0 / counts[str(row["world_id"])] for row in rows])
    weights /= weights.sum()
    means = (x * weights[:, None]).sum(axis=0)
    scales = np.sqrt(((x - means) ** 2 * weights[:, None]).sum(axis=0))
    scales = np.where(scales > 1e-10, scales, 1.0)
    design = np.column_stack([np.ones(len(rows)), (x - means) / scales])
    # Normalize weights to n so ridge has a transparent per-candidate scale.
    fit_weights = weights * len(rows)
    regularizer = np.eye(design.shape[1]) * ridge
    regularizer[0, 0] = 0.0
    coefficients = np.linalg.solve(design.T @ (design * fit_weights[:, None]) + regularizer,
                                   design.T @ (y * fit_weights))
    return {"schema_version": "v9-edit-advantage-ridge-v1", "status": "fitted_not_validated",
            "feature_names": list(ALL_FEATURE_NAMES), "means": means.tolist(),
            "scales": scales.tolist(), "coefficients": coefficients.tolist(),
            "ridge": ridge, "training_world_ids": sorted(counts), "training_rows": len(rows),
            "world_weighting": "equal total weight per world", "score_is_probability": False,
            "target": "audited baseline-relative supported-claim utility delta"}


def predict_advantage(model: Mapping[str, Any], features: Mapping[str, Any]) -> float:
    if model.get("feature_names") != list(ALL_FEATURE_NAMES):
        raise ValueError("Feature schema mismatch")
    x = np.asarray(feature_vector(features))
    means, scales, coefficients = (np.asarray(model[key], dtype=float)
                                   for key in ("means", "scales", "coefficients"))
    if len(means) != len(x) or len(scales) != len(x) or len(coefficients) != len(x) + 1:
        raise ValueError("Malformed model dimensions")
    if not np.all(np.isfinite(np.concatenate([means, scales, coefficients]))) or np.any(scales <= 0):
        raise ValueError("Malformed model numeric values")
    return float(coefficients[0] + coefficients[1:] @ ((x - means) / scales))


def crossfit_advantage(rows: Sequence[Mapping[str, Any]], *, folds: int = 5,
                       ridge: float = 1.0, seed: str = "v9-fixed-crossfit") -> dict[str, Any]:
    """World-disjoint OOF predictions. Does not calibrate or select hyperparameters."""
    worlds = sorted({str(row["world_id"]) for row in rows},
                    key=lambda w: hashlib.sha256((seed + ":" + w).encode()).hexdigest())
    if not 2 <= folds <= len(worlds):
        raise ValueError("Need at least two folds and one world per fold")
    assignment = {world: index % folds for index, world in enumerate(worlds)}
    predictions, fit_records = [], []
    for fold in range(folds):
        train = [row for row in rows if assignment[str(row["world_id"])] != fold]
        held = [row for row in rows if assignment[str(row["world_id"])] == fold]
        model = fit_advantage(train, ridge=ridge)
        fit_records.append({"fold": fold, "training_world_ids": model["training_world_ids"],
                            "held_world_ids": sorted({str(row["world_id"]) for row in held})})
        for row in held:
            predictions.append({"world_id": str(row["world_id"]),
                                "candidate_id": str(row["candidate_id"]), "fold": fold,
                                "predicted_advantage": predict_advantage(model, row["features"])})
    return {"schema_version": "v9-world-crossfit-v1", "status": "oof_predictions_not_validation",
            "folds": folds, "assignment": assignment, "fit_records": fit_records,
            "predictions": predictions}


def select_paired_risk_policy(records: Sequence[Mapping[str, Any]], *,
                              policy_hashes: Mapping[str, str],
                              tolerances: Mapping[str, float], delta: float = .05,
                              baseline_policy_id: str = "baseline",
                              training_world_ids: Sequence[str] = ()) -> dict[str, Any]:
    """Uniform Hoeffding UCB over fixed policies and paired [-1,1] world losses.

    Required record: world_id, policy_id, paired_losses, selection_utility.
    selection_utility can rank certified candidates but its sample mean is not a
    certified utility gain. Baseline records must have exact zero paired differences.
    This function only certifies paired expected-loss constraints; it cannot claim
    absolute precision safety, F1 nonregression or real-platform generalization.
    """
    delta = _finite(delta, "delta")
    if not 0 < delta < 1 or not tolerances:
        raise ValueError("Need 0<delta<1 and predeclared paired risk constraints")
    clean_tolerances = {key: _finite(value, "tolerance") for key, value in tolerances.items()}
    if any(value < 0 or value > 1 for value in clean_tolerances.values()):
        raise ValueError("Paired risk tolerances must be in [0,1]")
    if baseline_policy_id not in policy_hashes or len(policy_hashes) < 2:
        raise ValueError("Need baseline plus a pre-frozen candidate policy")
    for policy, digest in policy_hashes.items():
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise ValueError(f"Missing SHA256 policy identity: {policy}")
    by_policy = {policy: {} for policy in policy_hashes}
    for row in records:
        policy, world = str(row["policy_id"]), str(row["world_id"])
        if policy not in by_policy or world in by_policy[policy]:
            raise ValueError("Unknown policy or duplicate policy/world record")
        losses = row["paired_losses"]
        if set(losses) != set(clean_tolerances):
            raise ValueError("Every policy/world must report every declared paired risk")
        clean = {key: _finite(value, "paired loss") for key, value in losses.items()}
        if any(value < -1 or value > 1 for value in clean.values()):
            raise ValueError("Paired loss outside [-1,1]")
        if policy == baseline_policy_id and any(value != 0 for value in clean.values()):
            raise ValueError("Identity baseline must have exact zero paired differences")
        selection_utility = _finite(row["selection_utility"], "selection utility")
        if policy == baseline_policy_id and selection_utility != 0:
            raise ValueError("Identity baseline must have exact zero relative utility")
        by_policy[policy][world] = {"paired_losses": clean,
                                    "selection_utility": selection_utility}
    world_sets = [set(values) for values in by_policy.values()]
    if not world_sets[0] or any(values != world_sets[0] for values in world_sets[1:]):
        raise ValueError("All policies need the same complete nonempty calibration worlds")
    overlap = world_sets[0] & {str(world) for world in training_world_ids}
    if overlap:
        raise ValueError(f"Training/calibration world overlap: {sorted(overlap)}")
    n = len(world_sets[0])
    m = len(policy_hashes) - 1
    j = len(tolerances)
    radius = math.sqrt(2 * math.log(m * j / delta) / n)
    candidates = []
    for policy, worlds in by_policy.items():
        means = {key: sum(row["paired_losses"][key] for row in worlds.values()) / n
                 for key in tolerances}
        upper = ({key: 0.0 for key in tolerances} if policy == baseline_policy_id
                 else {key: min(1.0, value + radius) for key, value in means.items()})
        passed = all(upper[key] <= clean_tolerances[key] for key in tolerances)
        candidates.append({"policy_id": policy, "policy_sha256": policy_hashes[policy],
                           "mean_paired_losses": means, "upper_paired_losses": upper,
                           "eligible": passed,
                           "selection_utility": sum(row["selection_utility"] for row in worlds.values()) / n})
    eligible = [row for row in candidates if row["eligible"]]
    # Identity wins ties; it makes no new unsupported utility-improvement claim.
    selected = max(eligible, key=lambda row: (row["selection_utility"],
                                             row["policy_id"] == baseline_policy_id))
    payload = {"schema_version": "v9-finite-policy-paired-risk-v1",
               "status": "baseline_fallback" if selected["policy_id"] == baseline_policy_id else "candidate_selected",
               "selected_policy_id": selected["policy_id"], "selected_policy_sha256": selected["policy_sha256"],
               "calibration_world_ids": sorted(world_sets[0]), "n_worlds": n,
               "m_nonbaseline_policies": m, "j_constraints": j, "delta": delta,
               "paired_hoeffding_radius": radius, "tolerances": clean_tolerances,
               "candidates": candidates,
               "conditional_guarantee": "Simultaneous population expected paired-loss bounds only, given fixed policies and independent same-distribution worlds.",
               "unverified_assumptions": ["Policies and loss definitions frozen before calibration",
                                           "Independent world draws from deployment distribution",
                                           "Correct, complete and arm-blind paired loss annotations"],
               "not_claimed": ["per-target safety", "absolute precision guarantee", "F1 nonregression",
                               "utility improvement guarantee", "shift robustness", "calibrated score probabilities"]}
    payload["receipt_sha256"] = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return payload
