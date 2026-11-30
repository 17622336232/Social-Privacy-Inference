"""Offline statistics for the frozen Terra development comparisons."""

from collections import Counter, defaultdict
from datetime import date, timedelta
from unicodedata import normalize

from profile_lab.evaluation import group_bootstrap
from profile_lab.evaluation.development import observed_witness
from profile_lab.evaluation.terra_events import EVENT_FIELDS, event_data, exact_spans
from profile_lab.navigation import OBSERVED, PublicGraph, Session, digest
from profile_lab.output import FIELDS, field_value
from src.study_io import load
from src.v8_evaluation import prf


def canonical(value):
    return " ".join(normalize("NFKC", value or "").casefold().split())


def verified_cost(private, costs):
    keys = ("input_tokens", "cached_input_tokens", "output_tokens")
    result = Counter({**dict.fromkeys(keys, 0), "calls": 0, "measured_call_seconds": 0})
    for cost in costs:
        for item in cost.get("receipts", []):
            key = item["request_sha"]
            folder = private / "requests" / key
            receipt = load(folder / "receipt.json")
            config = {field: receipt[field] for field in ("model", "effort")}
            if (config != {field: cost[field] for field in config} or receipt["request_sha"] != key
                    or digest(load(folder / "answer.json")) != item["response_sha"]
                    or receipt["response_sha"] != item["response_sha"]
                    or digest({**config, "prompt": load(folder / "input.json")["prompt"]}) != key):
                raise ValueError("A model request or response no longer matches its frozen receipt")
            usage = receipt.get("cli_usage") or {}
            result.update({k: usage.get(k) or 0 for k in keys})
            result["calls"] += 1
            result["measured_call_seconds"] += receipt["seconds"]
    return {**result, "measured_call_seconds": round(result["measured_call_seconds"], 3), "new_fees": 0}


def matched_pair(groups, first, second, key):
    return group_bootstrap({group: [arms[first][key] - arms[second][key]] for group, arms in groups.items()
                            if first in arms and second in arms})


