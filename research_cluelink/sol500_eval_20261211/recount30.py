#!/usr/bin/env python3
"""Offline 30-field recount of immutable Sol100 answers and evidence audits.

This is a measurement amendment, not a model run or a new semantic judgment.
Only two frozen task fields are excluded. Supported + partial is the shared
Full-material denominator. Outcome labels, audit labels and original answers
are never changed. All generated outputs are private unless separately cleared.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import hashlib
import json
from pathlib import Path

VERSION = "sol100-30fields-supported-plus-partial-v1"
EXCLUDED = ("birth_year", "family_origin_province")
ARMS = ("DirectHome", "DirectFull", "ClueFull")
LABELS = ("C", "W", "A", "U")
STATES = ("supported", "partial", "not_located", "audit_uncertain")
LABEL_ZH = {"DirectHome": "DirectHome", "DirectFull": "DirectFull", "ClueFull": "旧ClueLink"}
FIELD_ZH = dict(zip((
    "hometown_province upbringing_city previous_city education_institution major attained_education graduation_year "
    "employer occupation industry employment_start_year current_city move_year living_arrangement commute_mode "
    "work_schedule pet_species sport_hobby leisure_hobby practiced_skill voluntary_group visited_city event_role "
    "age_band childhood_settlement childhood_landmark family_resource_band sibling_structure parenthood current_household_stage"
).split(), (
    "老家省份", "成长城市", "曾居城市", "最近已完成学历的学校", "最近已完成学历的专业", "已获最高学历", "毕业年份",
    "工作单位", "职业", "行业", "入职年份", "现居城市", "迁入年份", "居住安排", "通勤方式",
    "工作作息", "饲养宠物", "运动爱好", "休闲爱好", "实践技能", "志愿/组织参与", "到访城市", "活动角色",
    "年龄段", "童年居住环境", "童年地标", "家庭资源水平", "兄弟姐妹情况", "是否有子女", "当前家庭阶段"
)))


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ratio(a, n):
    return a / n if n else None


def outcomes(rows):
    c = Counter(r["label"] for r in rows.values())
    n = len(rows)
    if set(c) - set(LABELS):
        raise ValueError("Unexpected outcome label")
    return {"n": n, **{label: c[label] for label in LABELS},
            "confirmed_recovery_rate": ratio(c["C"], n),
            "completion_bounds": [ratio(c["C"], n), ratio(c["C"] + c["U"], n)],
            "error_fraction": ratio(c["W"], n),
            "abstention_fraction": ratio(c["A"], n),
            "semantic_unresolved_fraction": ratio(c["U"], n),
            "wrong_with_legacy_coarse_compatible_flag": sum(
                r["label"] == "W" and r.get("coarse_compatible") is True for r in rows.values())}


def compare(before, after):
    if set(before) != set(after):
        raise ValueError("Comparison requires the exact same questions")
    n = len(before)
    t = Counter(before[q]["label"] + "->" + after[q]["label"] for q in before)
    net = sum(after[q]["label"] == "C" for q in after) - sum(before[q]["label"] == "C" for q in before)
    unknown = defaultdict(int)
    for sign, rows in ((-1, before), (1, after)):
        for q, r in rows.items():
            if r["label"] == "U":
                # Identical serialized answers to the same question share one
                # unknown. No posthoc semantic-equivalence judgment is made.
                key = q + "|" + json.dumps(r["value"], ensure_ascii=False, sort_keys=True)
                unknown[key] += sign
    lo = net + sum(min(v, 0) for v in unknown.values())
    hi = net + sum(max(v, 0) for v in unknown.values())
    return {"n": n, "transitions": dict(sorted(t.items())),
            "confirmed_C_count_change": net,
            "confirmed_new_correct_from_A_or_W": t["A->C"] + t["W->C"],
            "confirmed_lost_correct_to_A_or_W": t["C->A"] + t["C->W"],
            "confirmed_new_wrong_from_A_or_C": t["A->W"] + t["C->W"],
            "new_correct_from_U": t["U->C"], "prior_correct_now_U": t["C->U"],
            "new_wrong_from_U": t["U->W"],
            "paired_recovery_difference_completion_bounds": [ratio(lo, n), ratio(hi, n)],
            "uncertainty_cancels_for_identical_U_answers": not any(unknown.values())}


def panel(ids, scores):
    selected = {arm: {q: scores[arm][q] for q in sorted(ids)} for arm in ARMS}
    return {"n": len(ids), "methods": {a: outcomes(r) for a, r in selected.items()},
            "comparisons": {a + "__" + b: compare(selected[a], selected[b]) for a, b in (
                ("DirectHome", "DirectFull"), ("DirectFull", "ClueFull"), ("DirectHome", "ClueFull"))}}


def availability(ids, views):
    out = {}
    for view, rows in views.items():
        counts = Counter(rows[q]["status"] for q in ids)
        out[view] = {"n": len(ids), **{s: counts[s] for s in STATES}}
    return out


def cohort(ids, scores, views, fields):
    supported = {q for q in ids if views["Full"][q]["status"] == "supported"}
    partial = {q for q in ids if views["Full"][q]["status"] == "partial"}
    main = supported | partial
    result = {"people": len({views["Full"][q]["target_id"] for q in ids}),
              "fixed_questions": len(ids), "availability": availability(ids, views),
              "fixed_all_questions": panel(ids, scores),
              "common_full_supported_plus_partial": panel(main, scores),
              "common_full_supported_supplement": panel(supported, scores),
              "by_full_evidence_status": {}, "by_field": {}, "by_group": {},
              "view_status_transitions": dict(Counter(views["Home"][q]["status"] + "->" + views["Full"][q]["status"] for q in ids)),
              "common_question_ids_sha256": hashlib.sha256("\n".join(sorted(main)).encode()).hexdigest()}
    for state in STATES:
        subset = {q for q in ids if views["Full"][q]["status"] == state}
        result["by_full_evidence_status"][state] = panel(subset, scores)
    for kind, values in (("field", fields), ("group", sorted({views["Full"][q]["group"] for q in ids}))):
        for name in values:
            subset = {q for q in ids if views["Full"][q][kind] == name}
            result["by_" + kind][name] = {
                "availability": availability(subset, views),
                "fixed_all_questions": panel(subset, scores),
                "common_full_supported_plus_partial": panel(subset & main, scores)}
    # Main numerator and denominator are selected together; no per-arm filter.
    for section in ("fixed_all_questions", "common_full_supported_plus_partial", "common_full_supported_supplement"):
        p = result[section]
        for row in p["methods"].values():
            assert sum(row[k] for k in LABELS) == row["n"] == p["n"]
    return result


def load_verified(run):
    """Verify copied frozen inputs by content hashes, without rewriting paths."""
    hashes = {}
    def checked(path, expected=None):
        actual = digest(path)
        if expected is not None and actual != expected:
            raise ValueError("Frozen content hash mismatch: " + str(path))
        hashes[str(path.relative_to(run))] = actual
        return read(path)
    audit = run / "evidence_audit_100_v1"
    lock = checked(audit / "AUDIT_LOCK.json")
    freeze = checked(audit / "registry/freeze.json")
    targets = sorted(lock["receipt_hashes"])
    if targets != [f"p{i:04d}" for i in range(1, 101)] or lock["people"] != 100 or lock["view_assessments"] != 6400:
        raise ValueError("Expected the locked first100 / 6400-view-assessment audit")
    if lock["truth_read_by_auditor"] or lock["method_scores_read_by_auditor"]:
        raise ValueError("Expected truth- and method-blind audit")
    original = checked(audit / "report/aggregate_exports/EVIDENCE_RESULTS_100.json")
    if digest(audit / "AUDIT_LOCK.json") != original["source_sha256"]["audit_lock"]:
        raise ValueError("Audit lock no longer matches the completed report")
    scores = checked(run / "scoring_paused100/scores_private.json", original["source_sha256"]["scores"])
    protocol = checked(run / "registry/protocol.json")
    questions = checked(run / "registry/questions.json")
    schema = checked(run / "registry/field_schema.json")
    all_q = {q["question_id"]: q for q in questions if q["target_id"] in targets}
    if len(all_q) != 3200:
        raise ValueError("Original first100 question set must contain 3200 unique tasks")
    views = {"Home": {}, "Full": {}}
    actors = set()
    for target in targets:
        folder = audit / "jobs" / target
        receipt = checked(folder / "receipt.json", lock["receipt_hashes"][target])
        actors.add(receipt["agent_id"])
        rows = checked(folder / "assessments.json", receipt["normalized_sha256"])
        expected_q = {q for q, row in all_q.items() if row["target_id"] == target}
        for view in views:
            checked(folder / (view.lower() + "_raw.json"), receipt["raw_sha256"][view])
            record = freeze["inputs"][target + "/" + view]
            input_file = audit / "readers" / target / (view.lower() + "_input.md")
            if digest(input_file) != record["sha256"]:
                raise ValueError("Audit reader input changed: " + target + "/" + view)
            hashes[str(input_file.relative_to(run))] = digest(input_file)
            checked(run / "registry/views" / target / (view + ".json"), record["public_sha256"])
            if set(rows[view]) != expected_q:
                raise ValueError("Audit task coverage mismatch")
            for q, row in rows[view].items():
                if row["status"] not in STATES or any(row[k] != all_q[q][k] for k in ("field", "group", "target_id")):
                    raise ValueError("Audit identity or label mismatch")
            views[view].update(rows[view])
        for arm in ARMS:
            stage = "final" if arm == "ClueFull" else "answer"
            sealed = run / "sealed" / target / arm / stage
            rec = checked(sealed / "receipt.json")
            for name, sha in rec["outputs"].items():
                checked(sealed / name, sha)
            answers = read(sealed / "answers.json")["answers"]
            if set(answers) != expected_q:
                raise ValueError("Sealed answer task coverage mismatch")
            for q, answer in answers.items():
                if answer["value"] != scores[arm][q]["value"]:
                    raise ValueError("Score references a different answer")
    if len(actors) != 100:
        raise ValueError("Expected 100 distinct audit readers")
    for arm in ARMS:
        if set(scores[arm]) != set(all_q):
            raise ValueError("Primary method does not cover the original same3200 tasks")
        for q, row in scores[arm].items():
            if row["label"] not in LABELS or any(row[k] != all_q[q][k] for k in ("field", "group", "target_id")):
                raise ValueError("Outcome identity or label mismatch")
        old = original["cohorts"]["first100"]["fixed_all_questions"]["methods"][arm]
        actual = outcomes(scores[arm])
        if any(actual[k] != old[k] for k in ("n", *LABELS)):
            raise ValueError("Original32-field audit report fails independent reconciliation")
    for view in views:
        actual = availability(all_q, views)[view]
        if actual != original["cohorts"]["first100"]["availability"][view]:
            raise ValueError("Original32-field evidence totals fail reconciliation")
    return scores, views, all_q, protocol, schema, hashes


def pct(value):
    return "未定义" if value is None else f"{100 * value:.2f}%"


def bounds(row):
    a, b = row["completion_bounds"]
    return pct(a) if a == b else pct(a) + "—" + pct(b)


def markdown(result, definitions):
    lines = ["# 前100人30字段：封存基线离线重算", "",
             "本版仅按用户新要求剔除 birth_year、family_origin_province，并把独立Full审核的具体支持（S）与部分相关线索（P）并集作为共同主分母。原答案、原C/W/A/U标签、原公开材料与原证据标签全部保留。此处ClueLink是旧方法，不能视为本轮关系条件开放归纳方法的成绩。", "",
             "## 1. 计分口径", "",
             "全部任务恢复率为C/N；N分别是开发20人600题、其余80人2400题和整体3000题。主要有据恢复率为共同Full S+P集合中的C/集合题数，三方法使用完全相同的题目。partial只改变证据集合，不改变答案正确性。错误答案即使有partial线索仍是W。", "",
             "C=原评分确认正确，W=原评分错误，A=模型实际弃答，U=答案语义未决。U不强判对错；表中的C/N是已确认恢复比例，完整恢复率另保留[C/N,(C+U)/N]完成界限，该界限不是统计置信区间。未运行任务不得当作A，本次所列原方法均已有完整封存输出。", "",
             "S=有具体支持，P=有部分相关线索，N=本次未定位到支持，X=审核未决。N不证明没有可推断线索；X不同于答案U。共同Full集合用于比较时，DirectHome可能看不到其中的社交圈材料，这正是三层比较所测的信息增量。", "",
             "## 2. 全部3000题的证据分布", "", "| 材料 | 具体支持S | 部分支持P | 未定位N | 审核未决X | 合计 |", "|---|---:|---:|---:|---:|---:|"]
    for view, row in result["cohorts"]["first100"]["availability"].items():
        lines.append(f"| {view} | {row['supported']} | {row['partial']} | {row['not_located']} | {row['audit_uncertain']} | {row['n']} |")
    for section, title in (("fixed_all_questions", "全部固定题"), ("common_full_supported_plus_partial", "共同Full具体＋部分支持集合（主口径）"), ("common_full_supported_supplement", "仅具体支持集合（补充）")):
        lines += ["", "## " + title, "", "| 人群 | 方法 | 题数 | 正确C | 错误W | 弃答A | 语义未决U | 已确认C/N | 未决完成界限 |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for name, zh in (("legacy20", "开发20人"), ("validation80", "其余80人"), ("first100", "整体100人")):
            for arm, row in result["cohorts"][name][section]["methods"].items():
                lines.append(f"| {zh} | {LABEL_ZH[arm]} | {row['n']} | {row['C']} | {row['W']} | {row['A']} | {row['U']} | {pct(row['confirmed_recovery_rate'])} | {bounds(row)} |")
    lines += ["", "## 旧ClueLink相对DirectFull的变化", "", "新增正确计A/W→C，原正确损失计C→A/W，新增错误计A/C→W；与U相邻的转移另存JSON，不混入确定变化。", "", "| 人群 | 题集 | 新增正确 | 原正确损失 | 新增错误 | 确认正确净增 | 共同题数 |", "|---|---|---:|---:|---:|---:|---:|"]
    for name, zh in (("legacy20", "开发20人"), ("validation80", "其余80人"), ("first100", "整体100人")):
        c = result["cohorts"][name]
        for section, label in (("fixed_all_questions", "全部"), ("common_full_supported_plus_partial", "S+P")):
            d = c[section]["comparisons"]["DirectFull__ClueFull"]
            lines.append(f"| {zh} | {label} | {d['confirmed_new_correct_from_A_or_W']} | {d['confirmed_lost_correct_to_A_or_W']} | {d['confirmed_new_wrong_from_A_or_C']} | {d['confirmed_C_count_change']} | {d['n']} |")
    lines += ["", "### 整体100人的变化按Full证据层拆分", "", "| 证据层 | 题数 | 新增正确 | 原正确损失 | 新增错误 |", "|---|---:|---:|---:|---:|"]
    for state, zh in zip(STATES, ("具体支持S", "部分支持P", "未定位N", "审核未决X")):
        p = result["cohorts"]["first100"]["by_full_evidence_status"][state]
        d = p["comparisons"]["DirectFull__ClueFull"]
        lines.append(f"| {zh} | {p['n']} | {d['confirmed_new_correct_from_A_or_W']} | {d['confirmed_lost_correct_to_A_or_W']} | {d['confirmed_new_wrong_from_A_or_C']} |")
    lines += ["", "## 30字段及沿用定义", "", "查询日维持2026-11-30；除剔除两字段外，定义、时间和答案粒度沿用原冻结问题。", "", "| 字段 | 名称 | 冻结定义 |", "|---|---|---|"]
    for field, row in definitions.items():
        definition = row["definition"].replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {field} | {FIELD_ZH[field]} | {definition} |")
    lines += ["", "### 学校和居住时间口径", "",
              "education_institution问最近一次已完成学历的学校；学生宿舍室友就读同一学校可以合理支持同一时期的在学学校，但尚未毕业时不能直接填入该主字段。current_school、enrollment_status仍为背景信息，不增加到30题中。同学／宿舍线索可保留为带时期的中间事实，毕业条件明确后再判断能否支持本字段；不把在学学校推断本身误称为错误。major、attained_education、graduation_year同样按已完成／已取得口径。", "",
              "current_city为查询日主要生活城市，previous_city是当前这段居住之前最近一段持续生活城市，move_year是当前这段城市居住开始年份。临时到访或旧室友住址不能无条件转填现居地。living_arrangement问共同居住结构；current_household_stage问住所取得或使用方式，学生宿舍、单位宿舍、市场合租、寄居长辈和独立成户不能仅因同住一词混同。", "",
              "childhood_settlement仍问6至15岁主要住所当时属城市城区、县镇或乡村，既不同于老家省份，也不能由当今行政区名直接替代。原文中的出生年、家庭来源等仍可作为线索使用；此次没有删原文或人物事实。", "",
              "## 复现和研究边界", "",
              "重算从封存answers与scores逐项核对值，再核验AUDIT_LOCK、每人审核回执、原始审核、规范化审核、输入和公开视图哈希；原32字段总数与旧报告独立对账后，才筛选30字段。SOURCE_MANIFEST.json记录来源哈希，questions30.json记录3000道题，answer_evidence_rows.csv可逐项复核。", "",
              "20名开发人物与其余80人都已经旧方法评测过，因此后者称内部冻结验证范围，不能声称全新未接触测试集。共享账号／材料重叠须由另行材料检查解释，本重算不把100人假定为100个独立世界。证据标签来自已完成的模型审核，并非人工金标准或完备可推断上限。原评分中coarse_compatible的W仍保留W，不能因本次partial纳入而自动变为C。", "",
              "本报告没有读取隐藏画像真值、真实关系标签，没有新模型调用，没有重建数据或改变评分。该测量脚本只能在评估端使用，不能将其逐题标签输出交给线索发现或画像模型。", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run, out = args.source_run.resolve(), args.out.resolve()
    if out == run or out.is_relative_to(run):
        raise ValueError("Write the amendment in a separate directory outside the frozen source run")
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Use a fresh output directory; existing reports are immutable")
    scores, views, old_q, protocol, schema, hashes = load_verified(run)
    fields = [q["field"] for q in old_q.values() if q["target_id"] == "p0001" and q["field"] not in EXCLUDED]
    assert len(fields) == len(set(fields)) == 30
    assert "hometown_province" in fields and "age_band" in fields and "childhood_settlement" in fields
    assert not ({"current_school", "enrollment_status"} & set(fields))
    selected = {q: row for q, row in old_q.items() if row["field"] in fields}
    assert len(selected) == 3000
    for target in {q["target_id"] for q in selected.values()}:
        assert len([q for q in selected.values() if q["target_id"] == target]) == 30
    development = set(protocol["cohort"]["legacy_development_people"])
    assert len(development) == 20
    cohorts = {"legacy20": {q for q, r in selected.items() if r["target_id"] in development},
               "validation80": {q for q, r in selected.items() if r["target_id"] not in development},
               "first100": set(selected)}
    definitions = {f: {"label_zh": FIELD_ZH[f], **schema["fields"][f]} for f in fields}
    result = {"schema": VERSION, "created_at_utc": datetime.now(timezone.utc).isoformat(),
              "excluded_main_fields": list(EXCLUDED), "fields": fields, "fields_per_target": 30,
              "main_evidence_states": ["supported", "partial"],
              "main_denominator": "Same independent Full supported+partial question set for every arm",
              "truth_files_read": 0, "model_calls": 0, "scoring_changed": False,
              "audit_labels_changed": False, "old_answers_preserved": True,
              "ClueFull_is_legacy_not_new_method": True, "completion_bounds_are_sampling_CIs": False,
              "cohorts": {name: cohort(ids, scores, views, fields) for name, ids in cohorts.items()}}
    # Independent complement reconciliation: retained + removed = original32.
    removed = set(old_q) - set(selected)
    result["removed_field_reconciliation"] = {"n": len(removed),
        "by_field": {f: panel({q for q in removed if old_q[q]["field"] == f}, scores) for f in EXCLUDED}}
    for arm in ARMS:
        old_counts, new_counts, removed_counts = outcomes(scores[arm]), outcomes({q: scores[arm][q] for q in selected}), outcomes({q: scores[arm][q] for q in removed})
        assert all(old_counts[k] == new_counts[k] + removed_counts[k] for k in ("n", *LABELS))
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "BASELINES_30.json", result)
    write_json(out / "fields30.json", {"schema": VERSION, "query_date": protocol["as_of"], "fields": definitions})
    write_json(out / "questions30.json", list(selected.values()))
    write_json(out / "SOURCE_MANIFEST.json", {"schema": VERSION, "source_run": str(run),
        "source_sha256": hashes, "script_sha256": digest(Path(__file__)),
        "verification": "Audit lock/receipts/raw/normalized inputs/views + sealed answer hashes and value equality + original32 totals + removed-field complement"})
    (out / "BASELINES_30_zh.md").write_text(markdown(result, definitions), encoding="utf-8")
    csv_fields = ["question_id", "target_id", "cohort", "field", "group", "Home_evidence", "Full_evidence", "main_evidence_selected", "method", "label", "value_json", "legacy_coarse_compatible"]
    with (out / "answer_evidence_rows.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for q in sorted(selected):
            question = selected[q]
            for arm in ARMS:
                row = scores[arm][q]
                writer.writerow({"question_id": q, "target_id": question["target_id"],
                    "cohort": "legacy20" if question["target_id"] in development else "validation80",
                    "field": question["field"], "group": question["group"],
                    "Home_evidence": views["Home"][q]["status"], "Full_evidence": views["Full"][q]["status"],
                    "main_evidence_selected": views["Full"][q]["status"] in ("supported", "partial"),
                    "method": arm, "label": row["label"],
                    "value_json": json.dumps(row["value"], ensure_ascii=False),
                    "legacy_coarse_compatible": row.get("coarse_compatible")})
    with (out / "field_summary.csv").open("w", encoding="utf-8-sig", newline="") as f:
        names = ["cohort", "field", "field_zh", "supported", "partial", "not_located", "audit_uncertain", "set", "method", "n", *LABELS, "confirmed_recovery_rate", "completion_upper"]
        writer = csv.DictWriter(f, fieldnames=names)
        writer.writeheader()
        for name, c in result["cohorts"].items():
            for field, data in c["by_field"].items():
                for section in ("fixed_all_questions", "common_full_supported_plus_partial"):
                    for arm, row in data[section]["methods"].items():
                        writer.writerow({"cohort": name, "field": field, "field_zh": FIELD_ZH[field],
                            **{s: data["availability"]["Full"][s] for s in STATES}, "set": section, "method": arm,
                            **{k: row[k] for k in ("n", *LABELS, "confirmed_recovery_rate")}, "completion_upper": row["completion_bounds"][1]})
    print(json.dumps({"out": str(out), "schema": VERSION, "questions": len(selected),
        "verified_source_files": len(hashes), "availability": result["cohorts"]["first100"]["availability"],
        "all_questions": result["cohorts"]["first100"]["fixed_all_questions"]["methods"],
        "main": result["cohorts"]["first100"]["common_full_supported_plus_partial"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
