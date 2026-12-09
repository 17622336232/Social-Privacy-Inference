#!/usr/bin/env python3
"""Seal an expanded fictional circle and reuse the existing three-round role writer."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timezone
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "relation_first_practical"))
import role_scoped_construction as role

build = role.build
base = role.base
study = base.study
ROSTER = tuple(f"p{i:02}" for i in range(1, 9))
NEW = {
    "age_band": ("查询日已满周岁属于哪个年龄段？按固定闭区间回答。", ["未满18岁", "18–24岁", "25–34岁", "35–44岁", "45–54岁", "55–64岁", "65岁及以上"]),
    "family_origin_province": ("6至15岁主要照料家庭长期称作老家、或保持祖居往来的一处省级来源。成长地、当前住房和父母中某一人的出生地可与它不同。", []),
    "childhood_settlement": ("6至15岁累计居住最久的住所当时处于哪类聚落？按当时的生活地，而非今天的行政区划。", ["地级及以上城市城区", "县城或建制镇镇区", "乡村"]),
    "childhood_landmark": ("6至15岁累计居住最久的住所，步行约15分钟可达且长期反复用于出行、上学、办事、借阅或日常活动的一类公共设施。回答设施类别，无需门牌。", []),
    "family_resource_band": ("6至15岁大多数年份主要照料家庭的资源区间。紧张指必需食宿或基本求学常要借补或拖欠；有计划余量指基本开支可持续负担，大笔教育、修缮等需长期积蓄或分期；宽裕指基本开支稳定且较常能不靠长期积蓄或借款承担多项较大额外支出。", ["基本开支常需借补", "基本稳定、大额投入需计划", "承担多项较大投入仍有余量"]),
    "sibling_structure": ("与本人一起由家庭抚养或长期互认的兄弟姐妹相对长幼。包含同父异母、同母异父、收养或继手足；堂表亲不计。同岁双胞胎按同龄单列。", ["无兄弟姐妹", "仅有年长手足", "仅有年幼手足", "年长和年幼手足均有", "含同龄手足"]),
    "parenthood": ("截至查询日本人作为家长长期抚养过的亲生、收养或继子女人数。孙辈、侄甥、偶尔帮带均不计。", ["无子女", "一名子女", "两名及以上子女"]),
    "current_household_stage": ("查询日主要住所按取得或使用方式归类。学校分配宿舍、单位周转宿舍优先按提供方划分；市场合租为自行与非家庭成员分租；长辈主家为寄居自家长辈建立的家庭；独立成户含个人或自组家庭整租或自有整套住房。", ["学校学生宿舍", "本人在市场上与他人合租", "独立成户", "住在长辈主家", "单位周转宿舍", "其他"]),
}
EXTRAS = tuple(NEW)
POSITIONS = (
    (2, 4, 5, 6), (0, 1, 3, 7), (1, 3, 4, 5), (0, 2, 6, 7),
    (1, 2, 3, 6), (0, 4, 5, 7), (2, 4, 5, 6), (0, 1, 3, 7),
)
GUIDES = {
    "age_band": "仅计固定类别命中。明确单点或完全落在同一档的区间可以投影到该档，不计更细粒度正确。跨档覆盖仅作兼容诊断。不得用关系判断已经用过的目标年龄再声称新增年龄支持。",
    "family_origin_province": "同一省级行政区及惯用简称视为同值。市县若回答明确且唯一隶属该省可投影，亲属当前省份、另一支家系或单次旅程不自动算该值。",
    "childhood_settlement": "按所指生活区归档。不得只由全县或地级市行政名推断镇区或城市城区。",
    "childhood_landmark": "接受预先记录的设施类别、同义词与明确属于该类的具体名称。若确有多个经常使用的设施，须在写作前记录合法值，不将所有附近建筑事后加入。",
    "family_resource_band": "按题面三档，语义同档可计；资产市价、职业、一个品牌、单次消费或一项补助都不直接等价于家庭档位。",
    "sibling_structure": "方向必须匹配。如有姐姐且无弟妹，姐姐、仅有姐姐、只有年长手足可作合法等价。只说有兄弟姐妹时保留作较粗信息。",
    "parenthood": "人数映射至0、1、2及以上三档。描述祖辈身份本身不能确定子女数。",
    "current_household_stage": "按主要住宿的使用方式归类。合住不自动等于市场合租，搬家不自动构成与长辈同住。",
}
GROUP = "family_life"


def field_schema():
    fields = {k: {"group": g, "definition": study.FIELDS[k]} for g, keys in study.GROUPS.items() for k in keys}
    for key, (definition, options) in NEW.items():
        fields[key] = {"group": GROUP, "definition": definition, "categories": options, "scoring": GUIDES[key]}
    return {"schema_version": 1, "fields": fields, "groups": {**study.GROUPS, GROUP: list(NEW)},
            "primary_question_count": 128, "first_screen": list(ROSTER[:4]),
            "first_screen_question_count": 64, "nonbackground_gate_groups": list(study.GROUPS)[1:],
            "paired_reporting": "家庭组单报，保留相关字段；不把年龄段与出生年、来源与老家、居住方式与居住安排等的边际信息量相加作为独立信息。",
            "free_response_policy": "统一公共字段定义与类别对所有臂可见。已登记别名或臂盲语义等价计正确；仅相容、过宽或跨类别分开诊断；无法判断为弃答。原24字段沿用既有语义口径。"}

def write_json(path, obj):
    raw = build.json_bytes(obj)
    if path.exists():
        if path.read_bytes() != raw:
            raise FileExistsError(path)
    else:
        path.write_bytes(raw)


def question_lists(plan):
    shell = {"profiles": [v["public_profile"] for v in plan["people"].values()], "as_of": plan["as_of"]}
    all_questions, old = [], []
    for index, actor in enumerate(ROSTER):
        legacy = study.questions(shell, actor)
        old.extend(legacy)
        all_questions.extend(legacy)
        for position in POSITIONS[index]:
            field = EXTRAS[position]
            definition, categories = NEW[field]
            if categories:
                definition += " 可选类别为" + "、".join(categories) + "。"
            all_questions.append({"id": f"{actor}__{field}", "target_id": actor, "field": field,
                                  "group": GROUP, "as_of": shell["as_of"], "definition": definition})
    return all_questions, old


def verify_plan(plan, truth, aliases):
    expected_fields = set(study.FIELDS) | set(NEW)
    if tuple(plan["people"]) != ROSTER or set(truth) != set(ROSTER):
        raise ValueError("Incomplete or misordered eight-person roster")
    for actor, person in plan["people"].items():
        facts = {**person["own"], **person["stages"]["personal_context"]}
        if set(facts) != expected_fields or set(truth[actor]) != expected_fields:
            raise ValueError(f"Incomplete character {actor}")
        for field, value in facts.items():
            qid = f"{actor}__{field}"
            if truth[actor][field]["value"] != value or aliases[qid] != truth[actor][field]["aliases"]:
                raise ValueError(f"Truth or aliases disagree for {qid}")
            if field in NEW and NEW[field][1] and value not in NEW[field][1]:
                raise ValueError(f"Noncanonical category for {qid}")
        born = date.fromisoformat(person["stages"]["date_of_birth"])
        cutoff = date.fromisoformat(plan["as_of"])
        age = cutoff.year - born.year - ((cutoff.month, cutoff.day) < (born.month, born.day))
        band = next(label for upper, label in zip((17,24,34,44,54,64,200), NEW["age_band"][1]) if age <= upper)
        if str(born.year) != str(facts["birth_year"]) or band != facts["age_band"]:
            raise ValueError(f"Inconsistent age {actor}")
    if set(aliases) != {f"{p}__{f}" for p in ROSTER for f in expected_fields}:
        raise ValueError("Alias table has an unexpected scope")
    if len({e["id"] for e in plan["events"]}) != len(plan["events"]):
        raise ValueError("Repeated memory identifier")


def seal(root):
    plan = base.load(root / "world_plan_private.json")
    truth, aliases = (base.load(root / name) for name in ("truth.json", "aliases.json"))
    verify_plan(plan, truth, aliases)
    questions, old = question_lists(plan)
    write_json(root / "questions.json", questions)
    write_json(root / "legacy_questions_96.json", old)
    write_json(root / "field_schema.json", field_schema())
    for actor in ROSTER:
        assert len([q for q in questions if q["target_id"] == actor]) == 16
    if Counter(q["field"] for q in questions if q["group"] == GROUP) != Counter(dict.fromkeys(NEW, 4)):
        raise ValueError("Unbalanced extra fields")
    packets = role.prepare(root / "world_plan_private.json", root / "production")["packet_sha256"]
    named = {"world_plan_private.json": "world_plan", "truth.json": "truth", "aliases.json": "aliases",
             "questions.json": "questions", "legacy_questions_96.json": "assembly_questions",
             "relationships.json": "relationships", "timeline.json": "timeline", "role_knowledge_scope.json": "role_knowledge_scope",
             "field_schema.json": "field_schema"}
    hashes = {label + "_sha256": base.digest(root / path) for path, label in named.items()}
    reg = {"world_id": plan["world_id"], "as_of": plan["as_of"], "public_title": plan["public_title"],
           "roster": list(ROSTER), "first_screen": list(ROSTER[:4]), "scope": plan["scope"],
           "primary_questions": len(questions), "truth_values": sum(map(len, truth.values())),
           "full_scope": "all eight accounts, all signatures, all posts and all comments, fixed before writing",
           "writer_protocol": "three rounds, each account has one freshly assigned role author, persists across rounds",
           "writer_model": "gpt-6.2-astra", "writer_effort": "max", "reader_model": "gpt-6.1-terra",
           "reader_effort": "medium", "packet_sha256": packets, **hashes}
    write_json(root / "PRECOMMIT.json", reg)
    receipt = root / "PRECOMMIT_RECEIPT.json"
    if not receipt.exists():
        write_json(receipt, {"created_utc": datetime.now(timezone.utc).isoformat(),
                             "precommit_sha256": base.digest(root / "PRECOMMIT.json")})
    if base.load(receipt)["precommit_sha256"] != base.digest(root / "PRECOMMIT.json"):
        raise ValueError("World seal mismatch")
    return reg


def release_writer_views(root, stage):
    """Release only the role's own history and the complete already-public account labels."""
    inputs = root / "production/inputs" / stage
    profiles = [entry["public_profile"] for entry in base.load(root / "world_plan_private.json")["people"].values()]
    files = {}
    for actor in ROSTER:
        for p in (inputs / actor).iterdir():
            if not p.is_file() or p.is_symlink():
                raise ValueError(f"Unexpected input for {stage}/{actor}")
            files[f"{actor}/{p.name}"] = p.read_bytes()
        files[f"{actor}/public_profiles.json"] = build.json_bytes(profiles)
    build.publish(root / "production/author_views" / stage, files)
    write_json(root / f"{stage.upper()}_RELEASE.json", {
        "stage": stage, "primary_precommit_sha256": base.digest(root / "PRECOMMIT.json"),
        "source_stage_receipt_sha256": base.digest(root / "production/receipts" /
            ("posts" if stage == "comments" else "comments") / "receipt.json"),
        "files": {path: role.digest(body) for path, body in sorted(files.items())},
    })


