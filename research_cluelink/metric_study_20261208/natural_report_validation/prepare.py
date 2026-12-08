"""Prepare or byte-rebuild one locally preregistered sample; never calls a model."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import secrets
from datetime import datetime, timezone
from pathlib import Path

import numpy
import scipy

from generator import (VERSION, STATES, SIZES, BATCH_SIZE, make_cases,
                       reader_case, population_information)
from provenance import create_formal_freeze

CODE = Path(__file__).resolve().parent
SOURCE_FILES = ["PROTOCOL_zh.md", "README.md", "DISPATCH_TEMPLATE.md", "generator.py",
                "prepare.py", "score.py", "validate_preparation.py", "report_io.py", "execution_evidence.py",
                "provenance.py", "validate_revision.py", "REVISION_001_zh.md",
                "validate_revision_002.py", "REVISION_002_zh.md"]
DEPENDENCY = CODE.parent / "joint_validation" / "event_bounds.py"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def source_hashes():
    return {**{name: sha(CODE / name) for name in SOURCE_FILES},
            "../joint_validation/event_bounds.py": sha(DEPENDENCY)}


COMMON_TASK = """# 虚构读书站活动的概率报告

目标在新一期四周中有且只有一个登记常驻站点（青禾站或白榆站），以及一个固定班日（周六或周日）。这四种组合穷尽且互斥。下列上周和这周活动都发生在这期四周以内，固定排班在这期内不变。活动帖只是零散经历，可能包括临时帮班或参访，不保证每次活动等于登记排班。

请根据 INPUT.json 的公开文字，报告目标这一期固定排班的概率。每个案例是独立的虚构环境；昵称不表示隐状态。没有给出的统计发生率请勿当作已知；请报告你基于现有材料的不确定判断。信息不足时仍给概率，不输出一个单值 confidence。无需写推理过程。

只读本目录 TASK.md、INPUT.json、OUTPUT_SCHEMA.json；只在本目录写 predictions.json 和 receipt.json。不得读其他读者、生成器、协议、种子、隐藏真值、oracle、评分器或外部资料。不调用其他模型/API。不搜索生成规则。可使用计算工具整理本任务已提供材料及自己的概率，并在回执说明。

所有输入案例必须有且只有一条输出。概率是[0,1]内有限数字；允许0和1。保留至少6位有效数字更便于区分舍入与真实不一致。不要将未提供的分布规则当作题意。

另写 receipt.json，包含 stage_id、model、reasoning_effort、fork_turns、input_sha256、read_case_ids、tools_used、files_read、additional_model_calls、paid_api_calls、provider_usage。配置为 gpt-6.1-terra / low / none，额外模型和付费API为0；无服务端usage则填null。回执是自报，根代理另保存真实调度。请如实列完整读取的案例，不能只写“已读全部”。
"""
TASK_BY_REPORT = {
    "events": """
本目录只报告 INPUT.json 每题列出的五个事件各自为真的概率。请逐一回答自然语言事件；不要额外输出联合状态向量，不必为每题解释。

predictions.json 格式：
{"predictions":[{"case_id":"输入ID","event_probabilities":{"E01":0.5,"E02":0.5,"E03":0.25,"E04":0.5,"E05":0.5}}]}

这些数字只是格式示例，不是先验、规律或推荐答案。
""",
    "joint": """
本目录只报告四种联合状态的概率，按 INPUT.json 中 state_definitions 的索引0、1、2、3排序。四项总和必须为1。不要额外输出单事件概率或解释。

predictions.json 格式：
{"predictions":[{"case_id":"输入ID","probabilities":[0.25,0.25,0.25,0.25]}]}

