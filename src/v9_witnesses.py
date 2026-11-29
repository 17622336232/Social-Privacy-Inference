"""Open anonymous event records with field-specific evidence and scoped revisions."""

from collections import Counter
from unicodedata import normalize

import numpy as np
from scipy.optimize import linear_sum_assignment

from src.v8_evaluation import FIELDS, normalized_time, prf


STATES = {"occurred", "planned", "cancelled"}
PHASES = {"effective", "superseded", "uncertain"}


def value_of(field, value):
    if value is None or value == "unknown":
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a nonempty string or explicit unknown")
    value = normalize("NFKC", value.strip())
    if field == "title" and len(value) > 2 and (value[0], value[-1]) in (
        ("《", "》"), ("「", "」"), ("“", "”"), ('"', '"'),
    ):
        value = value[1:-1].strip()
    if field == "state" and value not in STATES:
        raise ValueError("Unexpected event state")
    return normalized_time(value) if field == "time" else " ".join(value.split()).casefold()


def _evidence(ids, visible):
    if not isinstance(ids, list) or any(not isinstance(line, str) or line not in visible for line in ids):
        raise ValueError("Evidence must be a list of visible citation IDs")
    return set(ids)


def _direct(record, visible):
    if not isinstance(record, dict) or set(record) != {*FIELDS, "field_evidence"}:
        raise ValueError("Unexpected direct record shape")
    detail = record["field_evidence"]
    if not isinstance(detail, dict) or set(detail) != set(FIELDS):
        raise ValueError("Expected a separate citation list for each field")
    values = {field: value_of(field, record[field]) for field in FIELDS}
    citations = {field: _evidence(detail[field], visible) for field in FIELDS}
    return values | {"field_evidence": {f: sorted(citations[f]) if values[f] is not None else [] for f in FIELDS}}


def _assembled(record, visible, use_phase):
    if not isinstance(record, dict) or set(record) != {"observations"} or not isinstance(record["observations"], list):
        raise ValueError("Unexpected evidence record shape")
    options = {field: {} for field in FIELDS}
    rejected = 0
    for entry in record["observations"]:
        try:
            if not isinstance(entry, dict) or set(entry) != {"field", "value", "phase", "evidence"}:
                raise ValueError("Unexpected observation shape")
            field, phase = entry["field"], entry["phase"]
            if field not in options or phase not in PHASES:
                raise ValueError("Unexpected field or phase")
            value = value_of(field, entry["value"])
            citations = _evidence(entry["evidence"], visible)
            if value is None or not citations:
                raise ValueError("An observation requires a concrete value and evidence")
        except (TypeError, ValueError):
            rejected += 1
            continue
        if not use_phase or phase == "effective":
            options[field].setdefault(value, set()).update(citations)
    result = {}
    provenance = {}
    for field, values in options.items():
        candidates = values if use_phase else {
            value: ids for value, ids in values.items()
            if len(ids) == max(map(len, values.values()))
        }
        value = next(iter(candidates)) if len(candidates) == 1 else None
        result[field] = value
        provenance[field] = sorted(candidates[value]) if value is not None else []
    return result | {"field_evidence": provenance}, rejected


def decode(answer, visible, arm, use_phase=True):
    """Keep valid events if another event or individual observation is malformed."""
    key = "records" if arm == "direct" else "events"
    if not isinstance(answer, dict) or set(answer) != {key} or not isinstance(answer[key], list):
        return [], {"invalid_records": 1, "invalid_observations": 0, "envelope_invalid": True}
    records = []
    errors = {"invalid_records": 0, "invalid_observations": 0, "envelope_invalid": False}
    for candidate in answer[key]:
        try:
            if arm == "direct":
                record = _direct(candidate, visible)
            else:
                record, lost = _assembled(candidate, visible, use_phase)
                errors["invalid_observations"] += lost
            if any(record[field] is not None for field in FIELDS):
                records.append(record)
        except (TypeError, ValueError):
            errors["invalid_records"] += 1
    return records, errors


def score(records, reference):
    """One-to-one event matching with independent field-specific citation checks."""
    size = (len(records), len(reference))
    priority = np.zeros(size)
    exact = np.zeros(size, dtype=bool)
    supported = {}
    seen = {}
    for i, record in enumerate(records):
        lines = set().union(*[set(ids) for ids in record["field_evidence"].values()])
        seen[i] = lines
        for j, truth in enumerate(reference):
            target_lines = set().union(*[set(ids) for ids in truth["field_evidence"].values()])
            overlap = lines & target_lines
            if not overlap:
                continue
            found = set()
            for field in FIELDS:
                value = value_of(field, truth[field])
                cites = set(record["field_evidence"][field])
                if value is not None and value == record[field] and cites and cites <= set(truth["field_evidence"][field]):
                    found.add(field)
            supported[i, j] = found
            conforms = all(field in found if truth[field] is not None else record[field] is None for field in FIELDS)
            exact[i, j] = conforms
            priority[i, j] = conforms * (len(reference) + 1) + (len(found) + len(overlap) / len(lines | target_lines)) / 5
    matched = [(int(i), int(j)) for i, j in zip(*linear_sum_assignment(-priority)) if priority[i, j] > 0]
    record_tp = sum(bool(exact[i, j]) for i, j in matched)
    correct = Counter(field for pair in matched for field in supported[pair])
    field_scores = {}
    for field in FIELDS:
        total_pred = sum(x[field] is not None for x in records)
        total_gold = sum(x[field] is not None for x in reference)
        field_scores[field] = prf(correct[field], total_pred - correct[field], total_gold - correct[field])
    predicted_ids = set().union(*seen.values())
    expected_ids = set().union(*(set(ids) for item in reference for ids in item["field_evidence"].values()))
    return {
        "records": prf(record_tp, len(records) - record_tp, len(reference) - record_tp),
        "fields": field_scores,
        "cited_evidence": prf(len(predicted_ids & expected_ids), len(predicted_ids - expected_ids), len(expected_ids - predicted_ids)),
        "count_abs_error": abs(len(records) - len(reference)),
        "assertions_without_correct_field_witness": sum(value["fp"] for value in field_scores.values()),
        "matched_record_identities": len(matched),
    }
