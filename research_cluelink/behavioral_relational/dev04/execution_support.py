#!/usr/bin/env python3
"""Archive actual reader dispatches and complete outputs; never call a model.

The caller must supply the agent identity returned by the actual dispatch tool.
File hashes and self-reported reading coverage are consistency checks, not
independent authentication of a remote model service. Incomplete attempts are
retained outside the accepted-output directory and cannot be silently accepted.
"""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("behavior_pipeline", HERE.parent / "pipeline.py")
pipeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def new_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def field(data, *names):
    for name in names:
        if name in data:
            return data[name]
    raise ValueError("Missing reading metadata: " + ", ".join(names))


def dispatch(run, stage, folder, agent_id, commit):
    run, folder = Path(run).resolve(), Path(folder).resolve()
    job = pipeline.job_path(run, stage)
    view = read(folder / "view/manifest.json")
    assert job.read_bytes() == (folder / "task.json").read_bytes()
    assert view["job_sha256"] == sha(job)
    assert agent_id.startswith("/root/") and agent_id.count("/") >= 2
    data = {"agent_id": agent_id, "actual_spawn_return": {"task_name": agent_id},
            "configured_model": "gpt-6.1-terra", "reasoning_effort": "low",
            "fresh_context": True, "fork_turns": "none", "stage": stage,
            "job_sha256": sha(job), "isolated_reader_folder": str(folder),
            "view_manifest_sha256": sha(folder / "view/manifest.json"),
            "expected_pages": len(view["parts"]), "accounts": view["accounts"],
            "records": view["records"], "public_freeze_commit": commit,
            "recorded_at_utc": dt.datetime.now(dt.timezone.utc).isoformat()}
    path = run / "dispatches" / (stage + ".json")
    new_json(path, data)
    return {"dispatch": str(path), "agent_id": agent_id, "job_sha256": sha(job)}


def accept(run, stage):
    run = Path(run).resolve()
    record = read(run / "dispatches" / (stage + ".json"))
    folder = Path(record["isolated_reader_folder"])
    meta = read(folder / "execution_meta.json")
    view = read(folder / "view/manifest.json")
    job = pipeline.job_path(run, stage)
    assert sha(folder / "view/manifest.json") == record["view_manifest_sha256"]
    assert job.read_bytes() == (folder / "task.json").read_bytes()
    assert field(meta, "input_task_sha256", "input_sha256") == record["job_sha256"] == sha(job)
    assert meta["output_sha256"] == sha(folder / "output.json")
    pages = field(meta, "fully_read_pages", "pages_read", "read_pages")
    numbers = [int(str(p).removeprefix("part_").removesuffix(".json")) for p in pages]
    assert numbers == list(range(1, len(view["parts"]) + 1)), "Incomplete or duplicate page coverage"
    assert field(meta, "accounts", "accounts_read", "fully_read_accounts") == view["accounts"]
    assert field(meta, "records", "records_read", "fully_read_records") == view["records"]
    assert field(meta, "other_inputs_read", "other_input_read", "read_other_inputs") is False
    for part in view["parts"]:
        assert sha(folder / "view" / part["path"]) == part["sha256"]
    output = read(folder / "output.json")
    pipeline.validate_response(read(job), output)
    assert pipeline.verify_freeze(run)["ok"]
    destination = run / "outputs" / (stage + ".json")
    receipt_path = run / "receipts" / (stage + ".json")
    assert not destination.exists() and not receipt_path.exists(), "Never replace an accepted output"
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as f:
        f.write((folder / "output.json").read_bytes())
    receipt = {**record, "output_sha256": sha(destination), "read_coverage_complete": True,
               "read_coverage_metadata": meta, "coverage_semantics": "Reader self-report with complete view/hash consistency."}
    new_json(receipt_path, receipt)
    return {"stage": stage, "output_sha256": sha(destination), "accounts": view["accounts"],
            "records": view["records"], "pages": len(view["parts"]),
            "note_characters": len(output["notes"]) if "notes" in output else None}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("dispatch")
    for name in ("run", "stage", "folder", "agent-id", "commit"):
        a.add_argument("--" + name, required=True)
    a = sub.add_parser("accept")
    a.add_argument("--run", required=True)
    a.add_argument("--stage", required=True)
    args = p.parse_args()
    result = (dispatch(args.run, args.stage, args.folder, args.agent_id, args.commit)
              if args.command == "dispatch" else accept(args.run, args.stage))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
