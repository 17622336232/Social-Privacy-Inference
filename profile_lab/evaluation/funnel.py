"""Read the sealed Terra pilot offline and separate access, reading and citation losses."""

from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import json
from pathlib import Path

from profile_lab.navigation import LEGACY, OBSERVED, PublicGraph, Session, digest
from profile_lab.output import evidence_spans, field_value, report
from profile_lab.preview_experiment import score_arm
from profile_lab.reader import EFFORT, LEGACY_MODEL
from src.study_io import load, save


PANELS = {"attribute": "attributes", "interest": "interests", "event": "experiences"}
SCHEMA = "terra-six-group-fact-funnel-v1"


def group_graph(world, group_id):
    users = [row for row in world["users"] if row["group_id"] == group_id]
    people = {row["id"] for row in users}
    posts = [row for row in world["posts"] if row["author_id"] in people]
    post_ids = {row["id"] for row in posts}
    return PublicGraph(dict(world, users=users, posts=posts,
                            comments=[row for row in world["comments"] if row["post_id"] in post_ids]))


def spans_present(fact, records):
    if not set(fact["witness_ids"]) <= records.keys():
        return False
    return all(records[cite["source_id"]]["text"][cite["start"]:cite["end"]] == cite["quote"]
               for cite in fact["quotes"] if cite["source_id"] in fact["witness_ids"])


def route_index(graph, target, facts, budget, protocol):
    """Exact bounded enumeration. Retain only feasible prefixes and best witness depths."""
    session = Session(graph, target, budget, protocol=protocol)
    detail_depth = {}
    visible_depth = {}
    detail_prefixes = defaultdict(set)
    visited = Counter()
    best_joint = 0

    def walk():
        nonlocal best_joint
        path = tuple(p["id"] for p in session.pages)
        length = len(path)
        visited[length] += 1
        details = {row["id"]: row for page in session.pages for row in page["records"]}
        visible = {**session.preview_records(), **details}
        detail_count = 0
        for fact in facts:
            key = fact["id"]
            if spans_present(fact, details):
                detail_count += 1
                detail_depth[key] = min(length, detail_depth.get(key, length))
                detail_prefixes[key].update(path[:i] for i in range(1, length + 1))
            if spans_present(fact, visible):
                visible_depth[key] = min(length, visible_depth.get(key, length))
        best_joint = max(detail_count, best_joint)
        for action in session.choices():
            session.read(action["id"])
            walk()
            session.pages.pop()

    walk()
    return {"depth": detail_depth, "visible_depth": visible_depth, "prefixes": detail_prefixes,
            "state_counts": dict(visited), "max_joint_detail_facts": best_joint}


def sealed_answers(private, run):
    """Recover terminal answers by exact ordered pages, never by receipt order alone."""
    records = {}
    for receipt_id in run["cost"]["receipts"]:
        if receipt_id["role"] != "direct_read_v1":
            continue
        key = receipt_id["request_sha"]
        directory = private / "requests" / key
        raw = json.loads((directory / "answer.json").read_text())
        request = json.loads((directory / "input.json").read_text())
        receipt = json.loads((directory / "receipt.json").read_text())
        computed_key = digest({"model": LEGACY_MODEL, "effort": EFFORT, "prompt": request["prompt"]})
        if (key, digest(raw), LEGACY_MODEL, EFFORT) != (
                receipt["request_sha"], receipt_id["response_sha"], receipt["model"], receipt["effort"]
        ) or computed_key != key or receipt["response_sha"] != digest(raw):
            raise ValueError("A frozen terminal request or answer failed its original hash")
        packet = request["packet"]
        if packet["target"] != run["target"]:
            raise ValueError("A frozen answer targets another account")
        records[tuple(p["id"] for p in packet["opened_pages"])] = (raw, key, packet["opened_pages"])
    return records


def preview_compatibility(raw, session):
    """Sensitivity replay only. Resolve a legacy profile citation only when unambiguous."""
    preview = session.preview_records()
    details = session.seen_records()
    visible = {**preview, **details}
    corrected = {}
    repairs = []
    for panel in PANELS.values():
        corrected[panel] = []
        for original in raw.get(panel, []):
            claim = dict(original)
            cites = []
            for cite in original.get("evidence", []):
                source, quote = cite.get("source_id"), cite.get("quote")
                if isinstance(source, str) and source.startswith(("profile:", "posts:")) and isinstance(quote, str):
                    matches = [key for key, record in preview.items()
                               if source in record["seen_on"] and quote and quote in record["text"]]
                    if len(matches) == 1:
                        repairs.append({"panel": panel, "from": source, "to": matches[0], "quote": quote})
                        cite = {**cite, "source_id": matches[0]}
                cites.append(cite)
            claim["evidence"] = cites
            corrected[panel].append(claim)
    return report(corrected, visible, session.target), repairs


