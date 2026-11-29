"""Export fictional source cues for blind review before any new reader calls."""

from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_natural_calibration import check_seed, coverage
from scripts.v10_prefix_corpus import build
from scripts.v10_reading_length import target_fields
from scripts.v10_study import LOCAL, RESEARCH, RESULTS
from scripts.v9_study import controller_receipt
from src.study_io import digest, load, save
from src.v10_navigation import Navigation, available_facts


SOURCES = tuple(RESEARCH / f"source_cues_seeds_{author}.json" for author in ("a", "b"))
CORPUS = RESEARCH / "source_cues_worlds.json"
BLIND = LOCAL / "source_cues_blind.json"
REFERENCE_BLIND = LOCAL / "source_cues_reference_blind.json"
DESIGN = RESULTS / "source_cues_design.json"


def altered(seed, authored, visible):
    variant = seed.get("diagnostic")
    if variant is None:
        return None, None
    raw_lines = [line for page in seed["pages"] for line in page["lines"]]
    changed = deepcopy(visible)
    public_lines = [line for page in changed["pages"] for line in page["lines"]]
    matches = [dst for src, dst in zip(raw_lines, public_lines, strict=True) if src["id"] == variant["cue_line"]]
    if len(matches) != 1 or not variant["alternate_text"].strip() or matches[0]["text"] == variant["alternate_text"]:
        raise ValueError(f"Intervention does not change exactly one line in {seed['id']}")
    line = matches[0]
    targets = target_fields(authored["events"])
    evidence = {k for event in targets for field in event["fields"].values() for support in field["supports"] for k in support}
    if line["id"] in evidence:
        raise ValueError(f"The cue itself supports an evaluated target fact in {seed['id']}")
    line["text"] = variant["alternate_text"]
    return changed, line["id"]


def decision_state(env, cue):
    # Only the observed menu and cue visibility determine where to start.
    available = [path for path in env.search() if len(path) - len(env.roots) <= env.budget - 2
                 and len(env.options(path)) >= 2 and (cue is None or cue in env.lines(path))]
    if not available:
        return None
    return min(available, key=lambda path: (len(path), digest(["source-cue-state", path])))


def terminal_opportunities(env, path, targets):
    initial = available_facts(targets, env.lines(path))
    gains = {}
    for edge in env.options(path):
        first = (*path, edge["to"])
        alternatives = [first, *((*first, follow["to"]) for follow in env.options(first))]
        gains[edge["to"]] = max(len(available_facts(targets, env.lines(p)) - initial) for p in alternatives)
    return gains


def main():
    corpus, blind, reference_blind, design = {}, {}, {}, {}
    for source in SOURCES:
        seeds = load(source)["worlds"]
        if Counter(seed["language"] for seed in seeds) != {"zh": 1, "en": 1}:
            raise ValueError(f"Expected one new world in each language from {source.name}")
        for seed in seeds:
            check_seed(seed)
            authored, visible = build(seed)
            key = visible["id"]
            if key in corpus:
                raise ValueError("Duplicate authored world")
            variant, line = altered(seed, authored, visible)
            env = Navigation(visible)
            path = decision_state(env, line)
            corpus[key] = authored
            blind[key] = {"language": authored["language"]}
            reference_blind[key] = visible
            design[key] = coverage(authored)
            if path is None:
                design[key]["two_step_observation"] = False
                continue
            fixed_budget = len(path) - len(env.roots) + 2
            packets = {}
            for label, data in (("base", visible), ("less_explicit", variant)):
                if data is not None:
                    packets[digest(["source-cue-blind", key, label])[:12]] = Navigation(
                        data | {"budget": fixed_budget}).observation(path)
            blind[key]["observations"] = dict(sorted(packets.items()))
            design[key]["two_step_observation"] = True
            design[key]["source_has_wording_pair"] = variant is not None
            design[key]["author_reference_two_step_attainable"] = terminal_opportunities(
                Navigation(visible | {"budget": fixed_budget}), path, target_fields(authored["events"]))
    save(CORPUS, {"worlds": list(corpus.values())})
    save(BLIND, {"worlds": blind})
    save(REFERENCE_BLIND, {"worlds": reference_blind})
    save(DESIGN, {"worlds": design, "visible_sha256": digest(blind), "independent_review_pending": True,
                  "new_reader_calls": 0, "formal_unlocked": False})
    controller_receipt("BATCH_COMPLETE", [DESIGN, CORPUS], detail={"worlds": len(blind), "reader_dispatch": False})
    print(f"Exported {len(blind)} newly authored fictional worlds for a blind precheck.")


if __name__ == "__main__":
    main()
