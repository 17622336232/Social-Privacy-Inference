#!/usr/bin/env python3
"""Register the two note limits, then prepare/seal through the frozen candidate runner."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from types import FunctionType, SimpleNamespace

HERE = Path(__file__).resolve().parent
if not __package__:
    sys.path.insert(0, str(HERE.parents[2]))
from research_cluelink.direction_correction_20261208.relation_candidates import runner

base = runner.base
MANIFEST = Path("amendments/note_budget_v1/manifest.json")
ORIGINAL = {"two_pass_raw": base.NOTE_BUDGET, "delivered": base.NOTE_BUDGET}
LIMITS = {"two_pass_raw": 36000, "delivered": 18000}
SUPPLEMENT = ("\n统一笔记额度修订。Home、Full 两份准备原答分别转成紧凑 JSON 后，合计最多 36,000 个 Unicode 字符。"
              "本段取代前文对两份原答合计额度的旧说明。最终交给修订者的 preparation.json 最多 18,000 个 Unicode 字符。"
              "每个紧凑文件计入末尾的一个换行。\n").encode()


def sha(path):
    return base.digest(path.read_bytes())


def compact_size(raw):
    return len(base.encode(base.decode(raw)).decode())


def amendment_hashes():
    return {p.name: sha(p) for p in (Path(__file__), HERE / "AMENDMENT_NOTE_BUDGET_zh.md")}


def verified_manifest(run):
    manifest = base.read(run / MANIFEST)
    if (manifest["freeze_sha256"] != sha(run / "registry/freeze.json") or
            manifest["amendment_files"] != amendment_hashes() or manifest["original_limits"] != ORIGINAL or
            manifest["effective_limits"] != LIMITS):
        raise ValueError("registered freeze, amendment source or limits changed")
    return manifest


def input_matches(path, inputs, answered=False):
    names = set(inputs) | ({"raw.json"} if answered else set())
    return ({p.name for p in path.iterdir()} == names and
            all((path / name).read_bytes() == data for name, data in inputs.items()))


def register(run, existing_p01=False):
    if (run / MANIFEST).exists():
        manifest = verified_manifest(run)
        if existing_p01 != bool(manifest["already_issued"]):
            raise ValueError("amendment already registered with a different starting history")
        return manifest
    freeze = base.read(run / "registry/freeze.json")
    if (freeze.get("protocol") != runner.PROTOCOL or freeze["implementation"] != runner.implementation() or
            freeze["matched_note_limit"] != ORIGINAL["two_pass_raw"]):
        raise ValueError("expected the original registered candidate protocol")
    _, _, frozen = base.registry(run)
    manifest = {"amendment": "note_budget_v1", "registered_at": datetime.now(timezone.utc).isoformat(),
                "freeze_sha256": frozen, "amendment_files": amendment_hashes(), "original_limits": ORIGINAL,
                "effective_limits": LIMITS, "matched_arms": sorted(base.MATCHED), "already_issued": {},
                "format_processing": [], "superseded_pre_dispatch": {}}
    if existing_p01:
        if (run / "sealed/p01/cluelink/final").exists():
            raise ValueError("expected amendment before p01 ClueLink final")
        for stage in ("home", "full"):
            key = f"p01/cluelink/{stage}"
            inputs, _, _, _ = runner.build_inputs(run, "p01", "cluelink", stage)
            path = run / "readers" / key
            if not input_matches(path, inputs, answered=True):
                raise ValueError(f"already-issued inputs differ from the original runner: {key}")
            raw = (path / "raw.json").read_bytes()
            attempt = run / "attempts" / key / base.digest(raw) / "raw.json"
            if attempt.read_bytes() != raw:
                raise ValueError(f"original response differs from preserved attempt: {key}")
            manifest["already_issued"][key] = {"input_files": base.hashes(inputs), "raw_sha256": base.digest(raw),
                                              "raw_compact_characters": compact_size(raw)}
        repair = Path("repairs/p01/cluelink/full_format")
        manifest["format_processing"].append({"stage": "p01/cluelink/full", "type": "one_format_only_retry",
            "directory": str(repair), "files": {n: sha(run / repair / n) for n in ("TASK.md", "raw.json", "changes.json")},
            "raw_compact_characters": compact_size((run / repair / "raw.json").read_bytes()),
            "used_for_sealing": False, "selected_response": "original_reader_raw"})
        for target in ("p02", "p03", "p04"):
            key = f"{target}/cluelink/home"
            path = run / "readers" / key
            if path.exists():
                inputs, _, _, _ = runner.build_inputs(run, target, "cluelink", "home")
                if not input_matches(path, inputs):
                    raise ValueError(f"expected an unanswered original draft: {key}")
                manifest["superseded_pre_dispatch"][key] = base.hashes(inputs)
    base.publish((run / MANIFEST).parent, {MANIFEST.name: base.pretty(manifest)})
    return manifest


def build_inputs(run, target, arm, stage):
    inputs, public, qs, frozen = runner.build_inputs(run, target, arm, stage)
    if arm in base.MATCHED:
        issued = verified_manifest(run)["already_issued"].get(f"{target}/{arm}/{stage}")
        if issued:
            if issued["input_files"] != base.hashes(inputs):
                raise ValueError("already-issued reader inputs differ from the amendment record")
        else:
            inputs["TASK.md"] += SUPPLEMENT
    return inputs, public, qs, frozen


def with_bindings(function, **overrides):
    """Reuse a frozen function with local dependencies, leaving both imported modules untouched."""
    return FunctionType(function.__code__, {**function.__globals__, **overrides}, function.__name__,
                        function.__defaults__, function.__closure__)


# The two frozen producers use one ceiling for raw and delivered data. Give their local
# copies room for the raw JSON, then check the actual delivered bytes separately below.
raw_ceiling = LIMITS["two_pass_raw"]
base_producer = with_bindings(base.response_files, NOTE_BUDGET=raw_ceiling)
candidate_producer = with_bindings(runner.response_files, base=SimpleNamespace(
    **{**vars(base), "NOTE_BUDGET": raw_ceiling, "response_files": base_producer}))


def response_files(run, target, arm, stage, public, questions, inputs, raw):
    products, stats = candidate_producer(run, target, arm, stage, public, questions, inputs, raw)
    if stage == "home":
        stats["home_compact_raw_characters"] = compact_size(raw)
    if stage == "full":
        delivered = len(products["preparation.json"].decode())
        total = stats["two_pass_note_characters"]
        if total > raw_ceiling or delivered > LIMITS["delivered"]:
            raise ValueError(f"matched note budgets exceeded: raw={total}/36000, delivered={delivered}/18000")
        stats["full_compact_raw_characters"] = compact_size(raw)
        stats["home_compact_raw_characters"] = total - stats["full_compact_raw_characters"]
    return products, stats


def prepare(run, target, arm, stage):
    if arm in base.SINGLE:
        return runner.prepare(run, target, arm, stage)
    key = f"{target}/{arm}/{stage}"
    manifest = verified_manifest(run)
    archive = run / "superseded_pre_dispatch" / key
    path = run / "readers" / key
    if key in manifest["superseded_pre_dispatch"] and not archive.exists() and path.exists():
        dispatches = (run / "DISPATCHES.jsonl").read_bytes().splitlines()
        dispatched = any((r["target"], r["arm"], r["stage"]) == (target, arm, stage)
                         for r in map(base.decode, dispatches))
        if dispatched or (run / "sealed" / key).exists() or (run / "attempts" / key).exists():
            raise ValueError(f"cannot supersede a stage already dispatched or attempted: {key}")
        original, _, _, _ = runner.build_inputs(run, target, arm, stage)
        if base.hashes(original) != manifest["superseded_pre_dispatch"][key] or not input_matches(path, original):
            raise ValueError(f"pre-dispatch draft changed: {key}")
        archive.parent.mkdir(parents=True, exist_ok=True)
        path.rename(archive)
    return with_bindings(runner.prepare, build_inputs=build_inputs)(run, target, arm, stage)


def seal(run, target, arm, stage, response, agent, model=base.study.MODEL, effort=base.study.EFFORT):
    if arm in base.SINGLE:
        return runner.seal(run, target, arm, stage, response, agent, model, effort)
    manifest = verified_manifest(run)
    issued = manifest["already_issued"].get(f"{target}/{arm}/{stage}")
    if issued and sha(Path(response)) != issued["raw_sha256"]:
        raise ValueError("expected the preserved original reader response")
    if issued and stage == "home":  # Keep the pre-amendment Home receipt verbatim.
        return runner.seal(run, target, arm, stage, response, agent, model, effort)
    origin = {k: manifest[k] for k in ("amendment", "amendment_files", "original_limits", "effective_limits", "format_processing")}
    origin.update({"manifest_sha256": sha(run / MANIFEST), "instruction_raw_limit": ORIGINAL["two_pass_raw"] if issued else raw_ceiling,
                   "instruction_version": "original_as_dispatched" if issued else "amended_before_dispatch"})
    if issued:
        origin["selected_original_raw_sha256"] = issued["raw_sha256"]
    amended_seal = with_bindings(runner.seal, build_inputs=build_inputs, response_files=response_files)
    return amended_seal(run, target, arm, stage, response, agent, model, effort, origin=origin)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("register", "prepare", "seal"):
        p = commands.add_parser(name)
        p.add_argument("run", type=Path)
        if name == "register":
            p.add_argument("--existing-p01", action="store_true")
            continue
        p.add_argument("target")
        p.add_argument("arm", choices=sorted(base.SINGLE | base.MATCHED))
        p.add_argument("stage", choices=["answer", "home", "full", "final"])
        if name == "seal":
            p.add_argument("response", type=Path)
            p.add_argument("--agent", required=True)
            p.add_argument("--model", default=base.study.MODEL)
            p.add_argument("--effort", default=base.study.EFFORT)
    args = vars(parser.parse_args())
    command = args.pop("command")
    try:
        with base.run_lock(args["run"]):
            result = {"register": register, "prepare": prepare, "seal": seal}[command](**args)
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.exit(2, f"{command}: {exc}\n")


if __name__ == "__main__":
    main()
