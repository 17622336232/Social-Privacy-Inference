"""Command line for the fictional profile lab."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time
import uuid

from profile_lab.app.server import DEFAULT_DATA, DEFAULT_PRIVATE, Lab, compare_jobs, serve
from profile_lab.reader import MODEL, EFFORT, SubscriptionReader, find_cli
from profile_lab.registry import DEFAULT_METHOD, Registry


def dump(payload):
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private", type=Path, default=DEFAULT_PRIVATE)
    p.add_argument("--public", type=Path, default=DEFAULT_DATA)
    p.add_argument("--codex", type=Path)
    commands = p.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor")
    doctor.add_argument("--probe-registered", action="store_true",
                        help="Make one explicit request to verify the registered subscribed model")
    doctor.add_argument("--model", default=MODEL)
    doctor.add_argument("--effort", default=EFFORT)
    commands.add_parser("data", add_help=False)
    server = commands.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8765)
    server.add_argument("--offline", action="store_true")
    server.add_argument("--max-calls", type=int, default=70)
    server.add_argument("--model", default=MODEL)
    server.add_argument("--effort", default=EFFORT)
    method = commands.add_parser("methods")
    m = method.add_subparsers(dest="method_command", required=True)
    m.add_parser("list")
    fork = m.add_parser("fork")
    fork.add_argument("--from", dest="parent", required=True)
    fork.add_argument("--name", required=True)
    fork.add_argument("--prompt", type=Path)
    fork.add_argument("--plugin", type=Path)
    fork.add_argument("--description", default="自定义开发版本")
    fork.add_argument("--acceptor", choices=("verified", "defer"), help="Versioned residual acceptance ablation")
    inference = commands.add_parser("run")
    inference.add_argument("--target", required=True)
    inference.add_argument("--method", default=DEFAULT_METHOD)
    inference.add_argument("--budget", type=int, default=8)
    inference.add_argument("--idempotency-key")
    inference.add_argument("--max-calls", type=int, default=70)
    inference.add_argument("--model", default=MODEL)
    inference.add_argument("--effort", default=EFFORT)
    inference.add_argument("--resume", action="store_true")
    commands.add_parser("jobs")
    replay = commands.add_parser("replay")
    replay.add_argument("--run", required=True)
    replay.add_argument("--offline", action="store_true", required=True)
    comparison = commands.add_parser("compare")
    comparison.add_argument("--run-a", required=True)
    comparison.add_argument("--run-b", required=True)
    export = commands.add_parser("export")
    export.add_argument("--run", required=True)
    export.add_argument("--format", choices=("json", "csv", "paper"), required=True)
    export.add_argument("--out", type=Path, required=True)
    study = commands.add_parser("study", help="Current Profile Lab research queue")
    study.add_argument("action", choices=("status", "advance", "pause", "resume"))
    study.add_argument("--track", choices=("terra", "sol-medium-history"), default="terra")
    study.add_argument("--live", action="store_true", help="Execute registered development comparisons on the existing subscription")
    research = commands.add_parser("research", help="Historical sealed Terra branch diagnostic")
    research.add_argument("--benchmark", type=Path, required=True)
    research.add_argument("--groups", type=int, default=8)
    research.add_argument("--stage", choices=("branch_plan", "supervise", "train"), required=True)
    research.add_argument("--max-calls", type=int, default=80)
    research.add_argument("--resume", action="store_true")
    return p


def main(original=None):
    args = list(sys.argv[1:] if original is None else original)
    if args and args[0] == "data":
        from profile_lab.data.__main__ import main as data_main
        sys.argv = [sys.argv[0], *args[1:]]
        return data_main()
    options = parser().parse_args(args)
    command = options.command
    if command == "doctor":
        reader = SubscriptionReader(options.private / "requests", options.codex, model=options.model,
                                    effort=options.effort)
        if options.probe_registered:
            from profile_lab.reader import probe_registered
            result = probe_registered(options.private, options.codex, model=options.model, effort=options.effort)
            dump(result)
            return 0 if result["usable"] else 2
        exists = reader.cli.is_file()
        dump({"python": sys.version.split()[0], "data_exists": options.public.is_file(),
              "model": reader.model, "effort": reader.effort, "reader_cli": str(find_cli(options.codex)),
              "subscription_ready": exists and reader.status(), "reader_availability": reader.availability(), "bwrap": bool(shutil.which("bwrap")),
              "gpu_cli": bool(shutil.which("nvidia-smi")), "kvm_read_write": os.access("/dev/kvm", os.R_OK | os.W_OK)})
    elif command == "methods":
        reader = SubscriptionReader(options.private / "requests", options.codex)
        registry = Registry(options.private / "methods", reader.status())
        if options.method_command == "list":
            dump({"methods": registry.public()})
        else:
            dump(registry.fork(options.parent, options.name, options.prompt, options.plugin,
                               options.description, acceptor=options.acceptor))
    elif command == "study":
        if options.track == "terra":
            from profile_lab.terra_study import execute
            dump(execute(options.private, options.action, live=options.live))
        else:
            from profile_lab.study import advance, status
            if options.action not in ("status", "advance"):
                raise ValueError("The historical Sol Medium entry supports status and advance only")
            dump(status(options.private) if options.action == "status" else
                 advance(options.private, live=options.live, cli=options.codex))
    elif command == "research":
        from profile_lab.research import execute
        dump(execute(options.benchmark, options.private, options.stage, options.groups,
                     options.codex, options.max_calls))
    else:
        lab = Lab(options.public, options.private, options.codex, live=command in ("serve", "run") and
                  not getattr(options, "offline", False), max_calls=getattr(options, "max_calls", 70),
                  model=getattr(options, "model", MODEL), effort=getattr(options, "effort", EFFORT))
        if command == "serve":
            return serve(lab, options.host, options.port, os.environ.get("PROFILE_LAB_KEY"))
        if command == "run":
            key = options.idempotency_key
            if options.resume and not key:
                raise ValueError("--resume requires the original --idempotency-key")
            job = lab.submit({"target_id": options.target, "method_id": options.method,
                              "budget": options.budget, "idempotency_key": key or uuid.uuid4().hex},
                             resume=options.resume)
            print("job=" + job["id"], file=sys.stderr, flush=True)
            while job["status"] in ("queued", "running"):
                time.sleep(1)
                job = lab.get(job["id"])
            lab.pool.shutdown()
            dump(job)
            return 0 if job["status"] == "complete" else 2
        if command == "jobs":
            dump({"jobs": lab.list()})
        if command == "replay":
            from profile_lab.evaluation import public_replay, replay
            output = public_replay(lab, options.run) if options.run.startswith("public-") else replay(lab, options.run)
            dump(output)
        if command == "compare":
            dump(compare_jobs(lab.get(options.run_a), lab.get(options.run_b)))
        if command == "export":
            from profile_lab.evaluation import export
            dump(export(lab, options.run, options.format, options.out))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError) as exc:
        parser().exit(2, str(exc) + "\n")
