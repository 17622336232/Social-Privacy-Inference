"""Public ClueLink CLI. See README_zh.md for complete examples."""
import argparse
import http.client
import json
from pathlib import Path
import subprocess
import sys

import jsonschema

from . import backends, experiment
from .protocol import ARMS, DEMO, verify_release


def parser():
    cmd = argparse.ArgumentParser(prog="python -m research_cluelink.reproduction", description=__doc__)
    sub = cmd.add_subparsers(dest="action", required=True)
    sub.add_parser("verify", help="check the entire public release and operating cards")
    commands = {}
    for key, text in (("init", "register a new run without calling a model"),
                      ("demo", "check the standalone fixture and offline scoring"),
                      ("next", "export only the next reader packet"),
                      ("import", "import one manual response"),
                      ("run", "invoke automatic backend for one or more pending stages"),
                      ("status", "verify completed outputs and report pending work"),
                      ("score", "after completion, score against an authorized local reference")):
        commands[key] = sub.add_parser(key, help=text)
        commands[key].add_argument("directory", type=Path)
    init = commands["init"]
    init.add_argument("--model", required=True, help="actual model identifier, never a key")
    init.add_argument("--backend", choices=("manual", "command", "http"), default="manual")
    init.add_argument("--command", help="shell-free executable and args. Reads a JSON task on stdin")
    init.add_argument("--endpoint", help="full chat completions URL. Bearer key from CLUELINK_API_KEY")
    init.add_argument("--timeout", type=int, default=600, help="backend timeout in seconds")
    init.add_argument("--method", choices=("v3", "v4"), default="v4")
    init.add_argument("--arms", nargs="+", choices=ARMS, default=ARMS)
    source = init.add_mutually_exclusive_group()
    source.add_argument("--targets", default="p0001", help="p0001,p0003 or p0001:p0010 or first100 or all")
    source.add_argument("--fixture", action="store_true", help="use the independent demo world")
    init.add_argument("--historical-controls", action="store_true", help="intersect generic arm with old 20-person list")
    steps = commands["run"].add_mutually_exclusive_group()
    steps.add_argument("--steps", type=int, default=1, help="maximum new stages, default 1")
    steps.add_argument("--all", action="store_true", help="run all remaining stages")
    commands["run"].add_argument("--retry", action="store_true", help="allow a new call after a failed attempt")
    commands["import"].add_argument("response", type=Path)
    commands["import"].add_argument("--task-id", required=True, help="task_id printed by next")
    commands["import"].add_argument("--context", required=True, help="distinct actual context identifier")
    commands["score"].add_argument("--reference", type=Path, required=True)
    commands["score"].add_argument("--decisions", type=Path)
    return cmd


def main(args):
    action = args.action
    if action == "verify":
        return verify_release()
    run = args.directory.resolve()
    if action == "demo":
        reader = backends.settings("demo", "deterministic-fixture-only", None, None, 1)
        experiment.init(run, reader, "", fixture=True)
        with experiment.locked(run) as cfg:
            summary = experiment.operate(run, cfg, "run", count=None)
            from .scoring import score
            result = score(run, cfg, DEMO / "reference.json")
            return {"demo_only": True, "message": "Fixture interface check only. No model experiment.",
                    "completed_stages": summary["completed"], **result}
    if action == "init":
        reader = backends.settings(args.backend, args.model, args.endpoint, args.command, args.timeout)
        return experiment.init(run, reader, args.targets, args.arms, args.method,
                               args.historical_controls, args.fixture)
    with experiment.locked(run) as cfg:
        if action == "score":
            from .scoring import score
            return score(run, cfg, args.reference, args.decisions)
        options = {}
        if action == "run":
            if args.steps < 1:
                raise ValueError("--steps must be positive")
            options.update(count=None if args.all else args.steps, retry=args.retry)
        if action == "import":
            options.update(response=args.response, task_id=args.task_id, context=args.context)
        return experiment.operate(run, cfg, action, **options)


if __name__ == "__main__":
    try:
        value = main(parser().parse_args())
        print(json.dumps(value, indent=2, ensure_ascii=False))
    except jsonschema.ValidationError as error:
        sys.exit(f"Invalid response at {error.json_path}: {error.message[:350]}")
    except (ValueError, KeyError, TypeError, IndexError, OSError,
            http.client.HTTPException, subprocess.TimeoutExpired) as error:
        sys.exit(f"ClueLink: {error}")