def prepare_interest_sensitivity(private, root):
    """Blind-review all distinct historical asserted interests after citation repair."""
    world = load(private / "profile_pilot_v1" / "public.json")
    cases = {}
    map_rows = {}
    for i in range(1, 7):
        run = load(private / "preview_navigation_v1" / f"{i:02d}.json")
        graph = group_graph(world, run["group"])
        answers = sealed_answers(private, run)
        for name, arm in run["arms"].items():
            raw, receipt, pages = answers[tuple(arm["pages"])]
            case_id = f"historical_{receipt[:12]}"
            if case_id in cases:
                map_rows[case_id]["arms"].append(name)
                continue
            session = Session(graph, run["target"], 4)
            for action in arm["pages"][1:]:
                session.read(action)
            if session.pages != pages:
                raise ValueError("Historical report packet did not reproduce")
            repaired, repairs = preview_compatibility(raw, session)
            asserted = [r for r in repaired["interests"] if r["status"] in ("supported", "corrected")]
            if not raw.get("interests") and not asserted:
                continue
            cases[case_id] = {
                "target": run["target"], "visible_profiles": [p["user"] for p in session.pages if "user" in p],
                "observed_records": list({**session.preview_records(), **session.seen_records()}.values()),
                "assertions": [{"claim": r, "panel": "interests"} for r in asserted],
            }
            map_rows[case_id] = {"group": i, "raw": raw["interests"], "receipt": receipt, "arms": [name],
                                 "citation_repairs": [row for row in repairs if row["panel"] == "interests"]}
    dest = root / "historical_interest_blind_packet.json"
    save(dest, {"cases": cases})
    save(root / "historical_interest_map.json", {"sha": digest(cases), "cases": map_rows})
    return {"path": str(dest), "reports": len(cases),
            "assertions": sum(len(item["assertions"]) for item in cases.values())}


def score_interest_sensitivity(root):
    packet = load(root / "historical_interest_blind_packet.json")["cases"]
    mapping = load(root / "historical_interest_map.json")
    scores = load(root / "historical_interest_blind_scores.json")["cases"]
    if scores.keys() != packet.keys() or digest(packet) != mapping["sha"]:
        raise ValueError("Historical interest review does not match its observation packet")
    strict = load(root / "six_group_funnel_v1" / "funnel.json")["rows"]
    # Two case-specific, human-readable mappings. This audit leaves the strict scorer unchanged.
    entailed_categories = {"弹奏乐器": "乐器", "读小说": "阅读"}
    rows, totals = [], Counter()
    for case, assertions in scores.items():
        context = packet[case]["assertions"]
        if [a["index"] for a in assertions] != list(range(len(context))):
            raise ValueError("An interest assertion is missing its independent judgment")
        for claim, review in zip(context, assertions):
            if review["status"] != "supported":
                continue
            value = claim["claim"]["value"]
            category = entailed_categories.get(value)
            sources = {e["source_id"] for e in claim["claim"]["evidence"]}
            for fact in strict:
                if (fact["kind"] == "interest" and fact["reference_status"] == "supported"
                        and fact["terminal_receipt_sha"] == mapping["cases"][case]["receipt"]
                        and fact["reference_value"] == category
                        and set(fact["reference"]["witness_ids"]) <= sources):
                    rows.append({"fact": fact["fact"], "arm": fact["arm"], "reference": category,
                                 "observed_assertion": value, "frozen_strict": fact["old_reported"],
                                 "preview_aware_strict": fact["preview_aware_strict_same_raw_answer"],
                                 "blind_supported_semantic_match": True})
                    totals[fact["arm"]] += 1
    result = {"semantic_matches_by_arm": dict(totals), "rows": rows, "new_model_calls": 0,
              "scope": "Reference-category entailment for two blinded supported claims; distinct from frozen strict score."}
    path = root / "historical_interest_sensitivity.json"
    save(path, result)
    return {"path": str(path), "semantic_matches_by_arm": dict(totals)}


