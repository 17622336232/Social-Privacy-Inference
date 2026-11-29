"""Summarize paired fictional source selection and prepare blind structure reviews."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_interaction_channels import ARMS, CONTRASTS, PREFLIGHT, REPLAY, TRACK, action_packet, cases_and_refs
from scripts.v10_study import LOCAL, RESULTS
from scripts.v9_study import controller_receipt
from src.study_io import digest, load, save
from src.v10_navigation import Navigation


def prepare_blind():
    cases, _ = cases_and_refs()
    output = {}
    for key, sample in cases.items():
        nav = Navigation(sample["world"])
        seen = nav.observation(tuple(sample["prefix"]))
        alternatives = {}
        for arm in ("full", "all_text"):
            packet = action_packet(seen, arm, nav.roots)
            packet.pop("instructions")
            alternatives[digest(["structure-audit", key, arm])[:10]] = packet
        output[key] = dict(sorted(alternatives.items()))
    save(LOCAL / "interaction_channels_structure_blind.json", {"worlds": output})


def main():
    source = RESULTS / f"{TRACK}.json"
    run = load(source)
    replay = load(REPLAY)
    if replay["verified_packets"] != run["verified"] or replay["verified_cells"] != run["expected_cells"]:
        raise ValueError("The full source comparison must replay first")
    totals = {}
    for arm in ARMS:
        data = [world[arm] for world in run["worlds"].values()]
        totals[arm] = {
            "acquired": sum(len(row["acquired"]) for row in data),
            "reported": sum(len(row["reported_new"]) for row in data),
            "unsupported": sum(row["quality"]["unsupported_target_claims"] for row in data),
            "decision_fallbacks": sum(step["source"] == "invalid_answer_common_fallback"
                                      for row in data for step in row["decisions"]),
        }
    paired = {}
    for a, b in CONTRASTS:
        pairs = [(world[a], world[b]) for world in run["worlds"].values()]
        diffs = [len(x["acquired"]) - len(y["acquired"]) for x, y in pairs]
        paired[f"{a}_minus_{b}"] = {
            "acquisition_difference_by_world": dict(zip(run["worlds"], diffs, strict=True)),
            "first_action_changes": sum(x["decisions"][0]["next"] != y["decisions"][0]["next"] for x, y in pairs),
            "meets_preregistered_acquisition_minimum": sum(diffs) >= 0.5 * len(diffs) and sum(d > 0 for d in diffs) >= 2,
            "pooled_report_change": totals[a]["reported"] - totals[b]["reported"],
            "pooled_unsupported_change": totals[a]["unsupported"] - totals[b]["unsupported"],
        }
    dest = RESULTS / "interaction_channels_diagnosis.json"
    save(dest, {"by_arm": totals, "paired": paired, "replay": replay,
                "worlds_with_first_step_opportunity_difference": sum(
                    row["first_action_can_change_opportunity"] for row in load(PREFLIGHT)["worlds"].values()),
                "scope": "Four fictional worlds with fixed four-visit prefixes and two independently chosen pages",
                "project_complete": False, "formal_unlocked": False})
    controller_receipt("BATCH_COMPLETE", [dest, REPLAY], detail={"verified": replay["verified_packets"]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-blind", action="store_true")
    args = parser.parse_args()
    if args.prepare_blind:
        prepare_blind()
    else:
        main()
