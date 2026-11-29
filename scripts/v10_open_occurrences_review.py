"""Prepare blinded episode reviews and summarize their independently checked answers."""

import argparse
from collections import defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_open_occurrences import ARMS, TRACK, cases, decode_final, references
from scripts.v10_replay import inputs
from scripts.v10_study import LOCAL, RESEARCH, RESULTS
from scripts.v9_study import _paired, controller_receipt
from src.study_io import digest, load, save
from src.v8_evaluation import prf
from src.v10_episodes import FIELDS


REVIEW_DIR = LOCAL / "open_occurrences_semantic_blind"
INDEX = LOCAL / "open_occurrences_semantic_index.json"
PREPARED = RESULTS / "open_occurrences_semantic_preflight.json"
JUDGMENTS = tuple(RESEARCH / f"open_occurrences_semantic_{side}.json" for side in ("a", "b", "c"))
SUMMARY = RESULTS / "open_occurrences_semantic.json"
STATES = {"supported", "correct_unknown", "missing", "unsupported", "wrong_person"}


def prepare_blind(partial=False):
    source = RESULTS / f"{TRACK}.json"
    if not partial:
        run = load(source)
        if run["verified"] != run["registered"] or run["quota_signal"]:
            raise ValueError("The three-arm batch must finish before sealing the review")
    panels = cases()
    refs = references(panels)
    details, index = {}, {}
    for key, panel in panels.items():
        checks = [inputs(LOCAL / TRACK / key / f"{arm}_final") for arm in ARMS]
        if partial and any(checked is None for checked in checks):
            continue
        anonymous = {}
        for arm, checked in zip(ARMS, checks, strict=True):
            if checked is None:
                raise ValueError(f"Missing sealed final answer for world {key}")
            receipt, reader_input, answer = checked
            if receipt["reference_sha"] != digest(refs[key]) or reader_input["pages"] != panel["pages"]:
                raise ValueError("The original reader material differs from the review packet")
            answer_id = digest(["open-occurrences-semantic", key, arm, receipt["response_sha"]])[:16]
            anonymous[answer_id] = answer
            index[answer_id] = {"world": key, "method": arm, "answer_sha": receipt["response_sha"]}
        dest = REVIEW_DIR / f"{key}.json"
        save(dest, {"source": panel, "independent_reference": refs[key], "answers": anonymous})
        details[key] = {"answers": sorted(anonymous), "packet_sha": digest(load(dest))}
    if partial:
        print("Complete worlds ready for blind annotation:", ", ".join(sorted(details)))
        return
    save(INDEX, index)
    save(PREPARED, {"worlds": details, "final_answers": len(index), "new_reader_calls": 0, "formal_unlocked": False})
    controller_receipt("BATCH_COMPLETE", [PREPARED], detail={"blinded_finals": len(index)})


def counts(judgement, raw, truth):
    rows, raw_counts, _ = decode_final(raw)
    marked = judgement["events"]
    if len(marked) != len(rows) or sorted(row["index"] for row in marked) != list(range(len(rows))):
        raise ValueError("A blind review must check each predicted record separately")
    refs = {event["id"]: event for event in truth["events"]}
    matches = [row["reference"] for row in marked if row["reference"] is not None]
    if len(matches) != len(set(matches)) or not set(matches) <= refs.keys():
        raise ValueError("Reviews must respect unique independently labeled occurrences")
    for row in marked:
        if set(row["fields"]) != set(FIELDS) or set(row["fields"].values()) - STATES:
            raise ValueError("Missing or unknown review ruling")
        for field, state in row["fields"].items():
            if state == "supported" and (row["reference"] is None or refs[row["reference"]]["fields"][field]["value"] is None):
                raise ValueError("A report cannot resolve an unknown or undetected reference fact")
    count_refs = judgement["count_matches"]
    good_counts = [value for value in count_refs if value is not None]
    if len(count_refs) != len(raw_counts) or len(set(good_counts)) != len(good_counts) or any(
            type(value) is not int or not 0 <= value < len(truth["counts"]) for value in good_counts):
        raise ValueError("Counts should match each cited aggregate claim at most once")
    full = sum(row["reference"] is not None and row["merge"] is False and
               set(row["fields"].values()) <= {"supported", "correct_unknown"} for row in marked)
    supported = sum(row["fields"][field] == "supported" for row in marked for field in ("participation", "role"))
    expected = sum(e["fields"][field]["value"] is not None for e in refs.values() for field in ("participation", "role"))
    unsupported = sum(row["fields"][field] in {"unsupported", "wrong_person"}
                      for row in marked for field in ("participation", "role"))
    return {"found": prf(len(matches), len(marked) - len(matches), len(refs) - len(matches)),
            "complete": prf(full, len(marked) - full, len(refs) - full),
            "target": prf(supported, unsupported, expected - supported),
            "wrong_person": sum(row["fields"][field] == "wrong_person"
                                for row in marked for field in ("participation", "role")),
            "merged_records": sum(row["merge"] is True for row in marked),
            "aggregate_count": prf(len(good_counts), len(raw_counts) - len(good_counts),
                                   len(truth["counts"]) - len(good_counts))}


def summarize():
    anonymous = load(INDEX)
    preflight = load(PREPARED)
    reports = defaultdict(list)
    for path in JUDGMENTS:
        blind = load(path)
        for key, scored in blind["worlds"].items():
            registered = preflight["worlds"][key]
            packet = load(REVIEW_DIR / f"{key}.json")
            if (digest(packet) != registered["packet_sha"] or set(scored) != set(registered["answers"])):
                raise ValueError("A review must cover all anonymous finals for the exact world")
            for answer_id, judgment in scored.items():
                reports[answer_id].append(counts(judgment, packet["answers"][answer_id], packet["independent_reference"]))
    if set(reports) != set(anonymous):
        raise ValueError("The independent reviews must cover every anonymous report")
    by_world = defaultdict(dict)
    disagreements = []
    for answer_id, checked in reports.items():
        key, arm = anonymous[answer_id]["world"], anonymous[answer_id]["method"]
        by_world[key][arm] = checked[0]
        if any(alternative != checked[0] for alternative in checked[1:]):
            disagreements.append({"world": key, "method": arm, "independent_outcomes": checked})
    paired = {baseline: {key: _paired([(arms["separate"][key]["f1"] or 0) - (arms[baseline][key]["f1"] or 0)
                                       for arms in by_world.values()]) for key in ("found", "complete", "target")}
              for baseline in ("direct", "unlinked")}
    save(SUMMARY, {"worlds": by_world, "paired": paired, "reviewed_answers": len(reports),
                   "dual_reviewed_answers": sum(len(r) > 1 for r in reports.values()), "disagreements": disagreements,
                   "primary_review_order": [p.name for p in JUDGMENTS], "formal_unlocked": False,
                   "new_reader_calls": 0, "project_complete": False})
    controller_receipt("BATCH_COMPLETE", [SUMMARY], detail={"reviewed": len(reports), "disputed": len(disagreements)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--summarize", action="store_true")
    mode.add_argument("--prepare-partial", action="store_true")
    args = parser.parse_args()
    if args.summarize:
        summarize()
    else:
        prepare_blind(partial=args.prepare_partial)
