"""The registered context03_r1 time correction and its independent audit gate.

This is one deterministic researcher edit, not a new world/model output or a
general repair framework. It calls no models. The original run is read-only;
all actual original receipts and the failed first audit remain in its exact
snapshot. Receipt declarations are not provider signatures. The first observed
new output/receipt pair is sealed even when the audit fails; local hash anchors
do not authenticate a model session or make a writable filesystem immutable.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from . import context_assembly as assembly
from . import context_development as c
from . import context_semantic_construction as semantic
from . import pilot


REVISION_ID = "context03_r1"
REGISTRATION = Path(__file__).parent / "development_v3_context/context03_r1/revision_plan.json"
REGISTRATION_SHA256 = "708af2c7e2eb61fb19e725e89def6d10920f5fd5e4796290fbd9b79cfe7154ea"
SOURCE_ANCHORS = {
    "jobs/quality/packet_separation.json": "669f1cf5bc3a9a2e411f5f25a355bc95c237aa12ec376bdbeb058b99b57d3758",
    "raw_quality/packet_separation.json": "2eb7bd66b8cfd62631791ba3ea30980a445de728e9998a106998ccad51382c7d",
    "raw_quality/packet_separation.receipt.json": "9decdaba8ea51efa448b430d52ea001f649d3041faecca91e1934f491a290d48",
    "reports/packet_review_preparation.json": "a3fe7cb59c7afe34645bdcc0c0ca8608aff926459e60b758060b2cebfdbbc94c",
    "reports/packet_gate_failure.json": "a111e8e12cadfb7de24174294fcfd309b219bd1624e19d03a757d80f81706968",
}
WORLD = "private/world/blueprint.json"
PLAN = "private/world/episode_plan.json"
PACKETS = [f"private/world/packets/packet_{n:02d}.json" for n in range(1, 9)]
COPIES = ["protocol.json", "method/freeze.json", "method/runtime.json"]
MANIFEST = "revision_manifest.json"
DIFF = "reports/time_revision_diff.json"
REGISTERED_PLAN = "reports/revision_plan.json"
REVIEW_JOB = "jobs/quality/packet_separation.json"
REVIEW_OUTPUT = "raw_quality/packet_separation.json"
REVIEW_RECEIPT = "raw_quality/packet_separation.receipt.json"
REVIEW_PREPARATION = "reports/packet_review_preparation.json"
FIRST_OUTPUT = "reports/packet_review_first_output.json"
HANDOFF = "reports/surface_handoff.json"
NEW_START, NEW_END = "2024-12-06T23:10:00Z", "2024-12-07T00:00:00Z"
NEW_TIMES = [f"2024-12-06T23:{minute}:00Z" for minute in ("10", "25", "40", "55")]
CLARIFICATION = (
    "本情境的地方钟点统一为UTC+08:00；两场早餐均在本地2024-12-07，分别于09:00和10:30开始。"
    "上述休息日为本地2024-12-07，次日回班为本地2024-12-08。"
    "本线程四条协调发生在本地2024-12-07的07:10、07:25、07:40、07:55，"
    "依次对应UTC2024-12-06T23:10:00Z、2024-12-06T23:25:00Z、"
    "2024-12-06T23:40:00Z、2024-12-06T23:55:00Z，均为两场开始前的安排；"
    "不增加洗桶、送达或第二批交付已完成的事实。"
)
CONSTRAINT_REPLACEMENTS = {
    "context03_r0158": (
        "九点和十点半保留为活动安排的日常钟点，不直接当作UTC发帖时间，也不另补场次所属日期或宣称已全部归桶。",
        "九点和十点半均指本地（UTC+08:00）2024-12-07的两场早餐，可以明确说出该日期和钟点；"
        "本条在同日地方时07:25事前协调，不宣称已经归桶或送达。",
    ),
    "context03_r0160": (
        "活动钟点与记录时刻分别陈述。",
        "活动为本地（UTC+08:00）2024-12-07的09:00和10:30两场；本条在同日地方时07:55、"
        "两场之前汇总安排，第二场最终人数仍待当天签到确认。",
    ),
}
require = semantic.require


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def inventory(files):
    return {name: {"sha256": digest(raw), "bytes": len(raw)} for name, raw in sorted(files.items())}


def tree_bytes(root):
    require(root.is_dir() and not root.is_symlink(), f"Missing/linked source tree: {root}")
    files = {}
    for path in sorted(root.rglob("*")):
        require(not path.is_symlink(), f"Symlinks are not source snapshots: {path}")
        if path.is_dir():
            continue
        require(path.is_file(), f"Not a regular source file: {path}")
        files[path.relative_to(root).as_posix()] = path.read_bytes()
    return files


def no_links(root):
    require(root.is_dir() and not root.is_symlink(), f"Missing/linked run: {root}")
    for path in root.rglob("*"):
        require(not path.is_symlink(), f"Run paths must not redirect reads/writes: {path}")


def write_bytes(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)


def code_artifacts():
    return {name: {"path": str(Path(module.__file__).resolve()), "sha256": c.sha(module.__file__)}
            for name, module in (("assembly", assembly), ("development_io", c),
                                 ("semantic_construction", semantic), ("pilot", pilot))} | {
        "time_revision": {"path": str(Path(__file__).resolve()), "sha256": c.sha(__file__)}}


def audit_verdict(out, protocol, plan, packets, expected_hashes):
    """Check completeness/declared verdicts, never decide semantic correctness."""
    require(set(out) == {"circle_id", "review_role", "first_complete_output", "independent_fresh_session",
                         "input_hashes", "status", "world_review", "packet_results", "issues", "overall_assessment"},
            "Audit output schema changed")
    require(out["circle_id"] == protocol["circle_id"] and
            out["review_role"] == "independent_semantic_packet_auditor" and
            out["input_hashes"] == expected_hashes, "Audit input binding/role differs")
    require(out["first_complete_output"] is True and out["independent_fresh_session"] is True,
            "Require a fresh first complete independent audit")
    actors = set(protocol["actor_ids"])
    episodes = {e["episode_id"] for e in plan["episodes"]}
    allowed = actors | episodes | {r["record_id"] for p in packets for r in p["records"]}
    world = out["world_review"]
    require(set(world) == {"status", "reviewed_actor_ids", "reviewed_episode_ids", "evidence"} and
            semantic.ids(world["reviewed_actor_ids"], "reviewed people") == actors and
            semantic.ids(world["reviewed_episode_ids"], "reviewed episodes") == episodes and
            world["status"] in ("passed", "failed") and semantic.text(world["evidence"]),
            "World review must cover all 20 people and 64 episodes")
    blocking = []

    def issues(items):
        require(isinstance(items, list), "Audit issues must be a list")
        for item in items:
            require(set(item) == {"source_ids", "severity", "reason", "minimal_repair"} and
                    item["severity"] in ("blocking", "note") and
                    semantic.text(item["reason"]) and semantic.text(item["minimal_repair"]) and
                    semantic.ids(item["source_ids"], "issue sources") <= allowed, "Invalid audit issue")
            if item["severity"] == "blocking" and item not in blocking:
                blocking.append(item)

    issues(out["issues"])
    rows = out["packet_results"]
    require(isinstance(rows, list) and len(rows) == 8 and
            semantic.ids([r["packet_id"] for r in rows], "reviewed packets") == {p["packet_id"] for p in packets},
            "Eight packet reviews required")
    counts, packet_status = Counter(), {}
    for row in rows:
        packet = next(p for p in packets if p["packet_id"] == row["packet_id"])
        require(set(row) == {"packet_id", "status", "reviewed_record_ids", "checks", "issues"} and
                semantic.ids(row["reviewed_record_ids"], "reviewed records") == {r["record_id"] for r in packet["records"]} and
                set(row["checks"]) == set(semantic.CHECKS), "Incomplete packet record/check coverage")
        require(row["status"] in ("passed", "failed"), "Invalid packet verdict")
        for result in row["checks"].values():
            require(set(result) == {"status", "evidence"} and result["status"] in ("passed", "failed") and
                    semantic.text(result["evidence"]), "Invalid check verdict/evidence")
            counts[result["status"]] += 1
        issues(row["issues"])
        packet_status[row["packet_id"]] = row["status"]
    require(out["status"] in ("passed", "failed") and semantic.text(out["overall_assessment"]), "Missing overall verdict/evidence")
    return {"status": out["status"], "world_status": world["status"], "packet_status": packet_status,
            "checks": dict(counts), "unique_blocking_issues": blocking,
            "all_passed": out["status"] == world["status"] == "passed" and not blocking and
            counts == {"passed": 48} and set(packet_status.values()) == {"passed"}}


def source_state(source):
    """Only original R0 is collected as actual model output; never collect R1."""
    raw = tree_bytes(source)
    for name, expected in SOURCE_ANCHORS.items():
        require(name in raw and digest(raw[name]) == expected, f"Original fixed anchor changed: {name}")
    art, data, authors, structure = semantic.collected(source)
    job = json.loads(raw[REVIEW_JOB]); prepared = json.loads(raw[REVIEW_PREPARATION])
    out = json.loads(raw[REVIEW_OUTPUT])
    require(job["input_artifacts"] == prepared["input_artifacts"] == art and
            job["input_hashes"] == prepared["input_hashes"] == semantic.hashes(art) and
            prepared["job_sha256"] == SOURCE_ANCHORS[REVIEW_JOB], "Original review source/job binding changed")
    require(job["protocol"] == semantic.view(data["protocol"]) and
            all(job[k] == data[k] for k in ("blueprint", "episode_plan")) and
            job["packets"] == [data[f"packet_{n:02d}"] for n in range(1, 9)] and
            set(job["prior_execution_ids"]) == authors, "Original reviewer inputs changed")
    extra, review = semantic.snapshot({"job": source / REVIEW_JOB, "output": source / REVIEW_OUTPUT,
                                       "receipt": source / REVIEW_RECEIPT})
    auditor = semantic.execution(extra, review, "job", "output", "receipt", "independent_semantic_packet_auditor")
    require(auditor not in authors, "Original audit session is not independent")
    require(sum(len(h["events"]) for h in data["blueprint"]["life_histories"]) == 166 and
            sum(len(e["source_facts"]) for e in data["episode_plan"]["episodes"]) == 242 and
            len(data["protocol"]["target_ids"]) * len(data["protocol"]["dynamic_attribute_stratum"]) == 16,
            "Original history/fact/dynamic-question counts differ")
    verdict = audit_verdict(out, data["protocol"], data["episode_plan"], job["packets"], semantic.hashes(art))
    require(verdict["status"] == verdict["world_status"] == "failed" and
            verdict["checks"] == {"passed": 46, "failed": 2} and
            verdict["packet_status"] == {f"packet_{n:02d}": "failed" if n == 4 else "passed" for n in range(1, 9)} and
            len(verdict["unique_blocking_issues"]) == 1 and
            {"context03_e32", *(f"context03_r{i:04d}" for i in range(157, 161))} <=
            set(verdict["unique_blocking_issues"][0]["source_ids"]), "Unexpected original audit failure")
    require(inventory(tree_bytes(source)) == inventory(raw), "Original source changed during validation")
    return {"raw": raw, "artifacts": art, "data": data, "prior_execution_ids": sorted(authors | {auditor}),
            "original_verdict": verdict, "structure": structure}


def differences(before, after, pointer=""):
    require(type(before) is type(after), f"Unexpected type change at {pointer}")
    if isinstance(before, dict):
        require(before.keys() == after.keys(), f"Unexpected key change at {pointer}")
        return [change for key in before for change in differences(
            before[key], after[key], pointer + "/" + key.replace("~", "~0").replace("/", "~1"))]
    if isinstance(before, list):
        require(len(before) == len(after), f"Unexpected list size change at {pointer}")
        return [change for i, (a, b) in enumerate(zip(before, after)) for change in differences(a, b, f"{pointer}/{i}")]
    return [] if before == after else [{"op": "replace", "path": pointer, "before": before, "after": after}]


def derive(raw):
    """Exactly the registered eleven leaf replacements; all else is copied."""
    old = {name: json.loads(raw[name]) for name in (WORLD, PLAN, PACKETS[3])}
    new = copy.deepcopy(old)
    indices = []
    for name, key in ((WORLD, "communication_episodes"), (PLAN, "episodes")):
        found = [i for i, e in enumerate(old[name][key]) if e["episode_id"] == "context03_e32"]
        require(len(found) == 1, "Expected the one original e32")
        indices.append(found[0])
    wi, pi = indices
    previous = old[PLAN]["episodes"][pi]
    require(old[WORLD]["communication_episodes"][wi]["time"] ==
            previous["time_window"]["start"] + "/" + previous["time_window"]["end"], "Original e32 windows differ")
    new[WORLD]["communication_episodes"][wi]["time"] = NEW_START + "/" + NEW_END
    episode = new[PLAN]["episodes"][pi]
    episode["time_window"] = {"start": NEW_START, "end": NEW_END}
    episode["shared_context"] += " " + CLARIFICATION
    packet = new[PACKETS[3]]
    paragraphs = packet["shared_conversational_context"].split("\n\n")
    selected = [i for i, paragraph in enumerate(paragraphs) if paragraph.startswith("根帖 context03_r0157，")]
    require(len(paragraphs) == 8 and len(selected) == 1, "Original fourth packet context differs")
    old_window = "时间范围 " + previous["time_window"]["start"] + " 至 " + previous["time_window"]["end"]
    paragraph = paragraphs[selected[0]]
    require(paragraph.count(old_window) == paragraph.count(previous["shared_context"]) == 1,
            "Expected one exact e32 shared-context segment")
    paragraphs[selected[0]] = paragraph.replace(old_window, "时间范围 " + NEW_START + " 至 " + NEW_END).replace(
        previous["shared_context"], episode["shared_context"])
    packet["shared_conversational_context"] = "\n\n".join(paragraphs)
    changed_records = {}
    for record_id, new_time in zip((f"context03_r{i:04d}" for i in range(157, 161)), NEW_TIMES):
        found = [i for i, row in enumerate(packet["records"]) if row["record_id"] == record_id]
        require(len(found) == 1, "Expected one affected record")
        ri = found[0]; changed_records[record_id] = ri
        packet["records"][ri]["at"] = new_time
        if record_id in CONSTRAINT_REPLACEMENTS:
            before, after = CONSTRAINT_REPLACEMENTS[record_id]
            constraint = packet["records"][ri]["context_constraints"]
            require(constraint.count(before) == 1, "Original time constraint differs")
            packet["records"][ri]["context_constraints"] = constraint.replace(before, after)
    expected = {(WORLD, f"/communication_episodes/{wi}/time"),
                (PLAN, f"/episodes/{pi}/time_window/start"), (PLAN, f"/episodes/{pi}/time_window/end"),
                (PLAN, f"/episodes/{pi}/shared_context"), (PACKETS[3], "/shared_conversational_context")}
    expected |= {(PACKETS[3], f"/records/{ri}/at") for ri in changed_records.values()}
    expected |= {(PACKETS[3], f"/records/{changed_records[rid]}/context_constraints") for rid in CONSTRAINT_REPLACEMENTS}
    changes = [{"file": name, **item} for name in old for item in differences(old[name], new[name])]
    require(len(changes) == 11 and {(x["file"], x["path"]) for x in changes} == expected, "Revision exceeds the registered eleven leaf changes")
    files = {name: raw[name] for name in (*COPIES, WORLD, PLAN, *PACKETS)}
    files.update({name: encoded(value) for name, value in new.items()})
    structure = semantic.packets(json.loads(files["protocol.json"]), new[WORLD], new[PLAN],
                                 [json.loads(files[name]) for name in PACKETS])
    report = {"revision_id": REVISION_ID, "models_called": 0, "changed_leaf_count": 11, "changes": changes,
              "all_other_json_values_unchanged": True, "seven_other_packets_exact_bytes": True,
              "packet04_outer_time_window_unchanged": True, "semantic_approval_by_code": False}
    return files, report, structure


def manifest_value(source, run, state, files, diff, timestamp):
    return {"revision_id": REVISION_ID, "circle_id": "context03", "same_world_not_independent_circle": True,
            "edit_authority": "researcher_registered_deterministic_time_edit", "models_called": 0,
            "new_world_or_planner_model_receipts": 0, "source_root": str(source),
            "source_snapshot_root": str(run / "source_snapshot"), "created_at_host_utc": timestamp,
            "public_revision_plan_sha256": REGISTRATION_SHA256, "code_artifacts": code_artifacts(),
            "source_files": inventory(state["raw"]), "source_input_artifacts": state["artifacts"],
            "source_prior_execution_ids": state["prior_execution_ids"], "source_fixed_anchors": SOURCE_ANCHORS,
            "source_verdict": state["original_verdict"], "derived_files": inventory(files),
            "revision_diff_sha256": digest(encoded(diff)),
            "counts_preserved": {"people": 20, "private_truth_values": 140, "life_history_events": 166,
                                 "episodes": 64, "source_facts": 242, "permission_records": 320,
                                 "questions": 28, "dynamic_questions": 16},
            "surface_authorization": False, "semantic_approval_by_code": False}


def input_artifacts(run):
    paths = {"protocol": run / COPIES[0], "method_freeze": run / COPIES[1], "method_runtime": run / COPIES[2],
             "blueprint": run / WORLD, "episode_plan": run / PLAN,
             **{f"packet_{n:02d}": run / name for n, name in enumerate(PACKETS, 1)},
             "revision_provenance": run / MANIFEST, "revision_diff": run / DIFF,
             "registered_revision_plan": run / REGISTERED_PLAN,
             **{label: run / "source_snapshot" / name for label, name in (
                 ("source_audit_job", REVIEW_JOB), ("source_failed_audit", REVIEW_OUTPUT),
                 ("source_audit_receipt", REVIEW_RECEIPT), ("source_review_preparation", REVIEW_PREPARATION),
                 ("source_gate_failure", "reports/packet_gate_failure.json"))}}
    for path in paths.values():
        require(path.is_file() and not path.is_symlink(), f"Missing/linked revision artifact: {path}")
    return semantic.snapshot(paths)


def review_job_value(run, state, art, data, structure):
    original = json.loads(state["raw"][REVIEW_JOB])
    schema = copy.deepcopy(original["output_schema"])
    schema["input_hashes"] = semantic.hashes(art)
    return {"job_type": "independent_semantic_packet_review", "input_artifacts": art,
            "input_hashes": semantic.hashes(art), "prepared_by_code_sha256": c.sha(__file__),
            "models_called_by_preparation": 0,
            "created_at_host_utc": data["revision_provenance"]["created_at_host_utc"],
            "protocol": semantic.view(data["protocol"]), "blueprint": data["blueprint"],
            "episode_plan": data["episode_plan"], "packets": [data[f"packet_{n:02d}"] for n in range(1, 9)],
            "prior_execution_ids": state["prior_execution_ids"], "mechanical_checks": structure,
            "source_input_hashes": semantic.hashes(state["artifacts"]),
            "source_snapshot_files": inventory(state["raw"]),
            "revision_record": {"registration": data["registered_revision_plan"], "diff": data["revision_diff"],
                                "same_world_not_independent_circle": True, "models_called": 0},
            "instructions": original["instructions"] + [
                "这是同一世界的context03_r1研究者确定性时间修订；派生文件不是新世界或规划模型原答。"
                "保持原来全部六项标准，全量重新审20人/64情境/320许可，不能仅审修订处或继承原通过结论。"
                "修订只明确e32的日期、UTC+8地方钟点和事前阶段，不增加洗桶、送达等完成结果。"
                "你必须是区别于prior_execution_ids全部六个来源会话的新独立审核员。"
                "保留本轮第一份完整结论，失败也用指定output_path独占保存；不写receipt。"],
            "output_schema": schema, "output_path": str(run / REVIEW_OUTPUT), "receipt_path": str(run / REVIEW_RECEIPT)}


def preparation_value(run, job, art):
    return {"job_type": "first_revised_packet_review_preparation", "revision_id": REVISION_ID,
            "job_path": str(run / REVIEW_JOB), "job_sha256": digest(encoded(job)),
            "input_artifacts": art, "input_hashes": semantic.hashes(art),
            "prepared_by_code_sha256": c.sha(__file__), "models_called_by_preparation": 0,
            "first_job_anchor_created_before_dispatch": True, "surface_authorization": False}


def prepare(source, run):
    source, run = Path(source).resolve(), Path(run).resolve()
    require(source != run and source not in run.parents and run not in source.parents,
            "Revision and original source must be disjoint directories")
    require(not run.exists(), "Preserve the first revision directory; destination must not exist")
    registration = REGISTRATION.read_bytes()
    require(digest(registration) == REGISTRATION_SHA256, "Published revision registration changed")
    state = source_state(source)
    files, diff, structure = derive(state["raw"])
    timestamp = datetime.now(timezone.utc).isoformat()
    manifest = manifest_value(source, run, state, files, diff, timestamp)
    # Exclusive creation happens only after the original provenance and edit
    # scope have passed. Any interrupted preparation is retained, never reused.
    run.mkdir(parents=True, exist_ok=False)
    for name, raw in state["raw"].items():
        write_bytes(run / "source_snapshot" / name, raw)
    for name, raw in files.items():
        write_bytes(run / name, raw)
    write_bytes(run / REGISTERED_PLAN, registration)
    c.write(run / DIFF, diff); c.write(run / MANIFEST, manifest)
    art, data = input_artifacts(run)
    job = review_job_value(run, state, art, data, structure)
    c.write(run / REVIEW_JOB, job); c.write(run / REVIEW_PREPARATION, preparation_value(run, job, art))
    verified_revision(run)
    return {"run": str(run), "revision_id": REVISION_ID, "same_world_not_independent_circle": True,
            "manifest": str(run / MANIFEST), "diff": str(run / DIFF), "changed_leaf_count": 11,
            "job": str(run / REVIEW_JOB), "job_sha256": c.sha(run / REVIEW_JOB),
            "receipt_role": "independent_semantic_packet_auditor", "prior_execution_ids": state["prior_execution_ids"],
            "models_called": 0, "surface_authorization": False}


def verified_revision(run):
    no_links(run)
    require((run / MANIFEST).is_file() and not (run / MANIFEST).is_symlink(), "Missing revision provenance")
    manifest = c.read(run / MANIFEST)
    require(manifest.get("revision_id") == REVISION_ID and manifest.get("code_artifacts") == code_artifacts(),
            "Revision identity or preparation code changed")
    source = Path(manifest["source_root"]).resolve()
    require(source != run and source not in run.parents and run not in source.parents, "Source/revision overlap")
    state = source_state(source)
    require(inventory(state["raw"]) == manifest["source_files"], "Original run changed after preparation")
    require(inventory(tree_bytes(run / "source_snapshot")) == manifest["source_files"], "Original snapshot changed")
    require(c.sha(run / REGISTERED_PLAN) == REGISTRATION_SHA256, "Registered revision plan changed")
    files, diff, structure = derive(state["raw"])
    expected = manifest_value(source, run, state, files, diff, manifest["created_at_host_utc"])
    require(manifest == expected and (run / MANIFEST).read_bytes() == encoded(expected), "Revision provenance changed")
    require((run / DIFF).read_bytes() == encoded(diff), "Registered before/after edit diff changed")
    for name, raw in files.items():
        path = run / name
        require(path.is_file() and not path.is_symlink() and path.read_bytes() == raw, f"Derived/copied bytes changed: {name}")
    require(not list((run / "private/world").rglob("*.receipt.json")), "Derived world/packets must not claim new model receipts")
    art, data = input_artifacts(run)
    job = review_job_value(run, state, art, data, structure)
    require((run / REVIEW_JOB).read_bytes() == encoded(job), "First full independent audit job changed")
    require((run / REVIEW_PREPARATION).read_bytes() == encoded(preparation_value(run, job, art)),
            "First audit-job hash anchor changed")
    return state, art, data, job


def surface_jobs(run):
    run = Path(run).resolve()
    no_links(run)
    semantic.guard(run)
    require(not (run / HANDOFF).exists(), "Preserve the first surface handoff")
    state, art, data, job = verified_revision(run)
    paths = {"review_job": run / REVIEW_JOB, "review_output": run / REVIEW_OUTPUT,
             "review_receipt": run / REVIEW_RECEIPT, "review_preparation": run / REVIEW_PREPARATION}
    for path in paths.values():
        require(path.is_file() and not path.is_symlink(), f"Missing/linked review file: {path}")
    # Seal raw bytes before parsing or accepting the first output/receipt pair.
    # A failed or malformed first submission cannot be replaced on retry.
    seal = {"revision_id": REVISION_ID, "review_job_sha256": c.sha(paths["review_job"]),
            "review_output_sha256": c.sha(paths["review_output"]),
            "review_receipt_sha256": c.sha(paths["review_receipt"]),
            "revision_manifest_sha256": c.sha(run / MANIFEST), "prepared_by_code_sha256": c.sha(__file__),
            "capture": "first observed output/receipt pair; not semantic approval or provider authentication"}
    seal_path = run / FIRST_OUTPUT
    if not seal_path.exists():
        c.write(seal_path, seal)
    require(not seal_path.is_symlink() and seal_path.read_bytes() == encoded(seal), "First audit output/receipt changed")
    try:
        extra, reviewed = semantic.snapshot(paths)
        require(all(extra[key]["sha256"] == seal[key + "_sha256"] for key in
                    ("review_job", "review_output", "review_receipt")),
                "Audit bytes changed while capturing their first-output anchor")
        reviewer = semantic.execution(extra, reviewed, "review_job", "review_output", "review_receipt",
                                      "independent_semantic_packet_auditor")
        require(reviewer not in state["prior_execution_ids"], "Reviewer reused an original world/planner/auditor session")
        receipt = reviewed["review_receipt"]
        require(Path(receipt["input_path"]).resolve() == paths["review_job"] and
                Path(receipt["output_path"]).resolve() == paths["review_output"], "Actual review receipt paths differ")
        verdict = audit_verdict(reviewed["review_output"], data["protocol"], data["episode_plan"],
                                job["packets"], semantic.hashes(art))
        require(verdict["all_passed"], "First revised independent audit failed; preserve it and do not release authors")
    except (ValueError, KeyError, TypeError) as exc:
        failure = run / "reports/surface_gate_failure.json"
        if not failure.exists():
            c.write(failure, {"revision_id": REVISION_ID, "error": str(exc), "first_output_anchor": seal,
                              "surface_jobs_created": 0, "surface_authorization": False, "models_called": 0})
        raise
    art.update(extra)
    art["first_review_output_anchor"] = {"path": str(seal_path), "sha256": digest(encoded(seal))}
    semantic.unchanged(art)
    authors = []
    for n, packet in enumerate(job["packets"], 1):
        packet_raw = (run / PACKETS[n - 1]).read_bytes()
        require(encoded(packet) == packet_raw, "Reviewed packet embedding differs from exact packet bytes")
        result = assembly.author_job(run, n)
        path = Path(result["job"]); author = c.read(path)
        require(path == run / f"jobs/authors/packet_{n:02d}.json" and
                set(author) == {"job_type", "packet", "instructions", "output_schema", "output_path", "packet_sha256"} and
                author["job_type"] == "isolated_local_surface_author" and
                encoded(author["packet"]) == packet_raw and author["packet_sha256"] == digest(packet_raw) and
                author["output_path"] == str(run / f"raw_authors/packet_{n:02d}.json"),
                "Surface author input differs from the exact independently audited packet")
        art[f"author_job_{n:02d}"] = {"path": str(path), "sha256": c.sha(path)}
        authors.append({"packet_id": packet["packet_id"], "packet_sha256": digest(packet_raw),
                        "author_job": str(path), "author_job_sha256": c.sha(path), "output_path": author["output_path"]})
    verified_revision(run)
    semantic.unchanged(art)
    c.write(run / HANDOFF, {"job_type": "verified_revised_surface_handoff", "revision_id": REVISION_ID,
                           "same_world_not_independent_circle": True, "input_artifacts": art,
                           "input_hashes": semantic.hashes(art), "prepared_by_code_sha256": c.sha(__file__),
                           "reviewer_execution_id": reviewer, "first_review_output_anchor": seal,
                           "authors": authors, "models_called": 0, "surface_authorization": True,
                           "semantic_approval_by_code": False,
                           "dispatch_contract": "Eight fresh isolated authors each receive only their one exact author_job. Preserve all first outputs and actual receipts."})
    return {"manifest": str(run / HANDOFF), "manifest_sha256": c.sha(run / HANDOFF),
            "author_jobs": [a["author_job"] for a in authors], "models_called": 0, "surface_authorization": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "surface-jobs"))
    parser.add_argument("--source", help="Original, unchanged context_v3_03 (prepare only)")
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        if not args.source:
            parser.error("prepare requires --source")
        result = prepare(args.source, args.run)
    else:
        if args.source:
            parser.error("surface-jobs uses the source registered in --run")
        result = surface_jobs(args.run)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
