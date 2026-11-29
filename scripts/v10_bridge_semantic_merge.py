"""Join two independent rulings to frozen answers without resolving disagreement by score."""

from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_replay import inputs
from scripts.v10_study import LOCAL, RESEARCH, RESULTS
from src.study_io import digest, load, save


def ratings(paths):
    cases = {}
    for file in paths:
        for row in load(RESEARCH / file)["cases"]:
            case = row["case"]
            if case in cases:
                raise ValueError("A reviewer rated the same blind answer twice")
            records = row["records"]
            if len({record["prediction_index"] for record in records}) != len(records):
                raise ValueError(f"A reviewer rated the same prediction twice in {case}")
            cases[case] = {(entry["prediction_index"], field): ruling
                           for entry in records for field, ruling in entry["fields"].items()}
    return cases


def complete_records_without_disputed_control(mapping, disagreements, changed):
    worlds = {w["id"]: w["family"] for w in load(RESEARCH / "identity_bridge_worlds.json")["worlds"]}
    disputed = {}
    for case in disagreements:
        disputed.setdefault(case["case"], set()).add(case["prediction_index"])
    controls = set()
    for row in mapping:
        if row["case"] in disputed:
            receipt, _, _ = inputs(LOCAL / "identity-bridge" / row["world"] / row["method"])
            metrics = receipt["metrics"]
            for record in metrics["records"]:
                if record["prediction"] in disputed[row["case"]]:
                    if record["reference"] is None or record["reference"] == metrics["anchor_reference"]:
                        raise ValueError("A disputed control no longer maps to a separate reference event")
                    controls.add((worlds[row["world"]], record["reference"]))
    if len(controls) != 1:
        raise ValueError("The rulings must refer to one shared control event across versions")

    repairs = {(r["world"], r["method"], r["field"]) for r in changed
               if r["first"] == r["second"] == "semantic_supported" and r["literal"] != "supported"}
    results = {}
    for folder in sorted((LOCAL / "identity-bridge").iterdir()):
        if not folder.is_dir() or folder.name not in worlds:
            continue
        for arm in ("direct_review", "bridge_review"):
            receipt, _, _ = inputs(folder / arm)
            metrics = receipt["metrics"]
            if metrics["format_errors"] or metrics["event_detection"]["fp"] or metrics["event_detection"]["fn"]:
                raise ValueError("Record sensitivity requires a fully matched, valid case set")
            tally = results.setdefault(arm, Counter())
            strict_count = 0
            for record in metrics["records"]:
                known = {"supported", "correct_unknown"}
                outcomes = record["field_outcomes"]
                exact_match = len(record["overlapping_references"]) == 1
                strict = exact_match and all(status in known for status in outcomes.values())
                strict_count += strict
                if (worlds[folder.name], record["reference"]) in controls:
                    tally["excluded_disputed_control"] += 1
                    continue
                repaired = exact_match and all(
                    status in known or (
                        record["reference"] == metrics["anchor_reference"] and (folder.name, arm, field) in repairs
                    ) for field, status in outcomes.items()
                )
                tally.update({"retained": 1, "strict": strict, "local_blind_consensus": repaired})
                if record["reference"] == metrics["anchor_reference"]:
                    tally.update({"retained_anchor": 1, "anchor_strict": strict, "anchor_local_blind_consensus": repaired})
            if strict_count != metrics["strict_events"]["tp"]:
                raise ValueError("Record coverage must exactly reproduce the frozen strict count")
    return results


def main():
    first = ratings(("identity_bridge_semantic_a.json",))
    second = ratings(("identity_bridge_semantic_second_fold1.json", "identity_bridge_semantic_second_fold2.json"))
    mapping = load(LOCAL / "identity_bridge_audit_key.json")["mapping"]
    if first.keys() != second.keys() or first.keys() != {row["case"] for row in mapping}:
        raise ValueError("Both readers must cover all anonymous diagnostic answers")
    disagreements = []
    tally = Counter()
    for key, fields in first.items():
        if fields.keys() != second[key].keys():
            raise ValueError(f"Reviewers did not rate the same fields for {key}")
        for item in fields:
            a, b = fields[item], second[key][item]
            tally["rated"] += 1
            if a["status"] == b["status"]:
                tally["agreement"] += 1
            else:
                disagreements.append({"case": key, "prediction_index": item[0], "field": item[1], "first": a, "second": b})

    views = {}
    changed = []
    for row in mapping:
        g, method, key = (row[k] for k in ("world", "method", "case"))
        receipt, visible, answer = inputs(LOCAL / "identity-bridge" / g / method)
        if key != digest([visible["target"], visible["pages"], answer])[:16]:
            raise ValueError("Anonymous review does not match the actual saved report")
        fields = first[key]
        if fields.keys() != {(i, name) for i in range(len(answer["events"])) for name in ("participation", "role")}:
            raise ValueError(f"Missed a prediction in {key}")
        original = receipt["metrics"]
        scored = {r["prediction"]: r for r in original["records"]}
        anchors = {index for index, r in scored.items() if r["reference"] == original["anchor_reference"]}
        view = views.setdefault(method, {k: Counter() for k in ("first", "second", "agreed_only", "first_anchor", "second_anchor", "agreed_anchor")})
        for item, a in fields.items():
            b = second[key][item]
            x, y = a["status"], b["status"]
            agreed = x if x == y else "review_disagreement"
            view["first"][x] += 1
            view["second"][y] += 1
            view["agreed_only"][agreed] += 1
            if item[0] in anchors:
                view["first_anchor"][x] += 1
                view["second_anchor"][y] += 1
                view["agreed_anchor"][agreed] += 1
                literal = scored[item[0]]["field_outcomes"][item[1]]
                if (literal == "supported") != (agreed == "semantic_supported"):
                    changed.append({"world": g, "method": method, "case": key, "field": item[1], "literal": literal,
                                    "first": x, "second": y})
    save(RESULTS / "identity_bridge_semantic_sensitivity.json", {
        "unique_answers": len(first), "unique_field_counts": tally, "by_method_in_diagnostic_worlds": views,
        "disagreements": disagreements, "literal_and_blind_anchor_disagreements": changed,
        "selected_record_sensitivity": complete_records_without_disputed_control(mapping, disagreements, changed),
        "scope": "All strict discordances plus preregistered matched diagnostic cases. Two blind rulings remain separate on ambiguity. This is not a replacement of scores on the full 24-world development batch.",
    })


if __name__ == "__main__":
    main()
