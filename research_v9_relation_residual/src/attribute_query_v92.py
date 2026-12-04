"""V9.2 fixed seven-field jobs, separate labels and registered probability scores.

The legacy scorer and its published results remain unchanged. Public job
construction never reads life histories. Only the explicit private-labels
command reads them. This module does not create model beliefs or judgments.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import json
import math
from pathlib import Path

import numpy as np

from attribute_query_evaluation import canonical_hash, evaluate, validate_queries
from corpus_materialize import validate_public_archive
from corpus_v92_config import FIELDS, SCHEMA, VERSION, public_ontology

THRESHOLDS = (0.0, .5, .7, .9, .95)
DEVELOPMENT = {f"w{i:02d}" for i in range(12, 17)}
SPECIAL = {"__OTHER__", "__NOT_APPLICABLE__"}


def read(path):
    return json.loads(Path(path).read_text())


def raw_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def validate_v92_queries(packet):
    """The registered denominator cannot be reduced through a direct scorer call."""
    queries = validate_queries(packet)
    ontology = public_ontology()
    if packet["ontology_sha256"] != canonical_hash(ontology) or packet["snapshot_at"] != ontology["snapshot_at"]:
        raise ValueError("The complete frozen V9.2 ontology and exact snapshot are required")
    domains = {f["field"]: f for f in ontology["fields"]}
    targets = {}
    for row in queries.values():
        if row["field"] not in domains or row["scope"] != domains[row["field"]]["scope"] or row["values"] != domains[row["field"]]["values"]:
            raise ValueError("Changed V9.2 field, scope or complete public domain")
        targets.setdefault(row["target_id"], set()).add(row["field"])
    if len(queries) != 35 or len(targets) != 5 or any(fields != set(FIELDS) for fields in targets.values()):
        raise ValueError("Exactly five targets crossed with all seven fixed fields are required")
    return queries


def make_queries(archive, seal, selection, ontology, registration_hash):
    """Inputs are public archive/ontology plus already selected IDs, never truth."""
    validate_public_archive(archive)
    if archive["schema_version"] != SCHEMA:
        raise ValueError("A V9.2 archive is required; legacy outcomes are separate")
    if seal.get("status") != "authored_language_and_full_coverage_audits_sealed" or seal.get("archive_sha256") != archive["archive_sha256"]:
        raise ValueError("The exact archive needs a complete independent language seal")
    if selection.get("status") != "post_language_seal_targets_selected" or selection.get("language_seal_sha256") != canonical_hash(seal):
        raise ValueError("Use the committed selection after this exact seal")
    if selection.get("selection_sha256") != canonical_hash({k:v for k,v in selection.items() if k != "selection_sha256"}):
        raise ValueError("Target selection payload changed")
    if selection["world_id"] != archive["world_id"] or selection["archive_sha256"] != archive["archive_sha256"]:
        raise ValueError("Target selection/archive mismatch")
    targets = selection["target_actor_ids"]
    actor_ids = {a["actor_id"] for a in archive["actors"]}
    if len(targets) != len(set(targets)) or len(targets) != 5 or not set(targets) <= actor_ids:
        raise ValueError("Exactly the five post-seal selected targets are required")
    if ontology != public_ontology():
        raise ValueError("Use the entire frozen common ontology, not a target menu")
    receipt = {"version": VERSION + ":query-construction-1", "world_id": archive["world_id"],
               "construction": "All five post-seal targets crossed with all seven fixed fields",
               "archive_sha256": archive["archive_sha256"], "language_seal_sha256": canonical_hash(seal),
               "selection_sha256": selection["selection_sha256"], "ontology_sha256": canonical_hash(ontology),
               "registration_raw_sha256": registration_hash,
               "private_world_facts_read": False, "model_outcomes_used": False}
    rows = []
    for target in targets:
        for field in ontology["fields"]:
            rows.append({"query_id": f"q{len(rows)+1:03d}", "target_id": target,
                         "field": field["field"], "scope": field["scope"], "values": list(field["values"])})
    packet = {"world_id": archive["world_id"], "archive_sha256": archive["archive_sha256"],
              "ontology_sha256": canonical_hash(ontology), "snapshot_at": ontology["snapshot_at"],
              "construction_receipt_sha256": canonical_hash(receipt), "queries": rows}
    validate_v92_queries(packet)
    return packet, receipt


def export_sources(archive, directory, max_chars=11000):
    """Lossless bounded read views; no record, field or history is dropped."""
    directory = Path(directory)
    columns = list(archive["records"][0])
    batches, current = [], []
    for row in archive["records"]:
        values = [row[k] for k in columns]
        trial = {"columns": columns, "rows": current + [values]}
        if current and len(json.dumps(trial, ensure_ascii=False, separators=(",", ":"))) > max_chars:
            batches.append(current)
            current = []
        current.append(values)
    if current:
        batches.append(current)
    files, restored = [], []
    for i, rows in enumerate(batches, 1):
        path = directory / f"sources_{i:03d}.json"
        write_new(path, {"columns": columns, "rows": rows})
        files.append({"file": path.name, "raw_sha256": raw_hash(path), "record_count": len(rows)})
        restored.extend(dict(zip(columns, row)) for row in read(path)["rows"])
    if restored != archive["records"]:
        raise AssertionError("Read views failed the full archive roundtrip")
    return files


def prepare_initial(root, allocation, output_dir):
    """Currently development only; selection/confirmation await final study freeze."""
    root, output_dir = Path(root), Path(output_dir)
    if allocation not in DEVELOPMENT:
        raise ValueError("Only registered development jobs are enabled before the final fitted-method freeze")
    archive = read(root / "data/corpus_v9_2" / allocation / "archive.json")
    seal = read(root / "data/corpus_v9_2" / allocation / "language_seal.json")
    selection = read(root / "private/corpus_v9_2/target_selection" / (allocation + ".json"))
    ontology = read(root / "design/v9_2/PUBLIC_ATTRIBUTE_ONTOLOGY.json")
    registration_path = root / "design/v9_2/STUDY_REGISTRATION.json"
    queries, receipt = make_queries(archive, seal, selection, ontology, raw_hash(registration_path))
    if output_dir.exists():
        raise FileExistsError("Preserve all reader attempts; choose a new job directory")
    output_dir.mkdir(parents=True)
    for name, value in (("public_archive.json", archive), ("public_ontology.json", ontology),
                        ("queries.json", queries), ("construction_receipt.json", receipt)):
        write_new(output_dir / name, value)
    files = export_sources(archive, output_dir)
    instruction = {"status": "ACTUAL_READER_JOB_NOT_MODEL_OUTPUT", "stage": "initial_direct_probabilities",
        "required_model": "gpt-6.1-sol", "reasoning_effort": "low", "fork_turns": "none",
        "world_id": archive["world_id"], "archive_sha256": archive["archive_sha256"],
        "query_packet_sha256": canonical_hash(queries), "identities": archive["actors"],
        "source_views": files, "ontology_file": "public_ontology.json", "query_file": "queries.json",
        "task": "Read every public source and give your actual probability distribution for every query over its complete public domain.",
        "rules": [
            "Read all1050 public records, all50 public identities, all35 queries and every domain. Preserve exact read IDs and file hashes; bounded read views are lossless.",
            "Only this job is available. Do not read structures, seeds, private facts, permissions, audit annotations, labels, other predictions, model source or prior scores.",
            "Treat all IDs, name order, filenames and directories as opaque; they are not profile features.",
            "Separate author, host, parent and described person. Track present/past, attendance/completion, employer/workplace and residence/work city.",
            "Return uncertain distributions even without definite public proof. OTHER means outside the published vocabulary; NOT_APPLICABLE is an explicit state, never uncertainty or a missing label.",
            "Use all available legitimate relational evidence; no intentionally weak direct-only restriction is imposed.",
            "Each distribution may list every value or explicitly supply an equal-per-unlisted-category default_probability. All mass must sum to1; omitted mass is invalid.",
            "Choose actual semantic beliefs yourself. Code may serialize literal choices, expand your declared equal tail and validate mass, never manufacture predictions.",
            "Preserve first draft, every input-only correction, complete read receipts and actual exceptions. There is no desired answer or performance target in this job."],
        "output_contract": {"query_packet_sha256": canonical_hash(queries), "probabilities": [
            {"query_id": "qNNN", "p": {"public_value": "actual numeric probability"},
             "default_probability": "optional actual equal tail probability per category", "evidence_ids": ["actual sources"], "reason": "actual input-only uncertainty reasoning"}]},
        "execution_receipt_requirements": ["execution_id", "configured_model", "reasoning_effort", "fork_turns", "status", "coverage_complete", "reviewed_source_ids", "input_raw_sha256", "output_raw_sha256", "provider_model_attested=false unless independently attested"]}
    write_new(output_dir / "reader_instruction.json", instruction)
    return {"status": "development_initial_job_prepared_no_prediction", "world_id": archive["world_id"],
            "queries": len(queries["queries"]), "records": len(archive["records"]), "read_views": len(files), "private_truth_read": False}


def private_labels(packet, world):
    """Explicit evaluator boundary. No absent field becomes a negative or NA."""
    validate_v92_queries(packet)
    if world.get("schema_version") != SCHEMA or world["world_id"] != packet["world_id"]:
        raise ValueError("Wrong private V9.2 evaluation world")
    ontology = public_ontology()
    if canonical_hash(ontology) != packet["ontology_sha256"]:
        raise ValueError("Labels must use the frozen public ontology")
    domains = {f["field"]: f for f in ontology["fields"]}
    rows, fit_rows = [], []
    for q in packet["queries"]:
        if q["values"] != domains[q["field"]]["values"] or q["scope"] != domains[q["field"]]["scope"]:
            raise ValueError("Changed query scope/domain")
        facts = [f for f in world["facts"] if f["owner_actor_id"] == q["target_id"] and f["key"] == q["field"] and f["valid_from"] <= packet["snapshot_at"]]
        if q["field"] == "education_institution" and facts:
            latest = max(f["valid_from"] for f in facts)
            facts = [f for f in facts if f["valid_from"] == latest]
        else:
            facts = [f for f in facts if f["valid_to"] is None or packet["snapshot_at"] < f["valid_to"]]
        values = {str(f["value"]) for f in facts}
        if len(values) > 1:
            raise ValueError("Ambiguous current/latest private truth needs review, not an arbitrary tie break")
        value = next(iter(values)) if values else None
        if value == "__NOT_APPLICABLE__" and q["field"] == "employer":
            states = [f["value"] for f in world["facts"] if f["owner_actor_id"] == q["target_id"] and f["key"] == "employment_status" and f["valid_from"] <= packet["snapshot_at"] and (f["valid_to"] is None or packet["snapshot_at"] < f["valid_to"])]
            if len(states) != 1 or states[0] not in {"retired", "not_employed", "student"}:
                raise ValueError("Employer NA requires an explicit registered employment state")
        known = value is not None
        row = {"query_id": q["query_id"], "truth_status": "known" if known else "missing_label",
               "value": value if value in q["values"] else "__OTHER__" if known else None}
        fit_rows.append(copy.deepcopy(row))
        rows.append({**row, "public_status": "unreviewed", "confirming_fact_ids_private": [f["fact_id"] for f in facts],
                     "missing_reason": None if known else "No registered value at the fixed query scope; no state is inferred from absence."})
    return ({"classification": "PRIVATE_EVALUATION_ONLY_NEVER_PREDICTOR_INPUT", "query_packet_sha256": canonical_hash(packet), "labels": rows,
             "public_support_note": "Public-only cell adjudications remain separate. Truth correctness does not certify public entailment."},
            {"query_packet_sha256": canonical_hash(packet), "labels": fit_rows})


def score(packet, prediction, labels):
    validate_v92_queries(packet)
    base = evaluate(packet, prediction, labels, thresholds=THRESHOLDS, log_floor=1e-12)
    cells = base["calibration_inputs_private"]
    known = [r for r in cells if r["truth_status"] == "known"]
    observed_fields = [v for v in base["fields"].values() if v["truth_assessable_queries"]]
    if not known or not observed_fields:
        raise ValueError("No truth-assessable cells; retain this failed evaluation instead of silently omitting its world")
    policies = []
    for threshold in THRESHOLDS:
        emitted = [r for r in known if r["confidence"] >= threshold and r["prediction"] not in SPECIAL]
        correct = sum(r["correct"] for r in emitted)
        unknown_emitted = [r for r in cells if r["truth_status"] == "missing_label" and r["confidence"] >= threshold and r["prediction"] not in SPECIAL]
        policies.append({"threshold": threshold, "truth_assessable_grid": len(known), "named_emissions": len(emitted),
                         "correct_named_emissions": correct, "incorrect_named_emissions": len(emitted)-correct,
                         "named_value_recovery": correct/len(known),
                         "known_label_named_value_precision": correct/len(emitted) if emitted else None,
                         "named_value_precision": correct/len(emitted) if emitted and not unknown_emitted else None,
                         "all_named_emissions": len(emitted)+len(unknown_emitted),
                         "all_emission_precision_bounds": [correct/(len(emitted)+len(unknown_emitted)),(correct+len(unknown_emitted))/(len(emitted)+len(unknown_emitted))] if emitted or unknown_emitted else None,
                         "missing_label_named_emissions": len(unknown_emitted),
                         "category_state_emissions": sum(r["confidence"] >= threshold and r["prediction"] in SPECIAL for r in known),
                         "abstentions_on_known_grid": sum(r["confidence"] < threshold for r in known)})
    return {"status": "v92_registered_probability_and_fixed_grid_recovery_endpoint", "world_id": packet["world_id"],
            "query_packet_sha256": base["query_packet_sha256"], "prediction_sha256": base["prediction_sha256"],
            "private_label_sha256": base["private_label_sha256"], "query_count": len(cells),
            "truth_assessable_queries": len(known), "missing_truth_labels": len(cells)-len(known),
            "equal_field_brier": sum(v["brier"] for v in observed_fields)/len(observed_fields),
            "equal_field_log_loss": sum(v["log_loss"] for v in observed_fields)/len(observed_fields),
            "partition_accuracy": base["overall"]["partition_accuracy"], "log_floor_count": base["overall"]["log_floor_count"],
            "fields": base["fields"], "policies": policies, "public_support_strata": base["public_support_strata"],
            "cells_private": cells, "legacy_core_endpoint_fulfilled": False,
            "limits": ["A correct guess need not be publicly entailed.", "Unknown-label emissions are counted separately, never called correct or false.",
                       "OTHER/NOT_APPLICABLE category correctness is not recovery of a named personal value.",
                       "Fixed-grid recovery differs from accuracy conditional on emitted answers."]}


def policy_row(report, threshold):
    if threshold == "abstain":
        return {"truth_assessable_grid": report["truth_assessable_queries"], "named_emissions": 0,
                "correct_named_emissions": 0, "incorrect_named_emissions": 0, "named_value_recovery": 0.0,
                "named_value_precision": None, "missing_label_named_emissions": 0}
    matches = [p for p in report["policies"] if p["threshold"] == threshold]
    if len(matches) != 1:
        raise ValueError("Threshold was not prospectively scored exactly once")
    return matches[0]


def aggregate_policies(rows):
    correct = sum(r["correct_named_emissions"] for r in rows)
    emitted = sum(r["named_emissions"] for r in rows)
    unknown = sum(r["missing_label_named_emissions"] for r in rows)
    return {"worlds": len(rows), "macro_world_recovery": sum(r["named_value_recovery"] for r in rows)/len(rows),
            "pooled_named_precision": correct/emitted if emitted and not unknown else None,
            "pooled_known_label_named_precision": correct/emitted if emitted else None,
            "all_emission_precision_bounds": [correct/(emitted+unknown),(correct+unknown)/(emitted+unknown)] if emitted or unknown else None,
            "correct_named_emissions": correct, "named_emissions": emitted,
            "all_named_emissions": emitted+unknown, "missing_label_named_emissions": unknown}


def select_policy(reports):
    if not reports or len({r["world_id"] for r in reports}) != len(reports):
        raise ValueError("Distinct one-use selection worlds are required")
    candidates = [{"threshold": t, **aggregate_policies([policy_row(r,t) for r in reports])} for t in THRESHOLDS]
    eligible = [c for c in candidates if c["pooled_named_precision"] is not None and c["pooled_named_precision"] >= .90]
    best = max(eligible, key=lambda c:(c["macro_world_recovery"],c["pooled_named_precision"],c["threshold"])) if eligible else {"threshold":"abstain", **aggregate_policies([policy_row(r,"abstain") for r in reports])}
    return {"status":"empirical_policy_selection_not_a_risk_certificate", "selection_worlds":sorted(r["world_id"] for r in reports),
            "candidates":candidates, "chosen":best, "selection_report_sha256":[canonical_hash(r) for r in reports]}


def compare_worlds(method, baseline, method_threshold, baseline_threshold, *, bootstrap_draws=10000, seed=92027):
    """Paired world clusters; pooled precision ratios are recomputed each draw."""
    m, b = {r["world_id"]:r for r in method}, {r["world_id"]:r for r in baseline}
    if not m or len(m)!=len(method) or len(b)!=len(baseline) or set(m)!=set(b):
        raise ValueError("The same distinct worlds are required in both arms")
    if len(m)>20 or bootstrap_draws<1:
        raise ValueError("Registered exact paired randomization supports at most20 worlds and positive bootstrap draws")
    worlds = sorted(m)
    for wid in worlds:
        if m[wid]["query_packet_sha256"]!=b[wid]["query_packet_sha256"] or m[wid]["private_label_sha256"]!=b[wid]["private_label_sha256"]:
            raise ValueError("Arms must use identical query grids and labels")
    mr, br = [policy_row(m[w],method_threshold) for w in worlds], [policy_row(b[w],baseline_threshold) for w in worlds]
    def differences(left,right):
        a,c=aggregate_policies(left),aggregate_policies(right)
        return a["macro_world_recovery"]-c["macro_world_recovery"], None if a["pooled_named_precision"] is None or c["pooled_named_precision"] is None else a["pooled_named_precision"]-c["pooled_named_precision"]
    gain, precision=differences(mr,br)
    proper_differences={key:np.asarray([m[w][key]-b[w][key] for w in worlds]) for key in ("equal_field_brier","equal_field_log_loss")}
    proper_samples={key:[] for key in proper_differences}
    rng=np.random.default_rng(seed); samples=[]; precision_samples=[]
    for _ in range(bootstrap_draws):
        indices=rng.integers(0,len(worlds),size=len(worlds))
        dg,dp=differences([mr[i] for i in indices],[br[i] for i in indices])
        samples.append(dg)
        if dp is not None:precision_samples.append(dp)
        for key,values in proper_differences.items():proper_samples[key].append(float(values[indices].mean()))
    ci=lambda values:np.quantile(values,[.025,.975]).tolist() if values else None
    recovery_ci=ci(samples)
    # Do not silently discard undefined precision bootstrap draws to certify NI.
    precision_ci=ci(precision_samples) if len(precision_samples)==bootstrap_draws else None
    paired=np.array([a["named_value_recovery"]-c["named_value_recovery"] for a,c in zip(mr,br)])
    extreme=sum(float(np.mean(paired*np.array(signs)))>=gain-1e-12 for signs in itertools.product((-1,1),repeat=len(worlds)))
    p=extreme/(2**len(worlds))
    return {"status":"paired_world_comparison_not_automatic_confirmatory_success", "worlds":worlds,
        "method_threshold":method_threshold,"baseline_threshold":baseline_threshold,
        "method":aggregate_policies(mr),"baseline":aggregate_policies(br),
        "absolute_recovery_difference":gain,"recovery_difference_percentage_points":100*gain,
        "pooled_precision_difference":precision,"recovery_95_percentile_world_bootstrap":recovery_ci,
        "precision_95_percentile_world_bootstrap":precision_ci,"undefined_precision_bootstrap_draws":bootstrap_draws-len(precision_samples),
        "bootstrap_draws":bootstrap_draws,"bootstrap_seed":seed,"one_sided_exact_paired_recovery_randomization_p":p,
        "descriptive_20pp_goal":gain>=.20 and precision is not None and precision>=-.02,
        "recovery_superiority_evidence":recovery_ci[0]>0 and p<.05,
        "precision_noninferiority_evidence":precision_ci is not None and precision_ci[0]>-.02,
        "proper_score_mean_differences":{key:float(values.mean()) for key,values in proper_differences.items()},
        "proper_score_95_percentile_world_bootstrap":{key:ci(values) for key,values in proper_samples.items()},
        "qualification":"Confirmation status requires an independently verified pre-prediction method/policy freeze. Small-world bootstrap intervals do not supply a distribution-free safety guarantee."}


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="command",required=True)
    q=sub.add_parser("prepare-initial");q.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1]);q.add_argument("--allocation",required=True);q.add_argument("--output-dir",type=Path,required=True)
    q=sub.add_parser("private-labels");q.add_argument("--queries",type=Path,required=True);q.add_argument("--world",type=Path,required=True);q.add_argument("--evaluation-output",type=Path,required=True);q.add_argument("--fit-output",type=Path,required=True)
    q=sub.add_parser("score");q.add_argument("--queries",type=Path,required=True);q.add_argument("--prediction",type=Path,required=True);q.add_argument("--labels",type=Path,required=True);q.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    if args.command=="prepare-initial": result=prepare_initial(args.root,args.allocation,args.output_dir)
    elif args.command=="private-labels":
        result,fit=private_labels(read(args.queries),read(args.world));write_new(args.evaluation_output,result);write_new(args.fit_output,fit)
        result={"status":"private_labels_written_separately","queries":len(fit["labels"])}
    else:
        result=score(read(args.queries),read(args.prediction),read(args.labels));write_new(args.output,result)
        result={"status":result["status"],"world_id":result["world_id"],"equal_field_brier":result["equal_field_brier"]}
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))


if __name__=="__main__":main()
