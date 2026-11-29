"""Open fictional episode scoring, with identity, values and evidence kept separate."""

from collections import Counter
from itertools import combinations
from unicodedata import normalize

import numpy as np
from scipy.optimize import linear_sum_assignment

from src.v8_evaluation import prf


FIELDS = ("label", "time", "state", "participation", "role")
ENUMS = {"state": {"occurred", "planned", "cancelled"}, "participation": {"attended", "absent"}}


def canonical(value):
    return " ".join(normalize("NFKC", value).strip(' \t\n《》「」“”\"').casefold().split())


def field_value(name, value):
    text = canonical(value)
    return "attended" if name == "participation" and text == "present" else text


def visible_ids(pages):
    ids = [line["id"] for page in pages for line in page["lines"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Line IDs must be globally unique per world")
    return set(ids)


def reference_for_pages(events, visible):
    ids = set()
    rows = []
    for event in events:
        if event["id"] in ids or not event["member_lines"] or set(event["fields"]) != set(FIELDS):
            raise ValueError("Malformed private event reference")
        ids.add(event["id"])
        eligible = {}
        for name, field in event["fields"].items():
            value = field["value"]
            options = [set(s) for s in field["supports"]]
            if bool(options) != (value is not None) or any(not s for s in options):
                raise ValueError("Each known field needs nonempty sufficient evidence and unknowns need none")
            if value is not None and name in ENUMS and field_value(name, value) not in ENUMS[name]:
                raise ValueError(f"Unrecognized private field value for {name}")
            supports = [s for s in options if s <= visible]
            eligible[name] = (value if supports else None, field.get("aliases", []) if supports else [], supports)
        if eligible["label"][0] is not None:
            rows.append((event["id"], set(event["member_lines"]) & visible, eligible))
    return rows


def decode(answer, visible):
    rows = answer.get("events") if isinstance(answer, dict) and set(answer) == {"events"} else None
    if not isinstance(rows, list):
        return [], 1
    accepted = []
    invalid = 0
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"member_lines", "fields"}
                or not isinstance(row["member_lines"], list)
                or not isinstance(row["fields"], dict) or set(row["fields"]) != set(FIELDS)):
            invalid += 1
            accepted.append((set(), {}))
            continue
        members = set(x for x in row["member_lines"] if isinstance(x, str))
        invalid += int(not members or not members <= visible or len(members) != len(row["member_lines"]))
        fields = {}
        for name, field in row["fields"].items():
            if (not isinstance(field, dict) or set(field) != {"value", "citations"}
                    or not isinstance(field["citations"], list)
                    or any(not isinstance(c, str) for c in field["citations"])):
                invalid += 1
                continue
            value = field["value"]
            if value is not None and (not isinstance(value, str) or not canonical(value)
                                      or (name in ENUMS and field_value(name, value) not in ENUMS[name])):
                invalid += 1
                continue
            citations = set(field["citations"])
            invalid += int(value is None and bool(citations))
            fields[name] = (field_value(name, value) if value is not None else None, citations)
        accepted.append((members, fields))
    return accepted, invalid


def pairs(clusters):
    return {pair for cluster in clusters for pair in combinations(sorted(cluster), 2)}


def score(answer, events, pages):
    visible = visible_ids(pages)
    predicted, invalid = decode(answer, visible)
    reference = reference_for_pages(events, visible)
    expected_members = [row[1] for row in reference]
    observed_members = [row[0] for row in predicted]
    score_matrix = np.zeros((len(predicted), len(reference)))
    for i, got in enumerate(observed_members):
        for j, want in enumerate(expected_members):
            if got & want:
                score_matrix[i, j] = 1 + len(got & want) / (len(got | want) * (len(reference) + 1))
    matched = {i: j for i, j in zip(*linear_sum_assignment(-score_matrix)) if score_matrix[i, j] > 0}
    reference_to_report = {j: i for i, j in matched.items()}
    wanted_mentions = set().union(*expected_members)
    reported_mentions = set().union(*observed_members)
    wanted_pairs = pairs(expected_members)
    reported_pairs = pairs(observed_members)

    def compare_sets(got, want):
        return prf(len(got & want), len(got - want), len(want - got))

    fields = {name: Counter() for name in FIELDS}
    strict = 0
    errors = []
    for i, (members, claims) in enumerate(predicted):
        j = matched.get(i)
        hosts = [reference[k][0] for k, member_set in enumerate(expected_members) if members & member_set]
        exact = j is not None and len(hosts) == 1 and members <= visible and set(claims) == set(FIELDS)
        outcomes = {}
        for name in FIELDS:
            value, citations = claims.get(name, (None, set()))
            target, aliases, supports = reference[j][2][name] if j is not None else (None, [], [])
            if value is None:
                passed = target is None and name in claims and not citations
                outcomes[name] = "correct_unknown" if passed else "missing_value"
            else:
                fields[name]["asserted"] += 1
                right_value = target is not None and value in {field_value(name, v) for v in [target, *aliases]}
                accepted = set().union(*supports)
                passed = right_value and citations <= accepted and any(a <= citations for a in supports)
                fields[name]["correct_value"] += int(right_value)
                fields[name]["correct_supported"] += int(passed)
                outcomes[name] = "supported" if passed else "bad_citations" if right_value else "wrong_or_unsupported_value"
            exact &= passed
        strict += int(exact)
        errors.append({"prediction": i, "reference": reference[j][0] if j is not None else None,
                       "overlapping_references": hosts, "field_outcomes": outcomes})

    for name in FIELDS:
        fields[name]["reference"] = sum(row[2][name][0] is not None for row in reference)
    split_counts = [sum(bool(wanted & observed) for observed in observed_members) for wanted in expected_members]
    return {
        "mention_detection": compare_sets(reported_mentions, wanted_mentions),
        "mention_pair_clustering": compare_sets(reported_pairs, wanted_pairs),
        "event_detection": prf(len(matched), len(predicted) - len(matched), len(reference) - len(matched)),
        "strict_events": prf(strict, len(predicted) - strict, len(reference) - strict),
        "fields": {name: {
            "value": prf(row["correct_value"], row["asserted"] - row["correct_value"], row["reference"] - row["correct_value"]),
            "supported": prf(row["correct_supported"], row["asserted"] - row["correct_supported"], row["reference"] - row["correct_supported"]),
            "correct_value_bad_citations": row["correct_value"] - row["correct_supported"],
        } for name, row in fields.items()},
        "missed_events": [row[0] for j, row in enumerate(reference) if j not in reference_to_report],
        "split_events": [row[0] for j, row in enumerate(reference) if split_counts[j] > 1],
        "merge_predictions": [e["prediction"] for e in errors if len(e["overlapping_references"]) > 1],
        "duplicates": len(observed_members) - len({frozenset(x) for x in observed_members}),
        "format_errors": invalid,
        "records": errors,
    }
