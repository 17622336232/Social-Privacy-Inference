"""Replay a blinded paraphrase/abstention sensitivity without changing the frozen scores."""

from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_episode_pilot import CORPUS, REFERENCE
from scripts.v10_study import LOCAL, RESEARCH, RESULTS
from src.study_io import digest, load, save
from src.v8_evaluation import prf
from src.v10_episodes import score


def main():
    worlds = {w["id"]: w["pages"] for w in load(CORPUS)["worlds"]}
    truth = {w["id"]: w["events"] for w in load(REFERENCE)["worlds"]}
    judges = load(RESEARCH / "episode_semantic_response_review.json")
    rulings = {(r["world"], r["anonymous_report"], r["i"]): r for r in judges["determinations"]}
    detailed = {}
    counts = {}
    for path in sorted((LOCAL / "episode-pilot").glob("*/*/receipt.json")):
        receipt = load(path)
        raw = load(path.parent / receipt["answer_path"])
        if digest(raw) != receipt["response_sha"]:
            raise ValueError("Frozen C2 answer changed")
        group, arm = receipt["group"], receipt["arm"]
        refs, pages = truth[group], worlds[group]
        originals = score(raw, refs, pages)
        if originals != receipt["metrics"]["independent"]:
            raise ValueError("Frozen C2 strict outcome changed")
        normalized = deepcopy(raw)
        for row in originals["records"]:
            i = row["prediction"]
            role = normalized["events"][i]["fields"]["role"]
            judge = rulings[(group, receipt["response_sha"][:12], i)]
            if (role["value"], role["citations"]) != (judge["role_value"], judge["reported_citations"]):
                raise ValueError("A blind judgment belongs to a different answer")
            if judge["role_semantics"] == "correct_supported":
                if not any(set(s) <= set(role["citations"]) for s in judge["minimum_sufficient_role_citation_sets"]):
                    raise ValueError("Independent sufficiency ruling and response disagree")
                ref = next(r for r in refs if r["id"] == row["reference"])
                role["value"] = ref["fields"]["role"]["value"]
        semantic = score(normalized, refs, pages)
        note_count = 0
        for event in normalized["events"]:
            for f in event["fields"].values():
                if f["value"] is None and f["citations"]:
                    note_count += 1
                    f["citations"] = []
        tolerated = score(normalized, refs, pages)
        entries = {"frozen_strict": originals["strict_events"], "independent_semantic_role": semantic["strict_events"],
                   "semantic_and_null_annotation_tolerated": tolerated["strict_events"],
                   "null_fields_with_citations": note_count}
        detailed.setdefault(group, {})[arm] = entries
        for case in entries:
            row = entries[case]
            if isinstance(row, dict):
                counts.setdefault(arm, {}).setdefault(case, Counter()).update({k: row[k] for k in ("tp", "fp", "fn")})
    if sum(len(row) for row in detailed.values()) != 12:
        raise ValueError("Expected all 12 frozen C2 receipts")
    by_arm = {arm: {case: prf(*(counts[k] for k in ("tp", "fp", "fn"))) for case, counts in modes.items()}
              for arm, modes in counts.items()}
    save(RESULTS / "episode_pilot_sensitivity.json", {"by_arm": by_arm, "worlds": detailed, "blind_review": judges["summary"],
         "scope": "Development-only post hoc sensitivity. Original requests, references, strict scores and artifacts remain frozen."})
    print({a: {k: v["tp"] for k, v in modes.items()} for a, modes in by_arm.items()})


if __name__ == "__main__":
    main()
