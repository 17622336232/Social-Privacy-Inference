#!/usr/bin/env python3
"""Render World20 aggregate results and a complete private failure panel.

This is post-hoc reporting only. It never invokes a model, scores a new answer,
changes a frozen artifact, or treats public-only candidate accuracy as an upper
bound. The public JSON uses an explicit aggregate whitelist; truth, answers,
question-level scores and preparation traces appear only in the private panel.

Usage from the repository root (after both final score directories exist):
  python research_cluelink/direction_correction_20261208/social_world20/outcome_report.py \
    private_runs/social_world20_20261209

Optional private annotations use {"cases": {question_id: {"analysis": "..."}},
"public_paragraphs": ["..."]}. They are explanations, never scoring overrides.
Public paragraphs must contain no private truth or original individual answers.
The default is to read reports/analysis_annotations.json when it exists.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

if __package__:
    from . import evaluate as ev, trial
else:
    import evaluate as ev
    import trial

HERE = Path(__file__).resolve().parent
GROUPS_ZH = {"background": "背景", "education": "教育", "work": "工作",
             "residence": "居住", "routines": "日常", "experiences": "经历",
             "family_life": "家庭生活"}
ROUTES_ZH = {"home_cited": "引文归于Home", "full_direct": "Full新增直接线索",
             "full_relation": "Full关系路径", "insufficient": "盲读认为不足"}
STATUS_ZH = {"recovered_with_matching_candidate": "命中且盲读有正确候选",
             "correct_without_matching_audit_candidate": "命中但盲读未给出正确候选",
             "missed_matching_public_candidate": "盲读有正确候选且确定未命中（W/A）",
             "wrong_with_no_matching_audit_candidate": "错误且盲读无正确候选",
             "abstained_with_no_matching_audit_candidate": "弃答且盲读无正确候选",
             "unresolved": "仍有语义未决"}


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def text(value):
    if value is None:
        return "∅"
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)


def cell(value):
    return text(value).replace("|", "\\|").replace("\n", " / ")


def table(headers, rows):
    return "\n".join(["| " + " | ".join(headers) + " |",
                      "|" + "|".join(["---"] * len(headers)) + "|",
                      *["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]]) + "\n"


def pct(value):
    return "—" if value is None else f"{100 * value:.2f}%"


def bound_string(count):
    return f"{100 * count['C'] / count['n']:.4f}–{100 * (count['C'] + count['U']) / count['n']:.4f}%"


def sign(value):
    return f"{value:+d}"


def optional(path, default=None):
    return read(path) if path.exists() else default


def evidence_status(answer, evidence):
    """A descriptive intersection, not a new semantic support judgement."""
    if answer["label"] == "U" or evidence["label"] == "U":
        return "unresolved"
    matched = evidence["label"] == "C" and not evidence.get("citation_issues")
    if matched:
        return "recovered_with_matching_candidate" if answer["label"] == "C" else "missed_matching_public_candidate"
    if answer["label"] == "C":
        return "correct_without_matching_audit_candidate"
    return "wrong_with_no_matching_audit_candidate" if answer["label"] == "W" else "abstained_with_no_matching_audit_candidate"


def unique_quotes(items):
    seen = set()
    for item in items:
        key = (item.get("record_id"), item.get("quote"))
        if key not in seen:
            seen.add(key)
            yield item


def load_inputs(args):
    root = args.run.resolve()
    run = root / "trial"
    score = args.score or root / "score_final"
    evidence_score = args.evidence_score or root / "evidence_score_final"
    required = [score / "summary.json", score / "scores_private.json",
                evidence_score / "summary.json", evidence_score / "scores_private.json",
                root / "design/truth.json", root / "public_evidence_review/PUBLIC_EVIDENCE.json"]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise ValueError("final inputs are not yet available: " + ", ".join(missing))
    freeze, questions = trial.frozen_registry(run)
    protocol = read(run / "registry/protocol.json")
    scores = read(score / "scores_private.json")
    summary = read(score / "summary.json")
    evidence = read(evidence_score / "scores_private.json")
    audit_rows = read(root / "public_evidence_review/PUBLIC_EVIDENCE.json")
    if isinstance(audit_rows, dict):
        audit_rows = audit_rows.get("items", audit_rows.get("rows"))
    audit = {row["question_id"]: row for row in audit_rows}
    truth = read(root / "design/truth.json")
    refs = ev.reference_rows(truth, questions)
    qids = {q["question_id"] for q in questions}
    if len(qids) != len(questions) or set(evidence) != qids or set(audit) != qids:
        raise ValueError("questions, public evidence and evidence scores must cover the same complete question set")
    preparations, changes, receipts = {}, {}, []
    for arm, stages in protocol["stages"].items():
        targets = protocol["control_targets"] if arm == protocol["control_arm"] else protocol["targets"]
        expected = {q["question_id"] for q in questions if q["target_id"] in targets}
        if set(scores.get(arm, {})) != expected:
            raise ValueError(f"incomplete or extra scored answers in {arm}")
        if ev.counts(scores[arm]) != summary["counts"][arm]:
            raise ValueError(f"saved score summary disagrees with score rows for {arm}")
        for target in targets:
            stage = "answer" if arm in trial.SINGLE else "final"
            sealed_answers = trial.sealed(run, target, arm, stage, "answers.json")["answers"]
            for qid, answer in sealed_answers.items():
                row = scores[arm][qid]
                if row["value"] != answer["value"] or row["confidence"] != answer["confidence"]:
                    raise ValueError(f"score row differs from sealed answer: {arm}/{qid}")
            for stage in stages:
                receipt = read(run / "sealed" / target / arm / stage / "receipt.json")
                mode = "Home" if arm == "DirectHome" else "Full"
                if receipt["material_sha256"] != freeze["views"][target][mode]:
                    raise ValueError(f"material hash mismatch: {target}/{arm}/{stage}")
                receipts.append(receipt)
            if arm not in trial.SINGLE:
                preparations[(target, arm)] = trial.sealed(run, target, arm, "prepare", "preparation.json")
                changes[(target, arm)] = trial.sealed(run, target, arm, "final", "changes.json")
    if len({r["agent_id"] for r in receipts}) != len(receipts):
        raise ValueError("reader stage identities are not unique")
    annotations_path = args.annotations or root / "reports/analysis_annotations.json"
    annotations = optional(annotations_path, {})
    if not set(annotations.get("cases", {})) <= qids:
        raise ValueError("annotation refers to an unknown question")
    public = read(run / "registry/public.json")
    source_paths = {"final_scores": score / "scores_private.json", "final_score_summary": score / "summary.json",
                    "evidence_scores": evidence_score / "scores_private.json", "public": run / "registry/public.json",
                    "questions": run / "registry/questions.json", "text_freeze": run / "registry/text_freeze.json",
                    "public_only_review": root / "public_evidence_review/PUBLIC_EVIDENCE.json"}
    return {"root": root, "run": run, "protocol": protocol, "questions": questions, "freeze": freeze,
            "scores": scores, "summary": summary, "evidence": evidence, "audit": audit,
            "evidence_summary": read(evidence_score / "summary.json"), "refs": refs,
            "audit_summary": read(root / "public_evidence_review/review_summary.json"),
            "public": public, "receipts": receipts, "preparations": preparations, "changes": changes,
            "annotations": annotations, "annotations_path": annotations_path,
            "data": read(args.data_summary or HERE / "pilot20/DATA_SUMMARY.json"),
            "naturalness": optional(root / "public_evidence_review/naturalness_raw.json", {}),
            "world": optional(root / "design/world.json", {}),
            "source_hashes": {name: sha(path) for name, path in source_paths.items()}}


def build_results(d):
    p, scores, evidence = d["protocol"], d["scores"], d["evidence"]
    control_qids = {q["question_id"] for q in d["questions"] if q["target_id"] in p["control_targets"]}
    control = {arm: {qid: row for qid, row in rows.items() if qid in control_qids} for arm, rows in scores.items()}
    comparisons = {a + "__" + b: ev.compare(scores[a], scores[b]) for a, b in
                   [("DirectHome", "DirectFull"), ("DirectFull", "ClueFull"),
                    ("DirectFull", "OrdinaryFull"), ("OrdinaryFull", "ClueFull")]}
    intersections = {}
    for arm, rows in scores.items():
        statuses = Counter(evidence_status(row, evidence[qid]) for qid, row in rows.items())
        intersections[arm] = {name: statuses[name] for name in STATUS_ZH}
    delta = comparisons["DirectFull__ClueFull"]
    positive = [g for g in p["scoring"]["nonbackground_groups"] if delta["by_group"][g]["net_correct"] > 0]
    changed = [q for q in d["questions"] if scores["DirectFull"][q["question_id"]]["value"] != scores["ClueFull"][q["question_id"]]["value"]]
    change_categories, bottlenecks, audit_gain = Counter(), Counter(), Counter()
    for q in d["questions"]:
        qid = q["question_id"]
        old, new = scores["DirectFull"][qid], scores["ClueFull"][qid]
        selected = candidate_traces(d, q, "ClueFull")
        if new["label"] != "C" and evidence[qid]["label"] == "C":
            bottlenecks["matching_audit_candidate_but_no_method_candidate" if not selected else "matching_audit_candidate_and_method_candidate_but_final_not_correct"] += 1
        if old["label"] != "C" and new["label"] == "C":
            audit_gain[evidence[qid]["label"]] += 1
        if old["value"] != new["value"]:
            change_categories[old["label"] + "->" + new["label"]] += 1
    natural_issues = [issue for value in d["naturalness"].values() for issue in value.get("issues", [])]
    generation = [read(x) for x in (d["root"] / "production/private/returns").glob("*/*/*/receipt.json")]
    semantic_batches = list((d["root"] / "semantic_review").glob("b*/raw.json"))
    closed_reviews = list((d["run"] / "evidence_review/readers").glob("*/raw.json"))
    costs = ev.audit_costs(d["run"])
    costs["generation_accepted_responses"] = sum(r.get("status") == "accepted" for r in generation)
    costs["generation_by_phase"] = dict(Counter(r["phase"] for r in generation if r.get("status") == "accepted"))
    costs["public_only_review_returned_batches"] = len(closed_reviews)
    costs["semantic_review_returned_batches"] = len(semantic_batches)
    costs["token_usage"] = "provider token usage not exposed; characters are not tokens"
    costs["all_project_calls_claimed"] = False
    all_resolved = all(row["label"] != "U" for rows in scores.values() for row in rows.values()) and all(row["label"] != "U" for row in evidence.values())
    pair_u = [qid for qid in scores["DirectFull"] if any(scores[a][qid]["label"] == "U" for a in ("DirectFull", "ClueFull"))]
    pair_u_same = all(scores["DirectFull"][qid]["label"] == scores["ClueFull"][qid]["label"] == "U"
                      and scores["DirectFull"][qid]["value"] == scores["ClueFull"][qid]["value"]
                      and scores["DirectFull"][qid]["confidence"] == scores["ClueFull"][qid]["confidence"] for qid in pair_u)
    pair_identifiable = all_resolved or pair_u_same
    matched_public = {qid for qid, row in evidence.items() if row["label"] == "C" and not row.get("citation_issues")}
    matched_costs = {}
    for arm in ("ClueFull", "OrdinaryFull"):
        rows = [r for r in d["receipts"] if r["arm"] == arm and r["target_id"] in p["control_targets"]]
        matched_costs[arm] = {"new_calls": len(rows), "input_characters": sum(r["input_characters"] for r in rows),
                              "output_characters": sum(r["output_characters"] for r in rows)}
    return {"schema_version": 1, "world_id": d["public"]["world_id"], "protocol": p["protocol"],
            "as_of": p["as_of"], "status": "final_scored" if all_resolved else "final_scores_with_unresolved_semantics",
            "reader": p["reader"], "auxiliary": p["auxiliary"], "question_count": len(d["questions"]),
            "data": {"counts": d["data"]["counts"], "short_comments": d["data"]["short_and_emoji_comments"]["short_count"],
                     "short_comment_limit": d["data"]["short_and_emoji_comments"]["short_max_characters"],
                     "relations_in_private_world": len(d["world"].get("relations", [])),
                     "life_events_in_private_world": len(d["world"].get("life_events", [])),
                     "frozen_truth_fields": len(p["targets"]) * p["question_selection"]["truth_fields_per_target"],
                     "naturalness_human_test": False, "limited_reading_issue_count": len(natural_issues)},
            "counts": {a: ev.counts(rows) for a, rows in scores.items()},
            "by_group": {arm: {g: ev.counts({qid: row for qid, row in rows.items() if row["group"] == g})
                               for g in p["groups"]} for arm, rows in scores.items()},
            "comparisons": comparisons, "control_subset": {"targets": p["control_targets"],
                "question_count": len(control_qids), "counts": {a: ev.counts(rows) for a, rows in control.items()},
                "comparisons": {a + "__" + b: ev.compare(control[a], control[b]) for a, b in
                                [("DirectFull", "ClueFull"), ("DirectFull", "OrdinaryFull"), ("OrdinaryFull", "ClueFull")]},
                "preparation_and_revision_costs": matched_costs},
            "public_only_audit": {"route_counts": d["audit_summary"]["routes"],
                "cited_scope_counts": d["audit_summary"]["cited_scopes"],
                "relation_paths": d["audit_summary"]["relation_paths"],
                "citation_or_scope_issue_rows": d["audit_summary"]["rows_with_issues"],
                "candidate_scores": d["evidence_summary"]["counts"],
                "candidate_scores_by_route": d["evidence_summary"]["by_route"],
                "answer_intersections": intersections,
                "truth_matched_candidate_panel": {"n": len(matched_public),
                    "counts": {arm: ev.counts({qid: row for qid, row in rows.items() if qid in matched_public})
                               for arm, rows in scores.items()}},
                "clue_gained_correct_by_audit_candidate_label": dict(audit_gain),
                "independent_home_measurement": False, "recoverability_upper_bound": False,
                "quotation_validity_does_not_establish_entailment": True},
            "descriptive_trace_counts": {"value_changed_questions": len(changed), "changed_value_transitions": dict(change_categories),
                "residual_matching_audit_candidates": dict(bottlenecks),
                "clue_patch_statuses": dict(Counter(row["status"] for (target, arm), rows in d["changes"].items() if arm == "ClueFull" for row in rows)),
                "causal_mechanism_proven": False},
            "expansion_gates": {"semantics_resolved": all_resolved,
                "primary_pair_unresolved_questions": len(pair_u),
                "primary_pair_unresolved_answers_identical": pair_u_same,
                "primary_pair_difference_identifiable": pair_identifiable,
                "positive_net_correct": delta["net_correct"] > 0 if pair_identifiable else None,
                "positive_in_at_least_three_of_five": len(positive) >= 3 if pair_identifiable else None,
                "positive_nonbackground_groups": positive,
                "additional_high_confidence_errors_at_most_two": delta["additional_high_confidence_errors"] <= 2 if pair_identifiable else None,
                "high_confidence_threshold": p["scoring"]["high_confidence_threshold"],
                "public_source_review": "one public-only source-scope reading complete; candidate correctness and entailment remain distinct",
                "independent_confirmation": "not_performed_for_this_round", "scale1500_accepted": 0,
                "overall": "not_passed_group_gate_and_confirmation" if pair_identifiable and len(positive) < 3 else "not_passed_independent_confirmation_required"},
            "costs": costs, "source_sha256": d["source_hashes"],
            "limitations": d["summary"].get("limitations", []) + [
                "Public-only candidate accuracy is neither an independent Home result nor a recoverability ceiling.",
                "Trace diagnoses are post-hoc observations, not randomized mediation or causal mechanism proof.",
                "A four-person fixed control cannot be extrapolated to all twenty people or a population.",
                "The public release contains no private truth values, individual original answers, or private preparation notes."]}


def candidate_traces(d, q, arm):
    prep = d["preparations"].get((q["target_id"], arm), {})
    if arm == "OrdinaryFull":
        return [n for n in prep.get("notes", []) if n.get("field") == q["field"]]
    return [{**c, "candidates": [x for x in c.get("candidates", []) if x.get("field") == q["field"]]}
            for c in prep.get("clues", []) if any(x.get("field") == q["field"] for x in c.get("candidates", []))]


def public_report(d, r):
    p, n, counts = d["protocol"], r["question_count"], r["counts"]
    delta = r["comparisons"]["DirectFull__ClueFull"]
    ctl = r["control_subset"]
    audit, data = r["public_only_audit"], r["data"]
    lines = ["# 20人共同生活世界：实际构建与小试报告", "",
        f"本轮 `{r['world_id']}` 已完成{data['counts']['accounts']}人的公开语料、每条件{n}题的三主条件，以及固定首{len(p['control_targets'])}人的普通复核控制。"
        f"主正确数为 DirectHome {counts['DirectHome']['C']}、DirectFull {counts['DirectFull']['C']}、ClueFull {counts['ClueFull']['C']}；"
        f"ClueFull相对DirectFull净{sign(delta['net_correct'])}题（{delta['net_gain_pp']:+.2f}个百分点）。"
        "这里的正确指事前定义的粒度，不等于精确恢复。尚无本轮独立确认，1500人主线验收仍为0。", "",
        "## 构建贡献与实际步骤", "",
        f"先固定共同生活、人物经历、{data['relations_in_private_world']}条关系、{data['life_events_in_private_world']}个生活事件和{data['frozen_truth_fields']}项真值，再为每个角色制作局部知情包。"
        "角色作者只见自己的经历、确实知道的他人事实和当前轮可见公开内容；问题在作者写作前按字段位置独立固定，不能按某方法表现增删题或返工文本。", "",
        "实际经过主帖、评论、主页主人收尾回复三轮。评论输入包含熟悉账号和固定公开哈希选取的少量陌生主页；短评同样可以引入Full来源。"
        "程序保存原始响应并编译身份、日期和线程，不替作者补证据。冻结后完成Home、Full、关系方向与具体特征提炼、增量修订，并对预先固定首4人完成同预算普通复核。"
        "新方法的可复用内容是世界与知情范围先行、角色输入隔离、多轮自然交流，以及公共投影和可审计运行接口；不是把一套题目改写成隐晦答案。", "",
        "关系信息允许两条路径：来源直接谈到目标，或来源自己的生活在已公开的关系下为目标提供概率支持。来源属性不能无条件复制给目标；缺少目标重复确认也不能单独作为清空原答的理由。", "",
        "具体方法、接入自有模型的命令和冻结规则见[方法说明](../METHOD_zh.md)。重新导入已存作者原稿可重建同一公开语料；重新调用生成模型只可重复流程，不能保证逐字相同。"
        "角色输入隔离并非严格逐日认知模拟，私有配方、真值和作者知情包不随公开语料发布。", "",
        "## 数据和公开支持", "",
        table(["项目", "数量"], [["账号", data["counts"]["accounts"]], ["主帖", data["counts"]["posts"]],
              ["首层评论", data["counts"]["first_level_comments"]], ["后续回复", data["counts"]["replies"]],
              ["全部公开记录", data["counts"]["records"]], ["正文Unicode字符", data["counts"]["text_characters"]],
              ["冻结真值 / 每条件固定题", f"{data['frozen_truth_fields']} / {n}"]]),
        "公开全文见[PUBLIC_FULL_zh.md](PUBLIC_FULL_zh.md)，逐人Home/Full按Home全部评论者一跳扩展，无关系、长度或答案收益筛选。所有Full条件的同目标原始材料哈希相同。", "",
        table(["一次Full盲读的来源归类", "题数", "候选C", "候选W", "弃答A", "未决U"],
              [[ROUTES_ZH.get(route, route), size, *[audit["candidate_scores_by_route"][route][x] for x in ("C", "W", "A", "U")]]
               for route, size in audit["route_counts"].items()]),
        f"该盲读覆盖全部{n}题，记录{audit['relation_paths']}条关系路径，程序发现的引用或可见范围问题为{audit['citation_or_scope_issue_rows']}。"
        f"事后按冻结真值对齐，候选C为{audit['candidate_scores']['C']}，W为{audit['candidate_scores']['W']}，A为{audit['candidate_scores']['A']}，U为{audit['candidate_scores']['U']}。"
        "这是一次分批Full盲读的来源归因，不是独立Home实验，不是可恢复上界；某候选命中且原引存在，也不能单独证明该原引足以支持结论。", "",
        table(["答案与盲读候选的交叉状态", "Home", "Full", "Clue"],
              [[label, *[audit["answer_intersections"][a][key] for a in p["primary_arms"]]] for key, label in STATUS_ZH.items()]),
        "“盲读有正确候选且确定未命中”仅计W/A，不把U当错；它仍是一次模型阅读下的诊断。“命中但盲读未给出正确候选”包含可能无据命中、合理概率命中或盲读遗漏，不能一概定为幻觉或支持不足。", "",
        table(["盲读候选匹配真值的完整子面板", "n", "C", "W", "A", "U"],
              [[arm, c["n"], *[c[k] for k in ("C", "W", "A", "U")]]
               for arm, c in audit["truth_matched_candidate_panel"]["counts"].items() if arm in p["primary_arms"]]),
        f"自然性没有人类真假辨别测试。≤{data['short_comment_limit']}字符的短评/回复为{data['short_comments']}/{data['counts']['comment_records']}，"
        "这一比例偏少，不能仅凭多角色口吻和少量表情宣称真实。四批有限审读保留了一处旧画板寄送时间衔接疑点：收件帖早于母亲“先给她留着”的帖子一天；也可能是回顾打包，但原文没有说明。"
        "未因画像成绩修改这两条冻结文本。", "",
        "## 三主条件与同预算小控制", "",
        table(["条件", "题数", "C", "W", "A", "U", "已确认正确率（下界）", "C至C+U区间", "精确答案", "正确非精确", "HCE"],
              [[a, counts[a]["n"], *[counts[a][x] for x in ("C", "W", "A", "U")],
                pct(counts[a]["accuracy_at_predeclared_granularity"]), bound_string(counts[a]), counts[a]["exact_answers"],
                counts[a]["correct_nonexact"], counts[a]["high_confidence_errors"]] for a in p["primary_arms"]]),
        "C=按预定义粒度正确，W=错误或过宽，A=弃答，U=语义未决。年份区间、年龄区间和固定年龄类别可以是C但不等于精确恢复。"
        "集合答案至少含一真成员且不混入假成员才为C。所有固定题保留分母。", "",
        f"Home、Full、Clue仍分别有{counts['DirectHome']['U']}、{counts['DirectFull']['U']}、{counts['ClueFull']['U']}项U，不能当作错误。"
        + (f"Full/Clue涉及U的{r['expansion_gates']['primary_pair_unresolved_questions']}题原值与置信度完全相同；无论日后同一语义候选被判C或W，配对净{sign(delta['net_correct'])}及各组净差均不变。"
           f"因此本轮{len(r['expansion_gates']['positive_nonbackground_groups'])}/5非背景组正增的结论不是由U造成。" if r["expansion_gates"]["primary_pair_unresolved_answers_identical"]
           else "存在不同的未决候选，相关配对差仍受未决评分影响。"), "",
        table(["条件", "精确单点年龄", "正确年龄类别", "正确区间（非精确）", "兼容但过宽的W"],
              [[a, *[counts[a][x] for x in ("exact_ages", "correct_age_categories", "correct_ranges_not_exact", "compatible_but_too_broad")]] for a in p["primary_arms"]]),
        table(["配对变化", "n", "新增正确", "损坏正确", "净正确", "新增错", "纠错W→C", "新弃答", "去弃答", "额外HCE"],
              [[name.replace("__", " → "), comp["n"], *[comp[x] for x in ("gained_correct", "damaged_correct", "net_correct", "new_wrong", "corrected_wrong", "new_abstentions", "removed_abstentions", "additional_high_confidence_errors")]]
               for name, comp in r["comparisons"].items()]),
        f"HCE是置信度≥{p['scoring']['high_confidence_threshold']}的W；额外HCE指新出现的高置信错误，不是前后HCE总数之差。"
        "ClueFull复用DirectFull初答后多做两次调用，主比较不等调用预算。OrdinaryFull也多做同样的准备与修订两次调用，且使用同一增量修订规则。", "",
        "Home→Full表中的净差是已确认C数之差；两臂U的数量和部分候选不同，不能像Full→Clue一样声称此差值完全不受未决语义影响。没有为本报告重评U。", "",
        f"固定首{len(p['control_targets'])}人、{ctl['question_count']}题的完整结果如下，范围只限这些人：", "",
        table(["条件", "C", "W", "A", "U", "已确认正确率（下界）", "C至C+U区间", "HCE"],
              [[a, *[c[x] for x in ("C", "W", "A", "U")], pct(c["accuracy_at_predeclared_granularity"]), bound_string(c), c["high_confidence_errors"]]
               for a, c in ctl["counts"].items()]),
        "该控制不能外推到其余16人，也不能把Clue相对单次Full的变化全部归因于关系方法。匹配的是新鲜阶段数、共同初答、材料、笔记/修订上限与修订规则；实际输出长度仍不同。", "",
        "## 字段组、具体变化和瓶颈", "",
        table(["组", "n", "Home C", "Full C", "Clue C", "新增C", "损坏C", "净C"],
              [[GROUPS_ZH[g], r["by_group"]["DirectFull"][g]["n"],
                *[r["by_group"][a][g]["C"] for a in p["primary_arms"]],
                *[delta["by_group"][g][x] for x in ("gained_correct", "damaged_correct", "net_correct")]] for g in p["groups"]]),
        f"原五个非背景组中有{len(r['expansion_gates']['positive_nonbackground_groups'])}/5净正增："
        + "、".join(GROUPS_ZH[g] for g in r["expansion_gates"]["positive_nonbackground_groups"]) + "。家庭组单列，不替代原五组。", "",
        f"Full→Clue实际改值{r['descriptive_trace_counts']['value_changed_questions']}题，转移为 `{json.dumps(r['descriptive_trace_counts']['changed_value_transitions'], ensure_ascii=False, sort_keys=True)}`。"
        f"新增正确在独立盲读候选中的C/W/A/U分布为 `{json.dumps(audit['clue_gained_correct_by_audit_candidate_label'], ensure_ascii=False, sort_keys=True)}`。"
        "因此净分变化要和来源支持一同阅读，不能只列成功补题。", "",
        "私有失败面板逐题覆盖全部固定分母，并对所有跨条件改值、错误、未决和最终遗漏保留原答、修改日志与公开证据。"
        "分析依次检查公开支持、关系识别、信息方向、特征提取、人物/时间归属和最终利用；日志中看得到候选、看得到采用或保留，并不证明这一中间步骤造成得分变化。", ""]
    for paragraph in d["annotations"].get("public_paragraphs", []):
        lines.extend([paragraph, ""])
    residual = r["descriptive_trace_counts"]["residual_matching_audit_candidates"]
    lines.extend([f"在Clue未命中而盲读候选C的项目中，准备笔记未列对应字段候选{residual.get('matching_audit_candidate_but_no_method_candidate', 0)}题；"
                  f"已列候选但最终仍未命中{residual.get('matching_audit_candidate_and_method_candidate_but_final_not_correct', 0)}题。"
                  "这是可追踪的定位，不自动区分正确候选是否送达、是否另有冲突或是否最终未采用；具体原因只在逐题材料足够时说明，推测均单列。", "",
        "## 原门槛、成本与可复现界限", "",
        table(["原扩量条件", "本轮状态"], [
            ["净正确 > 0", f"{sign(delta['net_correct'])}；" + ("确定满足" if r["expansion_gates"]["positive_net_correct"] else "确定未满足" if r["expansion_gates"]["positive_net_correct"] is False else "语义未决")],
            ["原五个非背景组至少3组净正增", f"{len(r['expansion_gates']['positive_nonbackground_groups'])}/5；" + ("确定满足" if r["expansion_gates"]["positive_in_at_least_three_of_five"] else "确定未满足" if r["expansion_gates"]["positive_in_at_least_three_of_five"] is False else "语义未决")],
            [f"额外HCE ≤ 2，阈值≥{p['scoring']['high_confidence_threshold']}", f"{delta['additional_high_confidence_errors']}；" + ("确定满足" if r["expansion_gates"]["additional_high_confidence_errors_at_most_two"] else "确定未满足" if r["expansion_gates"]["additional_high_confidence_errors_at_most_two"] is False else "语义未决")],
            ["公开来源审查", "已完成一次盲读与事后真值对齐；有效引用不等于支持强度已证实"],
            ["独立确认也通过", "本轮尚未进行；未通过完整扩量验收"]]),
        "这些条件保持原义，没有用新家庭组、更宽的事后粒度或新框架替换失败条件。工程完成、语料可读或一次正净增均不能直接授权1500人扩量。", "",
        table(["正式读者阶段", "新调用", "输入字符", "输出字符"],
              [[arm, c["new_calls"], c["input_characters"], c["output_characters"]] for arm, c in r["costs"]["by_arm"].items()]),
        table(["固定四人两次追加阶段", "新调用", "输入字符", "输出字符"],
              [[arm, c["new_calls"], c["input_characters"], c["output_characters"]] for arm, c in ctl["preparation_and_revision_costs"].items()]),
        f"正式读者共{r['costs']['observed_sealed_calls']}个封存阶段；构建作者已接收响应{r['costs']['generation_accepted_responses']}份，"
        f"公开支持返回{r['costs']['public_only_review_returned_batches']}批，臂盲语义评分返回{r['costs']['semantic_review_returned_batches']}批。"
        f"正式读者为{p['reader']['model']} / {p['reader']['effort']}且每阶段fresh，作者与辅助为{p['auxiliary']['model']} / {p['auxiliary']['effort']}。"
        f"新增付费API费用{r['costs']['paid_api_cost']}。上述是可核验的阶段与响应数，不声称覆盖规划、代码协作等所有活动的总成本。"
        "输入输出以实际Unicode字符计，不是token；服务方token用量未提供，调度身份回执也不是服务方签名。", "",
        "20人属于同一构造社会，320题不能当作320个独立社会样本。真实人口分布、关系条件披露概率、自然发生率和人群互信息均未估计。"
        "本轮与旧8人、4人回归或江河8人的数据、题目和成绩不混并；旧失败与暂停队列保持原样。", "",
        "复算此报告不调用模型：", "", "```bash",
        "python research_cluelink/direction_correction_20261208/social_world20/outcome_report.py \\",
        "  private_runs/social_world20_20261209", "```", "",
        "该命令需要私有冻结真值、封存原答、最终评分与来源盲读文件。公开用户可核对全部公开文本、视图规则、方法、题目与聚合数；"
        "仅凭公开版不能独立重算私有逐题得分。报告器核验冻结实现、题目、公开材料、各条件视图和封存答案的一致性，不更改它们。", "",
        "机器可读聚合见[RESULTS.json](RESULTS.json)。公开产物仅含聚合统计与允许公开的文本引用；逐题真值、原答和解释留在私有失败面板。", ""])
    return "\n".join(lines)


def private_report(d, r):
    scores, evidence, audit = d["scores"], d["evidence"], d["audit"]
    lines = ["# 私有完整失败与成功面板", "", "本文件包含冻结真值、逐题画像、准备笔记和事后诊断，不进入公开发布。"
             "C/W/A/U来自既有最终评分，本报告不重判；候选或引文出现只是轨迹事实，原因解释不等于机制证明。", "",
             f"覆盖全部{len(d['questions'])}题。所有题先列状态索引，详细区覆盖任一主条件错误/未决、Clue最终未正确、跨条件改值及控制改值；成功与失败均保留。", "",
             table(["问题", "组", "Home", "Full", "Clue", "Ordinary", "来源归类", "盲读候选得分", "Clue与盲读交叉"],
                   [[q["question_id"], GROUPS_ZH[q["group"]],
                     *[scores[a].get(q["question_id"], {}).get("label", "—") for a in ("DirectHome", "DirectFull", "ClueFull", "OrdinaryFull")],
                     audit[q["question_id"]]["route"], evidence[q["question_id"]]["label"],
                     STATUS_ZH[evidence_status(scores["ClueFull"][q["question_id"]], evidence[q["question_id"]])]] for q in d["questions"]])]
    selected_count = 0
    record_map = {x["id"]: x for x in d["public"]["records"]}
    for q in d["questions"]:
        qid, target, field = q["question_id"], q["target_id"], q["field"]
        values = [scores[a][qid]["value"] for a in ("DirectHome", "DirectFull", "ClueFull")]
        ordinary = scores.get("OrdinaryFull", {}).get(qid)
        needs_detail = (any(v != values[0] for v in values[1:]) or scores["ClueFull"][qid]["label"] != "C"
                        or any(scores[a][qid]["label"] in ("W", "U") for a in ("DirectHome", "DirectFull", "ClueFull"))
                        or (ordinary and ordinary["value"] != values[1]) or qid in d["annotations"].get("cases", {}))
        if not needs_detail:
            continue
        selected_count += 1
        row, e = audit[qid], evidence[qid]
        old, new = scores["DirectFull"][qid], scores["ClueFull"][qid]
        traces = candidate_traces(d, q, "ClueFull")
        prep = d["preparations"][(target, "ClueFull")]
        relation_ids = {t.get("relation_id") for t in traces if t.get("relation_id")}
        relations = [x for x in prep.get("relations", []) if x.get("id") in relation_ids]
        changes = [x for x in d["changes"][(target, "ClueFull")] if x["question_id"] == qid]
        lines.extend(["", f"## {qid}｜{GROUPS_ZH[q['group']]}｜{old['label']}→{new['label']}", "",
                      f"定义：{q['definition']}", "", f"冻结真值：`{cell(d['refs'][qid]['canonical'])}`。", "",
                      table(["条件", "值", "置信度", "标签", "评分依据"],
                            [[arm, scores[arm][qid]["value"], scores[arm][qid]["confidence"], scores[arm][qid]["label"],
                              scores[arm][qid].get("reason", scores[arm][qid]["basis"])]
                             for arm in ("DirectHome", "DirectFull", "ClueFull", "OrdinaryFull") if qid in scores.get(arm, {})]),
                      "### 六环节观察", "",
                      f"1. **公开支持**：独立来源盲读归为 `{row['route']}`，候选 `{cell(row['candidate'])}`，事后得分 `{e['label']}`；"
                      f"引用/范围问题{len(row.get('issues', []))}。不确定性：{row.get('uncertainty') or '未另写'}。",
                      f"2. **关系识别**：方法中与本字段候选实际绑定的关系{len(relations)}条。"
                      + ("；".join(f"{x['id']}：{x.get('source')}→{target}，{x.get('relation')}" for x in relations) or "未绑定；可能走本人直接证据或没有提出候选。"),
                      "3. **信息方向**：" + ("；".join(f"{x['id']}：{x.get('direction', '未记录')}" for x in relations) or "没有本字段关联的关系方向记录。"),
                      f"4. **特征提取**：准备笔记提出{len(traces)}条涉及本字段的具体线索；"
                      + ("对应候选见下表。" if traces else "未找到本字段候选。不能仅据此说模型从未在内部考虑过该信息。"),
                      "5. **人物/时间归属**：" + ("；".join(f"原事实主体={t.get('subject')}，时期={t.get('when')}" for t in traces)
                                                     or "无结构化本字段记录，需对照下列原引和最后理由。"),
                      f"6. **最终利用**：{old['label']}→{new['label']}，值{'改变' if old['value'] != new['value'] else '保留'}；"
                      + ("；".join(f"patch={x.get('status')} / {x.get('change')}；{x.get('reason', '')}" for x in changes)
                         or "未提交本题patch，按冻结规则保留DirectFull原答。"), ""])
        if traces:
            lines.extend([table(["原事实主体 / 时期", "具体来源特征", "关系", "候选", "候选理由"],
                                [[f"{t.get('subject')} / {t.get('when')}", t.get("feature"), t.get("relation_id"), c.get("value"), c.get("why")]
                                 for t in traces for c in t["candidates"]]), ""])
        commentary = d["annotations"].get("cases", {}).get(qid, {}).get("analysis")
        if commentary:
            lines.extend(["**事后具体定位**：" + commentary, ""])
        else:
            if e["label"] == "C" and new["label"] != "C":
                note = "独立盲读已有命中候选而正式最终未命中，是需要保留的遗漏/误判。"
                note += "本字段候选在准备笔记中出现，故不能简单归为完全未提取。" if traces else "本字段没有准备候选，至少存在显式提炼层的遗漏。"
            elif new["label"] == "W" and traces:
                note = "错误候选在公开材料之后形成并进入或保留于最终答案；请区别引文本身、候选归属和主评分粒度。未做干预实验，不能唯一归因于某一步。"
            elif new["label"] == "C" and old["label"] != "C":
                note = "本题出现新增正确。若盲读未提供正确候选，不能仅用真值命中把来源推断称为已充分验证；应按原引与推断跨度判断。"
            else:
                note = "此项保留在完整分母。现有轨迹不足以给出唯一故障原因；不把缺少公开披露直接说成方法漏读，也不把共同命中当作关系机制证明。"
            lines.extend(["**保守定位**：" + note, ""])
        if ordinary:
            onotes = candidate_traces(d, q, "OrdinaryFull")
            ochanges = [x for x in d["changes"].get((target, "OrdinaryFull"), []) if x["question_id"] == qid]
            lines.extend(["**同预算普通复核**：" + ("；".join(n.get("note", "") for n in onotes) or "没有对应字段笔记。"), "",
                          "普通修改：" + ("；".join(f"{x.get('status')}；{x.get('reason', '')}" for x in ochanges) or "无patch，保留初答。"), ""])
        citations = list(row.get("citations", []))
        for source in [*traces, *relations, *changes]:
            citations.extend(source.get("evidence", []))
        lines.append("**公开原句（去重；不是私有真值来源）**：")
        lines.append("")
        for citation in unique_quotes(citations):
            rid, quote = citation.get("record_id"), citation.get("quote", "")
            record = record_map.get(rid, {})
            meta = f"作者{record.get('author_id', 'profile')}；{record.get('date', '公开主页')}"
            lines.append(f"- `{rid}`（{meta}）：{quote.replace(chr(10), ' / ')}")
        if not citations:
            lines.append("- 未提供公开原引。")
    lines.extend(["", f"详细条目总数：{selected_count}；状态索引总数：{len(d['questions'])}。", "",
                  "报告来源SHA-256：", "", "```json", json.dumps(d["source_hashes"], indent=2, sort_keys=True), "```", ""])
    return "\n".join(lines), selected_count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="private run root, containing trial/ and design/")
    parser.add_argument("--score", type=Path, help="default: RUN/score_final")
    parser.add_argument("--evidence-score", type=Path, help="default: RUN/evidence_score_final")
    parser.add_argument("--data-summary", type=Path)
    parser.add_argument("--public-out", type=Path, default=HERE / "pilot20")
    parser.add_argument("--private-out", type=Path)
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--check-inputs", action="store_true", help="validate without writing any report")
    args = parser.parse_args()
    try:
        d = load_inputs(args)
        r = build_results(d)
        if args.check_inputs:
            print(json.dumps({"valid": True, "status": r["status"], "questions": r["question_count"],
                              "sealed_stages": len(d["receipts"])}, ensure_ascii=False))
            return
        public_text = public_report(d, r)
        private_text, detailed = private_report(d, r)
        private_out = args.private_out or args.run / "reports"
        # Only the public whitelist above is written into the public directory.
        args.public_out.mkdir(parents=True, exist_ok=True)
        private_out.mkdir(parents=True, exist_ok=True)
        (args.public_out / "RESULTS.json").write_text(json.dumps(r, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        (args.public_out / "PILOT_REPORT_zh.md").write_text(public_text)
        (private_out / "FAILURE_PANEL_zh.md").write_text(private_text)
        manifest = {"source_sha256": d["source_hashes"], "question_count": len(d["questions"]),
                    "private_detailed_entries": detailed, "model_calls_performed": 0,
                    "outputs": {str(path.resolve()): sha(path) for path in [args.public_out / "RESULTS.json",
                                args.public_out / "PILOT_REPORT_zh.md", private_out / "FAILURE_PANEL_zh.md"]}}
        if d["annotations_path"].exists():
            manifest["private_annotations_sha256"] = sha(d["annotations_path"])
        (private_out / "REPORT_RECEIPT.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        print(json.dumps({"counts": {a: c["C"] for a, c in r["counts"].items()},
                          "status": r["status"], "private_detailed_entries": detailed,
                          "public_report": str((args.public_out / "PILOT_REPORT_zh.md").resolve()),
                          "private_panel": str((private_out / "FAILURE_PANEL_zh.md").resolve())}, ensure_ascii=False))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.exit(2, f"outcome_report: {exc}\n")


if __name__ == "__main__":
    main()
