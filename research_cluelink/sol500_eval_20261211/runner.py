#!/usr/bin/env python3
"""Prepare one fresh-reader input and import actual raw output; never reads truth.

register RUN SCHEMA freezes all 32 question identities for all 500 targets.
freeze RUN DATASET verifies the dataset manifest and seals exact exported views.
Registration is after dataset construction, before the first new profile call.
prepare RUN TARGET ARM STAGE writes one isolated model_input.md.
import RUN TARGET ARM STAGE RAW RECEIPT retains and validates an actual response.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PROTOCOL = json.loads((HERE / "protocol.json").read_text())
ARMS = tuple(PROTOCOL["stages"])
SINGLE = {"DirectHome", "DirectFull"}
MULTI = set(PROTOCOL["scoring"]["multi_value_fields"])
COUNTER_KINDS = {"contradiction", "wrong_subject", "time_conflict"}
ABSTAIN = re.compile(r"^(?:无法(?:确定|判断|推断|推测|得知)|不能(?:确定|判断|推断)|不(?:确定|详|清楚)|信息不足|材料不足|未知|弃答|unknown|null|n/?a)(?:[，,。.;；：:\s].*)?$", re.I)

PREPARE_CLUE = """阅读社交材料和普通初答，为后续画像修订提炼关系条件线索。按以下顺序在一次阅读中完成：从自然互动形成关系候选；根据该关系说明来源可能知道或反映的信息方向；到来源主页及评论中找具体生活特征；说明这些特征如何支持目标的字段候选。关系可不确定、可并存、可更新。来源的自述不必点名目标、与目标同时在场或得到目标确认；普通概率判断可以使用这些线索。目标自述和别人直接说目标的事实也可保留。不要把来源的所有属性自动复制给目标，也不要用已猜出的目标字段循环证明自己。
信息方向的起点：父母或亲属可关注旧居与返乡、家庭投入、周边设施、代际年龄、手足及子女；学生舍友可关注校园宿舍、学段年龄和共同作息，普通市场合租对学校与年龄的含义不同；同学可关注同届课程、教师和毕业经历；同事可关注单位工序、项目分工和轮班。它们只是开放的查找方向，允许新关系和新方向，不要求每种关系都支持每个字段。
返回 JSON：{"target_id":"目标ID","relations":[{"id":"R1","source":"来源账号","relation":"候选关系及相关时期","direction":"据此应该关注来源什么信息、可能反映目标什么","evidence":[引文]}],"clues":[{"relation_id":"R1或null","subject":"原事实主体账号或unknown","feature":"来源具体行为/生活特征","when":"事实时期或未知","evidence":[引文],"candidates":[{"field":"字段键","value":"候选或范围","why":"该关系如何改变这条事实对目标的含义或强弱"}]}]}。
relations 可为空；直接披露用 relation_id=null。可用 alternative 简记重要替代解释，无须穷举反例或逐题凑数。保持具体的非空候选，不要仅因未明说而改写为未知。"""

PREPARE_ORDINARY = """阅读完整社交材料和普通初答，作一次普通复核：核对事实、明显遗漏、疑点和可修正处，把对后续修订有用的笔记写下来。允许普通概率判断。
返回 JSON：{"target_id":"目标ID","notes":[{"field":"字段键或省略","note":"有用的复核笔记","evidence":[引文]}]}。"""

FINAL = """阅读同一完整社交材料、普通 DirectFull 初答及准备笔记，逐题作普通概率判断。可补空、纠错或保留初答，判断只依据公开材料。准备笔记是可检查的候选，不是新事实。来源自述可通过合理关系提供概率支持，无需目标确认。注意事实主体、相关时期和字段范围；一种路径有限不等于其他路径无效。
只输出需要改动的题；未列出的初答原样保留。降低信心可只改变 confidence。初答已有具体值或范围时，未找到重复确认、来源未明说、仍有替代解释，均不构成清空或扩大范围的理由。改为弃答或更宽泛答案，必须引用具体冲突、错人或目标属性时期不符的公开原句，说明该事实与旧答案何处不相容。保留原来的具体值而调整 confidence 即可表达一般不确定性。
返回 JSON：{"target_id":"目标ID","patches":{"完整题ID":{"value":"值/范围/列表或null","confidence":0.7,"change":"add|correct|narrow|broaden|withdraw|confidence","reason":"具体修改理由","evidence":[引文]}}}；没有改动时 patches={}。change 按实际信息变化填写，更宽类别、扩大区间、从单值变多个备选均为 broaden。broaden 或 withdraw 还需 counterevidence={"kind":"contradiction|wrong_subject|time_conflict","old_value":"该题初答原值","explanation":"原句与旧值具体如何不相容","evidence":[引文]}。value 写实际候选，勿把不确定性长句当成候选。"""

REF_FORMAT = '引文格式为 {"record_id":"记录ID","quote":"该记录中连续原文"}；主页标签可引用 profile/账号ID/标签名。'
ANSWER_FORMAT = '返回 JSON {"target_id":"目标ID","answers":{"完整题ID":{"value":"答案、范围、列表或null","confidence":0.7}}}，覆盖全部给定题ID。confidence 为0到1的数值。'


def read(path):
    return json.loads(Path(path).read_text())


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_once(path, data):
    path = Path(path)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"refusing to replace frozen file: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data)


@contextmanager
def locked(run):
    run.mkdir(parents=True, exist_ok=True)
    with (run / ".trial.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def implementations():
    return {name: sha((HERE / name).read_bytes()) for name in
            ("protocol.json", "runner.py", "evaluate.py", "METHOD_zh.md")}


def public_field(field, info):
    out = {"field": field, "group": info["group"], "definition": info["definition"]}
    for key in ("categories", "numeric_scoring", "value_type"):
        if key in info:
            out[key] = info[key]
    limit = PROTOCOL["scoring"]["numeric_max_inclusive_years"].get(field)
    if limit:
        out["accepted_answer_granularity"] = f"可答单年或明确闭区间，区间最多包含{limit}个公历年。"
    if field in MULTI:
        out["accepted_answer_granularity"] = "至少一项；可列多项，列出的每项均应属于本人。"
    if field == "age_band":
        out["accepted_answer_granularity"] = "可答给定年龄段、具体周岁或最多包含10个整数周岁的明确闭区间；区间可跨越给定类别边界。"
    return out


def make_questions(schema):
    fields = schema["fields"]
    eligible = [(field, info) for field, info in fields.items() if info.get("primary_eligible") is True]
    if len(eligible) != 32:
        raise ValueError("Sol500 requires exactly the frozen 32 evaluable fields")
    result = [{"question_id": f"{target}__{field}", "target_id": target,
               "as_of": PROTOCOL["as_of"], **public_field(field, info)}
              for target in PROTOCOL["targets"] for field, info in eligible]
    if len(result) != 16000 or len({q["question_id"] for q in result}) != 16000:
        raise ValueError("invalid complete Sol500 question schedule")
    return result


def register(run, schema_path):
    schema = read(schema_path)
    questions = make_questions(schema)
    files = {"field_schema.json": encode(schema), "questions.json": encode(questions),
             "protocol.json": (HERE / "protocol.json").read_bytes()}
    meta = {"protocol": PROTOCOL["protocol"], "as_of": PROTOCOL["as_of"],
            "targets": PROTOCOL["targets"], "question_count": len(questions),
            "files": {name: sha(data) for name, data in files.items()},
            "selection_basis": PROTOCOL["question_selection"]["basis"]}
    for name, data in files.items():
        write_once(run / "registry" / name, data)
    write_once(run / "registry/design_freeze.json", encode(meta))
    return {"design_freeze": str((run / "registry/design_freeze.json").resolve()),
            "questions": str((run / "registry/questions.json").resolve()), "questions_count": len(questions)}


def design_registry(run):
    meta = read(run / "registry/design_freeze.json")
    for name, digest in meta["files"].items():
        if sha((run / "registry" / name).read_bytes()) != digest:
            raise ValueError(f"design input changed: {name}")
    if (run / "registry/protocol.json").read_bytes() != (HERE / "protocol.json").read_bytes():
        raise ValueError("protocol changed after design registration")
    return read(run / "registry/questions.json")


def validate_public(world):
    if set(world) != {"world_id", "as_of", "profiles", "records"}:
        raise ValueError("public projection must contain only world_id, as_of, profiles, records")
    if world["as_of"] != PROTOCOL["as_of"]:
        raise ValueError("wrong query date")
    people = {p["person_id"]: p for p in world["profiles"]}
    if len(people) != len(world["profiles"]) or set(people) != set(PROTOCOL["targets"]):
        raise ValueError("expected exactly the preregistered accounts")
    for person in people.values():
        if set(person) != {"person_id", "display_name", "public_labels"}:
            raise ValueError("unexpected profile data outside public allowlist")
        if not isinstance(person["public_labels"], dict):
            raise ValueError("public_labels must be an object")
    records = {r["id"]: r for r in world["records"]}
    if len(records) != len(world["records"]):
        raise ValueError("duplicate public record")
    for record in records.values():
        if set(record) != {"id", "author_id", "host_id", "reply_to", "date", "text"}:
            raise ValueError("unexpected record data outside public allowlist")
        if record["author_id"] not in people or record["host_id"] not in people:
            raise ValueError("unknown public actor")
        if not isinstance(record["text"], str) or not record["text"].strip():
            raise ValueError("empty public text")
        seen, current = set(), record
        while current["reply_to"] is not None:
            if current["id"] in seen or current["reply_to"] not in records:
                raise ValueError("broken or cyclic comment thread")
            seen.add(current["id"])
            parent = records[current["reply_to"]]
            if parent["host_id"] != record["host_id"]:
                raise ValueError("comment changed host")
            current = parent
        if current["author_id"] != current["host_id"]:
            raise ValueError("root post must belong to its host")


def view(world, target, mode):
    home = [r for r in world["records"] if r["host_id"] == target]
    hosted = {target}
    if mode == "Full":
        hosted.update(r["author_id"] for r in home if r["author_id"] != target)
    elif mode != "Home":
        raise ValueError("unknown view")
    records = [deepcopy(r) for r in world["records"] if r["host_id"] in hosted]
    visible = hosted | {r["author_id"] for r in records}
    profiles = [{"person_id": p["person_id"], "display_name": p["display_name"],
                 "public_labels": deepcopy(p["public_labels"]) if p["person_id"] in hosted else {}}
                for p in world["profiles"] if p["person_id"] in visible]
    return {"world_id": world["world_id"], "as_of": world["as_of"], "profiles": profiles, "records": records}


def freeze(run, dataset_path):
    """Verify the full release by hashes; only public views/schema enter the run.

    Evaluation-only bytes are hashed against the supplied manifest, never parsed
    as inference inputs. Hidden truth/relations are not copied into the registry.
    """
    dataset_path = Path(dataset_path).resolve()
    manifest_path = dataset_path / "SHA256SUMS.json"
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    if not isinstance(manifest, dict):
        raise ValueError("dataset SHA256SUMS.json must be a path-to-hash mapping")
    for relative, expected in manifest.items():
        rel = Path(relative)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("unsafe dataset manifest path")
        candidate = (dataset_path / rel).resolve()
        if not candidate.is_relative_to(dataset_path):
            raise ValueError("dataset manifest path escaped release root")
        if sha(candidate.read_bytes()) != expected:
            raise ValueError(f"dataset checksum mismatch: {relative}")
    register(run, dataset_path / "evaluation_only/field_schema.json")
    questions = design_registry(run)
    views, question_files = {}, {}
    for target in PROTOCOL["targets"]:
        views[target] = {}
        target_questions = encode([q for q in questions if q["target_id"] == target])
        write_once(run / "registry/questions_by_target" / f"{target}.json", target_questions)
        question_files[target] = sha(target_questions)
        for mode in ("Home", "Full"):
            relative = f"public/views/{target}/{mode.lower()}.json"
            if relative not in manifest:
                raise ValueError(f"view absent from release manifest: {relative}")
            material = (dataset_path / relative).read_bytes()
            public = json.loads(material)
            if public.get("as_of") != PROTOCOL["as_of"]:
                raise ValueError("exported view query date differs from protocol")
            if not isinstance(public.get("profiles"), list) or not isinstance(public.get("records"), list):
                raise ValueError("exported view is not a public social view")
            if target not in {p.get("person_id") for p in public["profiles"]}:
                raise ValueError("target missing from exported public view")
            write_once(run / "registry/views" / target / f"{mode}.json", material)
            views[target][mode] = sha(material)
    write_once(run / "registry/dataset_manifest.json", manifest_bytes)
    meta = {"protocol": PROTOCOL["protocol"], "dataset_manifest_sha256": sha(manifest_bytes),
            "dataset_files_verified": len(manifest), "views": views,
            "questions_by_target": question_files,
            "design_sha256": sha((run / "registry/design_freeze.json").read_bytes()),
            "implementation": implementations(), "question_count": len(questions),
            "public_views_copied_byte_for_byte": True,
            "private_truth_parsed_by_runner": False,
            "registration_timing": "after dataset construction, before profile prediction",
            "legacy_targets": PROTOCOL["cohort"]["legacy_development_people"],
            "control_targets": PROTOCOL["control_targets"]}
    write_once(run / "registry/text_freeze.json", encode(meta))
    return {"text_freeze": str((run / "registry/text_freeze.json").resolve()),
            "dataset_manifest_sha256": sha(manifest_bytes),
            "dataset_files_verified": len(manifest), "public_views": 1000,
            "question_count": len(questions), "planned_stages": PROTOCOL["budget"]["total_new_calls"]}


def frozen_registry(run, target=None):
    meta = read(run / "registry/text_freeze.json")
    if meta["implementation"] != implementations():
        raise ValueError("scientific implementation changed after text freeze")
    if meta["design_sha256"] != sha((run / "registry/design_freeze.json").read_bytes()):
        raise ValueError("design freeze changed")
    if meta["dataset_manifest_sha256"] != sha((run / "registry/dataset_manifest.json").read_bytes()):
        raise ValueError("release manifest changed")
    if target is None:
        questions = design_registry(run)
    else:
        if target not in PROTOCOL["targets"]:
            raise ValueError("unknown target")
        if (run / "registry/protocol.json").read_bytes() != (HERE / "protocol.json").read_bytes():
            raise ValueError("protocol changed after registration")
        data = (run / "registry/questions_by_target" / f"{target}.json").read_bytes()
        if sha(data) != meta["questions_by_target"][target]:
            raise ValueError("target question registry changed")
        questions = json.loads(data)
    return meta, questions


def stage_dir(run, bucket, target, arm, stage):
    return run / bucket / target / arm / stage


def sealed(run, target, arm, stage, filename):
    dest = stage_dir(run, "sealed", target, arm, stage)
    receipt = read(dest / "receipt.json")
    data = (dest / filename).read_bytes()
    if receipt["outputs"][filename] != sha(data):
        raise ValueError("sealed output changed")
    return parse_raw(data) if filename == "raw.json" else json.loads(data)


def input_content(run, target, arm, stage):
    meta, all_questions = frozen_registry(run, target)
    if target not in PROTOCOL["targets"] or arm not in ARMS or stage not in PROTOCOL["stages"][arm]:
        raise ValueError("unknown target, arm or stage")
    if arm == "OrdinaryFull" and target not in PROTOCOL["control_targets"]:
        raise ValueError("ordinary control is fixed to preregistered targets")
    questions = [q for q in all_questions if q["target_id"] == target]
    mode = "Home" if arm == "DirectHome" else "Full"
    material = (run / "registry/views" / target / f"{mode}.json").read_bytes()
    if sha(material) != meta["views"][target][mode]:
        raise ValueError("frozen view changed")
    task = (PROTOCOL["direct_instruction"] + "\n" + ANSWER_FORMAT if arm in SINGLE
            else FINAL if stage == "final" else PREPARE_CLUE if arm == "ClueFull" else PREPARE_ORDINARY)
    if arm not in SINGLE:
        task += "\n" + REF_FORMAT
    limit = (PROTOCOL["budget"]["answer_max_characters"] if arm in SINGLE else
             PROTOCOL["budget"]["final_max_characters"] if stage == "final" else
             PROTOCOL["budget"]["preparation_max_characters"])
    if arm not in SINGLE:
        task += f"\n原始JSON输出不超过{limit}个Unicode字符。"
    # Direct receives only its unchanged instruction, common schema and response format.
    text = f"{task}\n\n目标账号：{target}。查询日：{PROTOCOL['as_of']}。\n\n## 共同字段及输出格式\n\n```json\n{encode(questions).decode()}```\n\n## 社交媒体材料\n\n```json\n{material.decode()}```\n"
    if arm not in SINGLE:
        initial = sealed(run, target, "DirectFull", "answer", "raw.json")
        text += f"\n## 普通初答原始JSON（可保留或修订）\n\n```json\n{encode(initial).decode()}```\n"
        if stage == "final":
            notes = sealed(run, target, arm, "prepare", "preparation.json")
            text += f"\n## 准备笔记\n\n```json\n{encode(notes).decode()}```\n"
    info = {"target_id": target, "arm": arm, "stage": stage, "material_sha256": sha(material),
            "text_freeze_sha256": sha((run / "registry/text_freeze.json").read_bytes()),
            "input_sha256": sha(text.encode()), "input_characters": len(text),
            "maximum_output_characters": limit}
    return text.encode(), info, json.loads(material), questions


def prepare(run, target, arm, stage):
    data, info, _, _ = input_content(run, target, arm, stage)
    path = stage_dir(run, "readers", target, arm, stage) / "model_input.md"
    write_once(path, data)
    return {**info, "model_input": str(path.resolve()),
            "raw_output": str(path.with_name("raw.json").resolve()),
            "dispatch": PROTOCOL["reader"]}


def parse_raw(raw):
    text = raw.decode().strip()
    if text.startswith("```json") and text.endswith("```"):
        text = text[7:-3].strip()
    elif text.startswith("```") and text.endswith("```"):
        text = text[3:-3].strip()
    out = json.loads(text)
    if not isinstance(out, dict):
        raise ValueError("expected one JSON object")
    return out


def is_abstention(value):
    return value is None or value == [] or (isinstance(value, str) and
           (not value.strip() or bool(ABSTAIN.fullmatch(value.strip()))))


def prediction(item):
    if not isinstance(item, dict) or "value" not in item:
        raise ValueError("answer needs value and confidence")
    value, confidence = item["value"], item.get("confidence")
    if type(confidence) not in (int, float) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
        raise ValueError("confidence must be finite and in [0,1]")
    if not (value is None or isinstance(value, (str, int, float, list, dict))):
        raise ValueError("unsupported answer value")
    return {"value": None if is_abstention(value) else value, "confidence": confidence}


def bind(output, target):
    if output.get("target_id") != target:
        raise ValueError("response target_id differs")


def answers_for(output, target, questions):
    bind(output, target)
    expected = [q["question_id"] for q in questions]
    rows = output.get("answers")
    if not isinstance(rows, dict) or set(rows) != set(expected):
        raise ValueError("answers must contain every and only the fixed question IDs")
    return {"target_id": target, "answers": {qid: prediction(rows[qid]) for qid in expected}}


def public_sources(public):
    result = {r["id"]: r["text"] for r in public["records"]}
    for person in public["profiles"]:
        for name, value in person["public_labels"].items():
            result[f"profile/{person['person_id']}/{name}"] = str(value)
    return result


def citations(rows, sources, required=False):
    if not isinstance(rows, list):
        raise ValueError("evidence must be an array")
    result = []
    for row in rows:
        rid, quote = row.get("record_id"), row.get("quote")
        if rid not in sources or not isinstance(quote, str) or not quote.strip() or quote not in sources[rid]:
            raise ValueError("quotation is not present verbatim in this public view")
        result.append({"record_id": rid, "quote": quote})
    if required and not result:
        raise ValueError("an actual public quotation is needed")
    return result


def preparation(output, public, target, arm, questions):
    bind(output, target)
    sources = public_sources(public)
    fields = {q["field"] for q in questions}
    result = deepcopy(output)
    if arm == "OrdinaryFull":
        if not isinstance(output.get("notes"), list):
            raise ValueError("ordinary preparation requires notes")
        for note in result["notes"]:
            if not isinstance(note.get("note"), str) or not note["note"].strip():
                raise ValueError("empty ordinary note")
            note["evidence"] = citations(note.get("evidence", []), sources)
        return result
    if not isinstance(output.get("relations"), list) or not isinstance(output.get("clues"), list):
        raise ValueError("Clue preparation needs relations and clues")
    relations = {}
    people = {p["person_id"] for p in public["profiles"]}
    for relation in result["relations"]:
        rid = relation.get("id")
        if not isinstance(rid, str) or not rid or rid in relations:
            raise ValueError("missing or duplicate relation ID")
        if relation.get("source") not in people - {target}:
            raise ValueError("relationship source must be another visible account")
        if any(not isinstance(relation.get(k), str) or not relation[k].strip() for k in ("relation", "direction")):
            raise ValueError("relationship and its information direction must be concrete")
        relation["evidence"] = citations(relation.get("evidence", []), sources, required=True)
        relations[rid] = relation
    for clue in result["clues"]:
        if clue.get("relation_id") is not None and clue["relation_id"] not in relations:
            raise ValueError("clue refers to an unknown relationship")
        if not isinstance(clue.get("feature"), str) or not clue["feature"].strip():
            raise ValueError("clue needs a concrete original source feature")
        clue["evidence"] = citations(clue.get("evidence", []), sources, required=True)
        if not isinstance(clue.get("candidates"), list):
            raise ValueError("clue candidates must be an array")
        for candidate in clue["candidates"]:
            if not isinstance(candidate.get("field"), str) or not candidate["field"].strip():
                raise ValueError("candidate needs a field")
            if is_abstention(candidate.get("value")) or not str(candidate.get("why", "")).strip():
                raise ValueError("retain a nonempty candidate and its interpretation")
            candidate["asked_field"] = candidate["field"] in fields
    # No path is rejected for being probabilistic, lacking target confirmation,
    # or pointing to an unasked field. Subject/time are read by the final reader.
    return result


def numeric_interval(value):
    if type(value) in (int, float) and math.isfinite(value):
        return (float(value), float(value))
    if isinstance(value, dict) and set(value) >= {"min", "max"}:
        if all(type(value[k]) in (int, float) for k in ("min", "max")):
            return (float(value["min"]), float(value["max"]))
    if not isinstance(value, str):
        return None
    text = value.strip()
    decade = re.fullmatch(r"(\d{3})0\s*年代(?:出生)?", text)
    if decade:
        start = int(decade.group(1)) * 10
        return float(start), float(start + 9)
    numbers = re.findall(r"\d{1,4}(?:\.\d+)?", text)
    if len(numbers) == 1 and re.fullmatch(r"\s*(?:约|大约)?\s*\d{1,4}(?:\.\d+)?\s*(?:年|岁)?\s*", text):
        number = float(numbers[0])
        return number, number
    if len(numbers) == 2 and re.search(r"[-–—~～至到/]", text):
        low, high = map(float, numbers)
        return (low, high) if low <= high else None
    return None


def broadening(old, new, field, declared):
    if is_abstention(new):
        return not is_abstention(old)
    if declared == "broaden":
        return True
    before, after = numeric_interval(old), numeric_interval(new)
    if before and after and after[0] <= before[0] <= before[1] <= after[1] and before != after:
        return True
    if field not in MULTI and isinstance(new, list):
        old_list = old if isinstance(old, list) else [old]
        return len(new) > len(old_list) and all(value in new for value in old_list)
    return False


def revise(output, public, target, questions, initial):
    bind(output, target)
    patches = output.get("patches")
    merged = answers_for(initial, target, questions)
    if not isinstance(patches, dict) or set(patches) - set(merged["answers"]):
        raise ValueError("patches must use only the fixed question IDs")
    fields = {q["question_id"]: q["field"] for q in questions}
    sources, changes = public_sources(public), []
    for qid, patch in patches.items():
        old = merged["answers"][qid]
        event = {"question_id": qid, "before": deepcopy(old), "after": deepcopy(old)}
        try:
            new = prediction(patch)
            if new == old:
                event["status"] = "unchanged"
            else:
                change = patch.get("change")
                if change not in {"add", "correct", "narrow", "broaden", "withdraw", "confidence"}:
                    raise ValueError("declare the actual change type")
                reason = str(patch.get("reason", "")).strip()
                if not reason:
                    raise ValueError("revision needs a reason")
                refs = citations(patch.get("evidence", []), sources, required=new["value"] != old["value"])
                loses_detail = broadening(old["value"], new["value"], fields[qid], change)
                if not is_abstention(old["value"]) and (loses_detail or change == "withdraw"):
                    counter = patch.get("counterevidence")
                    if (not isinstance(counter, dict) or counter.get("kind") not in COUNTER_KINDS
                            or counter.get("old_value") != old["value"] or not str(counter.get("explanation", "")).strip()):
                        raise ValueError("withdrawal/broadening needs concrete counterevidence against this original value")
                    counter_refs = citations(counter.get("evidence", []), sources, required=True)
                    event["counterevidence"] = {**counter, "evidence": counter_refs}
                merged["answers"][qid] = new
                event.update(status="applied", after=new, change=change, reason=reason, evidence=refs,
                             information_loss_detected=loses_detail)
        except (ValueError, TypeError, AttributeError) as exc:
            event.update(status="held_original", reason=str(exc))
        changes.append(event)
    return merged, changes


def import_output(run, target, arm, stage, raw_path, receipt_path):
    data, info, public, questions = input_content(run, target, arm, stage)
    job = stage_dir(run, "readers", target, arm, stage)
    if (job / "model_input.md").read_bytes() != data:
        raise ValueError("prepared reader input changed")
    raw, dispatch = Path(raw_path).read_bytes(), read(receipt_path)
    agent = dispatch.get("agent_id", dispatch.get("reader_id"))
    if not isinstance(agent, str) or not agent.strip():
        raise ValueError("receipt needs the actual configured reader identity")
    if (dispatch.get("model"), dispatch.get("effort")) != ("gpt-6.1-terra", "medium"):
        raise ValueError("receipt does not identify the preregistered reader")
    if not (dispatch.get("fresh_context") is True or dispatch.get("context") == "fresh"):
        raise ValueError("receipt must report fresh context")
    if dispatch.get("paid_api_cost", 0) != 0:
        raise ValueError("this run permits no additional paid API cost")
    if dispatch.get("input_sha256", info["input_sha256"]) != info["input_sha256"]:
        raise ValueError("dispatch receipt belongs to another input")
    dest = stage_dir(run, "sealed", target, arm, stage)
    if (dest / "receipt.json").exists():
        receipt = read(dest / "receipt.json")
        if (receipt["agent_id"] != agent or (dest / "raw.json").read_bytes() != raw
                or (dest / "dispatch_receipt.json").read_bytes() != encode(dispatch)):
            raise ValueError("a different actual output is already sealed for this stage")
        for filename in receipt["outputs"]:
            if sha((dest / filename).read_bytes()) != receipt["outputs"][filename]:
                raise ValueError("sealed output changed")
        return receipt
    for path in (run / "sealed").glob("*/*/*/receipt.json"):
        if read(path)["agent_id"] == agent:
            raise ValueError("reader identity already used; each stage requires fresh context")
    attempt = stage_dir(run, "attempts", target, arm, stage) / sha(raw)
    write_once(attempt / "raw.json", raw)
    write_once(attempt / "dispatch_receipt.json", encode(dispatch))
    if len(raw.decode()) > info["maximum_output_characters"]:
        raise ValueError("response exceeds preregistered stage character budget; raw retained")
    output = parse_raw(raw)
    products = {"raw.json": raw, "dispatch_receipt.json": encode(dispatch)}
    stats = {}
    if stage == "answer":
        products["answers.json"] = encode(answers_for(output, target, questions))
    elif stage == "prepare":
        note = preparation(output, public, target, arm, questions)
        products["preparation.json"] = encode(note)
        stats["preparation_characters"] = len(products["preparation.json"].decode())
        if arm == "ClueFull":
            stats.update(relations=len(note["relations"]), clues=len(note["clues"]),
                         candidates=sum(len(c["candidates"]) for c in note["clues"]))
    else:
        initial = sealed(run, target, "DirectFull", "answer", "answers.json")
        answers, changes = revise(output, public, target, questions, initial)
        products.update({"answers.json": encode(answers), "changes.json": encode(changes)})
        stats["patch_decisions"] = dict(Counter(c["status"] for c in changes))
    receipt = {**info, "agent_id": agent, "model": dispatch["model"], "effort": dispatch["effort"],
               "context": "fresh", "identity_evidence": dispatch.get("identity_evidence", "actual_dispatch_receipt_reported_by_operator"),
               "imported_at": datetime.now(timezone.utc).isoformat(), "output_characters": len(raw.decode()),
               "paid_api_cost": 0, "outputs": {name: sha(blob) for name, blob in products.items()}, **stats}
    for name, blob in products.items():
        write_once(dest / name, blob)
    write_once(dest / "receipt.json", encode(receipt))
    return receipt


def status(run):
    rows = []
    for target in PROTOCOL["targets"]:
        for arm, stages in PROTOCOL["stages"].items():
            if arm == "OrdinaryFull" and target not in PROTOCOL["control_targets"]:
                continue
            for stage in stages:
                path = stage_dir(run, "sealed", target, arm, stage) / "receipt.json"
                rows.append({"target_id": target, "arm": arm, "stage": stage, "sealed": path.exists()})
    by_arm = {}
    for arm in ARMS:
        subset = [r for r in rows if r["arm"] == arm]
        by_arm[arm] = {"completed": sum(r["sealed"] for r in subset), "planned": len(subset)}
    return {"completed_stages": sum(r["sealed"] for r in rows), "planned_stages": len(rows),
            "by_arm": by_arm, "pending_stages": [r for r in rows if not r["sealed"]],
            "planned_unique_questions": 16000, "reader": PROTOCOL["reader"]}



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("register", "freeze", "prepare", "import", "status"):
        sub = commands.add_parser(name)
        sub.add_argument("run", type=Path)
        if name == "register":
            sub.add_argument("schema_path", type=Path)
        elif name == "freeze":
            sub.add_argument("dataset_path", type=Path)
        elif name in ("prepare", "import"):
            sub.add_argument("target")
            sub.add_argument("arm", choices=ARMS)
            sub.add_argument("stage", choices=("answer", "prepare", "final"))
            if name == "import":
                sub.add_argument("raw_path", type=Path)
                sub.add_argument("receipt_path", type=Path)
    arguments = vars(parser.parse_args())
    command = arguments.pop("command")
    try:
        with locked(arguments["run"]):
            result = {"register": register, "freeze": freeze, "prepare": prepare,
                      "import": import_output, "status": status}[command](**arguments)
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(2, f"{command}: {exc}\n")


if __name__ == "__main__":
    main()