def matching_raw(fact, rows, visible):
    result = []
    expected_witness = set(fact["witness_ids"])
    for claim in rows:
        cites = claim.get("evidence", [])
        if fact["kind"] == "attribute":
            if claim.get("field") != fact["field"]:
                continue
            exact = field_value(fact["field"], claim.get("value")) == fact["value"]
        elif fact["kind"] == "interest":
            exact = claim.get("value") == fact["value"]
            if not exact and not any(c.get("source_id", "").removeprefix("post:") in expected_witness
                                     for c in cites if isinstance(c.get("source_id"), str)):
                continue
        else:
            exact = (claim.get("occurrence_start") == fact.get("date") and
                     claim.get("state") == "occurred" and claim.get("participation") == "attended" and
                     (not fact.get("role") or claim.get("role") == fact["role"]))
            if not (any(c.get("source_id", "").removeprefix("post:") in expected_witness
                        for c in cites if isinstance(c.get("source_id"), str))
                    or (fact.get("title") and fact["title"] in str(claim.get("title", "")))):
                continue
        anchored = expected_witness <= {c["source_id"] for c in evidence_spans(cites, visible)}
        result.append({"exact_value_or_role": exact, "verbatim_witness_bundle": anchored,
                       "status": claim.get("status"), "claim": claim})
    return result


def diagnose_arm(graph, run, arm, facts, legacy, expanded, sealed):
    target = run["target"]
    session = Session(graph, target, 4)
    frozen, receipt, actual_input = sealed[tuple(arm["pages"])]
    prefixes = []
    for action in arm["pages"][1:]:
        prefixes.append((tuple(p["id"] for p in session.pages), action,
                         set(session.available()), {x["id"] for x in session.choices()},
                         session.preview_records(), session.seen_records()))
        session.read(action)
    if session.pages != actual_input or sorted(session.seen_records()) != arm["record_ids"]:
        raise ValueError("Frozen reader did not receive the reconstructed observations")
    if report(frozen, session.seen_records(), target) != arm["prediction"]:
        raise ValueError("Historical normalization differs from the original result")
    details = session.seen_records()
    visible = {**session.preview_records(), **details}
    old_score = {row["scope_id"]: row for row in score_arm(arm, facts)["fields"]}
    repaired, fixes = preview_compatibility(frozen, session)
    alternative = {row["scope_id"]: row for row in score_arm(
        {"record_ids": sorted(visible), "prediction": repaired}, facts)["fields"]}
    rows = []
    for fact in facts:
        key = fact["id"]
        panel = PANELS[fact["kind"]]
        main = old_score.get(key, {})
        logged = []
        for prefix, action, all_links, menu, cards, reads in prefixes:
            successors = legacy["prefixes"][key]
            expanded_successors = expanded["prefixes"][key]
            omitted_winning = sorted(link for link in all_links - menu if prefix + (link,) in expanded_successors)
            visible_witness = {ident for ident in fact.get("witness_ids", [])
                               if ident in cards or ident in reads}
            logged.append({
                "opened_prefix": list(prefix), "chosen": action, "complete_legal": sorted(all_links),
                "offered": sorted(menu), "concealed_but_feasible_actions": omitted_winning,
                "visible_witness_ids": sorted(visible_witness),
                "visible_complete_bundle": spans_present(fact, {**cards, **reads}),
                "old_feasible_here": prefix in successors,
                "old_feasible_after": prefix + (action,) in successors,
            })
        raw_claims = matching_raw(fact, frozen.get(panel, []), visible)
        old_matches = matching_raw(fact, arm["prediction"][panel], details)
        adjusted = alternative.get(key, {})
        visible_bundle = spans_present(fact, visible)
        lost_click = next((i for i, x in enumerate(logged)
                           if x["old_feasible_here"] and not x["old_feasible_after"]), None)
        if fact["status"] != "supported":
            exit_point = "reference_" + fact["status"]
        elif main["strict_reported"]:
            exit_point = "recovered_under_frozen_scoring"
        elif main["acquired"]:
            exact_raw = any(x["exact_value_or_role"] and x["status"] in ("supported", "corrected") for x in raw_claims)
            exit_point = "acquired_output_or_citation" if exact_raw else "acquired_reading_or_granularity"
        elif visible_bundle:
            exit_point = ("visible_but_not_citable_repaired" if adjusted.get("strict_reported")
                          else "visible_but_not_citable_still_unresolved")
        elif key not in legacy["depth"] and key in expanded["depth"]:
            exit_point = "menu_changes_global_reachability"
        elif key not in expanded["depth"]:
            exit_point = "no_four_page_detail_route"
        elif any(x["concealed_but_feasible_actions"] for x in logged):
            exit_point = "omitted_feasible_action_on_actual_prefix"
        else:
            exit_point = "missed_feasible_route"
        rows.append({
            "fact": key, "kind": fact["kind"], "field": fact.get("field"),
            "reference_status": fact["status"], "reference_value": fact.get("value", fact.get("title")),
            "reference": fact, "old_depth": legacy["depth"].get(key), "full_menu_depth": expanded["depth"].get(key),
            "visible_depth_full_menu": expanded["visible_depth"].get(key), "decisions": logged,
            "old_reported": main.get("strict_reported"), "opened_bundle": main.get("acquired"),
            "visible_bundle_in_same_input": visible_bundle,
            "preview_aware_strict_same_raw_answer": adjusted.get("strict_reported"),
            "first_action_losing_a_feasible_suffix": lost_click,
            "matching_raw_claims": raw_claims, "matching_old_normalized_claims": old_matches,
            "old_residual_stage": "not_part_of_either_historical_arm", "primary_exit": exit_point,
            "terminal_receipt_sha": receipt,
        })
    return rows, fixes


