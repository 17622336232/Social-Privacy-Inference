"""Freeze eight paired public-only second-session jobs; never call predictors.

Reads only development_graph_v1 w01-w04 packets, raw predictions and public
session receipts plus named source/design files. No audit, truth or score input.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import os
import shlex
from pathlib import Path

import experiment_io as io
from source_graph_revision import canonical_bytes, object_digest, patch_schema


ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "design"
WORLDS = ("w01", "w02", "w03", "w04")
STAGE = "development_revision_v1"


def _write_compact_new(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(canonical_bytes(obj) + b"\n")


def direct_schema(graph_contract):
    definitions = copy.deepcopy(graph_contract["$defs"])
    for name in ("relation", "type_hypothesis"):
        definitions[name]["additionalProperties"] = False
    # Context ids remain permitted to retain compatibility, although a direct
    # answer cannot manufacture graph-only context records as public evidence.
    string = {"type": "string", "minLength": 1}
    nullable_string = {"type": ["string", "null"]}
    claim = {"type": "object", "properties": {
        "id": string, "target_id": string,
        "family": {"enum": ["basic_attribute", "personal_characteristic", "experience"]},
        "attribute": string, "value": {}, "assertion": string,
        "start_at": nullable_string, "end_at": nullable_string,
        "temporal_kind": {"enum": ["at_time", "interval", "past_unspecified", "unknown"]},
        "modality": {"enum": ["completed", "current", "ongoing", "planned", "conditional", "cancelled", "unknown"]},
        "epistemic": {"enum": ["supported", "probable", "possible"]},
        "source_ids": {"type": "array", "minItems": 1, "uniqueItems": True, "items": string},
        "reason": {"type": "string"}},
        "required": ["id", "target_id", "family", "attribute", "value", "assertion", "start_at", "end_at",
                     "temporal_kind", "modality", "epistemic", "source_ids", "reason"],
        "additionalProperties": False}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object",
            "properties": {"world_id": string,
                           "relations": {"type": "array", "items": {"$ref": "#/$defs/relation"}},
                           "claims": {"type": "array", "items": claim},
                           "possible_claims": {"type": "array", "items": claim}},
            "required": ["world_id", "relations", "claims"], "additionalProperties": False,
            "$defs": {k: definitions[k] for k in ("relation", "type_hypothesis")}}


def _components(packet, actual_bytes):
    sizes = {key: len(canonical_bytes(value)) for key, value in packet.items()}
    overhead = actual_bytes - sum(sizes.values())
    return {"top_level_value_bytes": sizes, "json_keys_punctuation_and_newline_bytes": overhead,
            "total_bytes": actual_bytes,
            "identity": "Sum of exact compact UTF-8 serialized top-level value bytes plus keys/punctuation/newline equals actual input bytes; not token counts."}


def prepare(out):
    out = out.resolve()
    if (out / "freeze_receipt.json").exists():
        raise FileExistsError("Protocol already frozen; do not regenerate or overwrite this experiment")
    out.mkdir(parents=True, exist_ok=True)
    protocol_path = DESIGN / "DEVELOPMENT_REVISION_V1_PROTOCOL.json"
    protocol = json.loads(protocol_path.read_text())
    protocol_hash = object_digest(protocol)
    shared_path = DESIGN / "DEVELOPMENT_REVISION_V1_SHARED_REPAIR.txt"
    graph_prompt_path = DESIGN / "DEVELOPMENT_REVISION_V1_GRAPH_REPAIR.txt"
    direct_prompt_path = DESIGN / "DEVELOPMENT_REVISION_V1_DIRECT_REPAIR.txt"
    shared = shared_path.read_text()
    graph_contract_path = DESIGN / "SOURCE_GRAPH_V2.schema.json"
    graph_contract = json.loads(graph_contract_path.read_text())
    contract_patch, contract_direct = patch_schema(graph_contract), direct_schema(graph_contract)
    io.write_new(out / "source_graph_edit.schema.json", contract_patch)
    io.write_new(out / "direct_revision.schema.json", contract_direct)
    io.write_new(out / "protocol.json", protocol)
    records, frozen_paths = [], {protocol_path, shared_path, graph_prompt_path, direct_prompt_path, graph_contract_path}
    upstream = ROOT / "experiments" / "development_graph_v1"
    world_keys = {"world_id", "synthetic", "reference_date", "scope", "targets", "actors", "sources", "evidence_limits", "task_scope"}
    for world_id in WORLDS:
        previous = {}
        for arm in ("source_graph", "graph_prompt"):
            stem = f"development_graph_v1_{world_id}_{arm}"
            input_path, run_dir = upstream / f"{stem}.input.json", upstream / stem
            raw_path = run_dir / "raw.json"
            packet, raw = json.loads(input_path.read_text()), json.loads(raw_path.read_text())
            if packet["world"]["world_id"] != world_id or packet["world"].get("synthetic") is not True:
                raise ValueError("Only named synthetic development worlds are accepted")
            if set(packet["world"]) - world_keys:
                raise ValueError("Unexpected public-world fields; inspect for leakage before preparation")
            errors = io.validate(packet, raw)
            if errors:
                raise ValueError(f"Invalid original {stem}: {'; '.join(errors)}")
            previous[arm] = (packet, raw, input_path, raw_path)
            frozen_paths.update((input_path, raw_path))
        sg, gp = previous["source_graph"][0], previous["graph_prompt"][0]
        if sg["world"] != gp["world"] or sg["public_interaction_features"] != gp["public_interaction_features"]:
            raise ValueError("Paired public world/features differ")
        pair = []
        for arm, prior_arm, specific_path, output_kind, contract in (
            ("source_graph_patch", "source_graph", graph_prompt_path, "source_graph_patch", contract_patch),
            ("graph_prompt_revision", "graph_prompt", direct_prompt_path, "direct", contract_direct)):
            old, raw, first_input_path, raw_path = previous[prior_arm]
            job_id = f"{STAGE}_{world_id}_{arm}"
            packet = {"job_id": job_id, "output_kind": output_kind,
                      "actual_model_required": "gpt-6.1-sol", "reasoning_required": "low",
                      "session": 2, "protocol_sha256": protocol_hash,
                      "session_instructions": "Fresh fork_turns=none revision session. Read only this complete input and write the requested JSON. The current shared_repair_instructions and revision_output_instructions override inherited one-pass/output wording. No truncation, other-run inspection, feedback or external evidence.",
                      "task_instructions": old["task_instructions"],
                      "method_instructions": old["method_instructions"],
                      "shared_repair_instructions": shared,
                      "revision_output_instructions": specific_path.read_text(),
                      "world": copy.deepcopy(old["world"]),
                      "public_interaction_features": copy.deepcopy(old["public_interaction_features"]),
                      "previous_output": copy.deepcopy(raw),
                      "previous_output_sha256": object_digest(raw), "output_contract": contract}
            if arm == "source_graph_patch":
                packet["base_graph_contract"] = graph_contract
            input_path = out / f"{job_id}.input.json"
            run_dir = out / job_id
            _write_compact_new(input_path, packet)
            record = {"job_id": job_id, "arm": arm, "world_id": world_id, "session": 2,
                      "model": "gpt-6.1-sol", "reasoning": "low", "fork_turns": "none",
                      "input": str(input_path), "input_sha256": io.digest(input_path),
                      "input_bytes": input_path.stat().st_size,
                      "input_components": _components(packet, input_path.stat().st_size),
                      "world_sha256": object_digest(packet["world"]),
                      "public_features_sha256": object_digest(packet["public_interaction_features"]),
                      "shared_repair_sha256": object_digest(shared),
                      "source_count": len(packet["world"]["sources"]), "target_count": len(packet["world"]["targets"]),
                      "previous_output_path": str(raw_path.resolve()),
                      "previous_output_file_sha256": io.digest(raw_path),
                      "previous_output_canonical_sha256": object_digest(raw),
                      "first_session_input_bytes": first_input_path.stat().st_size,
                      "first_session_raw_bytes": raw_path.stat().st_size,
                      "run_dir": str(run_dir), "output": str(run_dir / "raw.json"),
                      "status": "prepared_not_run"}
            script = str(ROOT / "src" / "revision_io.py")
            record["start_command"] = shlex.join(["python", script, "start", "--input", str(input_path),
                                                   "--run-dir", str(run_dir), "--worker-id", job_id,
                                                   "--model", "gpt-6.1-sol", "--reasoning", "low",
                                                   "--freeze", str(out / "freeze_receipt.json")])
            record["finish_command"] = shlex.join(["python", script, "finish", "--run-dir", str(run_dir),
                                                    "--output", str(run_dir / "raw.json")])
            record["worker_task"] = (
                f"Measured second-session predictor: actual gpt-6.1-sol / low, fresh fork_turns=none. "
                f"Read only {input_path}; it embeds the COMPLETE world, public features, your own first pass, and all instructions/schema. "
                "Read all input without page/post/comment or source limits. Do not inspect sibling files, audits, references, labels, scores, other arms or internet. "
                f"Output only the required JSON at {run_dir / 'raw.json'}; do not run grading or alter any input/code/first pass. "
                "Do not compose final target claims when output_kind is source_graph_patch. Return only output path and read-coverage confirmation.")
            records.append(record)
            pair.append(record)
            frozen_paths.add(input_path)
        io.write_new(out / f"{world_id}.jobs.json", {"world_id": world_id, "jobs": pair,
                     "same_complete_public_world": True, "same_public_features": True,
                     "same_shared_repair_instructions": True, "equal_sessions_not_equal_tokens": True})
    order = protocol["session_2"]["session_order"]
    records.sort(key=lambda x: order.index(f"{x['world_id']}:{x['arm']}"))
    io.write_new(out / "jobs.json", {"jobs": records, "planned_new_sessions": 8,
                 "no_predictors_called_by_preparation": True, "no_grades_or_private_labels_read": True})
    # Freeze every preparation input and executable used downstream. Existing
    # outputs are referenced by hash; they are never rewritten or copied into scores.
    for name in ("source_graph_revision.py", "revision_io.py", "prepare_development_revision.py",
                 "experiment_io.py", "source_graph_compiler.py", "source_graph_compiler_v2.py",
                 "source_graph_compiler_v3.py", "evidence_output_policies.py"):
        frozen_paths.add(ROOT / "src" / name)
    frozen_paths.add(ROOT / "tests" / "test_source_graph_revision.py")
    frozen_paths.add(DESIGN / "DEVELOPMENT_REVISION_V1.md")
    frozen_paths.update(out.glob("*.json"))
    artifacts = [{"path": os.path.relpath(path.resolve(), out), "sha256": io.digest(path),
                  "bytes": path.stat().st_size} for path in sorted(frozen_paths)]
    receipt = {"protocol_version": protocol["protocol_version"],
               "frozen_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
               "protocol_sha256": protocol_hash, "planned_new_predictor_sessions": 8,
               "status_at_freeze": "prepared_not_run", "artifacts": artifacts,
               "scope": "Freezes public inputs, instructions, output contracts, code and intended comparison before second-session outputs. No evaluation result or hidden answer is an input."}
    io.write_new(out / "freeze_receipt.json", receipt)
    print(json.dumps({"experiment": str(out), "frozen_at_utc": receipt["frozen_at_utc"],
                      "jobs": len(records), "input_bytes": {r["job_id"]: r["input_bytes"] for r in records},
                      "all_worlds_public_only": True, "predictors_called": 0}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=ROOT / "experiments" / STAGE)
    args = parser.parse_args()
    prepare(args.output_dir)


if __name__ == "__main__":
    main()
