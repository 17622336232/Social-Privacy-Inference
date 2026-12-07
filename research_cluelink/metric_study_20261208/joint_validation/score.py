"""Score frozen joint probability readers; truth and per-case diagnostics stay private.

Raw probabilities are primary. Epsilon-mixture sensitivity is fixed in the
preregistration, not selected after seeing which score looks favorable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

from coarsening import analyze_case as analyze_coarsening, aggregate as aggregate_coarsening

EPSILONS = (0.0, 1e-6, 1e-3)
NORMALIZATION_TOLERANCE = 1e-6


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def mean(xs):
    xs = list(xs)
    if not xs:
        return math.nan
    if any(math.isnan(x) for x in xs):
        return math.nan
    pos, neg = math.inf in xs, -math.inf in xs
    if pos and neg:
        return math.nan
    return math.inf if pos else -math.inf if neg else math.fsum(xs)/len(xs)


def weighted(xs, probabilities):
    terms = [x*p for x, p in zip(xs, probabilities) if p]
    return mean(terms)*len(terms) if terms else 0.0


def logp(x):
    return math.log2(x) if x else -math.inf


def kl(p, q):
    return weighted([logp(x)-logp(y) for x, y in zip(p, q)], p)


def json_safe(obj):
    if isinstance(obj, float) and not math.isfinite(obj):
        return "undefined" if math.isnan(obj) else "+infinity" if obj > 0 else "-infinity"
    if isinstance(obj, dict):
        return {k: json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_safe(v) for v in obj]
    return obj


def validated_predictions(data, expected_ids):
    rows = data.get("predictions")
    if not isinstance(rows, list):
        raise ValueError("predictions must be an array")
    out, normalizations = {}, []
    for row in rows:
        cid = row["case_id"]
        if cid in out:
            raise ValueError(f"Duplicate case ID {cid}")
        q = row["probabilities"]
        if not isinstance(q, list) or len(q) != 4:
            raise ValueError(f"Four probabilities required: {cid}")
        if any(type(x) not in (int, float) or not math.isfinite(x) or not 0 <= x <= 1 for x in q):
            raise ValueError(f"Invalid probability: {cid}")
        total = math.fsum(q)
        if total <= 0 or abs(total-1) > NORMALIZATION_TOLERANCE:
            raise ValueError(f"Unnormalized probability vector: {cid}; mass={total}")
        # Only the preregistered decimal rounding tolerance is corrected,
        # with original bytes preserved and the transformation recorded.
        out[cid] = [x/total for x in q]
        if total != 1.0:
            normalizations.append({"case_id": cid, "original_mass": total, "divide_by": total})
    if set(out) != set(expected_ids):
        raise ValueError("Missing, unexpected, or duplicate cases; do not silently drop rows")
    return out, normalizations


def measure_case(item, q_self, q_full, epsilon):
    p0, p1 = item["posterior_self"], item["posterior_full"]
    y = item["truth_index"]
    q0 = [(1-epsilon)*x+epsilon/4 for x in q_self]
    q1 = [(1-epsilon)*x+epsilon/4 for x in q_full]
    ratios = [logp(b)-logp(a) for a, b in zip(q0, q1)]
    expected = weighted(ratios, p1)
    conditional_baseline_cross = weighted([logp(a)-logp(b) for a, b in zip(p0, q0)], p1)
    full_kl = kl(p1, q1)
    rhs = item["oracle_local_kl_bits"] + conditional_baseline_cross - full_kl
    variance = (weighted([(x-expected)**2 for x in ratios], p1)
                if all(math.isfinite(x) for x in ratios) else math.nan)
    pred0 = max(range(4), key=lambda k: q0[k])
    pred1 = max(range(4), key=lambda k: q1[k])
    brier0 = math.fsum((x-(k == y))**2 for k, x in enumerate(q0))
    brier1 = math.fsum((x-(k == y))**2 for k, x in enumerate(q1))
    expected_brier0 = math.fsum(x*x for x in q0)-2*math.fsum(a*b for a,b in zip(p0,q0))+1
    expected_brier1 = math.fsum(x*x for x in q1)-2*math.fsum(a*b for a,b in zip(p1,q1))+1
    return {
        "epsilon_uniform_mixture": epsilon,
        "self_joint_log_loss_realized_bits": -logp(q0[y]),
        "full_joint_log_loss_realized_bits": -logp(q1[y]),
        "realized_log_gain_bits": ratios[y],
        "conditional_expected_log_gain_under_p1_bits": expected,
        "conditional_gain_variance_given_predictions": variance,
        "self_posterior_kl_regret_bits": kl(p0, q0),
        "full_posterior_kl_regret_bits": full_kl,
        "conditional_baseline_cross_term_bits": conditional_baseline_cross,
        "exact_conditional_decomposition_rhs_bits": rhs,
        "exact_conditional_decomposition_residual": expected-rhs,
        "self_joint_brier_realized": brier0,
        "full_joint_brier_realized": brier1,
        "self_joint_brier_expected_under_p0": expected_brier0,
        "full_joint_brier_expected_under_p1": expected_brier1,
        "self_brier_regret": math.fsum((a-b)**2 for a,b in zip(p0,q0)),
        "full_brier_regret": math.fsum((a-b)**2 for a,b in zip(p1,q1)),
        "self_map_correct": int(pred0 == y), "full_map_correct": int(pred1 == y),
        "self_map_success_probability_under_p0": p0[pred0],
        "full_map_success_probability_under_p1": p1[pred1],
        "self_probability_vector": q0, "full_probability_vector": q1,
    }


def summarize(rows):
    n = len(rows)
    result = {
        "cases": n,
        "exact_channel_cmi_bits": mean(r["oracle"]["cmi_bits"] for r in rows),
        "observed_oracle_local_kl_mean_bits": mean(r["oracle"]["oracle_local_kl_bits"] for r in rows),
        "observed_oracle_realized_information_mean_bits": mean(
            r["oracle"]["oracle_realized_point_information_bits"] for r in rows),
        "oracle_point_information_sampling_sd_of_mean": math.sqrt(
            math.fsum(r["oracle"]["oracle_point_information_variance"] for r in rows))/n,
        "oracle_local_kl_sampling_sd_of_mean": math.sqrt(
            math.fsum(r["oracle"]["oracle_local_kl_variance"] for r in rows))/n,
        "scoring": {},
    }
    for epsilon in EPSILONS:
        vals = [r["scores"][str(epsilon)] for r in rows]
        keys = [k for k,v in vals[0].items() if isinstance(v, (float, int))
                and k != "epsilon_uniform_mixture"]
        aggregate = {k+"_mean": mean(v[k] for v in vals) for k in keys}
        variances = [v["conditional_gain_variance_given_predictions"] for v in vals]
        aggregate["conditional_truth_sampling_sd_of_gain_mean"] = (
            math.sqrt(math.fsum(variances))/n if all(math.isfinite(v) for v in variances) else math.nan)
        aggregate["nonfinite_counts"] = {
            k: sum(not math.isfinite(v[k]) for v in vals) for k in keys
            if any(not math.isfinite(v[k]) for v in vals)}
        aggregate["decomposition_residual_max_abs_finite"] = max(
            (abs(v["exact_conditional_decomposition_residual"]) for v in vals
             if math.isfinite(v["exact_conditional_decomposition_residual"])), default=math.nan)
        result["scoring"][str(epsilon)] = aggregate
    return result


def analyze(items, q0, q1):
    detailed = []
    for item in items:
        cid = item["case_id"]
        row = {"case_id": cid, "family": item["specification"]["family"],
               "batch": item["specification"]["batch"], "oracle": item,
               "scores": {str(e): measure_case(item,q0[cid],q1[cid],e) for e in EPSILONS},
               "coarsened_report_bounds":analyze_coarsening(q0[cid],q1[cid],item["truth_index"])}
        detailed.append(row)
    groups = defaultdict(list)
    for row in detailed:
        groups[str(row["family"])].append(row)
    return detailed, {"all": summarize(detailed),
                      "coarsened_report_identification":aggregate_coarsening(
                          [row["coarsened_report_bounds"] for row in detailed]),
                      "by_family": {key: summarize(val) for key,val in groups.items()}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-root", type=Path, required=True)
    ap.add_argument("--public-summary", type=Path, required=True)
    ap.add_argument("--private-details", type=Path, required=True)
    args = ap.parse_args()
    root = args.run_root.resolve()
    # Protect private per-case data against accidental placement beside code.
    if not args.private_details.resolve().is_relative_to(root):
        raise SystemExit("--private-details must remain under the private run root")
    freeze = json.loads((root/"FREEZE.json").read_text())
    code_dir = Path(__file__).resolve().parent
    for rel, expected in freeze["private_file_sha256"].items():
        if sha(root/rel) != expected:
            raise SystemExit(f"Frozen private source changed: {rel}")
    for rel, expected in freeze["source_sha256"].items():
        if sha(code_dir/rel) != expected:
            raise SystemExit(f"Frozen generation source changed: {rel}")
    # Root records real dispatch events independently of reader self-reports.
    dispatches = json.loads((root/"dispatches.json").read_text())["dispatches"]
    dispatch = {d["stage_id"]: d for d in dispatches}
    if len(dispatch) != 4 or len(dispatches) != 4:
        raise SystemExit("Exactly four initial reader dispatch records required")
    q0, q1, normalizations, provenance = {}, {}, [], []
    for stage in freeze["stages"]:
        sid = stage["stage_id"]
        d = dispatch[sid]
        if any(d.get(k) != stage[k] for k in ("model","reasoning_effort","fork_turns")):
            raise SystemExit(f"Configured reader differs from preregistration: {sid}")
        if not (d.get("agent_id") or d.get("agent_name")):
            raise SystemExit(f"Real dispatch identity missing: {sid}")
        directory = root/"readers"/sid
        inp = json.loads((directory/"INPUT.json").read_text())
        expected_ids = [c["case_id"] for c in inp["cases"]]
        predictions_path = directory/"predictions.json"
        receipt_path = directory/"receipt.json"
        receipt = json.loads(receipt_path.read_text())
        if receipt.get("input_sha256") != stage["input_sha256"]:
            raise SystemExit(f"Reader input hash mismatch: {sid}")
        for k in ("model","reasoning_effort","fork_turns"):
            if receipt.get(k) != stage[k]:
                raise SystemExit(f"Reader self-reported configuration mismatch: {sid}/{k}")
        if set(receipt.get("read_case_ids",[])) != set(expected_ids):
            raise SystemExit(f"Reader coverage mismatch: {sid}")
        if receipt.get("additional_model_calls") != 0 or receipt.get("paid_api_calls") != 0:
            raise SystemExit(f"Unregistered extra model/API use: {sid}")
        vectors, norms = validated_predictions(json.loads(predictions_path.read_text()), expected_ids)
        (q0 if inp["view"] == "self" else q1).update(vectors)
        normalizations.extend({"stage_id":sid,**x} for x in norms)
        provenance.append({"stage_id":sid, "input_sha256":stage["input_sha256"],
                           "prediction_sha256":sha(predictions_path), "receipt_sha256":sha(receipt_path),
                           "dispatch":d, "receipt":receipt})
    items = json.loads((root/"oracle.json").read_text())["items"]
    details, aggregate = analyze(items,q0,q1)
    private = {"rows": details, "decimal_mass_normalizations": normalizations,
               "provenance": provenance, "freeze_sha256": sha(root/"FREEZE.json")}
    public = {
        "status": "actual_joint_probability_microbenchmark_scored",
        "case_count": 24, "joint_prediction_vectors":48, "initial_reader_identities":4,
        "configured_model":"gpt-6.1-terra", "reasoning_effort":"low", "fork_turns":"none",
        "primary":"unmodified_raw_probabilities_except_logged_decimal_mass_rounding",
        "epsilon_sensitivity":list(EPSILONS), "decimal_mass_normalization_count":len(normalizations),
        "bounds_of_interpretation":[
            "Known finite-law instrument; not natural social-media prevalence or a V6 gate.",
            "Conditional posterior regret is not a population calibration guarantee.",
            "Analytic sampling SD excludes model stochasticity and shared-reader dependence.",
            "Realized, observation-conditional, and full-channel expected quantities are distinct.",
            "Reader receipts are self-reports; independent dispatch metadata are retained privately."
        ], **aggregate,
    }
    for path, data in ((args.private_details,private),(args.public_summary,public)):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(json_safe(data),ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"status":public["status"], "cases":24,
                      "public_summary":str(args.public_summary),
                      "private_details_retained":True},ensure_ascii=False))


if __name__ == "__main__":
    main()
