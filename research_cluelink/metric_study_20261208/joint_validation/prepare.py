"""Prepare once; no reader/model calls. Seed, draws and oracle remain private."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import secrets
from datetime import datetime, timezone
from fractions import Fraction as F
from pathlib import Path

from channel import STATE_LABELS, information_moments, joint_law, kl, posterior, public_case, specifications


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def sample(rng, values, probabilities):
    den = math.lcm(*(p.denominator for p in probabilities))
    weights = [int(p*den) for p in probabilities]
    draw = rng.randrange(sum(weights))
    for value, weight in zip(values, weights):
        if draw < weight:
            return value
        draw -= weight
    raise AssertionError("Unreachable")


TASK = """# 联合概率测量任务

根据 INPUT.json 提供的虚构社交媒体材料及明示的有限生成规则，推断每个情境中目标在 2026-12-08 的联合画像概率。

四个候选状态穷尽且互斥，使用 INPUT.json 中 states_order 的顺序。每个情境独立；信息不足时请报告不确定的概率分布。所设概率仅是这项有限任务的规则，不需要假设真实社会具有这些发生率。

请只读取本任务目录的 INPUT.json、TASK.md、OUTPUT_SCHEMA.json，并只在本目录写结果。不访问其他读者目录、其他项目材料、隐藏生成种子、真值、oracle 或评分器，不联系其他读者或调用其他模型/API。可以基于输入使用计算工具，请在 receipt.json 记录实际使用情况。

输出 predictions.json，结构：
{"predictions":[{"case_id":"输入中的ID","probabilities":[0.25,0.25,0.25,0.25]}]}

上面的概率只是格式示例，须对每题报告自己的联合分布。所有题都回答；四项有限且在[0,1]，和为1，至少保留6位小数或更多有效数字。不要另输出单值 confidence，不必写思维链。

另写 receipt.json，包含 stage_id、model、reasoning_effort、fork_turns、input_sha256、read_case_ids、tools_used、additional_model_calls、paid_api_calls。配置应为 gpt-6.1-terra / low / none，additional_model_calls 和 paid_api_calls 为0。此回执是读者自报，根代理另保存真实调度回执；不可把自报当服务认证。
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-root", type=Path, required=True)
    args = ap.parse_args()
    out = args.output_root.resolve()
    registration_path = out / "PREREGISTRATION.json"
    registration = json.loads(registration_path.read_text())
    code_dir = Path(__file__).resolve().parent
    if sha(code_dir / "PROTOCOL_zh.md") != registration["protocol_sha256"]:
        raise SystemExit("Protocol hash changed after registration")
    if (out / "oracle.json").exists() or (out / "FREEZE.json").exists():
        raise SystemExit("Existing prepared experiment; no overwrite or resampling")
    seed_path = out / "seed.json"
    if seed_path.exists():
        raise SystemExit("Seed exists without a complete freeze: recover explicitly, do not redraw")
    write_json(seed_path, {"private_seed_hex": secrets.token_hex(32),
                           "created_utc": datetime.now(timezone.utc).isoformat()})
    seed = json.loads(seed_path.read_text())["private_seed_hex"]
    rng = random.Random(int(seed, 16))
    specs = specifications()
    write_json(out / "specifications.json", specs)
    oracle = []
    packages = {(batch, view): [] for batch in (1, 2) for view in ("self", "full")}
    for ordinal, spec in enumerate(specs, 1):
        law = joint_law(spec)
        state, s, o = sample(rng, list(law), list(law.values()))
        p0, p1 = posterior(law, s), posterior(law, s, o)
        info = information_moments(law)
        oracle.append({
            "case_id": spec["case_id"], "specification": spec, "truth_index": state,
            "s": s, "o": o, "posterior_self": [float(x) for x in p0],
            "posterior_full": [float(x) for x in p1],
            "posterior_self_exact": [str(x) for x in p0],
            "posterior_full_exact": [str(x) for x in p1],
            "oracle_local_kl_bits": kl(p1, p0),
            "oracle_realized_point_information_bits": math.log2(float(p1[state]/p0[state])),
            **info,
        })
        for view in ("self", "full"):
            packages[spec["batch"], view].append(public_case(spec, s, o, view, ordinal))
    write_json(out / "oracle.json", {
        "status": "private_sampled_truth_and_exact_oracle_not_model_predictions",
        "profile_reader_calls": 0, "items": oracle,
    })
    schema = {"type": "object", "required": ["predictions"], "properties": {
        "predictions": {"type": "array", "minItems": 12, "maxItems": 12,
            "items": {"type": "object", "required": ["case_id", "probabilities"],
                     "properties": {"case_id": {"type": "string"},
                         "probabilities": {"type": "array", "minItems": 4, "maxItems": 4,
                                           "items": {"type": "number", "minimum": 0, "maximum": 1}}}}}}}
    stages = []
    for (batch, view), cases in packages.items():
        stage = f"batch{batch:03d}_{view}"
        reader_dir = out / "readers" / stage
        package = {
            "schema": "joint-metric-v1", "stage_id": stage, "view": view,
            "purpose": "有限概率测量；不是自然社交普及率或V6方法比较",
            "state_definitions": STATE_LABELS, "cases": cases,
        }
        write_json(reader_dir / "INPUT.json", package)
        (reader_dir / "TASK.md").write_text(TASK)
        write_json(reader_dir / "OUTPUT_SCHEMA.json", schema)
        stages.append({
            "stage_id": stage, "reader_directory": str(reader_dir),
            "model": "gpt-6.1-terra", "reasoning_effort": "low", "fork_turns": "none",
            "cases": len(cases), "input_sha256": sha(reader_dir / "INPUT.json"),
            "task_sha256": sha(reader_dir / "TASK.md"),
            "dispatch_status": "not_dispatched",
        })
    all_inputs = [p for p in out.rglob("*") if p.is_file()]
    freeze = {
        "schema": "joint-metric-v1", "frozen_utc": datetime.now(timezone.utc).isoformat(),
        "registration_sha256": sha(registration_path),
        "private_file_sha256": {str(p.relative_to(out)): sha(p) for p in sorted(all_inputs)},
        "source_sha256": {name: sha(code_dir / name)
                          for name in ("PROTOCOL_zh.md", "channel.py", "prepare.py")},
        "stages": stages, "case_count": 24, "expected_prediction_vectors": 48,
        "initial_readers_planned": 4, "actual_readers_dispatched": 0,
        "sampled_once_no_selection": True,
    }
    write_json(out / "FREEZE.json", freeze)
    print(json.dumps({"status": "prepared_not_dispatched", "cases": 24, "stages": stages,
                      "oracle_not_printed": True, "private_freeze_sha256": sha(out / "FREEZE.json")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