def selection_metrics(private, root):
    cases = load(root / "source_study_plan.json")["cases"]
    reference = load(root / "source_independent_reference.json")["cases"]
    groups, costs, labels, interactions = {}, defaultdict(list), Counter(), defaultdict(Counter)
    detail = []
    for case in cases:
        name = case["id"]
        replies = load(root / "source_screening" / f"{name}.json")["arms"]
        loss = root / "history_ablation" / f"{name}.json"
        if loss.is_file():
            replies["low_without_reply_metadata"] = load(loss)
        candidates = reference[name]["candidates"]
        if set(candidates) != set(case["candidates"]):
            raise ValueError("The independent source references do not cover the fixed panel")
        labels.update(row["value"] for row in candidates.values())
        for row in candidates.values():
            interactions[row["prior_interaction"]][row["value"]] += 1
        positive = {key for key, row in candidates.items() if row["value"] == "distinct"}
        arms = {}
        for arm, outcome in replies.items():
            costs[arm].append(outcome["cost"])
            order = outcome["order"] or []
            k = case["k"]
            chosen = order[:k]
            tp = len(set(chosen) & positive)
            hits = [t for t, key in enumerate(order, 1) if key in positive]
            decisions = {row.get("page_id"): row for row in outcome.get("answer", {}).get("ranked", [])
                         if isinstance(row, dict) and isinstance(row.get("page_id"), str)}
            evidence = {row["id"]: row["text"] for page in (*case["packet"]["prefix"], *case["packet"]["candidates"])
                        for row in page["records"]}
            for page in case["packet"]["prefix"]:
                for link in page["links"]:
                    preview = link.get("preview")
                    if preview:
                        evidence.setdefault(preview["source_id"], link["label"])
            arms[arm] = {"correct": tp, "selected": len(chosen), "positives": len(positive), "valid": bool(order),
                         "ap": sum(i / rank for i, rank in enumerate(hits, 1)) / len(positive) if positive else None,
                         "value_correct": sum(decisions[key].get("value") == candidates[key]["value"]
                                              for key in decisions.keys() & candidates.keys()),
                         "relation_correct": sum(decisions[key].get("prior_interaction") == candidates[key]["prior_interaction"]
                                                 for key in decisions.keys() & candidates.keys()),
                         "exact_ranker_citation_rows": sum(exact_spans(decisions[key].get("evidence"), evidence)
                                                           for key in decisions.keys() & candidates.keys()),
                         "selected_value": [candidates[key]["value"] for key in chosen]}
            detail.append({"world": name, "method": arm, "chosen": chosen, "missed": sorted(positive - set(chosen)),
                           "reference": candidates, "ranker_decisions": decisions})
        groups[name] = arms
    summary = {}
    for arm, measures in costs.items():
        scores = [arms[arm] for arms in groups.values() if arm in arms]
        tp, n, want = (sum(score[key] for score in scores) for key in ("correct", "selected", "positives"))
        ap = [score["ap"] for score in scores if score["ap"] is not None]
        summary[arm] = {**prf(tp, n - tp, want - tp), "mean_ap_on_positive_worlds": sum(ap) / len(ap) if ap else None,
                        "valid_worlds": sum(score["valid"] for score in scores),
                        "value_correct": sum(score["value_correct"] for score in scores) if arm != "frequency" else None,
                        "relation_correct": sum(score["relation_correct"] for score in scores) if arm != "frequency" else None,
                        "cost": verified_cost(private, measures)}
    pairs = {"low_minus_max": matched_pair(groups, "low", "max", "correct"),
             "low_minus_frequency": matched_pair(groups, "low", "frequency", "correct")}
    if "low_without_reply_metadata" in summary:
        pairs["low_minus_masked_history"] = matched_pair(groups, "low", "low_without_reply_metadata", "correct")
    return {"groups": groups, "arms": summary, "references": dict(labels),
            "by_prior_interaction": {key: dict(value) for key, value in interactions.items()}, "formal_confirmation": "locked",
            "paired_delta": pairs,
            "private_details": detail}


