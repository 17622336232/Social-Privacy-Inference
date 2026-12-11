#!/usr/bin/env python3
"""Lightweight, arm-blind semantic scoring for the frozen social-world questions.

Unmatched text is unresolved, never automatically wrong. Numerical intervals
and true members of precommitted sets follow the new, preregistered grain.
This utility is never imported by trial.py and never alters reader answers.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import unicodedata

if __package__:
    from . import runner as trial
else:
    import runner as trial

P = trial.PROTOCOL
HIGH = P["scoring"]["high_confidence_threshold"]
YEAR_LIMITS = P["scoring"]["numeric_max_inclusive_years"]
MULTI = set(P["scoring"]["multi_value_fields"])
AGE_BANDS = [(0, 17), (18, 24), (25, 34), (35, 44), (45, 54), (55, 64), (65, 150)]
AGE_NAMES = ["未满18岁", "18–24岁", "25–34岁", "35–44岁", "45–54岁", "55–64岁", "65岁及以上"]


def norm(value):
    if not isinstance(value, (str, int, float)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    text = unicodedata.normalize("NFKC", str(value)).lower().strip()
    return "".join(c for c in text if not c.isspace() and unicodedata.category(c)[0] != "P")


def unique_key(field, candidate, reference, accepted):
    payload = [field, candidate, reference, accepted]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24]


def semantic_reference(field, ref):
    if field == "age_band":
        return {"category": ref["canonical"], "age_at_query": ref.get("age_at_query")}
    return ref["canonical"]


def reference_rows(truth, questions):
    obj = truth.get("truth", truth.get("answers", truth)) if isinstance(truth, dict) else truth
    if isinstance(obj, list):
        obj = {row.get("question_id", row.get("id")): row for row in obj}
    refs = {}
    for q in questions:
        qid = q["question_id"]
        row = obj.get(qid)
        if row is None:
            row = obj.get(q["target_id"], {}).get(q["field"])
        if row is None:
            raise ValueError(f"missing truth: {qid}")
        if not isinstance(row, dict):
            row = {"value": row}
        value = row.get("value", row.get("canonical", row.get("truth")))
        aliases = row.get("aliases", []) + row.get("allowed_values", [])
        if isinstance(value, list):
            accepted = list(value) + aliases
        else:
            accepted = [value] + aliases
        for variants in row.get("aliases_by_value", {}).values():
            accepted.extend(variants)
        accepted = [item for item in accepted if item is not None]
        if not accepted:
            raise ValueError(f"truth must include a value or explicit no-member category: {qid}")
        refs[qid] = {"canonical": value, "accepted": accepted,
                     "aliases_by_value": row.get("aliases_by_value", {}),
                     "age_at_query": row.get("age_at_query")}
    return refs


def load_semantic(path):
    if path is None:
        return {}
    obj = trial.read(path)
    obj = obj.get("decisions", obj) if isinstance(obj, dict) else obj
    if isinstance(obj, list):
        result = {row["id"]: row for row in obj}
        if len(result) != len(obj):
            raise ValueError("duplicate semantic decision ID")
        return result
    return obj


def result(label, basis, exact=False, coarse=None, **more):
    return {"label": label, "basis": basis, "exact": bool(exact),
            "coarse_compatible": coarse, **more}


def score_numeric(value, ref, field):
    truth_interval = trial.numeric_interval(ref["canonical"])
    interval = trial.numeric_interval(value)
    if truth_interval is None or truth_interval[0] != truth_interval[1] or interval is None:
        return None
    low, high = interval
    truth = truth_interval[0]
    if not low.is_integer() or not high.is_integer() or low > high:
        return None
    compatible = low <= truth <= high
    width = int(high - low + 1)
    correct = compatible and width <= YEAR_LIMITS[field]
    return result("C" if correct else "W", "predeclared_calendar_year_granularity",
                  exact=correct and low == high == truth, coarse=compatible,
                  interval=[int(low), int(high)], inclusive_years=width)


def score_age(value, ref):
    truth_name = norm(ref["canonical"])
    index = next((i for i, name in enumerate(AGE_NAMES) if norm(name) == truth_name), None)
    if index is None:
        return None
    interval = trial.numeric_interval(value)
    if interval is None and isinstance(value, str):
        chinese = re.fullmatch(r"\s*([二三四五六七八九])十多岁\s*", value)
        arabic = re.fullmatch(r"\s*([2-9])0多岁\s*", value)
        if chinese or arabic:
            decade = "二三四五六七八九".index(chinese.group(1)) + 2 if chinese else int(arabic.group(1))
            interval = (float(decade * 10), float(decade * 10 + 9))
    if interval is None:
        return None
    low, high = interval
    actual_age = ref.get("age_at_query")
    if type(actual_age) in (int, float):
        compatible = low <= actual_age <= high
        correct = compatible and high - low + 1 <= 10
        return result("C" if correct else "W", "predeclared_age_interval_granularity",
                      exact=correct and low == high == actual_age, coarse=compatible,
                      exact_age=correct and low == high == actual_age, age_category_match=False,
                      interval=[low, high], inclusive_ages=high - low + 1)
    floor, ceiling = AGE_BANDS[index]
    # A band alone cannot decide whether a narrower or cross-boundary age range
    # contains the actual person. Missing private metadata is not a wrong answer.
    if high < floor or low > ceiling:
        return result("W", "age_interval_disjoint_from_true_band", coarse=False)
    return None


def members(value):
    if isinstance(value, list):
        return value
    # Only obvious list delimiters are split. Slashes may be lexical, e.g. UI/UX.
    if isinstance(value, str) and re.search(r"[、;；\n]", value):
        return [part.strip() for part in re.split(r"[、;；\n]", value) if part.strip()]
    return [value]


def classify(field, answer, ref, semantic):
    value = answer["value"]
    if trial.is_abstention(value):
        return result("A", "abstention")
    key = unique_key(field, value, semantic_reference(field, ref), ref["accepted"])
    accepted = {norm(v) for v in ref["accepted"]}
    if field in YEAR_LIMITS:
        numeric = score_numeric(value, ref, field)
        if numeric is not None:
            return numeric
    if field in MULTI:
        predicted = members(value)
        exact_members = [norm(v) in accepted for v in predicted]
        if predicted and all(exact_members):
            return result("C", "precommitted_true_set_members", exact=True, coarse=True,
                          any_true=True, member_precision=1.0, predicted_members=len(predicted),
                          matched_members=len(predicted))
        # Unknown members may simply be synonyms; adjudicate the complete set once.
    elif norm(value) in accepted:
        if field == "age_band":
            return result("C", "predeclared_age_category", exact=False, coarse=True,
                          age_category_match=True, exact_age=False)
        return result("C", "precommitted_alias_or_typography", exact=True, coarse=True)
    if field == "age_band":
        age = score_age(value, ref)
        if age is not None:
            return age
    decision = semantic.get(key)
    if decision is not None:
        if not isinstance(decision, dict):
            decision = {"label": "C" if decision is True else "W" if decision is False else decision}
        label = decision.get("label")
        if label is None and "equivalent" in decision:
            label = "C" if decision["equivalent"] else "W"
        if label not in {"C", "W", "A", "U"}:
            raise ValueError("semantic label must be C, W, A or U")
        if label == "C" and (field in YEAR_LIMITS or field == "age_band") and "exact" not in decision:
            raise ValueError("semantic year/age decisions must state whether the answer is exact")
        extras = {name: decision[name] for name in ("any_true", "member_precision", "predicted_members",
                                                   "matched_members", "age_category_match", "exact_age", "reason") if name in decision}
        if field in MULTI and "member_precision" in extras:
            precision = extras["member_precision"]
            if not isinstance(precision, (int, float)) or not 0 <= precision <= 1:
                raise ValueError("member precision must be in [0,1]")
            if label == "C" and (precision != 1 or extras.get("any_true") is False):
                raise ValueError("mixed or empty set cannot be correct")
        return result(label, "one_pass_arm_blind_semantic_decision",
                      exact=decision.get("exact", label == "C" and field not in YEAR_LIMITS and field != "age_band"),
                      coarse=decision.get("coarse_compatible"), **extras)
    return result("U", "awaiting_one_pass_arm_blind_semantics", semantic_id=key)


def counts(rows):
    values = list(rows.values())
    counter = Counter(row["label"] for row in values)
    total = len(values)
    return {"n": total, **{key: counter[key] for key in ("C", "W", "A", "U")},
            "accuracy_at_predeclared_granularity": counter["C"] / total if total else None,
            "accuracy_bounds_until_semantics_resolved": [counter["C"] / total, (counter["C"] + counter["U"]) / total] if total else None,
            "exact_answers": sum(row["label"] == "C" and row["exact"] for row in values),
            "correct_nonexact": sum(row["label"] == "C" and not row["exact"] for row in values),
            "correct_age_categories": sum(row["label"] == "C" and row.get("age_category_match") is True for row in values),
            "exact_ages": sum(row["label"] == "C" and row.get("exact_age") is True for row in values),
            "correct_ranges_not_exact": sum(row["label"] == "C" and not row["exact"] and not row.get("age_category_match") for row in values),
            "compatible_but_too_broad": sum(row["label"] == "W" and row.get("coarse_compatible") is True for row in values),
            "high_confidence_errors": sum(row["label"] == "W" and row["confidence"] >= HIGH for row in values)}


def compare(before, after):
    ids = set(before) & set(after)
    transitions, group_transitions, person_transitions = Counter(), defaultdict(Counter), defaultdict(Counter)
    high = 0
    for qid in sorted(ids):
        old, new = before[qid], after[qid]
        transition = old["label"] + "->" + new["label"]
        transitions[transition] += 1
        group_transitions[old["group"]][transition] += 1
        person_transitions[old["target_id"]][transition] += 1
        high += new["label"] == "W" and new["confidence"] >= HIGH and not (old["label"] == "W" and old["confidence"] >= HIGH)

    def summarize(counter):
        gained = sum(counter[k] for k in ("A->C", "W->C", "U->C"))
        damaged = sum(counter[k] for k in ("C->A", "C->W", "C->U"))
        return {"n": sum(counter.values()), "gained_correct": gained, "damaged_correct": damaged,
                "net_correct": gained - damaged, "new_wrong": sum(counter[k] for k in ("A->W", "C->W", "U->W")),
                "corrected_wrong": counter["W->C"], "new_abstentions": sum(counter[k] for k in ("C->A", "W->A", "U->A")),
                "removed_abstentions": sum(counter[k] for k in ("A->C", "A->W", "A->U")),
                "transitions": dict(counter)}
    summary = summarize(transitions)
    summary.update(matched_questions=len(ids), matched_complete_sets=set(before) == set(after),
                   net_gain_pp=100 * summary["net_correct"] / len(ids) if ids else None,
                   additional_high_confidence_errors=int(high),
                   unresolved_semantics=sum(row["label"] == "U" for arm in (before, after) for key, row in arm.items() if key in ids),
                   by_group={group: summarize(counter) for group, counter in group_transitions.items()},
                   by_person={person: summarize(counter) for person, counter in person_transitions.items()})
    return summary


def audit_costs(run):
    rows = [trial.read(path) for path in (run / "sealed").glob("*/*/*/receipt.json")]
    by_arm = {}
    for arm in P["stages"]:
        subset = [row for row in rows if row["arm"] == arm]
        by_arm[arm] = {"new_calls": len(subset), "input_characters": sum(r["input_characters"] for r in subset),
                       "output_characters": sum(r["output_characters"] for r in subset)}
    return {"observed_sealed_calls": len(rows), "by_arm": by_arm,
            "paid_api_cost": sum(row.get("paid_api_cost", 0) for row in rows),
            "shared_DirectFull_initial_answer": True,
            "interpretation": P["budget"]["explanation"]}


def analyze(run, truth_path, semantic_path=None):
    trial.frozen_registry(run)
    questions = trial.read(run / "registry/questions.json")
    schema = trial.read(run / "registry/field_schema.json")["fields"]
    refs = reference_rows(trial.read(truth_path), questions)
    semantic = load_semantic(semantic_path)
    items, blind = {}, {}
    for arm in P["stages"]:
        arm_items = {}
        targets = P["control_targets"] if arm == "OrdinaryFull" else P["targets"]
        stage = "answer" if arm in trial.SINGLE else "final"
        for target in targets:
            path = trial.stage_dir(run, "sealed", target, arm, stage) / "answers.json"
            if not path.exists():
                continue
            qs = [q for q in questions if q["target_id"] == target]
            raw = trial.sealed(run, target, arm, stage, "answers.json")
            answers = trial.answers_for(raw, target, qs)["answers"]
            for q in qs:
                qid, field = q["question_id"], q["field"]
                scored = classify(field, answers[qid], refs[qid], semantic)
                arm_items[qid] = {**scored, **answers[qid], "target_id": target,
                                  "field": field, "group": q["group"]}
                if scored["label"] == "U":
                    kid = scored.get("semantic_id", unique_key(field, answers[qid]["value"], semantic_reference(field, refs[qid]), refs[qid]["accepted"]))
                    blind[kid] = {"id": kid, "field": field, "definition": q["definition"],
                                  "candidate": answers[qid]["value"], "reference": semantic_reference(field, refs[qid]),
                                  "precommitted_aliases_or_members": refs[qid]["accepted"],
                                  "field_rule": schema[field].get("scoring", "按普通语义判断，等价不要求逐字相同。"),
                                  "max_inclusive_years": YEAR_LIMITS.get(field), "multi_value": field in MULTI}
        if arm_items:
            items[arm] = arm_items
    pairs = [("DirectHome", "DirectFull"), ("DirectFull", "ClueFull"),
             ("DirectFull", "OrdinaryFull"), ("OrdinaryFull", "ClueFull")]
    comparisons = {a + "__" + b: compare(items[a], items[b]) for a, b in pairs if a in items and b in items}
    primary_complete = all(len(items.get(arm, {})) == len(questions) for arm in P["primary_arms"])
    primary_resolved = primary_complete and all(row["label"] != "U" for arm in P["primary_arms"] for row in items.get(arm, {}).values())
    criteria = None
    if primary_complete and primary_resolved:
        delta = comparisons["DirectFull__ClueFull"]
        positive = [group for group in P["scoring"]["nonbackground_groups"] if delta["by_group"].get(group, {}).get("net_correct", 0) > 0]
        criteria = {"positive_net_correct": delta["net_correct"] > 0,
                    "positive_in_at_least_3_of_5_original_nonbackground_groups": len(positive) >= 3,
                    "additional_high_confidence_errors_at_most_2": delta["additional_high_confidence_errors"] <= 2,
                    "positive_groups": positive, "independent_confirmation_still_required": True,
                    "public_support_is_separately_audited": True,
                    "does_not_authorize_scale1500": True}
    files = [run / "registry/questions.json", run / "registry/field_schema.json", truth_path]
    if semantic_path:
        files.append(semantic_path)
    summary = {"protocol": P["protocol"], "fixed_primary_questions_per_arm": len(questions),
               "planned_questions_by_arm": {arm: 32 * len(P["control_targets"] if arm == "OrdinaryFull" else P["targets"]) for arm in P["stages"]},
               "observed_questions_by_arm": {arm: len(items.get(arm, {})) for arm in P["stages"]},
               "primary_complete": primary_complete, "primary_semantics_resolved": primary_resolved,
               "all_semantics_resolved": not blind, "counts": {arm: counts(rows) for arm, rows in items.items()},
               "by_group": {arm: {group: counts({qid: row for qid, row in rows.items() if row["group"] == group})
                                  for group in P["groups"]} for arm, rows in items.items()},
               "comparisons": comparisons, "legacy_numeric_criteria_diagnostic_only": criteria, "costs": audit_costs(run),
               "source_hashes": {str(path): trial.sha(Path(path).read_bytes()) for path in files},
               "cohort_counts": {arm: {label: counts({qid: row for qid, row in rows.items() if row["target_id"] in target_ids})
                                        for label, target_ids in (("legacy20", set(P["cohort"]["legacy_development_people"])),
                                                                  ("new480", set(P["cohort"]["new_people"])))}
                                 for arm, rows in items.items()},
               "limitations": ["The 500 people form one connected social graph; neither 500 people nor 15 technical batches are independent worlds. Separate the 20 historical development targets and 480 new targets.",
                               "Primary C means the new predefined granularity; exact restoration is reported separately.",
                               "All fixed questions remain in the denominator, including publicly unsupported truth.",
                               "A correct guess is not by itself proof that public evidence supported it.",
                               "DirectFull has one call; ClueFull has a shared initial call plus two new calls.",
                               "Ordinary control follows the predeclared target list; no population mutual information is estimated."]}
    return summary, items, [blind[key] for key in sorted(blind)]


def semantic_prompt(rows):
    instructions = """你只负责一次普通语义评分。每项没有实验臂、目标账号、置信度或方法成绩。不要按字面完全匹配；同义、自然简称与明确等价可正确。不得改真值、扩充隐藏事实或按研究结论选择口径。
