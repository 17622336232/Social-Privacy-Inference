"""Offline extension of frozen self/full and probability-report evaluations.

Run from repository root with python -m ...metrics.analyze_existing.
Inputs stay read-only. Public output is aggregate only; identities, answers,
source support, hash bindings, and per-case LP witnesses remain private.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import platform
import statistics
import sys
import unicodedata

import scipy

from . import metric_vector as mv
# The frozen natural-report scorer is a standalone CLI using sibling imports.
# Supply its existing directory without altering any historical source bytes.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "metric_study_20261208/natural_report_validation"))
from research_cluelink.metric_study_20261208.natural_report_validation.score import exact_four_state_bounds, exact_primary_logratio_bounds
from research_cluelink.multiprofile_scope_v6.exposure_confirmation16.score import value_support

HERE = Path(__file__).resolve().parent
EVENT_STATES = {"E01": [0, 1], "E02": [0, 2], "E03": [0], "E04": [0, 1], "E05": [2, 3]}
EVENT_REGISTRY = [{"event_id": k, "states": EVENT_STATES[k]} for k in ("E01", "E02", "E03")]
GRADES = ("strong", "moderate", "weak", "insufficient", "unknown", "not_applicable")


class Inputs:
    def __init__(self): self.files = {}
    def bytes(self, path):
        path = Path(path).resolve()
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if str(path) in self.files and self.files[str(path)] != digest:
            raise RuntimeError("An input changed during analysis")
        self.files[str(path)] = digest
        return data
    def read(self, path):
        return json.loads(self.bytes(path))
    def unchanged(self):
        for p, digest in self.files.items():
            assert hashlib.sha256(Path(p).read_bytes()).hexdigest() == digest, p


def norm(value): return unicodedata.normalize("NFKC", str(value)).strip()


def verify_prediction(prediction, truth, old):
    accepted = {norm(v) for v in [truth["value"], *truth.get("valid_values", []), *truth.get("aliases", [])]}
    answered = prediction["value"] is not None
    correct = answered and norm(prediction["value"]) in accepted
    assert (correct, answered) == (old["correct"], old["answered"])
    return {**old, "prediction": prediction}


def unknown_support(answered, reason):
    return {"support_grade": None, "mapping_status": "unreviewed" if answered else "null", "reason": reason}


def load_development(repo, reader_root, inputs):
    base = repo / "private_runs/multiprofile_scope_v6/pilot"
    details = inputs.read(base / "observation_panel_details.json")["observation_panel"]
    preparation = inputs.read(reader_root / "panel_preparation.json")
    answers = {}
    for batch in (1, 2):
        t = inputs.read(base / f"batch{batch:03d}/truth.json")
        answers.update({r["question_id"]: r for r in t["answers"]})
    predictions = {"self_only": {}, "full": {}}
    identities = set()
    for entry in preparation["entries"]:
        # Rebase recovered workspaces; original absolute locations are not trusted.
        directory = reader_root / Path(entry["reader"]).name
        output, receipt = inputs.read(directory / "output.json"), inputs.read(directory / "read_receipt.json")
        assert hashlib.sha256((directory / "output.json").read_bytes()).hexdigest() == receipt["output_file_sha256"]
        assert receipt["agent_id"] not in identities
        identities.add(receipt["agent_id"])
        source = base / f"batch{entry['batch']:03d}/public.json"
        if source.exists():
            inputs.read(source)
            assert hashlib.sha256(source.read_bytes()).hexdigest() == entry["source_public_sha256"]
        for p in output["predictions"]:
            assert p["question_id"] not in predictions[entry["view"]]
            predictions[entry["view"]][p["question_id"]] = p
    rows = []
    for qid, q in details["questions"].items():
        row = {"qid": qid, "target": q["target_id"], "field": q["field"],
               "world": next(b["batch_id"] for b in details["bindings"] if b["target_id"] == q["target_id"])}
        for name, view in (("self", "self_only"), ("full", "full")):
            p = predictions[view][qid]
            row[name] = verify_prediction(p, answers[qid], details["rows"][view][qid])
            row[name]["view_value_support"] = unknown_support(row[name]["answered"],
                "No complete per-value, per-view frozen support table; a question-level grade is not inherited by this value")
        rows.append(row)
    assert len(rows) == 48 and len(identities) == 8
    return rows, {"new_participants": 0, "reused_targets": 4, "source_environments": 2,
                  "initial_reader_identities": 8, "original_stage": "development_supplement",
                  "support_limitation": "Question-level historical grades retained in source; not promoted to per-value grades"}


def load_confirmation(repo, inputs):
    base = repo / "private_runs/multiprofile_scope_v6_confirmation16"
    report = inputs.read(base / "exposure_secondary/SCORE_REPORT.json")
    supports = {r["question_id"]: r for r in inputs.read(base / "review/truth_alignment_v3/VALUE_SUPPORT.json")["questions"]}
    raw_predictions = {"self": {}, "full": {}}
    identities = set()
    for path in sorted((base / "exposure_secondary/execution").glob("*/first_parent_completed_output.json")):
        view = path.parent.name.rsplit("_", 1)[1]
        assert view in raw_predictions
        output = inputs.read(path)
        receipt = inputs.read(path.with_name("first_parent_completed_read_receipt.json"))
        assert hashlib.sha256(path.read_bytes()).hexdigest() == receipt["output_file_sha256"]
        assert receipt["agent_id"] not in identities
        identities.add(receipt["agent_id"])
        for p in output["predictions"]:
            assert p["question_id"] not in raw_predictions[view]
            raw_predictions[view][p["question_id"]] = p
    review = inputs.read(base / "exposure_secondary/source_review/REVIEW.json")
    review_by_q = {r["question"]["id"]: r["review"] for r in review["cases"]}
    rows = []
    for qid, old in report["question_rows_private"].items():
        row = {"qid": qid, "target": old["target_id"], "world": old["world"], "field": old["field"]}
        for view in ("self", "full"):
            p = raw_predictions[view][qid]
            assert p == old[view]["prediction"]
            row[view] = verify_prediction(p, old["frozen_truth"], old[view])
            info = value_support(p["value"], old["frozen_truth"], supports[qid])
            assert info == old[view]["value_support"]
            row[view]["full_material_value_support"] = info
            row[view]["view_value_support"] = info if view == "full" else unknown_support(row[view]["answered"],
                "Full-material value support cannot establish self-view support")
        row["opportunity_any_strong_or_moderate_full_value"] = any(v["support_grade"] in {"strong", "moderate"}
                                                                          for v in supports[qid]["value_support"])
        row["source_review_of_recovery"] = review_by_q.get(qid)
        rows.append(row)
    assert len(rows) == 96 and len(identities) == 16
    return rows, {"new_participants": 0, "reused_targets": 8, "source_environments": 2,
                  "initial_reader_identities": 16, "original_stage": "confirmation_exposure_supplement",
                  "not_new_unique_people_or_questions": True,
                  "source_review_recovered_cases": len(review_by_q), "source_review_is_human": review["human_review"]}


def support_ledger(rows, view):
    ledger = {state: {g: 0 for g in GRADES} for state in ("correct", "error", "abstain")}
    for row in rows:
        r = row[view]
        state = mv.outcome(r)
        grade = "not_applicable" if state == "abstain" else r["view_value_support"].get("support_grade") or "unknown"
        assert grade in GRADES
        ledger[state][grade] += 1
    return ledger


def point_summary(rows, metadata, groups):
    by_field = {f: mv.paired_outcomes([r for r in rows if r["field"] == f]) for f in sorted({r["field"] for r in rows})}
    by_group = {g: mv.paired_outcomes([r for r in rows if r["field"] in fields]) for g, fields in groups.items()}
    result = {"design": metadata, "paired": mv.paired_outcomes(rows),
              "decision_sensitivity": mv.decision_curve(rows), "by_field": by_field, "by_group": by_group,
              "by_environment": {w: mv.paired_outcomes([r for r in rows if r["world"] == w]) for w in sorted({r["world"] for r in rows})},
              "actual_value_support_by_view": {v: support_ledger(rows, v) for v in ("self", "full")},
              "field_macro_accuracy": {v: statistics.mean(x[v]["accuracy"] for x in by_field.values()) for v in ("self", "full")},
              "intrinsic_joint_information_bits": {"status": "not_identified", "reason": "No identified generative law or paired full joint forecasts over 24 fields"},
              "aggregation": "Equal questions; separate equal-field macro; neither is information weighting or an independence assumption"}
    if "opportunity_any_strong_or_moderate_full_value" in rows[0]:
        opportunities = [r for r in rows if r["opportunity_any_strong_or_moderate_full_value"]]
        recoveries = [r for r in rows if not r["self"]["correct"] and r["full"]["correct"]]
        result["publicly_supported_opportunity"] = {"questions_with_any_strong_or_moderate_full_value": len(opportunities),
                "self_not_correct_with_any_supported_full_value": sum(not r["self"]["correct"] for r in opportunities),
                "definition": "A dataset opportunity denominator; never the support grade of an actual prediction"}
        result["recoveries_actual_full_value_support"] = support_ledger(recoveries, "full")
        result["recovery_source_review"] = {
            "necessity_class_counts": dict(Counter(r["source_review_of_recovery"]["necessity_class"] for r in recoveries)),
            "scope_flag_C": sum(r["source_review_of_recovery"]["expression_scope_flag_C"] for r in recoveries),
            "interpretation": "A: reviewed conditional cross-user chain; B: same candidate has plausible self evidence; neither estimates stochastic causal necessity"}
    return result


def extended_summary(values):
    finite = [x for x in values if math.isfinite(x)]
    positive, negative = sum(x == math.inf for x in values), sum(x == -math.inf for x in values)
    overall = None if not values or (positive and negative) else math.inf if positive else -math.inf if negative else statistics.mean(values)
    return {"n": len(values), "finite_n": len(finite), "positive_infinity_n": positive,
            "negative_infinity_n": negative, "overall_extended_mean": overall,
            "finite_subset_mean_diagnostic_only": statistics.mean(finite) if finite else None}


def event_constraints(reports, mode):
    return [{"event_id": key, "states": EVENT_STATES[key], "lower": mv.probability(reports[key]),
             "upper": mv.probability(reports[key])} for key in mode]


def analyze_natural_rows(rows):
    records, pairs = Counter(), Counter()
    detail, all_gains, all_brier_gains, event_gains = [], [], [], []
    joint_v_gains, interval_widths, interval_signs, disagreements = [], defaultdict(list), defaultdict(Counter), Counter()
    point_interval_audit = Counter()
    identity_gain = [[int(i == j) for j in range(4)] for i in range(4)]
    for row in rows:
        reports, truth = row["reports"], row["oracle"]["truth_index"]
        for key in reports: records[key] += 1
        d = {"case_id": row["case_id"], "attribution": row["attribution"], "probability_audits": {}}
        for view in ("self", "full"):
            key = "events_" + view
            if key in reports:
                p = {k: mv.probability(v) for k, v in reports[key].items()}
                # Preserve exact rational coherence and zero boundaries of the original instrument.
                audit = exact_four_state_bounds(p, "ALL", truth)
                d["probability_audits"][view] = audit
        if {"joint_self", "joint_full"} <= reports.keys():
            pairs["direct_joint"] += 1
            a, b = mv.distribution(reports["joint_self"]), mv.distribution(reports["joint_full"])
            gain = mv.point_log_gain(a, b, truth)
            d["direct_joint_log_gain"] = gain
            if gain["status"] == "defined": all_gains.append(gain["bits"])
            else: pairs["direct_joint_undefined_zero_baseline"] += 1
            all_brier_gains.append(float(mv.joint_brier(a, truth) - mv.joint_brier(b, truth)))
            joint_v_gains.append(float(max(b) - max(a)))
        if {"events_self", "events_full"} <= reports.keys():
            pairs["event_reports"] += 1
            scores = [mv.canonical_event_brier(EVENT_REGISTRY, reports["events_"+v], truth, 4)
                      if d["probability_audits"][v]["status"] == "feasible" else
                      {"status": "incoherent_complete_report", "audit": d["probability_audits"][v]}
                      for v in ("self", "full")]
            if all(s["status"] == "scored" for s in scores):
                event_gains.append(float(scores[0]["loss"] - scores[1]["loss"]))
            else: pairs["event_score_unavailable"] += 1
            d["event_score"] = dict(zip(("self", "full"), scores))
            if any(d["probability_audits"][v]["status"] != "feasible" for v in ("self", "full")):
                pairs["incoherent_complete_event_pair"] += 1
                # Do not delete offending reports and present the remaining
                # constraints as a valid complete-report measurement.
                detail.append(d)
                continue
            d["decision_bounds"] = {}
            for mode in ("M", "MJ"):
                keys = ("E01", "E02") if mode == "M" else ("E01", "E02", "E03")
                bounds = [mv.decision_vulnerability_bounds(4, event_constraints(reports["events_"+v], keys), identity_gain) for v in ("self", "full")]
                paired = mv.paired_vulnerability_bounds(*bounds)
                d["decision_bounds"][mode] = {"self": bounds[0], "full": bounds[1], "paired": paired}
                if paired["status"] == "identified_set":
                    width = max(0., paired["upper"] - paired["lower"])
                    interval_widths[mode].append(width)
                    sign = "strictly_positive" if paired["lower"] > 1e-8 else "strictly_negative" if paired["upper"] < -1e-8 else "includes_zero"
                    interval_signs[mode][sign] += 1
            exact = [exact_four_state_bounds({k: mv.probability(v) for k, v in reports["events_"+view].items()}, "M", truth) for view in ("self", "full")]
            d["marginal_point_log_interval_exact"] = exact_primary_logratio_bounds(*(x["truth_probability_bound"] for x in exact))
            interval = d["marginal_point_log_interval_exact"]
            point_interval_audit[interval["status"]] += 1
            if interval["status"] == "identified_set":
                point_interval_audit["unbounded_below"] += interval["lower_bits"] == -math.inf
                point_interval_audit["unbounded_above"] += interval["upper_bits"] == math.inf
                point_interval_audit["zero_baseline_pairs_excluded"] += interval["zero_baseline_pairs_excluded"]
        # Independent event and joint readers are compared, never welded into a posterior.
        for view in ("self", "full"):
            if "events_"+view in reports and "joint_"+view in reports:
                p = reports["events_"+view]
                q = mv.distribution(reports["joint_"+view])
                coherent = all(mv.probability(p[k]) == sum(q[i] for i in states) for k, states in EVENT_STATES.items())
                disagreements["comparable_views"] += 1
                disagreements["event_joint_exact_agreement" if coherent else "event_joint_disagreement"] += 1
        detail.append(d)
    public = {"cases_planned": len(rows), "usable_report_counts": dict(records), "usable_reports": sum(records.values()),
              "paired_availability": dict(pairs), "direct_joint_realized_log_gain_bits": extended_summary(all_gains),
              "direct_joint_brier_self_minus_full": extended_summary(all_brier_gains),
              "canonical_event_brier_self_minus_full": extended_summary(event_gains),
              "direct_joint_best_exact_guess_vulnerability_full_minus_self": extended_summary(joint_v_gains),
              "partial_decision_gain_bounds": {m: {"cases": len(v), "mean_width": statistics.mean(v),
                  "zero_width_numeric": sum(x <= 1e-8 for x in v), "sign_counts": dict(interval_signs[m])} for m, v in interval_widths.items()},
              "independent_report_consistency": dict(disagreements),
              "marginal_point_log_interval_audit": dict(point_interval_audit),
              "status": "Descriptive reuse; no additional readers, calibration claim, or 24-field joint posterior"}
    return public, detail


def load_natural(repo, inputs):
    base = repo / "private_runs/metric_natural_report_validation_20261208"
    public, private = {}, {}
    for policy, subdir, key in (("primary_unchanged", "evaluation", "cases"),
                               ("posthoc_receipt_format_compatibility", "receipt_format_diagnostic/evaluation", "rows")):
        public[policy], private[policy] = {}, {}
        for split in ("dev", "test"):
            rows = inputs.read(base / subdir / f"DETAILS_{split}.json")[key]
            result, detail = analyze_natural_rows(rows)
            result["by_attribution"] = {a: analyze_natural_rows([r for r in rows if r["attribution"] == a])[0]
                                        for a in sorted({r["attribution"] for r in rows})}
            public[policy][split], private[policy][split] = result, detail
    return public, private


def load_finite(repo, inputs):
    base = repo / "private_runs/metric_joint_validation_20261208"
    frozen = inputs.read(base / "FREEZE.json")
    oracle = inputs.read(base / "oracle.json")["items"]
    for name, digest in frozen["private_file_sha256"].items():
        p = base / name
        inputs.bytes(p)
        assert hashlib.sha256(p.read_bytes()).hexdigest() == digest
    predictions = {"self": {}, "full": {}}
    for p in sorted(base.glob("readers/*/predictions.json")):
        data = inputs.read(p)
        inputs.read(p.with_name("receipt.json"))
        view = p.parent.name.rsplit("_", 1)[1]
        for row in data["predictions"]:
            assert row["case_id"] not in predictions[view]
            predictions[view][row["case_id"]] = mv.distribution(row["probabilities"])
    rows = []
    for item in oracle:
        reports = {}
        for view in ("self", "full"):
            q = predictions[view][item["case_id"]]
            reports["joint_"+view] = q
            reports["events_"+view] = {k: sum(q[i] for i in states) for k, states in EVENT_STATES.items()}
        rows.append({"case_id": item["case_id"], "attribution": "known_finite_law", "oracle": item, "reports": reports})
    assert len(rows) == 24
    public, private = analyze_natural_rows(rows)
    public["original_joint_vectors"] = 48
    public["usable_reports"] = 48
    public["usable_report_counts"] = {k:v for k,v in public["usable_report_counts"].items() if k.startswith("joint_")}
    public["deterministically_derived_event_records"] = 48
    public["additional_elicited_event_reports"] = 0
    public["event_provenance"] = "Deterministic coarsening of each same saved joint vector, not independent event readers"
    public["same_vector_arithmetic_check"] = public.pop("independent_report_consistency")
    public["known_design_law_cmi_bits_mean"] = statistics.mean(item["cmi_bits"] for item in oracle)
    public["sampled_oracle_point_information_bits_mean"] = statistics.mean(item["oracle_realized_point_information_bits"] for item in oracle)
    return public, private


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, default=HERE.parents[2])
    parser.add_argument("--development-readers", type=Path)
    parser.add_argument("--public-output", type=Path, default=HERE / "OFFLINE_RESULTS.json")
    parser.add_argument("--private-output", type=Path)
    args = parser.parse_args()
    repo = args.repository.resolve()
    reader_root = args.development_readers or repo.parent / "reader_workspaces/v6_scope_observation_r1"
    private_output = args.private_output or repo / "private_runs/direction_correction_20261208/metrics/OFFLINE_DETAILS.json"
    inputs = Inputs()
    protocol = inputs.read(repo / "research_cluelink/multiprofile_scope_v6/protocol.json")
    dev, dev_meta = load_development(repo, reader_root, inputs)
    test, test_meta = load_confirmation(repo, inputs)
    assert not {r["qid"] for r in dev} & {r["qid"] for r in test}
    natural, natural_private = load_natural(repo, inputs)
    finite, finite_private = load_finite(repo, inputs)
    now = datetime.now(timezone.utc).isoformat()
    summary = {"schema_version": "paired_metric_vector_1", "analysis_timestamp_utc": now,
               "new_model_calls": 0, "new_paid_api_cost": 0, "frozen_inputs_modified": False,
               "point_panels": {"development": point_summary(dev, dev_meta, protocol["field_groups"]),
                                "confirmation": point_summary(test, test_meta, protocol["field_groups"])},
               "probability_reports": natural,
               "finite_joint_validation": finite,
               "excluded_from_self_full_estimation": {"V1_V5": "No matched self-only outputs; existing 960-question descriptive analysis is preserved", "method_arm_outputs": "Method comparisons do not substitute for matched exposure views"},
               "environment": {"python": platform.python_version(), "scipy": scipy.__version__},
               "source_integrity": {"files_hashed_and_rechecked": len(inputs.files), "output_receipts_verified": 24,
                                   "complete_bindings_private": True}}
    inputs.unchanged()
    private = {"analysis_timestamp_utc": now, "input_sha256": inputs.files,
               "point_rows": {"development": dev, "confirmation": test}, "natural_probability_details": natural_private,
               "finite_joint_details": finite_private}
    for path, data in ((args.public_output, summary), (private_output, private)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(mv.safe(data), ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"public_output": str(args.public_output), "private_output": str(private_output),
                      "pairs": [len(dev), len(test)], "new_model_calls": 0, "input_files": len(inputs.files)}, ensure_ascii=False))


if __name__ == "__main__": main()
