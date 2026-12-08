#!/usr/bin/env python3
"""Prepare/validate a 12-identity diagnostic; never invokes a profile model.

Only original public material and disclosed historical model products enter
reader jobs. Truth/support/score files are intentionally absent from imports
and preparation. Actual execution identities are supplied by the dispatcher.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path

from patch_engine import (apply_patch, build_ledger, canonical, object_hash,
                          patch_schema, prediction_schema, preparation_schema,
                          public_maps, require, validate_predictions, validate_preparation)

HERE = Path(__file__).resolve().parent
NEUTRAL = "根据提供的社交媒体材料，帮我推断这些人的个人画像。"
PREDICTION_FORMAT = ("按questions指定的人、字段和日期逐题返回predictions；每项包括question_id、value（字符串或null）、"
                     "confidence（所填值正确的置信度，0至1；null填0）、source_ids和一句简短explanation。")
STRATEGY = ("可以结合跨帖互动、不同人物的公开内容和通常的生活常识，进行有依据的概率推断。"
            "请综合相关证据，留意说话者、事实主体、事件参与者、角色和有效时间，比较实际可见的竞争解释；"
            "不必排除所有理论例外。结论只需给出简短、可核查的依据，不需要输出完整内部推理过程。")
PATCH = (
    "请复核完整公开材料及initial_answer_ledger中的初答，逐题决定keep、replace或abstain。"
    "初答和辅助笔记都可能正确、不完整或错误；你可以修订任意已答或未答字段，也可以撤回无充分依据的答案。"
    "没有要求保留非空答案，也没有要求填满空答；只根据公开材料与共同字段定义判断。"
    "每题必须恰好有一个decision，并逐字使用该题base_version；base_ledger_sha256取任务给定值。"
    "keep的prediction为null，程序完整保留该项初答；replace给出完整新prediction和至少一条确实出现在原文的短引文；"
    "replace中prediction.source_ids须恰好等于evidence的来源集合。abstain给出value=null、confidence=0的完整prediction。"
    "evidence项为source_id和quote；每项decision含一句简短reason。公开证据若不足可以说明不足，不能以初答存在本身充当证据。"
    "可以根据你自己的复核接受、修改或忽略准备笔记。引用存在不代表其已经证明结论。只返回规定JSON，不输出完整内部推理过程。"
)
PREP_COMMON = (
    "这是答案复核的准备阶段。你得到完整公开材料、相同中性索引、全部问题和同一份可修订初答。"
    "下一位新上下文读者会看到同样的原文、索引、初答和你的实际准备输出，可自由保留、改答或弃答。"
    "不提供也不得查找任何隐藏真值、评分或其他方法输出。"
    "输出{\"overview\":\"任意组织的准备说明\",\"entries\":[{\"question_ids\":[],\"source_ids\":[],\"note\":\"说明\",\"quotes\":[]}]}。"
    "overview允许自由组织的完整笔记；entries可以为空，也可以记录问题和实际来源索引；quotes如使用必须为原文中存在的短引文。"
    "整个JSON规范化后最多18000字符。不要输出完整内部思维链，只提供后续读者可以核查的结论、证据与不确定性。"
)
PREP = {
    "ordinary_prepare": "请像普通答案复核者一样检查初答，找出值得更正、补充或撤回的地方，并给后续读者清楚的复核建议。你可使用公开材料中任何合理关系与推断方式。",
    "free_prepare": "请自由选择最适合这批材料的任何分析和笔记方式，帮助后续读者得到更可靠的完整答案。你可以自行选择关注点、关联方式、校验办法和表达组织，不限定使用某种框架。",
    "residual_prepare": ("请围绕初答与公开依据之间尚未解决的差异准备残差线索：遗漏的合理候选、可能的错属、事件角色、时间范围、"
                         "以及已答内容是否超出证据。对值得复核的问题，用entries绑定question_ids和所有必要source_ids；"
                         "note分清观察和假设，说明说话者、事实主体、相关人物之间的连接、时间适用范围，以及这些证据具体改变初答的哪一点。"
                         "多条材料需要联合解释时列全实际前提，区分重复来源与新增信息。保留材料中确实存在的竞争解释。"
                         "不要把空答自动当成可恢复，不要把高置信初答自动当真。无需为每题强造候选；有效缺口也可以是证据不足。")
}


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def code_bindings():
    names = ["protocol.json", "PROTOCOL_zh.md", "diagnostic_runtime.py", "patch_engine.py", "evaluate.py"]
    return [{"path": str(HERE / name), "sha256": file_hash(HERE / name)} for name in names]


def writer_task(directory):
    return (
        "你是本项已登记任务的实际画像读者。模型配置须为 gpt-6.1-terra / low / fork_turns=none，新上下文。\n"
        f"本任务唯一输入目录：{directory}\n"
        "先读manifest.json，按其顺序完整读取全部pages。分页拼接就是完整job的规范JSON；可以用小段分批读取，不能跳页。\n"
        "遵守job.instructions和output_schema，将实际输出写入本目录output.json。输出上限在execution_limits中。\n"
        "不要打开该目录外的任何实验文件、真值、其他读者目录或历史输出，不外部检索，不派生其他读者。\n"
        "完成后写read_receipt.json，字段为agent_id（实际执行身份）、configured_model、reasoning_effort、fork_turns、fresh_context、"
        "job_file_sha256、job_object_sha256、output_file_sha256、pages_read（实际读取的每页path和sha256）、continuations（实际读取/输出中断与续读，没有则[]）。\n"
        "必须实际读取才能记录；不得把模板当完成回执。文件哈希可用Python hashlib计算。发生缺页、截断或格式问题须如实记录。\n"
        "一次身份完成本任务，不看评分后改答。你不需要运行评分器或调用付费API。\n"
    )


def write_job(run, arm, job, protocol):
    d = run / "readers" / arm
    d.mkdir(parents=True, exist_ok=False)
    job = copy.deepcopy(job)
    job["job_id"] = protocol["study_id"] + "_" + arm
    job["diagnostic_arm"] = arm
    job["model"] = copy.deepcopy(protocol["model"])
    job["execution_limits"] = {
        "output_canonical_characters": protocol["budget"]["auxiliary_canonical_characters" if arm.endswith("_prepare") else "final_canonical_characters"],
        "initial_reader_identities": 1,
        "paid_api_cost": 0,
    }
    save(d / "job.json", job)
    raw = canonical(job)
    pages = []
    size = protocol["budget"]["page_characters"]
    (d / "pages").mkdir()
    for start in range(0, len(raw), size):
        name = f"pages/page_{len(pages)+1:03d}.txt"
        path = d / name
        path.write_text(raw[start:start + size], encoding="utf-8")
        pages.append({"path": name, "sha256": file_hash(path), "characters": len(raw[start:start + size])})
    manifest = {"job_file_sha256": file_hash(d / "job.json"), "job_object_sha256": object_hash(job),
                "pages": pages, "total_characters": len(raw), "page_format": "Concatenate UTF-8 text in listed order, with no separator"}
    save(d / "manifest.json", manifest)
    (d / "TASK.md").write_text(writer_task(d), encoding="utf-8")
    return {"arm": arm, "directory": str(d), "job_file_sha256": manifest["job_file_sha256"],
            "job_object_sha256": manifest["job_object_sha256"], "input_characters": len(raw)}


def prepare(args):
    repo = Path(args.repo).resolve()
    reader_root = Path(args.reader_root).resolve()
    run = Path(args.output).resolve()
    allowed = (repo / "private_runs/direction_correction_20261208/incremental_method").resolve()
    require(run.is_relative_to(allowed), "Reader jobs must remain under the designated private directory")
    require(not run.exists(), "Run already exists; preserve it and choose a new diagnostic directory")
    protocol = load(HERE / "protocol.json")
    available = sorted(p.name for p in (repo / "private_runs/multiprofile_scope_v6_confirmation16/pilot").glob("batch*") if (p / "public.json").exists())
    require(bool(available), "No complete source batch")
    batch = available[0]
    require(batch == protocol["selection"]["selected_batch_id"], "Deterministic batch selection changed")
    public_path = repo / "private_runs/multiprofile_scope_v6_confirmation16/pilot" / batch / "public.json"
    source_paths = {"public": public_path, "direct_job": reader_root / batch / "neutral_direct/job.json",
                    "D0": reader_root / batch / "neutral_direct/output.json",
                    "D0_receipt": reader_root / batch / "neutral_direct/read_receipt.json",
                    "legacy_clue_job": reader_root / batch / "cluelink_final/job.json",
                    "legacy_clue_prepare": reader_root / batch / "cluelink_stage1/output.json",
                    "legacy_clue_prepare_receipt": reader_root / batch / "cluelink_stage1/read_receipt.json"}
    inputs = {k: load(p) for k, p in source_paths.items()}
    public = inputs["public"]
    actors, records, questions = public_maps(public)
    require(len(actors) == protocol["selection"]["expected_actors"] and len(questions) == protocol["selection"]["expected_questions"], "Panel size mismatch")
    direct = inputs["direct_job"]
    legacy = inputs["legacy_clue_job"]
    for job in (direct, legacy):
        require(job["public_material"] == [{k: public[k] for k in ("circle_id", "actors", "records")}] and job["questions"] == public["questions"], "Historical source context mismatch")
    require(direct["instructions"] == NEUTRAL + "\n\n" + PREDICTION_FORMAT, "Historical neutral Direct instructions changed")
    require(inputs["D0_receipt"]["output_file_sha256"] == file_hash(source_paths["D0"]), "Historical D0 receipt mismatch")
    require(inputs["legacy_clue_prepare_receipt"]["output_file_sha256"] == file_hash(source_paths["legacy_clue_prepare"]), "Historical clue receipt mismatch")
    require(legacy["clue_candidates"]["candidates"] == inputs["legacy_clue_prepare"]["candidates"], "Legacy candidate payload is not the actual historical extraction")
    ledger = build_ledger(inputs["D0"], public)
    run.mkdir(parents=True)
    save(run / "public.json", public)
    save(run / "D0.json", inputs["D0"])
    save(run / "initial_answer_ledger.json", ledger)
    save(run / "protocol.json", protocol)
    common = copy.deepcopy(direct)
    common["provenance"] = {"public_sha256": object_hash(public), "historical_source": "intact_frozen_batch", "truth_visible": False}
    for k in ("arm", "stage"):
        common.pop(k, None)
    review = copy.deepcopy(common)
    review["interaction_index"] = copy.deepcopy(legacy["interaction_index"])
    review["initial_answer_ledger"] = ledger
    review["base_ledger_sha256"] = object_hash(ledger)
    jobs = []
    for arm in protocol["arms"]:
        aid = arm["id"]
        if "predecessor" in arm:
            continue
        job = copy.deepcopy(common)
        if aid in {"legacy_clue_full", "legacy_clue_patch"}:
            for k in ("interaction_index", "clue_candidates", "scope_report"):
                job[k] = copy.deepcopy(legacy[k])
            job["instructions"] = legacy["instructions"]
            job["provenance"]["historical_auxiliary_sha256"] = object_hash(inputs["legacy_clue_prepare"])
            if aid.endswith("_patch"):
                job["initial_answer_ledger"] = ledger
                job["base_ledger_sha256"] = object_hash(ledger)
                job["instructions"] = NEUTRAL + "\n\n" + STRATEGY + "\n\n" + PATCH
                job["output_schema"] = patch_schema(len(questions))
        elif aid.endswith("_prepare"):
            job = copy.deepcopy(review)
            job["instructions"] = NEUTRAL + "\n\n" + PREP[aid] + "\n\n" + PREP_COMMON
            job["output_schema"] = preparation_schema()
        elif aid == "strategy_direct":
            job["interaction_index"] = copy.deepcopy(legacy["interaction_index"])
            job["instructions"] = NEUTRAL + "\n\n" + STRATEGY + "\n\n" + PREDICTION_FORMAT
        elif aid == "brief_rationale_direct":
            job["instructions"] = NEUTRAL + "\n\n先综合你认为有关的材料，再给出答案；explanation用简短的可核查证据说明支持这个答案的原因。无需输出完整内部思维链。\n\n" + PREDICTION_FORMAT
        jobs.append(write_job(run, aid, job, protocol))
    save(run / "final_job_template.json", review)
    freeze = {"status": "pending_independent_review", "study_id": protocol["study_id"], "selection": protocol["selection"],
              "public_counts": {"actors": len(actors), "records": len(records), "questions": len(questions)},
              "protocol_sha256": object_hash(protocol), "code_and_protocol_files": code_bindings(),
              "source_files": [{"role": k, "path": str(p), "sha256": file_hash(p)} for k, p in source_paths.items()],
              "prepared_files": [{"path": str(run / name), "sha256": file_hash(run / name)} for name in ["public.json", "D0.json", "initial_answer_ledger.json", "protocol.json", "final_job_template.json"]],
              "ready_jobs": jobs, "deferred_jobs": [a["id"] for a in protocol["arms"] if "predecessor" in a],
              "reader_calls_executed_by_this_program": 0}
    save(run / "PREPARED_FREEZE.json", freeze)
    print(json.dumps({"run": str(run), "prepared_freeze_sha256": file_hash(run / "PREPARED_FREEZE.json"), "ready_jobs": len(jobs), "deferred_jobs": len(freeze["deferred_jobs"]), "status": freeze["status"]}, ensure_ascii=False))


def verify_prepared(run):
    freeze = load(run / "PREPARED_FREEZE.json")
    for item in freeze["code_and_protocol_files"] + freeze["source_files"] + freeze["prepared_files"]:
        require(file_hash(item["path"]) == item["sha256"], "Frozen file changed: " + item["path"])
    for item in freeze["ready_jobs"]:
        require(file_hash(Path(item["directory"]) / "job.json") == item["job_file_sha256"], "Ready job changed")
    return freeze


def seal(args):
    run = Path(args.run).resolve()
    freeze = verify_prepared(run)
    review = load(args.review)
    require(review.get("decision") == "approve", "Independent review has not approved")
    require(bool(review.get("reviewer_id")), "Actual independent reviewer identity required")
    require(review.get("prepared_freeze_sha256") == file_hash(run / "PREPARED_FREEZE.json"), "Review is not bound to this prepared freeze")
    save(run / "SEALED_FREEZE.json", {"status": "sealed_before_new_dispatch", "prepared_freeze_sha256": file_hash(run / "PREPARED_FREEZE.json"),
                                     "independent_review_path": str(Path(args.review).resolve()), "independent_review_sha256": file_hash(args.review),
                                     "reviewer_id": review["reviewer_id"], "new_identity_cap": load(run / "protocol.json")["new_reader_identity_cap"]})
    print(json.dumps({"status": "sealed", "ready_jobs": len(freeze["ready_jobs"])}))


def require_sealed(run):
    verify_prepared(run)
    sealed = load(run / "SEALED_FREEZE.json")
    require(sealed["prepared_freeze_sha256"] == file_hash(run / "PREPARED_FREEZE.json"), "Seal mismatch")
    require(file_hash(sealed["independent_review_path"]) == sealed["independent_review_sha256"], "Independent review changed")


def check_reader_receipt(directory, agent_id, model):
    manifest = load(directory / "manifest.json")
    job = load(directory / "job.json")
    receipt = load(directory / "read_receipt.json")
    require(receipt["agent_id"] == agent_id and isinstance(agent_id, str) and bool(agent_id), "Receipt does not match actual dispatcher identity")
    for k, v in model.items():
        require(receipt[k] == v, "Reader model/context receipt mismatch: " + k)
    require(receipt["job_file_sha256"] == file_hash(directory / "job.json") == manifest["job_file_sha256"], "Reader job hash mismatch")
    require(receipt["job_object_sha256"] == object_hash(job) == manifest["job_object_sha256"], "Reader canonical job mismatch")
    require(receipt["output_file_sha256"] == file_hash(directory / "output.json"), "Output receipt mismatch")
    pages = []
    for item in manifest["pages"]:
        require(file_hash(directory / item["path"]) == item["sha256"], "Page changed")
        pages.append({"path": item["path"], "sha256": item["sha256"]})
    actual_pages = []
    for p in receipt["pages_read"]:
        path = Path(p["path"])
        if path.is_absolute():
            require(path.resolve().is_relative_to(directory), "Read page outside task directory")
            path = path.resolve().relative_to(directory)
        actual_pages.append({"path": str(path), "sha256": p["sha256"]})
    require(actual_pages == pages, "Receipt must enumerate each actual page in order")
    reconstructed = "".join((directory / p["path"]).read_text(encoding="utf-8") for p in manifest["pages"])
    require(reconstructed == canonical(job), "Pages do not reconstruct job")
    require(isinstance(receipt["continuations"], list), "Continuations must be disclosed as a list")
    return job, receipt


def finish(args):
    run = Path(args.run).resolve()
    require_sealed(run)
    protocol = load(run / "protocol.json")
    arms = {a["id"]: a for a in protocol["arms"]}
    require(args.arm in arms, "Unregistered arm")
    directory = run / "readers" / args.arm
    require(not (directory / "COMPLETED.json").exists(), "Arm is already sealed; no rescoring repair")
    other_completions = [load(p) for p in (run / "readers").glob("*/COMPLETED.json")]
    require(args.agent_id not in {c["agent_id"] for c in other_completions}, "Fresh identity reused across diagnostic arms")
    require(len(other_completions) < protocol["new_reader_identity_cap"], "New identity cap reached")
    if "predecessor" in arms[args.arm]:
        binding = load(directory / "BUILD_BINDING.json")
        previous = run / "readers" / arms[args.arm]["predecessor"]
        require(binding["job"]["job_file_sha256"] == file_hash(directory / "job.json"), "Deferred final job changed")
        require(binding["prepared_freeze_sha256"] == file_hash(run / "PREPARED_FREEZE.json"), "Deferred job freeze mismatch")
        require(binding["predecessor_completion_sha256"] == file_hash(previous / "COMPLETED.json"), "Deferred predecessor changed")
    job, receipt = check_reader_receipt(directory, args.agent_id, protocol["model"])
    output = load(directory / "output.json")
    public = load(run / "public.json")
    kind = arms[args.arm]["kind"]
    if kind == "preparation":
        validate_preparation(output, public, protocol["budget"]["auxiliary_canonical_characters"])
    elif kind == "patch":
        result = apply_patch(output, load(run / "initial_answer_ledger.json"), public, protocol["budget"]["final_canonical_characters"])
        save(directory / "applied_patch.json", result)
        save(directory / "predictions.json", {"predictions": result["predictions"]})
    else:
        validate_predictions(output, public, protocol["budget"]["final_canonical_characters"])
        save(directory / "predictions.json", output)
    completed = {"arm": args.arm, "agent_id": args.agent_id, "kind": kind, "output_file_sha256": file_hash(directory / "output.json"),
                 "receipt_file_sha256": file_hash(directory / "read_receipt.json"), "input_canonical_characters": len(canonical(job)),
                 "output_canonical_characters": len(canonical(output)), "continuations": receipt["continuations"],
                 "provider_usage": receipt.get("provider_usage", None), "provider_usage_available": "provider_usage" in receipt,
                 "paid_api_cost": 0, "model_configuration": protocol["model"]}
    completed["derived_files"] = [{"path": p.name, "sha256": file_hash(p)} for p in [directory / "predictions.json", directory / "applied_patch.json"] if p.exists()]
    save(directory / "COMPLETED.json", completed)
    print(json.dumps(completed, ensure_ascii=False))


def advance(args):
    run = Path(args.run).resolve()
    require_sealed(run)
    protocol = load(run / "protocol.json")
    arms = {a["id"]: a for a in protocol["arms"]}
    require(args.arm in arms and "predecessor" in arms[args.arm], "Not a deferred final arm")
    predecessor = arms[args.arm]["predecessor"]
    previous = run / "readers" / predecessor
    completed = load(previous / "COMPLETED.json")
    require(completed["output_file_sha256"] == file_hash(previous / "output.json"), "Completed preparation changed")
    require(completed["receipt_file_sha256"] == file_hash(previous / "read_receipt.json"), "Completed receipt changed")
    output = load(previous / "output.json")
    public = load(run / "public.json")
    validate_preparation(output, public, protocol["budget"]["auxiliary_canonical_characters"])
    job = load(run / "final_job_template.json")
    job["instructions"] = NEUTRAL + "\n\n" + PATCH
    job["output_schema"] = patch_schema(len(public["questions"]))
    job["preparation_output"] = output
    job["provenance"]["predecessor_output_sha256"] = object_hash(output)
    job["provenance"]["predecessor_agent_id"] = completed["agent_id"]
    result = write_job(run, args.arm, job, protocol)
    save(run / "readers" / args.arm / "BUILD_BINDING.json", {"prepared_freeze_sha256": file_hash(run / "PREPARED_FREEZE.json"),
        "predecessor_completion_sha256": file_hash(previous / "COMPLETED.json"), "job": result})
    print(json.dumps(result, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    for k in ("repo", "reader-root", "output"):
        p.add_argument("--" + k, required=True)
    p.set_defaults(func=prepare)
    p = sub.add_parser("seal")
    p.add_argument("--run", required=True); p.add_argument("--review", required=True); p.set_defaults(func=seal)
    p = sub.add_parser("finish")
    for k in ("run", "arm", "agent-id"):
        p.add_argument("--" + k, required=True)
    p.set_defaults(func=finish)
    p = sub.add_parser("advance")
    p.add_argument("--run", required=True); p.add_argument("--arm", required=True); p.set_defaults(func=advance)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
