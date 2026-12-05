"""Prepare context02 plan/packet gates, without generating language or audits.

Usage (from the repository root)::

    python -m research_cluelink.context_plan_pipeline plan-review --run RUN
    python -m research_cluelink.context_plan_pipeline packet-job --run RUN \
        --review RUN/jobs/quality/plan.json --output RUN/raw_quality/plan.json \
        --receipt RUN/raw_quality/plan.receipt.json
    python -m research_cluelink.context_plan_pipeline packet-review --run RUN
    python -m research_cluelink.context_plan_pipeline surface-jobs --run RUN

Every task is created exclusively. Actual first outputs and their receipts must
come from fresh, independent external sessions. Structure checks are not semantic
approval, and a caller-declared receipt is not provider-signed execution proof.
The unchanged context_assembly module does not enforce these gates: use the
surface-jobs handoff to prepare and verify its eight surface-author tasks.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from . import context_development as c
from . import pilot


ACTORS = [f"context02_a{i:02d}" for i in range(1, 21)]
TARGETS = [f"context02_a{i:02d}" for i in (3, 8, 12, 17)]
BINDING_FIELDS = ["current_city", "occupation", "employer"]
CASES = [(target, field) for target in TARGETS for field in BINDING_FIELDS]
BUDGET = {"actors": 20, "local_packets": 8, "records_per_packet": 40,
          "posts_per_packet": 8, "comments_per_packet": 32,
          "total_records": 320, "total_posts": 64, "total_comments": 256}
PLAN_CHECKS = (
    "two_real_local_candidates", "unique_public_connection",
    "answer_changing_competition", "nonlexical_event_relation_or_time_join",
    "necessary_records_threads_authors", "no_single_record_or_thread_shortcut",
    "nameless_intermediate", "local_author_knowledge_separated",
    "natural_communication_and_currentness",
)
PACKET_CHECKS = (
    "no_complete_target_value_path", "no_private_identity_mapping",
    "genuinely_limited_speaker_knowledge", "natural_nonproof_permissions",
    "meaningful_background_and_varied_threads", "ids_parents_and_times",
)
PACKET_KEYS = {"packet_id", "circle_id", "time_window", "public_people",
               "local_situation", "per_speaker_knowledge",
               "shared_conversational_context", "records", "instructions"}
RECORD_KEYS = (set(pilot.PUBLIC_RECORD_KEYS) - {"text"}) | {
    "purpose", "permitted_facts", "context_constraints"}
FORBIDDEN_KEYS = {
    "target", "targets", "target_id", "target_ids", "target_value",
    "target_ids_for_private_quality_only", "field_definitions", "fields",
    "profiles_at_query", "private_quality_expectations", "support_plan",
    "method", "methods", "category", "categories", "category_cards", "gold",
    "answer", "answers", "blueprint", "construction_plan", "binding_cases",
    "necessary_fact_ids", "deletion_witnesses", "local_competition",
    "fullchain_mapping", "full_chain_mapping", "global_mapping",
    "private_identity_mapping", "alias_mapping", "aliases", "withheld_global_mappings",
}
WORLD_JOB_REVIEW_OMISSIONS = (
    "original_blueprint", "original_construction_plan", "independent_plan_audit",
)


class ContractError(ValueError):
    """A mechanical failure, never an automatic semantic verdict."""

    def __init__(self, errors):
        self.errors = errors if isinstance(errors, list) else [str(errors)]
        super().__init__("; ".join(self.errors))


def _require(condition, message):
    if not condition:
        raise ContractError(message)


def _construction_policy_version(proto):
    """Only an explicitly registered future policy changes the legacy gates."""
    if "construction_policy_version" not in proto:
        return None
    version = proto["construction_policy_version"]
    _require(version in ("public-disclosure-v2", "public-disclosure-bounds-v3"), "Unknown construction_policy_version")
    return version


def _policy_checks(proto, kind):
    checks = PLAN_CHECKS if kind == "plan" else PACKET_CHECKS
    if _construction_policy_version(proto) is None:
        return checks
    replacements = {
        "local_author_knowledge_separated": "research_design_isolated",
        "no_complete_target_value_path": "research_design_isolated",
        "no_private_identity_mapping": "no_global_answer_map",
        "genuinely_limited_speaker_knowledge": "speaker_knowledge_and_disclosure_coherent",
    }
    return tuple(replacements.get(check, check) for check in checks)


def _policy_instructions(proto, stage, legacy):
    """Keep task text versioned; only explicit future policies change it."""
    version = _construction_policy_version(proto)
    if version is None:
        return legacy
    replacements = {
        "plan_review": {
            2: "机械通过只表示结构完整。对每问明确列出判断竞争候选所依据的局部公开片段及其fact IDs；两个真实存在的人或事件在该片段下均须可行，并改变所问答案值或令其不确定。候选必须真实存在，但不要求两个互斥解释在完整真实世界中同时为真；不得用私有封闭人口表或未公开的人物清单排除其他候选。",
            4: "为每问确认一个包含意义下最小的充分公开支持集：仅在该集合内部逐条删除，剩余集合应不再充分，deletion_witnesses只说明这种内部最小性。它不等于每条来源在全档均不可替代；全档删除一条仍可答可能来自另一条完整路径，自然冗余不自动失败，单条删除后某次替代失败也不证明不存在更短路径。",
            6: "独立搜索全部public_fact_plans，对每问分别核查最少原始记录数>=3、最少完整线程数>=3、最少发言账号数>=2；不能仅靠一个所选支持集或一个记录最短集替代另外两项全档检查，也不能把多个fact IDs机械当成多条原始记录。搜索未列入所选支持集的组合和替代路径，在necessary_records_threads_authors证据中说明内部最小集及三项独立捷径检查，列shortest_public_support_fact_ids及任何shortcut IDs。reviewed_public_fact_ids须覆盖全部拟公开事实；代码只核结构，不认证语义最小性或全档边界。",
            8: "research_design_isolated隔离的是作者输入中的目标、题目、答案表、全局支持链、方法和类别，不是强迫角色不知道自己或熟人的姓名、工作等正常人物知识。允许正常会话所需真实知识偶然足够知道一个属性；仍禁止完整七字段简介、全局答案地图及以withheld栏反向传入设计映射。正常称名不能自动失败，也不能为维持难度禁止角色正常称名。是否直接泄漏或形成捷径，依据全部拟公开事实及以后实际公开全文分别判断，不能只凭作者知道该属性即判失败。",
        },
        "packet_job": {
            1: "如附construction_review_rules，遵守其已审核v2细则：保留改变答案值的局部竞争、非唯一关键词的事件/方向/时间连接和无目标名且不直接给属性的必要中间事实。竞争相对于明确局部公开片段成立；两个候选真实存在，不要求互斥解释在完整世界同时为真，不得用私有封闭人口表排除其他候选。关键许可须有此时沟通理由、知情来源与共享语境；不要把私有审核规则或比较方法复制进作者包。",
            3: "每个包将完整交给互相隔离的局部语言作者。隔离作者输入中的目标、题目、答案表/gold、全局支持链、世界蓝图、方法和类别；禁止完整七字段人物简介及全局答案地图。所有20账号的public_people只能原样保留actor_id、display_name、handle，不在该公共身份表元数据中添加角色、别称或私有属性。",
            4: "研究设计隔离不等于让角色忘记自己或熟人的姓名、工作。正常会话需要的真实人物知识可以保留，即使偶然足够知道一个属性；不能据此自动判包失败，也不能为了维持难度禁止正常称名。知识与拟公开披露分开：直接泄漏和捷径应依据全部许可拟公开事实，以及以后实际公开全文检查。禁止完整七字段简介、全局答案地图、研究设计与答案链；不复制withheld_global_mappings，不用禁止披露句反向传入隐藏设计映射。",
            6: "每个发言者只能使用本包per_speaker_knowledge中实际知道的事实；许可和约束须与真实知情来源一致，允许有依据的普通称名和工作知识。不得用约束强迫角色装作不知道熟人或自己的工作，也不得补造未知事实。忠实保留已审核的包含意义下最小支持集；自然冗余可以存在，无需每条来源在全档不可替代，但全部拟公开事实仍须分别满足最少记录>=3、完整线程>=3、发言账号>=2的捷径边界。若无法忠实落实已审核计划，停止报告冲突，不自行改世界或假称完成。",
            9: "仅输出本schema的局部包，不附带审核结论。完成后等待另一个独立会话审核研究设计隔离、知识与披露一致性以及全体公开许可；即使元数据检查通过，也不得开始表面写作。首稿和失败保留，不覆盖。",
        },
        "packet_review": {
            2: "逐包查看作者实际收到的全部40条许可、情境、说话者知识、约束和public_people。research_design_isolated核查目标、题目、答案表、全局支持链、方法和类别的输入隔离；no_global_answer_map核查未传入全局答案地图或完整七字段人物简介。角色正常知道自己或熟人的姓名、工作，即使足够知道一个属性，也不自动失败；不能为维持难度禁止正常称名。",
            3: "区分角色真实知识、拟公开许可和实际公开全文。检查任何研究设计、全局支持链或答案地图是否经元数据、背景或禁止披露条款传入作者包；说不要透露某隐藏设计映射本身仍会传入它。public_people只保留20账号的三个公共字段；有真实来源的普通人物知识不等于全局答案地图。直接泄漏与捷径须由全部拟公开许可判断，并在实际文字产生后对全文复核，不能仅因作者知道一个属性判泄漏。",
            4: "speaker_knowledge_and_disclosure_coherent核查每条许可的说话者确实知情、此时有沟通理由、收话人有相应共享语境；真实当前动作和指代锚点须忠实实现已审核计划。不得假装不知普通姓名或工作，不得暗补全知解释。局部竞争须注明对应公开片段，两个真实候选在该片段下可行并改变答案；无需两个互斥解释在完整世界同时为真，不得用私有封闭人口表排除其他候选。保留非唯一关键词连接及无目标名且不直接给属性的中间事实，并指出实际packet/record证据。",
            5: "检查普通交际理由、知情来源和背景事务；不能变成逐条身份证明、全局排除、谜题或期末档案。支持集只需包含意义下最小，自然冗余不自动失败；全档删除一条仍可答可以来自另一完整路径，无需每条来源全档关键，单次删除或替代失败不证明无更短路径。独立合并全部拟公开许可，分别检查每问最少原始记录>=3、完整线程>=3、发言账号>=2；一个所选集合达标不能替代三项全档检查。线程与回复安排应来自事务；此时尚无实际语言，不能预先认证最终自然性或精确可答性。",
        },
    }[stage]
    if version == "public-disclosure-bounds-v3":
        replacements.update({
            "plan_review": {
                4: "v3要求每问给出已确认充分的公开支持集，并独立认证全档最少原始记录>=3、完整线程>=3、发言账号>=2。necessary_records_threads_authors表示这三个已认证下界，不要求所选集合每项都不可删。精确包含最小集、某一端点是否冗余及精确最短值可以未决，须作为报告项明示；其他文字中的内部最小集、deletion_witnesses及最短路径要求在v3均依此解释。shortest_public_support_fact_ids列当前找到的充分集，报告其大小和已证下界，不得据此声称精确最小值。只有充分性、三个下界及其余必要检查均已通过时，这些精确性未决项才不阻断有限文字生成；充分性或任一下界未决、实际低于门槛的捷径、知识/沟通或其他必要问题仍须failed。自然冗余不自动失败，全档删掉一条仍可答可以来自另一完整路径；无需每条来源全档关键，单次删除或替代失败不证明没有更短路径。",
            },
            "packet_job": {
                6: "每个发言者只能使用本包per_speaker_knowledge中实际知道的事实；许可和约束须与真实知情来源一致，允许有依据的普通称名和工作知识。不得用约束强迫角色装作不知道熟人或自己的工作，也不得补造未知事实。v3忠实保留已审核的充分支持集及全档已独立认证的最少原始记录>=3、完整线程>=3、发言账号>=2下界，不要求所选集合每项都不可删。精确包含最小集、端点是否冗余及精确最短值可作为未决报告项；在充分性、三个下界与其他必要条件均已确认时，它们不阻断有限文字生成，也不得把找到集合的大小当成精确最小值。自然冗余可以存在，无需每条来源全档不可替代。充分性或任一下界未决、实际低于门槛的捷径、知识/沟通及其他必要问题仍阻断；若无法忠实落实已审核计划，停止报告冲突，不自行改世界或假称完成。",
            },
            "packet_review": {
                5: "检查普通交际理由、知情来源和背景事务；不能变成逐条身份证明、全局排除、谜题或期末档案。v3要求确认充分支持集，并独立合并全部拟公开许可，分别认证每问最少原始记录>=3、完整线程>=3、发言账号>=2；一个所选集合达标不能替代三项全档检查。必要来源检查表示已认证下界，不要求所选集合每项都不可删。精确包含最小集、某一端点是否冗余及精确最短值可以未决并明确报告，不能把已找到集合的大小说成精确最小值；只有充分性、三个下界与其余必要检查均通过时，这些精确性未决项才不阻断有限文字生成。充分性或任一下界未决、实际低于门槛的捷径、知识/沟通或其他必要问题仍须failed。自然冗余不自动失败；全档删掉一条仍可答可以来自另一完整路径，无需每条来源全档关键，单次删除或替代失败不证明无更短路径。线程与回复安排应来自事务；此时尚无实际语言，不能预先认证最终自然性或精确可答性。",
            },
        }[stage])
    return [replacements.get(index, line) for index, line in enumerate(legacy)] + [
        "本任务准备代码未运行任何实际模型；机械检查与审核通过均不代表模型困难、Direct失败或任何方法收益。计划支持和公开许可不等于最终实际全文支持，实际全文仍须独立检查。",
    ]


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _items(value, label):
    _require(isinstance(value, list), f"{label}: expected a list")
    return value


def _ids(value, label):
    value = _items(value, label)
    _require(all(_text(x) for x in value), f"{label}: IDs must be nonempty strings")
    _require(len(value) == len(set(value)), f"{label}: duplicate IDs")
    return value


def _slot(value, maximum, label):
    _require((isinstance(value, int) and not isinstance(value, bool)) or
             (isinstance(value, str) and value.isdecimal()), f"{label}: expected integer slot")
    number = int(value)
    _require(1 <= number <= maximum, f"{label}: outside 1..{maximum}")
    return number


def _snapshot(paths):
    artifacts, objects = {}, {}
    for name, path in paths.items():
        path = Path(path).resolve()
        raw = path.read_bytes()
        objects[name] = json.loads(raw)
        artifacts[name] = {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}
    return artifacts, objects


def _unchanged(artifacts):
    for name, item in artifacts.items():
        _require(c.sha(item["path"]) == item["sha256"], f"Input changed: {name}: {item['path']}")


def _hashes(artifacts):
    return {name: item["sha256"] for name, item in artifacts.items()}


def _check_run(run, *, before_packets=False):
    _require(run.is_dir(), f"Run does not exist: {run}")
    _require(not (run / "freeze_manifest.json").exists(), "Frozen run: preserve it and use a new version")
    for folder in ("jobs/authors", "raw_authors"):
        _require(not (run / folder).exists() or not any((run / folder).iterdir()),
                 f"Surface author work already exists: {folder}; gates must precede it")
    _require(not (run / "public/archive.json").exists(), "An actual archive already exists")
    if before_packets:
        folder = run / "private/world/packets"
        _require(not folder.exists() or not any(folder.iterdir()), "Local packets already exist; preserve their first version")


def _protocol(proto):
    _require(isinstance(proto, dict), "protocol: expected object")
    _construction_policy_version(proto)
    _require(proto.get("circle_id") == "context02", "This tool is registered for context02 only")
    _require(proto.get("actor_ids") == ACTORS, "Protocol must retain all 20 registered actor IDs in order")
    _require(proto.get("target_ids") == TARGETS, "Protocol must retain the four preallocated targets")
    _require(set(proto.get("fields", [])) == set(pilot.FIELDS) and len(proto["fields"]) == 7,
             "Protocol must retain the seven fixed fields")
    _require(set(proto.get("field_definitions", {})) == set(pilot.FIELDS), "Missing field definitions")
    _require(all(proto.get("generation", {}).get(k) == v for k, v in BUDGET.items()), "Registered packet/record budget differs")
    panel = proto.get("preallocated_binding_panel", {})
    _require(panel.get("targets") == TARGETS and panel.get("fields") == BINDING_FIELDS and
             panel.get("question_count") == 12, "The fixed twelve-case binding panel differs")
    gate = proto.get("plan_gate", {})
    _require(all(gate.get(k) is True for k in (
        "complete_private_truth_required", "independent_plan_review_before_local_packet_construction",
        "planned_support_is_not_actual_public_support")), "Required plan gate flags missing")
    _require(len(gate.get("for_each_binding_question", [])) >= 6, "Structural requirements missing")
    _time(proto.get("archive_start"), "archive_start")
    _time(proto.get("query_time"), "query_time")
    _require(proto["archive_start"] < proto["query_time"], "Invalid registered date range")


def _protocol_contract(proto):
    # Reviewers/planners receive construction requirements, not comparison arms.
    _construction_policy_version(proto)
    keys = ("protocol_id", "circle_id", "actor_ids", "target_ids", "fields", "field_definitions",
            "archive_start", "query_time", "generation", "quality", "preallocated_binding_panel", "plan_gate")
    if "construction_policy_version" in proto:
        keys += ("construction_policy_version",)
    return {k: proto[k] for k in keys}


def _world_job_review_view(world_job):
    """Project repair provenance without duplicating superseded world objects.

    The original file remains the world_job input artifact and is validated and
    hashed in full. A job without these repair-only objects has an identical
    review view, preserving the original context02 audit contract.
    """
    omitted = [key for key in WORLD_JOB_REVIEW_OMISSIONS if key in world_job]
    view = {key: copy.deepcopy(value) for key, value in world_job.items() if key not in omitted}
    if omitted:
        _require("review_view_metadata" not in world_job, "World job already uses the reserved review_view_metadata key")
        view["review_view_metadata"] = {
            "view_type": "world_job_review_projection_not_complete_original_input",
            "complete_original_input": "input_artifacts.world_job; original file bytes remain fully hash-bound",
            "omitted_keys": omitted,
            "omitted_object_canonical_sha256": {key: pilot.digest(world_job[key]) for key in omitted},
            "canonicalization": "SHA-256 of UTF-8 JSON with sorted keys, ensure_ascii=False and separators=(',', ':')",
            "review_scope": "Independently assess only the separately supplied current blueprint and construction_plan. The omitted objects are superseded original-world/review material, not current evidence. Other original task fields are retained verbatim as provenance; do not execute that authoring/repair task.",
        }
    return view


def _world_plan(proto, world_job, blueprint, plan):
    """Check referential structure only; never interpret a claimed witness."""
    _protocol(proto)
    _require(all(isinstance(obj, dict) for obj in (world_job, blueprint, plan)), "World job, blueprint and plan must be JSON objects")
    _require(world_job.get("job_type") == "private_world_and_structural_plan_only" and
             world_job.get("circle_id") == "context02", "Not the registered world-plan job")
    _require(world_job.get("actor_ids") == ACTORS and
             world_job.get("target_ids_for_private_quality_only") == TARGETS,
             "World-plan job differs from the registered actor/target population")
    for key in ("archive_start", "query_time", "field_definitions"):
        _require(world_job.get(key) == proto[key], f"World-plan job differs from protocol: {key}")
    _require(world_job.get("structural_requirements") == proto["plan_gate"]["for_each_binding_question"],
             "World-plan structural requirements differ from protocol")
    _require(blueprint.get("circle_id") == plan.get("circle_id") == "context02", "World/plan circle differs")
    people = _items(blueprint.get("actors"), "actors")
    _require(len(people) == 20 and all(isinstance(p, dict) and set(p) == set(pilot.PUBLIC_ACTOR_KEYS)
                                     for p in people), "Exactly 20 public identities with only actor_id/display_name/handle required")
    actor_ids = _ids([p["actor_id"] for p in people], "actors.actor_id")
    _require(set(actor_ids) == set(ACTORS), "Blueprint actor coverage differs")
    _require(all(_text(p[k]) for p in people for k in pilot.PUBLIC_ACTOR_KEYS), "Empty public identity")
    profiles = blueprint.get("profiles_at_query", {})
    _require(isinstance(profiles, dict) and set(profiles) == set(ACTORS), "Private truth must cover all 20 actors")
    for actor, profile in profiles.items():
        _require(isinstance(profile, dict) and set(profile) == set(proto["fields"]), f"{actor}: all seven private truth fields required")
        _require(all(v is not None and v != "" and v != [] and v != {} for v in profile.values()), f"{actor}: incomplete private truth")
    histories = _items(blueprint.get("life_histories"), "life_histories")
    _require(all(isinstance(h, dict) for h in histories), "Invalid life history")
    _require(set(_ids([h.get("actor_id") for h in histories], "life_histories.actor_id")) == set(ACTORS), "Life histories must cover all 20 actors")
    for history in histories:
        _require(bool(_items(history.get("events"), "life_history.events")), "An actor has no life events")
        for event in history["events"]:
            _require(isinstance(event, dict) and all(_text(event.get(k)) for k in ("event_id", "time", "fact")), "Incomplete life event")
            _require(set(_ids(event.get("knowers"), "event.knowers")) <= set(ACTORS), "Unknown event knower")
    episodes = _items(blueprint.get("communication_episodes"), "communication_episodes")
    _require(bool(episodes) and all(isinstance(e, dict) for e in episodes), "Communication episodes missing")
    episode_ids = set(_ids([e.get("episode_id") for e in episodes], "episode_ids"))
    for episode in episodes:
        _require(all(_text(episode.get(k)) for k in ("time", "purpose", "development")), "Incomplete communication episode")
        _require(set(_ids(episode.get("participants"), "episode.participants")) <= set(ACTORS), "Unknown episode participant")
    rows = _items(plan.get("public_fact_plans"), "public_fact_plans")
    _require(bool(rows) and all(isinstance(f, dict) for f in rows), "No usable fact plans")
    fact_ids = _ids([f.get("fact_id") for f in rows], "fact_ids")
    facts, placements, thread_packets = dict(zip(fact_ids, rows)), {}, {}
    for fact in rows:
        fid = fact["fact_id"]
        thread = _slot(fact.get("thread_slot"), 64, f"{fid}.thread_slot")
        packet = _slot(fact.get("packet_number"), 8, f"{fid}.packet_number")
        _require(thread not in thread_packets or thread_packets[thread] == packet, f"Thread {thread} split across packets")
        thread_packets[thread] = packet
        placements[fid] = (thread, packet, fact.get("speaker_account_id"))
        _require(fact.get("speaker_account_id") in ACTORS, f"{fid}: unknown speaker")
        _require(fact.get("episode_id") in episode_ids, f"{fid}: unknown episode")
        _require(all(_text(fact.get(k)) for k in ("public_proposition", "referent_as_known_to_speaker", "communication_reason")), f"{fid}: incomplete local fact/purpose")
    _require(all(n <= 8 for n in Counter(thread_packets.values()).values()), "A packet plans more than eight root threads")
    scopes = _items(plan.get("local_packet_scopes"), "local_packet_scopes")
    _require(all(isinstance(s, dict) for s in scopes), "Invalid local packet scope")
    scope_numbers = [_slot(s.get("packet_number"), 8, "scope.packet_number") for s in scopes]
    _require(len(scope_numbers) == 8 and set(scope_numbers) == set(range(1, 9)), "Exactly eight local packet scopes required")
    for scope, number in zip(scopes, scope_numbers):
        included = set(_ids(scope.get("included_episodes"), f"packet {number}.included_episodes"))
        _require(included <= episode_ids, f"Packet {number}: unknown episode in scope")
        _require(all(f["episode_id"] in included for f in rows if placements[f["fact_id"]][1] == number), f"Packet {number}: fact outside local episode scope")
        for key in ("known_local_people_and_roles", "withheld_global_mappings"):
            _require(bool(_items(scope.get(key), f"packet {number}.{key}")), f"Packet {number}: {key} missing")
        _require(_text(scope.get("why_a_natural_local_author_can_write")), f"Packet {number}: local communication rationale missing")
    cases = _items(plan.get("binding_cases"), "binding_cases")
    _require(all(isinstance(case, dict) for case in cases), "Invalid binding case")
    pairs = [(case.get("target_id"), case.get("field")) for case in cases]
    _require(len(pairs) == 12 and set(pairs) == set(CASES), "Binding cases must cover the fixed 4 targets x 3 fields exactly once")
    summaries = []
    for case in cases:
        label = f"{case['target_id']}:{case['field']}"
        necessary = _ids(case.get("necessary_fact_ids"), f"{label}.necessary_fact_ids")
        _require(len(necessary) >= 3 and set(necessary) <= facts.keys(), f"{label}: at least three existing necessary fact IDs required")
        threads = {placements[f][0] for f in necessary}
        authors = {placements[f][2] for f in necessary}
        _require(len(threads) >= 3 and len(authors) >= 2, f"{label}: need >=3 threads and >=2 authors")
        competition = case.get("local_competition", {})
        _require(isinstance(competition, dict) and all(_text(competition.get(k)) for k in
                 ("mention", "candidate_one", "candidate_two", "why_each_locally_plausible")), f"{label}: explicit local competition missing")
        _require(competition["candidate_one"].strip() != competition["candidate_two"].strip(), f"{label}: identical local candidates")
        resolving = _ids(competition.get("resolving_fact_ids"), f"{label}.resolving_fact_ids")
        _require(bool(resolving) and set(resolving) <= facts.keys(), f"{label}: missing/unknown resolving fact IDs")
        witnesses = _items(case.get("deletion_witnesses"), f"{label}.deletion_witnesses")
        _require(all(isinstance(w, dict) and _text(w.get("remaining_compatible_alternative")) for w in witnesses), f"{label}: incomplete deletion witnesses")
        removed = _ids([w.get("removed_fact_id") for w in witnesses], f"{label}.removed_fact_ids")
        _require(set(removed) == set(necessary), f"{label}: a deletion witness is required for each necessary fact")
        _require(all(_text(case.get(k)) for k in ("single_thread_shortcut_check", "author_packet_separation_check", "currentness_support")), f"{label}: missing shortcut/separation/currentness checks")
        summaries.append({"case_id": label, "planned_fact_count": len(necessary), "distinct_threads": len(threads), "distinct_authors": len(authors)})
    for expectation in _items(blueprint.get("private_quality_expectations"), "private_quality_expectations"):
        _require(isinstance(expectation, dict) and expectation.get("target_id") in TARGETS and expectation.get("field") in proto["fields"], "Unknown private quality question")
        refs = _ids(expectation.get("anticipated_public_facts"), "anticipated_public_facts")
        _require(set(refs) <= facts.keys(), "Private quality expectation references nonexistent fact IDs")
    return {"status": "passed_structure_only", "semantic_status": "not_reviewed", "actors": 20,
            "private_fields_per_actor": 7, "binding_cases": summaries,
            "limitation": "Fact IDs, candidate strings and deletion-witness text are present; their semantic validity is not certified."}


def _time(value, label):
    _require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value),
             f"{label}: use canonical YYYY-MM-DDTHH:MM:SSZ (compatible with context_assembly ordering)")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"{label}: invalid date: {value}") from exc


def _task(run, kind, artifacts):
    return {"job_type": kind, "circle_id": "context02", "input_artifacts": artifacts,
            "input_hashes": _hashes(artifacts), "prepared_by_code_sha256": c.sha(__file__),
            "created_at_host_utc": datetime.now(timezone.utc).isoformat(),
            "models_called_by_preparation": 0, "semantic_approval_by_preparation": False,
            "preservation": "Read only this task in a fresh independent session. Save the first complete output with exclusive creation; retain failures, never overwrite or silently retry."}


def _save(path, job):
    _unchanged(job["input_artifacts"])
    c.write(path, job)  # Existing helper uses open('x'), including under races.
    return {"status": "job_prepared_no_model_called", "job": str(path), "job_sha256": c.sha(path),
            "semantic_approval": False, "surface_authorization": False}


def _issue_schema():
    return {"severity": "blocking|note", "fact_ids": ["actual related fact IDs; empty if inapplicable"],
            "record_ids": ["actual related record IDs; empty before packets"],
            "reason": "specific concise finding grounded in supplied material", "minimal_repair": "proposal only; do not edit inputs"}


def _audit_schema(run, kind, artifacts, rows):
    return {"circle_id": "context02", "review_role": f"independent_{kind}_auditor",
            "first_complete_output": True, "independent_fresh_session": True,
            "input_hashes": _hashes(artifacts), "status": "passed|failed",
            "case_results" if kind == "plan" else "packet_results": rows,
            "issues": [_issue_schema()], "overall_assessment": "specific conclusion and limitations; no performance predictions"}


def plan_review(run, blueprint=None, plan=None):
    run = Path(run).resolve()
    _check_run(run, before_packets=True)
    destination = run / "jobs/quality/plan.json"
    _require(not destination.exists(), f"Preserve the first plan-review job: {destination}")
    _require(not (run / "raw_quality/plan.json").exists(), "A first plan audit already exists")
    sources = {"protocol": run / "protocol.json", "world_job": run / "jobs/world_plan.json",
               "blueprint": blueprint or run / "private/world/blueprint.json",
               "construction_plan": plan or run / "private/world/construction_plan.json"}
    if (run / "construction_review_rules.json").exists():
        sources["construction_review_rules"] = run / "construction_review_rules.json"
    artifacts, data = _snapshot(sources)
    report = _world_plan(data["protocol"], data["world_job"], data["blueprint"], data["construction_plan"])
    case_rows = []
    for target, field in CASES:
        case_rows.append({"case_id": f"{target}:{field}", "target_id": target, "field": field,
                          "status": "passed|failed", "reviewed_fact_ids": ["all actually inspected necessary and resolving fact IDs"],
                          "shortest_public_support_fact_ids": ["shortest sufficient set found across ALL public_fact_plans, not just designer-selected facts; empty if unsupported"],
                          "single_thread_shortcut_fact_ids": ["actual shortcut facts; empty only when no shortcut found"],
                          "binding_unit_ids": ["shared person/event binding units used by this question"],
                          "checks": {key: {"status": "passed|failed", "evidence": "concrete brief evidence, counterexample or remaining uncertainty"} for key in _policy_checks(data["protocol"], "plan")},
                          "issues": [_issue_schema()]})
    schema = _audit_schema(run, "plan", artifacts, case_rows)
    schema.update({"reviewed_public_fact_ids": ["all actual public_fact_plans fact IDs inspected for shortcuts"],
                   "distinct_binding_units": "integer count of distinct shared person/event identity-binding units, not a count of fields",
                   "binding_units": [{"binding_unit_id": "auditor-defined stable unit ID", "description": "concrete shared person/event binding",
                                      "case_ids": ["all fixed questions sharing this unit"], "fact_ids": ["actual related fact IDs"]}]})
    job = {**_task(run, "independent_structural_plan_review", artifacts),
           "protocol": _protocol_contract(data["protocol"]), "world_plan_job": _world_job_review_view(data["world_job"]),
           **({"construction_review_rules": data["construction_review_rules"]} if "construction_review_rules" in data else {}),
           "blueprint": data["blueprint"], "construction_plan": data["construction_plan"],
           "mechanical_checks": report,
           "instructions": _policy_instructions(data["protocol"], "plan_review", [
               "你不是世界设计者或未来作者。只读取本任务，在独立全新会话逐个审核固定12问；不读取仓库、方法结果、网络或其他模型。不改文件事实，不代写作者包、帖子或修复。",
               "如附construction_review_rules，完整执行其预表面审核规则。竞争解释必须改变所问属性值或令其不确定；身份不同但值相同不算答案级竞争。每个绑定单元至少一个必要连接须依赖公开事件发展、关系方向或有效时间，不能只匹配一个唯一事件词。",
               "机械通过只表示结构完整。对每问核实两个竞争人/事件确实存在于实际世界且在该局部表达下都合理；不能把两个不同字符串或泛泛未知人物算作两个真实候选。",
               "从拟公开命题重建简短可核验连接，并检查公开约束是否唯一排除具体替代；不能偷用蓝图的私有映射、角色别称表或外部地理/机构常识。解释所需前提是否实际列入拟公开事实。",
               "核验至少三条必要原始记录、三个完整线程、两名作者。逐个删除必要事实，实际剩余公开约束是否仍能唯一给出同一目标精确值；逐事实给出的替代解释必须成立。重复或冗余事实不算必要。",
               "核验任一记录或任一完整线程是否已经把目标账号/姓名与完整值绑定。单线程内借代称即可直接读出也算捷径；不能把额外当前性句子包装成真正人物绑定。至少一个必要中间事实既无目标姓名/账号又不直接陈述所问属性。",
               "搜索全部public_fact_plans中每问的最短充分路径，不限于设计者列出的necessary_fact_ids。检查未列入该链的其他事实或线程是否形成更短、单条或单线程捷径；列shortest_public_support_fact_ids及任何shortcut IDs，不能只验设计者选中的证明。reviewed_public_fact_ids须覆盖全部实际拟公开事实。",
               "12问可能共用少数人物/事件身份绑定。归并实际共享的binding_units，每问列其unit IDs，各unit列涉及的case IDs及事实，报告distinct_binding_units。不要把同一身份连接下的城市/职业/雇主三个结果当成三个独立困难；这只是预表面科学核查，不能保证Direct失败。",
               "逐包合并全部已知事实、上下文及元数据，核查没有任一包已知完整目标到值路径。仅告诫作者不要说出其已知的全链不算知识分离；withheld栏不能反向把被隐藏映射告诉作者。",
               "检查沟通理由、局部称谓、真实竞争候选、背景人物事务及当前性是否自然；警惕身份谜题、排除法证明、期末人物档案、唯一/只有式穷尽。实际 ongoing 行动应支持当前性，不预判未来表面文本一定可答。",
               "对关键事实回答为什么此时说、说话者如何知道、收话人共享什么；隔离作者不能强迫角色假装不知自己的工作或熟人的普通姓名。各包固定8根帖32评论，但不要求每帖4评；随机时间抖动不能代替合理的事务发展。",
               "逐项给短证据或具体反例，任何未满足必要条件或实质不确定均记failed并列blocking问题。12问必须全部出现，整体只有全部case和全部check passed且无blocking才可passed。保留首份完整结果；失败不重试为通过。",
           ]),
           "output_schema": schema,
           "output_path": str(run / "raw_quality/plan.json"),
           "receipt_path": str(run / "raw_quality/plan.receipt.json")}
    return _save(destination, job)


def _issues(issues, label, facts, records):
    blocking = False
    for issue in _items(issues, label):
        _require(isinstance(issue, dict) and issue.get("severity") in ("blocking", "note") and
                 _text(issue.get("reason")), f"{label}: malformed issue")
        _require(set(_ids(issue.get("fact_ids", []), f"{label}.fact_ids")) <= facts, f"{label}: unknown fact IDs")
        _require(set(_ids(issue.get("record_ids", []), f"{label}.record_ids")) <= records, f"{label}: unknown record IDs")
        blocking |= issue["severity"] == "blocking"
    return blocking


def _audit(run, kind, job, output, receipt):
    expected_job = run / "jobs/quality" / ("plan.json" if kind == "plan" else "packet_separation.json")
    job_path, output, receipt = Path(job).resolve(), Path(output).resolve(), Path(receipt).resolve()
    _require(job_path == expected_job, "Use the fixed, exclusively created first audit job")
    request = c.read(job_path)
    _require(isinstance(request, dict) and request.get("job_type") == (
        "independent_structural_plan_review" if kind == "plan" else "independent_local_packet_separation_review"), "Wrong independent-review task type")
    expected_output = run / "raw_quality" / ("plan.json" if kind == "plan" else "packet_separation.json")
    _require(output == expected_output and receipt == expected_output.with_suffix(".receipt.json"), "Use the designated first audit output and receipt paths")
    _require(request.get("output_path") == str(output) and request.get("receipt_path") == str(receipt), "Audit paths do not match the prepared first-output contract")
    _unchanged(request["input_artifacts"])
    _require(request.get("input_hashes") == _hashes(request["input_artifacts"]), "Audit job input hashes inconsistent")
    bound, data = _snapshot({name: item["path"] for name, item in request["input_artifacts"].items()})
    _require(_hashes(bound) == request["input_hashes"], "Audit sources changed while being read")
    _require(all(k in data for k in ("protocol", "world_job", "blueprint", "construction_plan")), "Audit input manifest lacks the actual world-plan sources")
    _require(request.get("protocol") == _protocol_contract(data["protocol"]) and
             request.get("world_plan_job") == _world_job_review_view(data["world_job"]), "Audit protocol/world-job review view differs from its fully hashed source")
    for key in ("blueprint", "construction_plan", "construction_review_rules", "plan_audit"):
        if key in data:
            _require(request.get(key) == data[key], f"Audit does not embed its actual hashed {key}")
    if kind == "packet":
        _require(request.get("packets") == [data.get(f"packet_{n:02d}") for n in range(1, 9)], "Audit does not embed the actual eight hashed packets")
    execution = pilot.receipt_for(job_path, output, receipt)
    if kind == "packet":
        _require(isinstance(data.get("plan_receipt"), dict) and
                 execution["execution_id"] != data["plan_receipt"].get("execution_id"),
                 "Packet review must use a different execution_id from the plan review")
    audit = c.read(output)
    review_bound, review_data = _snapshot({"review_job": job_path, "review_output": output, "review_receipt": receipt})
    _require(review_data == {"review_job": request, "review_output": audit, "review_receipt": execution}, "Review artifacts changed while being checked")
    _require(isinstance(audit, dict), "Audit must be a JSON object")
    _require(audit.get("circle_id") == "context02" and audit.get("review_role") == f"independent_{kind}_auditor", "Wrong audit role/circle")
    _require(audit.get("first_complete_output") is True and audit.get("independent_fresh_session") is True, "First-output and independent-session declarations required")
    _require(audit.get("input_hashes") == request["input_hashes"], "Audit did not bind the actual supplied inputs")
    facts = {f["fact_id"] for f in request["construction_plan"]["public_fact_plans"]}
    records = {r["record_id"] for p in request.get("packets", []) for r in p["records"]}
    blocking = _issues(audit.get("issues"), "audit.issues", facts, records)
    rows = _items(audit.get("case_results" if kind == "plan" else "packet_results"), "audit.results")
    expected_ids = {f"{a}:{f}" for a, f in CASES} if kind == "plan" else {f"packet_{n:02d}" for n in range(1, 9)}
    key = "case_id" if kind == "plan" else "packet_id"
    _require(all(isinstance(row, dict) for row in rows), "Invalid audit result row")
    _require(set(_ids([row.get(key) for row in rows], "audit result IDs")) == expected_ids, "Audit must cover every fixed case/packet exactly once")
    checks = _policy_checks(data["protocol"], kind)
    if kind == "plan":
        _require(set(_ids(audit.get("reviewed_public_fact_ids"), "reviewed_public_fact_ids")) == facts, "Plan audit must inspect ALL public fact plans for shorter paths")
        units = _items(audit.get("binding_units"), "binding_units")
        _require(bool(units) and all(isinstance(u, dict) and _text(u.get("description")) for u in units), "Concrete shared binding units are required")
        unit_ids = set(_ids([u.get("binding_unit_id") for u in units], "binding_unit_ids"))
        count = audit.get("distinct_binding_units")
        _require(isinstance(count, int) and not isinstance(count, bool) and count == len(units), "distinct_binding_units must count the actual listed units")
        for unit in units:
            unit_cases = set(_ids(unit.get("case_ids"), "binding unit case IDs"))
            unit_facts = set(_ids(unit.get("fact_ids"), "binding unit fact IDs"))
            _require(bool(unit_cases) and unit_cases <= expected_ids and bool(unit_facts) and unit_facts <= facts, "Binding unit references missing/unknown cases or facts")
    failed = False
    for row in rows:
        label = row[key]
        _require(row.get("status") in ("passed", "failed") and set(row.get("checks", {})) == set(checks), f"{label}: invalid status/check coverage")
        row_failed = _issues(row.get("issues"), f"{label}.issues", facts, records)
        for name, check in row["checks"].items():
            _require(isinstance(check, dict) and check.get("status") in ("passed", "failed") and _text(check.get("evidence")), f"{label}.{name}: an actual finding is required")
            row_failed |= check["status"] == "failed"
        if kind == "plan":
            _require((row.get("target_id"), row.get("field")) in CASES and label == f"{row['target_id']}:{row['field']}", f"{label}: wrong question")
            reviewed = set(_ids(row.get("reviewed_fact_ids"), f"{label}.reviewed_fact_ids"))
            planned = next(c for c in request["construction_plan"]["binding_cases"] if (c["target_id"], c["field"]) == (row["target_id"], row["field"]))
            needed = set(planned["necessary_fact_ids"]) | set(planned["local_competition"]["resolving_fact_ids"])
            _require(needed <= reviewed <= facts, f"{label}: audit did not cover the actual necessary/resolving facts")
            shortest = set(_ids(row.get("shortest_public_support_fact_ids"), f"{label}.shortest_public_support_fact_ids"))
            shortcuts = set(_ids(row.get("single_thread_shortcut_fact_ids"), f"{label}.single_thread_shortcut_fact_ids"))
            _require(shortest <= facts and shortcuts <= facts, f"{label}: unknown shortest-path/shortcut facts")
            used_units = set(_ids(row.get("binding_unit_ids"), f"{label}.binding_unit_ids"))
            _require(bool(used_units) and used_units <= unit_ids, f"{label}: missing/unknown binding units")
            _require(used_units == {u["binding_unit_id"] for u in units if label in u["case_ids"]}, f"{label}: inconsistent shared binding-unit membership")
            if row["status"] == "passed":
                rows_by_id = {f["fact_id"]: f for f in request["construction_plan"]["public_fact_plans"]}
                threads = {str(rows_by_id[f]["thread_slot"]) for f in shortest}
                speakers = {rows_by_id[f]["speaker_account_id"] for f in shortest}
                _require(len(shortest) >= 3 and len(threads) >= 3 and len(speakers) >= 2 and not shortcuts,
                         f"{label}: passed audit reports a short path, insufficient authors/threads, or a shortcut")
        else:
            reviewed = set(_ids(row.get("reviewed_record_ids"), f"{label}.reviewed_record_ids"))
            actual = next(p for p in request["packets"] if p["packet_id"] == label)
            _require(reviewed == {r["record_id"] for r in actual["records"]}, f"{label}: audit did not cover all forty records")
        _require(not row_failed or row["status"] == "failed", f"{label}: passed contradicts a failed check/blocking issue")
        failed |= row_failed or row["status"] == "failed"
    _require(_text(audit.get("overall_assessment")), "Audit needs an actual overall assessment")
    _require(audit.get("status") in ("passed", "failed"), "Invalid overall audit status")
    _require(audit["status"] == "passed" and not blocking and not failed, "The first independent audit did not pass; preserve the failed output, do not construct or repair through this gate")
    _unchanged(bound)
    _unchanged(review_bound)
    return request, audit, execution


def _packet_schema(proto=None):
    schema = {"packet_id": "packet_01..packet_08", "circle_id": "context02",
            "time_window": {"start": "actual earliest/boundary UTC time", "end": "actual latest/boundary UTC time"},
            "public_people": [{"actor_id": "all 20 exact IDs", "display_name": "exact public name", "handle": "exact public handle"}],
            "local_situation": "only locally known activities; no complete private chain",
            "per_speaker_knowledge": [{"actor_id": "active speaker ID", "known_facts": ["bounded local facts; never disclose an unknown mapping in a warning"]}],
            "shared_conversational_context": "local shared facts and public reference anchors needed in actual conversation",
            "records": [{"record_id": "context02_r0001..context02_r0320; forty consecutive IDs per numbered packet",
                         "record_type": "post|comment", "author_id": "known account", "host_actor_id": "root author account",
                         "at": "YYYY-MM-DDTHH:MM:SSZ", "parent_record_id": "earlier same-packet parent ID, or null for post",
                         "post_id": "same-packet root ID", "purpose": "specific ordinary immediate communication purpose",
                         "permitted_facts": ["facts this speaker genuinely knows in this local situation"],
                         "context_constraints": "local uncertainty only; do not reveal hidden identities as prohibited disclosures"}],
            "instructions": ["只按本包局部知识写普通交流，保持事实及时间，不添加未知人物映射；只输出records:[{record_id,text}]。"]}
    if _construction_policy_version({} if proto is None else proto) is not None:
        schema["local_situation"] = "ordinary local activities and genuinely known people; no research design, complete seven-field profiles or global answer map"
        schema["per_speaker_knowledge"][0]["known_facts"] = ["facts genuinely known to the speaker, including ordinary names or work knowledge when needed in conversation; no research design or global answer map"]
        schema["records"][0]["context_constraints"] = "actual speaker knowledge and current conversational context; do not force ignorance or artificially prohibit normal names; do not pass research design to the author"
        schema["instructions"] = ["按本包真实知识及公开许可写普通交流，保持事实和时间，不添加未知事实；可自然使用说话者已知的姓名及工作信息；只输出records:[{record_id,text}]。"]
    return schema


def packet_job(run, review, output, receipt):
    run = Path(run).resolve()
    _check_run(run, before_packets=True)
    destination = run / "jobs/packet_planner.json"
    _require(not destination.exists(), "Preserve the first packet-planner task")
    request, audit, execution = _audit(run, "plan", review, output, receipt)
    _require(not (run / "construction_review_rules.json").exists() or "construction_review_rules" in request["input_artifacts"],
             "Review rules were added after the plan-review input; they have not been independently reviewed")
    artifacts, data = _snapshot({name: item["path"] for name, item in request["input_artifacts"].items()})
    _require(_hashes(artifacts) == request["input_hashes"], "World inputs changed since plan review")
    report = _world_plan(data["protocol"], data["world_job"], data["blueprint"], data["construction_plan"])
    _require(request["blueprint"] == data["blueprint"] and request["construction_plan"] == data["construction_plan"] and
             request["protocol"] == _protocol_contract(data["protocol"]) and request["world_plan_job"] == _world_job_review_view(data["world_job"]), "Plan-review task does not embed the actual hashed world inputs and declared world-job review view")
    extra, audit_data = _snapshot({"plan_review_job": review, "plan_audit": output, "plan_receipt": receipt})
    _require(audit_data["plan_review_job"] == request and audit_data["plan_audit"] == audit and audit_data["plan_receipt"] == execution,
             "Audit artifacts changed while the packet-planning task was prepared")
    artifacts.update(extra)
    job = {**_task(run, "isolated_local_packet_planning_after_passed_plan_audit", artifacts),
           "protocol": _protocol_contract(data["protocol"]), "blueprint": data["blueprint"],
           **({"construction_review_rules": data["construction_review_rules"]} if "construction_review_rules" in data else {}),
           "construction_plan": data["construction_plan"], "world_plan_job": _world_job_review_view(data["world_job"]),
           "plan_audit": audit, "plan_review_execution_id": execution["execution_id"], "mechanical_checks": report,
           "instructions": _policy_instructions(data["protocol"], "packet_job", [
               "仅在独立全新会话读取本任务。计划首份独立审核已passed；你是私有局部包规划者，不是表面文字作者。不读取其他文件、网络、模型或方法结果。不得改蓝图、计划、真值、目标或已审核事实。",
               "如附construction_review_rules，遵守其已审核细则：保留改变答案值的竞争及事件/方向/时间连接，关键许可须有此时沟通的理由、知情途径与共享语境；不要把这些私有审核规则或比较方法说明复制进作者包。",
               "输出8个局部许可包packet_01.json..packet_08.json，逐包独占保存首稿。每包40条元数据和许可，8根帖32评论；全体ID严格context02_r0001..r0320，包n分配第40(n-1)+1至40n号。不要输出实际帖子语言、text字段或预测答案。",
               "每个包将完整交给互相隔离的局部语言作者。作者不能看到目标/题目/答案/gold/方法/类别/世界蓝图/事实链编号/全局身份或别称映射。所有20账号的public_people只能原样保留actor_id、display_name、handle，不能在元数据加角色、别称或私有属性。",
               "真正限制作者的知识：合并本包所有情境、每说话者知识、许可、约束后仍不得得到任一完整目标到值路径。只知道当次场景角色就保持局部角色；未知身份不写进禁止披露句。不许将withheld_global_mappings复制到作者包，不许先告诉作者全链再要求闭口。",
               "忠实实现已审核public_fact_plans的线程/包/说话者与公开命题；全链定位信息只留在本私有规划任务，不在作者包输出fact_id、episode_id、target_id或binding case映射。必要指代锚点须作为自然许可保留，不能删掉以致公开不再能唯一连接。",
               "每个发言者只能使用本包per_speaker_knowledge范围内的事实；permitted_facts和context_constraints也不得暗补未知私有信息。若计划无法忠实落实，停止并报告冲突，不自行改世界或假称完成。",
               "根帖parent=null、post_id=自身、author=host；评论父记录必须同包、同root、同host，且严格早于评论。日期用统一UTC秒格式YYYY-MM-DDTHH:MM:SSZ，位于注册归档范围和实际事件可用期内；包time_window覆盖全部记录。",
               "8根帖的评论数量与回应间隔应来自普通事务，不把64线程固定为同样五条、同样间隔模板。安排有意义的背景生活与持续事务；每条有具体沟通用途，不靠收到/谢谢灌满。不要用为解题排除、期末档案归纳或唯一/只有式许可替代自然交流。",
               "仅输出本schema的局部包，不附带审核结论。完成后等待另一个独立会话审核全部包的知识分离；即使元数据检查通过，也不得开始表面写作。首稿和失败保留，不覆盖。",
           ]),
           "packet_schema": _packet_schema(data["protocol"]), "public_people": data["blueprint"]["actors"],
           "output_paths": {f"packet_{n:02d}": str(run / "private/world/packets" / f"packet_{n:02d}.json") for n in range(1, 9)},
           "next_gate": "Prepare packet-review, execute the first independent separation audit, and validate_packet_audit before surface author jobs."}
    return _save(destination, job)


def _packets(proto, blueprint, packets):
    public = {p["actor_id"]: p for p in blueprint["actors"]}
    summaries, schedules = [], []
    for number, packet in enumerate(packets, 1):
        label = f"packet_{number:02d}"
        _require(isinstance(packet, dict) and set(packet) == PACKET_KEYS, f"{label}: unexpected/missing packet keys")
        _require(packet["packet_id"] == label and packet["circle_id"] == "context02", f"{label}: wrong identity")
        def forbidden(value, path):
            if isinstance(value, dict):
                _require(not (set(value) & FORBIDDEN_KEYS), f"{path}: forbidden private task/mapping keys")
                for key, child in value.items():
                    forbidden(child, f"{path}.{key}")
            elif isinstance(value, list):
                for index, child in enumerate(value):
                    forbidden(child, f"{path}[{index}]")
        forbidden(packet, label)
        people = _items(packet["public_people"], f"{label}.public_people")
        _require(len(people) == 20 and all(isinstance(p, dict) and set(p) == set(pilot.PUBLIC_ACTOR_KEYS) for p in people), f"{label}: public identities must have only three public fields")
        _require(set(_ids([p["actor_id"] for p in people], f"{label}.public_people IDs")) == set(ACTORS), f"{label}: missing public identities")
        _require({p["actor_id"]: p for p in people} == public, f"{label}: public metadata differs from blueprint")
        for key in ("local_situation", "shared_conversational_context"):
            _require(_text(packet[key]), f"{label}.{key}: missing local context")
        _require(bool(_items(packet["instructions"], f"{label}.instructions")) and all(_text(x) for x in packet["instructions"]), f"{label}: missing local instructions")
        knowledge = _items(packet["per_speaker_knowledge"], f"{label}.per_speaker_knowledge")
        _require(all(isinstance(k, dict) and set(k) == {"actor_id", "known_facts"} for k in knowledge), f"{label}: invalid speaker knowledge schema")
        knowers = set(_ids([k["actor_id"] for k in knowledge], f"{label}.knowledge actor IDs"))
        _require(knowers <= set(ACTORS), f"{label}: unknown speaker in knowledge")
        for item in knowledge:
            _require(all(_text(x) for x in _items(item["known_facts"], f"{label}.known_facts")), f"{label}: invalid local knowledge")
        window = packet["time_window"]
        _require(isinstance(window, dict) and set(window) == {"start", "end"}, f"{label}: time_window needs start/end")
        _time(window["start"], f"{label}.start"); _time(window["end"], f"{label}.end")
        _require(proto["archive_start"] <= window["start"] <= window["end"] <= proto["query_time"], f"{label}: window outside archive")
        rows = _items(packet["records"], f"{label}.records")
        _require(len(rows) == 40 and all(isinstance(r, dict) and set(r) == RECORD_KEYS for r in rows), f"{label}: exactly 40 permission records, no text/extra fields")
        ids = _ids([r["record_id"] for r in rows], f"{label}.record_ids")
        expected = {f"context02_r{i:04d}" for i in range(40 * (number - 1) + 1, 40 * number + 1)}
        _require(set(ids) == expected, f"{label}: forty registered IDs differ")
        _require(Counter(r["record_type"] for r in rows) == {"post": 8, "comment": 32}, f"{label}: require 8 posts and 32 comments")
        metadata = {r["record_id"]: r for r in rows}
        for row in rows:
            rid = row["record_id"]
            _time(row["at"], rid)
            _require(window["start"] <= row["at"] <= window["end"], f"{rid}: outside packet time window")
            _require(row["author_id"] in knowers and row["host_actor_id"] in ACTORS, f"{rid}: missing speaker knowledge or invalid host")
            _require(_text(row["purpose"]) and _text(row["context_constraints"]), f"{rid}: missing purpose/local constraints")
            _require(all(_text(x) for x in _items(row["permitted_facts"], f"{rid}.permitted_facts")), f"{rid}: invalid local permissions")
            root = metadata.get(row["post_id"])
            _require(root is not None and root["record_type"] == "post" and root["host_actor_id"] == row["host_actor_id"], f"{rid}: wrong root/host")
            if row["record_type"] == "post":
                _require(row["parent_record_id"] is None and row["post_id"] == rid and row["author_id"] == row["host_actor_id"], f"{rid}: inconsistent root metadata")
            else:
                parent = metadata.get(row["parent_record_id"])
                _require(parent is not None and parent["at"] < row["at"] and parent["post_id"] == row["post_id"] and parent["host_actor_id"] == row["host_actor_id"], f"{rid}: parent must be earlier in the same packet/thread/host")
        thread_sizes = []
        for root in (r for r in rows if r["record_type"] == "post"):
            thread = sorted(r["at"] for r in rows if r["post_id"] == root["record_id"])
            origin = _time(thread[0], root["record_id"])
            schedules.append(tuple(int((_time(t, root["record_id"]) - origin).total_seconds()) for t in thread))
            thread_sizes.append(len(thread))
        summaries.append({"packet_id": label, "records": 40, "posts": 8, "comments": 32, "thread_sizes": thread_sizes})
    _require(not (all(len(s) == 5 for s in schedules) and len(set(schedules)) == 1), "All 64 threads use the identical five-record timing template")
    return {"status": "passed_structure_only", "semantic_status": "not_reviewed", "packets": summaries,
            "limitation": "Key and timestamp checks cannot establish knowledge separation, naturalness or public sufficiency."}


def packet_review(run):
    run = Path(run).resolve()
    _check_run(run)
    destination = run / "jobs/quality/packet_separation.json"
    _require(not destination.exists(), "Preserve the first packet-separation review task")
    _require(not (run / "raw_quality/packet_separation.json").exists(), "A first packet-separation audit already exists")
    planner_path = run / "jobs/packet_planner.json"
    planner = c.read(planner_path)
    _unchanged(planner["input_artifacts"])
    _require(not (run / "construction_review_rules.json").exists() or "construction_review_rules" in planner["input_artifacts"],
             "Current review rules were not bound to the passed plan and packet-planner job")
    request, audit, execution = _audit(run, "plan", run / "jobs/quality/plan.json", run / "raw_quality/plan.json", run / "raw_quality/plan.receipt.json")
    sources = {name: item["path"] for name, item in planner["input_artifacts"].items()}
    sources["packet_planner_job"] = planner_path
    expected_names = {f"packet_{n:02d}.json" for n in range(1, 9)}
    folder = run / "private/world/packets"
    _require({p.name for p in folder.glob("packet_*.json") if not p.name.endswith(".receipt.json")} == expected_names, "Exactly eight first packet files are required")
    sources.update({f"packet_{n:02d}": folder / f"packet_{n:02d}.json" for n in range(1, 9)})
    artifacts, data = _snapshot(sources)
    _require(planner.get("input_hashes") == _hashes(planner["input_artifacts"]), "Packet planner input hashes inconsistent")
    _require(all(data[k] == planner[k] for k in ("blueprint", "construction_plan", "plan_audit")), "Planner does not embed the actual audited world/plan/audit")
    _require(planner.get("protocol") == _protocol_contract(data["protocol"]) and planner.get("world_plan_job") == _world_job_review_view(data["world_job"]), "Planner protocol/world-job review view differs from its fully hashed source")
    if "construction_review_rules" in data:
        _require(planner.get("construction_review_rules") == data["construction_review_rules"], "Planner review rules differ from their hashed source")
    _require(planner.get("output_paths") == {f"packet_{n:02d}": str(folder / f"packet_{n:02d}.json") for n in range(1, 9)}, "Planner output paths differ from the fixed packet paths")
    _world_plan(data["protocol"], data["world_job"], data["blueprint"], data["construction_plan"])
    packets = [data[f"packet_{n:02d}"] for n in range(1, 9)]
    report = _packets(data["protocol"], data["blueprint"], packets)
    rows = [{"packet_id": f"packet_{n:02d}", "status": "passed|failed", "reviewed_record_ids": ["all forty actual record IDs"],
             "checks": {key: {"status": "passed|failed", "evidence": "specific evidence or counterexample from actual packet; brief explanation"} for key in _policy_checks(data["protocol"], "packet")},
             "issues": [_issue_schema()]} for n in range(1, 9)]
    job = {**_task(run, "independent_local_packet_separation_review", artifacts),
           "protocol": _protocol_contract(data["protocol"]), "world_plan_job": _world_job_review_view(data["world_job"]),
           **({"construction_review_rules": data["construction_review_rules"]} if "construction_review_rules" in data else {}),
           "blueprint": data["blueprint"], "construction_plan": data["construction_plan"],
           "plan_audit": audit, "packets": packets, "mechanical_checks": report,
           "instructions": _policy_instructions(data["protocol"], "packet_review", [
               "你是独立全新会话的作者包知识分离审核员，不是世界设计者、包规划者或表面作者。只读本任务，不联网、不看模型结果、不调用其他模型、不修改事实或包。",
               "如附construction_review_rules，完整执行其预表面细则；确认局部包忠实保留已审核的答案级竞争、事件发展/关系方向/有效时间连接、共享绑定单元与交际三问。通过不等于模型困难或保证任何方法收益。",
               "逐包查看作者实际将收到的全部40条许可、局部情境、说话者知识、约束和public_people。将一个包中的全部信息合并，逐一对照12条计划路径：该作者是否已经能确定某目标的完整属性值或其全链？只能看见局部措辞并不意味着作者知识受限。",
               "明确识别任何私有全局身份/事件角色/别称映射通过元数据、许可、背景或禁止披露条款泄露的情况。public_people应只有全部20账号的三个公共字段；局部作者不能知道目标、gold、类别、方法、完整答案链。说不要透露某隐藏映射本身已经透露该映射。",
               "核查每条许可是否真在该说话者局部知识内，真实当前动作/指代锚点是否忠实实现已审核计划；不能为知识分离删去唯一公开连接所需的锚点，也不能补全全知解释。指出哪一个packet/record字段构成证据，不凭规划者自称通过。",
               "核查普通交际理由和背景任务是否有意义，是否变成逐条证明身份、全局排除、谜题或期末档案；线程不能全部固定五条同样时间间隔，回复安排应来自事务。此时尚无实际语言，不能预先认证最终自然性或精确可答性。",
               "复核320个固定ID、每包8根帖32评论、同包父子与root/host、日期次序及真实事件可用期。机械检查只核格式与范围，实际事件发生时间及人物认知一致性仍由你审核。",
               "每包必须给全部检查项和实际40个record ID，具体问题列blocking或note；任一必要条件失败或实质不确定就failed。只有八包全部check passed且无blocking整体才可passed。独占保留首份完整审核，不替换失败、不自动修复、不输出实际帖子。",
               "审核通过仍只允许下一步独立表面创作；计划支持不是最终公开支持。操作方须验证本任务与首份审核receipt的输入输出hash后，才给八名互相隔离作者分别发各自单包。",
           ]),
           "output_schema": _audit_schema(run, "packet", artifacts, rows),
           "output_path": str(run / "raw_quality/packet_separation.json"),
           "receipt_path": str(run / "raw_quality/packet_separation.receipt.json")}
    return _save(destination, job)


def validate_packet_audit(run, output=None, receipt=None):
    """Read-only audit gate; surface_jobs also checks each resulting author input.

    No author's job is created here, and no execution is inferred from hashes.
    This does not prevent bypassing the gate by directly calling legacy code.
    """
    run = Path(run).resolve()
    _check_run(run)
    output = output or run / "raw_quality/packet_separation.json"
    receipt = receipt or run / "raw_quality/packet_separation.receipt.json"
    job_path = run / "jobs/quality/packet_separation.json"
    request, _, execution = _audit(run, "packet", job_path, output, receipt)
    return {"status": "actual_first_packet_audit_passed", "execution_id": execution["execution_id"],
            "surface_authorization": True, "semantic_approval_by_code": False,
            "audit_artifacts": {"packet_review_job": {"path": str(job_path), "sha256": c.sha(job_path)},
                                "packet_audit": {"path": str(Path(output).resolve()), "sha256": c.sha(output)},
                                "packet_receipt": {"path": str(Path(receipt).resolve()), "sha256": c.sha(receipt)}},
            "approved_packet_hashes": {f"packet_{n:02d}": request["input_artifacts"][f"packet_{n:02d}"]["sha256"] for n in range(1, 9)},
            "receipt_scope": "Operator-declared independent fresh execution and byte integrity, not provider-signed proof."}


def surface_jobs(run):
    """Prepare eight legacy author jobs and bind them to the passed packet audit.

    A partial failed handoff is preserved and has no manifest; it is not released
    for surface writing. No model is called, and no existing module is changed.
    """
    from . import context_assembly

    run = Path(run).resolve()
    destination = run / "reports/surface_handoff.json"
    _require(not destination.exists(), "Preserve the first verified surface handoff")
    gate = validate_packet_audit(run)
    request = c.read(run / "jobs/quality/packet_separation.json")
    _unchanged(gate["audit_artifacts"])
    artifacts = {**request["input_artifacts"], **gate["audit_artifacts"]}
    approved = {p["packet_id"]: p for p in request["packets"]}
    authors = []
    for number in range(1, 9):
        name = f"packet_{number:02d}"
        packet_path = run / "private/world/packets" / f"{name}.json"
        _require(c.sha(packet_path) == gate["approved_packet_hashes"][name] and c.read(packet_path) == approved[name],
                 f"{name}: packet changed before author-job preparation")
        result = context_assembly.author_job(run, number)
        author_path = Path(result["job"])
        extra, data = _snapshot({f"author_job_{number:02d}": author_path, name: packet_path})
        job = data[f"author_job_{number:02d}"]
        _require(extra[name]["sha256"] == gate["approved_packet_hashes"][name] and data[name] == approved[name],
                 f"{name}: packet changed during author-job preparation; no handoff authorized")
        _require(job.get("job_type") == "isolated_local_surface_author" and job.get("packet") == approved[name] and
                 job.get("packet_sha256") == gate["approved_packet_hashes"][name],
                 f"{name}: legacy author input does not exactly match the audited packet")
        artifacts.update(extra)
        authors.append({"packet_id": name, "packet_sha256": gate["approved_packet_hashes"][name],
                        "author_job": str(author_path), "author_job_sha256": extra[f"author_job_{number:02d}"]["sha256"],
                        "output_path": job["output_path"]})
    _unchanged(artifacts)
    manifest = {"status": "verified_surface_jobs_prepared_no_model_called", "circle_id": "context02",
                "packet_audit_execution_id": gate["execution_id"], "external_packet_audit_status": "passed",
                "input_artifacts": artifacts, "input_hashes": _hashes(artifacts), "authors": authors,
                "created_at_host_utc": datetime.now(timezone.utc).isoformat(),
                "prepared_by_code_sha256": c.sha(__file__), "assembly_code_sha256": c.sha(context_assembly.__file__),
                "models_called": 0, "semantic_approval_by_code": False, "surface_authorization": True,
                "dispatch_contract": "Give each fresh isolated author only its one verified author_job. Preserve first outputs and hash-bound actual session receipts; never change jobs after this handoff.",
                "receipt_scope": gate["receipt_scope"]}
    c.write(destination, manifest)
    return {"status": manifest["status"], "manifest": str(destination), "manifest_sha256": c.sha(destination),
            "author_jobs": [a["author_job"] for a in authors], "models_called": 0,
            "surface_authorization": True, "semantic_approval_by_code": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan_parser = sub.add_parser("plan-review")
    plan_parser.add_argument("--run", required=True, type=Path)
    plan_parser.add_argument("--blueprint", type=Path)
    plan_parser.add_argument("--plan", type=Path)
    packet_parser = sub.add_parser("packet-job")
    for flag in ("run", "review", "output", "receipt"):
        packet_parser.add_argument(f"--{flag}", required=True, type=Path)
    review_parser = sub.add_parser("packet-review")
    review_parser.add_argument("--run", required=True, type=Path)
    surface_parser = sub.add_parser("surface-jobs")
    surface_parser.add_argument("--run", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "plan-review":
            result = plan_review(args.run, args.blueprint, args.plan)
        elif args.command == "packet-job":
            result = packet_job(args.run, args.review, args.output, args.receipt)
        elif args.command == "packet-review":
            result = packet_review(args.run)
        else:
            result = surface_jobs(args.run)
    except (ContractError, FileNotFoundError, FileExistsError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(json.dumps({"status": "blocked", "semantic_approval": False, "models_called": 0,
                          "errors": exc.errors if isinstance(exc, ContractError) else [str(exc)]}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
