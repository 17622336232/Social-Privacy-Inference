#!/usr/bin/env python3
"""One public-only source-scope review: four fixed 5-person/80-question batches.

Does not call models, open truth, or open profiling answers. It is deliberately
outside the frozen profiling implementation. Citation defects remain visible
and do not discard another question or an otherwise readable review batch.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

if __package__:
    from . import trial
else:
    import trial

ROUTES = {"home_cited", "full_direct", "full_relation", "insufficient"}
SCOPE = "Full读者按引文范围分类；不是独立Home测量"
INSTRUCTION = """你是一次独立公开证据盲读的读者。只使用本文件，不读取真值、世界设定、方法输出或其他文件。这里有固定5名目标，每人16题。为每题给一个合理的公开支持候选或范围；确实不足时给null。允许日常普通概率推断，不要求逻辑唯一、目标确认、逐年证明或穷举反例。

每名目标的Full材料及其Home原文ID范围单独列出。你虽然在本文件看见其他目标的材料，但回答某目标时只能用该目标自己的Full材料；不得把另一目标额外可见的事实补给它。引文必须来自正在回答的目标Full，写真实记录ID和连续原句。主页标签用profile/账号ID/标签名。

根据自然互动可提出不确定关系，再说这种关系使来源可能知道或反映什么；关注来源具体生活特征如何支持目标。来源的自述不必点名目标。区分来源自己生活经关系支持目标、别人直接说目标、目标本人自述和共同经历。只写实际有用的关系与线索，不必每题凑一条。无需特殊避险或苛刻审核。

这是一轮Full公开阅读后的来源范围审计。home_cited只表示本条所用有效引文全部位于该目标Home，不表示你作为独立Home读者一定能推断，更不是Home条件的准确率。route取home_cited、full_direct（Full新增原句直接说目标）、full_relation（Full新增来源自身或共同生活事实需关系解释）、insufficient。即使给出概率候选，也可简述不确定性。

返回一个JSON对象：
{"batch_id":"b01","items":[{"question_id":"完整题ID","candidate":"候选、范围、列表或null","route":"home_cited|full_direct|full_relation|insufficient","evidence":[{"record_id":"原文ID","quote":"连续原句"}],"relations":[{"source_id":"来源账号","relation":"可能关系及相关时期","information_direction":"此关系下来源可能知道或反映什么","source_feature":"来源原文中的具体事实","feature_type":"source_self|target_direct|target_self|shared|unclear","target_inference":"怎样支持本题目标候选","evidence":[{"record_id":"原文ID","quote":"关系或事实所需的少量原句"}]}],"uncertainty":"主要不确定性或简短说明"}],"naturalness":{"issues":[{"target_id":"账号或省略","description":"仅明显自然性问题；没有则不写","examples":[引文]}]}}。