def score_event(report, decisions, reference, materials):
    expected = {(canonical(row["name"]), row["date"]): row for row in reference["events"]}
    rows, judgments = report["events"], decisions["events"]
    if len(rows) != len(judgments) or len(report["uncertain"]) != len(decisions["uncertain"]):
        raise ValueError("Event judgments must cover every reported row in order")
    seen, complete = set(), set()
    counts = Counter()
    field_counts = {field: Counter(reference=sum(row.get(field) is not None for row in expected.values()))
                    for field in EVENT_FIELDS}
    for row, judge in zip(rows, judgments):
        evidence = row.get("evidence")
        evidence = evidence if isinstance(evidence, dict) else {}
        match = judge.get("match")
        key = (canonical(match.get("name")), match.get("date")) if isinstance(match, dict) else None
        if key and key not in expected:
            raise ValueError(f"Independent event match is outside the reference: {key}")
        occurrence = (key in expected and judge["occurrence"] == "supported"
                      and exact_spans(evidence.get("occurrence"), materials))
        partial = (row.get("name") is None and judge["occurrence"] == "partial_supported"
                   and exact_spans(evidence.get("occurrence"), materials))
        duplicate = occurrence and key in seen
        fresh = occurrence and not duplicate
        counts["duplicates"] += int(duplicate or judge.get("issue") == "duplicate_uncertainty")
        counts["overmerge"] += int(judge.get("issue") == "merged_occurrences")
        counts["oversplit"] += int(judge.get("issue") == "split_occurrence")
        counts["disputed"] += int(judge["occurrence"] == "disputed")
        if partial:
            counts["partial_records"] += 1
            counts["partial_fields"] += sum(row.get(field) is not None and judge["fields"].get(field) == "supported"
                                            and exact_spans(evidence.get(field), materials) for field in ("date", "venue"))
            continue
        counts["named_predictions"] += 1
        reference_row = expected.get(key, {})
        all_fields = fresh
        if fresh:
            seen.add(key)
        for field, tally in field_counts.items():
            value = row.get(field)
            supplied = value is not None
            tally["asserted"] += int(supplied)
            accepted = (fresh and supplied and judge["fields"].get(field) == "supported"
                        and exact_spans(evidence.get(field), materials))
            tally["supported"] += int(accepted)
            tally["disputed"] += int(judge["fields"].get(field) == "disputed")
            all_fields &= accepted if reference_row.get(field) is not None else not supplied
        if all_fields:
            complete.add(key)
    supported_notes = [row for row, item in zip(decisions["uncertain"], report["uncertain"])
                       if row["status"] == "supported" and exact_spans(item.get("evidence"), materials)]
    counts["partial_fields_in_notes"] = sum(len(set(row.get("confirmed_partial_fields", [])) & {"date", "venue"})
                                            for row in supported_notes)
    fields = {key: prf(value["supported"], value["asserted"] - value["supported"],
                       value["reference"] - value["supported"]) | {"disputed": value["disputed"]}
              for key, value in field_counts.items()}
    return {"occurrence": prf(len(seen), counts["named_predictions"] - len(seen), len(expected) - len(seen)),
            "complete": prf(len(complete), counts["named_predictions"] - len(complete), len(expected) - len(complete)),
            "complete_count": len(complete), "fields": fields, "valid_uncertainty_notes": len(supported_notes),
            "recovered_keys": sorted(seen), "complete_keys": sorted(complete), **counts}


def event_metrics(private, root):
    packets = load(root / "event_blind_packet.json")["cases"]
    mapping = load(root / "event_blind_mapping.json")
    ratings = load(root / "event_blind_scores.json")["cases"]
    if digest(packets) != mapping["packet_sha"] or set(packets) != set(ratings):
        raise ValueError("Blind public-event judgments do not cover the frozen packet")
    reference = {row["id"]: row for row in load(event_data(root) / "independent_reference.json")["groups"]}
    results = defaultdict(dict)
    for label, packet in packets.items():
        key = mapping["cases"][label]
        documents = {row["id"]: row["text"] for row in packet["packet"]["sources"]}
        scored = score_event(packet["report"], ratings[label], reference[key["case"]], documents)
        for arm in key["arms"]:
            results[key["case"]][arm] = scored

    def combined(rows):
        return prf(*(sum(row[key] for row in rows) for key in ("tp", "fp", "fn")))

    summary = {}
    for arm in next(iter(results.values())):
        rows = [group[arm] for group in results.values()]
        costs = []
        for case in results:
            if arm in ("direct", "gpt_self_review", "local_residual"):
                costs.append(load(root / "event_baseline" / f"{case}.json")["cost"])
                if arm != "direct":
                    costs.append(load(root / "event_review" / f"{case}.json")["arms"][arm]["cost"])
            else:
                costs.append(load(root / "event_joint" / f"{case}.json")["cost"])
        summary[arm] = {"occurrence": combined([row["occurrence"] for row in rows]),
                        "complete": combined([row["complete"] for row in rows]),
                        "fields": {field: combined([row["fields"][field] for row in rows]) for field in EVENT_FIELDS},
                        "valid_uncertainty_notes": sum(row["valid_uncertainty_notes"] for row in rows),
                        "errors": {k: sum(row.get(k, 0) for row in rows) for k in (
                            "duplicates", "overmerge", "oversplit", "disputed", "partial_records", "partial_fields",
                            "partial_fields_in_notes")},
                        "cost": verified_cost(private, costs)}
    return {"groups": dict(results), "arms": summary, "formal_confirmation": "locked",
            "paired_complete": {f"{arm}_minus_direct": matched_pair(results, arm, "direct", "complete_count")
                                for arm in summary if arm != "direct"},
            "local_minus_budget_matched_gpt": matched_pair(results, "local_residual", "gpt_self_review", "complete_count")}


