#!/usr/bin/env python3
"""Operator convenience wrapper; persists state, never invokes any model.

Only finish a job after the actual collaboration worker completion notice.
Reservations and marks must be separated by a real fresh spawn acknowledgement.
"""
import argparse
import fcntl
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("sol500_dispatch", HERE / "dispatch.py")
dispatch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dispatch)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("finish-reserve", "reserve", "mark", "status"))
    parser.add_argument("run", type=Path)
    parser.add_argument("arguments", nargs="*")
    parser.add_argument("--operator", default="/root")
    args = parser.parse_args()
    run = args.run.resolve()
    with (run / "operator/queue.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        finished, jobs, marked = [], [], None
        if args.action == "finish-reserve":
            count, identifiers = int(args.arguments[0]), args.arguments[1:]
            finished = [dispatch.finish(run, item) for item in identifiers]
            if count:
                jobs = dispatch.reserve(run, count)
        elif args.action == "reserve":
            jobs = dispatch.reserve(run, int(args.arguments[0]))
        elif args.action == "mark":
            marked = dispatch.mark(run, *args.arguments)
        state = dispatch.summary(run)
        state.update(operator=args.operator,
                     status="paused_by_user" if state.get("scope_complete") else "running",
                     last_update_utc=dispatch.now(), authoritative_queue="operator/queue.json",
                     source="Derived from actual queue and sealed receipts; no inferred completion")
        dispatch.dump(run / "operator/OPERATOR_STATE.json", state)
    result = {"finished": finished, "marked": marked,
              "completed_stages": state["completed_stages"],
              "completed_targets_main": state["completed_targets_main"],
              "jobs": [{key: job[key] for key in ("job_id", "target_id", "arm", "stage", "model_input", "raw_output", "maximum_output_characters")} for job in jobs]}
    if args.action == "status":
        result["status"] = state
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
