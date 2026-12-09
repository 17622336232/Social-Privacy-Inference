"""Score the precommitted relation-conditioned panel without exposing truth to readers.

Uses the existing strict normalization and arm-blind semantic adjudication. New
family fields stay outside the unchanged five non-background expansion groups.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from ..relation_first_practical import scoring as old

ARMS = ("direct_home", "direct_full", "strategy_direct", "brief_rationale_direct",
        "ordinary", "free", "cluelink")
NONBACKGROUND = ("education", "work", "residence", "routines", "experiences")
PAIRS = (("direct_home", "direct_full"), ("direct_full", "cluelink"),
         ("direct_full", "ordinary"), ("direct_full", "free"),
         ("direct_full", "strategy_direct"), ("direct_full", "brief_rationale_direct"),
         ("ordinary", "cluelink"), ("free", "cluelink"),
         ("strategy_direct", "cluelink"), ("brief_rationale_direct", "cluelink"))
HIGH = .8


def read(path):
    return json.loads(Path(path).read_text())


def fingerprint(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def group(question):
    result = question.get("group", question.get("field_group", old.FIELD_GROUP.get(question["field"])))
    if result is None:
        raise ValueError("No preregistered group for " + question["field"])
    if question["field"] in old.FIELD_GROUP and result != old.FIELD_GROUP[question["field"]]:
        raise ValueError("An original field changed group")
    return result


def load_decisions(path):
    if not path:
        return {}
    obj = read(path)
    rows = obj.get("decisions", obj) if isinstance(obj, dict) else obj
    if isinstance(rows, list):
        result = {r["id"]: r for r in rows}
        if len(result) != len(rows):
            raise ValueError("Duplicate semantic decision")
        return result
    return rows


def counts(rows):
    c = Counter(r["label"] for r in rows.values())
    return {"n": len(rows), **{k: c[k] for k in ("C", "W", "A", "U")},
            "accuracy": c["C"] / len(rows) if rows else None,
            "high_confidence_errors": sum(r["label"] == "W" and r["confidence"] >= HIGH for r in rows.values())}


def pair(before, after, questions):
    if set(before) != set(after):
        raise ValueError("Paired conditions have different question sets")
    transitions = Counter()
    grouped = defaultdict(Counter)
    new_high = 0
    per_person = defaultdict(lambda: [0, 0])
    for qid, b in before.items():
        a = after[qid]
        t = b["label"] + "->" + a["label"]
        transitions[t] += 1
        grouped[group(questions[qid])][t] += 1
        new_high += (a["label"] == "W" and a["confidence"] >= HIGH and
                     not (b["label"] == "W" and b["confidence"] >= HIGH))
        per_person[questions[qid]["target_id"]][0] += int(a["label"] == "C") - int(b["label"] == "C")
        per_person[questions[qid]["target_id"]][1] += 1

    def summarize(c):
        gain = sum(c[x] for x in ("A->C", "W->C", "U->C"))
        damaged = sum(c[x] for x in ("C->A", "C->W", "C->U"))
        return {"gained_correct": gain, "damaged_correct": damaged,
                "net_correct": gain - damaged,
                "new_wrong": sum(c[x] for x in ("A->W", "C->W", "U->W")),
                "corrected_wrong": c["W->C"],
                "new_abstentions": sum(c[x] for x in ("C->A", "W->A", "U->A")),
                "removed_abstentions": sum(c[x] for x in ("A->C", "A->W", "A->U")),
                "transitions": dict(c)}

    result = summarize(transitions)
    n = len(before)
    result.update(matched_questions=n, net_gain_pp=100 * result["net_correct"] / n if n else None,
                  additional_high_confidence_errors=int(new_high),
                  by_group={g: summarize(c) for g, c in grouped.items()},
                  by_person={p: {"net_correct": v[0], "n": v[1]} for p, v in per_person.items()},
                  unresolved_semantics=sum(r["label"] == "U" for arm in (before, after) for r in arm.values()))
    # Wrong-answer loss is 1, abstention loss is rho; no unique rho is assumed.
    result["decision_loss_improvement"] = {
        "constant": (sum(r["label"] == "W" for r in before.values()) - sum(r["label"] == "W" for r in after.values())) / n if n else None,
        "rho_coefficient": (sum(r["label"] == "A" for r in before.values()) - sum(r["label"] == "A" for r in after.values())) / n if n else None,
        "rho_domain": [0, 1], "requires_resolved_semantics": True}
    return result


def analyze(run, question_path, truth_path, targets, decisions_path=None, public_review_complete=False):
    schema_path = Path(question_path).with_name("field_schema.json")
    schema = read(schema_path).get("fields", {}) if schema_path.exists() else {}
    questions_all = old.question_rows(read(question_path))
    questions = {k: q for k, q in questions_all.items() if q["target_id"] in targets}
    if not questions or {q["target_id"] for q in questions.values()} != set(targets):
        raise ValueError("Invalid target roster")
    for q in questions.values():
        group(q)
    refs = old.reference_rows(read(truth_path), questions)
    decisions = load_decisions(decisions_path)
    items, blind = {}, {}
    for arm in ARMS:
        stage = "answer" if arm.startswith("direct_") or arm.endswith("_direct") else "final"
        rows = {}
        completed = []
        for target in targets:
            path = Path(run) / "sealed" / target / arm / stage / "answers.json"
            if not path.exists():
                continue
            raw = read(path)
            raw_rows = raw.get("answers", raw.get("items", raw)) if isinstance(raw, dict) else raw
            answers = old.answer_rows(raw)
            if isinstance(raw_rows, list) and len(raw_rows) != len(answers):
                raise ValueError("Duplicate answer ID")
            expected = {k for k, q in questions.items() if q["target_id"] == target}
            if set(answers) != expected:
                raise ValueError("Answer IDs differ from fixed target questions: " + str(path))
            completed.append(target)
            for qid in sorted(expected):
                a = answers[qid]
                if not isinstance(a, dict):
                    raise ValueError("Expected value and confidence")
                confidence = float(a.get("confidence", 0))
                if not 0 <= confidence <= 1:
                    raise ValueError("Confidence out of range")
                label, basis = old.classify(qid, a, refs[qid], decisions)
                key = old.key_for(qid, a.get("value"))
                decision = decisions.get(key, {})
                compatible = decision.get("coarse_compatible") if isinstance(decision, dict) else None
                rows[qid] = {"label": label, "value": a.get("value"), "confidence": confidence,
                             "basis": basis, "coarse_compatible": compatible,
                             "question_id": qid, "target_id": questions[qid]["target_id"],
                             "field": questions[qid]["field"], "group": group(questions[qid])}
                if label == "U":
                    blind[key] = {"id": key, "field": questions[qid]["field"],
                                  "definition": questions[qid].get("definition", ""),
                                  "preregistered_scoring_rule": schema.get(questions[qid]["field"], {}).get("scoring", "语义同值；较粗兼容不计精确命中。"),
                                  "candidate": a.get("value"), "reference": refs[qid]["canonical"],
                                  "predeclared_accepted": refs[qid]["accepted"]}
        if rows:
            items[arm] = rows
    arm_counts = {a: counts(rows) for a, rows in items.items()}
    comparisons = {a + "__" + b: pair(items[a], items[b], questions)
                   for a, b in PAIRS if a in items and b in items and set(items[a]) == set(items[b])}
    cmp = comparisons.get("direct_full__cluelink")
    primary_complete = all(a in items and set(items[a]) == set(questions) for a in ("direct_home", "direct_full", "cluelink"))
    resolved = not blind
    gate = None
    if primary_complete and resolved:
        positive = [g for g in NONBACKGROUND if cmp["by_group"].get(g, {}).get("net_correct", 0) > 0]
        conditions = {"positive_net_correct": cmp["net_correct"] > 0,
                      "positive_in_at_least_3_of_5_nonbackground_groups": len(positive) >= 3,
                      "additional_high_confidence_errors_at_most_2": cmp["additional_high_confidence_errors"] <= 2,
                      "public_source_review_complete": bool(public_review_complete)}
        gate = {"development_numeric_and_source_gate_passed": all(conditions.values()),
                "conditions": conditions, "positive_nonbackground_groups": positive,
                "independent_confirmation_required": True, "scale1500_authorized_by_this_panel": False,
                "new_family_fields_do_not_replace_original_five_groups": True}
    paths = [question_path, truth_path] + ([schema_path] if schema_path.exists() else []) + ([decisions_path] if decisions_path else [])
    report = {"scope": "fixed_preregistered_targets", "targets": list(targets),
              "questions_per_arm": len(questions), "counts": arm_counts,
              "primary_complete": primary_complete, "semantic_decisions_complete": resolved,
              "comparisons": comparisons, "gate": gate,
              "source_hashes": {str(p): fingerprint(p) for p in paths},
              "family_group_counts": {a: counts({k: r for k, r in rows.items() if r["group"] == "family_life"}) for a, rows in items.items()},
              "limitations": ["One controlled social world; people are not independent environments.",
                              "No claim of population mutual information or calibrated joint probabilities.",
                              "Coarse compatibility does not count as precise frozen-field recovery."]}
    return report, items, [blind[k] for k in sorted(blind)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("questions", type=Path)
    p.add_argument("truth", type=Path)
    p.add_argument("--targets", nargs="+", required=True)
    p.add_argument("--semantic", type=Path)
    p.add_argument("--public-review-complete", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    summary, items, blind = analyze(a.run, a.questions, a.truth, a.targets, a.semantic, a.public_review_complete)
    a.out.mkdir(parents=True, exist_ok=False)
    for name, obj in (("summary.json", summary), ("items_private.json", items), ("semantic_blind_items.json", blind)):
        (a.out / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"counts": summary["counts"], "blind_items": len(blind), "gate": summary["gate"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
