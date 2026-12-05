"""Register context04's disclosure conditions; never generate or infer.

The four direct controls and twenty-four planned-indirect cells are construction
assignments, not observed support/difficulty labels. Prior runs, first outputs,
field definitions, query bounds and the method runtime remain unchanged.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from .context_development import write, sha


CID = "context04"
PROTOCOL_ID = "cab-semantic-context-v3-dev-04"
REGISTRATION_KIND = "context04_indirect_disclosure_conditions_v1"
METHOD_SHA = "53bedca947a0b204ae5ba2c1cfb573de08be5dab20e6afe525a11eae87283523"
FIELDS = ("birth_year", "hometown", "current_city", "education_institution",
          "attained_education", "occupation", "employer")
ACTORS = tuple(f"{CID}_a{i:02d}" for i in range(1, 21))
TARGETS = tuple(f"{CID}_a{i:02d}" for i in (3, 8, 12, 17))
BUDGET = {"actors": 20, "local_packets": 8, "records_per_packet": 40,
          "posts_per_packet": 8, "comments_per_packet": 32,
          "total_records": 320, "total_posts": 64, "total_comments": 256}
DIRECT_CONTROLS = {("context04_a03", "birth_year"),
                   ("context04_a08", "current_city"),
                   ("context04_a12", "education_institution"),
                   ("context04_a17", "occupation")}


def disclosure_allocation():
    """Return the fixed 4 + 24 design grid, without outcome labels."""
    return [{"target_id": actor, "field": field,
             "planned_disclosure_condition": (
                 "direct_disclosure_control" if (actor, field) in DIRECT_CONTROLS
                 else "planned_indirect")}
            for actor in TARGETS for field in FIELDS]


def clock_policy():
    return {
        "civil_time_offset": "UTC+08:00",
        "record_timestamp_format": "YYYY-MM-DDTHH:MM:SSZ; unchanged UTC metadata",
        "relative_time_reference": "Each message's own at converted to UTC+08:00, never its parent's posting day.",
        "cross_day_reference": "Keep ordinary cross-day exchanges. A retrospective reference must have a self-contained date or explicit retrospective anchor; do not copy a parent's tonight as the child's tonight.",
        "public_clock_context": "Any civil date or clock time needed to interpret the text must be clear in the public wording; readers must not infer a private timezone convention.",
        "event_status": "A plan or future event stays pending unless actual completion has a supplied source.",
    }


def prepare(run, protocol_source, method_source, base_commit):
    run = Path(run).resolve()
    if run.exists() and (not run.is_dir() or any(run.iterdir())):
        raise FileExistsError("Preserve prior files; context04 needs an empty new run")
    protocol_bytes = Path(protocol_source).read_bytes()
    method_bytes = Path(method_source).read_bytes()
    old = json.loads(protocol_bytes)
    source_protocol_sha = hashlib.sha256(protocol_bytes).hexdigest()
    source_method_sha = hashlib.sha256(method_bytes).hexdigest()
    if old.get("circle_id") != "context03" or old.get("protocol_id") != "cab-semantic-context-v3-dev-03":
        raise ValueError("Use the unchanged context03 protocol as the source")
    if source_method_sha != METHOD_SHA:
        raise ValueError("Do not change the registered method runtime")
    if (old.get("fields") != list(FIELDS) or set(old.get("field_definitions", {})) != set(FIELDS)
            or any(old.get("generation", {}).get(k) != v for k, v in BUDGET.items())
            or old.get("archive_start") != "2023-01-01T00:00:00Z"
            or old.get("query_time") != "2026-11-30T23:59:59Z"
            or old.get("quality", {}).get("target_supported_total") != 16
            or old.get("quality", {}).get("target_necessary_multisource") != 12
            or old.get("method", {}).get("arms") != ["direct", "free_clues", "answer_revision", "cluelink_v3"]):
        raise ValueError("Source differs from the fixed fields, budget, times or comparison")
    if not isinstance(base_commit, str) or not base_commit.strip():
        raise ValueError("Record the actual nonempty base commit")
    preserved = ("client_date", "timezone", "fields", "field_definitions",
                 "dynamic_attribute_stratum", "primary_panel", "archive_start",
                 "query_time", "generation", "observation", "quality",
                 "diagnostic", "method", "execution", "decision")
    protocol = {key: copy.deepcopy(old[key]) for key in preserved}
    protocol.update({
        "protocol_id": PROTOCOL_ID, "base_commit": base_commit,
        "status": "registered_before_new_world_and_any_method_prediction",
        "circle_id": CID, "actor_ids": list(ACTORS), "target_ids": list(TARGETS),
        "purpose": "Develop event-grounded indirect disclosure under a fixed public-text budget, with four preallocated natural direct-disclosure controls.",
        "predecessor": "context03 first surface-language development batch; all failed outputs retained",
        "construction_revision_basis": "Context03 construction and first quality observations motivate separating true knowledge from permission to publish a complete attribute answer, and grounding competing parallel events. This is a new development world, not a correction of model-error test items; no new-method prediction selected these assignments.",
        "construction_hypothesis": "For planned-indirect cells, publish ordinary local event facts whose subject, relation and applicable state require publicly checkable interpretation. Give parallel transactions real purposes and facts that can distinguish competing person/event/state assignments within the unchanged budget. Names may be explicit; no method win or Direct error is promised.",
        "disclosure_allocation": disclosure_allocation(),
        "disclosure_policy": {
            "assignment_scope": "The fixed 4 direct controls and 24 planned-indirect cells are generation conditions, never observed support or difficulty labels. Retain all 28 questions regardless of outcome.",
            "indirect_permission_rule": "A publishable permission for a planned-indirect cell must not already state the complete target attribute predicate or a semantic paraphrase with person, field value and applicable state all supplied. Changing vocabulary or splitting the same assertion into prose is not an indirect relation.",
            "knowledge_and_publication": "A person's true knowledge is not identical to what this conversation publishes. Keep a coherent, knowledgeable world; provide authors only event-relevant local knowledge, never a biography table.",
            "semantic_connection": "Normal names and institutions are allowed in local facts. Joint interpretation needs public semantic links and a finite, text-grounded competing account where relevant; do not demand a proof over every possible world.",
            "parallel_events": "Competing transactions have their own actors, purposes, sources and consequences. Public links distinguish relevant alternatives when supportedness is intended; arbitrary codes, unrelated filler and irreducible reference ambiguity are not complexity.",
            "no_proof_padding": "Do not manufacture exhaustive later-history exclusions, repeated overnight-residence certificates or non-degree certificates to prove evaluation answers.",
        },
        "clock_policy": clock_policy(),
        "prelanguage_policy": {
            "required": ["complete coherent private truth", "actual source/knowledge consistency",
                         "ordinary communication reasons", "event-relevant publication permissions",
                         "local author isolation from questions, answers, disclosure assignments, global support plans and method/category definitions"],
            "support_count_scope": "16 supported and 12 necessary-multisource questions remain feasibility targets. Permission review does not certify actual text support, all possible wording, shortest source counts or empirical difficulty.",
            "no_name_bans_or_fictional_amnesia": True,
            "independent_packet_review_before_surface_authors": True,
            "legacy_context02_and_context03_gates_unchanged": True,
        },
        "actual_text_decision": {
            "main_comparison_requirements": "World and naturalness audits have no unresolved blocking issue; independent actual-public-text audits reach the unchanged 16 supported / 12 necessary-multisource targets. Report all 28 questions, observed support strata and the preallocated disclosure conditions separately.",
            "if_under_target": "Retain the complete batch and failures. Any registered Direct-only construction diagnostic is not a passed dataset or a four-arm efficacy result; revise a new development version before expansion.",
            "difficulty": "Disclosure allocation, semantic opportunity and source counts are not observed difficulty. Neither Direct failure nor a ClueLink-v3 advantage is a construction requirement.",
        },
        "discovery_scope": "Hypothesis-guided development; seeded mechanisms are labelled as seeded. Do not prescribe SocialClue categories or claim seeded relations are freely discovered concepts. Open induction retains unexpected and negative cases.",
        "comparison_scope": "Within-batch methods are paired. A new world changes several textual factors and is not a controlled causal contrast with an older circle.",
    })
    protocol["generation"]["unit"] = "ordinary parallel lives and publicly distinguishable transactions, with fixed disclosure conditions and normal explicit names"
    write(run / "protocol.json", protocol)
    method_path = run / "method/runtime.json"
    method_path.parent.mkdir(parents=True, exist_ok=True)
    with method_path.open("xb") as handle:
        handle.write(method_bytes)
    write(run / "method/freeze.json", {
        "runtime_sha256": sha(method_path), "source_sha256": source_method_sha,
        "phase": "before context04 world generation", "status": "unchanged_registered_method",
        "created_at_host_utc": datetime.now(timezone.utc).isoformat(),
    })
    episode_schema = {
        "episode_id": "private stable ID, never a public clue or author-visible code",
        "packet_number": "1..8", "thread_slot": "1..64; eight per packet",
        "time_window": {"start": "UTC timestamp", "end": "UTC timestamp"},
        "purpose": "specific ordinary reason to communicate now",
        "participants": ["actual account IDs"],
        "shared_context": "locally shared ordinary context, without research design",
        "source_facts": [{"speaker_id": "actual knower", "fact": "event-relevant true local fact with subject and effective time; not a complete planned-indirect attribute predicate", "knowledge_source": "own action, witnessed event or identified communication", "communication_use": "why this fact is relevant and publishable now"}],
        "unresolved_local_arrangements": ["actually pending arrangements, without answer mappings"],
        "record_budget": {"posts": 1, "comments": "variable; eight threads sum to 32 comments per packet"},
    }
    job = {
        "task": "fictional_life_world_and_ordinary_episode_design",
        "circle_id": CID, "actor_ids": list(ACTORS),
        "target_ids_for_private_quality_only": list(TARGETS),
        "field_definitions": protocol["field_definitions"],
        "archive_start": protocol["archive_start"], "query_time": protocol["query_time"],
        "budget": protocol["generation"], "disclosure_allocation": protocol["disclosure_allocation"],
        "disclosure_policy": protocol["disclosure_policy"], "clock_policy": protocol["clock_policy"],
        "instructions": [
            "只读本任务，创作全新、完全虚构的20人世界；不读旧数据、模型结果或算法，不联网、不调用其他模型。姓名、账号、城市、机构和雇主均为新虚构实体。你不知道比较方法及期望赢家。",
            "先设计20人不同的并行生活、责任和持续事务，再安排64交流线程，8包各8根帖32评论/40记录，共320条。非目标人物也有连贯生活，不能只是成对干扰者；不让四目标经历同构交接链或同年同类转折。",
            "20人七项当前私有真值全部明确，4目标28问全保留。16充分支持、其中12必要多源只是研究预期，实际文字另审；允许粗粒度、历史、歧义和不足，不倒造证明凑配额。",
            "私有disclosure_allocation预定四个自然直接披露对照：a03出生年、a08当前主要居住城市、a12最近开始实际学历就读机构、a17主要具体职业；其余24单元planned_indirect。分配不是实际support/difficulty标签，不能把四个对照扩展成四份人物履历。",
            "拟间接单元的待发表许可不得已经写成完整目标属性谓词或同义改写：人物、字段值和适用状态齐全时，换词或拆句仍是明说。先写普通事件事实，组合需真正解释主体、事务归属、关系或有效时间；不是把答案表切碎给作者换口吻。",
            "人物真实知道的不等于这次要公开的。完整私有世界保留正常自知与熟人知识，不让人物失忆；作者输入的局部知情只给当次事件相关事实及来源，不附七字段履历总表，也不把研究性的禁说映射反向泄露给作者。",
            "在固定320条预算内，平行事务应有真实目的、参与者、知情来源和后续影响，并能实际区分相关的不同人、不同事件或状态答案。对拟支持解释，给有公开依据的有限替代情形及可核查语义连接；不能靠乱码、唯一代码、稀有物件词、无关噪声或全量材料仍无法消歧的指代制造难度。不要求排除所有可能世界。",
            "姓名、机构、地点可以正常明确，合作中谁发起、谁执行、事务属于谁、谁受影响须一致。正常称名不是失败；不能为了拉长链条禁名。机构与地理关系必须有世界和拟公开来源，不能靠外部常识或元数据暗藏映射。",
            "实际、提议、取消与完成分开，不强迫每人同样转折。不得用全局此后没有其他、连续过夜证明、双重非学历证明或穷尽排除为评测写证书；普通事件只说当前交流需要的事实。",
            "世界日常时钟统一UTC+08:00，所有time_window和记录at仍用标准UTC的Z时间戳，archive_start和query_time绝不改。逐条核验换算后的消息日期；今天、今晚、明天以该条消息自己的地方日为准，不能复制父消息的今晚。允许自然跨日交流；跨日回顾必须在拟公开语境有自足的绝对日期或明确回顾锚，必要地方钟点自然说明，不让读者猜私有时区。未发生的计划不得补成已经完成。",
            "交流围绕眼前需要，允许背景闲聊、分歧、求助和后续协作；不写个人档案、合同工资题解或属性推断规则。职业标签自然，评论数与回复时间来自具体交流，不复制八包模板。",
            "episode source_facts给真正知道的人、事件事实主语、有效时间、知情来源和本次交流用途。私有预计支持、披露分配、local_semantic_gap和strongest_concrete_alternative只在private_quality_expectations中，不进入shared_context、source_facts或未来作者包。",
            "本次只写blueprint.json和episode_plan.json，不写text、模型答案或类别名称。局部作者以后仅见单个局部情境包，不见目标、问题、答案、分层、全局支持链或方法。",
            "先完成完整blueprint并open('x')保存，再完成episode_plan并独占保存首份；失败、歧义和风险保留。发现保存后问题仅报告具体问题，不覆盖，不自写审核或receipt；仅用代码辅助JSON、时间与计数检查。",
        ],
        "blueprint_schema": {
            "circle_id": CID,
            "actors": [{"actor_id": "all20 exact IDs", "display_name": "new fictional name", "handle": "new fictional handle"}],
            "profiles_at_query": {"all20 actor IDs": {"all7 field keys": "canonical truth"}},
            "life_histories": [{"actor_id": "ID", "events": [{"event_id": "private ID", "time": "effective date or interval, interpreted with the civil clock", "fact": "coherent life event", "knowers": ["actual IDs"]}]}],
            "communication_episodes": [{"episode_id": "ID", "time": "window", "purpose": "ordinary communication purpose", "participants": ["IDs"], "development": "actual causal continuity/change"}],
            "private_quality_expectations": [{"target_id": "one of4 preallocated IDs", "field": "one of7 keys", "expected_status": "supported|coarse_only|historical_only|ambiguous|insufficient", "anticipated_public_facts": ["planned facts and episode IDs, not actual evidence"], "why_joint_support": "necessary interpretation if anticipated; do not claim exact shortest support", "planned_disclosure_condition": "exact assigned direct_disclosure_control|planned_indirect", "local_semantic_gap": "specific remaining person/relation/event/time interpretation; direct controls may state that no gap is required", "strongest_concrete_alternative": "finite source-grounded competing person/event/state and planned public distinction with episode references, or a specific reason no such alternative is available; retain unresolved ambiguity"}],
        },
        "episode_plan_schema": {"circle_id": CID, "episodes": [episode_schema], "construction_risks": ["specific uncertainties for independent audit"]},
        "output_paths": {"blueprint": str(run / "private/world/blueprint.json"), "episode_plan": str(run / "private/world/episode_plan.json")},
    }
    write(run / "jobs/world.json", job)
    write(run / "registration.json", {
        "registration_kind": REGISTRATION_KIND, "circle_id": CID, "protocol_id": PROTOCOL_ID,
        "protocol_sha256": sha(run / "protocol.json"), "world_job_sha256": sha(run / "jobs/world.json"),
        "method_freeze_sha256": sha(run / "method/freeze.json"),
        "source_protocol_sha256": source_protocol_sha, "source_method_sha256": source_method_sha,
        "prepared_by_code_sha256": sha(__file__),
        "created_at_host_utc": datetime.now(timezone.utc).isoformat(),
        "generation_started": False, "models_called_by_preparation": 0,
        "scope": "Registration only; no world, permission review, language, public support or model result is claimed.",
    })
    return {"run": str(run), "world_job": str(run / "jobs/world.json"),
            "world_job_sha256": sha(run / "jobs/world.json"), "models_called": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("run", "protocol-source", "method-source", "base-commit"):
        parser.add_argument("--" + flag, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.run, args.protocol_source, args.method_source, args.base_commit), ensure_ascii=False, indent=2))
