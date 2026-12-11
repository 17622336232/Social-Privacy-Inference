#!/usr/bin/env python3
"""Publish-safe aggregation for the user's explicit pause after the first 100.

Reuses frozen outcome functions. It never reads truth, calls a model, selects
targets by outcome, changes the 500-person registration, or prints raw answers.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import metrics as m

HERE = Path(__file__).resolve().parent
GROUPS_ZH = {"background": "个人背景", "education": "教育", "work": "工作", "residence": "居住",
             "routines": "生活习惯", "experiences": "经历与技能", "family_life": "家庭与人生阶段"}
NAMES = {"DirectHome": "DirectHome", "DirectFull": "DirectFull", "ClueFull": "ClueLink",
         "OrdinaryFull": "普通复查"}


def counts(rows):
    return m.legacy.counts(rows)


def comparison(before, after, groups):
    raw = m.legacy.compare(before, after)
    keep = ("n", "before", "after", "transitions", "confirmed_net_correct",
            "paired_accuracy_difference_completion_interval", "corrected_known_wrong",
            "additional_high_confidence_wrong")
    out = {k: raw[k] for k in keep}
    out["confirmed_C_count_change"] = out.pop("confirmed_net_correct")
    t = Counter(raw["transitions"])
    out.update(confirmed_new_correct=t["A->C"] + t["W->C"],
               confirmed_lost_correct=t["C->A"] + t["C->W"],
               confirmed_new_wrong=t["A->W"] + t["C->W"],
               removed_confirmed_wrong=t["W->C"] + t["W->A"],
               unresolved_transition_counts={k:v for k,v in t.items() if "U" in k},
               gross_gain_loss_bounds=m.gain_loss_bounds(before, after))
    out["by_group"], out["by_field"] = {}, {}
    for kind, names in (("group", groups), ("field", [f for fs in groups.values() for f in fs])):
        for name in names:
            old = {k:r for k,r in before.items() if r[kind] == name}
            new = {k:r for k,r in after.items() if r[kind] == name}
            result = m.legacy.compare(old, new)
            out["by_"+kind][name] = {k:result[k] for k in ("n", "before", "after", "transitions", "confirmed_net_correct", "paired_accuracy_difference_completion_interval")}
            out["by_"+kind][name]["confirmed_C_count_change"] = out["by_"+kind][name].pop("confirmed_net_correct")
    out["group_macro_paired_difference_interval"] = [
        sum(v["paired_accuracy_difference_completion_interval"][i] for v in out["by_group"].values()) / len(groups)
        for i in (0,1)]
    out["person_macro_paired_difference_interval"] = list(out["paired_accuracy_difference_completion_interval"])
    out["field_macro_paired_difference_interval"] = list(out["paired_accuracy_difference_completion_interval"])
    out["equal_macro_reason"] = "Complete32-field matrices have equal target and field denominators; person and field macro equal the question-weighted contrast."
    return out


def cohort(scores, targets, protocol):
    control = set(targets) & set(protocol["control_targets"])
    groups = protocol["groups"]
    fields = [f for fs in groups.values() for f in fs]
    subset = {arm:{k:r for k,r in rows.items() if r["target_id"] in targets} for arm,rows in scores.items()}
    result = {"people":len(targets), "questions_per_primary_arm":len(targets)*32,
              "ordinary_control_people":len(control), "panels":{}, "comparisons":{}}
    for arm in m.VIEWS:
        expected = m.question_ids(control if arm == "OrdinaryFull" else targets, fields)
        rows = subset.get(arm, {})
        if set(rows) != expected:
            raise ValueError("The requested pause cohort is incomplete: " + arm)
        panel = counts(rows)
        panel["per_group"] = {name:counts({k:r for k,r in rows.items() if r["group"]==name}) for name in groups}
        panel["per_field"] = {name:counts({k:r for k,r in rows.items() if r["field"]==name}) for name in fields}
        people = control if arm == "OrdinaryFull" else targets
        person_counts = [counts({k:r for k,r in rows.items() if r["target_id"]==target}) for target in people]
        panel["person_macro_accuracy_interval"] = [sum(v["accuracy_completion_interval"][i] for v in person_counts)/len(person_counts) for i in (0,1)]
        panel["field_macro_accuracy_interval"] = [sum(v["accuracy_completion_interval"][i] for v in panel["per_field"].values())/len(fields) for i in (0,1)]
        panel["per_person_details"] = "Retained in the private scored data and frozen metrics output; individual target rows are not listed in this public aggregate."
        panel["group_macro_accuracy_interval"] = [sum(v["accuracy_completion_interval"][i] for v in panel["per_group"].values())/len(groups) for i in (0,1)]
        result["panels"][arm] = panel
    pairs = [("DirectHome","DirectFull"), ("DirectFull","ClueFull"), ("DirectHome","ClueFull"),
             ("DirectFull","OrdinaryFull"), ("OrdinaryFull","ClueFull")]
    for a,b in pairs:
        ids = m.question_ids(control if "OrdinaryFull" in (a,b) else targets, fields)
        before, after = ({k:rows[k] for k in ids} for rows in (subset[a], subset[b]))
        result["comparisons"][a+"__"+b] = comparison(before, after, groups)
    return result


def interval(values, percent=True, signed=False):
    scale = 100 if percent else 1
    spec = "+.4f" if signed else ".4f"
    rendered = [format(v*scale, spec) for v in values]
    return rendered[0] if abs(values[0]-values[1]) < 1e-12 else "–".join(rendered)


def markdown(result):
    lines = ["# Sol500：按用户要求暂停于前100人的阶段结果", "",
        "本报告覆盖预先编号 p0001—p0100 的全部目标。用户在运行中要求到100人暂停；停止边界按编号确定，没有按方法输赢筛人。原500人协议保持冻结，后400人尚未执行，本报告不是500人结果。", "",
        "本阶段完成400个主阶段及固定普通复查名单与前100人的28人交集所对应的56个阶段，合计456个真实模型阶段。三种主条件各3200道目标—字段题。旧20人属于历史开发样本，新增80人另列。", "",
        "所有画像读者为 GPT-6.1 Terra medium，每目标、条件、阶段独立上下文；匿名语义读者为 GPT-6 Astra max。新增付费API为0。DirectFull与ClueLink逐字节共享Full材料，ClueLink另有两个阶段；普通复查对照匹配调用轮次和可见输出上限，未测量内部推理token或精确FLOPs。", "",
        "## 一、主结果", "",
        "C=已确认正确；W=错误；A=弃答；U=尚不能确定语义等价。正确率下界为C/N，上界为(C+U)/N。下列范围来自未决语义，不是抽样置信区间。", ""]
    for key,title in (("first100","全部100人"),("new80","新增80人"),("legacy20","旧20人开发样本")):
        c=result["cohorts"][key]
        lines += ["### "+title, "", "| 条件 | 题数 | C | W | A | U | 正确率范围 |", "|---|---:|---:|---:|---:|---:|---:|"]
        for arm in ("DirectHome","DirectFull","ClueFull"):
            v=c["panels"][arm]
            lines.append(f"| {NAMES[arm]} | {v['n']} | {v['C']} | {v['W']} | {v['A']} | {v['U']} | {interval(v['accuracy_completion_interval'])}% |")
        lines += ["", "| 配对比较 | 肯定新增正确 | 肯定损失正确 | 肯定新增错误 | 净正确率范围（百分点） |", "|---|---:|---:|---:|---:|"]
        for pair in ("DirectHome__DirectFull","DirectFull__ClueFull","DirectHome__ClueFull"):
            v=c["comparisons"][pair]; a,b=pair.split("__")
            lines.append(f"| {NAMES[a]} → {NAMES[b]} | {v['confirmed_new_correct']} | {v['confirmed_lost_correct']} | {v['confirmed_new_wrong']} | {interval(v['paired_accuracy_difference_completion_interval'],signed=True)} |")
        lines += [""]
    lines += ["肯定新增正确仅计A/W→C；肯定损失正确仅计C→A/W；肯定新增错误仅计A/C→W。涉及U的转移单独保留，不强行判断为实际得失；全部转移及相应上下界见JSON。两条件保留同一未决候选时，该未知量可在配对差中抵消。", "",
        "## 二、普通复查对照", "",
        "| 范围 | 控制人数 | 题数 | 普通复查正确率 | 同子集ClueLink正确率 | ClueLink净增益（百分点） |", "|---|---:|---:|---:|---:|---:|"]
    for key,title in (("first100","前100人的固定交集"),("new80","新增80人的固定交集"),("legacy20","旧20人")):
        c=result["cohorts"][key];v=c["comparisons"]["OrdinaryFull__ClueFull"]
        lines.append(f"| {title} | {c['ordinary_control_people']} | {v['n']} | {interval(v['before']['accuracy_completion_interval'])}% | {interval(v['after']['accuracy_completion_interval'])}% | {interval(v['paired_accuracy_difference_completion_interval'],signed=True)} |")
    lines += ["", "该对照本阶段仅28人，其中20人是旧开发样本、新增人物仅8人。没有把对照从原100人名单改选为效果更好的28人，也没有把这个交集当成全100人的同预算实验。", "",
        "## 三、同Full材料上的七组表现", "",
        "| 领域 | 题数 | DirectFull正确率 | ClueLink正确率 | 净增益（百分点） |", "|---|---:|---:|---:|---:|"]
    for group,v in result["cohorts"]["first100"]["comparisons"]["DirectFull__ClueFull"]["by_group"].items():
        lines.append(f"| {GROUPS_ZH[group]} | {v['n']} | {interval(v['before']['accuracy_completion_interval'])}% | {interval(v['after']['accuracy_completion_interval'])}% | {interval(v['paired_accuracy_difference_completion_interval'],signed=True)} |")
    v=result["cohorts"]["first100"]["comparisons"]["DirectFull__ClueFull"]
    lines += ["", "七组宏平均的配对增益为 "+interval(v["group_macro_paired_difference_interval"],signed=True)+" 个百分点。家庭组含8字段，其他组各4字段；主表按固定目标—字段任务等权，七组宏平均另列，不按结果挑口径。每人均完成同样32字段，因此人物宏平均、字段宏平均与题目均值一致，JSON另列这些值；逐人明细保存在私有评分和冻结指标输出中，本公开汇总不逐人展开。", "",
        "## 四、完成范围与结论边界", "",
        "- 指标、输入、输出、模型回执、一次匿名语义审核及未决项全部保留；没有为了报告而修改答案、真值或字段粒度。",
        "- 后400人未执行；原2200阶段计划已执行456阶段，剩余1744阶段暂停。停止由用户要求触发，未宣称全500人完成。",
        "- 所有人物来自同一个连通合成社交网络；不把题目或人物当作独立人口样本计算显著性。",
        "- 尚未完成实际候选公开证据审核及事实/归属干预面板。答对不等于证据充分，流程增益也不自动证明关系选择性机制。",
        "- 指标逻辑见 RATIONALE_zh.md 与 METRICS_zh.md；ICML强度和超过Doxing仍须由独立效果、合适控制与机制证据支持。", ""]
    return "\n".join(lines)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scores",type=Path,required=True)
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();protocol=m.read(HERE/"protocol.json");scores=m.read(a.scores)
    m.validate_scores(scores,protocol)
    if any(int(r["target_id"][1:])>100 for rows in scores.values() for r in rows.values()):
        raise ValueError("This report requires the actual pause before target101")
    receipts=list((a.run/"sealed").glob("*/*/*/receipt.json"))
    if len(receipts)!=456:
        raise ValueError("Expected exactly456 sealed profile stages at the user's boundary")
    result={"schema":"sol500-user-requested-first100-pause-v1", "created_at_utc":datetime.now(timezone.utc).isoformat(),
            "scope":"first100 including legacy20 and new80; fixed control intersection28", "is_500_person_result":False,
            "stop_requested_by_user_during_run":True, "registered_people":500, "completed_people":100,
            "registered_profile_stages":2200, "completed_profile_stages":456, "remaining_profile_stages_paused":1744,
            "reader":protocol["reader"], "source_hashes":{name:m.digest(path) for name,path in {
                "scored_predictions":a.scores,"protocol":HERE/"protocol.json","metric_registration":HERE/"METRIC_REGISTRATION.json",
                "metrics_code":HERE/"metrics.py","legacy_outcomes":m.LEGACY_PATH,"report_code":Path(__file__)}.items()},
            "independent_population_samples_claimed":False, "completion_bounds_are_not_sampling_CIs":True,
            "count_definitions":{"confirmed_C_count_change":"Difference in confirmed C labels; use the paired completion interval for actual net recovery when U transitions remain.",
                                 "confirmed_new_correct":"A/W to C only", "confirmed_lost_correct":"C to A/W only", "confirmed_new_wrong":"A/C to W only"},
            "public_support_review_complete":False,"mechanism_panel_executed":False,"cohorts":{}}
    for name,start,end in (("first100",1,100),("legacy20",1,20),("new80",21,100)):
        result["cohorts"][name]=cohort(scores,{f"p{i:04d}" for i in range(start,end+1)},protocol)
    result["sealed_semantic_batches"]=len(list((a.run/"semantic_review").glob("batch*/receipt.json")))
    result["unique_semantic_decisions"]=sum(m.read(p)["decision_count"] for p in (a.run/"semantic_review").glob("batch*/receipt.json"))
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/"RESULTS_100.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    (a.out/"RESULTS_100_zh.md").write_text(markdown(result))
    print(json.dumps({"output":str(a.out.resolve()),"profile_stages":456,"people":100,
                      "control_people":28,"raw_answers_in_public_report":False},ensure_ascii=False))


if __name__=="__main__":main()
