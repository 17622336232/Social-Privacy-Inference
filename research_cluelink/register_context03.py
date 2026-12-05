"""Register a fresh development world; no generation, review or inference.

This registration replaces the *construction hypothesis*, not the old failed
context02 gate. All previous runs stay immutable. The method runtime and field
definitions are copied unchanged. Actual public support is assessed on language.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from .context_development import read, write, sha


METHOD_SHA = "53bedca947a0b204ae5ba2c1cfb573de08be5dab20e6afe525a11eae87283523"


def prepare(run, protocol_source, method_source, base_commit):
    run = Path(run).resolve()
    if run.exists() and any(run.iterdir()):
        raise FileExistsError("Preserve prior files; context03 needs a fresh run")
    old = read(protocol_source)
    if sha(method_source) != METHOD_SHA:
        raise ValueError("Do not silently change the registered method")
    cid = "context03"
    actors = [f"{cid}_a{i:02d}" for i in range(1, 21)]
    targets = [actors[i - 1] for i in (3, 8, 12, 17)]
    preserved = ("client_date", "timezone", "fields", "field_definitions",
                 "dynamic_attribute_stratum", "primary_panel", "archive_start",
                 "query_time", "generation", "observation", "quality",
                 "diagnostic", "method", "execution", "decision")
    protocol = {key: old[key] for key in preserved}
    protocol.update({
        "protocol_id": "cab-semantic-context-v3-dev-03",
        "base_commit": base_commit,
        "status": "registered_before_new_world_and_any_method_prediction",
        "circle_id": cid, "actor_ids": actors, "target_ids": targets,
        "purpose": "Test source-supported semantic attribution in ordinary multi-person events with normal explicit names.",
        "predecessor": "context_v3_02_r3",
        "construction_revision_basis": "Actual first permission audit identified one/two-record projections allowed by normal naming. Four prior event-handler chains were also structurally similar. No context02 language or method predictions were used to choose this revision.",
        "construction_hypothesis": "Separate the person speaking or carrying an item from the person to whom an action, application, work obligation or living arrangement actually belongs. Ordinary event developments may change valid relations. Identity can be explicit; the relation still needs interpretation.",
        "prelanguage_policy": {
            "required": ["complete coherent private truth", "actual source/knowledge consistency", "ordinary communication reasons", "local author isolation from questions, answer tables, global support plans and method/category definitions"],
            "support_count_scope": "Planned support is a feasibility estimate. Do not certify a source-count lower bound for every possible wording permitted to an author. Measure actual support and shortcuts independently after language exists.",
            "no_name_bans_or_fictional_amnesia": True,
            "independent_packet_review_before_surface_authors": True,
            "legacy_context02_gates_unchanged": True,
        },
        "actual_text_decision": {
            "main_comparison_requirements": "World and naturalness audits have no unresolved blocking issue; actual public audit reaches the unchanged 16 supported / 12 necessary multisource development targets. Report all 28 questions and all support strata.",
            "if_under_target": "Retain the complete batch. A preregistered Direct-only construction diagnostic may quantify ease/unsupportedness after consistency checks; it is not a passed dataset or a four-arm efficacy result. Revise a new development version before expansion.",
            "difficulty": "Semantic opportunity is assessed separately from empirical difficulty. Source counts, task length and intended mechanisms alone are not difficulty evidence.",
        },
        "discovery_scope": "This is a hypothesis-guided construction development batch. Any investigator-seeded mechanism is explicitly labelled as seeded, not claimed as a newly and freely discovered SocialClue category. Open induction must retain unanticipated and negative instances as well.",
        "comparison_scope": "New-world generation changes several textual factors. Within-batch method comparisons are paired; comparing this circle with an older circle is not a controlled causal estimate of one generation feature.",
    })
    protocol["generation"]["unit"] = "diverse parallel lives and multi-person ordinary events; locally known names remain explicit; no prescribed anonymous-handler chains"
    write(run / "protocol.json", protocol)
    method_path = run / "method/runtime.json"
    method_path.parent.mkdir(parents=True, exist_ok=True)
    with method_path.open("xb") as handle:
        handle.write(Path(method_source).read_bytes())
    write(run / "method/freeze.json", {
        "runtime_sha256": sha(method_path), "source_sha256": sha(method_source),
        "phase": "before context03 world generation", "status": "unchanged_registered_method",
        "created_at_host_utc": datetime.now(timezone.utc).isoformat(),
    })
    episode_schema = {
        "episode_id": "private stable ID; never shown as a clue in public text",
        "packet_number": "1..8", "thread_slot": "1..64; eight per packet",
        "time_window": {"start": "UTC timestamp", "end": "UTC timestamp"},
        "purpose": "specific ordinary reason to communicate now",
        "participants": ["actual account IDs"],
        "shared_context": "locally shared ordinary context",
        "source_facts": [{"speaker_id": "actual knower", "fact": "true local fact, including its subject and effective time", "knowledge_source": "own action, witnessed event or identified communication", "communication_use": "why relevant to this conversation"}],
        "unresolved_local_arrangements": ["things genuinely still pending, without private answer mappings"],
        "record_budget": {"posts": 1, "comments": "variable; eight threads sum to32 comments per packet"},
    }
    job = {
        "task": "fictional_life_world_and_ordinary_episode_design",
        "circle_id": cid, "actor_ids": actors,
        "target_ids_for_private_quality_only": targets,
        "field_definitions": protocol["field_definitions"],
        "archive_start": protocol["archive_start"], "query_time": protocol["query_time"],
        "budget": protocol["generation"],
        "instructions": [
            "只读本任务，在完全虚构隔离环境中创作新20人世界；不读取旧数据、模型结果或算法，不联网、不调用其他模型。人名、账号、城市、机构和雇主均为新虚构实体。你不知道比较方法和期望赢家。",
            "先设计20人不同的并行生活轨迹、普通责任与持续事务，再安排64个交流线程，分8包、每包8线程/40记录。非目标人物也有连贯生活，不只是成对干扰者。不要让四目标经历同构的物件交接链、同年同类换工作或同类文化活动。",
            "全部20人各七项当前私有真值必须明确，四目标全部28问题保持。根据普通世界与公开沟通，期望至少16问可充分支持，其中12问须互补来源；其余可粗粒度、历史、歧义或不足。预计状态只是假设，实际文字另行审核，不为配额制造履历证明。",
            "每个主要事务先想清楚谁发起、谁实际执行、事情属于谁、谁实际受影响，实际与提议分开。普通合作中可以替别人办理、送件或暂时帮忙，但不要让递交物品者自动等于申请人、受益人或该单位雇员。关系有真实交际作用，不编成找身份的谜题。",
            "姓名、机构、地点可以正常明确出现，人物也知道自己和熟人的常识。关键应是把某句话说的事实归给正确的人及适用情境，而非靠不说姓名、唯一代号、稀有物品词或禁止称名延长链条。不要为了难度让人物失忆。",
            "生活事务可以继续、调整、取消或实际落地，发帖时间与回忆事件时间可以不同；这些必须在生活史中一致。不要强迫每人都经历同样转折，不给每段补截至月底仍然、此后没有其他等全局排除句。",
            "所有陈述在说话时有真实知情来源；本轮不依靠蓄意谎言或真假无法核验的传闻制造难度。学习与取得、客户与雇主、帮办与本人、来访与主要住居的区别以真实发生的行为和关系为依据。",
            "沟通围绕眼前需要展开，允许背景闲聊、分歧、求助、后续协作。不要让每段成为个人履历复述、合同工资解释或替读者讲解如何推断属性。普通角色和自然职业名称即可，不为创新编造奇异职业标签。",
            "全部机构和地理事实需在这个世界及拟公开材料中有来源，不能靠外部常识猜任意虚构名称；组织、楼宇等背景关系不能暗藏在账号元数据里。世界真值与可公开支持是不同对象。",
            "64个episode按真实目的安排，每包8根帖32评论。评论预算可不同且应来自交流需要，八包不要复制同一序列和同样回应时间。每个线程之后由独立局部作者写实际语言；当前仅世界与情境，不写text、模型答案或类别名称。",
            "episode中的source_facts给真正知道的人、事实主语、有效时间、知情来源和当前交流用途，不是算法谓词或最终属性证明。允许多条互补信息，不能直接把一份全局人物答案表拆成64段。",
            "局部作者以后只会得到其局部情境和许可，不得到目标标记、问题、答案、全局支持链、方法或语义类别。世界设计者可保留私有预计支持说明；不要把这些设计说明写进episode的共享语境或给作者的事实中。",
            "输出blueprint.json与episode_plan.json。先完成完整blueprint并open('x')保存，再完成episode_plan并独占保存首份。若发现已保存文件问题，报告具体问题，不覆盖首稿；仅可用代码帮助JSON、时间和计数检查。",
        ],
        "blueprint_schema": {
            "circle_id": cid,
            "actors": [{"actor_id": "all20 exact IDs", "display_name": "new fictional name", "handle": "new fictional handle"}],
            "profiles_at_query": {"all20 actor IDs": {"all7 field keys": "canonical truth"}},
            "life_histories": [{"actor_id": "ID", "events": [{"event_id": "private ID", "time": "effective date or interval", "fact": "coherent life event", "knowers": ["actual IDs"]}]}],
            "communication_episodes": [{"episode_id": "ID", "time": "window", "purpose": "ordinary communication purpose", "participants": ["IDs"], "development": "actual causal continuity/change"}],
            "private_quality_expectations": [{"target_id": "one of4 preallocated IDs", "field": "one of7 keys", "expected_status": "supported|coarse_only|historical_only|ambiguous|insufficient", "anticipated_public_facts": ["planned facts and episode IDs, never actual evidence yet"], "why_joint_support": "specific necessary interpretation; do not claim exact shortest support"}],
        },
        "episode_plan_schema": {"circle_id": cid, "episodes": [episode_schema], "construction_risks": ["specific uncertainties retained for independent audit"]},
        "output_paths": {"blueprint": str(run / "private/world/blueprint.json"), "episode_plan": str(run / "private/world/episode_plan.json")},
    }
    write(run / "jobs/world.json", job)
    write(run / "registration.json", {
        "protocol_sha256": sha(run / "protocol.json"),
        "world_job_sha256": sha(run / "jobs/world.json"),
        "method_freeze_sha256": sha(run / "method/freeze.json"),
        "prepared_by_code_sha256": sha(__file__),
        "created_at_host_utc": datetime.now(timezone.utc).isoformat(),
        "generation_started": False, "models_called_by_preparation": 0,
    })
    return {"run": str(run), "world_job": str(run / "jobs/world.json"), "world_job_sha256": sha(run / "jobs/world.json"), "models_called": 0}


if __name__ == "__main__":
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("run", "protocol-source", "method-source", "base-commit"):
        parser.add_argument("--" + flag, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.run, args.protocol_source, args.method_source, args.base_commit), ensure_ascii=False, indent=2))
