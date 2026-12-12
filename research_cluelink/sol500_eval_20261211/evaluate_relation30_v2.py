#!/usr/bin/env python3
"""Private, post-seal scoring for Relation30v2 and its fixed matched control.

Use this CLI in a separate process from inference. It never dispatches a model.
Only final answers can create anonymous one-pass semantic review items.
Candidate diagnostics cannot change any answer, review queue or evidence label.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import fcntl
import hashlib
from itertools import combinations
import json
from pathlib import Path
import re
import tempfile

import evaluate as ev
import new_evaluate30 as previous
import recount30 as rc
import semantic_review as sr

REPO = Path(__file__).resolve().parents[2]
RUNS = REPO / "private_runs"
V1, V2, CONTROL = "Relation30v1", "Relation30v2", "MatchedGeneric"
CONTROL_GROUP = "mechanism_control20"
ALL, SP, S = "fixed_all_questions", "common_full_supported_plus_partial", "common_full_supported_supplement"
SECTIONS = {ALL: "固定全部题", SP: "共同 Full S+P", S: "共同 Full 仅 S"}
PROFILE = {"model": "gpt-6.1-terra", "effort": "medium", "paid_api_cost": 0}
REVIEW = {"model": "gpt-6-astra", "effort": "max", "paid_api_cost": 0, "fresh_context": True}
SHA = rc.digest
READ = rc.read


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_keys(obj, expected, source):
    for key, value in expected.items():
        require(key in obj and obj[key] == value, f"Mismatch for {key} in {source}")


def sealed_stage(root, target, arm, stage, required=(), expected=None):
    """Missing stage receipts are pending. Present receipts must be verifiable."""
    folder = root / "sealed" / target / arm / stage
    path = folder / "receipt.json"
    if not path.exists():
        return None
    r = READ(path)
    check_keys(r, {**PROFILE, "context": "fresh", "target_id": target, "arm": arm,
                   "stage": stage, **(expected or {})}, path)
    outputs = r["outputs"]
    require({"raw.json", "dispatch_receipt.json", *required} <= set(outputs), f"Missing sealed files in {path}")
    for name, digest in outputs.items():
        require(Path(name).name == name and SHA(folder / name) == digest, f"Changed output {folder / name}")
    dispatch = folder / "dispatch_receipt.json"
    d = READ(dispatch)
    check_keys(d, {**PROFILE, "input_sha256": r["input_sha256"]}, dispatch)
    require(d.get("agent_id", d.get("reader_id")) == r["agent_id"]
            and (d.get("fresh_context") is True or d.get("context") == "fresh"),
            f"Incorrect dispatch identity or context in {dispatch}")
    if "registry_manifest_sha256" in (expected or {}):
        job = root / "prompts" / target / arm / stage
        require(SHA(job / "job.json") == r["job_sha256"]
                and SHA(job / "model_input.md") == r["input_sha256"], f"Changed sealed job inputs in {job}")
    return r


def review_registry(folder, forbidden=()):
    """Check pending assignments as well as sealed results, including old U labels."""
    assignments = set()
    registry_hashes = {}
    for p in sorted(folder.glob("batch*/registry.json")):
        batch, reg = p.parent, READ(p)
        check_keys(reg, {**REVIEW, "rubric_file_sha256": SHA(ev.__file__),
                         "input_sha256": SHA(batch / "model_input.md")}, p)
        items = READ(batch / "items.json")
        ids = [ev.unique_key(x["field"], x["candidate"], x["reference"],
                             x["precommitted_aliases_or_members"]) for x in items]
        require(ids == reg["ids"] == [i["id"] for i in items]
                and len(ids) == len(set(ids)), f"Review item mismatch in {batch}")
        require((batch / "model_input.md").read_text(encoding="utf-8") == ev.semantic_prompt(items),
                f"Blind review input mismatch in {batch}")
        require(not (set(ids) & assignments or set(ids) & set(forbidden)),
                "An item is assigned for semantic review more than once")
        assignments.update(ids)
        registry_hashes[batch.name] = SHA(p)
        for name in ("dispatch.json", "receipt.json"):
            if (batch / name).exists():
                check_keys(READ(batch / name), {**REVIEW, "input_sha256": reg["input_sha256"]}, batch / name)
    return assignments, registry_hashes


def review_records(folder, forbidden=()):
    assigned, hashes = review_registry(folder, forbidden)
    decisions, receipts = previous.semantic_decisions(folder, forbidden)
    require(set(decisions) <= assigned, "Semantic receipt without corresponding assignment")
    return decisions, assigned, {"registries": hashes, "receipts": {Path(k).parent.name: v for k, v in receipts.items()}}


def mark_v2_review(root, batch, agent):
    """Use a distinct v2 namespace so old live reviewers cannot be reused.

    Only dispatch naming differs from semantic_review.mark; rubric, inputs,
    model, effort and the one-pass result sealing are unchanged.
    """
    require(bool(agent) and agent.rsplit("/", 1)[-1] == "v2_s5_sem_" + batch,
            "Record the exact fresh v2 review spawn identity: v2_s5_sem_batchNNNN")
    folder = root / "semantic_review" / batch
    registry = READ(folder / "registry.json")
    require(SHA(folder / "model_input.md") == registry["input_sha256"],
            "Immutable semantic input changed")
    for path in (root / "semantic_review").glob("batch*/dispatch.json"):
        require(READ(path)["agent_id"] != agent, "Review reader already assigned to a batch")
    sr.write(folder / "dispatch.json", {**REVIEW, "agent_id": agent,
             "input_sha256": registry["input_sha256"],
             "dispatched_at": datetime.now(timezone.utc).isoformat(),
             "identity_evidence": "Actual collaboration.spawn_agent identity recorded by operator; no provider cryptographic attestation",
             "dispatch_namespace": "Relation30v2"})
    return {"batch": batch, "agent_id": agent}


def verify_replay(v1, old, truth, overlap):
    """Reproduce the fixed archive from sealed records and match its serialized SHA-256."""
    archive = v1 / "evaluation/cycle0005"
    frozen = READ(archive / "provenance.json")
    expected = {k: v for k, v in frozen.items() if k not in ("created_at_utc", "fingerprint")}
    require(previous.json_key(expected) == frozen["fingerprint"], "Changed v1 provenance")
    report, scores, blind, _, actual = previous.analyze(v1, old, truth, overlap)
    # Checkpoint restoration can change the absolute prefix of file paths.
    for key in ("legacy_semantic_receipt_hashes", "new_semantic_receipt_hashes",
                "sealed_prediction_receipt_hashes"):
        depth = 5 if key == "sealed_prediction_receipt_hashes" else 3
        for data in (actual, expected):
            normalized = {"/".join(Path(k).parts[-depth:]): v for k, v in data[key].items()}
            require(len(normalized) == len(data[key]), "Ambiguous v1 provenance suffixes")
            data[key] = normalized
    require(actual == expected, "V1 replay uses different sealed sources, audit, classifier or scoring inputs")
    require(not blind and report["all_primary_predictions_complete"], "V1 final cycle is incomplete")
    for name, obj in (("scores_private.json", scores), ("report.json", report)):
        replay = (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
        require(hashlib.sha256(replay).hexdigest() == SHA(archive / name), f"V1 replay mismatch for {name}")
    scores[V1] = scores.pop("Relation30")
    return scores, {name: SHA(archive / name) for name in ("provenance.json", "scores_private.json", "report.json")}


def baseline(run, old, v1, truth, overlap):
    scores, archive = verify_replay(v1, old, truth, overlap)
    _, views, _, _, schema, _ = rc.load_verified(old)
    reg = run / "registry"
    scope = READ(reg / "scope.json")
    original = READ(v1 / "registry/scope.json")
    check_keys(scope, {k: original[k] for k in ("targets", "development_targets", "validation_targets",
                                                "control_targets", "fields")}, reg / "scope.json")
    require(SHA(reg / "questions.json") == SHA(v1 / "registry/questions.json"), "Changed 30-field questions")
    questions = READ(reg / "questions.json")
    q_by_target = defaultdict(list)
    for q in questions:
        q_by_target[q["target_id"]].append(q)
    for target in scope["targets"]:
        for arm, stage in (("DirectHome", "answer"), ("DirectFull", "answer"),
                           ("ClueFull", "prepare"), ("ClueFull", "final")):
            require(sealed_stage(old, target, arm, stage), "Missing original method receipt")
        for arm in previous.NEW_ARMS:
            if arm == "Relation30" or target in scope["control_targets"]:
                require(sealed_stage(v1, target, arm, "single"), "Missing v1 method receipt")
    zero = sorted(READ(overlap)["zero_record_overlap_targets"])
    require(len(set(zero)) == len(zero) == 64, "Expected 64 validation targets with no shared development records")
    groups = {"first100": scope["targets"], "legacy20": scope["development_targets"],
              "validation80": scope["validation_targets"], "validation_no_development_record_overlap": zero,
              CONTROL_GROUP: scope["control_targets"]}
    provenance = {"verified_v1_cycle0005": archive, "truth_sha256": SHA(truth), "overlap_sha256": SHA(overlap),
                  "scope_sha256": SHA(reg / "scope.json"), "questions_sha256": SHA(reg / "questions.json"),
                  "code_sha256": {Path(p).name: SHA(p) for p in
                                  (__file__, ev.__file__, ev.trial.__file__, previous.__file__, sr.__file__, rc.__file__)},
                  "sealed_prediction_receipt_hashes": {}, "semantic_reviews": {}}
    semantic, counts = {}, {}
    for name, folder in (("legacy", old / "semantic_review"), (V1, v1 / "evaluation/semantic_review"),
                         ("current", run / "evaluation/semantic_review")):
        decisions, assigned, hashes = review_records(folder, semantic)
        if name != "current":
            require(assigned == set(decisions), "Historical semantic queue is incomplete")
        counts[name] = {"sealed_unique": len(decisions), "sealed_U": sum(x["label"] == "U" for x in decisions.values()),
                        "assigned_pending": len(assigned - decisions.keys())}
        semantic.update(decisions)
        provenance["semantic_reviews"][name] = hashes
    refs = ev.reference_rows(READ(truth), questions)
    return scores, views, groups, q_by_target, refs, schema["fields"], semantic, counts, provenance


def stage_inputs(run, v1, target):
    # The Full material, retained questions and DirectFull initial answer are shared.
    result = {"registry_manifest_sha256": SHA(run / "registry/manifest.json")}
    for key, name in (("material_sha256", f"views/{target}/Full.json"),
                      ("questions_sha256", f"questions_by_target/{target}.json"),
                      ("initial_sha256", f"initial/{target}/raw.json")):
        result[key] = SHA(v1 / "registry" / name)
        require(SHA(run / "registry" / name) == result[key], f"Changed public input or initial answer for {target}")
    availability = run / "registry/availability" / (target + ".json")
    initial = READ(v1 / "registry/initial" / target / "answers.json")["answers"]
    require(READ(availability) == {q: "gap" if ev.trial.is_abstention(a["value"]) else "answered"
                                   for q, a in initial.items()}, "Changed preparation availability flags")
    require(SHA(run / "registry/initial" / target / "answers.json") ==
            SHA(v1 / "registry/initial" / target / "answers.json"), "Changed normalized DirectFull input")
    return {"prep": {**result, "initial_sha256": None, "availability_sha256": SHA(availability)},
            "final": {**result, "availability_sha256": None}}


def load_pair(run, target, arm, questions, inputs, receipt_hashes):
    path = run / "sealed" / target / arm
    prep = sealed_stage(run, target, arm, "prep", ("graph.json",), inputs["prep"])
    if not prep:
        require(not (path / "final/receipt.json").exists(), "Final receipt lacks its preparation dependency")
        return None
    prep_hash = SHA(path / "prep/receipt.json")
    receipt_hashes[f"{target}/{arm}/prep"] = prep_hash
    initial = READ(path / "prep/graph.json")["candidates"]
    final = sealed_stage(run, target, arm, "final",
                         ("graph.json", "prep_graph.json", "additions.json", "origins.json",
                          "answers.json", "decisions.json", "changes.json"), inputs["final"])
    packet = {"prep": initial, "final": None}
    if not final:
        return packet
    folder = path / "final"
    check_keys(final["dependencies"], {"preparation_receipt_sha256": prep_hash,
                                       "preparation_graph_sha256": prep["outputs"]["graph.json"]}, folder)
    require(prep["agent_id"] != final["agent_id"], "Prep and final must have separate dispatch identities")
    require(final["outputs"]["prep_graph.json"] == prep["outputs"]["graph.json"], "Preparation graph changed")
    receipt_hashes[f"{target}/{arm}/final"] = SHA(folder / "receipt.json")
    added = READ(folder / "additions.json").get("candidates", [])
    merged = READ(folder / "graph.json")["candidates"]
    origins = READ(folder / "origins.json")["candidates"]
    expected = {c["id"]: s for s, rows in (("prep", initial), ("final", added)) for c in rows}
    require(len(expected) == len(initial) + len(added) == len(merged) and expected == origins
            and {c["id"]: c for c in merged} == {c["id"]: c for c in initial + added},
            "Final candidate graph or candidate stage attribution changed")
    answers = READ(folder / "answers.json")["answers"]
    require(set(answers) == {q["question_id"] for q in questions}, "Sealed final answer scope mismatch")
    require(all("value" in a and isinstance(a.get("confidence"), (int, float)) for a in answers.values()),
            "Invalid final answer")
    packet.update(final=added, answers=answers, decisions=READ(folder / "decisions.json"),
                  changes=READ(folder / "changes.json"))
    return packet


def score_final(questions, answers, refs, fields, semantic, pending):
    rows = {}
    for q in questions:
        qid, field = q["question_id"], q["field"]
        answer = answers[qid]
        result = ev.classify(field, answer, refs[qid], semantic)
        rows[qid] = {"value": answer["value"], "confidence": answer["confidence"], **result,
                     "field": field, "target_id": q["target_id"], "group": q["group"]}
        # U from an existing review has no semantic_id and must never be retried.
        if "semantic_id" in result:
            item = previous.blind_item(q, answer, refs[qid], fields)
            require(item["id"] not in semantic and item["id"] == result["semantic_id"],
                    "Unrecognized pending semantic identity")
            pending[item["id"]] = item
    return rows


def candidate_trace(arm, packet, questions, before, after, views, refs, semantic):
    """Join only by declared field. Shared citations or equal values never imply adoption."""
    final = packet["final"] is not None
    changes = {x["question_id"]: x for x in packet.get("changes", ())}
    decisions = packet.get("decisions", {})
    reported = set(decisions.get("used_candidate_ids", ()))
    rejected = {x["candidate_id"] for x in decisions.get("rejected_candidates", ())}
    by_field = defaultdict(list)
    allowed = {q["field"] for q in questions}
    for stage in ("prep", "final"):
        for c in packet[stage] or []:
            require(c["field"] in allowed, "Candidate points outside retained fields")
            by_field[c["field"]].append((stage, c))
    trace = []
    for q in questions:
        qid, field = q["question_id"], q["field"]
        change = changes.get(qid, {})
        status = change.get("status", "no_patch") if final else "pending"
        applied = set(change.get("used_candidate_ids", ())) if status == "applied" else set()
        candidates = []
        for stage, c in by_field[field]:
            label = ev.classify(field, c, refs[qid], semantic)
            cid = c["id"]
            candidates.append({"id": cid, "stage": stage, "label": label["label"], "basis": label["basis"],
                               "reported_used": cid in reported if final else None,
                               "reported_rejected": cid in rejected if final else None,
                               "reported_in_applied_patch": cid in applied if final else None})
        trace.append({"arm": arm, "question_id": qid, "target_id": q["target_id"], "field": field,
                      "Full_evidence": views["Full"][qid]["status"], "DirectFull_label": before[qid]["label"],
                      "final_label": after[qid]["label"] if final else None, "patch_status": status,
                      "applied_patch_candidate_ids": sorted(applied) if final else None,
                      "applied_ids_outside_declared_field": sorted(applied - {c["id"] for c in candidates})
                      if final else None, "candidates": candidates})
    return trace


def job(targets, completed):
    pending = [t for t in targets if t not in completed]
    return {"planned_count": len(targets), "completed_count": len(completed), "pending_count": len(pending),
            "planned_targets": targets, "completed_targets": completed, "pending_targets": pending}


def compare(ids, before, after):
    matched = ids & before.keys() & after.keys()
    a = {qid: before[qid] for qid in matched}
    b = {qid: after[qid] for qid in matched}
    result = rc.compare(a, b)
    if len(matched) < len(ids):
        result["observed_only_paired_recovery_difference_completion_bounds"] = result[
            "paired_recovery_difference_completion_bounds"]
        result["paired_recovery_difference_completion_bounds"] = None
    return {**result, "planned_n": len(ids), "paired_completed_n": len(matched),
            "paired_pending_n": len(ids) - len(matched), "complete": matched == ids,
            "paired_before": {k: v for k, v in rc.outcomes(a).items() if k in rc.LABELS},
            "paired_after": {k: v for k, v in rc.outcomes(b).items() if k in rc.LABELS}}


def panel(ids, scores, arms):
    # Reuse frozen observed counts, pending conventions and C/U completion bounds.
    result = previous.panel(ids, scores, arms)
    for row in result["methods"].values():
        if not row["complete"]:
            for key in ("error_fraction", "abstention_fraction", "semantic_unresolved_fraction"):
                row["observed_only_" + key], row[key] = row[key], None
    result["comparisons"] = {a + "__" + b: compare(ids, scores[a], scores[b]) for a, b in combinations(arms, 2)}
    result["question_ids_sha256"] = hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()
    return result


def selections(ids, views):
    full = views["Full"]
    return {ALL: ids, SP: {q for q in ids if full[q]["status"] in ("supported", "partial")},
            S: {q for q in ids if full[q]["status"] == "supported"}}


def cohort(ids, scores, views, arms):
    sections = {name: panel(subset, scores, arms) for name, subset in selections(ids, views).items()}
    return {"people": len({views["Full"][q]["target_id"] for q in ids}), "fixed_questions": len(ids),
            "availability": rc.availability(ids, views), **sections,
            "common_question_ids_sha256": sections[SP]["question_ids_sha256"],
            "by_full_evidence_status": {state: sections[S] if state == "supported" else panel(
                {q for q in ids if views["Full"][q]["status"] == state}, scores, arms) for state in rc.STATES}}


def coverage(rows, stage, complete):
    """Question counts use a union within fields. A stage can contain multiple candidates."""
    groups = [[c for c in r["candidates"] if stage == "merged" or c["stage"] == stage] for r in rows]
    candidates = [c for g in groups for c in g]
    labels = Counter(c["label"] for c in candidates)
    found = sum(bool(g) for g in groups)
    correct = [[c for c in g if c["label"] == "C"] for g in groups]
    with_correct = sum(bool(g) for g in correct)
    out = {"observed_fields": len(rows), "candidate_count": len(candidates),
           "candidate_labels": {label: labels[label] for label in rc.LABELS},
           "unreviewed_candidate_U": sum(c["basis"] == "awaiting_one_pass_arm_blind_semantics" for c in candidates),
           "fields_with_non_abstaining_candidate": sum(any(c["label"] != "A" for c in g) for g in groups),
           "fields_with_candidate": found, "fields_without_candidate": len(rows) - found,
           "coverage": rc.ratio(found, len(rows)), "fields_with_confirmed_correct_candidate": with_correct,
           "confirmed_correct_coverage": rc.ratio(with_correct, len(rows)),
           "fields_without_confirmed_C_but_with_U": sum(not cs and any(c["label"] == "U" for c in g)
                                                        for g, cs in zip(groups, correct))}
    if complete:
        applied = [any(c["reported_in_applied_patch"] for c in g) for g in correct]
        missed = [r for r, g, used in zip(rows, correct, applied) if g and not used]
        out.update(fields_with_reported_candidate_use=sum(any(c["reported_used"] for c in g) for g in groups),
                   fields_with_reported_rejection=sum(any(c["reported_rejected"] for c in g) for g in groups),
                   fields_with_reported_use_of_correct_candidate=sum(any(c["reported_used"] for c in g) for g in correct),
                   fields_with_correct_candidate_in_applied_patch=sum(applied),
                   correct_candidate_applied_fraction=rc.ratio(sum(applied), with_correct),
                   fields_with_correct_candidate_but_no_reported_application=len(missed),
                   final_labels_when_correct_candidate_not_reported_applied=dict(Counter(r["final_label"] for r in missed)),
                   final_labels_when_correct_candidate_reported_applied=dict(Counter(
                       r["final_label"] for r, used in zip(rows, applied) if used)),
                   final_labels_without_candidate=dict(Counter(r["final_label"] for r, g in zip(rows, groups) if not g)))
    return out


def completed_diagnostics(rows):
    result = {stage: coverage(rows, stage, True) for stage in ("prep", "final", "merged")}
    result["final_first_coverage"] = sum(bool(r["candidates"]) and all(c["stage"] == "final"
                                        for c in r["candidates"]) for r in rows)
    result["final_first_confirmed_correct"] = sum(
        {c["stage"] for c in r["candidates"] if c["label"] == "C"} == {"final"} for r in rows)
    result["applied_without_reported_candidate_ids"] = sum(
        r["patch_status"] == "applied" and not r["applied_patch_candidate_ids"] for r in rows)
    result["applied_with_ids_outside_declared_field"] = sum(bool(r["applied_ids_outside_declared_field"]) for r in rows)
    result["transitions"] = dict(Counter(r["DirectFull_label"] + "->" + r["final_label"] for r in rows))
    return result


def diagnostics(rows, ids, scores, arm):
    prep = [r for r in rows if r["question_id"] in ids]
    final = [r for r in prep if r["final_label"] is not None]
    abstentions = {q for q in ids if scores["DirectFull"][q]["label"] == "A"}

    def subset_a(subset):
        return [r for r in subset if r["question_id"] in abstentions]

    raw_gaps = {q for q in ids if ev.trial.is_abstention(scores["DirectFull"][q]["value"])}
    return {"planned_fields": len(ids), "planned_DirectFull_abstentions": len(abstentions),
            "planned_prep_gap_flags": len(raw_gaps),
            "DirectFull_A_with_answered_flag": len(abstentions - raw_gaps),
            "pending_prep_fields": len(ids) - len(prep), "pending_final_fields": len(ids) - len(final),
            "all_sealed_preparations": {"all": coverage(prep, "prep", False),
                                        "DirectFull_abstentions": coverage(subset_a(prep), "prep", False)},
            "paired_final": {"all": completed_diagnostics(final),
                             "DirectFull_abstentions": completed_diagnostics(subset_a(final))},
            "DirectFull_to_final": compare(ids, scores["DirectFull"], scores[arm])}


def control_people(targets, question_map, views, scores):
    result = {}
    for section in SECTIONS:
        people = {}
        for target in targets:
            ids = {q["question_id"] for q in question_map[target]}
            pairs = selections(ids, views)[section]
            people[target] = compare(pairs, scores[CONTROL], scores[V2])
        changes = [p["confirmed_C_count_change"] for p in people.values() if p["complete"] and p["planned_n"]]
        result[section] = {"people": people, "complete_nonempty_people": len(changes),
                           "more_C": sum(v > 0 for v in changes), "equal_C": changes.count(0),
                           "fewer_C": sum(v < 0 for v in changes), "confirmed_C_count_change": sum(changes)}
    return result


def analyze(run, old, v1, truth, overlap):
    scores, views, groups, by_target, refs, fields, sem, review_counts, provenance = baseline(
        run, old, v1, truth, overlap)
    jobs, pending, traces = {}, {}, {}
    for arm, planned in ((V2, groups["first100"]), (CONTROL, groups[CONTROL_GROUP])):
        preps, finals, traces[arm], scores[arm] = [], [], [], {}
        for target in planned:
            questions = by_target[target]
            if not (run / "sealed" / target / arm / "prep/receipt.json").exists():
                require(not (run / "sealed" / target / arm / "final/receipt.json").exists(),
                        "Orphaned final receipt")
                continue
            packet = load_pair(run, target, arm, questions, stage_inputs(run, v1, target),
                               provenance["sealed_prediction_receipt_hashes"])
            preps.append(target)
            if packet["final"] is not None:
                finals.append(target)
                scores[arm].update(score_final(questions, packet["answers"], refs, fields, sem, pending))
            traces[arm].extend(candidate_trace(arm, packet, questions, scores["DirectFull"], scores[arm],
                                               views, refs, sem))
        jobs[arm] = {**job(planned, finals), "prep": job(planned, preps), "final": job(planned, finals)}
    sealed_ids = [READ(run / "sealed" / relative / "receipt.json")["agent_id"]
                  for relative in provenance["sealed_prediction_receipt_hashes"]]
    require(len(sealed_ids) == len(set(sealed_ids)), "Reader identity reused across sealed v2 stages")
    cohorts, diagnostic_reports = {}, {}
    for name, targets in groups.items():
        ids = {q["question_id"] for t in targets for q in by_target[t]}
        active = (CONTROL, V2) if name == CONTROL_GROUP else (V2,)
        cohorts[name] = cohort(ids, scores, views, (*rc.ARMS, V1, *active))
        diagnostic_reports[name] = {
            arm: {key: diagnostics(traces[arm], subset, scores, arm)
                  for key, subset in selections(ids, views).items()} for arm in active}
    first = cohorts["first100"]
    require(first[ALL]["planned_n"] == 3000 and first[SP]["planned_n"] == 1620,
            "The common frozen Full evidence denominator changed")
    control_ids = {q["question_id"] for t in groups[CONTROL_GROUP] for q in by_target[t]}
    history = cohort(control_ids, scores, views, ("DirectFull", "ClueFull", "NoType", "NoRelation", V1))
    report = {"schema": "sol100-relation30-v2-external-evaluation", "jobs": jobs,
              "profile_configuration": {**PROFILE, "context": "fresh", "sealed_stages": len(sealed_ids)},
              "semantic_configuration": REVIEW,
              "all_primary_predictions_complete": not jobs[V2]["pending_count"],
              "all_predictions_complete": not any(j["pending_count"] for j in jobs.values()),
              "new_unique_semantic_candidates_needing_one_pass": len(pending),
              "semantic_decisions_reused": review_counts, "cohorts": cohorts,
              "candidate_diagnostics": diagnostic_reports,
              "historical_control20": history,
              "matched_control20_by_person": control_people(groups[CONTROL_GROUP], by_target, views, scores),
              "limitations": [
                  "开发20、内部验证80及固定机制对照20均已有旧方法暴露。验证64人的记录 ID 与开发集无重叠，仍可能共享社交环境。",
                  "所有方法在相同题目上比较。S、P、N、X 来自固定 Full 独立审核。N 仅指未定位到支持，X 为证据审核未决。",
                  "C、W、A、U 分别为确认正确、错误、实际弃答、语义未决。待完成的阶段单列，完整题集恢复率待封存齐全后给出。",
                  "仅最终答案中首次出现的独立语义项进入匿名复核。既有 U 保留，候选诊断复用已有决定，无额外语义评判。",
                  "原弃答按 DirectFull 的封存评分 A 统计。prep 输入的 gap 来自原始答案是否为空，两者可能因语义判定而不同。",
                  "prep 覆盖可计入只有第一阶段封存的题目。与 final 对照时两阶段限于相同的已完成题目。final 栏只计新增候选。",
                  "采用指本字段已应用的修改明确列出同字段候选 ID。未报告采用也可能最终答对。自报 ID、相同表述和共同引文都不足以推断因果。",
                  "旧版 NoType 与 NoRelation 仅列历史附表。机制主对照为固定20人同模型两阶段的 MatchedGeneric 与 Relation30v2。",
                  "回执反映执行方记录的配置与文件哈希，服务提供方未独立签名。"]}
    return report, scores, [pending[k] for k in sorted(pending)], traces[V2] + traces[CONTROL], provenance


def markdown(report):
    lines = ["# Relation30v2 封存后的独立评分", "",
             "主表固定为 100 人 × 30 题，共同 Full S+P 共 1620 题。仅 S 为补充结果。"
             "确认恢复率为 C 除以同一题集题数，未决界限为 C/N 至 (C+U)/N。配对变化只计双方都已封存的题目。",
             "", "| 方法 | 计划人数 | prep 完成 | prep 待完成 | final 完成 | final 待完成 |",
             "|---|---:|---:|---:|---:|---:|"]
    for arm, j in report["jobs"].items():
        lines.append(f"| {arm} | {j['planned_count']} | {j['prep']['completed_count']} | "
                     f"{j['prep']['pending_count']} | {j['completed_count']} | {j['pending_count']} |")
    lines += ["", f"尚需首次语义复核的独立最终答案共 {report['new_unique_semantic_candidates_needing_one_pass']} 项。"
              "其中已分派或已建批但未回收的项目仍计入此数。", "", "## 口径与限制", ""]
    lines += ["- " + x for x in report["limitations"]]
    titles = {"first100": "整体100人", "legacy20": "开发20人", "validation80": "内部验证80人",
              "validation_no_development_record_overlap": "与开发记录无重叠的验证64人",
              CONTROL_GROUP: "固定机制对照20人", "history": "历史附表 · 旧版机制对照20人"}
    for name, c in {**report["cohorts"], "history": report["historical_control20"]}.items():
        f = c["availability"]["Full"]
        lines += ["", "## " + titles[name], "", f"Full 审核含 S 具体支持 {f['supported']} 题、"
                  f"P 部分线索 {f['partial']} 题、N 未定位 {f['not_located']} 题、X 未决 {f['audit_uncertain']} 题。",
                  "", "| 题集 | 方法 | 计划 | 完成 | 待完成 | C | W | A | U | 已确认恢复率 | 未决界限 |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for key, title in SECTIONS.items():
            for a, row in c[key]["methods"].items():
                limits = rc.bounds(row) if row["complete"] else "待完成"
                lines.append(f"| {title} | {a} | {row['planned_n']} | {row['completed_n']} | {row['pending_n']} | "
                             f"{row['C']} | {row['W']} | {row['A']} | {row['U']} | "
                             f"{rc.pct(row['confirmed_recovery_rate'])} | {limits} |")
        lines += ["", "| 题集 | 比较方向 | 已配对/计划 | A/W→C | C→A/W | A/C→W | 确认 C 净增 |",
                  "|---|---|---:|---:|---:|---:|---:|"]
        for key, title in SECTIONS.items():
            for pair, row in c[key]["comparisons"].items():
                if not pair.endswith("__" + (V1 if name == "history" else V2)):
                    continue
                if row["paired_completed_n"] == 0:
                    lines.append(f"| {title} | {pair.replace('__', ' → ')} | 0/{row['planned_n']} | — | — | — | — |")
                    continue
                lines.append(f"| {title} | {pair.replace('__', ' → ')} | {row['paired_completed_n']}/{row['planned_n']} | "
                             f"{row['confirmed_new_correct_from_A_or_W']} | {row['confirmed_lost_correct_to_A_or_W']} | "
                             f"{row['confirmed_new_wrong_from_A_or_C']} | {row['confirmed_C_count_change']:+d} |")
        if name == "history":
            continue
        lines += ["", "### DirectFull 原弃答题的候选覆盖与采用", "",
                  "覆盖按题去重。全部 prep 行使用所有已封存 prep，其余行仅计 final 已封存的题目。"
                  "仅合并后仍无候选的题目计为漏找。未报采用栏统计有确认正确候选、但修改未明确采用该候选的题目。",
                  "", "| 题集 | 方法 | 阶段 | 原弃答题 | 候选个数 | 覆盖题 | 本行无候选 | 有正确候选 | 采用正确候选 | 未报采用 |",
                  "|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for a, sections in report["candidate_diagnostics"][name].items():
            for key in (ALL, SP):
                section = sections[key]
                paired = section["paired_final"]["DirectFull_abstentions"]
                for stage, r in (("全部 prep", section["all_sealed_preparations"]["DirectFull_abstentions"]),
                                 ("配对 prep", paired["prep"]), ("final 新增", paired["final"]), ("合并", paired["merged"])):
                    lines.append(f"| {SECTIONS[key]} | {a} | {stage} | {r['observed_fields']} | {r['candidate_count']} | "
                                 f"{r['fields_with_candidate']} | {r['fields_without_candidate']} | "
                                 f"{r['fields_with_confirmed_correct_candidate']} | "
                                 f"{r.get('fields_with_correct_candidate_in_applied_patch', '—')} | "
                                 f"{r.get('fields_with_correct_candidate_but_no_reported_application', '—')} |")
    lines += ["", "完整 S/P/N/X 分层、所有配对转移、逐人机制比较及候选诊断见 report.json。", ""]
    return "\n".join(lines)


def write_csv(path, scores):
    columns = ["method", "question_id", "target_id", "field", "group", "label", "basis", "value_json", "confidence"]
    with path.open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for arm, rows in scores.items():
            for qid, row in sorted(rows.items()):
                writer.writerow({"method": arm, "question_id": qid, **{k: row[k] for k in columns[2:7]},
                                 "value_json": json.dumps(row["value"], ensure_ascii=False), "confidence": row["confidence"]})


def snapshot(run, old, v1, truth, overlap):
    report, scores, blind, trace, provenance = analyze(run, old, v1, truth, overlap)
    fingerprint = previous.json_key(provenance)
    root = run / "evaluation"
    root.mkdir(parents=True, exist_ok=True)
    cycles = sorted(root.glob("cycle*/provenance.json"))
    for p in cycles:
        existing = READ(p)
        if existing["fingerprint"] == fingerprint:
            for name, sha in existing["outputs"].items():
                require(SHA(p.parent / name) == sha, f"Changed evaluation artifact {name}")
            return p.parent, report
    folder = root / ("cycle%04d" % (1 + max((int(p.parent.name[5:]) for p in cycles), default=0)))
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        out = Path(tmp)
        for name, obj in (("report.json", report), ("scores_private.json", scores),
                          ("semantic_blind_items.json", blind), ("candidate_trace.json", trace)):
            previous.once(out / name, obj)
        (out / "REPORT_zh.md").write_text(markdown(report), encoding="utf-8")
        write_csv(out / "answers_scored.csv", scores)
        previous.once(out / "provenance.json", {**provenance, "fingerprint": fingerprint,
                      "created_at_utc": datetime.now(timezone.utc).isoformat(),
                      "outputs": {f.name: SHA(f) for f in out.iterdir()}})
        out.rename(folder)
    latest = root / ".LATEST.tmp"
    rc.write_json(latest, {"cycle": folder.name, "fingerprint": fingerprint})
    latest.replace(root / "LATEST.json")
    return folder, report


def selfcheck():
    """Isolated format fixtures only. No private inputs, predictions or real dispatches."""
    qid = "fixture__employer"
    question = {"question_id": qid, "target_id": "fixture", "field": "employer", "group": "work",
                "definition": "test"}
    questions = [question]
    views = {"Full": {qid: {**question, "status": "partial"}}}
    refs = ev.reference_rows({qid: {"value": "x"}}, questions)
    fields = {"employer": {}}
    answer = {"value": "y", "confidence": 0.5}
    pending = {}
    for _ in range(2):
        result = score_final(questions, {qid: answer}, refs, fields, {}, pending)
    assert len(pending) == 1 and result[qid]["label"] == "U"
    key = next(iter(pending))
    semantic = {key: {"label": "U", "reason": "fixture"}}
    pending = {}
    result = score_final(questions, {qid: answer}, refs, fields, semantic, pending)
    assert result[qid]["label"] == "U" and not pending
    prior = {qid: {"label": "A", "value": None}}
    scores = {"DirectFull": prior, V2: {}}
    p = panel({qid}, scores, ("DirectFull", V2))
    assert p["methods"][V2]["A"] == 0 and p["methods"][V2]["pending_n"] == 1
    assert p["methods"][V2]["confirmed_recovery_rate"] is None
    assert compare({qid}, result, result)["uncertainty_cancels_for_identical_U_answers"]
    change = compare({qid}, {qid: {"label": "C"}}, {qid: {"label": "W"}})
    assert change["confirmed_lost_correct_to_A_or_W"] == change["confirmed_new_wrong_from_A_or_C"] == 1
    with tempfile.TemporaryDirectory() as temp:
        run = Path(temp)
        path = run / "sealed/fixture" / V2
        inputs = {"prep": {}, "final": {}}

        def seal(stage, data, dependencies=None):
            folder = path / stage
            dispatch = {**PROFILE, "agent_id": stage, "fresh_context": True, "input_sha256": "fixture"}
            files = {**data, "raw.json": {}, "dispatch_receipt.json": dispatch}
            for name, obj in files.items():
                previous.once(folder / name, obj)
            receipt = {**PROFILE, "target_id": "fixture", "arm": V2, "stage": stage, "context": "fresh",
                       "agent_id": stage, "input_sha256": "fixture", "dependencies": dependencies or {},
                       "outputs": {name: SHA(folder / name) for name in files}}
            previous.once(folder / "receipt.json", receipt)

        def get():
            return load_pair(run, "fixture", V2, questions, inputs, {})

        def diagnose(packet):
            trace = candidate_trace(V2, packet, questions, prior, scores[V2], views, refs, semantic)
            return diagnostics(trace, {qid}, scores, V2)

        def must_fail():
            try:
                get()
            except ValueError:
                return
            raise AssertionError("Expected invalid seal to fail")

        assert get() is None
        first = {"id": "K1", "field": "employer", **answer}
        second = {**first, "id": "K2", "value": "x"}
        graph = {"candidates": [first]}
        seal("prep", {"graph.json": graph})
        prep = diagnose(get())
        assert prep["all_sealed_preparations"]["DirectFull_abstentions"]["candidate_labels"]["U"] == 1
        assert prep["pending_final_fields"] == 1 and not prep["paired_final"]["all"]["merged"]["observed_fields"]
        seal("final", {"graph.json": {"candidates": [first, second]}, "prep_graph.json": graph,
                       "additions.json": {"candidates": [second]},
                       "origins.json": {"candidates": {"K1": "prep", "K2": "final"}},
                       "answers.json": {"answers": {qid: {"value": "x", "confidence": 0.5}}},
                       "decisions.json": {"used_candidate_ids": ["K2"], "rejected_candidates": [{"candidate_id": "K1"}]},
                       "changes.json": [{"question_id": qid, "status": "applied", "used_candidate_ids": ["K2"]}]},
             {"preparation_receipt_sha256": SHA(path / "prep/receipt.json"),
              "preparation_graph_sha256": SHA(path / "prep/graph.json")})
        packet = get()
        scores[V2] = score_final(questions, packet["answers"], refs, fields, semantic, pending)
        diagnostic = diagnose(packet)["paired_final"]["DirectFull_abstentions"]
        assert diagnostic["final_first_coverage"] == 0 and diagnostic["final_first_confirmed_correct"] == 1
        assert diagnostic["merged"]["fields_with_candidate"] == diagnostic["final"]["fields_with_correct_candidate_in_applied_patch"] == 1
        packet["changes"][0]["status"] = "held_original"
        assert diagnose(packet)["paired_final"]["all"]["merged"]["fields_with_correct_candidate_but_no_reported_application"] == 1
        receipt = path / "final/receipt.json"
        valid = READ(receipt)
        rc.write_json(receipt, {**valid, "model": "not-the-frozen-model"})
        must_fail()
        rc.write_json(receipt, {**valid, "dependencies": {}})
        must_fail()
        rc.write_json(receipt, valid)
        (path / "final/answers.json").write_text("{}")
        must_fail()
    return {"passed": True, "fixture_only": True, "research_outputs_read": 0,
            "checks": ["semantic_deduplication", "retained_U", "pending_not_A", "identical_U_cancellation",
                       "C_to_W_in_both_counts", "prep_only", "stage_coverage", "reported_applied_vs_held",
                       "wrong_model", "dependency_change", "tampered_answer"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare_review", "final_report", "mark_review", "finish_review", "selfcheck"))
    parser.add_argument("--run", type=Path, default=RUNS / "sol500_relation30_v2_20261212")
    parser.add_argument("--source-run", type=Path, default=RUNS / "sol500_eval_20261211")
    parser.add_argument("--v1-run", "--previous-run", type=Path, default=RUNS / "sol500_relation30_20261211")
    parser.add_argument("--truth", type=Path, default=RUNS / "sol500_evaluation_only/truth.json")
    parser.add_argument("--overlap", type=Path, default=REPO.parent / "new_work/overlap/overlap_dev20_validation80.json")
    parser.add_argument("--batch")
    parser.add_argument("--agent")
    parser.add_argument("--batch-size", type=int, default=80)
    parser.add_argument("--batch-count", type=int, default=1)
    args = parser.parse_args()
    if args.action == "selfcheck":
        print(json.dumps(selfcheck()))
        return
    run = args.run.resolve()
    root = run / "evaluation"
    if READ(run / "registry/scope.json")["protocol"] != "sol500-relation-discovery30-20261212-v2":
        parser.error("Use the initialized Relation30v2 output directory")
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".evaluation.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.action in ("mark_review", "finish_review"):
            if not args.batch or not re.fullmatch(r"batch[0-9]{4}", args.batch):
                parser.error("Provide --batch batchNNNN")
            review_registry(root / "semantic_review")
            if args.action == "mark_review":
                result = mark_v2_review(root, args.batch, args.agent)
            else:
                result = sr.finish(root, args.batch)
        else:
            folder, report = snapshot(run, args.source_run.resolve(), args.v1_run.resolve(),
                                      args.truth.resolve(), args.overlap.resolve())
            result = {"cycle": str(folder), "jobs": {a: {stage: {k: j[stage][k] for k in
                      ("planned_count", "completed_count", "pending_count")} for stage in ("prep", "final")}
                      for a, j in report["jobs"].items()},
                      "new_unique_semantic_candidates": report["new_unique_semantic_candidates_needing_one_pass"]}
            if args.action == "prepare_review":
                if not 1 <= args.batch_count <= 3:
                    parser.error("Prepare one to three independent batches per command")
                result["reviews"] = [sr.prepare(root, folder, args.batch_size) for _ in range(args.batch_count)]
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
