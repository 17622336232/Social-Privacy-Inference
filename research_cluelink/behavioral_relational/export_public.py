#!/usr/bin/env python3
"""Render complete public fictional circles for reading; never read truth files."""
import argparse
import json
from pathlib import Path


def render(circles):
    lines = ["# 新版社交数据：完整公开原文", "",
             "以下只含虚构账号、公开帖子评论和待回答问题，不含隐藏画像答案。账号没有个人简介。", "",
             "展示顺序与模型材料一致：账号 ID 顺序；各主页帖子从新到旧；每帖回复从早到晚。", ""]
    total_records = 0
    for public in circles:
        assert set(public) == {"circle_id", "actors", "records", "questions"}
        names = {a["id"]: a["name"] for a in public["actors"]}
        assert all(set(a) == {"id", "name"} for a in public["actors"])
        by_id = {r["id"]: r for r in public["records"]}
        lines += ["## " + public["circle_id"], "", "### 待回答问题", "",
                  "| 问题 ID | 目标账号 | 字段 | 查询日期 |", "|---|---|---|---|"]
        for q in public["questions"]:
            lines.append(f"| {q['id']} | {names[q['target_id']]} | {q['definition']} | {q['as_of']} |")
        lines += ["", "### 主页及互动", ""]
        hosted = set()
        last_host = None
        for r in public["records"]:
            if r["host_id"] != last_host:
                last_host = r["host_id"]
                hosted.add(last_host)
                lines += [f"#### {names[last_host]} · {last_host}", ""]
            if r["reply_to"] is None:
                lines += [f"**{r['date']} · {r['id']}**", "", r["text"], ""]
            else:
                parent_name = names[by_id[r["reply_to"]]["author_id"]]
                lines += [f"- **{names[r['author_id']]}** → {parent_name}：{r['text']}  ",
                          f"  `{r['id']}` · 回复 `{r['reply_to']}` · {r['date']}", ""]
            total_records += 1
        only_comments = [a for a in public["actors"] if a["id"] not in hosted]
        if only_comments:
            lines += ["### 本窗口仅参与评论的账号", "",
                      "、".join(f"{a['name']}（{a['id']}）" for a in only_comments), ""]
    lines += [f"本文件完整呈现 {len(circles)} 个圈、{total_records} 条原始记录。", ""]
    return "\n".join(lines), total_records


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public-dir", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    paths = sorted(args.public_dir.glob("*.json"))
    if not paths:
        p.error("No public circle JSON files")
    circles = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    text, count = render(circles)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as f:
        f.write(text)
    print(json.dumps({"output": str(args.output), "circles": len(circles), "records": count}, ensure_ascii=False))


if __name__ == "__main__":
    main()
