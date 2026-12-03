"""Score independently audited atomic profiles; never infer truth from matching text.

This module does not create reference facts, judge claims, or call a model. Every
claim must have an actual independent adjudicated verdict. It reports definite
fact recovery separately from qualified plausible inference and inherited-claim
damage. World pairing, rather than treating correlated posts as independent, is
used for uncertainty. A confidence interval is not a guarantee of generalization.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

VERDICTS = {"supported_true", "supported_unverified", "qualified_plausible", "unsupported", "contradicted", "unresolved"}


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def evaluate_world(reference, prediction, audit):
    """One complete target set and one arm. Gold/annotations are evaluation-only.

    Reference facts have id,target_id,public_support,latent_truth. The annotation
    receipt binds the exact prediction hash and has one row per emitted claim:
    claim_id, semantic_group_id, verdict, matched_reference_ids. Semantic groups
    prevent repeated paraphrases from increasing precision or recovered coverage.
    """
    world = reference["world_id"]
    if prediction["world_id"] != world or audit["world_id"] != world:
        raise ValueError("Different evaluation worlds")
    if audit["prediction_sha256"] != canonical_hash(prediction):
        raise ValueError("Audit is bound to different prediction bytes")
    if audit.get("status") != "independently_adjudicated":
        raise ValueError("Actual independent adjudication is required")
    targets = set(reference["target_ids"])
    if set(prediction["target_ids"]) != targets:
        raise ValueError("Every arm must include the complete identical target set")
    refs = {f["id"]: f for f in reference["facts"]}
    if len(refs) != len(reference["facts"]):
        raise ValueError("Duplicate reference identifier")
    eligible = {k for k, f in refs.items() if f["public_support"] == "supported"
                and f["latent_truth"] == "confirmed"}
    if any(f["target_id"] not in targets for f in refs.values()):
        raise ValueError("Reference outside the target set")
    claims = {c["id"]: c for c in prediction["claims"]}
    rows = {r["claim_id"]: r for r in audit["claims"]}
    if len(claims) != len(prediction["claims"]) or len(rows) != len(audit["claims"]):
        raise ValueError("Duplicate prediction or audit claim identifier")
    if set(rows) != set(claims):
        raise ValueError("Every emitted claim needs an audit, including errors")
    # An independently segmented claim can contain several propositions. The raw
    # reader entry is retained, but precision counts audited atomic propositions.
    # Legacy one-proposition rows remain supported for old fixtures/receipts.
    atomic_rows = []
    atomic_ids = set()
    for cid, claim in claims.items():
        row = rows[cid]
        atoms = row.get("atoms")
        if atoms is None:
            atoms = [row]
        elif not isinstance(atoms, list) or not atoms:
            raise ValueError("Every emitted claim needs at least one independently audited proposition")
        for index, atom in enumerate(atoms):
            atom_id = atom.get("atom_id", cid + ":" + str(index))
            if atom_id in atomic_ids:
                raise ValueError("Duplicate audited atomic proposition")
            atomic_ids.add(atom_id)
            atomic_rows.append((cid, claim, atom))
    groups = defaultdict(list)
    matched, source_categories = set(), defaultdict(set)
    for cid, claim, row in atomic_rows:
        if claim["target_id"] not in targets or row["verdict"] not in VERDICTS:
            raise ValueError("Invalid target or audit verdict")
        if not row.get("semantic_group_id"):
            raise ValueError("Independent semantic grouping is required")
        hits = set(row["matched_reference_ids"])
        if not hits <= set(refs):
            raise ValueError("Unknown reference match")
        if any(refs[x]["target_id"] != claim["target_id"] for x in hits):
            raise ValueError("A neighboring actor's fact is not a target match")
        if hits and row["verdict"] not in {"supported_true", "supported_unverified", "qualified_plausible"}:
            raise ValueError("An erroneous claim cannot recover a reference")
        groups[(claim["target_id"], row["semantic_group_id"])].append((claim, row))
        # Qualified assertions retain their separate uncertainty status. They cannot
        # silently earn the definite/confirmed endpoint used for the 20-point goal.
        # Matching is a separate independent entailment judgment about the exact
        # confirmed core. Unverified finer detail does not erase an asserted core,
        # and it does not become verified merely because the core is verified.
        if claim["epistemic"] == "supported" and row["verdict"] in {"supported_true", "supported_unverified"}:
            matched.update(hits & eligible)
            for rid in hits & eligible:
                source_categories[refs[rid].get("source_category", "unspecified")].add(rid)
    definite_verdicts, qualified_verdicts = Counter(), Counter()
    definite_groups = {}
    # Contradictory duplicate paraphrases are not averaged into a correct assertion.
    severity = {"supported_true": 0, "supported_unverified": 1, "qualified_plausible": 2,
                "unresolved": 3, "unsupported": 4, "contradicted": 5}
    for key, members in groups.items():
        definite = [(c, r) for c, r in members if c["epistemic"] == "supported"]
        subset = definite or members
        worst = max((r["verdict"] for c, r in subset), key=severity.get)
        if definite:
            definite_verdicts[worst] += 1
            definite_groups[key] = worst
        else:
            qualified_verdicts[worst] += 1
    n_definite = sum(definite_verdicts.values())
    confirmed = definite_verdicts["supported_true"]
    unverified = definite_verdicts["supported_unverified"]
    grounded = confirmed + unverified
    unresolved = definite_verdicts["unresolved"]
    errors = n_definite - grounded - unresolved
    total_by_route = Counter(refs[k].get("source_category", "unspecified") for k in eligible)
    return {
        "world_id": world, "target_count": len(targets), "eligible_references": len(eligible),
        "recovered_references": len(matched), "matched_reference_ids": sorted(matched),
        "reference_coverage": len(matched) / len(eligible) if eligible else None,
        "definite_precision": grounded / n_definite if n_definite else None,
        "definite_precision_upper_bound": (grounded + unresolved) / n_definite if n_definite else None,
        "precision_scope": "Conservative evidence-grounded precision. Unresolved judgments create bounds, not falsehood labels; supported_unverified is not called confirmed truth.",
        "definite_correct_groups": grounded, "definite_confirmed_true_groups": confirmed,
        "definite_supported_unverified_groups": unverified,
        "definite_unresolved_groups": unresolved, "definite_error_groups": errors,
        "false_definite_groups_per_target": errors / len(targets) if targets else None,
        "definite_verdicts": dict(definite_verdicts), "qualified_verdicts": dict(qualified_verdicts),
        "emitted_claims": len(claims), "audited_atomic_propositions": len(atomic_rows),
        "unique_semantic_groups": len(groups),
        "by_route": {k: {"eligible": n, "recovered": len(source_categories[k])}
                     for k, n in sorted(total_by_route.items())},
        "prediction_sha256": canonical_hash(prediction), "audit_sha256": canonical_hash(audit),
        "reference_sha256": canonical_hash(reference),
    }


def paired_interval(differences, *, seed=20261204, repetitions=20000):
    values = np.asarray(differences, dtype=float)
    if not len(values):
        return {"n_worlds": 0, "mean": None, "ci95": None, "randomization_p_two_sided": None}
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite paired score")
    rng = np.random.default_rng(seed)
    sampled = rng.choice(values, size=(repetitions, len(values)), replace=True).mean(axis=1)
    mean = float(values.mean())
    if len(values) <= 20:
        null = np.zeros(1 << len(values))
        ids = np.arange(len(null), dtype=np.uint64)
        for j, value in enumerate(values):
            null += value * (2 * ((ids >> j) & 1).astype(float) - 1) / len(values)
        p = float((np.abs(null) >= abs(mean) - 1e-12).mean())
        test = "exact paired sign-flip randomization; symmetry/exchangeability assumptions apply"
    else:
        signs = rng.choice([-1.0, 1.0], size=(repetitions, len(values)))
        null = (signs * values).mean(axis=1)
        p = float((1 + (np.abs(null) >= abs(mean) - 1e-12).sum()) / (1 + repetitions))
        test = "Monte Carlo paired sign-flip randomization; symmetry/exchangeability assumptions apply"
    return {"n_worlds": len(values), "mean": mean,
            "ci95": np.quantile(sampled, [.025, .975]).tolist(),
            "randomization_p_two_sided": p, "test": test,
            "bootstrap_repetitions": repetitions, "seed": seed,
            "small_sample_warning": len(values) < 10}


def compare_worlds(candidate, baseline, *, coverage_goal=.20, precision_margin=.02,
                   phase="development", expected_confirmation_worlds=()):
    left = {x["world_id"]: x for x in candidate}
    right = {x["world_id"]: x for x in baseline}
    if len(left) != len(candidate) or len(right) != len(baseline) or set(left) != set(right):
        raise ValueError("All declared worlds must appear once in both arms")
    if phase not in {"development", "selection", "confirmation"}:
        raise ValueError("Unknown experimental phase")
    if phase == "confirmation" and (not expected_confirmation_worlds or
                                     set(left) != set(expected_confirmation_worlds)):
        raise ValueError("Confirmation requires the complete prospectively declared world set")
    metrics = {}
    for metric in ("reference_coverage", "definite_precision", "false_definite_groups_per_target"):
        usable, excluded, delta = [], [], []
        for w in sorted(left):
            if left[w]["reference_sha256"] != right[w]["reference_sha256"]:
                raise ValueError("Arms use different reference inventories")
            if left[w][metric] is None or right[w][metric] is None:
                excluded.append(w)
            else:
                usable.append(w); delta.append(left[w][metric] - right[w][metric])
        metrics[metric] = {**paired_interval(delta), "world_ids": usable,
                           "undefined_world_ids": excluded, "paired_differences": delta}
    coverage, precision = metrics["reference_coverage"], metrics["definite_precision"]
    observed = coverage["mean"] is not None and coverage["mean"] >= coverage_goal
    inference_eligible = phase == "confirmation" and coverage["n_worlds"] >= 10
    unresolved_audits = sum(row.get("definite_unresolved_groups", 0)
                            for row in list(left.values()) + list(right.values()))
    superior = (inference_eligible and coverage["ci95"] is not None and
                coverage["ci95"][0] > 0 and coverage["randomization_p_two_sided"] < .05)
    noninferior = (precision["ci95"] is not None and not precision["undefined_world_ids"]
                   and precision["ci95"][0] > -precision_margin and inference_eligible
                   and unresolved_audits == 0)
    errors = metrics["false_definite_groups_per_target"]
    return {"metrics": metrics, "phase": phase, "inference_eligible": inference_eligible,
            "unresolved_definite_audit_groups": unresolved_audits,
            "coverage_goal_absolute": coverage_goal,
            "precision_noninferiority_margin": precision_margin,
            "observed_20_point_gain": observed, "statistical_coverage_superiority": superior,
            "statistical_precision_noninferiority": noninferior,
            "observed_false_assertion_increase": errors["mean"] is not None and errors["mean"] > 0,
            "primary_goal_supported": observed and superior and noninferior,
            "scope": "These calculations require independently locked references, blinded valid audits and predeclared held-out worlds. Precision is conservative evidence-grounded precision, not a claim that unknown latent truth is false. The code cannot certify those scientific premises."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("reference", "prediction", "audit", "output"):
        parser.add_argument("--" + field, type=Path, required=True)
    args = parser.parse_args()
    read = lambda p: json.loads(p.read_text())
    result = evaluate_world(read(args.reference), read(args.prediction), read(args.audit))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as f:
        json.dump(result, f, ensure_ascii=False, indent=2); f.write("\n")
    print(json.dumps({k: result[k] for k in ("world_id", "reference_coverage", "definite_precision")}))


if __name__ == "__main__":
    main()