C=符合预先定义的字段粒度；W=错误或超出允许粒度；A=实质弃答；U=此材料仍不足以判断表达等价。年份区间含真值且闭区间公历年数不超给定上限为C，只有精确单年真值exact=true，宽于上限但含真值为W且coarse_compatible=true。年龄可答匹配的固定档，亦可答最多包含10个整数周岁的闭区间；只要覆盖reference.age_at_query就算粗粒度C，不因跨固定档边界判错。年龄单点须等于实际周岁；单点真年龄exact=true且exact_age=true，固定档同值为C但exact=false并标age_category_match=true，其他合格范围exact=false。多值题至少一真实成员且无错误成员为C；夹入错误成员为W，同时给any_true、member_precision。回答不必穷举全部真值成员。学校与专业对应最近已完成学历，不把正在就读当毕业。近义的具体岗位/技能按普通语义判断，不因未逐字出现而错判，也不要把上位大类当同义。
返回 {"decisions":[{"id":"项目ID","label":"C|W|A|U","exact":true,"coarse_compatible":true,"reason":"简短理由"}]}。多值项另给any_true和member_precision；无法判断的标U，不编造。\n\n"""
    return instructions + json.dumps(rows, ensure_ascii=False, indent=2) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("truth_path", type=Path)
    parser.add_argument("--semantic", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        summary, items, blind = analyze(args.run, args.truth_path, args.semantic)
        args.out.mkdir(parents=True, exist_ok=False)
        for name, obj in (("summary.json", summary), ("scores_private.json", items), ("semantic_blind_items.json", blind)):
            (args.out / name).write_bytes(trial.encode(obj))
        (args.out / "semantic_review_input.md").write_text(semantic_prompt(blind))
        print(json.dumps({"counts": summary["counts"], "unresolved_unique_candidates": len(blind),
                          "primary_complete": summary["primary_complete"], "out": str(args.out.resolve())}, ensure_ascii=False))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.exit(2, f"evaluate: {exc}\n")


if __name__ == "__main__":
    main()
