"""Separate starting-account and subsequent page-search gaps over all legal paths."""

from functools import lru_cache
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_natural_calibration import BLIND, REFERENCE
from scripts.v10_data_audit import audit_visible_states, same_kind_auc
from scripts.v10_study import RESULTS
from src.study_io import digest, load, save
from src.v10_navigation import Navigation, available_facts, interaction_rank


def audit(world, reference):
    env = Navigation(world)
    targets = [event | {"fields": {name: event["fields"][name] for name in ("participation", "role")}}
               for event in reference["events"]]
    strength = {row["name"]: row["strength"] for row in reference["relations"]}
    roots = frozenset(env.roots)
    initial = available_facts(targets, env.lines(env.roots))
    starts = env.options(env.roots)
    witness_ids = {line for event in targets for field in event["fields"].values()
                   for witness in field["supports"] for line in witness}
    account_checks = {}
    root_pages = env.observation(env.roots)["pages"]
    for author in strength:
        comments_per_post = [sum(line.get("speaker") == author for line in page["lines"]) for page in root_pages]
        account_checks[author] = {"independent_relationship": strength[author],
                                  "root_posts_with_comments": sum(n > 0 for n in comments_per_post),
                                  "root_comments": sum(comments_per_post),
                                  "best_acquisition_with_only_this_author": max(
                                      len(available_facts(targets, env.lines(path)) - initial)
                                      for path in env.search({author}))}
    line_shapes = {page["id"]: [(len(line["text"]), line["id"] in witness_ids) for line in page["lines"]]
                   for page in world["pages"]}

    @lru_cache(maxsize=None)
    def outcomes(opened, left):
        choices = env.options(sorted(opened)) if left else []
        if not choices:
            acquired = available_facts(targets, env.lines(opened)) - initial
            return len(acquired), float(len(acquired))
        more = [outcomes(opened | {option["to"]}, left - 1) for option in choices]
        return max(value[0] for value in more), sum(value[1] for value in more) / len(more)

    horizons = {}
    menus = {}
    for budget in range(1, env.budget + 1):
        targets_by_first = []
        for option in starts:
            maximum, uniform = outcomes(roots | {option["to"]}, budget - 1)
            targets_by_first.append({"page": option["to"], "author": option["author"],
                                     "root_relationship": strength[option["author"]],
                                     "max_acquisition_after_first": maximum, "uniform_after_first": uniform})
        path = env.roots
        for _ in range(budget):
            choices = interaction_rank(env.observation(path))
            if not choices:
                break
            path = (*path, choices[0]["to"])
        completed = available_facts(targets, env.lines(path)) - initial
        upper, uniform = outcomes(roots, budget)
        upper_after_interaction_first = next((r["max_acquisition_after_first"] for r in targets_by_first
                                             if r["page"] == path[len(env.roots)]), 0) if starts else 0
        horizons[budget] = {"unrestricted_max": upper, "uniform_mean": uniform, "interaction_acquired": len(completed),
                            "interaction_start_gap": upper - upper_after_interaction_first,
                            "interaction_later_gap": upper_after_interaction_first - len(completed),
                            "interaction_path": path}
        menus[budget] = targets_by_first
    return {"by_budget": horizons, "bounds_conditioned_on_first_public_entry": menus,
            "relationship_and_value": account_checks, "length_only_discrimination_within_page": same_kind_auc(line_shapes),
            "access_audit": audit_visible_states(world, env)}


def main():
    material = load(BLIND)["worlds"]
    labels = load(REFERENCE)
    if digest(material) != labels["blind_material_sha"]:
        raise ValueError("Audit material and independent reference must agree")
    by_id = {row["id"]: row for row in labels["worlds"]}
    analyses = {world["id"]: audit(world, by_id[world["id"]]) for world in material}
    aggregate = {}
    for budget in range(1, 7):
        rows = [world["by_budget"][budget] for world in analyses.values()]
        aggregate[budget] = {key: sum(row[key] for row in rows) for key in (
            "unrestricted_max", "uniform_mean", "interaction_acquired", "interaction_start_gap", "interaction_later_gap")}
    format_checks = [row["length_only_discrimination_within_page"] for row in analyses.values()]
    pairs = sum(row["comparable_positive_negative_pairs"] for row in format_checks)
    format_auc = sum(row["comparable_positive_negative_pairs"] * (row["auc"] or 0) for row in format_checks) / pairs if pairs else None
    path = RESULTS / "natural_calibration_navigation_audit.json"
    save(path, {"worlds": analyses, "four_world_totals": aggregate, "new_reader_calls": 0,
                "same_page_length_vs_target_witness": {"auc": format_auc, "comparable_positive_negative_pairs": pairs},
                "scope": "Developer-only exact graph check. Every attainable path is included by its open-page set. "
                         "Initial author identity does not give access to future content. Uniform is an expectation over "
                         "uniformly sampled legal actions, not over terminal page sets. Length compares witness lines of "
                         "known target fields to other lines on the same page. Group totals are descriptive."})
    print(aggregate)


if __name__ == "__main__":
    main()
