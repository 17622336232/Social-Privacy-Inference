"""Reconstruct the public questions and share the frozen reader implementations."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

import jsonschema

from ..direction_correction_20261208.sol500.dataset.verify_public_dataset import verify
from ..sol500_eval_20261211.relation_discovery30_v3 import runner as v3
from ..sol500_eval_20261211.relation_discovery30_v4 import final as v4

engine = v3.inference
legacy = engine.legacy
encode, read, sha = v3.encode, v3.read, v3.sha
HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "direction_correction_20261208/sol500/dataset"
DEMO = HERE / "demo_fixture"
RELEASE_SHA = "2dc55591652da5a1ed4cc5d58505788ead37836b64b470d11f7d7b32f2abc4a0"
EXCLUDED = frozenset(v3.PROTOCOL["scope"]["excluded_fields"])
CARD_KEYS = {"id", "name", "relation_condition", "source_feature_pattern",
             "target_fields", "interpretation", "boundaries", "distinguishes_from"}
ARMS = ("DirectHome", "DirectFull", "ClueLink", "MatchedGeneric")
TARGETS = tuple(legacy.PROTOCOL["targets"])
AS_OF = v3.PROTOCOL["as_of"]
STAGES = {arm: ("answer",) if arm in legacy.SINGLE else ("prep", "final") for arm in ARMS}


def implementation():
    files = ["protocol.py", "experiment.py", "backends.py", "mock.py", "requirements.txt",
             "cue_catalog.json", "../sol500_eval_20261211/relation_discovery30_v4/final.py",
             "../sol500_eval_20261211/relation_discovery30_v1/protocol.json"]
    return {"portable": {name: sha((HERE / name).read_bytes()) for name in files},
            "v3": v3.implementation(), "public_manifest": RELEASE_SHA}


def manifest():
    return v3.decode(v3.verified(DATA / "SHA256SUMS.json", RELEASE_SHA))


def data_file(path):
    return v3.verified(DATA / path, manifest()[path])


def catalogue():
    """Only the eight fields shown to readers. No example or editorial grouping."""
    doc = read(HERE / "cue_catalog.json")
    cards = [{k: v for k, v in row.items() if k in CARD_KEYS} for row in doc["types"]]
    restored = {k: doc[k] for k in ("source_type_sha256", "transformation_note")}
    restored["types"] = cards
    if sha((v3.compact(restored) + "\n").encode()) != v3.SOURCE["compact_cards_sha256"]:
        raise ValueError("public cards do not match the registered v3 compact cards")
    if any(set(c) != CARD_KEYS for c in cards):
        raise ValueError("unexpected card columns")
    v3.validate_cards({"types": cards}, {"types": cards})
    return cards


def public_schema():
    fields = v3.decode(data_file("schema/field_schema.json"))["fields"]
    active = {k: v for k, v in fields.items() if v.get("primary_eligible") is True}
    if len(fields) != 34 or len(active) != 32 or len(active.keys() - EXCLUDED) != 30:
        raise ValueError("wrong 34/32/30 field set")
    return active


def verify_release():
    manifest()
    result = verify(DATA)
    if not result["passed"]:
        raise ValueError("public dataset verification failed: " + str(result))
    legacy.validate_public(v3.decode(data_file("public/public.json")))
    active = public_schema()
    cards = catalogue()
    return {"passed": True, "checksums": result["checksums"], "public": result["public"],
            "views": result["views"], "direct_fields": len(active),
            "analysis_fields": len(active.keys() - EXCLUDED), "cards": len(cards),
            "card_field_links": sum(len(c["target_fields"]) for c in cards)}


def control_targets():
    config = read(v3.HERE.parent / "relation_discovery30_v1/protocol.json")["control_selection"]
    salt = config["salt"]
    ranked = sorted(TARGETS[20:100], key=lambda t: (sha(f"{salt}:{t}".encode()), t))
    return set(ranked[:config["count"]])


def questions(target):
    direct = [{"question_id": target + "__" + key, "target_id": target, "as_of": AS_OF,
               **legacy.public_field(key, info)} for key, info in public_schema().items()]
    main = [{k: v for k, v in q.items() if k in v3.Q_KEYS}
            for q in direct if q["field"] not in EXCLUDED]
    return direct, main


def material(target, mode):
    if target == "demo":
        return encode(legacy.view(read(DEMO / "world.json"), target, mode))
    if target not in TARGETS or mode not in ("Home", "Full"):
        raise ValueError("invalid public view")
    return data_file(f"public/views/{target}/{mode.lower()}.json")


def direct_schema(qs):
    answer = {"type": "object", "required": ["value", "confidence"],
              "additionalProperties": False,
              "properties": {"value": {"type": ["number", "string", "array", "object", "null"]},
                             "confidence": {"type": "number", "minimum": 0, "maximum": 1}}}
    keys = [q["question_id"] for q in qs]
    return {"type": "object", "required": ["target_id", "answers"],
            "additionalProperties": False,
            "properties": {"target_id": {"const": qs[0]["target_id"]},
                           "answers": {"type": "object", "additionalProperties": False,
                                       "required": keys, "properties": {k: answer for k in keys}}}}


def direct_prompt(target, qs, view):
    # Retain the registered one-pass wording. No strategy hint or citation task.
    task = legacy.PROTOCOL["direct_instruction"] + "\n" + legacy.ANSWER_FORMAT
    return (f"{task}\n\n目标账号：{target}。查询日：{AS_OF}。\n\n## 共同字段及输出格式\n\n"
            f"```json\n{encode(qs).decode()}```\n\n## 社交媒体材料\n\n```json\n{view.decode()}```\n")


def project(packet, qs):
    return {"target_id": packet["target_id"],
            "answers": {q["question_id"]: packet["answers"][q["question_id"]] for q in qs}}


def availability(initial, qs):
    flags = {k: "gap" if legacy.is_abstention(row["value"]) else "answered"
             for k, row in initial["answers"].items()}
    return v3.field_index(qs, flags)


def build_prompt(method, stage, target, qs, view, initial, notes, cards, relation, limit):
    name = stage + ("_relation" if relation else "_generic")
    qtext = encode(qs).decode()
    if stage == "final" and method == "v4":
        schema = v4.schemas(v3.SCHEMAS)[name]
        prompt = v4.render(v4.templates(v3.TEMPLATES), schema, target, AS_OF, qtext, view.decode(),
                           encode(initial).decode(), notes, cards, relation, limit)
        return prompt, schema
    schema = v3.SCHEMAS[name]
    prefix = "RELATION" if relation else "GENERIC"
    instructions = [v3.TEMPLATES[stage.upper() + "_COMMON"],
                    v3.TEMPLATES[prefix + "_" + stage.upper()], v3.TEMPLATES["FORMAT"],
                    f"目标账号 {target}。查询日 {AS_OF}。原始输出最多 {limit} 个 Unicode 字符，无需用满。"]
    parts = [("30题原定义", qtext)]
    if stage == "prep":
        index = availability(initial, qs)
        parts.append(("初答字段索引（gap 缺口，answered 有值）", json.dumps(index, ensure_ascii=False, indent=2)))
    parts.append(("完整 Full 公开材料", view.decode()))
    if stage == "final":
        parts.extend([("普通 DirectFull 初答原值", encode(initial).decode()),
                      ("本次准备笔记", v3.compact(notes))])
    if cards:
        parts.append(("精简操作卡" if stage == "prep" else "准备中提及的精简操作卡", v3.compact(cards)))
    parts.append(("输出 JSON Schema", v3.compact(schema)))
    chunks = [f"## {label}\n\n```json\n{value.rstrip()}\n```" for label, value in parts]
    return "\n\n".join(instructions + chunks) + "\n", schema


@dataclass
class Task:
    request: dict
    view: dict
    direct: list
    questions: list
    initial: dict | None
    prep: dict | None
    cards: list


def make_task(config, target, arm, stage, initial=None, prep=None):
    direct, qs = questions(target)
    mode = "Home" if arm == "DirectHome" else "Full"
    view = material(target, mode)
    cards = []
    if stage == "answer":
        schema = direct_schema(direct)
        prompt = direct_prompt(target, direct, view)
        limit = legacy.PROTOCOL["budget"]["answer_max_characters"]
    else:
        relation = arm == "ClueLink"
        limit = v3.PROTOCOL["budget"][stage + "_max_characters"]
        notes = v3.ordered_notes(prep, [q["field"] for q in qs]) if prep else None
        if relation:
            cards = catalogue()
            if notes:
                mentioned = engine.mentioned_types(notes)
                cards = [c for c in cards if c["id"] in mentioned]
        prompt, schema = build_prompt(config["method"], stage, target, qs, view, initial,
                                      notes, cards, relation, limit)
    request = {"model": config["model"], "method": config["method"], "target_id": target,
               "arm": arm, "stage": stage, "view": mode, "material_sha256": sha(view),
               "fresh_context": True, "maximum_output_characters": limit, "prompt": prompt,
               "output_schema": schema}
    request["task_id"] = sha(encode([config["run_id"], request]))
    return Task(request, v3.decode(view), direct, qs, initial, prep, cards)


def validate(task, raw):
    req = task.request
    if len(raw.decode("utf-8")) > req["maximum_output_characters"]:
        raise ValueError("response exceeds raw character limit")
    output = v3.parse_raw(raw)
    jsonschema.Draft202012Validator(req["output_schema"]).validate(output)
    target = req["target_id"]
    legacy.bind(output, target)
    if req["stage"] == "answer":
        normalized = legacy.answers_for(output, target, task.direct)
        return {"answers32": normalized, "answers": project(normalized, task.questions),
                "initial": project(output, task.questions)}
    products = {}
    warnings = []
    fields = [q["field"] for q in task.questions]
    if req["stage"] == "prep":
        graph = output
    else:
        graph, origins = engine.extend_graph(task.prep, output.get("additions", {}))
        products["origins"] = origins
    mapping = {c["id"]: c["target_fields"] for c in task.cards}
    engine.validate_graph(graph, task.view, fields, set(mapping), warnings, mapping)
    if req["stage"] == "prep":
        gaps = availability(task.initial, task.questions)["gap"]
        products["gap_counts"] = engine.validate_gap_review(graph, gaps)
    else:
        answers, changes, decisions = engine.revise(output, task.view, task.questions, task.initial,
                                                     graph, warnings, origins=origins)
        if req["method"] == "v4":
            v4.record_reviews(output, task.prep, graph, changes, decisions, legacy.is_abstention)
        products.update(answers=answers, changes=changes, decisions=decisions)
    return {**products, "graph": graph, "warnings": warnings}