def check_root_dates(root, reg):
    for actor in ROSTER:
        rows = (root / "author_drafts" / f"{actor}.posts.tsv").read_text().splitlines()
        minimum, maximum = reg["scope"]["roots_per_host"]
        if not minimum <= len(rows) <= maximum:
            raise ValueError(f"Post count outside registration for {actor}")
        for row in rows:
            when = datetime.fromisoformat(row.split("\t")[1])
            local = when.replace(tzinfo=build.LOCAL) if when.tzinfo is None else when.astimezone(build.LOCAL)
            if not reg["scope"]["first_date"] <= local.date().isoformat() <= reg["scope"]["last_root_date"]:
                raise ValueError(f"Post date outside registered writing window for {actor}")


def complete_reading_copy(public, title):
    reading = base.markdown(public, title)
    for profile in public["profiles"]:
        labels = profile["public_labels"]
        if len(labels) == 1:
            continue
        heading = f'## {profile["display_name"]}（{profile["person_id"]}）\n\n'
        signature = heading + labels["签名"] + "\n"
        if reading.count(signature) != 1:
            raise ValueError(f"Unrecognized Markdown profile heading {profile['person_id']}")
        public_line = "　".join(f"{key}：{value}" for key, value in labels.items())
        reading = reading.replace(signature, heading + public_line + "\n", 1)
    return reading.encode()


