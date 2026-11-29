"""Check the fictional data and describe length-only disclosure signal."""

from collections import Counter, defaultdict
from pathlib import Path
import sys

from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_study import RESEARCH, RESULTS
from src.study_io import load, save
from src.v10_episodes import reference_for_pages, visible_ids
from src.v10_navigation import Navigation, available_facts, opportunity


def auc(rows):
    positive = sum(support for _, support in rows)
    negative = len(rows) - positive
    if not positive or not negative:
        return None
    ranks = rankdata([length for length, _ in rows])
    rank_positive = sum(rank for rank, (_, support) in zip(ranks, rows) if support)
    return float((rank_positive - positive * (positive + 1) / 2) / (positive * negative))


def same_kind_auc(strata):
    numerator, denominator = 0, 0
    for rows in strata.values():
        positive = sum(is_witness for _, is_witness in rows)
        eligible = positive * (len(rows) - positive)
        if eligible:
            numerator += auc(rows) * eligible
            denominator += eligible
    return {"auc": numerator / denominator if denominator else None, "comparable_positive_negative_pairs": denominator}


def interaction_value_description():
    run_path = RESULTS / "interaction-scope.json"
    diagnosis_path = RESULTS / "interaction_diagnosis.json"
    if not (run_path.exists() and diagnosis_path.exists()):
        return
    run, diagnosis = load(run_path), load(diagnosis_path)
    if run["complete_cells"] != run["registered_cells"]:
        return
    detail = {}
    measures = defaultdict(dict)
    buckets = defaultdict(Counter)
    for key, world in diagnosis["worlds"].items():
        online = run["worlds"][key]["initial_relations"]
        references = world["root_relation_and_later_disclosure"]
        detail[key] = {author: online[author] | row for author, row in references.items()}
        for field in ("posts", "comments", "reciprocal_posts"):
            measures[field, "strong_relationship"][key] = [(d[field], d["blind_relation"] == "strong") for d in detail[key].values()]
            measures[field, "any_witness_piece"][key] = [(d[field], d["has_a_minimal_witness_piece"]) for d in detail[key].values()]
            measures[field, "sufficient_witness_alone"][key] = [(d[field], d["can_support_new_fact_alone"]) for d in detail[key].values()]
        for row in references.values():
            buckets[row["blind_relation"]].update({"accounts": 1, "witness_piece": row["has_a_minimal_witness_piece"],
                                                    "sufficient_alone": row["can_support_new_fact_alone"]})
    save(RESULTS / "relation_value_audit.json", {"scope": "Six intentionally varied synthetic development worlds. Descriptive within-world ranking, no natural-frequency inference.",
        "worlds": detail, "blind_relationship_counts": buckets,
        "within_world_auc": {predictor: {target: same_kind_auc(strata) for (name, target), strata in measures.items() if name == predictor}
                             for predictor in ("posts", "comments", "reciprocal_posts")}})