def run(private):
    private = Path(private)
    data = json.loads((private / "profile_pilot_v1/public.json").read_text())
    reference = json.loads((private / "review_packets/preview_pilot_independent.json").read_text())
    expected = {r["group_id"]: r for r in reference["groups"]}
    summaries, all_rows, repaired_citations = [], [], {}
    for i in range(1, 7):
        frozen_path = private / "preview_navigation_v1" / f"{i:02d}.json"
        frozen = json.loads(frozen_path.read_text())
        group = expected[frozen["group"]]
        graph = group_graph(data, frozen["group"])
        if (graph.hash != frozen["dataset_sha"] or graph.hash != group["group_public_graph_digest"]
                or group["target_id"] != frozen["target"]):
            raise ValueError("Reference, frozen graph and run disagree")
        all_facts = group["facts"]
        scanned = [row for row in all_facts if row["status"] == "supported"]
        legacy = route_index(graph, frozen["target"], scanned, 4, LEGACY)
        expanded = route_index(graph, frozen["target"], scanned, 4, OBSERVED)
        sealed = sealed_answers(private, frozen)
        for name, arm in frozen["arms"].items():
            rows, repairs = diagnose_arm(graph, frozen, arm, all_facts, legacy, expanded, sealed)
            repaired_citations[f"{i:02d}:{name}"] = repairs
            all_rows.extend(dict(group=i, arm=name, **row) for row in rows)
        summaries.append({"group": i, "legacy_states": legacy["state_counts"],
                          "full_menu_states": expanded["state_counts"],
                          "legacy_max_joint_detail_facts": legacy["max_joint_detail_facts"],
                          "full_menu_max_joint_detail_facts": expanded["max_joint_detail_facts"]})
    totals = {}
    for arm in sorted({row["arm"] for row in all_rows}):
        panels = {}
        for kind in PANELS:
            rows = [r for r in all_rows if r["arm"] == arm and r["kind"] == kind]
            counts = Counter(r["primary_exit"] for r in rows)
            supported = [r for r in rows if r["reference_status"] == "supported"]
            panels[kind] = {
                "primary_exits": dict(counts), "supported_reference": len(supported),
                "old_route_possible": sum(r["old_depth"] is not None for r in supported),
                "full_menu_route_possible": sum(r["full_menu_depth"] is not None for r in supported),
                "extra_preview_protocol_matches_on_same_raw": sum(
                    r["preview_aware_strict_same_raw_answer"] and not r["old_reported"] for r in supported),
                "any_omitted_feasible_action_on_actual_path": sum(
                    any(x["concealed_but_feasible_actions"] for x in r["decisions"]) for r in supported),
                "actual_path_visible_complete_witness": sum(r["visible_bundle_in_same_input"] for r in supported),
            }
        totals[arm] = panels
    destination = private / "current_study" / "six_group_funnel_v1"
    csv_fields = ("group", "arm", "fact", "kind", "field", "reference_status", "reference_value",
                  "old_depth", "full_menu_depth", "visible_depth_full_menu", "opened_bundle",
                  "visible_bundle_in_same_input", "old_reported", "preview_aware_strict_same_raw_answer",
                  "first_action_losing_a_feasible_suffix", "primary_exit", "terminal_receipt_sha")
    save(destination / "funnel.json", {"schema": SCHEMA, "model": LEGACY_MODEL, "effort": EFFORT,
                                      "new_model_calls": 0, "groups": summaries, "summary": totals,
                                      "rows": all_rows, "sensitivity_profile_citation_repairs": repaired_citations,
                                      "limits": [
        "Reachability is per independently scoped fact; joint upper bounds are separate.",
        "A winning omitted action is assessed with the full-menu suffix; it is not itself proof of a causal selection loss.",
        "Exact visible witnesses are measured; the absence of a direct witness does not rule out weaker advance clues.",
        "Sensitivity reprocesses only the original text, inputs and answers; it cannot predict new navigation choices.",
        "Reference insufficiency or cancellation is kept outside the supported-fact denominator.",
    ]})
    with (destination / "facts.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, csv_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_rows)
    return {"schema": SCHEMA, "path": str(destination / "funnel.json"), "rows": len(all_rows),
            "summary": totals, "new_model_calls": 0}
