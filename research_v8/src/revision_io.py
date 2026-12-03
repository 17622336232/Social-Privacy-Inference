"""Immutable receipts and common postprocessing for paired revision sessions.

Uses experiment_io for session starts and direct validation. No model calls or
grades. Invalid raw outputs are preserved and no partial graph edit is applied.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import time
from pathlib import Path

import experiment_io as io
import source_graph_compiler_v2 as v2
import source_graph_compiler_v3 as v3
from evidence_output_policies import postprocess_prediction
from source_graph_revision import apply_patch, object_digest, schema_errors


def utcnow():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def check_freeze(packet, freeze_path):
    freeze_path = Path(freeze_path).resolve()
    receipt = json.loads(freeze_path.read_text())
    base = freeze_path.parent
    errors = []
    for entry in receipt["artifacts"]:
        path = (base / entry["path"]).resolve()
        if not path.is_file() or io.digest(path) != entry["sha256"]:
            errors.append(f"frozen artifact changed or missing: {entry['path']}")
    if packet["protocol_sha256"] != receipt["protocol_sha256"]:
        errors.append("packet protocol differs from frozen protocol")
    if errors:
        raise ValueError("; ".join(errors))
    return receipt


def start(args):
    packet = json.loads(Path(args.input).read_text())
    if args.model != "gpt-6.1-sol" or args.reasoning != "low":
        raise ValueError("Frozen revision experiment requires actual gpt-6.1-sol / low")
    freeze = check_freeze(packet, args.freeze)
    io.start(args)
    config = {"recorded_at_utc": utcnow(), "protocol_sha256": packet["protocol_sha256"],
              "freeze_path": str(Path(args.freeze).resolve()), "freeze_sha256": io.digest(args.freeze),
              "freeze_created_at_utc": freeze["frozen_at_utc"], "job_id": packet["job_id"],
              "world_sha256": object_digest(packet["world"]),
              "public_features_sha256": object_digest(packet["public_interaction_features"]),
              "previous_output_sha256": object_digest(packet["previous_output"]),
              "output_kind": packet["output_kind"], "session": 2,
              "fresh_context_required": True, "fork_turns_required": "none",
              "scope": "Configured agent-session and file-hash receipt; not a provider token, billing or isolated inference-time receipt."}
    io.write_new(Path(args.run_dir) / "configuration.json", config)
    print(json.dumps(config, ensure_ascii=False))


def _validate_direct(packet, raw):
    errors = schema_errors(packet["output_contract"], raw)
    if errors:
        return errors
    combined = dict(raw)
    combined["claims"] = raw["claims"] + raw.get("possible_claims", [])
    errors.extend(io.validate({**packet, "output_kind": "direct"}, combined))
    for claim in raw.get("possible_claims", []):
        if claim.get("epistemic") != "possible":
            errors.append("possible_claims may contain only possible items")
    return sorted(set(errors))


def finish(args):
    run = Path(args.run_dir)
    processing_start = time.perf_counter()
    started = json.loads((run / "start.json").read_text())
    configuration = json.loads((run / "configuration.json").read_text())
    packet_path, output_path = Path(started["input_path"]), Path(args.output).resolve()
    packet = json.loads(packet_path.read_text())
    errors, derived = [], []
    if io.digest(packet_path) != started["input_sha256"]:
        errors.append("input changed during execution")
    if io.digest(configuration["freeze_path"]) != configuration["freeze_sha256"]:
        errors.append("freeze receipt changed during execution")
    try:
        check_freeze(packet, configuration["freeze_path"])
    except (ValueError, OSError) as exc:
        errors.append(str(exc))
    try:
        raw = json.loads(output_path.read_text())
    except (ValueError, OSError) as exc:
        raw = None
        errors.append(f"raw output not valid readable JSON: {exc}")
    revised = apply_receipt = None
    if raw is not None and not errors:
        try:
            if packet["output_kind"] == "source_graph_patch":
                revised, apply_receipt = apply_patch(packet["previous_output"], raw, packet)
            else:
                errors.extend(_validate_direct(packet, raw))
        except (ValueError, KeyError, TypeError) as exc:
            errors.append(str(exc))
    validation_seconds = time.perf_counter() - processing_start
    compile_start = time.perf_counter()
    if not errors:
        outputs = {}
        if packet["output_kind"] == "source_graph_patch":
            # Prepare every derivative before writing any of them. No partial
            # compilation is represented as a successful patch application.
            for policy in ("native", "supported_to_probable"):
                outputs[f"compiled__{policy}.json"] = v3.compile_graph(
                    revised, packet, v2.ProjectionConfig(mode="semantic_overlap"),
                    v3.PreservationConfig(True, True, "thread_closure", policy))
            outputs["repaired_graph.json"] = revised
            outputs["apply_receipt.json"] = apply_receipt
        else:
            direct = dict(raw)
            direct["claims"] = [c for c in raw["claims"] if c["epistemic"] != "possible"]
            direct["possible_claims"] = raw.get("possible_claims", []) + [c for c in raw["claims"] if c["epistemic"] == "possible"]
            for policy in ("native", "supported_to_probable"):
                outputs[f"revised__{policy}.json"] = postprocess_prediction(
                    direct, packet, "thread_closure", policy)
        if any((run / name).exists() for name in outputs):
            raise FileExistsError("Derived artifact already exists; preserve original run directory")
        for name, document in outputs.items():
            path = run / name
            io.write_new(path, document)
            derived.append({"path": str(path.resolve()), "sha256": io.digest(path), "bytes": path.stat().st_size})
    deterministic_seconds = time.perf_counter() - compile_start
    record = {"finished_at_utc": utcnow(),
              "wrapper_elapsed_seconds": time.time() - started["wall_start"],
              "validation_wrapper_seconds": validation_seconds,
              "deterministic_postprocessing_seconds": deterministic_seconds,
              "input_sha256": started["input_sha256"], "input_bytes": started["input_bytes"],
              "raw_output_path": str(output_path),
              "raw_sha256": io.digest(output_path) if output_path.is_file() else None,
              "raw_bytes": output_path.stat().st_size if output_path.is_file() else None,
              "protocol_sha256": configuration["protocol_sha256"],
              "status": "schema_validated" if not errors else "invalid_preserved",
              "errors": errors, "derived_artifacts": derived,
              "validation_scope": "Structural and public literal provenance where defined; not semantic accuracy, gold agreement, calibrated probability or independent evaluation.",
              "cost_scope": "Actual input/output bytes and measured wrapper duration. Provider tokens, price, hidden reasoning tokens and isolated inference latency unavailable; equal session count is not equal token cost."}
    io.write_new(run / "finish.json", record)
    print(json.dumps(record, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    a = commands.add_parser("start")
    a.add_argument("--input", required=True)
    a.add_argument("--run-dir", required=True)
    a.add_argument("--worker-id", required=True)
    a.add_argument("--model", required=True)
    a.add_argument("--reasoning", required=True)
    a.add_argument("--freeze", required=True)
    b = commands.add_parser("finish")
    b.add_argument("--run-dir", required=True)
    b.add_argument("--output", required=True)
    args = parser.parse_args()
    start(args) if args.command == "start" else finish(args)


if __name__ == "__main__":
    main()
