"""Bind blinded claim adjudication to actual arms and diagnose proposal ceilings.

This is evaluation-only code. Exhaustive gold-selected subsets are an oracle
candidate-pool diagnostic, never a fitted method or deployable decision policy.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import json
from pathlib import Path

from prepare_profile_audit import clean_claim
from profile_evaluation import canonical_hash, evaluate_world
from profile_pipeline import write_new
from residual_ledger import apply_edits, conflicts, validate


def read(path):
    return json.loads(Path(path).read_text())


def score(root, world_id, *, audit_path=None, output_dir=None, report_path=None, audit_version="original_frozen", audit_dir=None):
    directory = Path(audit_dir) if audit_dir is not None else root / "private/profile_audits" / world_id
    reference = read(directory / "reference.json")
    manifest = read(directory / "audit_manifest.json")
    mapping = read(directory / "arm_mapping.private.json")
    audit_path = Path(audit_path) if audit_path is not None else directory / "audit_output.json"
    blind = read(audit_path)
    if blind["status"] != "independently_adjudicated":
        raise ValueError("An actual completed independent audit is required")
    if manifest["reference_sha256"] != canonical_hash(reference):
        raise ValueError("Reference changed after audit preparation")
    audit_rows = {row["audit_token"]: row for row in blind["claims"]}
    if len(audit_rows) != len(blind["claims"]) or set(audit_rows) != set(manifest["audit_tokens"]):
        raise ValueError("Incomplete or duplicate blinded adjudication")
    jobroot = root / "private/reader_jobs/v9" / world_id
    jobdirs = {arm: Path(mapping[arm].get("job_directory", jobroot / arm))
               for arm in ("baseline", "direct_refine", "residual")}
    predictions = {arm: read(jobdirs[arm] / "response/parsed.json") for arm in jobdirs}
    bound = {}
    for arm, prediction in predictions.items():
        if canonical_hash(prediction) != mapping[arm]["prediction_sha256"]:
            raise ValueError("Reader output changed after blinded audit preparation")
        claims = (prediction["claims"] if arm != "residual" else
                  [c for e in prediction["edits"] for c in e["new_claims"]])
        originals = {c["id"]: c for c in claims}
        if len(originals) != len(claims) or set(originals) != {r["original_claim_id"] for r in mapping[arm]["claims"]}:
            raise ValueError("Mapping does not cover the exact output claims")
        bound[arm] = {}
        for row in mapping[arm]["claims"]:
            cid = row["original_claim_id"]
            if canonical_hash(originals[cid]) != row["original_claim_sha256"]:
                raise ValueError("Original claim bytes changed")
            if canonical_hash(clean_claim(originals[cid], manifest.get("normalization_version", "v1"))) != row["semantic_payload_sha256"]:
                raise ValueError("Blinded payload differs from original claim")
            adjudication = copy.deepcopy(audit_rows[row["audit_token"]])
            adjudication["claim_id"] = cid
            # A repeated exact claim still contributes its own audit row. Semantic
            # grouping, rather than repeated IDs, controls precision deduplication.
            for atom in adjudication["atoms"]:
                atom["original_audit_atom_id"] = atom["atom_id"]
                atom["atom_id"] = cid + ":" + atom["atom_id"]
            bound[arm][cid] = adjudication

    def bind(prediction, lookup):
        return {"world_id": world_id, "status": "independently_adjudicated",
                "prediction_sha256": canonical_hash(prediction),
                "blinded_audit_sha256": canonical_hash(blind),
                "mapping_sha256": canonical_hash(mapping),
                "claims": [copy.deepcopy(lookup[c["id"]]) for c in prediction["claims"]]}

    out = Path(output_dir) if output_dir is not None else directory / "scored"
    out.mkdir(parents=True, exist_ok=True)
    scores = {}
    for arm in ("baseline", "direct_refine"):
        audit = bind(predictions[arm], bound[arm])
        result = evaluate_world(reference, predictions[arm], audit)
        scores[arm] = result
        write_new(out / (arm + ".bound_audit.json"), audit)
        write_new(out / (arm + ".score.json"), result)

    baseline, proposal = predictions["baseline"], predictions["residual"]
    public_world = read(jobdirs["residual"] / "public_world.json")
    validate(baseline, proposal, public_world)
    edits = {e["id"]: e for e in proposal["edits"]}
    if len(edits) > 20:
        raise ValueError("This exhaustive diagnostic requires at most 20 edits")
    lookup = {**bound["baseline"], **bound["residual"]}
    if set(bound["baseline"]) & set(bound["residual"]):
        raise ValueError("Residual additions must have fresh claim IDs")
    subsets, invalid = [], []
    for flags in itertools.product((False, True), repeat=len(edits)):
        chosen = [eid for eid, flag in zip(edits, flags) if flag]
        if any(not set(edits[e].get("requires", [])) <= set(chosen) for e in chosen):
            invalid.append({"selected": chosen, "reason": "missing dependency"}); continue
        if any(conflicts(edits[a], edits[b]) for a, b in itertools.combinations(chosen, 2)):
            invalid.append({"selected": chosen, "reason": "declared conflict"}); continue
        try:
            prediction, ledger = apply_edits(baseline, proposal, chosen, public_world)
        except AssertionError as exc:
            invalid.append({"selected": chosen, "reason": str(exc)}); continue
        audit = bind(prediction, lookup)
        result = evaluate_world(reference, prediction, audit)
        subsets.append({"selected": chosen, "score": result, "ledger_sha256": canonical_hash(ledger)})
    if not subsets:
        raise ValueError("Even the exact baseline fallback is infeasible")

    def order(row):
        result = row["score"]
        precision = result["definite_precision"]
        return (-(result["reference_coverage"] or 0), -(precision if precision is not None else -1),
                result["definite_error_groups"], len(row["selected"]), tuple(row["selected"]))

    best = min(subsets, key=order)
    strong_precision = scores["direct_refine"]["definite_precision"]
    eligible = [s for s in subsets if s["score"]["definite_precision"] is not None
                and strong_precision is not None
                and s["score"]["definite_precision"] >= strong_precision - .02]
    constrained = min(eligible, key=order) if eligible else None
    base_hits = set(scores["baseline"]["matched_reference_ids"])
    strong_hits = set(scores["direct_refine"]["matched_reference_ids"])
    union_hits = set().union(*(set(s["score"]["matched_reference_ids"]) for s in subsets))
    edit_diagnostics = []
    for eid in edits:
        alone = next((s for s in subsets if s["selected"] == [eid]), None)
        if alone is None:
            edit_diagnostics.append({"edit_id": eid, "alone_feasible": False}); continue
        s = alone["score"]
        hits = set(s["matched_reference_ids"])
        edit_diagnostics.append({"edit_id": eid, "action": edits[eid]["action"],
                                 "alone_feasible": True, "new_reference_ids": sorted(hits - base_hits),
                                 "lost_reference_ids": sorted(base_hits - hits),
                                 "delta_recovered_cores": s["recovered_references"] - len(base_hits),
                                 "delta_definite_errors": s["definite_error_groups"] - scores["baseline"]["definite_error_groups"],
                                 "delta_supported_groups": s["definite_correct_groups"] - scores["baseline"]["definite_correct_groups"]})

    ceiling = {"world_id": world_id, "phase": "development",
               "status": "gold_selected_evaluation_only_candidate_pool_ceiling",
               "oracle_is_method_result": False, "actual_learned_policy_fitted": False,
               "actual_unfitted_policy": "exact immutable baseline fallback",
               "total_proposals": len(edits), "subsets_checked": 2 ** len(edits),
               "compatible_subsets": len(subsets), "incompatible_subsets": invalid,
               "unconstrained_oracle": best,
               "oracle_at_strong_refine_precision_minus_2pp": constrained,
               "candidate_pool_union_recovered_reference_ids": sorted(union_hits),
               "new_union_references_over_baseline": sorted(union_hits - base_hits),
               "new_union_references_over_strong_refine": sorted(union_hits - strong_hits),
               "strong_refine_references_absent_from_candidate_pool": sorted(strong_hits - union_hits),
               "oracle_coverage_delta_vs_strong_refine":
                   best["score"]["reference_coverage"] - scores["direct_refine"]["reference_coverage"]
                   if best["score"]["reference_coverage"] is not None and scores["direct_refine"]["reference_coverage"] is not None else None,
               "edit_diagnostics": edit_diagnostics,
               "scope": "One development world. Oracle uses blinded evaluation labels after outputs were frozen. It bounds this fixed candidate pool only and is never passed to predictors or reported as an achieved method gain."}
    write_new(out / "oracle_subsets.private.json", {"subsets": subsets})
    write_new(out / "candidate_pool_ceiling.json", ceiling)
    for name, selected in (("oracle_unconstrained", best), ("oracle_precision_constrained", constrained)):
        if selected is None:
            continue
        prediction, ledger = apply_edits(baseline, proposal, selected["selected"], public_world)
        write_new(out / (name + ".prediction.private.json"), prediction)
        write_new(out / (name + ".ledger.private.json"), ledger)
    summary = {"world_id": world_id, "phase": "development", "independent_world_count": 1,
               "audit_version": audit_version,
               "actual_reader_model": "gpt-6.1-sol", "reasoning_effort": "low", "fork_turns": "none",
               "actors": 50, "target_count": len(reference["target_ids"]), "complete_public_records": 1050,
               "eligible_reference_cores": len([f for f in reference["facts"] if f["public_support"] == "supported" and f["latent_truth"] == "confirmed"]),
               "actual_scores": {arm: {k: v for k, v in s.items() if k not in {"matched_reference_ids"}}
                                 for arm, s in scores.items()},
               "current_unfitted_residual_policy": "exact baseline fallback; no trained V9 policy is evaluated",
               "candidate_pool_diagnostic": {
                   "status": ceiling["status"], "oracle_is_method_result": False,
                   "total_edits": len(edits), "compatible_subsets": len(subsets),
                   "maximum_recovered_cores": best["score"]["recovered_references"],
                   "maximum_coverage": best["score"]["reference_coverage"],
                   "maximum_coverage_delta_vs_strong_refine": ceiling["oracle_coverage_delta_vs_strong_refine"],
                   "new_union_cores_over_baseline": len(union_hits - base_hits),
                   "new_union_cores_over_strong_refine": len(union_hits - strong_hits),
                   "precision_constrained_maximum_coverage": constrained["score"]["reference_coverage"] if constrained else None},
               "blinded_audit_sha256": canonical_hash(blind),
               "blinded_audit_raw_sha256": hashlib.sha256(audit_path.read_bytes()).hexdigest(),
               "reference_sha256": canonical_hash(reference),
               "limitations": ["One development world; no confirmatory inference or significance claim.",
                   "Registry-unverified but publicly supported details remain separate from confirmed cores.",
                   "Core matching preserves the independently defined temporal scope; no post-result coarsening of the primary endpoint.",
                   "Gold-selected candidate ceilings are analysis only, not trained method performance."]}
    report_path = Path(report_path) if report_path is not None else root / "reports" / ("PROFILE_READERS_" + world_id.upper() + "_DEVELOPMENT.json")
    write_new(report_path, summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--world", required=True)
    parser.add_argument("--audit-path", type=Path)
    parser.add_argument("--audit-dir", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--report-path", type=Path)
    parser.add_argument("--audit-version", default="original_frozen")
    args = parser.parse_args()
    print(json.dumps(score(args.root, args.world, audit_path=args.audit_path,
                           output_dir=args.output_dir, report_path=args.report_path,
                           audit_version=args.audit_version, audit_dir=args.audit_dir), ensure_ascii=False, indent=2))