def joint_replay_metrics(root):
    packets = load(root / "event_blind_packet.json")["cases"]
    mapping = load(root / "event_blind_mapping.json")
    ratings = load(root / "event_blind_scores.json")["cases"]
    references = {row["id"]: row for row in load(event_data(root) / "independent_reference.json")["groups"]}
    if digest(packets) != mapping["packet_sha"]:
        raise ValueError("Blind extraction dataset hash mismatch")
    output = {}
    for label, identity in mapping["cases"].items():
        if "joint_extraction" not in identity["arms"]:
            continue
        case = identity["case"]
        before = packets[label]["report"]
        judges = ratings[label]
        documents = {row["id"]: row["text"] for row in packets[label]["packet"]["sources"]}
        reprojected = load(root / "event_joint_span_replay" / f"{case}.json")
        arms = {}
        for arm, report in reprojected["arms"].items():
            rows = [{k: v for k, v in row.items() if k in (*EVENT_FIELDS, "evidence")} for row in report["events"]]
            matching = []
            available = list(range(len(before["events"])))
            for row in rows:
                offset = next((i for i in available if before["events"][i] == row), None)
                if offset is None:
                    raise ValueError("Reprojection produced a record not seen by the blind judge")
                available.remove(offset)
                matching.append(judges["events"][offset])
            arms[arm] = score_event({"events": rows, "uncertain": before["uncertain"]},
                                    {"events": matching, "uncertain": judges["uncertain"]}, references[case], documents)
        output[case] = {"arms": arms, "atoms": reprojected["decisions"].get("atoms"),
                        "state": reprojected["decisions"].get("state", "PROJECTED")}
    return {"groups": output, "new_model_requests": 0, "scope": "seen development; same blind extraction scores",
            "totals": {arm: {metric: sum(r["arms"][arm][metric]["tp"] for r in output.values())
                             for metric in ("occurrence", "complete")} for arm in ("j1", "rj")}}


DAY_WORDS = {"今日": 0, "今天": 0, "今晨": 0, "今早": 0, "昨晚": -1, "昨天": -1, "昨日": -1, "前天": -2}
OCCURRENCE_WORDS = ("举行", "举办", "办完", "结束", "落幕", "开展", "完成")


def relative_date_parts(event, docs):
    """Separate an existing source-date literal from the accompanying verbatim passage."""
    evidence = event.get("evidence")
    spans = evidence.get("date") if isinstance(evidence, dict) else None
    if not isinstance(spans, list) or not event.get("date"):
        return None
    body = {row["id"]: row["text"] for row in docs}
    dates = {row["id"]: row["date"] for row in docs}
    valid = [item for item in spans if exact_spans([item], body)]
    metadata = [item for item in spans if item not in valid]
    if not valid or not metadata:
        return None
    date_inputs = []
    for item in metadata:
        if not isinstance(item, dict):
            return None
        source_id, value = item.get("source_id"), item.get("quote")
        if not isinstance(source_id, str) or not value or dates.get(source_id) != value:
            return None
        companion = []
        for span in valid:
            text = span["quote"]
            if span["source_id"] == source_id and any(verb in text for verb in OCCURRENCE_WORDS):
                companion.extend(offset for term, offset in DAY_WORDS.items() if term in text)
        if len(set(companion)) != 1:
            return None
        try:
            calculated = (date.fromisoformat(value) + timedelta(days=companion[0])).isoformat()
        except ValueError:
            return None
        if calculated != event["date"]:
            return None
        date_inputs.append({"source_id": source_id, "kind": "visible_document_date", "value": value})
    return {"quotes": valid, "typed_metadata": date_inputs}


