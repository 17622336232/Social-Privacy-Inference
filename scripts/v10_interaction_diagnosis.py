"""Explain whether a legal third-account visit blocked a fully observed evidence route."""

from collections import Counter
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_interaction_corpus import CORPUS, REFERENCE
from scripts.v10_study import RESULTS
from scripts.v9_study import controller_receipt
from src.study_io import load, save
from src.v10_navigation import Navigation, available_facts


def successive_authors(environment, path):
    stages = {}
    for i, name in enumerate(path[len(environment.roots):], start=1):
        stages.setdefault(environment.public[name]["author"], i)
    return stages


def main():
    report_path = RESULTS / "interaction-scope.json"
    report = load(report_path)
    if report["complete_cells"] != report["registered_cells"]:
        raise ValueError("Do not diagnose a running or incomplete interaction batch")
    references = {r["id"]: r for r in load(REFERENCE)["worlds"]}
    details = {}
    total = Counter()
    for world in load(CORPUS)["worlds"]:
        key = world["id"]
        env = Navigation(world)
        reference = references[key]
        cells = report["worlds"][key]["policies"]
        base, rival = cells["gap"], cells["reserve"]
        author_visit = successive_authors(env, base["path"])
        reserve_visit = successive_authors(env, rival["path"])
        if list(author_visit)[:2] != list(reserve_visit) or rival["completed_routes"] != 2:
            raise ValueError(f"Expected a full six-page closure of the same first two accounts in {key}")
        initial = available_facts(reference["events"], env.lines(env.roots))
        selected = set(reserve_visit)
        closure = set(env.roots) | {p["id"] for p in world["pages"] if p["author"] in selected}
        possible = available_facts(reference["events"], env.lines(env.public)) - initial
        closed = available_facts(reference["events"], env.lines(closure)) - initial
        observed = {tuple(field) for field in rival["opportunity"]["acquired"]}
        if closed != observed:
            raise ValueError(f"Visited closed branches differ from acquired ledger in {key}")
        support_by_account = {}
        for relation in reference["relations"]:
            author = relation["name"]
            branch = env.lines([p["id"] for p in world["pages"] if p["author"] == author])
            support_by_account[author] = {"blind_relation": relation["strength"],
                "has_a_minimal_witness_piece": any(line in branch for event in reference["events"]
                    for field in ("participation", "role") for cites in event["fields"][field]["supports"] for line in cites),
                "can_support_new_fact_alone": bool(available_facts(reference["events"], env.lines(env.roots) | branch) - initial)}
        gained = len(closed) - len(base["opportunity"]["acquired"])
        details[key] = {"stratum": world["stratum"], "base_account_first_visits": author_visit,
                        "first_two_accounts": list(reserve_visit), "third_account_paid_visit": list(author_visit.values())[2] if len(author_visit) == 3 else None,
                        "reserve_acquired": sorted(closed), "unacquirable_after_first_two_accounts": sorted(possible - closed),
                        "physical_completed_routes": {arm: cell["completed_routes"] for arm, cell in cells.items()},
                        "observed_acquisition_difference": gained, "root_relation_and_later_disclosure": support_by_account}
        total.update({"worlds": 1, "base_touched_third": len(author_visit) == 3, "reserve_added_correct_new_facts": gained,
                      "missing_in_chosen_closure_worlds": bool(possible - closed), "no_increment_worlds": not possible})
    output = RESULTS / "interaction_diagnosis.json"
    save(output, {"summary": dict(total), "worlds": details,
        "rule_equivalence": "In equal three-click branches and a six-page budget, completing two branches is possible exactly until a third is begun. The constraint coincides with a two-account cap. It is not evidence of superiority over that simpler rule.",
        "formal_unlocked": False, "project_complete": False})
    if os.getenv("SPI_STUDY_RECEIPT"):
        controller_receipt("BATCH_COMPLETE", [output, report_path], detail={"worlds": total["worlds"],
                           "base_touched_third": total["base_touched_third"], "project_complete": False})


if __name__ == "__main__":
    main()
