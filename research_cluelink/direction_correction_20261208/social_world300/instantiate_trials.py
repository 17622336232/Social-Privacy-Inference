#!/usr/bin/env python3
"""Create independent, immutable circle trial code and pre-text question registries.

No authoring, profiling, API calls, scoring, or outcome-based selection occurs here.
"""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def encoded(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()


def put_once(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Refusing to change registered input: {path}")
    else:
        path.write_bytes(data)


def instantiate(root, schema):
    schedule = []
    for number in range(1, 15):
        circle = f"c{number:02d}"
        code = root / "trials" / circle / "code"
        run = root / "trials" / circle / "run"
        protocol = json.loads((HERE / "protocol.template.json").read_text())
        protocol["protocol"] = f"social-world300-{circle}-20261209-v1"
        protocol["targets"] = [f"{circle}p{i:02d}" for i in range(1, 21)]
        protocol["control_targets"] = protocol["targets"][:4]
        protocol["question_selection"]["total"] = 320
        protocol["budget"].update(primary_new_calls=80, control_new_calls=8, total_new_calls=88)
        protocol["cohort"]["circle"] = circle
        protocol["cohort"]["role"] = "first_independent_confirmation" if number == 1 else "new_expansion_circle"
        for name in ("trial.py", "evaluate.py", "METHOD_zh.md"):
            put_once(code / name, (HERE / name).read_bytes())
        put_once(code / "protocol.json", encoded(protocol))
        command = [sys.executable, str(code / "trial.py"), "register", str(run), str(schema)]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        schedule.append({"circle": circle, "targets": protocol["targets"],
                         "control_targets": protocol["control_targets"], "questions": 320,
                         "design_freeze_sha256": hashlib.sha256((run / "registry/design_freeze.json").read_bytes()).hexdigest(),
                         "role": protocol["cohort"]["role"]})
    record = {"schema_version": 1, "legacy_development_people": 20, "new_people": 280,
              "new_questions": 4480, "selection": "fixed circle and actor order before public writing",
              "circles": schedule, "new_profiling_calls_completed_by_this_program": 0}
    put_once(root / "EXPERIMENT_SCHEDULE.json", encoded(record))
    return {"new_people_registered": 280, "new_questions_registered": 4480,
            "model_calls": 0, "schedule": str(root / "EXPERIMENT_SCHEDULE.json")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("schema", type=Path)
    args = parser.parse_args()
    print(json.dumps(instantiate(args.root.resolve(), args.schema.resolve()), ensure_ascii=False))
