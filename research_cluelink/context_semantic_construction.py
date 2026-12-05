"""Hash-bound context03 planning, independent review and surface handoff.

No model is called. Mechanical validation cannot certify semantic consistency,
public support or difficulty. Receipts are operator declarations, not provider
signatures. Failed first outputs remain in place; no command repairs them.
Receipt roles are world_designer, local_packet_planner, and
independent_semantic_packet_auditor; execution IDs must name actual sessions.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from . import context_assembly as assembly
from . import context_development as c
from . import pilot


CHECKS = ("research_design_isolated", "no_global_answer_map",
          "speaker_knowledge_and_disclosure_coherent", "natural_nonproof_permissions",
          "meaningful_background_and_varied_threads", "ids_parents_and_times")
PACKET_KEYS = {"packet_id", "circle_id", "time_window", "public_people", "local_situation",
               "per_speaker_knowledge", "shared_conversational_context", "records", "instructions"}
RECORD_KEYS = (set(pilot.PUBLIC_RECORD_KEYS) - {"text"}) | {"purpose", "permitted_facts", "context_constraints"}
FORBIDDEN = {"target", "targets", "target_id", "target_ids", "target_ids_for_private_quality_only",
             "field_definitions", "profiles_at_query", "private_quality_expectations", "support_plan",
             "method", "methods", "category", "categories", "category_cards", "gold", "answers",
             "blueprint", "episode_plan", "global_mapping", "private_identity_mapping"}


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


def base(run):
    guard(run)
    paths = {"protocol": run / "protocol.json", "registration": run / "registration.json",
             "world_job": run / "jobs/world.json", "method_freeze": run / "method/freeze.json",
             "method_runtime": run / "method/runtime.json"}
    for name in ("blueprint", "episode_plan"):
        paths[name] = run / "private/world" / f"{name}.json"
        paths[name + "_receipt"] = paths[name].with_suffix(".receipt.json")
    art, data = snapshot(paths); p, w, plan = (data[k] for k in ("protocol", "blueprint", "episode_plan"))
    require(p["circle_id"] == "context03" and p["protocol_id"] == "cab-semantic-context-v3-dev-03", "This module cannot bypass a legacy context02 gate")
    actors = ids(p["actor_ids"], "actors")
    require(p["actor_ids"] == [f'context03_a{i:02d}' for i in range(1, 21)] and
            p["target_ids"] == [f'context03_a{i:02d}' for i in (3, 8, 12, 17)], "Registered people/targets differ")
    expected = {"actors": 20, "local_packets": 8, "records_per_packet": 40, "posts_per_packet": 8,
                "comments_per_packet": 32, "total_records": 320, "total_posts": 64, "total_comments": 256}
    require(all(p["generation"].get(k) == v for k, v in expected.items()) and set(p["fields"]) == set(pilot.FIELDS), "Registered budget/fields differ")
    require(p.get("prelanguage_policy", {}).get("independent_packet_review_before_surface_authors") is True, "Independent review must be registered")
    for name in ("protocol", "world_job", "method_freeze"):
        require(data["registration"][name + "_sha256"] == art[name]["sha256"], f"Registration mismatch: {name}")
    require(data["method_freeze"]["runtime_sha256"] == art["method_runtime"]["sha256"], "Frozen method changed")
    require(all(data["world_job"][k] == p[k] for k in ("circle_id", "actor_ids", "field_definitions", "archive_start", "query_time")) and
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
    return {k: protocol[k] for k in ("circle_id", "actor_ids", "field_definitions", "archive_start", "query_time", "generation", "prelanguage_policy")}


def schema(cid):
    return {"packet_id": "packet_01..08", "circle_id": cid, "time_window": {"start": "UTC seconds", "end": "UTC seconds"},
            "public_people": [{"actor_id": "all20 IDs", "display_name": "unchanged", "handle": "unchanged"}],
            "local_situation": "ordinary local situation without research design",
            "per_speaker_knowledge": [{"actor_id": "ID", "known_facts": ["real locally known facts and their sources"]}],
            "shared_conversational_context": "actual local context, no global answer map",
            "records": [{"record_id": cid + "_r0001..r0320; forty consecutive IDs per packet", "record_type": "post|comment",
                         "author_id": "ID", "host_actor_id": "root author ID", "at": "YYYY-MM-DDTHH:MM:SSZ",
                         "parent_record_id": "earlier same-thread ID or null", "post_id": "root ID", "purpose": "ordinary immediate use",
                         "permitted_facts": ["true facts allowed here"], "context_constraints": "actual knowledge/context; no invented ignorance"}],
            "instructions": ["只按本包真实知识和许可写普通交流，保留人物、事件及时间；姓名可自然明确。只输出records:[{record_id,text}]。"]}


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
                   "每包只带公开身份的原样三个字段、真实局部知情/目的/语境/许可。不得带目标、问题、答案表、七字段简介、全局支持链、世界蓝图、私有事件编号、方法或类别，禁止用不要透露某映射反向泄露映射。",
                   "正常姓名、熟人知识可以保留。区分行为执行者、事务归属者及有效时间；不要为拉长链条禁止称名或让人物失忆。局部作者只得到本包，不能要求其读取其他包或全世界。",
                   "每条许可有真实知情来源和当前沟通用途；普通背景与回应也有意义。不写完整text、不做属性推断、不替读者解释证明链。根帖parent=null且host=author；评论parent同包同root同host并严格早于该评论。",
                   "预语言核一致性、交际理由和研究设计隔离，不认证所有可能写法均满足某跳数。实际文字的充分支持、来源数量、自然性和模型难度另行审查。每完成一包以open('x')保存首稿，报告风险，不覆盖、不自写审核或receipt。"]}
        c.write(path, job); jobs.append({"group": [n, n + 1], "job_path": str(path), "job_sha256": c.sha(path), "output_paths": outputs})
    unchanged(art)
    c.write(manifest_path, {**task("four_planner_jobs_prepared", art), "world_execution_ids": sorted(world_ids), "jobs": jobs, "surface_authorization": False})
    return {"manifest": str(manifest_path), "jobs": [j["job_path"] for j in jobs], "receipt_role": "local_packet_planner", "models_called": 0}


def packets(protocol, world, plan, values):
    people = {a["actor_id"]: a for a in world["actors"]}; all_ids = set(people)
    def forbidden(value):
        if isinstance(value, dict):
            require(not (set(value) & FORBIDDEN), "Private research/answer keys in author packet")
            for item in value.values(): forbidden(item)
        elif isinstance(value, list):
            for item in value: forbidden(item)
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
    return {"status": "passed_structure_only", "packets": 8, "permission_records": 320, "semantic_approval": False}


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
               "只读本任务的全部世界、64情境和8包320许可；你是独立全新审核员，不是世界/包作者。不联网、不调用模型、不看预测、不修改数据。逐包覆盖40个实际record ID并给全部六项检查。",
               "world_review核20人140字段、生活史、情境及知情来源是否一致；预计支持不是公开事实。检查研究设计隔离和无全局答案地图：局部作者实际会收到整个包，不能有目标/题目/答案表/全局支持链/方法/类别/七字段简介。禁止披露语句也可能泄露隐藏设计。",
               "speaker_knowledge_and_disclosure_coherent检查事实主语、谁执行/受益、有效时间及实际知情来源。正常认识熟人、正常称名及知道某属性不是失败；不得靠假装不知或禁名制造难度。真实矛盾、无来源事实和必要条件实质未决记blocking。",
               "核普通交际目的、回应安排、背景事务和有来源的共享语境；许可不能成为履历证明、全知解释或无意义模板。核全部实际metadata及对应情境的参与者/预算/时间；结构通过不能代替语义审核。",
               "本阶段不认证所有可能合法写法的三跳、来源数、可回答率或模型困难；潜在正常称名捷径可记note，不能说实际文字已出现它。真实文字后另审公开支持、捷径、自然性和方法效果。",
               "每项给具体record/episode依据并简洁说明；任何blocking或必要检查未通过均failed，全部通过才passed。完整首份用open('x')保存，失败也保留，不修稿、不写receipt；审核通过仅允许后续隔离写作。"],
           "output_schema": output_schema, "output_path": str(run / "raw_quality/packet_separation.json"), "receipt_path": str(run / "raw_quality/packet_separation.receipt.json")}
    unchanged(art); c.write(destination, job)
    c.write(preparation, {**task("first_packet_review_preparation", art), "job_path": str(destination), "job_sha256": c.sha(destination)})
    return {"job": str(destination), "job_sha256": c.sha(destination), "preparation": str(preparation), "receipt_role": "independent_semantic_packet_auditor", "models_called": 0, "surface_authorization": False}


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
        result = assembly.author_job(run, n); jp = Path(result["job"]); author = c.read(jp)
        require(author["packet"] == packet and author["packet_sha256"] == art[f"packet_{n:02d}"]["sha256"], "Surface input differs from independently reviewed packet")
        art[f"author_job_{n:02d}"] = {"path": str(jp), "sha256": c.sha(jp)}
        authors.append({"packet_id": packet["packet_id"], "author_job": str(jp), "author_job_sha256": c.sha(jp), "output_path": author["output_path"]})
    unchanged(art)
    c.write(destination, {**task("verified_surface_handoff", art), "reviewer_execution_id": reviewer, "authors": authors,
                          "surface_authorization": True, "semantic_approval_by_code": False,
                          "dispatch_contract": "Eight independent fresh authors, each receives only its one exact author_job; preserve all first outputs and actual receipts."})
    return {"manifest": str(destination), "author_jobs": [a["author_job"] for a in authors], "models_called": 0, "surface_authorization": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("planner-jobs", "packet-review", "surface-jobs"))
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    result = {"planner-jobs": planner_jobs, "packet-review": packet_review, "surface-jobs": surface_jobs}[args.command](args.run)
    print(json.dumps(result, ensure_ascii=False, indent=2))
