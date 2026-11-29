"""Exact four-page test of visible entry-label length in isolated fictional worlds."""

from collections import defaultdict
from fractions import Fraction
from functools import lru_cache
from math import isclose
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_natural_calibration import BLIND, REFERENCE
from scripts.v10_study import RESULTS
from scripts.v9_study import controller_receipt
from src.study_io import digest, load, save
from src.v10_navigation import Navigation, available_facts


BUDGET = 4
MINIMUM_TOTAL_GAIN = 1


def description(entry, include_names=False):
    label, author = entry["label"].strip(), entry["author"].strip()
    title = label.casefold().replace("’", "'")
    name = author.casefold().replace("’", "'")
    if not include_names and title in {name, f"{name}'s page", f"{author}的主页".casefold()}:
        return ""
    return label


def movement_weights(choices, policy):
    if policy == "uniform":
        return {entry["to"]: Fraction(1, len(choices)) for entry in choices}
    pools = defaultdict(list)
    result = {}
    for entry in choices:
        label = description(entry, include_names=policy == "all_labels")
        if label:
            pools[entry["kind"]].append((entry["to"], len(label)))
        else:
            result[entry["to"]] = Fraction(1, len(choices))
    for pool in pools.values():
        longest = max(length for _, length in pool)
        selected = [page for page, length in pool if length == longest]
        result.update({page: Fraction(len(pool), len(choices) * len(selected)) for page in selected})
    return result


def evaluate(world, events, previous):
    env = Navigation(world | {"budget": BUDGET})
    targets = [event | {"fields": {field: event["fields"][field] for field in ("participation", "role")}}
               for event in events]
    initial = available_facts(targets, env.lines(env.roots))

    @lru_cache(maxsize=None)
    def expectation(opened, policy):
        legal = env.options(sorted(opened)) if len(opened) - len(env.roots) < BUDGET else []
        if not legal:
            return Fraction(len(available_facts(targets, env.lines(opened)) - initial))
        weights = movement_weights(legal, policy)
        kind_by_page = {entry["to"]: entry["kind"] for entry in legal}
        for kind in set(kind_by_page.values()):
            observed = sum(probability for page, probability in weights.items() if kind_by_page[page] == kind)
            expected = Fraction(list(kind_by_page.values()).count(kind), len(legal))
            if observed != expected:
                raise ValueError("The probe changed the probability of a page type")
        return sum(weight * expectation(opened | {page}, policy) for page, weight in weights.items())

    start = frozenset(env.roots)
    uniform, primary, sensitivity = [expectation(start, policy) for policy in ("uniform", "description", "all_labels")]
    if not isclose(float(uniform), previous["uniform_mean"]):
        raise ValueError("Uniform baseline disagrees with the independent navigation audit")
    opportunities = []
    for path in env.search():
        legal = env.observation(path)["choices"]
        if legal and movement_weights(legal, "uniform") != movement_weights(legal, "description"):
            opportunities.append(len(path) - len(env.roots))
    return {"exact": {"uniform": str(uniform), "description": str(primary), "all_labels": str(sensitivity),
                      "description_minus_uniform": str(primary - uniform)},
            "uniform_mean": float(uniform), "description_mean": float(primary), "all_labels_mean": float(sensitivity),
            "description_minus_uniform": float(primary - uniform),
            "interaction_acquired": previous["interaction_acquired"], "upper_bound": previous["unrestricted_max"],
            "reachable_states_with_length_choice": len(opportunities),
            "earliest_informative_paid_visits": min(opportunities, default=None)}


def main():
    worlds = load(BLIND)["worlds"]
    refs = load(REFERENCE)
    prior = load(RESULTS / "natural_calibration_navigation_audit.json")
    if len(worlds) != 4 or refs["blind_material_sha"] != digest(worlds):
        raise ValueError("Need all four preselected fictional worlds and their frozen independent references")
    events = {row["id"]: row["events"] for row in refs["worlds"]}
    rows = {w["id"]: evaluate(w, events[w["id"]], prior["worlds"][w["id"]]["by_budget"][str(BUDGET)]) for w in worlds}
    deltas = [Fraction(row["exact"]["description_minus_uniform"]) for row in rows.values()]
    total = sum(deltas)
    positives = sum(delta > 0 for delta in deltas)
    result = {"budget": BUDGET, "worlds": rows, "independent_worlds": len(worlds),
              "total_description_minus_uniform": float(total), "total_description_minus_uniform_exact": str(total),
              "worlds_with_positive_gain": positives, "development_signal": total >= MINIMUM_TOTAL_GAIN and positives > 1,
              "post_visit_same_page_length_audit": prior["same_page_length_vs_target_witness"],
              "new_reader_calls": 0, "formal_test_used": False}
    path = RESULTS / "visible_length_probe.json"
    save(path, result)
    controller_receipt("BATCH_COMPLETE", [path], detail={"development_signal": result["development_signal"]})
    print(f"Total acquisition difference {total}; positive in {positives}/{len(worlds)} worlds.")


if __name__ == "__main__":
    main()
