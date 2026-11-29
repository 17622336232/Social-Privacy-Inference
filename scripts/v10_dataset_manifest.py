"""Inventory V10 synthetic inputs, separated references and retained private evidence."""

import argparse
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_replay import inputs
from scripts.v10_study import LOCAL, RESEARCH, RESULTS
from src.study_io import load, save


PACKETS = {
    "episode-pilot": ("fictional_episodes_pilot.json", "fictional_episodes_independent_reference.json"),
    "episode-extension": ("fictional_episodes_extension.json", "fictional_episodes_extension_independent_reference.json"),
    "navigation-pilot": ("source_navigation_pilot.json", "source_navigation_independent_reference.json"),
    "navigation-extension": ("source_navigation_extension.json", "source_navigation_extension_independent_reference.json"),
    "joint-pilot": ("source_navigation_pilot.json", "source_navigation_independent_reference.json"),
    "identity-scope": ("episode_identity_scope_challenge.json", "episode_identity_scope_independent_reference.json"),
    "signal-exchange": ("signal_exchange_seeds.json", None),
    "interaction-scope": ("interaction_scope_worlds.json", "interaction_scope_independent_reference.json"),
    "identity-bridge": ("identity_bridge_worlds.json", "identity_bridge_independent_reference.json"),
    "variable-routes": ("variable_route_worlds.json", "variable_route_independent_reference.json"),
    "joint-transfer": ("interaction_scope_worlds.json", "interaction_scope_independent_reference.json",
                       ("variable_route_worlds.json", "variable_route_independent_reference.json")),
    "prefix-transfer": ("prefix_transfer_worlds.json", "prefix_transfer_independent_reference.json"),
    "evidence-combination": ("prefix_transfer_worlds.json", "prefix_transfer_independent_reference.json"),
    "withdrawal-review": ("natural_calibration_worlds.json", "natural_calibration_independent_reference.json"),
    "reading-length": ("natural_calibration_worlds.json", "natural_calibration_independent_reference.json"),
    "interaction-channels": ("core_transfer_worlds.json", "core_transfer_independent_reference.json"),
    "open-occurrences": ("natural_calibration_worlds.json", "natural_calibration_independent_reference.json",
                         ("core_transfer_worlds.json", "core_transfer_independent_reference.json")),
}


def fingerprint(path):
    content = path.read_bytes()
    return {"path": path.relative_to(ROOT).as_posix(), "bytes": len(content), "sha256": sha256(content).hexdigest()}


def describe(stage, data, reference, *additional):
    authored = RESEARCH / data
    pieces = load(authored)
    files = {"authoring_bundle": fingerprint(authored)}
    if reference and (RESEARCH / reference).is_file():
        files["independent_reference"] = fingerprint(RESEARCH / reference)
    elif reference and (RESULTS / f"{stage}.json").is_file():
        raise ValueError(f"Missing independent reference for archived stage {stage}")
    if additional:
        files["additional_source_sets"] = [{"authoring_bundle": fingerprint(RESEARCH / corpus),
                                            "independent_reference": fingerprint(RESEARCH / independent)}
                                           for corpus, independent in additional]
    verified = []
    for path in sorted((LOCAL / stage).rglob("receipt.json")):
        checked = inputs(path.parent)
        receipt = checked[0]
        verified.append({"receipt": fingerprint(path), "input": fingerprint(path.parent / "input.json"),
                         "answer": fingerprint(path.parent / receipt["answer_path"])})
    outcomes = RESULTS / f"{stage}.json"
    registered = complete = None
    if outcomes.exists():
        result = load(outcomes)
        registered = result["registered"]
        complete = result["verified"] == registered == len(verified)
        files["aggregate"] = fingerprint(outcomes)
    cases = pieces.get("worlds", pieces.get("seeds", [])) + [world for corpus, _ in additional for world in load(RESEARCH / corpus)["worlds"]]
    return {"assets": files, "synthetic_groups": len({case.get("family", case["id"]) for case in cases}),
            "visible_case_versions": len(cases),
            "registered_physical_calls": registered, "aggregate_matches_verified_count": complete,
            "retained_packets": verified,
            "trajectories": [fingerprint(p) for p in sorted((LOCAL / stage).rglob("*-trajectory.json"))]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-complete", action="store_true", help="Fail if any registered V10 batch is absent or incomplete")
    args = parser.parse_args()
    stages = {name: describe(name, *paths) for name, paths in PACKETS.items()}
    incomplete = [name for name, stage in stages.items() if not stage["aggregate_matches_verified_count"]]
    if args.require_complete and incomplete:
        parser.exit(1, f"Incomplete batches: {', '.join(incomplete)}\n")
    save(LOCAL / "dataset_evidence_manifest.json", {
        "schema": 1, "scope": "private synthetic development", "incomplete": incomplete,
        "access": "Authoring bundles contain hidden references. Provide the reader only its saved input packet.",
        "stages": stages,
    })
    print({name: len(stage["retained_packets"]) for name, stage in stages.items()})


if __name__ == "__main__":
    main()