这些数字只是格式示例，不是先验、规律或推荐答案。
""",
}


def output_schema(report, count):
    probability = {"type": "number", "minimum": 0, "maximum": 1}
    field = ("event_probabilities" if report == "events" else "probabilities")
    value = ({"type": "object", "required": [f"E0{i}" for i in range(1, 6)],
              "additionalProperties": False,
              "properties": {f"E0{i}": probability for i in range(1, 6)}}
             if report == "events" else
             {"type": "array", "minItems": 4, "maxItems": 4, "items": probability})
    return {"type": "object", "required": ["predictions"], "additionalProperties": False,
            "properties": {"predictions": {"type": "array", "minItems": count, "maxItems": count,
               "items": {"type": "object", "required": ["case_id", field], "additionalProperties": False,
                         "properties": {"case_id": {"type": "string"}, field: value}}}}}


def payloads(seed_data):
    """Pure payload generation; rebuilding does not require new random draws."""
    cases = [row for split in ("dev", "test") for row in make_cases(split, seed_data[split])]
    payload = {"oracle.json": {
        "schema": VERSION, "status": "sampled_truth_not_model_predictions", "actual_model_readers": 0,
        "population": population_information(), "items": cases,
    }}
    stages = []
    for split in ("dev", "test"):
        for batch in range(1, SIZES[split] // BATCH_SIZE[split] + 1):
            group = [x for x in cases if x["split"] == split and x["batch"] == batch]
            for report in ("events", "joint"):
                for view in ("self", "full"):
                    stage = f"{split}_batch{batch:03d}_{report}_{view}"
                    folder = f"readers/{stage}"
                    package = {"schema": VERSION, "stage_id": stage,
                        "view": view, "report_format": report,
                        "state_definitions": STATES,
                        "case_independence": "每个案例是独立虚构环境；每种排班都有可能。",
                        "cases": [reader_case(x, view, report) for x in group]}
                    payload[f"{folder}/INPUT.json"] = package
                    payload[f"{folder}/TASK.md"] = COMMON_TASK + TASK_BY_REPORT[report]
                    payload[f"{folder}/OUTPUT_SCHEMA.json"] = output_schema(report, len(group))
                    stages.append({"stage_id": stage, "split": split, "batch": batch,
                        "report": report, "view": view, "cases": len(group),
                        "reader_directory_relative": folder,
                        "case_ids": [x["case_id"] for x in group],
                        "model": "gpt-6.1-terra", "reasoning_effort": "low", "fork_turns": "none",
                        "dispatch_status": "not_dispatched"})
    return payload, stages


def write_payloads(out, payload):
    for relative, obj in payload.items():
        path = out / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(obj, str):
            path.write_text(obj)
        else:
            dump(path, obj)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-root", type=Path, required=True)
    ap.add_argument("--rebuild-from", type=Path,
                    help="Private seed.json from this version; create payloads in a new temporary directory")
    ap.add_argument("--freeze-existing", action="store_true", help="Root-only after independent review; no sampling")
    ap.add_argument("--review-file", type=Path, help="New independent pass review bound to the active source revision")
    args = ap.parse_args()
    out = args.output_root.resolve()
    if args.freeze_existing:
        if args.rebuild_from:
            raise SystemExit("Freeze and reconstruction are separate operations")
        if args.review_file is None:
            raise SystemExit("--review-file is required; existence of FREEZE is not evidence of a passed review")
        create_formal_freeze(out, CODE, args.review_file)
        dump(out / "EXECUTION_STATUS.json", {"schema": VERSION, "status": "frozen_not_executed",
            "actual_initial_readers": 0, "actual_prediction_records": 0, "paid_api_calls": 0})
        status_path = CODE / "PREPARATION_STATUS.json"
        if status_path.is_file():
            status = json.loads(status_path.read_text())
            status.update({"status": "frozen_not_executed", "formal_freeze_created": True,
                           "private_freeze_sha256": sha(out / "FREEZE.json")})
            dump(status_path, status)
        print(json.dumps({"status": "frozen_not_executed", "actual_readers": 0,
                          "private_freeze_sha256": sha(out / "FREEZE.json")}))
        return
    if out.exists() and any(out.iterdir()):
        raise SystemExit("Output directory is not empty; refuse overwrite/resampling")
    out.mkdir(parents=True, exist_ok=True)
    if args.rebuild_from:
        seed = json.loads(args.rebuild_from.read_text())
        payload, stages = payloads(seed["seeds"])
        write_payloads(out, payload)
        print(json.dumps({"status": "reconstruction_only_not_executed", "payloads": len(payload)}))
        return
    registered = datetime.now(timezone.utc).isoformat()
    registration = {
        "schema": VERSION, "status": "local_preregistration_draft_pending_root_review",
        "registered_utc": registered, "source_sha256": source_hashes(),
        "planned_case_counts": SIZES, "planned_initial_readers": 12,
        "planned_case_view_report_records": 160, "actual_readers": 0,
        "probability_interval_radii": [0.0, 0.005, 0.02],
        "joint_uniform_mixture_epsilons": [0.0, 1e-6, 1e-3],
        "joint_decimal_mass_tolerance": 1e-8,
        "selection_by_reader_performance": False,
        "external_registration": False,
    }
    # Register source and protocol before producing either private random seed.
    dump(out / "PREREGISTRATION_DRAFT.json", registration)
    seed_data = {"schema": VERSION, "seeds": {split: secrets.token_hex(32) for split in SIZES},
                 "created_utc": datetime.now(timezone.utc).isoformat(),
                 "sampled_once_no_selection": True}
    dump(out / "seed.json", seed_data)
    payload, stages = payloads(seed_data["seeds"])
    write_payloads(out, payload)
    dispatch_template = (CODE / "DISPATCH_TEMPLATE.md").read_text()
    for stage in stages:
        folder = out / stage["reader_directory_relative"]
        stage["input_sha256"] = sha(folder / "INPUT.json")
        stage["task_sha256"] = sha(folder / "TASK.md")
        message = dispatch_template.replace("{reader_directory}", str(folder))
        stage["dispatch_message"] = message
        stage["dispatch_message_sha256"] = hashlib.sha256(message.encode()).hexdigest()
    dump(out / "DISPATCH_PLAN.json", {"schema": VERSION, "status": "prepared_not_dispatched", "stages": stages})
    frozen_paths = sorted(p for p in out.rglob("*") if p.is_file())
    manifest = {"schema": VERSION, "status": "prepared_not_executed_pending_root_review",
              "prepared_utc": datetime.now(timezone.utc).isoformat(),
              "source_sha256": source_hashes(),
              "private_file_sha256": {str(p.relative_to(out)): sha(p) for p in frozen_paths},
              "planned_initial_readers": 12, "actual_readers": 0,
              "environment": {"python": platform.python_version(), "numpy": numpy.__version__, "scipy": scipy.__version__}}
    dump(out / "PREPARATION_MANIFEST.json", manifest)
    dump(out / "dispatches.json", {"schema": VERSION, "status": "not_dispatched", "records": []})
    dump(out / "EXECUTION_STATUS.json", {"schema": VERSION, "status": "prepared_not_executed",
        "actual_initial_readers": 0, "actual_prediction_records": 0, "paid_api_calls": 0})
    status = {"schema": VERSION, "status": "prepared_not_executed_pending_root_review",
        "prepared_cases": SIZES, "prepared_initial_reader_jobs": 12,
        "planned_case_view_report_records": 160,
        "actual_model_readers": 0, "actual_prediction_records": 0, "paid_api_calls": 0,
        "private_seed_and_truth_public": False, "sampling_selection": "one draw per split; no outcome selection",
        "private_preparation_manifest_sha256": sha(out / "PREPARATION_MANIFEST.json"), "formal_freeze_created": False,
        "environment": manifest["environment"]}
    dump(CODE / "PREPARATION_STATUS.json", status)
    print(json.dumps(status, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
