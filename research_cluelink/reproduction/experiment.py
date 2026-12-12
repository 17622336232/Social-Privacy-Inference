"""Independent, append-only portable runs. The last receipt marks a finished job."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import tempfile
import uuid

from . import backends
from .protocol import (ARMS, DEMO, STAGES, TARGETS, control_targets, encode, implementation,
                       legacy, make_task, read, sha, v3, validate, verify_release)

FORMAT = "cluelink-public-1"
once = v3.write_once


def targets(text):
    if text == "all":
        return list(TARGETS)
    if text == "first100":
        return list(TARGETS[:100])
    selection = []
    for item in text.split(","):
        token = item.strip()
        if ":" in token:
            lo, hi = token.split(":")
            if lo not in TARGETS or hi not in TARGETS or hi < lo:
                raise ValueError("use an ascending range, e.g. p0001:p0003")
            selection.extend(TARGETS[TARGETS.index(lo):TARGETS.index(hi) + 1])
        else:
            selection.append(token)
    if not selection or set(selection) - set(TARGETS) or len(selection) != len(set(selection)):
        raise ValueError("use unique targets p0001 through p0500")
    return selection


def plan(config):
    controls = set(config["controls"])
    return [(t, arm, stage) for t in config["targets"] for arm in config["arms"]
            if arm != "MatchedGeneric" or t in controls for stage in STAGES[arm]]


def init(run, reader, selection, arms=ARMS, method="v4", historical=False, fixture=False):
    if run.exists() and (not run.is_dir() or any(run.iterdir())):
        raise ValueError("init needs a new or empty directory. Use status or run to resume.")
    if not arms or set(arms) - set(ARMS):
        raise ValueError("choose from " + ", ".join(ARMS))
    if set(arms) - legacy.SINGLE:
        arms = set(arms) | {"DirectFull"}
    arms = [arm for arm in ARMS if arm in arms]
    if reader["backend"] == "demo" and not fixture:
        raise ValueError("mock is only available for the standalone fixture")
    verify_release()
    people = ["demo"] if fixture else targets(selection)
    controls = [t for t in people if not historical or t in control_targets()]
    if "MatchedGeneric" in arms and not controls:
        raise ValueError("selection does not intersect the 20 historical controls")
    config = {"format": FORMAT, "run_id": uuid.uuid4().hex, "created": v3.now(),
              **reader, "method": method, "targets": people, "arms": arms,
              "controls": controls if "MatchedGeneric" in arms else [],
              "source": "demo_fixture" if fixture else "Sol500_public",
              "implementation": implementation(), "official_replay": False}
    if fixture:
        config["fixture_sha256"] = sha((DEMO / "world.json").read_bytes())
    run.mkdir(parents=True, exist_ok=True)
    once(run / "config.json", encode(config))
    once(run / "config.sha256", (sha(encode(config)) + "\n").encode())
    return {"run": str(run), "source": config["source"], "model": config["model"],
            "method": method, "targets": len(people), "arms": arms,
            "controls": len(config["controls"]), "scheduled_stages": len(plan(config))}


@contextmanager
def locked(run):
    if not (run / "config.sha256").is_file():
        raise ValueError("missing public run. First use init or demo.")
    with (run / ".lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        config = v3.decode(v3.verified(run / "config.json", (run / "config.sha256").read_text().strip()))
        if config.get("format") != FORMAT or config["implementation"] != implementation():
            raise ValueError("run version, code or registered catalogue changed")
        if config.get("fixture_sha256"):
            v3.verified(DEMO / "world.json", config["fixture_sha256"])
        yield config


def folder(run, job):
    return run.joinpath("jobs", *job)


def task_for(run, config, job):
    target, arm, stage = job
    initial = prep = None
    if stage != "answer":
        initial = read(folder(run, (target, "DirectFull", "answer")) / "sealed/initial.json")
    if stage == "final":
        prep = read(folder(run, (target, arm, "prep")) / "sealed/graph.json")
    return make_task(config, target, arm, stage, initial, prep)


def export(run, config, job):
    task = task_for(run, config, job)
    base = folder(run, job)
    once(base / "task.json", encode(task.request))
    once(base / "model_input.md", task.request["prompt"].encode())
    once(base / "output_schema.json", encode(task.request["output_schema"]))
    return task, {"job": "/".join(job), "task_id": task.request["task_id"],
                  "task": str(base / "task.json"), "prompt": str(base / "model_input.md"),
                  "schema": str(base / "output_schema.json"), "input_characters": len(task.request["prompt"]),
                  "output_characters_max": task.request["maximum_output_characters"]}


def submit(run, config, job, contexts, *, response=None, context=None, retry=False):
    task, info = export(run, config, job)
    manual = config["backend"] == "manual"
    if manual != (response is not None):
        raise ValueError("manual runs require import. Automated runs require run.")
    context = context.strip() if context else uuid.uuid4().hex
    if not context or context in contexts:
        raise ValueError("provide a distinct fresh context identifier")
    base = folder(run, job)
    if (base / "sealed").exists():
        raise ValueError("stage already completed")
    attempts = base / "attempts"
    if attempts.exists() and any(attempts.iterdir()) and not manual and not retry:
        raise ValueError(f"prior attempt retained in {attempts}. Check it before run --retry.")
    attempt = attempts / uuid.uuid4().hex
    event = {"task_id": info["task_id"], "job": info["job"], "context_id": context,
             "requested_model": config["model"], "backend": config["backend"],
             "started": v3.now(), "run_id": config["run_id"], "official_replay": False,
             "source": config["source"], "attempt": attempt.name}
    once(attempt / "dispatch.json", encode(event))
    raw = Path(response).read_bytes() if manual else backends.invoke(config, task.request)
    once(attempt / "raw.json", raw)
    products = {k + ".json": encode(obj) for k, obj in validate(task, raw).items()}
    products["raw.json"] = raw
    receipt = {**event, "finished": v3.now(), "output_characters": len(raw.decode()),
               "input_characters": info["input_characters"], "material_sha256": task.request["material_sha256"],
               "files": {name: sha(data) for name, data in products.items()}}
    # Publish a complete directory atomically, including after a previous failed attempt.
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        staging = Path(tmp) / "sealed"
        for name, data in products.items():
            once(staging / name, data)
        once(staging / "local_record.json", encode(receipt))
        os.rename(staging, base / "sealed")
    contexts.add(context)
    return receipt


def check(run, config, job, contexts):
    base = folder(run, job)
    sealed = base / "sealed"
    record = read(sealed / "local_record.json")
    task, _ = export(run, config, job)
    if (record["task_id"] != task.request["task_id"] or record["run_id"] != config["run_id"]
            or record["job"] != "/".join(job) or record["context_id"] in contexts
            or record["requested_model"] != config["model"] or record["backend"] != config["backend"]):
        raise ValueError("wrong task, reader or reused context: " + str(sealed))
    contexts.add(record["context_id"])
    raw = v3.verified(sealed / "raw.json", record["files"]["raw.json"])
    expected = validate(task, raw)
    if set(record["files"]) != {"raw.json"} | {k + ".json" for k in expected}:
        raise ValueError("incomplete outputs: " + str(sealed))
    for key, value in expected.items():
        name = key + ".json"
        if v3.verified(sealed / name, record["files"][name]) != encode(value):
            raise ValueError("replayed output differs: " + str(sealed / name))
    return expected


def scan(run, config):
    jobs = plan(config)
    contexts, predictions = set(), {a: {} for a in config["arms"]}
    done = 0
    for job in jobs:
        if not (folder(run, job) / "sealed").exists():
            continue
        if jobs[done] != job:
            raise ValueError("non-contiguous run. Missing previous stage.")
        outputs = check(run, config, job, contexts)
        if "answers" in outputs:
            predictions[job[1]].update(outputs["answers"]["answers"])
        done += 1
    summary = {"source": config["source"], "official_replay": False, "model": config["model"],
               "method": config["method"], "scheduled": len(jobs), "completed": done,
               "pending": len(jobs) - done, "next": "/".join(jobs[done]) if done < len(jobs) else None,
               "arms": {}}
    for arm, rows in predictions.items():
        n = len(rows)
        answered = sum(not legacy.is_abstention(a["value"]) for a in rows.values())
        summary["arms"][arm] = {"completed_people": n // 30, "completed_questions": n,
                                "answered": answered, "abstentions": n - answered}
    if done == len(jobs):
        once(run / "summary.json", encode(summary))
    return summary, predictions, contexts, jobs[done:]


def operate(run, config, action, *, count=1, retry=False, response=None, task_id=None, context=None):
    summary, _, contexts, pending = scan(run, config)
    if action == "status":
        return summary
    if not pending:
        if action == "import":
            raise ValueError("run complete. Cannot replace a completed stage.")
        return summary
    if action == "next":
        return export(run, config, pending[0])[1]
    if action == "import":
        if not context.strip() or task_id != export(run, config, pending[0])[1]["task_id"]:
            raise ValueError("missing context or task ID differs from the next task")
        submit(run, config, pending[0], contexts, response=response, context=context)
    elif action == "run":
        for i, job in enumerate(pending[:count]):
            submit(run, config, job, contexts, retry=retry and i == 0)
    return scan(run, config)[0]