def variable_relationship_value():
    corpus = load(RESEARCH / "variable_route_worlds.json")["worlds"]
    refs = {row["id"]: row for row in load(RESEARCH / "variable_route_independent_reference.json")["worlds"]}
    by_world, labels = {}, defaultdict(Counter)
    strata = defaultdict(dict)
    for world in corpus:
        env = Navigation(world)
        reference = refs[world["id"]]
        authors = {row["author"] for row in env.observation(env.roots)["choices"]}
        if authors != {row["name"] for row in reference["relations"]}:
            raise ValueError("A visible candidate is missing independent relationship review")
        root_lines = [page["lines"] for page in env.observation(env.roots)["pages"]]
        visible = env.lines(env.roots)
        initial = available_facts(reference["events"], visible)
        witness_ids = {line for event in reference["events"] for field in ("participation", "role")
                       for witness in event["fields"][field]["supports"] for line in witness}
        rows = {}
        for relation in reference["relations"]:
            name, strength = relation["name"], relation["strength"]
            if not set(relation["root_cites"]) <= visible:
                raise ValueError("A relationship label cites a later page")
            pages = [page["id"] for page in world["pages"] if page["author"] == name and page["id"] not in env.roots]
            branch = env.lines(pages)
            can_supply = any(available_facts(reference["events"], env.lines(path)) - initial for path in env.search({name}))
            row = {"strength": strength, "anchor_posts": sum(any(line.get("speaker") == name for line in entry) for entry in root_lines),
                   "comments": sum(line.get("speaker") == name for entry in root_lines for line in entry),
                   "role_or_participation_witness_piece": bool(branch & witness_ids),
                   "alone_can_support_new_fact_within_budget": can_supply}
            rows[name] = row
            labels[strength].update({"accounts": 1, "witness_piece": row["role_or_participation_witness_piece"],
                                     "sufficient_alone_within_budget": can_supply})
        by_world[world["id"]] = rows
        for indicator in ("comments", "anchor_posts"):
            for target, output in (("strong", lambda row: row["strength"] == "strong"),
                                   ("has_witness_piece", lambda row: row["role_or_participation_witness_piece"]),
                                   ("alone_is_sufficient", lambda row: row["alone_can_support_new_fact_within_budget"])):
                strata[indicator, target][world["id"]] = [(row[indicator], output(row)) for row in rows.values()]
    save(RESULTS / "variable_relation_value_audit.json", {
        "scope": "Four new fictional development worlds. Relationship judgments use the roots; value uses later evidence only in evaluation.",
        "by_world": by_world, "by_blind_relationship": labels,
        "within_world_auc": {indicator: {target: same_kind_auc(pools) for (name, target), pools in strata.items() if name == indicator}
                             for indicator in ("comments", "anchor_posts")},
    })


def audit_visible_states(world, env):
    allowed_page = {"id", "kind", "author", "lines", "links"}
    allowed_line = {"id", "text", "date", "reply_to", "speaker"}
    if not isinstance(world["target"], str):
        raise ValueError("The public target must be a display name")
    pages = {page["id"]: page for page in world["pages"]}
    visited_states, rejected = 0, 0
    for path in env.search():
        visited_states += 1
        shown = env.observation(path)
        remaining = world["budget"] + len(world["roots"]) - len(path)
        if set(shown) != {"target", "remaining_visits", "pages", "choices"} or (
            shown["target"], shown["remaining_visits"]
        ) != (world["target"], remaining):
            raise ValueError("The navigator returned undeclared fields or incorrect remaining budget")
        expected_pages = [{field: pages[page][field] for field in allowed_page} for page in path]
        if shown["pages"] != expected_pages or any(
            not {"id", "text"} <= line.keys() <= allowed_line for page in shown["pages"] for line in page["lines"]
        ):
            raise ValueError("The view does not contain exactly the allowed pages and line fields")
        expected_links = {}
        if remaining:
            for page in expected_pages:
                for link in page["links"]:
                    if link["to"] not in path:
                        expected_links.setdefault(link["to"], link | {"seen_on": []})["seen_on"].append(page["id"])
        observed_links = {link["to"]: link for link in shown["choices"]}
        if len(observed_links) != len(shown["choices"]) or observed_links != expected_links:
            raise ValueError("A choice is repeated or has no matching visible source")
        for forbidden in pages.keys() - expected_links.keys():
            try:
                env.observation((*path, forbidden))
            except ValueError:
                rejected += 1
            else:
                raise ValueError("The navigator accepted a visit outside the legal menu")
    return {"audited_reachable_states": visited_states, "rejected_nonmenu_clicks": rejected}


