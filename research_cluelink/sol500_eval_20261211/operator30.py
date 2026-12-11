#!/usr/bin/env python3
"""Record real dispatches and seal returned files; never invokes a model."""
import argparse
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
MODULE = HERE / "relation_discovery30_v1/runner.py"
sys.path.insert(0, str(MODULE.parent))
spec = importlib.util.spec_from_file_location("relation30_runner", MODULE)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def mark(run, target, arm, agent):
    job = runner.read(run / "prompts" / target / arm / "single/job.json")
    record = {"agent_id": agent, "model": "gpt-6.1-terra", "effort": "medium",
              "fresh_context": True, "paid_api_cost": 0,
              "input_sha256": job["input_sha256"],
              "dispatched_at": datetime.now(timezone.utc).isoformat(),
              "identity_evidence": "Actual collaboration.spawn_agent request with exact model/effort and fork_turns=none returned this task path; not independent service-side authentication."}
    path = run / "raw" / target / arm / "single/dispatch_receipt.json"
    if path.exists():
        old = runner.read(path)
        assert old["agent_id"] == agent and old["input_sha256"] == record["input_sha256"]
        return {"target_id": target, "arm": arm, "agent_id": agent, "already_recorded": True}
    runner.write_once(path, runner.encode(record))
    op = run / "operator"
    op.mkdir(exist_ok=True)
    with (op / "dispatches.jsonl").open("a") as out:
        out.write(json.dumps({"target_id": target, "arm": arm, **record}, ensure_ascii=False) + "\n")
    return {"target_id": target, "arm": arm, "agent_id": agent}


def seal_list(run, arm, targets):
    results = []
    for target in targets:
        folder = run / "raw" / target / arm / "single"
        if not (folder / "incoming.json").exists():
            results.append({"target_id": target, "status": "no_return_yet"})
            continue
        try:
            receipt = runner.seal(run, target, arm, "single", folder / "incoming.json", folder / "dispatch_receipt.json")
            results.append({"target_id": target, "status": "sealed", "statistics": receipt.get("statistics")})
        except Exception as exc:
            results.append({"target_id": target, "status": "validation_error", "error": str(exc)[:5000]})
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    sub = p.add_subparsers(dest="command", required=True)
    m = sub.add_parser("mark"); m.add_argument("target"); m.add_argument("arm"); m.add_argument("agent")
    s = sub.add_parser("seal-list"); s.add_argument("arm"); s.add_argument("targets", nargs="+")
    q = sub.add_parser("prepare"); q.add_argument("arm"); q.add_argument("targets", nargs="+")
    args = p.parse_args()
    run = args.run.resolve()
    if args.command == "mark":
        result = mark(run, args.target, args.arm, args.agent)
    elif args.command == "seal-list":
        result = seal_list(run, args.arm, args.targets)
    else:
        result = []
        for t in args.targets:
            j = runner.prepare_single(run, t, args.arm)
            result.append({k: j[k] for k in ("target_id", "arm", "input_characters", "model_input", "raw_output")})
    print(json.dumps(result, ensure_ascii=False))
