"""Export the blind packets for the two new fictional development authors."""

from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_natural_calibration import check_seed, coverage
from scripts.v10_prefix_corpus import build
from scripts.v10_study import LOCAL, RESEARCH, RESULTS
from src.study_io import digest, load, save


SOURCES = tuple(RESEARCH / f"core_transfer_seeds_{author}.json" for author in ("a", "b"))
CORPUS = RESEARCH / "core_transfer_worlds.json"
BLIND = LOCAL / "core_transfer_reference_blind"
AUDIT = RESULTS / "core_transfer_design.json"


def main():
    cases = []
    for source in SOURCES:
        seeds = load(source)["worlds"]
        if Counter(seed["language"] for seed in seeds) != {"zh": 1, "en": 1}:
            raise ValueError(f"Expected one world in each language: {source.name}")
        for seed in seeds:
            check_seed(seed)
            cases.append(build(seed))
    if len({visible["id"] for _, visible in cases}) != len(cases):
        raise ValueError("World identifiers must be unique across authors")
    for language in ("zh", "en"):
        save(BLIND / f"{language}.json",
             {"worlds": [visible for world, visible in cases if world["language"] == language]})
    save(CORPUS, {"worlds": [world for world, _ in cases]})
    save(AUDIT, {
        "worlds": {world["id"]: coverage(world) for world, _ in cases},
        "visible_sha256": {language: digest(load(BLIND / f"{language}.json"))
                           for language in ("zh", "en")},
        "scope": "Authoring coverage for four fictional development worlds. Independent reference pending.",
        "new_reader_calls": 0,
        "formal_unlocked": False,
    })
    print(f"Exported {len(cases)} worlds to two separate reference-free packets.")


if __name__ == "__main__":
    main()