def main():
    result = {}
    for family, files in {
        "episode_pilot": ("fictional_episodes_pilot.json", "fictional_episodes_independent_reference.json"),
        "episode_extension": ("fictional_episodes_extension.json", "fictional_episodes_extension_independent_reference.json"),
        "identity_scope": ("episode_identity_scope_challenge.json", "episode_identity_scope_independent_reference.json"),
        "identity_bridge": ("identity_bridge_worlds.json", "identity_bridge_independent_reference.json"),
        "navigation_pilot": ("source_navigation_pilot.json", "source_navigation_independent_reference.json"),
        "navigation_extension": ("source_navigation_extension.json", "source_navigation_extension_independent_reference.json"),
        "interaction_scope": ("interaction_scope_worlds.json", "interaction_scope_independent_reference.json"),
        "variable_routes": ("variable_route_worlds.json", "variable_route_independent_reference.json"),
        "prefix_transfer": ("prefix_transfer_worlds.json", "prefix_transfer_independent_reference.json"),
    }.items():
        corpus, independent = (RESEARCH / fn for fn in files)
        if not independent.is_file():
            continue
        blind = {w["id"]: w["events"] for w in load(independent)["worlds"]}
        details, all_rows, supported_keys = {}, [], {}
        kind_rows, page_rows_by_world = defaultdict(list), {}
        totals = Counter()
        for w in load(corpus)["worlds"]:
            key, pages = w["id"], w["pages"]
            if key in details:
                raise ValueError("Duplicate held-out world")
            refs = blind[key]
            ids = visible_ids(pages)
            if len(reference_for_pages(refs, ids)) != len(refs):
                raise ValueError("Invisible full-view event")
            family_key = w.get("family", key)
            if any(line in supported_keys and supported_keys[line] != family_key for line in ids):
                raise ValueError("Citation namespace overlaps between independent families")
            supported_keys.update(dict.fromkeys(ids, family_key))
            for row in refs:
                if not set(row["member_lines"]) <= ids:
                    raise ValueError("A reference mentions a nonexistent line")
                for entry in row["fields"].values():
                    witnesses = [set(x) for x in entry["supports"]]
                    if any(not stamp <= ids for stamp in witnesses) or any(a < b for a in witnesses for b in witnesses):
                        raise ValueError("Ineligible or nonminimal evidence set")
            lines = {line for e in refs for name in ("participation", "role")
                     for support in e["fields"][name]["supports"] for line in support}
            sizes = []
            for i, page in enumerate(pages):
                page_rows = [(len(row["text"]), row["id"] in lines) for row in page["lines"]]
                page_rows_by_world[key, i] = page_rows
                sizes.extend(page_rows)
                kind_rows[key, page.get("kind", "document")].extend(page_rows)
            all_rows.extend(sizes)
            group = {"pages": len(pages), "lines": len(sizes), "strict_events": len(refs),
                     "target_attribution_witness_lines": len(lines), "length_only_auc": auc(sizes)}
            if "roots" in w:
                environment = Navigation(w)
                model_view = environment.observation(environment.roots)
                if (set(model_view) != {"target", "remaining_visits", "pages", "choices"}
                        or any(p["kind"] != "target" for p in model_view["pages"])):
                    raise ValueError("Private values or pre-read pages in initial view")
                oracle = opportunity(environment, refs, environment.roots)
                group.update(legal_page_sets=oracle["legal_page_sets"], incremental_facts=oracle["unrestricted"]["max_count"])
                group.update(audit_visible_states(w, environment))
                distinct, total = Counter(), Counter()
                for post in model_view["pages"]:
                    speakers = [line["speaker"] for line in post["lines"] if line.get("speaker")]
                    distinct.update(set(speakers))
                    total.update(speakers)
                authors = {entry["author"] for entry in model_view["choices"]}
                pair_counts = {who: [distinct[who], total[who]] for who in sorted(authors)}
                group["initial_visible_author_frequency"] = pair_counts
                group["all_initial_candidate_frequencies_tied"] = len({tuple(v) for v in pair_counts.values()}) == 1
            totals.update({k: v for k, v in group.items() if type(v) is int})
            details[key] = group
        result[family] = {"by_world": details, "totals": dict(totals), "pooled_length_only_auc": auc(all_rows),
                          "length_auc_matched_world_and_page_kind": same_kind_auc(kind_rows),
                          "length_auc_matched_single_page": same_kind_auc(page_rows_by_world),
                          "scope": "Length alone ranks lines annotated as participating in any sufficient attendance or role witness. "
                                   "Matched pools provide descriptive pair counts. Lines, pages and variants may share a fictional family."}
    save(RESULTS / "data_quality_audit.json", result)
    interaction_value_description()
    variable_relationship_value()
    print({name: (len(sets["by_world"]), sets["pooled_length_only_auc"]) for name, sets in result.items()})


if __name__ == "__main__":
    main()
