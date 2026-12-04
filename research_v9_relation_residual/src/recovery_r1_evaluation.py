"""NEW recovery-R1 audit join and scoring, not recovered historical helpers.

The public audit is an evaluation-only, independently authored ledger. Fit
labels contain only query ID, truth status and value. No function here produces
model probabilities, repairs an audit cell, or selects a winning policy.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import (THRESHOLDS, SPECIAL, aggregate_policies, make_queries,
                                 raw_hash, read, score, validate_v92_queries, write_new)
from corpus_audit import finalize_audit_receipt
from corpus_materialize import make_language_seal
from corpus_v92_config import SCHEMA as CORPUS_SCHEMA, VERSION as CORPUS_VERSION, public_ontology
from recovery_r1_public_audit import (ENTAILMENTS, FIELDS, public_audit_contract, validate_public_audit_cells)


JOIN_SCHEMA = "recovery-r1-truth-preserving-public-review-join-1"
JOIN_INPUT_KEYS = (
    "archive", "ontology", "queries", "construction_receipt", "registration",
    "language_seal", "target_selection", "author_receipt", "consistency_receipt",
    "public_audit_input", "public_audit_output", "public_audit_execution", "public_audit_receipt",
    "source_evaluation_labels", "source_fit_labels",
)
LEGACY_PUBLIC_MAP = {
    "exact_query_value_supported": "supported",
    "historical_or_narrower_fact_only": "qualified",
    "distributional_association_only": "qualified",
    "no_identified_public_evidence": "unobserved",
    "unresolved": "qualified",
}


def _keys(value, required, *, label):
    if not isinstance(value, dict) or set(value) != set(required):
        raise ValueError(f"{label}: exact required keys must be retained")


def _hashes(value, names):
    _keys(value, names, label="raw file commitments")
    for digest in value.values():
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("Raw commitments must be explicit SHA-256 strings")


def validate_fit_labels(queries, labels):
    """Reject extra annotations rather than stripping them on a fit boundary."""
    qmap = validate_v92_queries(queries)
    _keys(labels, ("query_packet_sha256", "labels"), label="fit label ledger")
    if labels["query_packet_sha256"] != canonical_hash(queries) or not isinstance(labels["labels"], list):
        raise ValueError("Fit labels must bind this exact complete query packet")
    seen, known = set(), 0
    for row in labels["labels"]:
        _keys(row, ("query_id", "truth_status", "value"), label="minimal fit row")
        qid = row["query_id"]
        if qid not in qmap or qid in seen:
            raise ValueError("Unknown or duplicate fit-label query")
        seen.add(qid)
        if row["truth_status"] == "known":
            if row["value"] not in qmap[qid]["values"]:
                raise ValueError("Truth cannot introduce an unregistered category")
            known += 1
        elif row["truth_status"] != "missing_label" or row["value"] is not None:
            raise ValueError("Missing truth stays missing; absence does not imply a value")
    if seen != set(qmap) or not known:
        raise ValueError("All 35 fit cells and at least one known label are required")
    return labels


def _evaluation_truth(queries, evaluation):
    if evaluation.get("query_packet_sha256") != canonical_hash(queries):
        raise ValueError("Evaluation labels bind a different query packet")
    if not isinstance(evaluation.get("labels"), list):
        raise ValueError("Evaluation labels must retain the complete label list")
    truth = {"query_packet_sha256": evaluation["query_packet_sha256"], "labels": [
        {key: row[key] for key in ("query_id", "truth_status", "value")} for row in evaluation["labels"]]}
    validate_fit_labels(queries, truth)
    return truth


def fixture_audit_receipt(audit_input, audit_output, execution):
    """Explicit test-only receipt; never accepted in the actual path."""
    if execution.get("classification") != "engineering_fixture" or execution.get("model") != "mechanical_fixture_no_auditor":
        raise ValueError("Fixture audit receipt must disclaim actual model execution")
    if execution.get("input_sha256") != canonical_hash(audit_input) or execution.get("output_sha256") != canonical_hash(audit_output):
        raise ValueError("Fixture audit artifacts changed")
    if audit_output.get("status") != "passed" or any(i["severity"] == "blocking" for i in audit_output["issues"]):
        raise ValueError("Failed fixture audit is retained, not joined as passed")
    return {"classification": "engineering_fixture", "status": "ENGINEERING_AUDIT_RECEIPT_NOT_ACTUAL",
            "archive_sha256": audit_input["archive_sha256"], "input_sha256": canonical_hash(audit_input),
            "output_sha256": canonical_hash(audit_output), "execution_receipt_sha256": canonical_hash(execution)}


def validate_r1_language_seal(archive, author_receipt, consistency_receipt, public_receipt,
                             seal, selection, registration, registration_raw_sha256):
    """Re-create the original seal core plus the exact published R1 extensions.

    The R1 corpus runner explicitly replaces the old generic schema version and
    adds registration/version commitments. These are validated fields, not
    tolerated arbitrary receipt decoration.
    """
    study_id = "relation_residual_recovery_r1"
    if registration.get("study_id") != study_id or selection.get("study_id") != study_id:
        raise ValueError("Language seal must belong to the independently registered R1 study")
    allocation = selection.get("allocation_id_private")
    matching_phases = [phase for phase, ids in registration.get("allocations", {}).items() if allocation in ids]
    if len(matching_phases) != 1 or selection.get("phase") != matching_phases[0]:
        raise ValueError("Selection allocation/phase is absent or ambiguous in the R1 registration")
    freeze_hash = selection.get("freeze_sha256")
    language_version = selection.get("language_version")
    if not isinstance(freeze_hash, str) or len(freeze_hash) != 64 or any(c not in "0123456789abcdef" for c in freeze_hash):
        raise ValueError("R1 language seal requires the exact corpus-freeze commitment")
    if not isinstance(language_version, str) or len(language_version) != 4 or not language_version.startswith("v") or not language_version[1:].isdigit():
        raise ValueError("R1 language seal requires an explicit vNNN language version")
    if selection.get("registration_raw_sha256") != registration_raw_sha256:
        raise ValueError("R1 target selection binds another registration file")
    expected = make_language_seal(archive, author_receipt, consistency_receipt, public_receipt)
    expected.update(schema_version=CORPUS_SCHEMA, corpus_version=CORPUS_VERSION, study_id=study_id,
                    allocation_id_private=allocation, language_version=language_version,
                    freeze_sha256=freeze_hash, registration_raw_sha256=registration_raw_sha256,
                    public_audit_contract_sha256=canonical_hash(public_audit_contract()))
    if expected != seal:
        raise ValueError("Language seal differs from the exact original core plus registered R1 fields")
    return expected


def join_public_review(artifacts, input_raw_sha256, *, purpose="actual"):
    """Object-level validator; file callers must compute all raw hashes freshly.

    Returns a NEW evaluation ledger, the unchanged minimal fit ledger, and a
    join receipt. Its actual path re-finalizes the original generic public audit
    and re-creates the exact language seal and public-only query construction.
    """
    if purpose not in {"actual", "engineering_fixture"}:
        raise ValueError("Explicit actual or engineering-fixture purpose required")
    _keys(artifacts, JOIN_INPUT_KEYS, label="audit join artifacts")
    _hashes(input_raw_sha256, JOIN_INPUT_KEYS)
    a = artifacts
    queries = a["queries"]
    validate_v92_queries(queries)
    if a["ontology"] != public_ontology():
        raise ValueError("Audit join cannot use private or reduced answer menus")
    check = validate_public_audit_cells(a["public_audit_input"], a["public_audit_output"])
    if a["public_audit_input"]["archive"] != a["archive"]:
        raise ValueError("Public review and query construction used different archives")
    execution = a["public_audit_execution"]
    if purpose == "actual":
        if execution.get("classification") == "engineering_fixture":
            raise ValueError("Fixture audits cannot become actual independent review")
        if any(a[name].get("classification") == "engineering_fixture" for name in ("author_receipt", "consistency_receipt")):
            raise ValueError("Fixture author or consistency receipts cannot establish an actual language seal")
        author = a["author_receipt"]
        if author.get("fork_turns") != "none" or author.get("fresh_context") is not True or author.get("completed") is not True:
            raise ValueError("R1 author receipt must retain the completed fresh-context declaration")
        if a["public_audit_input"].get("required_model") != "gpt-6.1-sol" or a["public_audit_input"].get("reasoning_effort") != "high" or a["public_audit_input"].get("fresh_context") is not True:
            raise ValueError("Actual audit input must declare fresh configured high-model execution")
        if execution.get("fork_turns") != "none" or execution.get("fresh_context") is not True or execution.get("completed") is not True:
            raise ValueError("R1 public audit requires its retained completed fresh-context execution declaration")
        core_receipt = finalize_audit_receipt(a["public_audit_input"], a["public_audit_output"], execution)
        if core_receipt != a["public_audit_receipt"]:
            raise ValueError("Public audit receipt differs from the exact original generic finalizer output")
        validate_r1_language_seal(a["archive"], a["author_receipt"], a["consistency_receipt"], core_receipt,
                                 a["language_seal"], a["target_selection"], a["registration"], input_raw_sha256["registration"])
    else:
        core_receipt = fixture_audit_receipt(a["public_audit_input"], a["public_audit_output"], execution)
        if core_receipt != a["public_audit_receipt"] or a["language_seal"].get("classification") != "engineering_fixture":
            raise ValueError("Fixture audit/seal provenance mismatch")
    if a["language_seal"].get("public_support_audit_receipt_sha256") != canonical_hash(core_receipt):
        raise ValueError("Language seal binds another public review receipt")
    for key, name in (("input_raw_sha256", "public_audit_input"), ("output_raw_sha256", "public_audit_output")):
        if key in execution and execution[key] != input_raw_sha256[name]:
            raise ValueError("Recorded audit raw-byte commitment changed")
    expected_queries, expected_construction = make_queries(
        a["archive"], a["language_seal"], a["target_selection"], a["ontology"], input_raw_sha256["registration"])
    if expected_queries != queries or expected_construction != a["construction_receipt"]:
        raise ValueError("Exact seal/selection/registration/query construction chain mismatch")
    fit = a["source_fit_labels"]
    validate_fit_labels(queries, fit)
    source = a["source_evaluation_labels"]
    if _evaluation_truth(queries, source) != fit:
        raise ValueError("Separate fit and evaluation truth ledgers disagree")
    if "public_review" in source or any("independent_public_audit" in row or row.get("public_status") != "unreviewed" for row in source["labels"]):
        raise ValueError("Join takes the original unreviewed truth ledger, never an earlier joined artifact")
    cells = {(row["actor_id"], row["field"]): row for row in a["public_audit_output"]["annotations"]["attribute_cells"]}
    query_map = {q["query_id"]: q for q in queries["queries"]}
    evaluation = copy.deepcopy(source)
    for row in evaluation["labels"]:
        q = query_map[row["query_id"]]
        cell = cells[(q["target_id"], q["field"])]
        row["public_status"] = LEGACY_PUBLIC_MAP[cell["query_entailment"]]
        row["independent_public_audit"] = copy.deepcopy(cell)
    if _evaluation_truth(queries, evaluation) != fit:
        raise AssertionError("Audit joining must never change truth")
    evaluation["public_review"] = {
        "schema_version": JOIN_SCHEMA, "purpose": purpose,
        "status": "FULL_350_INDEPENDENT_REVIEW_JOINED" if purpose == "actual" else "ENGINEERING_FIXTURE_JOIN_NOT_INDEPENDENT_MODEL_REVIEW",
        "input_raw_sha256": dict(input_raw_sha256),
        "language_seal_sha256": canonical_hash(a["language_seal"]),
        "public_audit_receipt_sha256": canonical_hash(core_receipt),
        "source_evaluation_labels_sha256": canonical_hash(source),
        "minimal_fit_labels_sha256": canonical_hash(fit),
        "mechanical_check": check, "truth_changed": False,
        "audit_annotations_are_predictor_inputs": False,
        "public_entailment_is_proof_of_truth": False,
        "exhaustive_observability_or_human_validation_claimed": False,
    }
    receipt = {"schema_version": JOIN_SCHEMA, "purpose": purpose,
               "status": "NEW_TRUTH_PRESERVING_EVALUATION_COPY",
               "input_raw_sha256": dict(input_raw_sha256),
               "query_packet_sha256": canonical_hash(queries),
               "evaluation_labels_sha256": canonical_hash(evaluation),
               "fit_labels_sha256": canonical_hash(fit),
               "truth_changed": False, "source_artifacts_modified": False,
               "public_cells_checked": 350, "query_cells_joined": 35,
               "source_is_new_recovery_implementation": True}
    return evaluation, copy.deepcopy(fit), receipt


def load_join_inputs(paths):
    _keys(paths, JOIN_INPUT_KEYS, label="join input paths")
    resolved = [Path(value).resolve() for value in paths.values()]
    if len(resolved) != len(set(resolved)):
        raise ValueError("Every join role needs a distinct retained artifact path")
    return ({name: read(path) for name, path in paths.items()},
            {name: raw_hash(path) for name, path in paths.items()})


def join_files(paths, output_dir):
    """Actual join CLI/API; every failed attempt gets a new retained directory."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=False)
    out.chmod(0o700)
    write_new(out / "attempt.json", {"classification": "PRIVATE_EVALUATION_ONLY_NEVER_PREDICTOR_INPUT",
                                    "input_paths": {k: str(v) for k, v in paths.items()}})
    try:
        artifacts, hashes = load_join_inputs(paths)
        evaluation, fit, receipt = join_public_review(artifacts, hashes)
        for name, value in (("evaluation_labels.json", evaluation), ("fit_labels.json", fit), ("join_receipt.json", receipt)):
            write_new(out / name, value)
            (out / name).chmod(0o600)
        return receipt
    except Exception as exc:
        write_new(out / "FAILED.json", {"status": "FAILED_JOIN_ATTEMPT_PRESERVED", "error_type": type(exc).__name__,
                                       "error": str(exc), "sources_modified": False})
        raise


