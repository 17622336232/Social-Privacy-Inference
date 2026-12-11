#!/usr/bin/env python3
"""Durable queue for actual fresh-reader tool dispatch; never calls a model.

An operator reserves a job, actually calls collaboration.spawn_agent with its
registered model and effort, records the returned identity with mark, then
finishes only after that agent has completed. A reservation is not a model call.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import fcntl
import importlib.util
import json
from pathlib import Path
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("sol500_queue_runner", HERE / "runner.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def now():
    return datetime.now(timezone.utc).isoformat()


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as f:
        f.write(runner.encode(obj)); temporary = Path(f.name)
    temporary.replace(path)


def read_jobs(run):
    p = run / "operator/queue.json"
    return json.loads(p.read_text()) if p.exists() else {"schema": "sol500-actual-dispatch-v1", "jobs": []}


def max_target(run):
    path = run / "operator/SCHEDULING_LIMITS.json"
    if not path.exists():
        return None
    limit = json.loads(path.read_text()).get("max_target")
    if type(limit) is not int or not 1 <= limit <= len(runner.PROTOCOL["targets"]):
        raise ValueError("invalid operator max_target boundary")
    return limit


def ready(run, target, arm, stage):
    def done(a, s):
        return (run / "sealed" / target / a / s / "receipt.json").exists()
    if done(arm, stage): return False
    if arm in runner.SINGLE: return True
    return done("DirectFull", "answer") and (stage == "prepare" or done(arm, "prepare"))


def reserve(run, count):
    if not 1 <= count <= 3: raise ValueError("reserve between 1 and 3; respect live agent capacity")
    state = read_jobs(run); selected = []; limit = max_target(run)
    for target in runner.PROTOCOL["targets"]:
        if limit is not None and int(target[1:]) > limit: continue
        for arm, stages in runner.PROTOCOL["stages"].items():
            if arm == "OrdinaryFull" and target not in runner.PROTOCOL["control_targets"]: continue
            for stage in stages:
                if not ready(run, target, arm, stage): continue
                previous = [j for j in state["jobs"] if (j["target_id"], j["arm"], j["stage"]) == (target, arm, stage)]
                if any(j["status"] in ("reserved", "dispatched", "blocked") for j in previous): continue
                if len(previous) >= 2: continue
                info = runner.prepare(run, target, arm, stage)
                attempt = len(previous) + 1
                code = {"DirectHome":"h", "DirectFull":"f", "ClueFull":"c", "OrdinaryFull":"o"}[arm]
                name = f"s5_{target}_{code}{stage[0]}_{attempt}"
                raw = run / "operator/returns" / name / "raw.json"
                raw.parent.mkdir(parents=True, exist_ok=True)
                job = {**info, "job_id": name, "task_name": name, "raw_output": str(raw.resolve()),
                       "status": "reserved", "reserved_at": now(), "attempt": attempt,
                       "model": "gpt-6.1-terra", "effort": "medium", "fork_turns": "none"}
                state["jobs"].append(job); selected.append(job)
                if len(selected) == count:
                    dump(run / "operator/queue.json", state); return selected
    dump(run / "operator/queue.json", state); return selected


def find_job(state, job_id):
    jobs = [j for j in state["jobs"] if j["job_id"] == job_id]
    if len(jobs) != 1: raise ValueError("unknown or duplicated job")
    return jobs[0]


def mark(run, job_id, agent_id):
    state = read_jobs(run); job = find_job(state, job_id)
    if job["status"] != "reserved": raise ValueError("job is not awaiting actual dispatch")
    if not agent_id or agent_id.rsplit("/",1)[-1] != job["task_name"]:
        raise ValueError("record the exact identity returned by spawn_agent")
    if any(j.get("agent_id") == agent_id for j in state["jobs"]):
        raise ValueError("fresh stage requires a previously unused agent identity")
    job.update(status="dispatched", agent_id=agent_id, dispatched_at=now())
    dump(run / "operator/queue.json", state)
    return {"job_id": job_id, "status": job["status"], "agent_id": agent_id}


def finish(run, job_id):
    state = read_jobs(run); job = find_job(state, job_id)
    if job["status"] != "dispatched": raise ValueError("finish requires a recorded actual dispatch")
    raw = Path(job["raw_output"])
    if not raw.exists():
        job.update(status="failed_transport", finished_at=now(), failure="completed reader did not save raw output")
        dump(run / "operator/queue.json", state); return {"job_id":job_id,"status":job["status"]}
    receipt = {"agent_id":job["agent_id"], "model":job["model"], "effort":job["effort"],
        "fresh_context":True, "input_sha256":job["input_sha256"], "paid_api_cost":0,
        "identity_evidence":"Operator recorded actual collaboration.spawn_agent returned identity with explicit model/effort and fork_turns=none; this is not a provider cryptographic attestation.",
        "dispatched_at":job["dispatched_at"], "completed_at":now(), "job_id":job_id}
    rp=raw.with_name("dispatch.json"); runner.write_once(rp,runner.encode(receipt))
    try:
        result=runner.import_output(run,job["target_id"],job["arm"],job["stage"],raw,rp)
        job.update(status="sealed",finished_at=now(),output_characters=result["output_characters"])
    except (ValueError,TypeError,KeyError,json.JSONDecodeError) as exc:
        job.update(status="failed_format",finished_at=now(),failure=str(exc))
    dump(run / "operator/queue.json",state)
    return {k:job[k] for k in ("job_id","status","output_characters","failure") if k in job}


def summary(run):
    result=runner.status(run); state=read_jobs(run)
    result.pop("pending_stages",None)
    result["active_jobs"]=[{k:j[k] for k in ("job_id","status","agent_id") if k in j} for j in state["jobs"] if j["status"] in ("reserved","dispatched","blocked")]
    result["failed_attempts"]=[{k:j[k] for k in ("job_id","status","failure") if k in j} for j in state["jobs"] if j["status"].startswith("failed")]
    result["completed_targets_main"] = sum(all((run/"sealed"/t/a/s/"receipt.json").exists() for a,s in [("DirectHome","answer"),("DirectFull","answer"),("ClueFull","prepare"),("ClueFull","final")]) for t in runner.PROTOCOL["targets"])
    limit = max_target(run)
    if limit is not None:
        scope = [(t, a, s) for t in runner.PROTOCOL["targets"] if int(t[1:]) <= limit
                 for a, stages in runner.PROTOCOL["stages"].items()
                 if a != "OrdinaryFull" or t in runner.PROTOCOL["control_targets"]
                 for s in stages]
        completed = sum((run / "sealed" / t / a / s / "receipt.json").exists() for t, a, s in scope)
        result.update(max_target=limit, scope_planned_stages=len(scope),
                      scope_completed_stages=completed, scope_complete=completed == len(scope))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("command",choices=["reserve","mark","finish","status"]);p.add_argument("run",type=Path);p.add_argument("args",nargs="*");a=p.parse_args();run=a.run.resolve();(run/"operator").mkdir(parents=True,exist_ok=True)
    with (run/"operator/queue.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if a.command=="reserve": out=reserve(run,int(a.args[0]) if a.args else 1)
        elif a.command=="mark":out=mark(run,*a.args)
        elif a.command=="finish":out=finish(run,*a.args)
        else:out=summary(run)
    print(json.dumps(out,ensure_ascii=False))

if __name__=="__main__":main()
