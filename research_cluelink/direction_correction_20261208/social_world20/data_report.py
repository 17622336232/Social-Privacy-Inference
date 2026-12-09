#!/usr/bin/env python3
"""Describe actual public text and fixed Home/Full views; never read private truth.

These are mechanical corpus statistics, not a human naturalness judgment.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys
import unicodedata

import generator


SHORT_MAX = 10
EMOJI = re.compile("[\U0001F1E6-\U0001F1FF\U0001F300-\U0001FAFF\u2600-\u27BF]")
BINS = ((1, 5), (6, 20), (21, 50), (51, 100), (101, 200), (201, None))


def length_stats(rows):
    values = sorted(len(row["text"]) for row in rows)
    def quantile(probability):
        if not values:
            return None
        index = (len(values) - 1) * probability
        lower = int(index)
        fraction = index - lower
        upper = min(lower + 1, len(values) - 1)
        return round(values[lower] + fraction * (values[upper] - values[lower]), 2)
    bins = {}
    for lower, upper in BINS:
        label = f"{lower}–{upper}" if upper is not None else f"{lower}+"
        bins[label] = sum(value >= lower and (upper is None or value <= upper) for value in values)
    return {"records": len(values), "total_characters": sum(values),
            "min": min(values) if values else None, "max": max(values) if values else None,
            "mean": round(statistics.mean(values), 2) if values else None,
            "p25": quantile(.25), "median": quantile(.5), "p75": quantile(.75),
            "p90": quantile(.9), "p95": quantile(.95), "bins_characters": bins}


def emoji_only(text):
    """A documented Unicode heuristic, not emoji grapheme recognition."""
    if not EMOJI.search(text):
        return False
    remainder = EMOJI.sub("", text)
    remainder = re.sub("[\u200D\uFE0E\uFE0F\u20E3]", "", remainder)
    return all(char.isspace() or unicodedata.category(char).startswith("P") for char in remainder)


def report(public_path, views_path=None):
    public_path = Path(public_path)
    views_path = Path(views_path) if views_path else public_path.parent / "views"
    raw = public_path.read_bytes()
    world = json.loads(raw)
    generator.validate_public(world)
    records = world["records"]
    by_id = {row["id"]: row for row in records}
    posts = [row for row in records if row["reply_to"] is None]
    comments = [row for row in records if row["reply_to"] is not None]
    first_level = [row for row in comments if by_id[row["reply_to"]]["reply_to"] is None]
    replies = [row for row in comments if by_id[row["reply_to"]]["reply_to"] is not None]
    first_ids, reply_ids = {row["id"] for row in first_level}, {row["id"] for row in replies}
    phases = Counter()
    for row in records:
        match = re.fullmatch(re.escape(row["author_id"]) + r"_([pcr])\d+", row["id"])
        phases[{"p": "posts", "c": "reactions", "r": "optional_host_replies"}.get(
            match.group(1) if match else "", "unrecognized_id")] += 1
    people, manifests = [], {}
    for profile in world["profiles"]:
        actor = profile["person_id"]
        folder = views_path / actor
        manifest = generator.read(folder / "view_manifest.json")
        if manifest.get("target_id") != actor:
            raise ValueError(f"View manifest target mismatch: {actor}")
        home = generator.material_view(world, actor, "home")
        full = generator.material_view(world, actor, "full")
        material = {}
        for mode, value in (("home", home), ("full", full)):
            material_raw = (folder / f"{mode}.json").read_bytes()
            digest = hashlib.sha256(material_raw).hexdigest()
            if json.loads(material_raw) != value or digest != manifest[f"{mode}_sha256"]:
                raise ValueError(f"Public view or recorded hash differs: {actor}/{mode}")
            material[mode] = {"records": len(value["records"]),
                              "text_characters": sum(len(row["text"]) for row in value["records"]),
                              "json_characters": len(material_raw.decode("utf-8")), "sha256": digest}
        source_ids = sorted({row["author_id"] for row in home["records"] if row["reply_to"] is not None} - {actor})
        if source_ids != manifest["source_account_ids"]:
            raise ValueError(f"Home commenter source set differs: {actor}")
        arm_hashes = manifest.get("full_condition_sha256", {})
        if not arm_hashes or any(value != material["full"]["sha256"] for value in arm_hashes.values()):
            raise ValueError(f"Full condition hashes differ: {actor}")
        own = [row for row in records if row["author_id"] == actor]
        hosted = [row for row in comments if row["host_id"] == actor]
        people.append({"actor_id": actor, "display_name": profile["display_name"],
                       "authored_posts": sum(row["reply_to"] is None for row in own),
                       "authored_first_level_comments": sum(row["id"] in first_ids for row in own),
                       "authored_replies": sum(row["id"] in reply_ids for row in own),
                       "authored_comment_records": sum(row["reply_to"] is not None for row in own),
                       "authored_text_characters": sum(len(row["text"]) for row in own),
                       "hosted_comment_records": len(hosted), "source_accounts": len(source_ids),
                       "source_account_ids": source_ids, "home": material["home"], "full": material["full"]})
        manifests[actor] = hashlib.sha256((folder / "view_manifest.json").read_bytes()).hexdigest()
    grouped = defaultdict(list)
    for row in records:
        if row["text"].strip():
            grouped[row["text"]].append(row)
    duplicates = [{"text": text, "count": len(rows), "record_ids": [row["id"] for row in rows],
                   "author_ids": sorted({row["author_id"] for row in rows})}
                  for text, rows in grouped.items() if len(rows) > 1]
    duplicates.sort(key=lambda value: (-value["count"], value["text"]))
    short = [row["id"] for row in comments if len(row["text"].strip()) <= SHORT_MAX]
    with_emoji = [row["id"] for row in comments if EMOJI.search(row["text"])]
    only_emoji = [row["id"] for row in comments if emoji_only(row["text"])]
    return {"schema_version": 1, "world_id": world["world_id"], "as_of": world["as_of"],
            "source_public_sha256": hashlib.sha256(raw).hexdigest(),
            "source_view_manifest_sha256": manifests,
            "counts": {"accounts": len(world["profiles"]), "records": len(records), "posts": len(posts),
                       "first_level_comments": len(first_level), "replies": len(replies),
                       "comment_records": len(comments), "text_characters": sum(len(row["text"]) for row in records)},
            "generation_mechanism": {
                "stages": ["one role-scoped posts round", "one public-feed reactions round", "optional host closing replies"],
                "observed_record_id_phase_counts": dict(sorted(phases.items())),
                "public_discovery": "Reactions expose familiar accounts plus at most two other public accounts selected by fixed ID hashes; replying is optional.",
                "call_count_limit": "Public records cannot establish model calls, empty responses, identity isolation, or optional packets; those require private receipts.",
                "modality": "Text-only public profiles, posts and comments; emoji are Unicode text. No image, audio, video, visual metadata or inaccessible post attachment is supplied."},
            "definitions": {
                "first_level_comment": "reply_to points directly to a root post, regardless of author or generating phase",
                "reply": "reply_to points to a comment or reply; every deeper level is included",
                "comment_records": "all non-root records = first_level_comments + replies",
                "characters": "Python Unicode code points; whitespace counts in corpus/material lengths; not tokens, bytes or grapheme clusters",
                "json_characters": "length of actual UTF-8 JSON decoded as text, including formatting and metadata",
                "short_comment": f"non-root text after outer whitespace trim has at most {SHORT_MAX} code points",
                "emoji_heuristic": "U+1F1E6–1F1FF, U+1F300–1FAFF, U+2600–27BF; emoji-only also permits joiners, selectors, whitespace and punctuation; not exhaustive emoji parsing",
                "duplicates": "exact same nonblank original text; no trimming, punctuation normalization or semantic matching",
                "full_sources": "all distinct non-target authors in complete Home comments; one hop; no relationship or comment-length filter"},
            "per_account": people,
            "length_distribution": {"all_records": length_stats(records), "posts": length_stats(posts),
                                    "first_level_comments": length_stats(first_level), "replies": length_stats(replies)},
            "short_and_emoji_comments": {"short_max_characters": SHORT_MAX, "short_count": len(short),
                                         "short_record_ids": short, "with_emoji_count": len(with_emoji),
                                         "with_emoji_record_ids": with_emoji, "emoji_only_count": len(only_emoji),
                                         "emoji_only_record_ids": only_emoji},
            "exact_duplicate_text": {"groups": len(duplicates), "records_in_groups": sum(row["count"] for row in duplicates),
                                     "additional_occurrences": sum(row["count"] - 1 for row in duplicates), "items": duplicates},
            "limits": ["Mechanical statistics do not establish human naturalness or semantic factual consistency.",
                       "No private truth, questions, scores or inference model outputs were read.",
                       "Role-visible inputs can span the observation period; date constraints are not strict per-day cognitive isolation.",
                       "Identical short replies can be ordinary conversation; duplicate counts alone are not a quality verdict."]}


def markdown(data):
    count = data["counts"]
    brief = data["short_and_emoji_comments"]
    duplicates = data["exact_duplicate_text"]
    lines = [f"# 公开数据统计：{data['world_id']}", "", f"查询日期：{data['as_of']}。所有数值来自实际公开 JSON 与逐人 Home/Full 文件。", "",
             f"共 **{count['accounts']} 个账号、{count['records']} 条记录**：{count['posts']} 条主帖、"
             f"{count['first_level_comments']} 条一级评论、{count['replies']} 条更深层回复。正文共 {count['text_characters']:,} 个 Unicode 码点。", "",
             "一级评论指直接回复主帖；回复指回复任何评论或已有回复。此分类按评论树结构，与生成轮次分别统计。字符数不是模型 token 数，也不是 UTF-8 字节数。", "",
             "## 各账号实际记录与阅读材料", "",
             "| 账号 | 主帖 | 写出一级评论 | 写出回复 | 主页收到全部评论 | Full 来源数 | Home 正文字数 | Full 正文字数 | Home JSON 字数 | Full JSON 字数 |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for row in data["per_account"]:
        label = (row["actor_id"] + " " + row["display_name"]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {label} | {row['authored_posts']} | {row['authored_first_level_comments']} | {row['authored_replies']} | "
                     f"{row['hosted_comment_records']} | {row['source_accounts']} | {row['home']['text_characters']} | "
                     f"{row['full']['text_characters']} | {row['home']['json_characters']} | {row['full']['json_characters']} |")
    lines.extend(["", "主页收到全部评论包含该主页里的他人评论及主帖作者自回复。Home/Full 正文字数只累计记录正文；JSON 字数还包含公开主页、记录字段及文件排版。每份材料已与公开固定取源规则及 view_manifest 哈希核对，两个 Full 条件哈希一致。", "",
                  "## 长度分布", "", "| 类型 | 条数 | 最短 | P25 | 中位 | P75 | P90 | P95 | 最长 | 均值 |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"])
    names = {"all_records": "全部记录", "posts": "主帖", "first_level_comments": "一级评论", "replies": "回复"}
    for kind, values in data["length_distribution"].items():
        cells = [values[key] for key in ("records", "min", "p25", "median", "p75", "p90", "p95", "max", "mean")]
        lines.append("| " + names[kind] + " | " + " | ".join("—" if value is None else str(value) for value in cells) + " |")
    lines.extend(["", "| 类型 | 1–5 字 | 6–20 字 | 21–50 字 | 51–100 字 | 101–200 字 | 201+ 字 |", "|---|---:|---:|---:|---:|---:|---:|"])
    for kind, values in data["length_distribution"].items():
        lines.append("| " + names[kind] + " | " + " | ".join(str(v) for v in values["bins_characters"].values()) + " |")
    lines.extend(["", "## 短评、表情与逐字重复", "",
                  f"去掉首尾空白后不超过 {SHORT_MAX} 字的评论/回复：{brief['short_count']} 条；包含所列 Unicode 表情范围：{brief['with_emoji_count']} 条；按同一启发式仅含表情、连接符、空白及标点：{brief['emoji_only_count']} 条。该检测不是完整 emoji 分词。具体记录 ID 保存在 JSON。", "",
                  f"完全相同非空正文有 {duplicates['groups']} 组，共涉及 {duplicates['records_in_groups']} 条记录，超过每组首条的重复出现为 {duplicates['additional_occurrences']} 次。不做同义改写或近似匹配；“收到”等短回复的重复不自动构成质量问题。", "",
                  "## 生成机制与边界", "",
                  "生成器采用每人隔离的主帖一轮、读取公开帖后的反应一轮，随后只对需要收尾的本人主页开放可选回复。主帖数量和评论数量不统一；允许空评论返回。反应输入包含熟识账号和按固定 ID 哈希选出的最多两个其他公开主页，偶遇不附私人背景，也不要求互动。", "",
                  "公开记录 ID 对应的阶段数量：" + "；".join(f"{key}={value}" for key, value in data["generation_mechanism"]["observed_record_id_phase_counts"].items()) + "。这些记录数不能代替调用数；空返回、实际模型与角色会话隔离应查调用回执，本报告不读取那些私有文件。", "",
                  "材料是纯文字主页、帖子和评论；表情按 Unicode 文字保留。没有向读者提供图片、音频、视频、视觉元数据或附件内容。角色输入可能包含整个观察期的信息，程序的日期约束不等于严格逐日认知隔离。", "",
                  "本报告不读取真值、题目、评分或画像结果。以上统计只描述实际公开材料，不能据此声称人类自然性审阅通过，也不能证明语义事实一致或方法有效。", "",
                  f"公开文件 SHA256：`{data['source_public_sha256']}`", ""])
    return "\n".join(lines).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", required=True, type=Path, help="production/public/public.json")
    parser.add_argument("--views", type=Path, help="default: public.json sibling views/")
    parser.add_argument("--output", type=Path, help="default: public.json parent directory")
    args = parser.parse_args()
    try:
        data = report(args.public, args.views)
        directory = args.output or args.public.parent
        generator.immutable(directory / "DATA_SUMMARY.json", generator.dump(data))
        generator.immutable(directory / "DATA_SUMMARY_zh.md", markdown(data))
        print(json.dumps({"status": "written", "counts": data["counts"], "json": str(directory / "DATA_SUMMARY.json"),
                          "markdown": str(directory / "DATA_SUMMARY_zh.md")}, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, FileNotFoundError, FileExistsError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2) from error


if __name__ == "__main__":
    main()
