"""Export the two-author fictional calibration cohort without exposing its references."""

from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_prefix_corpus import build
from scripts.v10_study import LOCAL, RESEARCH, RESULTS
from src.study_io import digest, load, save
from src.v10_episodes import visible_ids
from src.v10_navigation import Navigation, available_facts, interaction_rank


SEEDS = tuple(RESEARCH / f"natural_calibration_seeds_{author}.json" for author in ("a", "b"))
CORPUS = RESEARCH / "natural_calibration_worlds.json"
BLIND = LOCAL / "natural_calibration_reference_blind.json"
DESIGN_AUDIT = RESULTS / "natural_calibration_design.json"
REFERENCE = RESEARCH / "natural_calibration_independent_reference.json"


def check_seed(seed):
    page_ids = [page["id"] for page in seed["pages"]]
    lines = {line["id"]: line for page in seed["pages"] for line in page["lines"]}
    if len(set(page_ids)) != len(page_ids) or len(lines) != sum(len(page["lines"]) for page in seed["pages"]):
        raise ValueError(f"Repeated page or line in {seed['id']}")
    if any(line.get("reply_to") is not None and (
            line["reply_to"] not in lines or line["reply_to"] == key
            or lines[line["reply_to"]]["date"] > line["date"]) for key, line in lines.items()):
        raise ValueError(f"Invalid reply in {seed['id']}")


def coverage(world):
    env = Navigation(world)
    all_sets = list(env.search())
    if set().union(*map(set, all_sets)) != env.public.keys():
        raise ValueError(f"An authored page is unreachable in {world['id']}")
    visible_ids(world["pages"])
    targets = [event | {"fields": {field: event["fields"][field] for field in ("participation", "role")}}
               for event in world["events"]]
    initial = available_facts(targets, env.lines(env.roots))
    counts = {n: Counter() for n in range(env.budget + 1)}
    for path in all_sets:
        acquired = available_facts(targets, env.lines(path)) - initial
        counts[len(path) - len(env.roots)][len(acquired)] += 1
    first = [{"page": option["to"], "author": option["author"]} for option in interaction_rank(env.observation(env.roots))]
    return {"pages": len(env.public), "legal_page_sets": len(all_sets), "interaction_order_at_start": first,
            "author_reference_new_target_fact_histogram_by_paid_visits": counts}


def main():
    worlds = []
    visible = []
    for source in SEEDS:
        seeds = load(source)["worlds"]
        if len(seeds) != 2 or len({seed["language"] for seed in seeds}) != 1:
            raise ValueError(f"Each author provides two separate worlds in one language: {source.name}")
        for seed in seeds:
            check_seed(seed)
            world, reader = build(seed)
            worlds.append(world)
            visible.append(reader)
    if len({world["id"] for world in worlds}) != 4 or {world["language"] for world in worlds} != {"zh", "en"}:
        raise ValueError("Expected four distinct worlds from two languages")
    audit = {world["id"]: coverage(world) for world in worlds}
    save(CORPUS, {"worlds": worlds})
    save(BLIND, {"worlds": visible})
    save(DESIGN_AUDIT, {"worlds": audit, "visible_sha256": digest(visible), "new_reader_calls": 0,
                        "scope": "Design coverage from author references; not an independent outcome or a method score."})
    print(f"Exported {len(visible)} fictional worlds and a reference-free packet.")


if __name__ == "__main__":
    main()