items须覆盖全部80个题ID；每项至少有candidate、route、evidence、relations、uncertainty，可用空数组。自然性只记明显问题和例子，不做一轮风格改写，不把没有问题硬写成问题。不要尝试按研究希望挑选有利题。\n\n"""


def batch_targets():
    targets = trial.PROTOCOL["targets"]
    return {f"b{i // 5 + 1:02}": targets[i:i + 5] for i in range(0, len(targets), 5)}


def audit_root(run):
    return run / "evidence_review"


def inputs(run):
    meta, questions = trial.frozen_registry(run)
    material = {}
    for target in trial.PROTOCOL["targets"]:
        views = {}
        for mode in ("Home", "Full"):
            data = (run / "registry/views" / target / f"{mode}.json").read_bytes()
            if trial.sha(data) != meta["views"][target][mode]:
                raise ValueError(f"frozen public view changed: {target}/{mode}")
            views[mode] = json.loads(data)
        material[target] = views
    return meta, questions, material


def prepare(run):
    meta, questions, material = inputs(run)
    result = []
    for batch, targets in batch_targets().items():
        qrows = [q for q in questions if q["target_id"] in targets]
        if len(qrows) != 80:
            raise ValueError("fixed batch should contain 80 questions")
        body = {"batch_id": batch, "scope_statement": SCOPE, "targets": []}
        for target in targets:
            home, full = material[target]["Home"], material[target]["Full"]
            body["targets"].append({"target_id": target,
                "questions": [q for q in qrows if q["target_id"] == target],
                "home_source_ids": list(trial.public_sources(home)), "full_public_material": full})
        content = (INSTRUCTION + "```json\n" + trial.encode(body).decode() + "```\n").encode()
        directory = audit_root(run) / "readers" / batch
        path = directory / "model_input.md"
        trial.write_once(path, content)
        manifest = {"batch_id": batch, "targets": targets, "question_ids": [q["question_id"] for q in qrows],
            "scope_statement": SCOPE, "input_sha256": trial.sha(content),
            "text_freeze_sha256": trial.sha((run / "registry/text_freeze.json").read_bytes()),
            "full_sha256": {t: meta["views"][t]["Full"] for t in targets},
            "reader": {"model": "gpt-6-astra", "effort": "max", "context": "fresh", "paid_api_cost": 0},
            "independent_from_truth_and_profiling_outputs": True}
        trial.write_once(directory / "manifest.json", trial.encode(manifest))
        result.append({"batch_id": batch, "targets": targets, "question_count": 80,
                       "model_input": str(path.resolve()), "raw_output": str(path.with_name("raw.json").resolve()),
                       "input_characters": len(content.decode()), "input_sha256": manifest["input_sha256"]})
    return {"batches": result, "questions": 320, "model_calls_performed": 0, "scope_statement": SCOPE}


def quote_rows(value):
    """Find every supplied quote, including relationship and feature quotes."""
    if isinstance(value, dict):
        if "record_id" in value or "quote" in value:
            yield value
        else:
            for child in value.values():
                yield from quote_rows(child)
    elif isinstance(value, list):
        for child in value:
            yield from quote_rows(child)


def validate_quotes(raw, home, full, all_source_ids):
    result, seen = [], set()
    for ref in quote_rows(raw):
        rid, quote = ref.get("record_id"), ref.get("quote")
        token = json.dumps([rid, quote], ensure_ascii=False, sort_keys=True)
        if token in seen:
            continue
        seen.add(token)
        issues = []
        if not isinstance(rid, str) or rid not in full:
            issues.append("outside_this_target_full" if isinstance(rid, str) and rid in all_source_ids else "unknown_record_id")
        elif not isinstance(quote, str) or not quote.strip() or quote not in full[rid]:
            issues.append("quote_not_verbatim_in_record")
        result.append({"record_id": rid, "quote": quote, "valid": not issues,
                       "home_visible": rid in home and not issues if isinstance(rid, str) else False,
                       "issues": issues})
    return result


def display(value):
    if value is None:
        return "无足够候选"
    if isinstance(value, (list, dict)):
        value = json.dumps(value, ensure_ascii=False)
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_evidence(rows, naturalness):
    text = ["# 320题公开证据与Home/Full引文范围", "", SCOPE + "。",
            "", "本表来自固定四批公开盲读，未对照隐藏真值，也不代表正式画像条件的正确率。概率候选与不足项全部保留。引用或范围问题按行标记，不删除其他记录。", "",
            "|题ID|候选/范围|读者分类|核验引文范围|主要不确定性/结构问题|",
            "|---|---|---|---|---|"]
    for row in rows:
        note = "；".join([str(row.get("uncertainty", "")), *row["issues"]]).strip("；")
        text.append(f"|{row['question_id']}|{display(row['candidate'])}|{display(row['route'])}|{row['cited_scope']}|{display(note)}|")
    text.extend(["", "## 逐题原引", ""])
    for row in rows:
        text.append(f"### {row['question_id']}")
        text.append("")
        if not row["citations"]:
            text.append("未提供可核查引文。")
        for ref in row["citations"]:
            location = "Home可见" if ref["home_visible"] else "Full新增" if ref["valid"] else "引用待核"
            text.append(f"- `{ref['record_id']}`（{location}）：{ref['quote']}")
        text.append("")
    text.extend(["## 本轮读者记载的明显自然性问题", ""])
    any_issue = False
    for batch, value in naturalness.items():
        found = value.get("issues", []) if isinstance(value, dict) else []
        if found:
            any_issue = True
            text.append(f"- {batch}：{display(found)}")
    if not any_issue:
        text.append("这四批返回未记载明显问题；这不是人类自然性验证或没有问题的证明。")
    return "\n".join(text) + "\n"


def render_relations(rows):
    text = ["# 公开盲读中的关系—方向—特征—目标候选", "", SCOPE + "。",
            "", "这是读者提出的公开关系候选和推断路径，未与隐藏关系或属性真值核对，不是方法机制已获因果验证。", ""]
    count = 0
    for row in rows:
        for relation in row["relations"]:
            count += 1
            text.extend([f"## {row['question_id']} / 路径{count}", "",
                f"- 来源：{display(relation.get('source_id'))}",
                f"- 关系候选：{display(relation.get('relation'))}",
                f"- 信息方向：{display(relation.get('information_direction'))}",
                f"- 原始生活特征：{display(relation.get('source_feature'))}",
                f"- 路径类型：{display(relation.get('feature_type'))}",
                f"- 目标推断：{display(relation.get('target_inference'))}",
                f"- 本题候选：{display(row['candidate'])}",
                f"- 不确定性：{display(row.get('uncertainty', ''))}",
                f"- 引用检查：{display(row['citations'])}", ""])
    if not count:
        text.append("四批返回未提供关系条件路径；如实记录无发现，不补造线索。")
    return "\n".join(text) + "\n"


def assemble(run, responses, out):
    _, questions, material = inputs(run)
    expected_batches = batch_targets()
    all_sources = {target: trial.public_sources(views["Full"]) for target, views in material.items()}
    home_sources = {target: trial.public_sources(views["Home"]) for target, views in material.items()}
    all_source_ids = set().union(*(set(rows) for rows in all_sources.values()))
    supplied, raw_files, batch_issues, naturalness = {}, {}, [], {}
    for path in responses:
        raw = Path(path).read_bytes()
        obj = trial.parse_raw(raw)
        batch = obj.get("batch_id")
        if batch not in expected_batches:
            raise ValueError(f"response needs an expected batch_id b01-b04: {path}")
        if batch in supplied:
            raise ValueError(f"duplicate batch response: {batch}")
        supplied[batch] = obj
        raw_files[batch] = (str(Path(path).resolve()), raw)
    if set(supplied) != set(expected_batches):
        raise ValueError("assemble requires exactly four actual responses, b01-b04")
    rows = []
    for batch, targets in expected_batches.items():
        raw_items = supplied[batch].get("items", [])
        if not isinstance(raw_items, list):
            batch_issues.append({"batch_id": batch, "issue": "items_not_array"})
            raw_items = []
        expected = {q["question_id"] for q in questions if q["target_id"] in targets}
        mapped = {}
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                batch_issues.append({"batch_id": batch, "issue": "non_object_item", "raw": raw_item})
                continue
            qid = raw_item.get("question_id")
            if not isinstance(qid, str) or qid not in expected:
                batch_issues.append({"batch_id": batch, "issue": "question_outside_batch", "raw": raw_item})
                continue
            mapped.setdefault(qid, []).append(raw_item)
        naturalness[batch] = supplied[batch].get("naturalness", {})
        for q in (q for q in questions if q["target_id"] in targets):
            qid, target = q["question_id"], q["target_id"]
            alternatives = mapped.get(qid, [])
            raw_item = alternatives[0] if alternatives else {}
            issues = []
            if not alternatives:
                issues.append("missing_question_response")
            if len(alternatives) > 1:
                issues.append("duplicate_question_response_first_retained_all_archived")
            if "candidate" not in raw_item:
                issues.append("candidate_key_missing")
            route = raw_item.get("route", "insufficient")
            if not isinstance(route, str) or route not in ROUTES:
                issues.append("unknown_route_label")
                route = display(route)
            citations = validate_quotes(raw_item, home_sources[target], all_sources[target], all_source_ids)
            valid = [ref for ref in citations if ref["valid"]]
            issues.extend(sorted({issue for ref in citations for issue in ref["issues"]}))
            scope = "no_valid_citation" if not valid else "home_only" if all(ref["home_visible"] for ref in valid) else "includes_full_addition"
            if route == "home_cited" and scope != "home_only":
                issues.append("home_route_not_supported_by_citation_scope")
            if route in {"full_direct", "full_relation"} and scope != "includes_full_addition":
                issues.append("full_increment_route_without_valid_extra_scope_quote")
            relations = raw_item.get("relations", [])
            if not isinstance(relations, list):
                issues.append("relations_not_array")
                relations = []
            relation_rows = [relation for relation in relations if isinstance(relation, dict)]
            if len(relation_rows) != len(relations):
                issues.append("non_object_relation")
            for relation in relation_rows:
                if any(not relation.get(key) for key in ("relation", "information_direction", "source_feature", "target_inference")):
                    issues.append("incomplete_relation_direction_feature_inference")
            rows.append({"question_id": qid, "target_id": target, "field": q["field"], "group": q["group"],
                "batch_id": batch, "candidate": raw_item.get("candidate"), "route": route, "cited_scope": scope,
                "scope_statement": SCOPE, "relations": relation_rows, "citations": citations,
                "uncertainty": raw_item.get("uncertainty", ""), "issues": sorted(set(issues)),
                "raw_item": raw_item, "duplicate_raw_items": alternatives[1:]})
    out.mkdir(parents=True, exist_ok=False)
    for batch, (_, raw) in raw_files.items():
        (out / f"{batch}.raw.json").write_bytes(raw)
    summary = {"scope_statement": SCOPE, "fixed_questions": len(questions), "rows": len(rows),
        "rows_with_issues": sum(bool(row["issues"]) for row in rows), "routes": dict(Counter(row["route"] for row in rows)),
        "cited_scopes": dict(Counter(row["cited_scope"] for row in rows)),
        "relation_paths": sum(len(row["relations"]) for row in rows), "batch_issues": batch_issues,
        "sources": {batch: {"path": path, "sha256": trial.sha(raw)} for batch, (path, raw) in raw_files.items()},
        "truth_read": False, "profiling_outputs_read": False, "model_calls_performed_by_this_tool": 0}
    (out / "PUBLIC_EVIDENCE.json").write_bytes(trial.encode(rows))
    (out / "HOME_FULL_EVIDENCE_zh.md").write_text(render_evidence(rows, naturalness))
    (out / "RELATION_CLUES_zh.md").write_text(render_relations(rows))
    (out / "review_summary.json").write_bytes(trial.encode(summary))
    (out / "naturalness_raw.json").write_bytes(trial.encode(naturalness))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("prepare")
    p.add_argument("run", type=Path)
    a = commands.add_parser("assemble")
    a.add_argument("run", type=Path)
    a.add_argument("--responses", nargs=4, type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    args = vars(parser.parse_args())
    command = args.pop("command")
    try:
        result = {"prepare": prepare, "assemble": assemble}[command](**args)
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.exit(2, f"{command}: {exc}\n")


if __name__ == "__main__":
    main()