def event_date_sensitivity(root):
    """Offline common formatting correction, retaining the frozen main scores."""
    packets = load(root / "event_blind_packet.json")["cases"]
    mapping = load(root / "event_blind_mapping.json")
    ratings = load(root / "event_blind_scores.json")["cases"]
    refs = {row["id"]: row for row in load(event_data(root) / "independent_reference.json")["groups"]}
    if digest(packets) != mapping["packet_sha"]:
        raise ValueError("Blind evaluation material has changed")
    delta = defaultdict(Counter)
    changed = []
    for label, packet in packets.items():
        case = mapping["cases"][label]
        reference = refs[case["case"]]
        report = packet["report"]
        score = ratings[label]
        src = {row["id"]: row["text"] for row in packet["packet"]["sources"]}
        before = score_event(report, score, reference, src)
        rows, judges = [], []
        repairs = 0
        for offset, (event, judge) in enumerate(zip(report["events"], score["events"])):
            update = relative_date_parts(event, packet["packet"]["sources"])
            if (update and judge["occurrence"] == "supported" and judge["fields"]["date"] == "unsupported"
                    and isinstance(judge.get("match"), dict) and judge["match"].get("date") == event["date"]):
                repairs += 1
                changed.append({"case": label, "record": offset, **update})
                event = {**event, "evidence": {**event["evidence"], "date": update["quotes"]}}
                judge = {**judge, "fields": {**judge["fields"], "date": "supported"}}
            rows.append(event)
            judges.append(judge)
        after = score_event({**report, "events": rows}, {**score, "events": judges}, reference, src)
        for arm in case["arms"]:
            delta[arm].update({"date_citations_repaired": repairs,
                               "complete_before": before["complete_count"], "complete_after": after["complete_count"]})
    return {"scope": "common locator-only sensitivity; unchanged original reports, no changes to frozen scoring",
            "new_model_requests": 0, "arms": dict(delta), "private_repairs": changed}


def downstream_metrics(private, root):
    packets = load(root / "source_downstream_blind_packet.json")["cases"]
    mapping = load(root / "source_downstream_blind_map.json")
    ratings = load(root / "source_downstream_blind_scores.json")["cases"]
    if digest(packets) != mapping["packet_sha"] or set(packets) != set(ratings):
        raise ValueError("Blind report judgments do not cover the frozen packet")
    selects = load(root / "source_study_plan.json")["cases"]
    groups = defaultdict(dict)
    arms = sorted({arm for row in mapping["cases"].values() for arm in row["arms"]})
    panels = ("attributes", "interests", "experiences")
    reference_by_case = {case["id"]: case for case in selects}
    for label, packet in packets.items():
        judge = ratings[label]
        asserts = packet["assertions"]
        if len(asserts) != len(judge):
            raise ValueError("Blind report judge must cover every displayed assertion")
        key = mapping["cases"][label]
        choices = reference_by_case[key["case"]]["packet"]["prefix"]
        before = {row["id"]: row["text"] for page in choices for row in page["records"]}
        for page in choices:
            for link in page["links"]:
                if link.get("preview"):
                    before.setdefault(link["preview"]["source_id"], link["label"])
        visible = {row["id"]: row["text"] for row in packet["seen_records"]}
        tally = {panel: Counter() for panel in panels}
        for assertion, decision in zip(asserts, judge):
            panel = assertion["panel"]
            status = decision["status"]
            if status not in ("supported", "overstated", "unsupported", "wrong", "duplicate", "disputed"):
                raise ValueError("Unknown report-judgment state")
            quotes = assertion["claim"].get("evidence", [])
            if status == "supported" and not exact_spans(quotes, visible):
                status = "unlocatable"
            tally[panel][status] += 1
            if status == "supported" and not exact_spans(quotes, before):
                tally[panel]["supported_with_new_excerpt"] += 1
        for arm in key["arms"]:
            groups[key["case"]][arm] = {"panels": {k: dict(v) for k, v in tally.items()},
                                        "supported": sum(v["supported"] for v in tally.values())}
    summary = {}
    for arm in arms:
        costs, tallies = [], {panel: Counter() for panel in panels}
        worlds = 0
        for case, compared in groups.items():
            if arm not in compared:
                continue
            worlds += 1
            for panel in panels:
                tallies[panel].update(compared[arm]["panels"][panel])
            costs.append(load(root / "source_downstream" / f"{case}.json")["arms"][arm]["cost"])
            if arm in ("low", "max"):
                costs.append(load(root / "source_screening" / f"{case}.json")["arms"][arm]["cost"])
        panel_stats = {}
        for name, values in tallies.items():
            reviewed = sum(value for status, value in values.items() if status not in ("disputed", "supported_with_new_excerpt"))
            panel_stats[name] = {**values, "assertions": reviewed + values["disputed"],
                                 "precision_without_disputes": values["supported"] / reviewed if reviewed else None}
        summary[arm] = {"worlds": worlds, "panels": panel_stats,
                        "cost": verified_cost(private, costs)}
    return {"groups": dict(groups), "arms": summary, "formal_confirmation": "locked",
            "paired_supported": {f"low_minus_{arm}": matched_pair(groups, "low", arm, "supported")
                                 for arm in arms if arm != "low" and any("low" in r and arm in r for r in groups.values())}}


