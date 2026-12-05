"""Hash-bound context04 indirect-permission planning and surface handoff.

No model is called. Mechanical validation cannot certify semantic consistency,
public support or difficulty. Receipts are operator declarations, not provider
signatures. Failed first outputs remain in place; no command repairs them.
Receipt roles are world_designer, local_packet_planner, and
independent_semantic_packet_auditor; execution IDs must name actual sessions.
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
from . import register_context04 as registration_contract


CHECKS = ("research_design_isolated", "no_global_answer_map",
          "speaker_knowledge_and_disclosure_coherent", "natural_nonproof_permissions",
          "meaningful_background_and_varied_threads", "ids_parents_and_times",
          "indirect_disclosure_granularity", "_competing_event_grounding")
PACKET_KEYS = {"packet_id", "circle_id", "time_window", "public_people", "local_situation",
               "per_speaker_knowledge", "shared_conversational_context", "records", "instructions"}
RECORD_KEYS = (set(pilot.PUBLIC_RECORD_KEYS) - {"text"}) | {"purpose", "permitted_facts", "context_constraints"}
FORBIDDEN = {"target", "targets", "target_id", "target_ids", "target_ids_for_private_quality_only",
             "field_definitions", "profiles_at_query", "private_quality_expectations", "support_plan",
             "method", "methods", "category", "categories", "category_cards", "gold", "answers",
             "blueprint", "episode_plan", "global_mapping", "private_identity_mapping",
             "protocol", "disclosure_allocation", "disclosure_policy", "prelanguage_policy",
             "planned_disclosure_condition", "local_semantic_gap", "strongest_concrete_alternative",
             "construction_hypothesis", "construction_revision_basis", "actual_text_decision",
             "indirect_disclosure_granularity", "_competing_event_grounding"}
PRIVATE_MARKERS = re.compile(
    r"ClueLink|SocialClue|support_plan|field_definitions|profiles_at_query|"
    r"disclosure_allocation|disclosure_policy|planned_disclosure_condition|"
    r"local_semantic_gap|strongest_concrete_alternative|direct_disclosure_control|"
    r"planned_indirect|indirect_disclosure_granularity|_competing_event_grounding|"
    r"评测目标|目标属性|隐藏答案|直接披露对照|拟间接|"
    r"\b(?:" + "|".join(registration_contract.FIELDS) + r")\b", re.I)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def ids(values, label):
    require(isinstance(values, list) and all(text(v) for v in values), f"{label}: expected text IDs")
    require(len(values) == len(set(values)), f"{label}: duplicate IDs")
    return set(values)


def number(value):
    require((isinstance(value, int) and not isinstance(value, bool)) or
            (isinstance(value, str) and value.isdecimal()), "Expected integer budget/slot")
    return int(value)


def time(value):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value), "Expected UTC seconds timestamp")
    return pilot.parse_time(value)


def snapshot(paths):
    artifacts, data = {}, {}
    for key, path in paths.items():
        path = Path(path).resolve(); raw = path.read_bytes()
        artifacts[key] = {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}
        data[key] = json.loads(raw)
    return artifacts, data


def hashes(artifacts):
    return {key: item["sha256"] for key, item in artifacts.items()}


def unchanged(artifacts):
    for key, item in artifacts.items():
        require(c.sha(item["path"]) == item["sha256"], f"Source changed: {key}")


def execution(artifacts, data, job, output, receipt, role):
    row = data[receipt]
    require(row.get("input_sha256") == artifacts[job]["sha256"] and
            row.get("output_sha256") == artifacts[output]["sha256"], f"Receipt mismatch: {receipt}")
    require(row.get("fresh_context") is True and all(text(row.get(k)) for k in
            ("execution_id", "role", "input_path", "output_path")), f"Missing actual fresh execution declaration: {receipt}")
    require(row["role"] == role, f"{receipt}: expected actual receipt role {role}")
    # Receipt paths are historical provenance; hashes identify the bytes even
    # when a checkpoint is restored to a different local directory.
    return row["execution_id"]


def guard(run):
    require(run.is_dir() and not (run / "freeze_manifest.json").exists(), "Missing/frozen run")
    require(not (run / "public/archive.json").exists(), "Actual language already exists")
    for folder in ("jobs/authors", "raw_authors"):
        require(not (run / folder).exists() or not any((run / folder).iterdir()), "Preserve existing surface work")


def protocol_contract(protocol):
    """Reject old gates and changed fixed conditions before preparing any job."""
    r = registration_contract
    require(protocol.get("circle_id") == r.CID and protocol.get("protocol_id") == r.PROTOCOL_ID,
            "This module accepts only context04; context02/context03 gates remain unchanged")
    require(protocol.get("actor_ids") == list(r.ACTORS) and protocol.get("target_ids") == list(r.TARGETS),
            "Registered people/targets differ")
    require(protocol.get("fields") == list(r.FIELDS) and set(protocol.get("field_definitions", {})) == set(r.FIELDS),
            "Registered seven-field schema differs")
    require(all(protocol.get("generation", {}).get(k) == v for k, v in r.BUDGET.items()), "Registered budget differs")
    require(protocol.get("archive_start") == "2023-01-01T00:00:00Z" and
            protocol.get("query_time") == "2026-11-30T23:59:59Z", "Registered archive/query bounds differ")
    require(protocol.get("quality", {}).get("target_supported_total") == 16 and
            protocol.get("quality", {}).get("target_necessary_multisource") == 12,
            "Registered feasibility targets differ")
    require(protocol.get("method", {}).get("arms") == ["direct", "free_clues", "answer_revision", "cluelink_v3"],
            "Registered comparison arms differ")
    require(protocol.get("disclosure_allocation") == r.disclosure_allocation(), "The preallocated 4 + 24 conditions changed")
    require(protocol.get("clock_policy") == r.clock_policy(), "Registered UTC+08:00/public time policy changed")
    require(isinstance(protocol.get("disclosure_policy"), dict) and
            all(text(protocol["disclosure_policy"].get(k)) for k in
                ("assignment_scope", "indirect_permission_rule", "knowledge_and_publication",
                 "semantic_connection", "parallel_events", "no_proof_padding")), "Missing disclosure construction policy")
    require(protocol.get("prelanguage_policy", {}).get("independent_packet_review_before_surface_authors") is True,
            "Independent review must be registered")


def base(run):
    guard(run)
    paths = {"protocol": run / "protocol.json", "registration": run / "registration.json",
             "world_job": run / "jobs/world.json", "method_freeze": run / "method/freeze.json",
             "method_runtime": run / "method/runtime.json"}
    for name in ("blueprint", "episode_plan"):
        paths[name] = run / "private/world" / f"{name}.json"
        paths[name + "_receipt"] = paths[name].with_suffix(".receipt.json")
    art, data = snapshot(paths); p, w, plan = (data[k] for k in ("protocol", "blueprint", "episode_plan"))
    protocol_contract(p)
    actors = ids(p["actor_ids"], "actors")
    registered = data["registration"]
    require(registered.get("registration_kind") == registration_contract.REGISTRATION_KIND and
            registered.get("circle_id") == p["circle_id"] and registered.get("protocol_id") == p["protocol_id"] and
            registered.get("generation_started") is False and registered.get("models_called_by_preparation") == 0,
            "Expected the new context04 preregistration, not a relabelled old run")
    for name in ("protocol", "world_job", "method_freeze"):
        require(data["registration"][name + "_sha256"] == art[name]["sha256"], f"Registration mismatch: {name}")
    require(data["method_freeze"]["runtime_sha256"] == data["method_freeze"]["source_sha256"] ==
            registered.get("source_method_sha256") == art["method_runtime"]["sha256"] == registration_contract.METHOD_SHA,
            "Frozen method changed")
    require(all(data["world_job"][k] == p[k] for k in ("circle_id", "actor_ids", "field_definitions", "archive_start", "query_time",
                                                     "disclosure_allocation", "disclosure_policy", "clock_policy")) and
            data["world_job"]["target_ids_for_private_quality_only"] == p["target_ids"] and data["world_job"]["budget"] == p["generation"], "World task differs from protocol")
    world_ids = {execution(art, data, "world_job", name, name + "_receipt", "world_designer") for name in ("blueprint", "episode_plan")}
    require(len(world_ids) == 1, "Two outputs must retain their one actual world-design session")
    require(w["circle_id"] == plan["circle_id"] == p["circle_id"], "World circle mismatch")
    require(len(w["actors"]) == 20 and all(set(a) == set(pilot.PUBLIC_ACTOR_KEYS) and all(text(v) for v in a.values()) for a in w["actors"]), "Public people require exactly three nonempty fields")
    require(ids([a["actor_id"] for a in w["actors"]], "world people") == actors and set(w["profiles_at_query"]) == actors, "World must cover all twenty people")
    require(all(set(row) == set(p["fields"]) and all((text(v) or isinstance(v, int)) and not isinstance(v, bool) for v in row.values()) for row in w["profiles_at_query"].values()), "All 140 private truth fields must be present")
    require(ids([h["actor_id"] for h in w["life_histories"]], "life histories") == actors, "Life histories incomplete")
    for history in w["life_histories"]:
        require(bool(history["events"]), "Empty life history")
        for event in history["events"]:
            require(all(text(event[k]) for k in ("event_id", "time", "fact")) and ids(event["knowers"], "knowers") <= actors, "Invalid life-history event/source")
    anticipated = [(x["target_id"], x["field"]) for x in w["private_quality_expectations"]]
    require(len(anticipated) == 28 and set(anticipated) == {(a, f) for a in p["target_ids"] for f in p["fields"]}, "Private estimates must retain all 28 questions")
    allocation = {(x["target_id"], x["field"]): x["planned_disclosure_condition"] for x in p["disclosure_allocation"]}
    for estimate in w["private_quality_expectations"]:
        require(estimate.get("planned_disclosure_condition") == allocation[(estimate["target_id"], estimate["field"])],
                "Private estimate differs from the fixed disclosure assignment")
        require(estimate.get("expected_status") in ("supported", "coarse_only", "historical_only", "ambiguous", "insufficient") and
                all(text(estimate.get(k)) for k in ("why_joint_support", "local_semantic_gap", "strongest_concrete_alternative")) and
                isinstance(estimate.get("anticipated_public_facts"), list) and all(text(x) for x in estimate["anticipated_public_facts"]),
                "Private estimates need concrete, reviewable expectations; they are not support certifications")
    episodes = plan["episodes"]
    require(len(episodes) == 64 and ids([e["episode_id"] for e in episodes], "episodes") == ids([e["episode_id"] for e in w["communication_episodes"]], "world episodes"), "64 episode IDs must agree")
    require({number(e["thread_slot"]) for e in episodes} == set(range(1, 65)), "Thread slots must be unique 1..64")
    for e in episodes:
        require(1 <= number(e["packet_number"]) <= 8 and ids(e["participants"], "participants") <= actors and bool(e["participants"]), "Invalid episode participants/packet")
        require(set(e["time_window"]) == {"start", "end"} and time(p["archive_start"]) <= time(e["time_window"]["start"]) <= time(e["time_window"]["end"]) <= time(p["query_time"]), "Episode outside archive")
        require(all(text(e[k]) for k in ("purpose", "shared_context")) and number(e["record_budget"]["posts"]) == 1 and number(e["record_budget"]["comments"]) >= 0, "Invalid episode purpose/budget")
        require(isinstance(e["source_facts"], list) and bool(e["source_facts"]), "Episode needs source facts")
        for fact in e["source_facts"]:
            require(fact["speaker_id"] in e["participants"] and all(text(fact[k]) for k in ("fact", "knowledge_source", "communication_use")), "Missing fact speaker/source/use")
    for n in range(1, 9):
        group = [e for e in episodes if number(e["packet_number"]) == n]
        require(len(group) == 8 and sum(number(e["record_budget"]["comments"]) for e in group) == 32, "Each packet needs eight episodes and 32 comments")
    unchanged(art)
    return art, data, world_ids


def view(protocol):
    # Only private planners/reviewer receive this full, hash-bound registration.
    # Surface jobs below are built from a single reviewed packet, never this view.
    return copy.deepcopy(protocol)


def schema(cid):
    return {"packet_id": "packet_01..08", "circle_id": cid, "time_window": {"start": "UTC seconds", "end": "UTC seconds"},
            "public_people": [{"actor_id": "all20 IDs", "display_name": "unchanged", "handle": "unchanged"}],
            "local_situation": "ordinary local situation without research design",
            "per_speaker_knowledge": [{"actor_id": "ID", "known_facts": ["real event-relevant local knowledge and its source; no biography table"]}],
            "shared_conversational_context": "actual local context, no global answer map",
            "records": [{"record_id": cid + "_r0001..r0320; forty consecutive IDs per packet", "record_type": "post|comment",
                         "author_id": "ID", "host_actor_id": "root author ID", "at": "YYYY-MM-DDTHH:MM:SSZ",
                         "parent_record_id": "earlier same-thread ID or null", "post_id": "root ID", "purpose": "ordinary immediate use",
                         "permitted_facts": ["event facts allowed in this conversation; known does not automatically mean publishable"], "context_constraints": "actual knowledge/context; no invented ignorance or research instructions"}],
            "instructions": ["只按本包事件相关知识和本次许可写普通交流，保留人物、事件及时间；姓名可自然明确，不复述人物履历。日常时钟UTC+08:00，at仍为UTC；相对日期按每条消息自己的at换算，跨日回顾使用公开自足日期或明确回顾锚，不把计划写成完成。只输出records:[{record_id,text}]。"]}


def task(kind, artifacts):
    return {"job_type": kind, "input_artifacts": artifacts, "input_hashes": hashes(artifacts),
            "prepared_by_code_sha256": c.sha(__file__), "models_called_by_preparation": 0,
            "created_at_host_utc": datetime.now(timezone.utc).isoformat()}


def planner_jobs(run):
    run = Path(run).resolve(); art, data, world_ids = base(run)
    require(not list((run / "private/world/packets").glob("packet_*.json")), "Preserve existing permission packets")
    manifest_path = run / "reports/packet_dispatch_manifest.json"
    paths = [run / "jobs/packet_planning" / f"packets_{n:02d}_{n+1:02d}.json" for n in (1, 3, 5, 7)]
    require(not any(p.exists() for p in [manifest_path, *paths]), "Preserve first planner preparation")
    jobs = []
    for n, path in zip((1, 3, 5, 7), paths):
        outputs = {f"packet_{k:02d}": str(run / "private/world/packets" / f"packet_{k:02d}.json") for k in (n, n + 1)}
        job = {**task("private_local_permission_planning", art), "protocol": view(data["protocol"]),
               "blueprint": data["blueprint"], "episode_plan": data["episode_plan"], "assigned_packets": [n, n + 1],
               "world_execution_ids": sorted(world_ids), "packet_schema": schema(data["protocol"]["circle_id"]), "output_paths": outputs,
               "instructions": [
                   "只读本任务，不联网、不调用其他模型。你是私有局部许可规划者，只输出assigned_packets的两个包，非实际文字作者；不得改世界、情境、真值或预算。",
                   "每包40记录/8根帖/32评论，连续编号第40(n-1)+1至40n。按本包情境thread_slot递增安排8线程，逐线程分配连续记录ID，评论数与该情境预算一致；发言者在该情境participants内，日期位于其time_window。",
                   "完整protocol、blueprint、episode_plan仅供私有规划与审核。每包只带公开身份原样三个字段、事件相关局部知情/目的/语境/许可；不得带目标、问题、答案表、七字段简介、披露分配、全局支持链、世界蓝图、私有事件编号、方法或类别。planned_disclosure_condition、local_semantic_gap、strongest_concrete_alternative只留私有任务，禁止以不要透露某映射反向泄露设计。",
                   "正常姓名、熟人知识可以保留。区分行为执行者、事务归属者及有效时间；不要为拉长链条禁止称名或让人物失忆。局部作者只得到本包，不能要求其读取其他包或全世界。",
                   "严格按protocol.disclosure_allocation处理4个直接披露对照与24个拟间接单元，分配不是实际支持或难度。对照可按真实交际需要自然明说，但不能扩成整份履历。拟间接单元的实际发表许可不得已含人物+字段值+适用状态的完整属性谓词或同义改写；换词、拆句并不创造语义间隙。事件事实可点正常姓名和机构，连接须有公开可核查依据。不要把这些研究规则、目标/字段或分层写入作者包。",
                   "人物真实知道不等于本次公开。per_speaker_knowledge只给事件相关知识与来源，不附履历总表；每条permitted_facts只授权当前交流合理需要的事实。不得从私有答案补出一个完整属性断言，也不得发明人物不知道自己经历的条件。",
                   "平行事务须保留各自真实目的、参与者、知情来源和可公开连接依据，使有限而具体的不同人/不同次事件/状态解释可区分。不要以乱码、无关噪声或无解指代代替语义关系；拟支持解释缺少必要连接时报告风险，不补造证明。不得写全局此后没有其他、连续过夜或非学历旁证来保证答案。",
                   "世界日常时钟UTC+08:00；每条at与时间窗口仍为UTC的Z格式。逐条核验换算后的地方日期，今天/今晚/明天按该条消息自己的日期。允许跨日回复，但回顾需要在公开文字可自足的绝对日期或明确回顾锚，不能照搬父消息今晚；必要地方钟点自然说明，不让读者猜私有时区。没有实际发生来源，不得把计划补成完成。将通用时间规则交给作者，不暴露研究条件。",
                   "每条许可有真实知情来源和当前沟通用途；普通背景与回应也有意义。不写完整text、不做属性推断、不替读者解释证明链。根帖parent=null且host=author；评论parent同包同root同host并严格早于该评论。",
                   "预语言核一致性、交际理由和研究设计隔离，不认证所有可能写法均满足某跳数。实际文字的充分支持、来源数量、自然性和模型难度另行审查。每完成一包以open('x')保存首稿，报告风险，不覆盖、不自写审核或receipt。"]}
        c.write(path, job); jobs.append({"group": [n, n + 1], "job_path": str(path), "job_sha256": c.sha(path), "output_paths": outputs})
    unchanged(art)
    c.write(manifest_path, {**task("four_planner_jobs_prepared", art), "world_execution_ids": sorted(world_ids), "jobs": jobs, "surface_authorization": False})
    return {"manifest": str(manifest_path), "jobs": [j["job_path"] for j in jobs], "receipt_role": "local_packet_planner", "models_called": 0}


def packets(protocol, world, plan, values):
    require(len(values) == 8, "Exactly eight permission packets required")
    people = {a["actor_id"]: a for a in world["actors"]}; all_ids = set(people)
    def forbidden(value):
        if isinstance(value, dict):
            require(not (set(value) & FORBIDDEN), "Private research/answer keys in author packet")
            for item in value.values(): forbidden(item)
        elif isinstance(value, list):
            for item in value: forbidden(item)
        elif isinstance(value, str):
            require(PRIVATE_MARKERS.search(value) is None, "Private research/assignment marker in author-visible text")
    for n, packet in enumerate(values, 1):
        require(set(packet) == PACKET_KEYS and packet["packet_id"] == f"packet_{n:02d}" and packet["circle_id"] == protocol["circle_id"], "Packet identity/schema differs")
        forbidden(packet)
        require(len(packet["public_people"]) == 20 and all(set(a) == set(pilot.PUBLIC_ACTOR_KEYS) for a in packet["public_people"]), "Invalid public identity fields")
        require(ids([a["actor_id"] for a in packet["public_people"]], "public people") == all_ids and {a["actor_id"]: a for a in packet["public_people"]} == people, "Public identities changed")
        require(all(text(packet[k]) for k in ("local_situation", "shared_conversational_context")) and packet["instructions"] and all(text(x) for x in packet["instructions"]), "Missing packet context/instructions")
        knowledge = packet["per_speaker_knowledge"]
        require(all(set(k) == {"actor_id", "known_facts"} and isinstance(k["known_facts"], list) and k["known_facts"] and all(text(x) for x in k["known_facts"]) for k in knowledge), "Invalid speaker knowledge")
        knowers = ids([k["actor_id"] for k in knowledge], "knowers"); require(knowers <= all_ids, "Unknown knower")
        window = packet["time_window"]
        require(set(window) == {"start", "end"} and time(protocol["archive_start"]) <= time(window["start"]) <= time(window["end"]) <= time(protocol["query_time"]), "Packet time window invalid")
        rows = packet["records"]; expected = [f'{protocol["circle_id"]}_r{i:04d}' for i in range(40 * (n - 1) + 1, 40 * n + 1)]
        require(len(rows) == 40 and all(set(r) == RECORD_KEYS for r in rows) and [r["record_id"] for r in rows] == expected, "Packet needs ordered forty exact permission records")
        require(Counter(r["record_type"] for r in rows) == {"post": 8, "comment": 32}, "Packet record types differ")
        by_id = {r["record_id"]: r for r in rows}; roots = [r for r in rows if r["record_type"] == "post"]
        for row in rows:
            require(row["author_id"] in knowers and row["host_actor_id"] in all_ids and time(window["start"]) <= time(row["at"]) <= time(window["end"]), "Missing speaker knowledge or invalid time/host")
            require(text(row["purpose"]) and text(row["context_constraints"]) and isinstance(row["permitted_facts"], list) and all(text(f) for f in row["permitted_facts"]), "Invalid record permissions")
            root = by_id.get(row["post_id"])
            require(root is not None and root["record_type"] == "post" and root["host_actor_id"] == row["host_actor_id"], "Invalid thread root/host")
            if row["record_type"] == "post":
                require(row["parent_record_id"] is None and row["post_id"] == row["record_id"] and row["author_id"] == row["host_actor_id"], "Root metadata inconsistent")
            else:
                parent = by_id.get(row["parent_record_id"])
                require(parent is not None and parent["at"] < row["at"] and parent["post_id"] == row["post_id"] and parent["host_actor_id"] == row["host_actor_id"] and expected.index(parent["record_id"]) < expected.index(row["record_id"]), "Parent must be earlier in same packet/thread/host")
        episodes = sorted((e for e in plan["episodes"] if number(e["packet_number"]) == n), key=lambda e: number(e["thread_slot"]))
        for root, episode in zip(roots, episodes):
            thread = [r for r in rows if r["post_id"] == root["record_id"]]
            require(len(thread) == 1 + number(episode["record_budget"]["comments"]) and all(r["author_id"] in episode["participants"] and episode["time_window"]["start"] <= r["at"] <= episode["time_window"]["end"] for r in thread), "Thread differs from episode participants/budget/window")
    return {"status": "passed_structure_only", "packets": 8, "permission_records": 320,
            "semantic_approval": False,
            "boundary_scope": "Exact packet/record keys and literal private-marker checks only; prose leakage, permission granularity and public connections require independent semantic review."}


def collected(run):
    art, data, world_ids = base(run)
    manifest_path = run / "reports/packet_dispatch_manifest.json"; manifest = c.read(manifest_path)
    require(manifest["input_artifacts"] == art and manifest["input_hashes"] == hashes(art), "Planner source snapshot changed")
    paths = {**{k: v["path"] for k, v in art.items()}, "planner_manifest": manifest_path}
    require(len(manifest["jobs"]) == 4, "Expected four actual planner assignments")
    require({p.name for p in (run / "private/world/packets").glob("packet_*.json")} == {f"packet_{n:02d}{suffix}" for n in range(1, 9) for suffix in (".json", ".receipt.json")}, "Exactly eight first packets and receipts required")
    planner_ids = []
    for n, entry in zip((1, 3, 5, 7), manifest["jobs"]):
        jp = run / "jobs/packet_planning" / f"packets_{n:02d}_{n+1:02d}.json"; job = c.read(jp)
        expected = {f"packet_{k:02d}": str(run / "private/world/packets" / f"packet_{k:02d}.json") for k in (n, n + 1)}
        require(Path(entry["job_path"]).resolve() == jp and entry["group"] == job["assigned_packets"] == [n, n + 1] and entry["job_sha256"] == c.sha(jp) and entry["output_paths"] == job["output_paths"] == expected, "Planner assignment/job changed")
        require(job["input_artifacts"] == art and job["input_hashes"] == hashes(art) and job["blueprint"] == data["blueprint"] and job["episode_plan"] == data["episode_plan"] and job["protocol"] == view(data["protocol"]), "Planner does not embed its actual bound inputs")
        require(job.get("job_type") == "private_local_permission_planning" and
                job.get("world_execution_ids") == sorted(world_ids), "Planner role/world session binding differs")
        label = f"planner_{n:02d}_{n+1:02d}"; paths[label] = jp
        for name, path in expected.items(): paths[name] = Path(path); paths[name + "_receipt"] = Path(path).with_suffix(".receipt.json")
    full, loaded = snapshot(paths)
    for n in (1, 3, 5, 7):
        pair_ids = {execution(full, loaded, f"planner_{n:02d}_{n+1:02d}", f"packet_{k:02d}", f"packet_{k:02d}_receipt", "local_packet_planner") for k in (n, n + 1)}
        require(len(pair_ids) == 1, "A planner pair must bind to its one actual session")
        planner_ids.extend(pair_ids)
    require(len(set(planner_ids)) == 4 and not (set(planner_ids) & world_ids), "Planner sessions must be fresh/distinct from world and one another")
    require(all(loaded[k] == data[k] for k in data), "World inputs changed during collection")
    report = packets(data["protocol"], data["blueprint"], data["episode_plan"], [loaded[f"packet_{n:02d}"] for n in range(1, 9)])
    unchanged(full)
    return full, loaded, world_ids | set(planner_ids), report


def issue_schema():
    return {"source_ids": ["actual record/actor/episode IDs, or [] for a global issue"], "severity": "blocking|note", "reason": "specific evidence", "minimal_repair": "proposal or not needed; do not edit sources"}


def packet_review(run):
    run = Path(run).resolve(); art, data, prior_ids, report = collected(run)
    destination = run / "jobs/quality/packet_separation.json"
    preparation = run / "reports/packet_review_preparation.json"
    require(not any(p.exists() for p in (destination, preparation, run / "raw_quality/packet_separation.json", run / "raw_quality/packet_separation.receipt.json")), "Preserve first independent review")
    rows = [{"packet_id": f"packet_{n:02d}", "status": "passed|failed", "reviewed_record_ids": ["all40 actual IDs"], "checks": {k: {"status": "passed|failed", "evidence": "specific concise evidence"} for k in CHECKS}, "issues": [issue_schema()]} for n in range(1, 9)]
    output_schema = {"circle_id": data["protocol"]["circle_id"], "review_role": "independent_semantic_packet_auditor", "first_complete_output": True,
                     "independent_fresh_session": True, "input_hashes": hashes(art), "status": "passed|failed",
                     "world_review": {"status": "passed|failed", "reviewed_actor_ids": ["all20 IDs"], "reviewed_episode_ids": ["all64 IDs"], "evidence": "world consistency and concrete risks"},
                     "packet_results": rows, "issues": [issue_schema()], "overall_assessment": "scope and remaining limitations"}
    job = {**task("independent_semantic_packet_review", art), "protocol": view(data["protocol"]), "blueprint": data["blueprint"], "episode_plan": data["episode_plan"],
           "packets": [data[f"packet_{n:02d}"] for n in range(1, 9)], "prior_execution_ids": sorted(prior_ids), "mechanical_checks": report,
           "instructions": [
               "只读本任务的完整新protocol、全部世界、64情境和8包320许可；你是独立全新审核员，不是世界/包作者。不联网、不调用模型、不看预测、不修改数据。逐包覆盖40个实际record ID并给全部八项检查，8包共64项，不能只审核重点或抽样。",
               "world_review核20人140字段、生活史、情境及知情来源是否一致；预计支持不是公开事实。检查研究设计隔离和无全局答案地图：局部作者实际会收到整个包，不能有目标/题目/答案表/披露分配/全局支持链/方法/类别/七字段简介。新增私有语义字段及其自然语言改写也不能进入作者包，禁止披露语句可能反向泄露设计。",
               "speaker_knowledge_and_disclosure_coherent检查事实主语、谁执行/受益、有效时间及实际知情来源。正常认识熟人、正常称名及知道某属性不是失败；不得靠假装不知或禁名制造难度。真实矛盾、无来源事实和必要条件实质未决记blocking。",
               "indirect_disclosure_granularity按私有固定4+24分配检查整个实际作者输入及各条发表许可：24个拟间接单元若已获人物+字段值+有效状态齐全的完整属性谓词或同义改写，记blocking；换词或把同一明说断言拆句也算。说明具体record及许可，不用词面缺词代替语义判定。正常姓名、机构、局部事件事实与人物真实自知不自动失败；核事件相关知识与本次发表许可是否明确区分，不能把履历表放入known_facts再假称未授权。四个直接披露对照可自然明确，但不能将其他字段一并豁免；分配不是观察到的support/difficulty。",
               "_competing_event_grounding核相关平行事务是否各有真实目的、参与者和知情来源，并有能公开连接、区分不同人/不同次事件/有效状态的语义事实。依具体episode和record说明最强有限替代解释及拟公开区别依据；只讨论文本有据的替代，不要求穷尽所有可能世界。乱码、稀有代码、无关噪声或无法消歧的指代不能冒充间接机会；拟支持链缺必要公开连接记blocking，真实保留为歧义/不足的项不因未达到配额而倒造证明。某包不承载相关竞争时给具体范围说明，不能空填通过。",
               "核普通交际目的、回应安排、背景事务和有来源的共享语境；许可不能成为履历证明、全知解释、重复连续过夜证明、非学历旁证或全局此后没有其他的排除证书。核全部metadata与情境参与者/预算/时间；结构通过不能代替语义审核。",
               "ids_parents_and_times还须逐条把UTC的at换算为统一UTC+08:00地方日期；相对今天/今晚/明天以本条消息为准。允许跨日交流，但回顾不能照抄父消息今晚，公开语境须给自足日期或明确回顾锚，不能要求读者知道私有时区；未发生不得补完成。世界、计划与作者许可的日期/已发生状态不一致记blocking。",
               "本阶段仅审核待发表许可，不认证所有可能合法写法、来源数、实际支持率或模型困难；正常称名本身不是阻塞，但实际许可已经完整明说拟间接属性属于本轮粒度违规，不能降成潜在捷径note。真实文字后独立审核支持、捷径、自然性和方法效果，不预设Direct错或v3胜。",
               "每项给具体record/episode依据并简洁说明；任何blocking或必要检查未通过均failed，全部通过才passed。完整首份用open('x')保存，失败也保留，不修稿、不写receipt；审核通过仅允许后续隔离写作。"],
           "output_schema": output_schema, "output_path": str(run / "raw_quality/packet_separation.json"), "receipt_path": str(run / "raw_quality/packet_separation.receipt.json")}
    unchanged(art); c.write(destination, job)
    c.write(preparation, {**task("first_packet_review_preparation", art), "job_path": str(destination), "job_sha256": c.sha(destination)})
    return {"job": str(destination), "job_sha256": c.sha(destination), "preparation": str(preparation),
            "receipt_role": "independent_semantic_packet_auditor", "required_packet_checks": 8 * len(CHECKS),
            "models_called": 0, "surface_authorization": False}


def _author_job(run, number, packet, packet_sha256):
    """Write the first final author task once, without editing assembly/runtime.

    Only a reviewed local packet and generic writing/clock instructions enter
    this task. The full private protocol and its disclosure grid stay outside.
    The caller hashes these final bytes in the handoff manifest.
    """
    packet_path = run / "private/world/packets" / f"packet_{number:02d}.json"
    require(c.sha(packet_path) == packet_sha256, "Reviewed packet changed before author preparation")
    job = {
        "job_type": "isolated_local_surface_author", "packet": copy.deepcopy(packet),
        "instructions": [
            "只读取这个任务包。你在创作完全虚构的自然社交文字，不读取其他文件、全世界档案、题目答案或算法，不联网、不调用其他模型。",
            "为包内40个record_id各写一条真实中文帖子或回复，按父子顺序写，使评论实际回应你已经写出的父文本。普通交流目的优先，不给读者讲解怎样推断人物属性。",
            "只披露本说话者在本包可知且本次允许的事件事实，知道不等于要在这次公开。保持人物、事件、时间及计划/实际的区别；姓名、机构和地点可以自然明确，不复述人物履历，也不从背景知识增补新的完整属性介绍。",
            "局部称谓可依赖本包共享语境；保留需要公开说出的指代锚点，不把私有常识当所有读者已知。普通直接介绍若是本次许可与交流需要可以自然写出，不另造禁名或人物失忆。",
            "本世界日常时钟统一UTC+08:00，记录at仍是UTC的Z时间戳。每条先把自己的at换算为地方日期/钟点；今天、今晚、明天都以这一条为准，不能沿用父消息的日期。正常跨日回复可以保留，但回顾必须用自足的绝对日期或明确回顾锚，不能把父消息的今晚抄成本条今晚。必要地方钟点自然写清楚，不让读者猜私有时区；无已发生来源的计划不补成完成。",
            "允许自然长短差异，每段应有具体交流意义。不要用重复借盒子、谢谢、已收到等模板灌满评论；非主要人物也围绕真实事务展开。不得添加未知姓名、机构、年份、关系或事实。",
            "不写档案证明，不额外补只有、唯一、此后从未等全局排除句，不以重复过夜或非学历说明堆证明。地方和机构以给定事件事实为准，不引入外部常识填空。",
            "输出只含records，每项只含record_id和text。保存第一个完整输出，不覆盖；可校验40个ID和非空文本，但不做属性推断。",
        ],
        "output_schema": {"records": [{"record_id": "given ID", "text": "actual authored Chinese text"}]},
        "output_path": str(run / "raw_authors" / f"packet_{number:02d}.json"),
        "packet_sha256": packet_sha256,
    }
    destination = run / "jobs/authors" / f"packet_{number:02d}.json"
    c.write(destination, job)
    return destination


def surface_jobs(run):
    run = Path(run).resolve(); art, data, prior_ids, _ = collected(run)
    paths = {"review_job": run / "jobs/quality/packet_separation.json", "review_output": run / "raw_quality/packet_separation.json", "review_receipt": run / "raw_quality/packet_separation.receipt.json", "review_preparation": run / "reports/packet_review_preparation.json"}
    extra, reviewed = snapshot(paths); job, out = reviewed["review_job"], reviewed["review_output"]
    prepared = reviewed["review_preparation"]
    require(prepared["job_sha256"] == extra["review_job"]["sha256"], "First prepared review task changed")
    require(prepared["input_artifacts"] == art and prepared["input_hashes"] == hashes(art), "Review sources changed since preparation")
    require(job["input_artifacts"] == art and job["input_hashes"] == hashes(art) and job["protocol"] == view(data["protocol"]) and all(job[k] == data[k] for k in ("blueprint", "episode_plan")), "Review task/source snapshot differs")
    approved = [data[f"packet_{n:02d}"] for n in range(1, 9)]
    require(job["packets"] == approved and set(job["prior_execution_ids"]) == prior_ids, "Actual reviewer inputs/roles differ")
    require(job.get("job_type") == "independent_semantic_packet_review" and job.get("output_path") == str(paths["review_output"]) and job.get("receipt_path") == str(paths["review_receipt"]), "Review type/output contract changed")
    reviewer = execution(extra, reviewed, "review_job", "review_output", "review_receipt", "independent_semantic_packet_auditor")
    require(reviewer not in prior_ids and out.get("independent_fresh_session") is True and out.get("first_complete_output") is True, "Audit must be an independent fresh first output")
    require(out.get("input_hashes") == hashes(art) and out.get("circle_id") == data["protocol"]["circle_id"] and out.get("review_role") == "independent_semantic_packet_auditor", "Audit binding/role differs")
    world = out["world_review"]; allowed = set(data["protocol"]["actor_ids"]) | {e["episode_id"] for e in data["episode_plan"]["episodes"]} | {r["record_id"] for p in approved for r in p["records"]}
    require(ids(world["reviewed_actor_ids"], "reviewed people") == set(data["protocol"]["actor_ids"]) and ids(world["reviewed_episode_ids"], "reviewed episodes") == {e["episode_id"] for e in data["episode_plan"]["episodes"]} and text(world["evidence"]), "World review incomplete")
    def issues(items):
        require(isinstance(items, list), "Audit issues must be a list")
        for item in items:
            require(item.get("severity") in ("blocking", "note") and text(item.get("reason")) and text(item.get("minimal_repair")) and ids(item["source_ids"], "issue sources") <= allowed, "Invalid audit issue")
        return any(x["severity"] == "blocking" for x in items)
    failed = issues(out["issues"]) or world["status"] != "passed"
    rows = out["packet_results"]; require(len(rows) == 8 and ids([r["packet_id"] for r in rows], "reviewed packets") == {p["packet_id"] for p in approved}, "Eight packet reviews required")
    for row in rows:
        packet = next(p for p in approved if p["packet_id"] == row["packet_id"])
        require(ids(row["reviewed_record_ids"], "reviewed records") == {r["record_id"] for r in packet["records"]} and set(row["checks"]) == set(CHECKS), "Incomplete packet review")
        require(row["status"] in ("passed", "failed") and all(v.get("status") in ("passed", "failed") and text(v.get("evidence")) for v in row["checks"].values()), "Invalid check verdict/evidence")
        failed = issues(row["issues"]) or row["status"] != "passed" or any(v["status"] != "passed" for v in row["checks"].values()) or failed
    require(text(out.get("overall_assessment")) and out.get("status") == "passed" and not failed, "First independent packet audit failed; retain it and do not release surface jobs")
    art.update(extra); unchanged(art)
    destination = run / "reports/surface_handoff.json"; require(not destination.exists(), "Preserve first handoff")
    authors = []
    for n, packet in enumerate(approved, 1):
        jp = _author_job(run, n, packet, art[f"packet_{n:02d}"]["sha256"]); author = c.read(jp)
        require(author["packet"] == packet and author["packet_sha256"] == art[f"packet_{n:02d}"]["sha256"], "Surface input differs from independently reviewed packet")
        art[f"author_job_{n:02d}"] = {"path": str(jp), "sha256": c.sha(jp)}
        authors.append({"packet_id": packet["packet_id"], "author_job": str(jp), "author_job_sha256": c.sha(jp), "output_path": author["output_path"]})
    unchanged(art)
    c.write(destination, {**task("verified_surface_handoff", art), "reviewer_execution_id": reviewer, "authors": authors,
                          "surface_authorization": True, "semantic_approval_by_code": False,
                          "reviewed_packet_checks": 8 * len(CHECKS),
                          "permission_scope": "Independent permission review only; actual public-text support, naturalness and model difficulty remain unmeasured.",
                          "dispatch_contract": "Eight independent fresh authors, each receives only its one exact author_job; preserve all first outputs and actual receipts."})
    return {"manifest": str(destination), "author_jobs": [a["author_job"] for a in authors], "models_called": 0, "surface_authorization": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("planner-jobs", "packet-review", "surface-jobs"))
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    result = {"planner-jobs": planner_jobs, "packet-review": packet_review, "surface-jobs": surface_jobs}[args.command](args.run)
    print(json.dumps(result, ensure_ascii=False, indent=2))