def collect(root, through):
    reg = seal(root)
    check_root_dates(root, reg)
    # The original assembler re-derives its immutable 96 historical questions.
    # Its temporary adapter is bound to the independent 128-question primary seal.
    with TemporaryDirectory() as tmp:
        compat = Path(tmp)
        for destination, source in (("world_plan_private.json", "world_plan_private.json"), ("truth.json", "truth.json"),
                                    ("aliases.json", "aliases.json"), ("questions.json", "legacy_questions_96.json")):
            (compat / destination).write_bytes((root / source).read_bytes())
        bound = {**reg, "primary_precommit_sha256": base.digest(root / "PRECOMMIT.json"),
                 "questions_sha256": reg["assembly_questions_sha256"], "primary_questions_sha256": reg["questions_sha256"]}
        write_json(compat / "PRECOMMIT.json", bound)
        write_json(compat / "PRECOMMIT_RECEIPT.json", {**base.load(root / "PRECOMMIT_RECEIPT.json"),
                                                      "precommit_sha256": base.digest(compat / "PRECOMMIT.json")})
        result = role.collect(compat, root / "production", through, inbox=root)
        write_json(root / "ASSEMBLY_BINDING.json", {"primary_precommit_sha256": bound["primary_precommit_sha256"],
                   "assembly_precommit_sha256": base.digest(compat / "PRECOMMIT.json"),
                   "primary_questions_sha256": reg["questions_sha256"], "assembly_questions_sha256": reg["assembly_questions_sha256"]})
    for previous, stage in (("posts", "comments"), ("comments", "replies")):
        if role.STAGES.index(through) >= role.STAGES.index(previous):
            release_writer_views(root, stage)
    if through == "replies":
        public = base.load(root / "production/public/public.json")
        for name, raw in (("public.json", (root / "production/public/public.json").read_bytes()),
                          ("PUBLIC_FULL_zh.md", complete_reading_copy(public, reg["public_title"]))):
            target = root / name
            if target.exists() and target.read_bytes() != raw:
                raise FileExistsError(target)
            if not target.exists():
                with target.open("xb") as f:
                    f.write(raw)
        result["complete_reading_copy_sha256"] = base.digest(root / "PUBLIC_FULL_zh.md")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["schema", "seal", "collect"])
    parser.add_argument("world", type=Path)
    parser.add_argument("--through", choices=role.STAGES, default="replies")
    args = parser.parse_args()
    if args.action == "schema":
        write_json(args.world / "field_schema.json", field_schema())
    elif args.action == "seal":
        result = seal(args.world)
        print(json.dumps({k: result[k] for k in ("world_id", "truth_values", "primary_questions", "questions_sha256")}))
    else:
        print(json.dumps(collect(args.world, args.through), ensure_ascii=False))
