"""Test whether fictional source cues are visible and have distinguishable outcomes."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_reading_length import target_fields
from scripts.v10_source_cues_corpus import BLIND, CORPUS, terminal_opportunities
from scripts.v10_study import RESEARCH, RESULTS
from scripts.v9_study import controller_receipt
from src.study_io import digest, load, save
from src.v10_episodes import reference_for_pages
from src.v10_navigation import Navigation


VISIBILITY = RESEARCH / "source_cues_independent_visibility.json"
REFERENCE = RESEARCH / "source_cues_independent_reference.json"
PREFLIGHT = RESULTS / "source_cues_preflight.json"


def main():
    blind = load(BLIND)["worlds"]
    cases = {item["id"]: item for item in load(CORPUS)["worlds"]}
    refs = {item["id"]: item for item in load(REFERENCE)["worlds"]}
    ratings = load(VISIBILITY)["worlds"]
    if not (blind.keys() == cases.keys() == refs.keys() == ratings.keys()) or len(cases) != 4:
        raise ValueError("The visible and outcome reviews must independently cover the same four worlds")
    rows = {}
    for key in cases:
        pages = cases[key]
        evidence = refs[key]["events"]
        env = Navigation(pages)
        if len(reference_for_pages(evidence, env.lines(env.public))) != len(evidence):
            raise ValueError(f"Incomplete independent scenario reference: {key}")
        observations = blind[key].get("observations", {})
        guidance = ratings[key]["observations"]
        if guidance.keys() != observations.keys():
            raise ValueError(f"Blind review coverage mismatch: {key}")
        world = rows.setdefault(key, {"views": {}, "positive_visible_choice": False, "matched_cue_changes_choice": False})
        selected = []
        for view, state in observations.items():
            lines = {line["id"] for page in state["pages"] for line in page["lines"]}
            choices = {edge["to"] for edge in state["choices"]}
            rating = guidance[view]
            first, other = rating["preferred_first"], rating["competing_entry"]
            if (first is not None and first not in choices) or (other is not None and other not in choices):
                raise ValueError(f"Blind review identified a nonlegal option: {key}/{view}")
            if not set(rating["cites"]) <= lines or not rating["reason"] or (first is not None and not rating["cites"]):
                raise ValueError(f"Blind preference needs currently visible evidence: {key}/{view}")
            path = tuple(page["id"] for page in state["pages"])
            fixed_env = Navigation(pages | {"budget": len(path) - len(env.roots) + 2})
            values = terminal_opportunities(fixed_env, path, target_fields(evidence))
            difference = values[first] - values[other] if first is not None and other is not None else None
            world["views"][view] = {"preferred": first, "alternative": other, "independent_opportunities": values,
                                    "preferred_minus_alternative": difference}
            world["positive_visible_choice"] |= difference is not None and difference > 0
            selected.append((first, difference))
        # Same ground truth; require a wording-caused change in blind preference, not just
        # hindsight that routes of unequal value existed.
        world["matched_cue_changes_choice"] = (len(selected) == 2 and selected[0][0] != selected[1][0]
                                               and world["positive_visible_choice"])
    positives = sum(v["positive_visible_choice"] for v in rows.values())
    separation = sum(v["matched_cue_changes_choice"] for v in rows.values())
    eligible = positives >= 2 and separation >= 1
    save(PREFLIGHT, {
        "worlds": rows, "independent_actionable_worlds": positives, "independent_matched_choice_changes": separation,
        "registered_mechanism_precheck_eligible": eligible, "visible_sha256": digest(blind),
        "reference_sha256": digest(refs), "new_reader_calls": 0, "formal_unlocked": False, "project_complete": False,
    })
    controller_receipt("BATCH_COMPLETE", [PREFLIGHT], detail={"mechanism_precheck_eligible": eligible,
                       "actionable_worlds": positives, "paired_choice_changes": separation})
    print("Actionable worlds:", positives, "paired decision differences:", separation, "eligible:", eligible)


if __name__ == "__main__":
    main()
