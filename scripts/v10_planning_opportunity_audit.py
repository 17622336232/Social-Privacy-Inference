"""Replay actual planning states and separate budget calibration from entry opportunity."""

from collections import Counter
from itertools import combinations
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_variable_routes as variable
from scripts.v10_replay import variable_replay
from scripts.v10_study import RESULTS
from src.study_io import load, save
from src.v10_navigation import Navigation, available_facts


def sums(plans):
    estimates = Counter()
    for plan in plans:
        for entry, cost in plan["entries"].items():
            estimates.setdefault(entry, 1)
            estimates[entry] += cost - 1
    return estimates


def event_anchor_map(events, initial):
    mapping = {}
    for event in events:
        for line in event["member_lines"]:
            mapping.setdefault(line, set()).add(event["id"])
    by_event = {e["id"]: e for e in events}

    def from_plan(plan):
        ids = mapping.get(plan["anchor"], set())
        if len(ids) != 1:
            return None
        event, = ids
        name = plan["field"]
        if not by_event[event]["fields"].get(name, {}).get("supports") or (event, name) in initial:
            return None
        return event, name

    return from_plan


def future_from_entries(env, entries):
    allowed = set(entries)
    stack = list(entries)
    while stack:
        for edge in env.public[stack.pop()]["links"]:
            if edge["to"] not in allowed:
                allowed.add(edge["to"])
                stack.append(edge["to"])
    return allowed


def audited_states(world, events, moves):
    env = Navigation(world)
    path = env.roots
    initial = available_facts(events, env.lines(path))
    known_states = [(set(visible), available_facts(events, env.lines(visible)) - initial) for visible in env.search()]
    claim = event_anchor_map(events, initial)
    rows = []
    for paid, step in enumerate(moves, 1):
        visible = set(path)
        shown = env.observation(path)
        order = {link["to"]: i for i, link in enumerate(shown["choices"])}
        remainder = shown["remaining_visits"]
        continuing = [(reachable - visible, facts) for reachable, facts in known_states if visible <= reachable]
        best_after = {entry: max(len(facts) for addendum, facts in continuing if entry in addendum) for entry in order}
        original = step["selected"] if "selected" in step else step["to"]
        nominal = step["decision"].get("parsed_plans", [])
        claims = [claim(plan) for plan in nominal]
        budget_choices = {original}
        exact_ranked = []
        if nominal and all(claims):
            for count in range(1, len(nominal) + 1):
                for subset in combinations(zip(nominal, claims), count):
                    plans, targets = zip(*subset)
                    if len(set(targets)) != count:
                        continue
                    estimates = sums(plans)
                    entries = estimates.keys()
                    estimate = sum(estimates.values())
                    if estimate <= remainder:
                        budget_choices.update(entries)
                    descendants = future_from_entries(env, entries)
                    costs = [len(addendum) for addendum, facts in continuing
                             if entries <= addendum <= descendants and set(targets) <= facts]
                    if not costs:
                        continue
                    chosen = min(entries, key=lambda entry: (estimates[entry], order[entry]))
                    exact_ranked.append((sum(plan["confidence"] for plan in plans), -min(costs), -order[chosen],
                                         chosen, estimate, min(costs)))
        entry_only = max(budget_choices, key=lambda entry: (best_after[entry], -order[entry]))
        oracle = max(order, key=lambda entry: (best_after[entry], -order[entry]))
        expected = max(exact_ranked, default=None)
        rows.append({
            "paid_step": paid, "remaining": remainder, "all_legal_entries": len(order),
            "plan_count": len(nominal), "uniquely_mapped_plan_count": sum(key is not None for key in claims),
            "actual": [original, best_after[original]],
            "entry_only_among_nominally_affordable": [entry_only, best_after[entry_only]],
            "all_legal_entry_upper_bound": [oracle, best_after[oracle]],
            "calibrated_plan": {"chosen": expected[3], "upper_bound": best_after[expected[3]],
                                "predicted_paid_visits": expected[4], "exact_paid_visits": expected[5]} if expected else None,
        })
        path = (*path, original)
    return rows


def main(prefix=False):
    if prefix:
        from scripts.v10_prefix_result import CORPUS, REFERENCE, replay
        phase = "prefix-transfer"
    else:
        CORPUS, REFERENCE, replay = variable.CORPUS, variable.REFERENCE, variable_replay
        phase = "variable-routes"
    frozen = load(RESULTS / f"{phase}.json")
    verified = replay()
    if (verified["recomputed_model_receipts"], verified["complete_policy_worlds"]) != (
        frozen["registered"], frozen["registered_cells"]
    ):
        raise ValueError("Every archived hard-plan state must be verified")
    references = {r["id"]: r["events"] for r in load(REFERENCE)["worlds"]}
    all_rows = {}
    counts = Counter()
    for world in load(CORPUS)["worlds"]:
        key = world["id"]
        runs = frozen["worlds"][key]
        arm = runs["completion"] if prefix else runs["policies"]["completion"]
        rows = audited_states(world, references[key], arm["moves"])
        all_rows[key] = rows
        for row in rows:
            cost = row["calibrated_plan"]
            actual = row["actual"][1]
            counts.update({
                "all_states": 1, "has_parseable_plans": row["plan_count"] > 0,
                "all_plans_mapped": row["plan_count"] > 0 and row["plan_count"] == row["uniquely_mapped_plan_count"],
                "calibration_possible": cost is not None,
                "calibrated_choice_has_more_opportunity": cost is not None and cost["upper_bound"] > actual,
                "calibrated_choice_has_less_opportunity": cost is not None and cost["upper_bound"] < actual,
                "entry_only_changes_opportunity": row["entry_only_among_nominally_affordable"][1] > actual,
                "some_legal_entry_has_more_opportunity": row["all_legal_entry_upper_bound"][1] > actual,
            })
    save(RESULTS / f"{phase}_planning_identification.json", {
        "by_world_and_archived_state": all_rows, "counts": counts, "verified": verified,
        "scope": ("One-step opportunity under perfect-information continuation, not actual alternative performance. "
                  "Calibration only applies when all reported plans map to one visible event anchor and a truly new field. "
                  "It uses complete evidence within the closure of the nominated entries. "
                  "The affordable-entry contrast is restricted to legal prefixes with recognized and nominally viable plans. "
                  "No claim of indistinguishable inputs follows from an oracle advantage."),
    })


if __name__ == "__main__":
    main(prefix="--prefix" in sys.argv[1:])
