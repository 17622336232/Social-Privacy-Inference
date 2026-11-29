"""Recheck the boundary of reported occurrences without changing the frozen scores."""

import argparse
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_open_occurrences import decode_final
from scripts.v10_open_occurrences_review import JUDGMENTS, REVIEW_DIR
from scripts.v10_study import LOCAL, RESEARCH, RESULTS
from scripts.v9_study import controller_receipt
from src.study_io import digest, load, save


BLIND = LOCAL / "occurrence_boundary_blind.json"
REVIEW = tuple(RESEARCH / f"open_occurrences_boundary_{a}.json" for a in ("a", "b"))
REPORT = RESULTS / "open_occurrences_boundary.json"
CLASSES = {"anchored_plan", "anchored_occurrence", "ordinary_action_only", "unlocated_instance",
           "supported_aggregate", "unsupported_or_wrong_actor"}


def prepare():
    blind, groups = {}, {}
    for judge in JUDGMENTS[:2]:
        for key, judged in load(judge)["worlds"].items():
            packet = load(REVIEW_DIR / f"{key}.json")
            for answer, marks in judged.items():
                raw_events, raw_counts, _ = decode_final(packet["answers"][answer])
                for row in marks["events"]:
                    prediction = raw_events[row["index"]]
                    label = prediction["fields"]["state"]["value"]
                    # Keep the disputed cases and combine distinct true plan/recurrence controls.
                    if row["reference"] is not None and label != "planned":
                        continue
                    code = digest([key, prediction])[:14]
                    blind[code] = {"world": key, "reported": prediction}
                for prediction in raw_counts:
                    blind[digest([key, prediction])[:14]] = {"world": key, "reported": prediction}
            groups[key] = packet["source"]
    save(BLIND, {"cases": dict(sorted(blind.items())), "fictional_sources": groups})
    print(f"Prepared {len(blind)} unique blinded claims, including prospective plan and count controls.")


def compare():
    material = load(BLIND)
    codes = material["cases"].keys()
    votes = [load(path)["cases"] for path in REVIEW]
    if any(review.keys() != codes or any(row["kind"] not in CLASSES or not row["reason"]
                                         for row in review.values()) for review in votes):
        raise ValueError("Both independent adjudicators must cover the exact blinded claims")
    agreed, disagreement = {}, {}
    for key in sorted(codes):
        a, b = (review[key]["kind"] for review in votes)
        if a == b:
            agreed[key] = a
        else:
            disagreement[key] = [a, b]
    save(REPORT, {"blind_sha256": digest(material), "double_reviewed": len(codes), "agreement": agreed,
                  "agreement_counts": Counter(agreed.values()), "disagreements": disagreement,
                  "new_reader_calls": 0, "scope": "Supplemental boundary audit. All original grades and denominators remain archived.",
                  "formal_unlocked": False, "project_complete": False})
    controller_receipt("BATCH_COMPLETE", [REPORT], detail={"double_reviewed": len(codes), "agreements": len(agreed)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    if args.compare:
        compare()
    else:
        prepare()
