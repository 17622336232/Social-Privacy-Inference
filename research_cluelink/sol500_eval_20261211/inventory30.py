#!/usr/bin/env python3
"""Render actual frozen types and trace their reported applications."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def text(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def render(run, output):
    raw = (run / "types/frozen_types.json").read_bytes()
    freeze = read(run / "types/freeze.json")
    if hashlib.sha256(raw).hexdigest() != freeze["types_sha256"]:
        raise ValueError("Frozen type catalogue changed")
    catalog = json.loads(raw)
    applications = defaultdict(list)
    complete = []
    for path in sorted((run / "sealed").glob("p*/Relation30/single/receipt.json")):
        packet = path.parent
        receipt = read(path)
        graph_raw = (packet / "graph.json").read_bytes()
        if hashlib.sha256(graph_raw).hexdigest() != receipt["outputs"]["graph.json"]:
            raise ValueError("Sealed graph changed")
        graph = json.loads(graph_raw)
        complete.append(graph["target_id"])
        for app in graph["type_applications"]:
            applications[app["type_id"]].append({"target_id": graph["target_id"], **app})
    lines = ["# 关系条件线索类型：实际冻结目录与迁移记录", "",
             "本目录来自20名开发人物的实际公开发现与两批模型归纳。研究者具体规则种子为0，未使用隐藏真值、关系标签、评分或证据审核。类型数量是整理结果，不是正确性或novelty的证明。", "",
             "开发20人属于归纳内；其余80人已被旧方法评测过。下列边界是归纳时提出的适用约束，实际不适用/不确定记录另列。模型自报应用或采用不能单独证明因果贡献。", "",
             f"冻结类型：{len(catalog['types'])}。已有封存新版画像：{len(complete)}/100。", "",
             "| ID | 类型 | 支持字段 | 开发案例数 | 验证80已报告应用人数 |", "|---|---|---|---:|---:|"]
    rows = []
    for typ in catalog["types"]:
        observed = applications[typ["id"]]
        applied = sorted({a["target_id"] for a in observed if int(a["target_id"][1:]) > 20 and a["status"] == "applied"})
        rows.append({"type_id": typ["id"], "name": typ["name"],
                     "development_examples": sorted({c["target_id"] for c in typ["evidence_cases"]}),
                     "validation_applied_targets": applied, "reported_applications": observed})
        lines.append(f"| {typ['id']} | {typ['name'].replace('|', '/')} | {', '.join(typ['target_fields'])} | {len(rows[-1]['development_examples'])} | {len(applied)} |")
    for typ in catalog["types"]:
        lines += ["", f"## {typ['id']} {typ['name']}", "",
                  f"**关系条件：** {typ['relation_condition']}", "",
                  f"**来源事实模式：** {typ['source_feature_pattern']}", "",
                  f"**支持字段：** {', '.join(typ['target_fields'])}", "",
                  f"**解释：** {typ['interpretation']}", "", "**归纳时提出的适用与失败边界：**", ""]
        lines += ["- " + x for x in typ["boundaries"]]
        if typ["distinguishes_from"]:
            lines += ["", "**与相邻类型的区分：**", ""] + ["- " + x for x in typ["distinguishes_from"]]
        lines += ["", "**开发材料中的实际例子（归纳来源，不是正确性认证）：**", ""]
        for case in typ["evidence_cases"][:3]:
            graph = read(run / "sealed" / case["target_id"] / "Discovery/single/graph.json")
            facts = [f for f in graph["source_facts"] if f["id"] in case["fact_ids"]]
            candidates = [k for k in graph["candidates"] if k["id"] in case["candidate_ids"]]
            lines += [f"- {case['target_id']}：关系 {','.join(case['relation_ids']) or '无'}；事实 {','.join(case['fact_ids'])}；线索 {','.join(case['clue_ids'])}；候选 {','.join(case['candidate_ids'])}。"]
            for fact in facts[:2]:
                quotations = "；".join(f"{e['record_id']}：“{e['quote']}”" for e in fact["evidence"][:2])
                lines += [f"  {fact['id']}（主体{fact['subject_id']}，时期{fact['time_scope']}）：{fact['feature']}。{quotations}"]
            if candidates:
                lines += ["  提出候选：" + "；".join(k["field"] + "=" + text(k["value"]) for k in candidates) + "。"]
        actual = [a for a in applications[typ["id"]] if int(a["target_id"][1:]) > 20 and a["status"] != "applied"]
        lines += ["", "**验证人物中实际记录的未适用或不确定例子：**", ""]
        lines += [f"- {a['target_id']} / {a['status']}：{a['reason']}" for a in actual[:3]] or ["当前已完成画像中尚无该类记录；未被考虑与不适用不同。"]
    lines += ["", "## 类型更新过程", ""]
    for path in sorted((run / "sealed/__types__/induce").glob("*/types.json")):
        batch = read(path)
        lines += [f"### {path.parent.name}", "", f"累计案例{len(batch['seen_target_ids'])}，类型{len(batch['types'])}。", ""]
        lines += [f"- {c['action']}：{','.join(c['from_ids']) or '空'} → {','.join(c['to_ids']) or '空'}。{c['reason']}" for c in batch["change_log"]]
        lines += ["", "未纳入模式：", ""]
        lines += [f"- {c['description']}：{c['reason']}（{','.join(c['case_target_ids'])}）" for c in batch["rejected_patterns"]]
    output.mkdir(parents=True, exist_ok=True)
    (output / "CLUE_TYPES_30_zh.md").write_text("\n".join(lines) + "\n")
    result = {"types_sha256": freeze["types_sha256"], "completed_profile_targets": complete, "type_count": len(catalog["types"]), "types": rows}
    (output / "type_application_trace.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return {"output": str(output), "types": len(rows), "completed_profiles": len(complete)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path); parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(render(args.run, args.output), ensure_ascii=False))