def _policy(cells, threshold):
    known = [r for r in cells if r["truth_status"] == "known"]
    emitted = [r for r in known if r["confidence"] >= threshold and r["prediction"] not in SPECIAL]
    unknown = [r for r in cells if r["truth_status"] == "missing_label" and r["confidence"] >= threshold and r["prediction"] not in SPECIAL]
    correct = sum(r["correct"] for r in emitted)
    n, u = len(emitted), len(unknown)
    return {"threshold": threshold, "truth_assessable_grid": len(known), "named_emissions": n,
            "correct_named_emissions": correct, "incorrect_named_emissions": n - correct,
            "named_value_recovery": correct / len(known) if known else None,
            "known_label_named_value_precision": correct / n if n else None,
            "named_value_precision": correct / n if n and not u else None,
            "all_named_emissions": n + u,
            "all_emission_precision_bounds": [correct / (n + u), (correct + u) / (n + u)] if n + u else None,
            "missing_label_named_emissions": u}


def _cell_summary(cells):
    known = [r for r in cells if r["truth_status"] == "known"]
    fields = [[r for r in known if r["field"] == f] for f in FIELDS]
    observed = [rows for rows in fields if rows]
    avg = lambda key: sum(sum(r[key] for r in rows) / len(rows) for rows in observed) / len(observed) if observed else None
    return {"query_count": len(cells), "truth_assessable_queries": len(known),
            "missing_truth_labels": len(cells) - len(known),
            "partition_accuracy": sum(r["correct"] for r in known) / len(known) if known else None,
            "equal_field_brier": avg("brier"), "equal_field_log_loss": avg("log_loss"),
            "policies": [_policy(cells, threshold) for threshold in THRESHOLDS]}


