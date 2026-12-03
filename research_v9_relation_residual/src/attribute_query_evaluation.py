"""Prospective secondary probability scoring, never the original core endpoint.

Public queries and private labels are separate inputs. Every actual reader must
return a probability for every category of every frozen query. No probabilities
are inferred from old prose, and an omitted answer is an invalid execution rather
than a query silently removed from the denominator.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path


SPECIAL_VALUES = {"__OTHER__", "__NOT_APPLICABLE__"}
TRUTH_STATUSES = {"known", "missing_label"}
PUBLIC_STATUSES = {"supported", "qualified", "unobserved", "unreviewed"}


def canonical_hash(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def validate_queries(packet):
    if not packet.get("world_id") or not packet.get("archive_sha256"):
        raise ValueError("Queries must bind a frozen world and public archive")
    if not packet.get("ontology_sha256") or not packet.get("construction_receipt_sha256"):
        raise ValueError("A prospective public-domain construction receipt is required")
    queries = packet.get("queries", [])
    if not queries:
        raise ValueError("Empty query grids are not an evaluation")
    ids = set()
    cells = set()
    for q in queries:
        if q["query_id"] in ids:
            raise ValueError("Duplicate query ID")
        ids.add(q["query_id"])
        cell = (q["target_id"], q["field"], q["scope"])
        if cell in cells:
            raise ValueError("Repeated actor-field-scope query")
        cells.add(cell)
        values = q["values"]
        if len(values) < 2 or len(values) != len(set(values)):
            raise ValueError("Every domain needs at least two distinct values")
        if not all(isinstance(v, str) and v for v in values):
            raise ValueError("Domain values must be nonempty public strings")
        if "__UNKNOWN__" in values or "__UNOBSERVED__" in values:
            raise ValueError("Posterior uncertainty and unobserved evidence are not truth values")
    return {q["query_id"]: q for q in queries}


def validate_prediction(packet, prediction):
    queries = validate_queries(packet)
    if prediction.get("query_packet_sha256") != canonical_hash(packet):
        raise ValueError("Prediction belongs to another query packet")
    rows = prediction.get("probabilities", [])
    ids = [r["query_id"] for r in rows]
    if len(ids) != len(set(ids)) or set(ids) != set(queries):
        raise ValueError("Every frozen query must appear exactly once")
    result = {}
    for row in rows:
        q = queries[row["query_id"]]
        p = dict(row["p"])
        if not set(p) <= set(q["values"]):
            raise ValueError("Prediction includes a category outside the public query")
        if "default_probability" in row:
            default = row["default_probability"]
            if isinstance(default, bool) or not isinstance(default, (float, int)) or not math.isfinite(default) or not 0 <= default <= 1:
                raise ValueError("An explicitly supplied default must be a finite probability")
            # This is the actual reader's equal-per-category expression for the
            # remainder, not an evaluator-imputed belief or a dropped tail.
            p.update({v: default for v in q["values"] if v not in p})
        if set(p) != set(q["values"]):
            raise ValueError("Missing category probabilities require an explicit reader-supplied default")
        if any(isinstance(x, bool) or not isinstance(x, (float, int)) or
               not math.isfinite(x) or not 0 <= x <= 1 for x in p.values()):
            raise ValueError("Probabilities must be finite real numbers in [0,1]")
        if not math.isclose(sum(p.values()), 1.0, rel_tol=0, abs_tol=1e-8):
            raise ValueError("Probability mass must sum to one; no silent renormalization")
        result[row["query_id"]] = p
    return result


def evaluate(packet, prediction, private_labels, *, thresholds=(0.0, .5, .7, .9, .95), log_floor=1e-12):
    """Score actual distributions. Label access is confined to this evaluator.

    Proper scores concern the declared finite category partition. Correct OTHER
    or NOT_APPLICABLE predictions are not called recovered exact profile values.
    Publication support is a separate stratum and never a truth label.
    """
    queries = validate_queries(packet)
    probabilities = validate_prediction(packet, prediction)
    if not 0 < log_floor < 1:
        raise ValueError("Invalid preregistered numerical log floor")
    if private_labels.get("query_packet_sha256") != canonical_hash(packet):
        raise ValueError("Private labels belong to another frozen query packet")
    labels = private_labels.get("labels", [])
    label_ids = [r["query_id"] for r in labels]
    if len(label_ids) != len(set(label_ids)) or set(label_ids) != set(queries):
        raise ValueError("Private label ledger must retain every frozen query")
    result = []
    for label in labels:
        qid = label["query_id"]
        q = queries[qid]
        status = label["truth_status"]
        support = label["public_status"]
        if status not in TRUTH_STATUSES or support not in PUBLIC_STATUSES:
            raise ValueError("Unknown truth/public observability status")
        p = probabilities[qid]
        # Exact ties are resolved by the predeclared public domain order.
        top = max(q["values"], key=lambda value: p[value])
        row = {"query_id": qid, "field": q["field"], "truth_status": status,
               "public_status": support, "prediction": top, "confidence": p[top]}
        if status == "missing_label":
            if label.get("value") is not None:
                raise ValueError("Missing truth must not carry a fabricated category")
            row.update(correct=None, exact_value_recovered=None, brier=None, log_loss=None)
        else:
            truth = label["value"]
            if truth not in q["values"]:
                raise ValueError("Out-of-domain truth requires the prospectively declared OTHER category")
            brier = sum((p[v] - int(v == truth)) ** 2 for v in q["values"])
            row.update(correct=(top == truth),
                       exact_value_recovered=(top == truth and top not in SPECIAL_VALUES),
                       brier=brier, log_loss=-math.log(max(p[truth], log_floor)),
                       log_probability_floored=(p[truth] < log_floor),
                       true_partition=truth if truth in SPECIAL_VALUES else "named_value")
        result.append(row)

    def aggregate(rows):
        known = [r for r in rows if r["truth_status"] == "known"]
        n = len(known)
        mean = lambda key: sum(float(r[key]) for r in known) / n if n else None
        return {"query_count": len(rows), "truth_assessable_queries": n,
                "missing_truth_labels": len(rows) - n,
                "partition_accuracy": mean("correct"),
                "exact_named_value_recovery": mean("exact_value_recovered"),
                "brier": mean("brier"), "log_loss": mean("log_loss"),
                "other_truth_count": sum(r.get("true_partition") == "__OTHER__" for r in known),
                "not_applicable_truth_count": sum(r.get("true_partition") == "__NOT_APPLICABLE__" for r in known),
                "log_floor_count": sum(r.get("log_probability_floored", False) for r in known)}

    selective = []
    for threshold in thresholds:
        if not 0 <= threshold <= 1:
            raise ValueError("Selection thresholds must be frozen probabilities")
        selected = [r for r in result if r["confidence"] >= threshold]
        selective.append({"threshold": threshold, "coverage_all_queries": len(selected) / len(result),
                          **aggregate(selected)})
    fields = {f: aggregate([r for r in result if r["field"] == f])
              for f in sorted({r["field"] for r in result})}
    strata = {s: aggregate([r for r in result if r["public_status"] == s]) for s in sorted(PUBLIC_STATUSES)}
    return {"status": "secondary_probability_endpoint_not_original_core_coverage",
            "world_id": packet["world_id"], "query_packet_sha256": canonical_hash(packet),
            "prediction_sha256": canonical_hash(prediction), "private_label_sha256": canonical_hash(private_labels),
            "overall": aggregate(result), "fields": fields, "public_support_strata": strata,
            "selective": selective, "log_floor": log_floor, "brier_range": [0, 2],
            "calibration_inputs_private": result,
            "limitations": ["Category accuracy is not exact recovery when the predicted category is OTHER or NOT_APPLICABLE.",
                            "A correct probabilistic guess need not be publicly entailed.",
                            "Missing labels remain counted, but their truth scores are undefined.",
                            "This scorer cannot attest a real model execution; hashed execution receipts are required separately."]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--queries", type=Path, required=True)
    p.add_argument("--prediction", type=Path, required=True)
    p.add_argument("--private-labels", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    read = lambda path: json.loads(path.read_text())
    scored = evaluate(read(a.queries), read(a.prediction), read(a.private_labels))
    if a.output.exists():
        raise FileExistsError("Preserve the previous score artifact")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(scored, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"world_id": scored["world_id"], "status": scored["status"], "overall": scored["overall"]}))
