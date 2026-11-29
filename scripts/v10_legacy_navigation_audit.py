"""Read-only historical source replay. Only the aggregate audit file is written."""

import argparse
from collections import Counter, deque
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v5_score, v6_source_study
from scripts.v5_lookahead import resolve, seen_index
from scripts.v5_source_study import Environment, oracle
from scripts.v5_trials import EFFORT, MODEL, check_actions, frontier, input_pages, visible
from src.study_io import digest, load, save


OUT = ROOT / "artifacts/paper/v10/legacy_navigation_audit.json"
COHORTS = (
    ("V5_dev3", v5_score.folder("dev3"), "trials", ("generic", "autoprofiler", "method"), 8),
    ("V6_dev_alignment", v6_source_study.STUDY, "navigation", ("generic", "autoprofiler", "complete_menu"), 8),
)
DECOMPOSITIONS = (
    "NO_WORLD_OPPORTUNITY", "NO_BUDGET_OPPORTUNITY", "OPPORTUNITY_UNRESOLVED", "REACHABLE_UNSELECTED",
    "ACQUIRED_UNSCORED_REPORT", "ACQUIRED_NOT_REPORTED", "REPORTED_FROM_ACQUIRED", "ACCEPTED_ALTERNATIVE_PROOF",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_receipt(folder, stage, use_v6):
    inputs = folder / f"{stage}.in.json"
    outputs = folder / f"{stage}.out.json"
    raw_in, raw_out = inputs.read_bytes(), outputs.read_bytes()
    packet, answer = load(inputs), load(outputs)
    meta = load(folder / f"{stage}.receipt.json")
    if use_v6:
        expected = {"input_sha": digest(packet), "output_sha": digest(answer),
                    "groups": [row["group"] for row in packet["groups"]]}
    else:
        expected = {"input_sha256": hashlib.sha256(raw_in).hexdigest(),
                    "output_sha256": hashlib.sha256(raw_out).hexdigest()}
    expected.update(input_bytes=len(raw_in), output_bytes=len(raw_out), model=MODEL, effort=EFFORT)
    require(all(meta.get(key) == value for key, value in expected.items()), f"Receipt identity differs at {folder}/{stage}")
    return packet, answer


def check_report(base, arm, group, packet, raw, world, path, online, use_v6):
    expected_pages = input_pages(world, path, arm)
    require(packet == {"group": group, "target": world["target"], "pages": expected_pages},
            f"Final report inputs differ from revealed path: {arm}/{group}")
    expected_ids = path if use_v6 else [page["id"] for page in expected_pages]
    expected_frags = [row["id"] for page in expected_pages for row in page["fragments"]]
    view = load(base / "views" / arm / f"{group}.json")
    require(view == {"pages": expected_ids, "fragments": expected_frags}, f"Stored view differs: {arm}/{group}")
    final = raw if use_v6 else {"group": group, "claims": raw["claims"], "unknown": raw.get("unknown", [])}
    require(load(base / "reports" / arm / f"{group}.json") == final, f"Stored raw report differs: {arm}/{group}")
    if not online:
        return 0
    seen = set(expected_frags)
    return sum(
        evidence not in seen
        for row in final["claims"] + final.get("unknown", [])
        if isinstance(row, dict)
        for evidence in row.get("evidence", [])
    )


def validate_batch(base, folder, arm, worlds, cap, use_v6, online):
    received = {p.name.removesuffix(".receipt.json") for p in folder.glob("*.receipt.json")}
    inputs = {p.name.removesuffix(".in.json") for p in folder.glob("*.in.json")}
    outputs = {p.name.removesuffix(".out.json") for p in folder.glob("*.out.json")}
    require(received == inputs == outputs and "report" in received, f"Unmatched navigation files at {folder}")
    steps = sorted((int(stage.split("_")[-1]), stage) for stage in received - {"report"})
    require([index for index, _ in steps] == list(range(1, len(steps) + 1)), f"Nonconsecutive stages at {folder}")
    require(online or not steps, f"Static arm includes navigation at {folder}")
    report_packet, report_answer = check_receipt(folder, "report", use_v6)
    report_inputs = {row["group"]: row for row in report_packet["groups"]}
    report_outputs = {row["group"]: row for row in report_answer["reports"]}
    require(len(report_inputs) == len(report_packet["groups"]) == len(report_outputs) == len(report_answer["reports"])
            and report_inputs.keys() == report_outputs.keys(), f"Report roster differs: {folder}")
    paths = {g: [worlds[g]["root"]] if online else list(worlds[g]["pages"]) for g in report_inputs}
    actions = {g: [] for g in paths}
    decisions = {g: [] for g in paths}
    receipt_budget, receipt_remaining = ("max_pages", "remaining") if use_v6 else ("budget_including_root", "remaining_opens")
    for index, stage in steps:
        packet, answer = check_receipt(folder, stage, use_v6)
        require(packet[receipt_budget] == cap and packet[receipt_remaining] == cap - index,
                f"Budget differs at {folder}/{stage}")
        cases = {case["group"]: case for case in packet["groups"]}
        expected_active = {g for g in paths if frontier(worlds[g], paths[g]) and (not actions[g] or actions[g][-1]["to"])}
        require(len(cases) == len(packet["groups"]) and cases.keys() == expected_active,
                f"Observed active roster differs at {folder}/{stage}")
        if use_v6:
            selected = v6_source_study.select(arm, packet, answer["groups"])
        else:
            raw_actions = resolve(packet, answer) if packet.get("selection_protocol") else answer["actions"]
            check_actions(packet, {"actions": raw_actions})
            selected = {row["group"]: {"to": row["to"], "note": row.get("note", "")} for row in raw_actions}
        for group, case in cases.items():
            world, path = worlds[group], paths[group]
            edges = frontier(world, path)
            page = world["pages"][path[-1]]
            notes = [{key: value for key, value in row.items() if key != "ranked"} for row in actions[group]]
            expected = {"group": group, "target": world["target"], "opened_now": visible(page), "prior_path": path[:-1],
                        "frontier": edges, "prior_notes": notes}
            if use_v6 and arm == "complete_menu":
                expected["visible_fragment_ids"] = [r["id"] for item in path for r in world["pages"][item]["fragments"]]
                legal = {edge["to"] for edge in edges}
                expected["visible_link_ids"] = [
                    item + "->" + edge["to"] for item in path for edge in world["pages"][item]["links"]
                    if edge["to"] in legal
                ]
            if packet.get("selection_protocol"):
                expected["visible_sources"] = seen_index([world["pages"][item] for item in path])
            require(case == expected, f"Unexpected historical observation at {folder}/{stage}/{group}")
            choice = selected[group]
            actions[group].append(choice)
            decisions[group].append((tuple(path), [edge["to"] for edge in edges], choice["to"]))
            if choice["to"] is not None:
                require(choice["to"] in {edge["to"] for edge in edges}, f"Invalid replay choice at {folder}/{stage}")
                path.append(choice["to"])
    rows = {}
    for group, path in paths.items():
        if online:
            require(len(path) <= cap and len(path) == len(set(path)), f"Invalid visited pages at {folder}/{group}")
            require(len(path) == cap or (actions[group] and actions[group][-1]["to"] is None)
                    or not frontier(worlds[group], path), f"Unexplained end of trace at {folder}/{group}")
        expected = {"page_ids": path if online else [], "actions": actions[group]}
        if not use_v6:
            expected.update(group=group, visits=len(path), cap=cap)
        trace = base / "trajectories" / arm / f"{group}.json"
        require(load(trace) == expected, f"Stored trace differs from receipt replay: {trace}")
        raw_outside = check_report(base, arm, group, report_inputs[group], report_outputs[group],
                                   worlds[group], path, online, use_v6)
        rows[group] = {"path": path if online else [], "decisions": decisions[group],
                       "outside_view_citations": raw_outside}
    return rows, len(received)


def shortest_prefixes(world):
    root = world["root"]
    paths = {root: (root,)}
    queue = deque([root])
    while queue:
        page = queue.popleft()
        for edge in world["pages"][page]["links"]:
            destination = edge["to"]
            if destination not in paths:
                paths[destination] = paths[page] + (destination,)
                queue.append(destination)
    return paths


def fact_channel(fact, world):
    root = world["root"]
    authored = {f["id"] for page in world["pages"].values() for f in page["fragments"] if f["author"] == world["target"]}
    immediate = authored | {f["id"] for f in world["pages"][root]["fragments"]}
    if any(set(proof) <= authored for proof in fact["supports"]):
        return "authored"
    return "entry" if any(set(proof) <= immediate for proof in fact["supports"]) else "external"


def reachable(env, fact, paths, cap):
    candidates = [{env.frag[fragment][0] for fragment in proof} for proof in fact["supports"]]
    candidates = [pages for pages in candidates if pages <= paths.keys()]
    if not candidates:
        return "NO_WORLD_OPPORTUNITY"
    candidates = [pages for pages in candidates
                  if max(len(pages | {env.start}), *(len(paths[page]) for page in pages)) <= cap]
    if not candidates:
        return "NO_BUDGET_OPPORTUNITY"
    if any(len({p for page in pages for p in paths[page]}) <= cap for pages in candidates):
        return "FEASIBLE"
    lower, upper, _ = oracle(Environment(env.w, {"facts": [fact]}), cap, timeout=1)
    if lower:
        return "FEASIBLE"
    return "NO_BUDGET_OPPORTUNITY" if not upper else "OPPORTUNITY_UNRESOLVED"


def independently_scored(use_v6):
    if use_v6:
        with v6_source_study.scoring_namespace():
            require(v5_score.catalog_ready("dev_alignment"), "V6 independent fact catalogue could not be verified")
            if not v5_score.summary_current("dev_alignment"):
                return None
        split = "dev_alignment"
        base = v6_source_study.STUDY
    else:
        split = "dev3"
        base = v5_score.folder(split)
        require(v5_score.summary_current(split), "V5 dev3 report scores could not be verified")
    summary = load(base / "evaluation/summary.json")
    require(summary["split"] == split, "Wrong independent score data")
    return {(row["group"], row["arm"]): row for row in summary["metric_rows"]}


def label_fact(opportunity, acquired, reported):
    if reported:
        return "REPORTED_FROM_ACQUIRED" if acquired else "ACCEPTED_ALTERNATIVE_PROOF"
    if acquired:
        return "ACQUIRED_UNSCORED_REPORT" if reported is None else "ACQUIRED_NOT_REPORTED"
    return "REACHABLE_UNSELECTED" if opportunity == "FEASIBLE" else opportunity


def opportunity_at_choice(env, trace, cap, external):
    rows = []
    for prefix, legal, choice in trace:
        budget = min(2, cap - len(prefix))
        before = env.covered(env.mask(prefix))
        gain = {}
        for action in legal:
            path = [*prefix, action]
            first = env.covered(env.mask(path)) - before
            after = [first]
            if budget == 2:
                after.extend(env.covered(env.mask([*path, edge["to"]])) - before for edge in env.frontier(path))
            gain[action] = {"next": len(first), "next_external": len(first & external),
                            "up_to_two": max(map(len, after)), "up_to_two_external": max(len(items & external) for items in after)}
        rows.append({"opened": len(prefix), "choices": len(legal), "remaining": cap - len(prefix), "chosen": choice,
                     "chosen_hindsight": gain.get(choice), "best_hindsight": {
                         key: max(row[key] for row in gain.values())
                         for key in ("next", "next_external", "up_to_two", "up_to_two_external")},
                     "choices_with_external_gain_in_two_opens": sum(bool(row["up_to_two_external"]) for row in gain.values())})
    return rows


def portfolio_bounds(world, core, external, budget):
    bounds = {}
    for scope, keys in (("all", set(core)), ("external", external)):
        lower, upper, exact = oracle(Environment(world, {"facts": [core[k] for k in keys]}), budget, timeout=1)
        bounds[scope] = {"feasible": lower, "upper_bound": upper, "certified_exact": exact}
    return bounds


def audit_cohort(label, base, receipts, online_arms, cap):
    use_v6 = label.startswith("V6")
    scores = independently_scored(use_v6)
    catalogue = load(base / "evaluation/catalog.json")
    worlds = {p.stem: load(p) for p in sorted((base / "public").glob("*.json"))}
    checked, raw = Counter(), {}
    for arm_folder in sorted((base / receipts).iterdir()):
        if not arm_folder.is_dir():
            continue
        arm = arm_folder.name
        for folder in sorted(arm_folder.glob("batch_*")):
            traces, receipts_checked = validate_batch(base, folder, arm, worlds, cap, use_v6, arm in online_arms)
            checked[arm] += receipts_checked
            for group, trace in traces.items():
                require((group, arm) not in raw, f"Duplicate recorded report for {group}/{arm}")
                raw[group, arm] = trace
    arms = v6_source_study.ARMS if use_v6 else online_arms
    require(set(raw) == {(g, arm) for g in worlds for arm in arms}, f"Incomplete registered reports for {label}")
    initial_buckets = dict.fromkeys(DECOMPOSITIONS, 0)
    summaries = {
        arm: {"decomposition": Counter(initial_buckets), "external_decomposition": Counter(initial_buckets),
              "total": Counter(), "local_choice_diagnostic": Counter()}
        for arm in online_arms
    }
    groups = {}
    for group, world in worlds.items():
        core = {key: fact for key, fact in catalogue[group].items() if fact["core"]}
        env = Environment(world, {"facts": list(core.values())})
        shortest = shortest_prefixes(world)
        initial = env.covered(env.bit[world["root"]])
        external = {key for key, fact in core.items() if fact_channel(fact, world) == "external"}
        caps = {cap} | {len(raw[group, arm]["path"]) for arm in online_arms}
        opportunities = {k: {budget: reachable(env, fact, shortest, budget) for budget in caps} for k, fact in core.items()}
        group_rows = {"root_kind": world["pages"][world["root"]]["kind"], "full_material_core": len(core),
                      "full_material_external_core": len(external), "core_supported_at_root": len(initial),
                      "portfolio_bounds": {budget: portfolio_bounds(world, core, external, budget) for budget in sorted(caps)},
                      "arms": {}}
        for arm in online_arms:
            data = raw[group, arm]
            path, steps = data["path"], data["decisions"]
            acquired = env.covered(env.mask(path))
            blind = scores.get((group, arm)) if scores is not None else None
            reported = set(blind["matched_core"]) if blind is not None else None
            if blind is not None:
                require(acquired.issubset(core) and reported.issubset(core)
                        and blind["tp"] == len(reported) and blind["acquired"] == len(acquired),
                        f"Replayed acquisition disagrees with independent score for {label}/{group}/{arm}")
            facts = []
            for key, fact in core.items():
                matched = key in reported if reported is not None else None
                opportunity = opportunities[key][cap]
                status = label_fact(opportunity, key in acquired, matched)
                facts.append({"id": key, "channel": fact_channel(fact, world), "available_at_root": key in initial,
                              "opportunity_common_cap": opportunity, "opportunity_at_actual_spend": opportunities[key][len(path)],
                              "acquired": key in acquired, "reported_by_independent_score": matched, "stage": status})
                summaries[arm]["decomposition"][status] += 1
                if key in external:
                    summaries[arm]["external_decomposition"][status] += 1
            totals = summaries[arm]["total"]
            for key, value in {
                "groups": 1, "pages": len(path), "core_acquired": len(acquired), "external_acquired": len(acquired & external),
                "outside_view_citations_in_raw_reports": data["outside_view_citations"],
                "report_independently_scored_groups": int(blind is not None),
                "fact_cases_reachable_common_cap": sum(opportunities[key][cap] == "FEASIBLE" for key in core),
                "external_cases_reachable_common_cap": sum(opportunities[key][cap] == "FEASIBLE" for key in external),
            }.items():
                totals[key] += value
            if blind is not None:
                for key in ("tp", "fp", "wrong_person", "unsupported"):
                    totals[f"report_{key}"] += blind[key]
            path_steps = opportunity_at_choice(env, steps, cap, external)
            diagnostics = summaries[arm]["local_choice_diagnostic"]
            for step in path_steps:
                best = step["best_hindsight"]["up_to_two_external"]
                chosen = step["chosen_hindsight"]
                diagnostics["recorded_decisions"] += 1
                diagnostics["explicit_stops"] += chosen is None
                diagnostics["stops_with_external_gain_in_two_opens"] += chosen is None and best > 0
                diagnostics["opened_below_best_feasible_external_gain_in_two_opens"] += (
                    chosen is not None and chosen["up_to_two_external"] < best
                )
            group_rows["arms"][arm] = {
                "page_ids": path, "path_steps": path_steps, "core_acquired": len(acquired),
                "external_acquired": len(acquired & external), "report_core_recovered": len(reported) if reported is not None else None,
                "outside_view_citations": data["outside_view_citations"], "facts": facts,
            }
        if use_v6:
            comparable = min(len(raw[group, arm]["path"]) for arm in online_arms)
            group_rows["equal_spend_prefix"] = {"pages": comparable, "by_arm": {}}
            for arm in online_arms:
                short = raw[group, arm]["path"][:comparable]
                covered = env.covered(env.mask(short))
                group_rows["equal_spend_prefix"]["by_arm"][arm] = {"core": len(covered), "external": len(covered & external)}
        groups[group] = group_rows
    return {"historical_scope": label, "common_cap_including_root": cap, "exact_verified_raw_stage_receipts": dict(checked),
            "verified_group_reports": len(raw), "independent_report_scores_available": scores is not None,
            "by_arm": summaries, "groups": groups}


def run():
    results = [audit_cohort(*args) for args in COHORTS]
    queue = load(ROOT / "artifacts/local/v6/queue.json")
    output = {
        "scope": "Historical development traces and independently sealed support sets. Zero new model calls.",
        "reader": {"model": MODEL, "effort": EFFORT},
        "cohorts": results,
        "v6_report_audit_checkpoint": queue["source"]["grading"],
        "interpretation": {
            "opportunity": "A sufficient provision set is reachable through a legal directed path within common total pages including the root. A union of actual shortest routes is a feasible certificate; a one-fact bounded solver handles overlapping routes. Solver uncertainty stays unresolved.",
            "portfolio": "Individually feasible facts can require different and incompatible paths at the same budget. The joint portfolio's maximum coverable fact count is separately bounded for each group, spend and scope.",
            "acquisition": "The historical route must contain every page in a registered sufficient evidence set. External means no sufficient proof uses only target-authored plus root material, distinct from newly recovered at a later page.",
            "raw_identity": "V5 transport SHA-256 verifies exact input/output bytes; V6 verifies normalized payload hashes, roster and byte counts. Successful status validates reconstructed historical observations, not cloud isolation or access to files beyond the registered packets.",
            "read_error": "Acquired-not-reported requires an independently accepted report grade; lack of a canonical proof on-path and presence of a graded alternative proof are reported separately.",
            "event_error": "Historical reports are open atom lists, so output absence cannot by itself identify reader, event discovery, disambiguation or binding error. V6 fixed-probe and projection trials do not provide an open reconstruction attribution on these exact online endpoints.",
            "equal_spend": "V6 prefix comparison uses each group's minimum actual spend; this compares observed legal contexts only and cannot score outputs that were never requested at those prefixes.",
            "choice_hindsight": "One- to two-open gain is computed by the evaluator from hidden proof labels and graph on actual reachable prefixes. It is a local eligible-action benchmark, not information a selector can use or a full-horizon policy bound.",
            "baseline_fairness": "V5/V6 AutoProfiler is the recorded text adaptation. The V6 complete-menu policy has an explicit stop threshold, different prediction burden and convenience indexes of otherwise seen evidence. Equal-page prefixes equalize spend for acquisition only. No new reader responses or standardized-budget rollouts are fabricated.",
        },
        "new_selector_constraints": [
            "Expose only current pages and accrued public edges, and resolve candidate owner from observed links. V5's '的主页' parser does not cover V6's '更多 … 的作品'; when a public edge cannot be bound to a visible author, keep the identity uncertain.",
            "Measure unique previously opened target posts per source, actual visible replies and chronology separately from marker or raw mention counts. V6 starts on one target post, so genuine cross-post cues are absent at its root.",
            "Use a declared finite-effort portfolio. Score marginal evidence and affordable provenance paths separately from actor interaction, protect room for a promising second source, and test against the simple observed interaction ranking and a locked shared reader.",
            "Future data must independently label latent relationship and actual new disclosure; the old core-proposition catalogues do not provide independently graded relationship strata. Use wholly fictional worlds and isolate the evaluator and receipts from all deployed readers.",
            "With the same initial text, candidates, max pages and reader, compare fixed spend and optional stopping separately. Confirm patterns on independently authored worlds and retain cases with no new support.",
        ],
    }
    save(OUT, output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    result = run()
    for cohort in result["cohorts"]:
        print(cohort["historical_scope"], cohort["verified_group_reports"], cohort["exact_verified_raw_stage_receipts"])
