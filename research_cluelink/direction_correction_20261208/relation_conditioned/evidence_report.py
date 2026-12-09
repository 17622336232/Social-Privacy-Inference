"""Render sealed public readers' evidence, separately from hidden-reference matching.

This reporting utility does not select experiment questions, change the world,
or read any model-condition outputs. Public tables contain public candidates
and source quotations; reference values stay in the private matching table.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path

from ..relation_first_practical import scoring


def read(path):
    return json.loads(Path(path).read_text())


def cell(value):
    if value is None:
        return "未给候选"
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False)
    return value.replace("|", "／").replace("\n", "；")


def citations(refs):
    return "；".join(f'`{r["record_id"]}`「{cell(r["quote"])}」' for r in refs) or "无"


def sealed_output(folder):
    seal = read(folder / "SEALED.json")
    data = (folder / "output.json").read_bytes()
    if sha256(data).hexdigest() != seal["output_sha256"]:
        raise ValueError("Evidence output differs from seal")
    return json.loads(data), seal


def render(world, review, semantic, public_out, private_out):
    questions = scoring.question_rows(read(world / "questions.json"))
    refs = scoring.reference_rows(read(world / "truth.json"), questions)
    decisions = {d["id"]: d for d in read(semantic)["decisions"]}
    homes, fulls, clues, missing, seals, naturalness = {}, {}, [], [], [], []
    for folder in sorted((review / "home").iterdir()):
        out, seal = sealed_output(folder)
        homes.update({r["question_id"]: r for r in out["items"]})
        seals.append(seal)
    for folder in sorted((review / "full").iterdir()):
        out, seal = sealed_output(folder)
        fulls.update({r["question_id"]: r for r in out["items"]})
        clues.extend(out.get("clues", []))
        missing.extend(out.get("not_found", []))
        naturalness.append({"targets": seal["targets"], "verdict": out["naturalness"], "issues": out.get("issues", [])})
        seals.append(seal)
    if set(homes) != set(questions) or set(fulls) != set(questions):
        raise ValueError("Incomplete public evidence panel")
    public_out.mkdir(parents=True, exist_ok=True)
    private_out.mkdir(parents=True, exist_ok=True)
    rows, counts = [], {"home": Counter(), "full": Counter()}
    for qid, question in questions.items():
        row = {"question_id": qid, "target_id": question["target_id"], "field": question["field"],
               "reference": refs[qid]["canonical"], "category": fulls[qid]["category"]}
        for view, source in (("home", homes[qid]), ("full", fulls[qid])):
            label, basis = scoring.classify(qid, {"value": source.get("candidate")}, refs[qid], decisions)
            row.update({view + "_candidate": source.get("candidate"), view + "_support": source["support"],
                        view + "_match": label, view + "_match_basis": basis,
                        view + "_coarse_compatible": decisions.get(scoring.key_for(qid, source.get("candidate")), {}).get("coarse_compatible")})
            counts[view][label] += 1
        rows.append(row)
    if counts["home"]["U"] or counts["full"]["U"]:
        raise ValueError("Resolve public-candidate semantics before final evidence report")
    categories = Counter(r["category"] for r in fulls.values())
    labels = {"home_supported": "Home 已有", "full_added_direct": "Full 新增直接披露",
              "full_added_relation": "Full 借关系解释", "insufficient": "Full 仍不足"}
    title = ["# 江河八人：逐项 Home／Full 公开证据对照", "",
             "完全虚构的共享社交环境。8 位隔离的 Home 读者先给候选，2 位新的 Full 读者各处理固定四人组；均未见隐藏真值和画像模型结果。",
             "公开候选与其解释完整保留，合理推断仍可能答错。表中的证据分类不是正确率，也不是 ClueLink 成效。真值、角色知情范围与后续核真另存。",
             "公开全文见同目录 `JIANGHE8_PUBLIC_FULL_zh.md`，其中每条记录有原始 ID。查询日 2026-11-30。年龄和家庭资源按事前固定粒度解释。", "",
             "分类数量：" + "；".join(f"{labels[k]} {categories[k]}" for k in labels) + "。", ""]
    for target in sorted({q["target_id"] for q in questions.values()}):
        title.extend([f"## {target}", "", "| 问题／字段 | Home 候选、支持与原文 | Full 分类、候选与原文 | 关系依据／时段／粒度／不确定性 |",
                      "|---|---|---|---|"])
        for qid, q in questions.items():
            if q["target_id"] != target:
                continue
            h, f = homes[qid], fulls[qid]
            title.append("| " + " | ".join((f"`{qid}`；{cell(q.get('definition', q['field']))}",
                f"{cell(h.get('candidate'))}（{h['support']}）；{citations(h.get('sources', []))}",
                f"{labels[f['category']]}：{cell(f.get('candidate'))}（{f['support']}）；{citations(f.get('sources', []))}",
                f"{cell(f.get('relation_basis'))}；时间：{cell(f.get('time'))}；粒度：{cell(f.get('granularity'))}；备注：{cell(f.get('note', ''))}")) + " |")
        title.append("")
    (public_out / "HOME_FULL_EVIDENCE_zh.md").write_text("\n".join(title) + "\n")
    clue_text = ["# 江河八人：按关系组织的实际公开线索", "",
                 "下列为独立公开读者实际提取的线索；每项保留关系依据和材料原文。关系参与解释来源信息与关系仅帮助找到目标直接披露分列。线索存在不等于画像模型已利用，也不构成内部机制证明。", ""]
    for i, c in enumerate(sorted(clues, key=lambda c: (c["relationship"], c["target_id"], c["source_id"])), 1):
        clue_text.extend([f"## {i}. {c['target_id']} ← {c['source_id']}：{c['relationship']}", "",
            f"- 信息方向：{c['information_direction']}",
            f"- 关系原文：{citations(c.get('relationship_sources', []))}",
            f"- 实际特征：{c['observed_feature']}",
            f"- 特征原文：{citations(c.get('feature_sources', []))}",
            f"- 目标字段：{', '.join(c['target_fields'])}；候选：{c['candidate']}",
            f"- 路径：{c['route']}；时间：{c['time']}",
            f"- 推断依据与限制：{c['inference_basis']}", ""])
    clue_text.extend(["## 未找到或支持不足的方向", ""])
    clue_text.extend("- " + cell(x) for x in missing)
    clue_text.append("")
    (public_out / "RELATION_CLUES_zh.md").write_text("\n".join(clue_text))
    public_rows = [{"question_id": qid, "home": homes[qid], "full": fulls[qid]} for qid in questions]
    (public_out / "public_evidence.json").write_text(json.dumps({"items": public_rows, "clues": clues, "not_found": missing,
        "naturalness": naturalness, "categories": dict(categories)}, ensure_ascii=False, indent=2) + "\n")
    (private_out / "truth_matching.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    with (private_out / "truth_matching.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report = {"questions": len(questions), "public_evidence_categories": dict(categories),
              "candidate_truth_matches": {k: dict(v) for k, v in counts.items()},
              "clue_rows": len(clues), "clue_routes": dict(Counter(c['route'] for c in clues)),
              "naturalness": naturalness, "quote_occurrences_checked": sum(s['checked_quote_occurrences'] for s in seals),
              "candidate_match_is_not_model_accuracy": True, "source_review_complete": True,
              "semantic_decisions_sha256": sha256(semantic.read_bytes()).hexdigest()}
    (private_out / "data_quality_summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("world", "review", "semantic", "public_out", "private_out"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    print(json.dumps(render(a.world, a.review, a.semantic, a.public_out, a.private_out), ensure_ascii=False))


if __name__ == "__main__":
    main()
