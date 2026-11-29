"""Prepare and assemble independent anonymous checks without changing strict scores."""

from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_evidence_combination as evidence
from scripts.v10_bridge_semantic_merge import ratings
from scripts.v10_joint_witness_audit import classify_visible, status_by_field
from scripts.v10_replay import inputs
from scripts.v10_study import LOCAL, RESEARCH, RESULTS
from src.study_io import digest, load, save


def blinded_answers():
    result = load(RESULTS / f"{evidence.TRACK}.json")
    if result["comparison"] != "DEVELOPMENT" or result["registered"] != result["verified"]:
        raise ValueError("The complete development batch must replay before blind reporting")
    candidates, mapping = {}, []
    for key, observed, draft, ref, _, original in evidence.registered_paths():
        field_types = classify_visible(ref, observed["pages"])
        archived = {"direct_draft": inputs(original.parent)}
        archived.update({arm: inputs(LOCAL / evidence.TRACK / key / arm) for arm in evidence.ARMS})
        for arm, (receipt, visible, answer) in archived.items():
            case = digest([visible["target"], visible["pages"], answer])[:16]
            candidates[case] = {"case": case, "target": visible["target"], "pages": visible["pages"], "answer": answer}
            records = {r["prediction"]: r["reference"] for r in receipt["metrics"]["records"]}
            mapping.append({"case": case, "world": key, "arm": arm,
                            "witness_types_by_event_index": {
                                i: {f: field_types.get((event, f), ("unmatched",))[0] for f in ("participation", "role")}
                                for i, event in records.items()
                            }, "ground_truth_with_visible_support": {
                                k: sum(kind == k for kind, _, _ in field_types.values()) for k in ("joint", "single", "insufficient")
                            }, "events_covered": len(status_by_field(receipt["metrics"], field_types))})
    return candidates, mapping


def main():
    cases, mapping = blinded_answers()
    save(LOCAL / "evidence_combination_blind.json", {"cases": [cases[k] for k in sorted(cases)]})
    save(LOCAL / "evidence_combination_blind_key.json", {"mapping": mapping})
    sources = [f"evidence_combination_semantic_{x}.json" for x in ("a", "b")]
    if not all((RESEARCH / source).is_file() for source in sources):
        print(len(cases), "unique answers to review")
        return
    left, right = [ratings([source]) for source in sources]
    if left.keys() != cases.keys() or right.keys() != cases.keys():
        raise ValueError("Both reviewers must cover the original unique anonymous answers")
    disagreement = []
    for key, sample in cases.items():
        keys = {(i, f) for i in range(len(sample["answer"]["events"])) for f in ("participation", "role")}
        if left[key].keys() != keys or right[key].keys() != keys:
            raise ValueError("A blind reader did not rate every field from the actual response")
        for i, field in sorted(keys):
            a, b = left[key][i, field], right[key][i, field]
            if a["status"] != b["status"]:
                disagreement.append({"case": key, "prediction_index": i, "field": field, "first": a, "second": b})
    counts = {}
    for row in mapping:
        key = row["case"]
        buckets = counts.setdefault(row["arm"], {})
        for (i, f), first in left[key].items():
            second = right[key][i, f]
            group = row["witness_types_by_event_index"][i][f]
            view = buckets.setdefault(group, {k: Counter() for k in ("first", "second", "agreed")})
            view["first"][first["status"]] += 1
            view["second"][second["status"]] += 1
            view["agreed"][first["status"] if first["status"] == second["status"] else "reviewer_disagreement"] += 1
    save(RESULTS / "evidence_combination_semantic_sensitivity.json", {
        "unique_answers": len(cases), "unique_fields": sum(len(ratings) for ratings in left.values()),
        "disagreement": disagreement, "arm_counts_by_fixed_visible_witness": counts,
        "scope": "Blind language and witness judgment is reported next to the sealed scores; it does not alter those scores.",
    })


if __name__ == "__main__":
    main()
