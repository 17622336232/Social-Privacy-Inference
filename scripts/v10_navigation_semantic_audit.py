"""Join anonymous semantic rulings to verified, fully recorded navigation reports."""

from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_navigation_pilot import CORPUS, POLICIES
from scripts.v10_replay import inputs
from scripts.v10_study import LOCAL, RESEARCH, RESULTS
from src.study_io import digest, load, save
from src.v10_navigation import Navigation


def main():
    blinded = load(RESEARCH / "navigation_report_semantic_review.json")
    reviewed = {case["id"]: case for case in blinded["cases"]}
    by_arm = {arm: Counter() for arm in POLICIES}
    matches = set()
    cases = []
    for world in load(CORPUS)["worlds"]:
        group = world["id"]
        environment = Navigation(world)
        root = LOCAL / "navigation-pilot" / group
        for method in POLICIES:
            trail = load(root / f"{method}-trajectory.json")
            receipt, _, answer = inputs(root / f"{method}-report")
            observed = environment.observation(trail["path"])
            pages = [{k: p[k] for k in ("id", "author", "lines")} for p in observed["pages"]]
            case = digest({"world": group, "target": world["target"], "pages": sorted(pages, key=lambda p: p["id"]),
                           "answer": answer})[:16]
            review = reviewed[case]
            matches.add(case)
            counts = Counter()
            support = set()
            for row in review["events"]:
                i = row["event_index"]
                ref = receipt["metrics"]["records"][i]["reference"]
                for field, cited in row["fields"].items():
                    raw = answer["events"][i]["fields"][field]
                    if (raw["value"], raw["citations"]) != (cited["value"], cited["citations"]):
                        raise ValueError("Independent ruling refers to another response")
                    counts[cited["ruling"]] += 1
                    if cited["ruling"] == "correct_supported" and ref is not None:
                        support.add((ref, field))
            new_facts = {tuple(x) for x in trail["opportunity"]["acquired"]}
            counts.update({"literal_new_facts": len(trail["acquired_and_recovered"]),
                           "semantic_new_facts": len(support & new_facts), "acquired_new_facts": len(new_facts),
                           "sufficient_missed_roles_or_participation": sum(len(r["sufficient_missed_fields"]) for r in review["events"])})
            by_arm[method].update(counts)
            cases.append({"group": group, "arm": method, "blind_case": case, "counts": dict(counts)})
    if matches != reviewed.keys():
        raise ValueError("Incomplete coverage or extra anonymous report")
    save(RESULTS / "navigation_pilot_semantic_sensitivity.json", {"blinded_unique_reports": len(matches),
         "actual_reports": len(cases), "by_arm": {arm: dict(counts) for arm, counts in by_arm.items()}, "cases": cases,
         "scope": "Post hoc blinded semantic sensitivity. Frozen navigation and episode scores remain separate."})
    print({arm: counts["semantic_new_facts"] for arm, counts in by_arm.items()})


def independent_extension():
    results = load(RESULTS / "navigation-extension.json")
    if results["complete_cells"] != results["registered_cells"]:
        raise ValueError("Independent navigation did not complete")
    reviews = {case["case"]: case for case in
               load(RESEARCH / "navigation_extension_semantic_review.json")["cases"]}
    seen = set()
    totals = {}
    trails = []
    for group, policies in results["worlds"].items():
        for arm, trail in policies.items():
            receipt, visible, raw = inputs(LOCAL / "navigation-extension" / group / trail["report_request"])
            case = digest([visible["target"], visible["pages"], raw])[:12]
            rows = reviews[case]["records"]
            seen.add(case)
            if {row["prediction_index"] for row in rows} != set(range(len(raw["events"]))):
                raise ValueError(f"Blind navigation audit omitted a predicted event: {case}")
            support, counts = set(), Counter()
            for row in rows:
                index = row["prediction_index"]
                score = receipt["metrics"]["records"][index]
                for field, ruling in row["fields"].items():
                    status = ruling["status"]
                    counts[status] += 1
                    if status == "semantic_supported" and score["reference"] is not None:
                        support.add((score["reference"], field))
            new_facts = {tuple(x) for x in trail["opportunity"]["acquired"]}
            counts.update({"acquired_new_facts": len(new_facts), "frozen_new_facts": len(trail["acquired_and_recovered"]),
                           "blind_semantic_new_facts": len(new_facts & support)})
            totals.setdefault(arm, Counter()).update(counts)
            trails.append({"group": group, "arm": arm, "blind_case": case, "counts": dict(counts)})
    if seen != reviews.keys():
        raise ValueError("An extension review did not correspond to a verified packet")
    save(RESULTS / "navigation_extension_semantic_sensitivity.json", {
        "scope": "Post hoc blind semantic audit of all distinct reports, preserving frozen navigation scores.",
        "independent_blind_reports": len(seen), "registered_policy_worlds": len(trails),
        "by_arm": {arm: dict(c) for arm, c in totals.items()}, "trails": trails,
    })
    print({arm: counts["blind_semantic_new_facts"] for arm, counts in totals.items()})


if __name__ == "__main__":
    if len(sys.argv) == 1:
        main()
    elif sys.argv[1:] == ["--extension"]:
        independent_extension()
    else:
        raise SystemExit("Usage: v10_navigation_semantic_audit.py [--extension]")