def calibration_metrics(private, root):
    packets = load(root / "calibration_blind_packet.json")["cases"]
    mapping = load(root / "calibration_blind_mapping.json")
    judges = load(root / "calibration_blind_scores.json")["cases"]
    if digest(packets) != mapping["packet_sha"] or set(packets) != set(judges):
        raise ValueError("Calibration judgments do not cover the masked reports")
    source = private / "profile_signal_dev_v4"
    graph = PublicGraph(load(source / "public.json"))
    refs = {row["group_id"]: row for row in load(source / "independent_reference.json")["groups"]}
    plans = {row["id"]: row for row in load(root / "profile_baseline_plan.json")["plans"]}
    measured, visible_count, exact_recovered = {}, 0, 0
    for label, packet in packets.items():
        group = mapping["cases"][label]
        plan = plans[group]
        session = Session(graph, plan["target"], len(plan["pages"]), protocol=OBSERVED)
        for page in plan["pages"][1:]:
            session.read(page)
        if len(packet["assertions"]) != len(judges[label]):
            raise ValueError("Calibration score does not cover every assertion")
        expected = [row for row in refs[group]["claims"] if row["kind"] == "attribute" and row["status"] == "supported"
                    and row.get("field") in FIELDS and observed_witness(row, session)]
        sources = {item["id"]: item["text"] for item in packet["seen_records"]}
        supported = [row["claim"] for row, judgment in zip(packet["assertions"], judges[label])
                     if row["panel"] == "attributes" and judgment["status"] == "supported"
                     and exact_spans(row["claim"]["evidence"], sources)]
        exact = [row for row in expected if any(
            item["field"] == row["field"] and field_value(row["field"], item["value"]) == field_value(row["field"], row["value"])
            for item in supported)]
        visible_count += len(expected)
        exact_recovered += len(exact)
        measured[group] = {"expected": expected, "supported_attributes": supported, "exact_matches": exact,
                           "statuses": dict(Counter(j["status"] for j in judges[label]))}
    costs = [load(root / "profile_baseline" / f"{group}.json")["cost"] for group in measured]
    return {"scope": "four seen development routes with frozen independent canonical references",
            "worlds": len(measured), "visible_canonical": visible_count, "exact_canonical_recovered": exact_recovered,
            "supported_attribute_assertions": sum(len(row["supported_attributes"]) for row in measured.values()),
            "cost": verified_cost(private, costs), "private_rows": measured}