def score_with_independent_audit(queries, prediction, evaluation):
    report = score(queries, prediction, evaluation)
    review = evaluation.get("public_review")
    if review is None:
        report["independent_public_observability"] = {"available": False, "status": "NO_JOINED_INDEPENDENT_AUDIT", "strata": None}
        return report
    if review.get("schema_version") != JOIN_SCHEMA or review.get("mechanical_check", {}).get("cells") != 350:
        raise ValueError("Independent observability requires the full-cell bound join")
    qmap = {q["query_id"]: q for q in queries["queries"]}
    strata = {}
    for row in evaluation["labels"]:
        audit = row.get("independent_public_audit", {})
        q = qmap[row["query_id"]]
        if audit.get("actor_id") != q["target_id"] or audit.get("field") != q["field"] or audit.get("query_entailment") not in ENTAILMENTS:
            raise ValueError("Joined independent audit cell does not bind its query")
        if row["public_status"] != LEGACY_PUBLIC_MAP[audit["query_entailment"]]:
            raise ValueError("Legacy/public five-way mapping was changed")
        strata[row["query_id"]] = audit["query_entailment"]
    report["independent_public_observability"] = {
        "available": True, "purpose": review["purpose"],
        "strata": {value: _cell_summary([r for r in report["cells_private"] if strata[r["query_id"]] == value]) for value in ENTAILMENTS},
        "unresolved_remains_separate": True, "audit_is_exhaustive_observability_proof": False}
    for row in report["cells_private"]:
        row["independent_query_entailment"] = strata[row["query_id"]]
    return report


