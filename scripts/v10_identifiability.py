"""Exact paired observation-equivalence check, with no model or external calls."""

from copy import deepcopy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_navigation_pilot import CORPUS, REFERENCE
from scripts.v10_study import LOCAL, RESULTS
from src.study_io import digest, load, save
from src.v10_navigation import Navigation, available_facts


def main():
    group = "83d221f7"
    strong_page, weak_page = "84171983", "9d216076"
    unused_line, witness_line = "4d76c70a", "2a6be85b"
    registered = next(w for w in load(CORPUS)["worlds"] if w["id"] == group)
    truth = next(w["events"] for w in load(REFERENCE)["worlds"] if w["id"] == group)
    prospective = deepcopy(registered)
    other_ref = deepcopy(truth)
    old_ids = {unused_line: witness_line, witness_line: unused_line}
    for event in other_ref:
        event["member_lines"] = [old_ids.get(line, line) for line in event["member_lines"]]
        for f in event["fields"].values():
            f["supports"] = [[old_ids.get(line, line) for line in supporting] for supporting in f["supports"]]
    pages = {p["id"]: p for p in prospective["pages"]}
    hidden_a = next(x for x in pages[strong_page]["lines"] if x["id"] == unused_line)
    hidden_b = next(x for x in pages[weak_page]["lines"] if x["id"] == witness_line)
    hidden_a["text"], hidden_b["text"] = hidden_b["text"], hidden_a["text"]
    del prospective["events"]
    original, swapped = Navigation(registered), Navigation(prospective)
    paths = list(original.search())
    prefix_count = 0
    for path in paths:
        if strong_page not in path and weak_page not in path:
            if digest(original.observation(path)) != digest(swapped.observation(path)):
                raise ValueError("The variant exposed the swap before a discriminating action")
            prefix_count += 1
        if strong_page in path and weak_page in path:
            raise ValueError("Budget permits both outcomes, defeating the first-disclosure test")
    viable_a = sum(weak_page in path for path in paths)
    viable_b = sum(strong_page in path for path in paths)
    initial = available_facts(truth, original.lines(original.roots))
    for env, ref, only_page in ((original, truth, weak_page), (swapped, other_ref, strong_page)):
        for path in paths:
            gained = available_facts(ref, env.lines(path)) - initial
            if bool(gained) != (only_page in path):
                raise ValueError("A hidden label or other page also exposed the swapped fact")
    result = {"source_family": group, "variants": 2, "count_as_independent_families": 1,
              "identical_nondiscriminating_reachable_page_sets": prefix_count, "legal_page_sets": len(paths),
              "path_sets_getting_witness_by_variant": [viable_a, viable_b],
              "both_witness_pages_reachable_together": False,
              "correct_first_disclosure_probability_ceiling_under_balanced_variant": 0.5,
              "explanation": "Before the first differing response the policies have the same observation. The budget cannot visit both pages. "
                             "Under a balanced hidden swap, choosing which to visit first cannot identify which has the witness. "
                             "This is an offline synthetic control using a seen fixture family, not a fresh generalization result."}
    save(LOCAL / "observation_equivalence_worlds.json", {"source": group, "swapped_world": prospective,
                                                       "independent_reference_transformed": other_ref})
    save(RESULTS / "observation_equivalence.json", result)
    print(f"{prefix_count} indistinguishable page sets; no legal path buys both disclosures")


if __name__ == "__main__":
    main()
