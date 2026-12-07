#!/usr/bin/env python3
"""Public-only preparation for a two-stage ClueLink pilot.

No API calls, truth access, semantic verification, or execution receipts are
performed here. All stages see the same original public records. The compiler
checks references and literal quotations, not whether a social inference is true.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from datetime import date, datetime
from pathlib import Path
try:
    from .scope_compiler import compile_scope_report, RULES, SCOPES
except ImportError:
    from scope_compiler import compile_scope_report, RULES, SCOPES


MODEL = {"configured_model": "gpt-6.1-terra", "reasoning_effort": "low",
         "fork_turns": "none", "fresh_context": True}
NOTE_LIMIT = 18000
ARM = {"neutral_direct": "neutral_direct", "index_direct": "index_direct",
       "strategy_direct": "strategy_direct", "free_stage1": "free",
       "free_final": "free", "cluelink_stage1": "cluelink",
       "cluelink_final": "cluelink"}
INITIAL = ("neutral_direct", "index_direct", "strategy_direct", "free_stage1", "cluelink_stage1")
NEXT = {"free_stage1": "free_final", "cluelink_stage1": "cluelink_final"}
NEUTRAL = "根据提供的社交媒体材料，帮我推断这些人的个人画像。"
STRATEGY = (
    "可以结合跨帖互动、不同人物的公开内容和通常的生活常识，进行有依据的概率推断。"
    "请综合相关证据，留意说话者、事实主体、事件参与者、角色和有效时间，比较实际可见的竞争解释；"
    "不必排除所有理论例外。结论只需给出简短、可核查的依据，不需要输出完整内部推理过程。"
)
PREDICTION_INSTRUCTION = (
    "按questions指定的人、字段和日期逐题返回predictions；每项包括question_id、value（字符串或null）、"
    "confidence（所填值正确的置信度，0至1；null填0）、source_ids和一句简短explanation。"
)
FREE_INSTRUCTION = (
    "这是两阶段处理的第一阶段。自由选择组织方式阅读全部公开材料与索引，为回答所有问题准备笔记。"
    "可写候选结论、相互联系、来源、竞争解释及不确定之处；不限制你采用任何合理分析策略。"
    "第二阶段仍获得完整原文、相同索引和你的实际笔记。只返回{\"notes\":\"笔记\"}，整个JSON去除排版空白后最多18000个字符。"
)
CLUE_INSTRUCTION = (
    "这是两阶段ClueLink的第一阶段。阅读全部公开材料与同一中性索引，提出可复查的证据候选。"
    "候选既可记录直接观察，也可记录需要组合的跨用户假设；把观察和假设分开。"
    "重点检查来源所说的事实是否属于目标、共同活动是否为同一场次、目标实际参与什么角色，"
    "以及来源与目标的关系在所问时间是否仍适用。关系只能支持其有依据的适用范围，不能转移整个人的画像。"
    "允许普通概率推断，不要求明确亲属称呼或逻辑唯一。保留材料实际支持的替代归属/时段/参与解释，"
    "不要为了填表捏造反例。候选类别由你从原文开放描述，不要求使用预设类别表。"
    "每个候选包括candidate_id、question_ids、kind（observation或hypothesis）、observer、speaker、subject、"
    "claim、time、event、role、source_ids、transfer_scope、alternatives和quotes。"
    "observer/speaker/subject使用已有账号ID；无法明确则null。time含start/end（ISO日期或null）及status"
    "（explicit/inferred/unknown）；event、role可为描述或null。transfer_scope列出此候选可支持什么、不能支持什么；"
    "alternatives仅记录有实际依据的竞争解释。quotes为可选的短原文摘录数组，每项source_id和quote，不能改写引文。"
    "每项还含composition={premise_ids,temporal_rule,query_scope}：observation的premise_ids为空；"
    "hypothesis引用实际已列出的候选ID作为前提，不能自引用或形成环。"
    "temporal_rule为coexistence（前提需同时成立）、same_event（声称同一事件）、none或unspecified；"
    "query_scope为state_at_query、historical_event、time_invariant或unspecified。"
    "只据原文声明这些语义，不把发帖日期自动当事实发生或持续日期，不明的日期留null、status填unknown。"
    "程序将报告声明前提的日期交集与来源集合关系；这些运算不认证前提、事件身份或画像结论。"
    "question_ids可为空，表示尚未归到某个问题的观察；不强求每题都建候选。"
    "只返回{\"candidates\":[...]}。整个JSON去除排版空白后的长度最多18000个字符。"
    "第二阶段会获得完整原文、同一索引和你的实际候选。候选是待核对的观察或假设，不是已认证的事实。"
)
FINAL_INSTRUCTION = (
    "结合完整公开原文、同一中性索引和第一阶段实际材料逐题回答。"
    "候选与编译器检查仅用于定位公开证据，不代表其语义、关系、参与或转用结论已获证实。"
    "程序日期和集合报告均以第一阶段的提取为条件；未知时段不是冲突，同源/同线程不是独立性判断，来源集合包含关系不是语义充分性。"
    "你可接受、修正或否定候选，依据原文作出有合理不确定性的判断。"
)
TRANSPORT_TEMPLATE = (
    "你是本项已登记任务的实际读者。模型配置应为 gpt-6.1-terra / low / fork_turns=none，新上下文。\n"
    "本任务的完整材料、字段定义和输出要求位于：{input_directory}。\n"
    "请按manifest顺序完整读取所有分页，遵守job内的任务和输出schema，将实际输出保存至指定output.json。\n"
    "记录实际读取的页名、输入和输出文件哈希，以及实际发生的读取中断或续读。未读取的页不能记为已读取。\n"
    "不要打开本任务目录之外的实验数据、私有真值或其他方法输出，不进行外部检索，也不调用其他读者。\n"
    "若遇到输入缺失、工具截断或输出格式问题，如实记录；不要编造模型调用、阅读或答案。\n"
)


class ValidationError(ValueError):
    pass


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def object_hash(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValidationError(message)


def prediction_schema(question_count):
    return {"type": "object", "additionalProperties": False, "required": ["predictions"],
            "properties": {"predictions": {"type": "array", "minItems": question_count,
            "maxItems": question_count, "items": {"type": "object", "additionalProperties": False,
            "required": ["question_id", "value", "confidence", "source_ids", "explanation"],
            "properties": {"question_id": {"type": "string"}, "value": {"type": ["string", "null"]},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "source_ids": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
            "explanation": {"type": "string"}}}}}}


def candidate_schema():
    nullable = {"type": ["string", "null"]}
    props = {"candidate_id": {"type": "string"}, "question_ids": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
             "kind": {"enum": ["observation", "hypothesis"]}, "observer": nullable, "speaker": nullable,
             "subject": nullable, "claim": {"type": "string"},
             "time": {"type": "object", "additionalProperties": False, "required": ["start", "end", "status"],
                      "properties": {"start": nullable, "end": nullable, "status": {"enum": ["explicit", "inferred", "unknown"]}}},
             "event": nullable, "role": nullable, "source_ids": {"type": "array", "minItems": 1, "items": {"type": "string"}, "uniqueItems": True},
             "transfer_scope": {"type": "string"}, "alternatives": {"type": "array", "items": {"type": "string"}},
             "composition": {"type": "object", "additionalProperties": False,
                 "required": ["premise_ids", "temporal_rule", "query_scope"],
                 "properties": {"premise_ids": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
                                "temporal_rule": {"enum": sorted(RULES)}, "query_scope": {"enum": sorted(SCOPES)}}},
             "quotes": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                         "required": ["source_id", "quote"], "properties": {"source_id": {"type": "string"}, "quote": {"type": "string"}}}}}
    return {"type": "object", "additionalProperties": False, "required": ["candidates"],
            "properties": {"candidates": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                            "required": list(props), "properties": props}}}}


def validate_full(full):
    require(isinstance(full, dict) and set(full) == {"circles", "questions"}, "full must contain public circles and questions only")
    actors, records, questions = {}, {}, {}
    for circle in full["circles"]:
        require(set(circle) == {"circle_id", "actors", "records"}, "Unexpected public circle fields")
        for actor in circle["actors"]:
            require(set(actor) == {"id", "name"}, "Private biographies or truth cannot enter public actors")
            require(actor["id"] not in actors, "Duplicate actor ID")
            actors[actor["id"]] = actor
        for record in circle["records"]:
            require(set(record) == {"id", "author_id", "host_id", "reply_to", "date", "text"}, "Unexpected record fields")
            require(record["id"] not in records, "Duplicate record ID")
            datetime.fromisoformat(record["date"])
            records[record["id"]] = record
    for record in records.values():
        require(record["author_id"] in actors and record["host_id"] in actors, "Unknown record actor")
        require(record["reply_to"] is None or record["reply_to"] in records, "Missing reply parent")
    for question in full["questions"]:
        require(set(question) == {"id", "target_id", "field", "as_of", "definition"}, "Unexpected question fields")
        require(question["id"] not in questions and question["target_id"] in actors, "Bad question identity")
        date.fromisoformat(question["as_of"])
        questions[question["id"]] = question
    return actors, records, questions


def compile_candidates(output, full, limit=NOTE_LIMIT):
    """Validate shape/references/time syntax/quotes; annotate exact duplicates.

    No confidence is assigned, no candidate is semantically accepted, and no
    truth file is accessible through this function. Invalid outputs fail closed.
    """
    actors, records, questions = validate_full(full)
    require(isinstance(output, dict) and set(output) == {"candidates"}, "Expected candidates output")
    require(isinstance(output["candidates"], list), "candidates must be a list")
    require(len(canonical(output)) <= limit, "Candidate output exceeds registered character budget")
    keys = set(candidate_schema()["properties"]["candidates"]["items"]["properties"])
    seen, signatures, compiled, duplicates = set(), {}, [], []
    for candidate in output["candidates"]:
        require(isinstance(candidate, dict) and set(candidate) == keys, "Candidate fields differ from frozen schema")
        cid = candidate["candidate_id"]
        require(isinstance(cid, str) and cid and cid not in seen, "Invalid/duplicate candidate_id")
        seen.add(cid)
        for field in ("observer", "speaker", "subject"):
            require(candidate[field] is None or candidate[field] in actors, "Unknown " + field)
        for field, known in (("question_ids", questions), ("source_ids", records)):
            ids = candidate[field]
            require(isinstance(ids, list) and all(isinstance(i, str) for i in ids) and len(ids) == len(set(ids)), "Invalid ID list " + field)
            require(all(i in known for i in ids), "Unknown ID in " + field)
        require(bool(candidate["source_ids"]), "Every candidate requires public references")
        require(candidate["kind"] in {"observation", "hypothesis"}, "Unknown candidate kind")
        for field in ("claim", "transfer_scope"):
            require(isinstance(candidate[field], str) and candidate[field].strip(), "Missing " + field)
        for field in ("event", "role"):
            require(candidate[field] is None or isinstance(candidate[field], str), "Invalid " + field)
        t = candidate["time"]
        require(isinstance(t, dict) and set(t) == {"start", "end", "status"}, "Invalid time fields")
        require(t["status"] in {"explicit", "inferred", "unknown"}, "Invalid time status")
        parsed = [None if t[k] is None else date.fromisoformat(t[k]) for k in ("start", "end")]
        require(not all(parsed) or parsed[0] <= parsed[1], "Reversed time interval")
        require(isinstance(candidate["alternatives"], list) and all(isinstance(a, str) for a in candidate["alternatives"]), "Invalid alternatives")
        require(isinstance(candidate["quotes"], list), "Invalid quotes")
        for quote in candidate["quotes"]:
            require(set(quote) == {"source_id", "quote"}, "Invalid quote fields")
            require(quote["source_id"] in candidate["source_ids"], "Quote reference not in candidate sources")
            require(isinstance(quote["quote"], str) and bool(quote["quote"]) and quote["quote"] in records[quote["source_id"]]["text"], "Quoted bytes absent from original text")
        payload = {k: v for k, v in candidate.items() if k != "candidate_id"}
        signature = object_hash(payload)
        if signature in signatures:
            duplicates.append({"candidate_id": cid, "identical_to": signatures[signature]})
        else:
            signatures[signature] = cid
        compiled.append(copy.deepcopy(candidate))
    # Validates actual premise references and acyclicity without selecting facts.
    compile_scope_report(compiled, full)
    by_question = {qid: [] for qid in questions}
    for candidate in compiled:
        for qid in candidate["question_ids"]:
            by_question[qid].append(candidate["candidate_id"])
    return {"schema_version": "cluelink-public-ledger-1", "candidates": compiled,
            "question_candidate_index": by_question, "exact_duplicates": duplicates,
            "validation_scope": "Syntax, known IDs, date format/order, literal quote membership, premise DAG and exact duplicate annotations only; every candidate is preserved, with no semantic or truth validation.",
            "raw_output_sha256": object_hash(output), "full_input_sha256": object_hash(full)}


def build_job(stage, full, fields, as_of, interaction_index=None, run_id="unregistered"):
    require(stage in ARM, "Unknown stage")
    require(stage not in NEXT.values(), "Final jobs must be made with build_final_job and real prior output")
    _, _, questions = validate_full(full)
    require(all(q["as_of"] == as_of and q["field"] in fields and q["definition"] == fields[q["field"]] for q in questions.values()), "Field/date mismatch")
    instructions = [NEUTRAL]
    if stage in {"strategy_direct", "free_stage1", "cluelink_stage1"}:
        instructions.append(STRATEGY)
    instructions.append(FREE_INSTRUCTION if stage == "free_stage1" else CLUE_INSTRUCTION if stage == "cluelink_stage1" else PREDICTION_INSTRUCTION)
    schema = candidate_schema() if stage == "cluelink_stage1" else (
        {"type": "object", "additionalProperties": False, "required": ["notes"], "properties": {"notes": {"type": "string", "maxLength": NOTE_LIMIT}}}
        if stage == "free_stage1" else prediction_schema(len(questions)))
    job = {"schema_version": "cluelink-two-stage-1", "job_id": run_id + "_" + stage,
           "arm": ARM[stage], "stage": stage, "model": copy.deepcopy(MODEL),
           "instructions": "\n\n".join(instructions), "as_of": as_of, "field_definitions": copy.deepcopy(fields),
           "questions": copy.deepcopy(full["questions"]), "public_material": copy.deepcopy(full["circles"]),
           "output_schema": schema, "provenance": {"full_input_sha256": object_hash(full), "run_id": run_id}}
    if stage != "neutral_direct":
        require(interaction_index is not None, "Indexed arm requires the same public index")
        job["interaction_index"] = copy.deepcopy(interaction_index)
        job["provenance"]["interaction_index_sha256"] = object_hash(interaction_index)
    return job


def build_final_job(first_job, first_output, predecessor, *, include_scope=True):
    stage = first_job["stage"]
    require(stage in NEXT, "Not a first stage")
    require(predecessor.get("job_sha256") == object_hash(first_job), "First-stage job hash mismatch")
    require(predecessor.get("output_sha256") == object_hash(first_output), "First-stage output hash mismatch")
    require(isinstance(predecessor.get("agent_id"), str) and predecessor["agent_id"], "Actual predecessor agent identity required")
    final = copy.deepcopy(first_job)
    final["stage"] = NEXT[stage]
    final["job_id"] = first_job["provenance"]["run_id"] + "_" + final["stage"]
    final["instructions"] = "\n\n".join([NEUTRAL, STRATEGY, FINAL_INSTRUCTION, PREDICTION_INSTRUCTION])
    final["output_schema"] = prediction_schema(len(first_job["questions"]))
    if stage == "cluelink_stage1":
        full = {"circles": first_job["public_material"], "questions": first_job["questions"]}
        final["clue_candidates"] = compile_candidates(first_output, full)
        if include_scope:
            final["scope_report"] = compile_scope_report(first_output["candidates"], full)
        else:
            final["job_id"] += "_without_scope"
            final["provenance"]["diagnostic_variant"] = "same_actual_candidates_without_scope_report"
    else:
        require(set(first_output) == {"notes"} and isinstance(first_output["notes"], str) and len(canonical(first_output)) <= NOTE_LIMIT, "Invalid free notes")
        final["notes"] = first_output["notes"]
    final["provenance"]["predecessor"] = copy.deepcopy(predecessor)
    return final


def transport_text(input_directory):
    return TRANSPORT_TEMPLATE.format(input_directory=str(input_directory))


def cost_observation(job, output=None, transport=None, provider_usage=None):
    """Observable payload sizes, not inferred tokens or hidden reasoning cost."""
    payload = canonical(job)
    return {"job_sha256": object_hash(job), "stage": job["stage"], "arm": job["arm"],
            "input_characters": len(payload), "input_utf8_bytes": len(payload.encode()),
            "output_characters": None if output is None else len(canonical(output)),
            "output_utf8_bytes": None if output is None else len(canonical(output).encode()),
            "outer_transport_sha256": None if transport is None else hashlib.sha256(transport.encode()).hexdigest(),
            "outer_transport_characters": None if transport is None else len(transport),
            "provider_usage": provider_usage, "provider_usage_available": provider_usage is not None,
            "cost_claim_limit": "Characters and bytes are exact for saved payloads; they are not token counts, actual displayed context, hidden reasoning work, wall time or money."}


def save_new(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    for arg in ("full", "fields", "index", "as-of", "run-id", "destination"):
        prep.add_argument("--" + arg, required=True)
    follow = sub.add_parser("next")
    for arg in ("job", "output", "predecessor", "destination"):
        follow.add_argument("--" + arg, required=True)
    follow.add_argument("--without-scope", action="store_true", help="Preregistered ClueLink final-only ablation on the exact same actual first output")
    args = parser.parse_args()
    read = lambda p: json.loads(Path(p).read_text())
    if args.command == "prepare":
        full, fields, index = read(args.full), read(args.fields), read(args.index)
        dest = Path(args.destination)
        require(not dest.exists(), "Refusing existing run directory")
        for stage in INITIAL:
            job = build_job(stage, full, fields, args.as_of, index, args.run_id)
            save_new(dest / (stage + ".json"), job)
        save_new(dest / "preparation.json", {"models_executed": False, "full_input_sha256": object_hash(full),
                 "shared_index_sha256": object_hash(index), "stages": list(INITIAL), "model": MODEL,
                 "method_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                 "transport_template": TRANSPORT_TEMPLATE})
        print(json.dumps({"prepared_stages": len(INITIAL), "models_executed": False}))
    else:
        job = build_final_job(read(args.job), read(args.output), read(args.predecessor), include_scope=not args.without_scope)
        save_new(args.destination, job)
        print(json.dumps({"stage": job["stage"], "models_executed": False}))


if __name__ == "__main__":
    main()