def top1_changes(baseline_report, method_report):
    old = {r["query_id"]: r for r in baseline_report["cells_private"]}
    new = {r["query_id"]: r for r in method_report["cells_private"]}
    if set(old) != set(new) or baseline_report["query_packet_sha256"] != method_report["query_packet_sha256"]:
        raise ValueError("Top-1 repairs/breakages require the same fixed query grid")
    rows = []
    for qid, before in old.items():
        after = new[qid]
        changed = before["prediction"] != after["prediction"]
        if before["truth_status"] != after["truth_status"]:
            raise ValueError("Comparison cannot change truth availability")
        if before["truth_status"] == "missing_label":
            kind = "missing_truth_changed" if changed else "missing_truth_unchanged"
        elif before["correct"] and not after["correct"]:
            kind = "broken"
        elif not before["correct"] and after["correct"]:
            kind = "repaired"
        elif before["correct"]:
            kind = "unchanged_correct"
        else:
            kind = "changed_still_wrong" if changed else "unchanged_wrong"
        rows.append({"query_id": qid, "field": before["field"], "change": kind,
                     "independent_query_entailment": before.get("independent_query_entailment"),
                     "baseline_prediction": before["prediction"], "method_prediction": after["prediction"]})
    kinds = ("repaired", "broken", "changed_still_wrong", "unchanged_correct", "unchanged_wrong",
             "missing_truth_changed", "missing_truth_unchanged")
    counts = lambda subset: {kind: sum(r["change"] == kind for r in subset) for kind in kinds}
    return {"counts": counts(rows), "net_repaired_minus_broken": sum(r["change"] == "repaired" for r in rows) - sum(r["change"] == "broken" for r in rows),
            "fields": {f: counts([r for r in rows if r["field"] == f]) for f in FIELDS},
            "independent_public_observability": {v: counts([r for r in rows if r["independent_query_entailment"] == v]) for v in ENTAILMENTS},
            "cells_private": rows}


