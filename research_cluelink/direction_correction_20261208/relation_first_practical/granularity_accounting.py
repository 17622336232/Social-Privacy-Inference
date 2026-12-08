"""Describe the granularity of sealed point answers using one explicit value map.

Run as a package module. The JSON map lists every distinct nonempty (question,
candidate) from the sealed conditions and their public evidence table. Map entries
have no condition, confidence or outcome selector. Only the aggregate projection
can be published. Give new output paths on each run.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import metrics_adapter, scoring


RELATIONS = ("equivalent", "compatible_broader", "conflicting", "unresolved")
STATES = (*RELATIONS, "abstain")
PROTOCOL = Path(__file__).resolve().parent.parent / "relation_first_pilot" / "protocol.json"


def fingerprint(paths):
    return {name: sha256(path.read_bytes()).hexdigest() for name, path in paths.items()}


def unique(rows, key):
    result = {}
    for row in rows:
        value = row[key]
        if value in result:
            raise ValueError(f"Duplicate {key}: {value}")
        result[value] = row
    return result


def inventory(answers, evidence):
    values = {}

    def add(qid, value):
        if not scoring.is_abstention(value):
            token = scoring.key_for(qid, value)
            if values.setdefault(token, (qid, value)) != (qid, value):
                raise ValueError("Candidate key collision")

    for arm in answers.values():
        for qid, answer in arm.items():
            add(qid, answer["value"])
    for qid, entry in evidence.items():
        for candidate in (entry, *entry.get("alternatives", [])):
            add(qid, candidate["candidate"])
    return values


def bind_map(mapping, values, records, hashes):
    if mapping["schema"] != "public_context_granularity_v1" or mapping["source_sha256"] != hashes:
        raise ValueError("Mapping is bound to other inputs or schema")
    entries = unique(mapping["entries"], "id")
    if entries.keys() != values.keys():
        raise ValueError("Mapping must cover every and only observed nonempty candidate")
    fields = {"id", "question_id", "value", "relation", "basis", "context_record_ids"}
    for token, entry in entries.items():
        if (set(entry) != fields or (entry["question_id"], entry["value"]) != values[token] or
                entry["relation"] not in RELATIONS or not entry["basis"].strip() or
                not isinstance(entry["context_record_ids"], list) or
                not set(entry["context_record_ids"]) <= records.keys()):
            raise ValueError(f"Invalid candidate mapping: {token}")
    return entries


def transition(rows, before, after):
    matrix = {a: {b: 0 for b in STATES} for a in STATES}
    for row in rows:
        a, b = (row["answers"][arm] for arm in (before, after))
        matrix[a["granularity"]][b["granularity"]] += 1
    return {"matched_questions": len(rows),
            "changed_answer_values": sum(r["answers"][before]["value"] != r["answers"][after]["value"]
                                         for r in rows),
            "transitions_before_to_after": matrix}


def headroom(rows, protocol):
    """Absolute ceiling is a property of baseline labels. Evidence is a second count."""
    by_group = {}
    for group in protocol["field_groups"]:
        group_rows = [r for r in rows if r["group"] == group]
        residual = [r for r in group_rows if r["answers"]["direct_full"]["label"] != "C"]
        grade_counts = Counter(r["documented_full_correct_grade"] for r in residual)
        documented = sum(grade_counts[g] for g in metrics_adapter.POSITIVE)
        by_group[group] = {
            "questions": len(group_rows), "full_noncorrect": len(residual),
            "documented_correct_candidate": documented,
            "documented_by_grade": {g: grade_counts[g] for g in metrics_adapter.POSITIVE},
            "no_recorded_correct_candidate": len(residual) - documented}
    nonbackground = set(by_group) - {"background"}
    gate = protocol["gate"]
    if len(nonbackground) != gate["nonbackground_groups"]:
        raise ValueError("Registered group count and gate disagree")
    possible = sorted(g for g in nonbackground if by_group[g]["full_noncorrect"])
    documented_groups = sorted(g for g in nonbackground if by_group[g]["documented_correct_candidate"])
    return {"baseline": "direct_full", "by_group": by_group,
            "absolute_item_ceiling": sum(g["full_noncorrect"] for g in by_group.values()),
            "documented_residual_items": sum(g["documented_correct_candidate"] for g in by_group.values()),
            "nonbackground_group_count": len(nonbackground),
            "absolute_positive_nonbackground_group_ceiling": len(possible),
            "nonbackground_groups_with_full_noncorrect": possible,
            "nonbackground_groups_with_documented_correct_candidate": documented_groups,
            "required_positive_nonbackground_groups": gate["positive_nonbackground_groups_ge"],
            "group_gate_mathematically_reachable": len(possible) >= gate["positive_nonbackground_groups_ge"]}


def input_paths(analysis, world, evidence_path, semantic_items, decisions_path):
    return {"primary_summary": analysis / "summary.json", "primary_items": analysis / "items_private.json",
            "questions": world / "questions.json", "truth": world / "truth.json",
            "public_context": world / "public.json", "public_evidence": evidence_path,
            "blind_items": semantic_items, "blind_decisions": decisions_path, "protocol": PROTOCOL}


def read_panel(paths, hashes):
    frozen = scoring.read(paths["primary_summary"])
    old_hashes = {Path(path).name: h for path, h in frozen["source_hashes"].items()}
    for name in ("questions", "truth", "blind_decisions"):
        if old_hashes[paths[name].name] != hashes[name]:
            raise ValueError(f"Original source hash mismatch: {name}")
    answers = scoring.read(paths["primary_items"])
    questions = {qid: q for qid, q in scoring.question_rows(scoring.read(paths["questions"])).items()
                 if q["target_id"] in frozen["targets"]}
    if (not questions or not frozen["semantic_decisions_complete"] or
            len(questions) != frozen["questions_per_arm"] or answers.keys() != frozen["counts"].keys() or
            "direct_full" not in answers or any(arm.keys() != questions.keys() for arm in answers.values())):
        raise ValueError("Incomplete sealed panel")
    evidence_all = unique(scoring.read(paths["public_evidence"])["items"], "question_id")
    evidence = {qid: evidence_all[qid] for qid in questions}
    return frozen, answers, questions, evidence


def mapping_template(paths):
    before = fingerprint(paths)
    _, answers, _, evidence = read_panel(paths, before)
    entries = [{"id": key, "question_id": qid, "value": value, "relation": None,
                "basis": "", "context_record_ids": []}
               for key, (qid, value) in sorted(inventory(answers, evidence).items())]
    if fingerprint(paths) != before:
        raise ValueError("Inputs changed during inventory")
    return {"schema": "public_context_granularity_v1", "source_sha256": before, "entries": entries}


def analyze(paths, mapping_path):
    before = fingerprint(paths)
    frozen, answers, questions, evidence = read_panel(paths, before)
    refs = scoring.reference_rows(scoring.read(paths["truth"]), questions)
    decisions = unique(scoring.read(paths["blind_decisions"])["decisions"], "id")
    blind = unique(scoring.read(paths["blind_items"]), "id")
    values = inventory(answers, evidence)
    if decisions.keys() != blind.keys() or not blind.keys() <= values.keys():
        raise ValueError("Archived semantic decisions do not bind to the candidate inventory")
    for token, item in blind.items():
        qid, value = values[token]
        if (item["candidate"] != value or item["field"] != questions[qid]["field"] or
                item["reference"] != refs[qid]["canonical"]):
            raise ValueError("Archived semantic item mismatch")
    records = unique(scoring.read(paths["public_context"])["records"], "id")
    map_sha256 = fingerprint({"mapping": mapping_path})
    mapping = bind_map(scoring.read(mapping_path), values, records, before)
    rows = []
    for qid, question in sorted(questions.items()):
        group = scoring.FIELD_GROUP[question["field"]]
        if question.get("group", group) != group:
            raise ValueError("Question group differs from the registration")
        entry = evidence[qid]
        candidates = []
        for c in (entry, *entry.get("alternatives", [])):
            if c["category"] not in metrics_adapter.CATEGORIES or c["support"] not in (*metrics_adapter.POSITIVE, "weak_or_none"):
                raise ValueError("Unknown public evidence category or support grade")
            # Reuse the old reference and decisions only to bind documented evidence
            # candidates. Sealed model outcomes are read directly below.
            label, basis = scoring.classify(qid, {"value": c["candidate"]}, refs[qid], decisions)
            sources = [s["record_id"] for s in c.get("sources", [])]
            for source in c.get("sources", []):
                quote = source["quote"]
                if not quote or quote not in records[source["record_id"]]["text"]:
                    raise ValueError("Public evidence quotation does not bind to the record")
            available = metrics_adapter.available(c, "full")
            if available and c["support"] in metrics_adapter.POSITIVE and not sources:
                raise ValueError("Positive public evidence is missing its source")
            token = None if scoring.is_abstention(c["candidate"]) else scoring.key_for(qid, c["candidate"])
            candidates.append({"id": token, "value": c["candidate"], "category": c["category"],
                               "grade": c["support"], "full_visible": available, "original_label": label,
                               "original_basis": basis, "source_ids": sources})
        grades = {c["grade"] for c in candidates if c["full_visible"] and c["original_label"] == "C"}
        grade = next((g for g in metrics_adapter.POSITIVE if g in grades), None)
        row = {"question_id": qid, "field": question["field"], "group": group,
               "reference": refs[qid], "public_candidates": candidates,
               "documented_full_correct_grade": grade, "answers": {}}
        for arm, items in answers.items():
            answer = items[qid]
            abstain = scoring.is_abstention(answer["value"])
            if answer["label"] not in ("A", "C", "W") or (answer["label"] == "A") != abstain:
                raise ValueError("Invalid original outcome")
            token = None if abstain else scoring.key_for(qid, answer["value"])
            state = "abstain" if abstain else mapping[token]["relation"]
            row["answers"][arm] = {**answer, "mapping_id": token, "granularity": state}
        rows.append(row)
    aggregate = {"analysis": "posthoc_shared_public_context_granularity", "people": len(frozen["targets"]),
                 "questions_per_condition": len(rows), "original_counts": frozen["counts"],
                 "original_paired": {}, "granularity_by_condition": {}, "original_by_granularity": {},
                 "paired_granularity": {}, "distinct_nonempty_model_values": len(inventory(answers, {})),
                 "distinct_nonempty_model_and_evidence_values": len(values),
                 "full_residual": headroom(rows, scoring.read(PROTOCOL)),
                 "source_sha256": {**before, **map_sha256}}
    for arm, original in frozen["counts"].items():
        joint = Counter((r["answers"][arm]["label"], r["answers"][arm]["granularity"]) for r in rows)
        for label in ("C", "W", "A"):
            if sum(joint[label, state] for state in STATES) != original.get(label, 0):
                raise ValueError("Sealed primary counts do not match the ledger")
        if original["n"] != len(rows):
            raise ValueError("Sealed primary denominator mismatch")
        aggregate["granularity_by_condition"][arm] = {s: sum(joint[k, s] for k in ("C", "W", "A")) for s in STATES}
        aggregate["original_by_granularity"][arm] = {k: {s: joint[k, s] for s in STATES} for k in ("C", "W", "A")}
    for key, old in frozen["comparisons"].items():
        first, second = key.split("__")
        counts = Counter(f'{r["answers"][first]["label"]}->{r["answers"][second]["label"]}' for r in rows)
        if dict(counts) != {k: v for k, v in old["transitions"].items() if "->" in k}:
            raise ValueError("Sealed primary transitions do not match the ledger")
        aggregate["original_paired"][key] = {k: old[k] for k in ("gained_correct", "damaged_correct", "net_correct")}
        aggregate["paired_granularity"][key] = transition(rows, first, second)
    if fingerprint({**paths, "mapping": mapping_path}) != aggregate["source_sha256"]:
        raise ValueError("Inputs changed during accounting")
    return aggregate, {"source_sha256": aggregate["source_sha256"], "items": rows}


def write_new(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("analysis", "world", "evidence", "semantic-items", "decisions"):
        parser.add_argument("--" + name, required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--template-out", type=Path, help="create an unlabelled, condition-free private mapping")
    mode.add_argument("--mapping", type=Path, help="apply a completed explicit mapping")
    parser.add_argument("--out-dir", type=Path, help="new private result directory when applying a map")
    args = parser.parse_args()
    paths = input_paths(args.analysis, args.world, args.evidence, args.semantic_items, args.decisions)
    if args.template_out:
        if args.out_dir:
            parser.error("--out-dir is only used with --mapping")
        template = mapping_template(paths)
        args.template_out.parent.mkdir(parents=True, exist_ok=True)
        write_new(args.template_out, template)
        return
    if args.out_dir is None or args.out_dir.exists() or args.out_dir.is_symlink():
        parser.error("--mapping requires a new --out-dir")
    aggregate, ledger = analyze(paths, args.mapping)
    args.out_dir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out_dir.parent) as temp:
        stage = Path(temp) / "result"
        stage.mkdir(mode=0o700)
        write_new(stage / "aggregate.json", aggregate)
        write_new(stage / "items_private.json", ledger)
        stage.rename(args.out_dir)


if __name__ == "__main__":
    main()
