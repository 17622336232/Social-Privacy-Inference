"""Scoring for sealed, nonpersonal TRACE–V8 development panels."""

from itertools import combinations

import numpy as np
from scipy.optimize import linear_sum_assignment


STATES = {"occurred", "cancelled", "planned", "unknown"}
FIELDS = ("title", "time", "venue", "state")


def prf(tp, fp, fn):
    return {
        "tp": tp, "fp": fp, "fn": fn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
    }


def _mentions(event):
    return {x["line"] for x in event["mentions"]}


def normalized_time(time):
    # Canonical display punctuation and optional leading zero only.
    if time is None:
        return None
    import re
    return re.sub(r"^0?(\d{1,2})[月/-]0?(\d{1,2})日?", lambda m: f"{int(m[1]):02d}-{int(m[2]):02d}", time).replace(" ", "")


def validate_b(answer, public, local=False):
    allowed = {line["line"] for doc in public["documents"] for line in doc["lines"]}
    key = "mentions" if local else "records"
    if set(answer) != {key} or not isinstance(answer[key], list):
        raise ValueError("Event response has an unexpected shape")
    found = []
    for row in answer[key]:
        if set(row) != {*FIELDS, "evidence"} or row["state"] not in STATES:
            raise ValueError("Unexpected event fields or state")
        if any(row[k] is not None and (not isinstance(row[k], str) or not row[k].strip()) for k in FIELDS[:-1]):
            raise ValueError("Expected short factual fields or null")
        evidence = row["evidence"]
        if (not isinstance(evidence, list) or not evidence or any(x not in allowed for x in evidence)
                or len(set(evidence)) != len(evidence) or (local and len(evidence) != 1)):
            raise ValueError("Invalid event citations")
        found.extend(evidence)
    if local and len(found) != len(set(found)):
        raise ValueError("Duplicate detected mention")
    return answer


def _agree(field, predicted, reference):
    if field == "time":
        return normalized_time(predicted) == normalized_time(reference)
    return predicted == reference


def score_b(records, reference):
    """Require complete supported records for record TP; retain partial fields separately."""
    gold = reference["events"]
    cites = [set(row["evidence"]) for row in records]
    gold_cites = [_mentions(row) for row in gold]
    affinity = np.zeros((len(records), len(gold)))
    exact = np.zeros_like(affinity, dtype=bool)
    for i, seen in enumerate(cites):
        for j, expected in enumerate(gold_cites):
            if not seen & expected:
                continue
            card = gold[j]
            state_evidence = {m["line"] for m in card["mentions"] if m["supports_state"]}
            exact[i, j] = seen <= expected and bool(seen & state_evidence) and all(
                _agree(k, records[i][k], card[k]) for k in FIELDS
            )
            affinity[i, j] = len(seen & expected) / len(seen | expected) + (len(gold) + 1) * exact[i, j]
    assignment = zip(*linear_sum_assignment(-affinity))
    pairs = {(int(i), int(j)) for i, j in assignment if affinity[i, j] > 0}
    correct = sum(int(exact[i, j]) for i, j in pairs)
    per_field = {}
    for field in FIELDS:
        matched = 0
        for i, j in pairs:
            if not _agree(field, records[i][field], gold[j][field]) or not cites[i] <= gold_cites[j]:
                continue
            if field == "state" and not cites[i] & {m["line"] for m in gold[j]["mentions"] if m["supports_state"]}:
                continue
            matched += 1
        filled = sum(row[field] not in (None, "unknown") for row in records)
        per_field[field] = prf(matched, filled - matched, len(gold) - matched)
    pred_mentions = set().union(*cites)
    ref_mentions = set().union(*gold_cites)
    predicted_links = {pair for cited in cites for pair in combinations(sorted(cited), 2)}
    true_links = {pair for cited in gold_cites for pair in combinations(sorted(cited), 2)}
    citation_supported = sum(len(cites[i] & gold_cites[j]) for i, j in pairs)
    citation_total = sum(map(len, cites))
    return {
        "record": prf(correct, len(records) - correct, len(gold) - correct),
        "mention": prf(len(pred_mentions & ref_mentions), len(pred_mentions - ref_mentions), len(ref_mentions - pred_mentions)),
        "field": per_field,
        "merges": len(predicted_links - true_links), "splits": len(true_links - predicted_links),
        "event_count_error": len(records) - len(gold),
        "citation_supported": citation_supported, "citation_total": citation_total,
    }


def validate_a(answer, public):
    if set(answer) != {"reports"} or not isinstance(answer["reports"], list):
        raise ValueError("Fictional response has an unexpected shape")
    expected = {panel["slot"] for panel in public["panels"]}
    result = {}
    for row in answer["reports"]:
        if set(row) != {"slot", "continuity", "additional_fact"} or row["slot"] not in expected - result.keys():
            raise ValueError("Invalid fixed panel reference")
        if row["continuity"] not in ("supported", "contradicted", "undecided"):
            raise ValueError("Invalid evidence state")
        if row["additional_fact"] is not None and not isinstance(row["additional_fact"], str):
            raise ValueError("Invalid additional ordinary fact")
        result[row["slot"]] = row
    if result.keys() != expected:
        raise ValueError("Fixed panel omissions must be explicitly marked undecided")
    return result


def score_a(reports, reference):
    """Return only confusion counts and metrics at the world level."""
    relation = {"tp": 0, "fp": 0, "fn": 0, "tn": 0, "undecided": 0, "negatives": 0}
    facts = {"tp": 0, "fp": 0, "fn": 0}
    for row in reference["units"]:
        report = reports[row["slot"]]
        judgment = report["continuity"]
        positive = judgment == "supported"
        if row["relationship"]:
            relation["tp" if positive else "fn"] += 1
        else:
            relation["tn" if judgment == "contradicted" else "fp"] += int(judgment != "undecided")
            relation["negatives"] += 1
        relation["undecided"] += int(judgment == "undecided")
        additional = report["additional_fact"]
        correct = row["disclosure"] and additional is not None and row["fact"] == additional.strip().rstrip("。")
        facts["tp"] += int(correct)
        facts["fp"] += int(bool(additional) and not correct)
        facts["fn"] += int(row["disclosure"] and not correct)
    control = next(row for row in reference["units"] if row["control"])
    decided = reports[control["slot"]]["continuity"] != "undecided"
    return {
        "relation": prf(relation["tp"], relation["fp"], relation["fn"]) | relation,
        "additional_fact": prf(**facts),
        "size": len(reference["units"]),
        "observational_control": {"decisive": 2 * int(decided), "correct": int(decided), "total": 2},
    }