def aggregate_score_reports(reports):
    if not reports or len({r["world_id"] for r in reports}) != len(reports):
        raise ValueError("Aggregation requires distinct declared held-out worlds")
    metrics = ("equal_field_brier", "equal_field_log_loss", "partition_accuracy")
    result = {"worlds": len(reports), "world_ids": [r["world_id"] for r in reports],
              **{"macro_world_" + key: sum(r[key] for r in reports) / len(reports) for key in metrics},
              "policies": [{"threshold": t, **aggregate_policies([next(p for p in r["policies"] if p["threshold"] == t) for r in reports])} for t in THRESHOLDS]}
    if not all(r["independent_public_observability"]["available"] for r in reports):
        result["independent_public_observability"] = {"available": False, "strata": None}
        return result
    strata = {}
    for key in ENTAILMENTS:
        summaries = [r["independent_public_observability"]["strata"][key] for r in reports]
        assessable = [r for r in summaries if r["truth_assessable_queries"]]
        policies = []
        for t in THRESHOLDS:
            rows = [next(p for p in s["policies"] if p["threshold"] == t) for s in summaries]
            n, c, u = (sum(r[k] for r in rows) for k in ("named_emissions", "correct_named_emissions", "missing_label_named_emissions"))
            recovery = [r["named_value_recovery"] for r in rows if r["named_value_recovery"] is not None]
            policies.append({"threshold": t, "worlds_with_truth_assessable_stratum": len(recovery),
                             "macro_world_recovery": sum(recovery) / len(recovery) if recovery else None,
                             "pooled_named_precision": c / n if n and not u else None,
                             "pooled_known_label_named_precision": c / n if n else None,
                             "named_emissions": n, "correct_named_emissions": c, "missing_label_named_emissions": u,
                             "all_named_emissions": n + u,
                             "all_emission_precision_bounds": [c / (n + u), (c + u) / (n + u)] if n + u else None})
        strata[key] = {"query_count": sum(r["query_count"] for r in summaries),
                       "truth_assessable_queries": sum(r["truth_assessable_queries"] for r in summaries),
                       "worlds_with_truth_assessable_stratum": len(assessable),
                       **{"macro_world_" + metric: sum(r[metric] for r in assessable) / len(assessable) if assessable else None for metric in metrics},
                       "policies": policies}
    result["independent_public_observability"] = {"available": True, "strata": strata}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-paths", type=Path, required=True, help="JSON exact JOIN_INPUT_KEYS -> retained file path mapping")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    mapping = read(args.input_paths)
    paths = {key: str(args.input_paths.parent / value) if not Path(value).is_absolute() else value for key, value in mapping.items()}
    result = join_files(paths, args.output_dir)
    print(json.dumps({"status": result["status"], "public_cells_checked": result["public_cells_checked"]}))


if __name__ == "__main__":
    main()
