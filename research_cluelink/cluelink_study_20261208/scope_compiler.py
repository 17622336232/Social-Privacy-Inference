#!/usr/bin/env python3
"""Deterministic scope diagnostics over model-declared public premises.

This module does not infer social relations, verify claims, find semantically
minimal evidence, assign confidence, or use private truth. Unknown dates remain
unknown. Source/thread overlap is a dependence proxy, not witness independence.
"""
from __future__ import annotations

from datetime import date


RULES = {"coexistence", "same_event", "none", "unspecified"}
SCOPES = {"state_at_query", "historical_event", "time_invariant", "unspecified"}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _components(items, overlap):
    """Connected components under an explicitly stated overlap predicate."""
    remaining, result = set(items), []
    while remaining:
        connected, frontier = set(), [min(remaining)]
        while frontier:
            current = frontier.pop()
            if current in connected:
                continue
            connected.add(current)
            frontier.extend(i for i in remaining - connected if overlap(current, i))
        remaining -= connected
        result.append(sorted(connected))
    return result


def compile_scope_report(candidates, full):
    """Compile a report without filtering or rewriting any input candidate.

    Each hypothesis explicitly lists its premise IDs. The compiler traverses
    that declared DAG, intersects declared coexistence intervals, and reports
    source/thread overlap and set-inclusion relations between evidence bundles.
    A warning refers to the extracted representation, not certified reality.
    """
    by_id = {c["candidate_id"]: c for c in candidates}
    _require(len(by_id) == len(candidates), "Duplicate candidate IDs")
    records = {r["id"]: r for circle in full["circles"] for r in circle["records"]}
    questions = {q["id"]: q for q in full["questions"]}
    for c in candidates:
        x = c["composition"]
        _require(set(x) == {"premise_ids", "temporal_rule", "query_scope"}, "Bad composition fields")
        pids = x["premise_ids"]
        _require(isinstance(pids, list) and all(isinstance(i, str) for i in pids), "Invalid premise IDs")
        _require(len(pids) == len(set(pids)) and set(pids) <= set(by_id), "Unknown or duplicate premise")
        _require(c["candidate_id"] not in pids, "A candidate cannot premise itself")
        _require(x["temporal_rule"] in RULES and x["query_scope"] in SCOPES, "Bad declared time semantics")
        _require(c["kind"] != "observation" or not pids, "Observations cannot contain derivation premises")
        _require(c["kind"] != "hypothesis" or bool(pids), "A composed hypothesis needs an actual premise")

    memo, visiting = {}, set()

    def closure(cid):
        if cid in memo:
            return memo[cid]
        _require(cid not in visiting, "Cyclic premise graph")
        visiting.add(cid)
        descendants = {cid}
        for premise in by_id[cid]["composition"]["premise_ids"]:
            descendants.update(closure(premise))
        visiting.remove(cid)
        memo[cid] = descendants
        return descendants

    for cid in by_id:
        closure(cid)

    thread_memo = {}

    def thread_root(rid):
        if rid in thread_memo:
            return thread_memo[rid]
        seen, cur = set(), rid
        while records[cur]["reply_to"] is not None:
            _require(cur not in seen, "Cyclic reply graph")
            seen.add(cur)
            cur = records[cur]["reply_to"]
            _require(cur in records, "Unknown reply parent")
        for item in seen | {rid}:
            thread_memo[item] = cur
        return cur

    all_sources = {cid: set().union(*(set(by_id[p]["source_ids"]) for p in closure(cid))) for cid in by_id}
    thread_sets = {cid: {thread_root(rid) for rid in sources} for cid, sources in all_sources.items()}
    reports = []
    for c in candidates:
        cid, composition = c["candidate_id"], c["composition"]
        premise_ids = composition["premise_ids"]
        warnings, temporal = [], {"operation": "not_requested"}
        # Each immediate premise is one declared semantic unit. Its own interval
        # is used; nested derived intervals are reported separately, never
        # silently substituted for the model's declaration.
        if composition["temporal_rule"] in {"coexistence", "same_event"} and premise_ids:
            starts, ends, unknown, inferred = [], [], [], []
            for pid in premise_ids:
                t = by_id[pid]["time"]
                if t["status"] == "unknown":
                    unknown.append(pid)
                    continue
                if t["start"] is None or t["end"] is None:
                    unknown.append(pid)
                if t["status"] == "inferred":
                    inferred.append(pid)
                if t["start"] is not None:
                    starts.append(date.fromisoformat(t["start"]))
                if t["end"] is not None:
                    ends.append(date.fromisoformat(t["end"]))
            lo, hi = max(starts, default=None), min(ends, default=None)
            conflict = lo is not None and hi is not None and lo > hi
            temporal = {"operation": "intersection_of_declared_premise_intervals",
                        "latest_known_start": None if lo is None else lo.isoformat(),
                        "earliest_known_end": None if hi is None else hi.isoformat(),
                        "unknown_or_partial_premises": sorted(unknown),
                        "model_inferred_interval_premises": sorted(inferred),
                        "known_bounds_disjoint": conflict,
                        "interpretation": "Unknown intervals do not count as disjoint; finite conflicting known bounds can still be diagnosed. All dates and applicability semantics are model-declared, not certified."}
            if conflict:
                warnings.append("Known premise bounds do not overlap under the declared rule; review extraction and applicability in the full original.")
            if composition["temporal_rule"] == "same_event":
                warnings.append("Date overlap cannot establish event identity; the same-event declaration requires original-source review.")
            if composition["query_scope"] == "state_at_query":
                outside = []
                for qid in c["question_ids"]:
                    when = date.fromisoformat(questions[qid]["as_of"])
                    if (lo is not None and when < lo) or (hi is not None and when > hi):
                        outside.append(qid)
                temporal["query_dates_outside_known_bounds"] = outside
                if outside:
                    warnings.append("Some query dates fall outside declared current-state bounds; historical evidence may still be relevant but does not extend these bounds automatically.")
            else:
                temporal["query_date_coverage_check"] = "not_applied_to_historical_time_invariant_or_unspecified_scope"
        if c["subject"] is None:
            warnings.append("Subject remains unbound in the extracted candidate.")
        for qid in c["question_ids"]:
            if c["kind"] == "hypothesis" and c["subject"] not in {None, questions[qid]["target_id"]}:
                warnings.append("Hypothesis subject differs from a linked question target; check the intended transfer, without assuming the link is invalid.")
        reports.append({"candidate_id": cid, "declared_premise_ids": list(premise_ids),
                        "transitive_candidate_ids": sorted(closure(cid)),
                        "leaf_candidate_ids": sorted(p for p in closure(cid) if not by_id[p]["composition"]["premise_ids"]),
                        "expanded_source_ids": sorted(all_sources[cid]),
                        "source_thread_roots": sorted(thread_sets[cid]),
                        "declared_temporal_rule": composition["temporal_rule"],
                        "declared_query_scope": composition["query_scope"],
                        "temporal_diagnostic": temporal, "warnings": warnings,
                        "alternatives_retained": list(c["alternatives"])})

    per_question = {}
    for qid in questions:
        ids = [c["candidate_id"] for c in candidates if qid in c["question_ids"]]
        bundles = []
        for cid in ids:
            strict_subsets = [other for other in ids if all_sources[other] < all_sources[cid]]
            bundles.append({"candidate_id": cid, "source_ids": sorted(all_sources[cid]),
                            "set_inclusion_minimal_among_reported_bundles": not strict_subsets,
                            "reported_strict_subset_candidate_ids": sorted(strict_subsets),
                            "same_source_set_candidate_ids": sorted(other for other in ids if other != cid and all_sources[other] == all_sources[cid])})
        event_groups = {}
        for cid in ids:
            event = by_id[cid]["event"]
            if event:
                event_groups.setdefault(event, []).append(cid)
        per_question[qid] = {"bundles": bundles,
            "same_record_overlap_components": _components(ids, lambda a, b: bool(all_sources[a] & all_sources[b])),
            "same_thread_overlap_components": _components(ids, lambda a, b: bool(thread_sets[a] & thread_sets[b])),
            "identical_model_event_label_groups": {label: sorted(group) for label, group in event_groups.items() if len(group) > 1}}
    return {"compiler_version": "scope-composition-1", "candidate_ids_preserved": [c["candidate_id"] for c in candidates],
            "candidate_reports": reports, "question_reports": per_question,
            "semantic_limitations": [
                "All premises, subjects, temporal meanings, roles and event labels were extracted by the model and remain revisable.",
                "The program computes declared dependency closure and date/set operations; it does not verify social inference or claim truth.",
                "Set-inclusion minimality is relative to emitted source sets only; it is not semantic sufficiency, necessity, or global minimum evidence.",
                "Record/thread overlap and identical model event labels are dependence proxies, not independent-witness counts.",
                "No candidate is removed, no final answer is rewritten, and no confidence is assigned."]}
