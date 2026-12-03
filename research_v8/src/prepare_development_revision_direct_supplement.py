"""Add four direct-predecessor controls without modifying the original freeze.

Reuses the frozen second-session direct guidance/schema and unchanged runtime.
Reads only named w01-w04 public packets and raw outputs, never scores or labels.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import os
import shlex
from pathlib import Path

import experiment_io as io
from prepare_development_revision import ROOT, WORLDS, _components, _write_compact_new
from revision_io import check_freeze
from source_graph_revision import object_digest


STAGE = "development_revision_v1_direct_supplement"


def main():
    parent = ROOT / "experiments" / "development_revision_v1"
    out = ROOT / "experiments" / STAGE
    if out.exists():
        raise FileExistsError("Supplement directory exists; preserve its outputs and freeze")
    parent_receipt_path = parent / "freeze_receipt.json"
    parent_receipt_hash = io.digest(parent_receipt_path)
    parent_receipt = json.loads(parent_receipt_path.read_text())
    protocol_path = ROOT / "design" / "DEVELOPMENT_REVISION_V1_DIRECT_SUPPLEMENT_PROTOCOL.json"
    protocol = json.loads(protocol_path.read_text())
    protocol_hash = object_digest(protocol)
    prompt_path = ROOT / "design" / "DEVELOPMENT_REVISION_V1_DIRECT_FIRST_PASS_REPAIR.txt"
    out.mkdir(parents=True)
    io.write_new(out / "protocol.json", protocol)
    frozen_paths = {(parent / a["path"]).resolve() for a in parent_receipt["artifacts"]}
    frozen_paths.update((parent_receipt_path, protocol_path, prompt_path, Path(__file__).resolve(),
                         ROOT / "design" / "DEVELOPMENT_REVISION_V1_DIRECT_SUPPLEMENT.md"))
    jobs = []
    for world_id in WORLDS:
        template_path = parent / f"development_revision_v1_{world_id}_graph_prompt_revision.input.json"
        template = json.loads(template_path.read_text())
        check_freeze(template, parent_receipt_path)
        predecessor = ROOT / "experiments" / "development_r2" / f"development_r2_{world_id}_direct"
        prior_input_path = predecessor.with_suffix(".input.json")
        raw_path = predecessor / "raw.json"
        prior_input, raw = json.loads(prior_input_path.read_text()), json.loads(raw_path.read_text())
        if prior_input["world"] != template["world"] or raw["world_id"] != world_id:
            raise ValueError("Supplement predecessor and original repair world differ")
        errors = io.validate(prior_input, raw)
        if errors:
            raise ValueError(f"Invalid direct predecessor {world_id}: {'; '.join(errors)}")
        packet = copy.deepcopy(template)
        job_id = f"{STAGE}_{world_id}_direct_first_pass_refinement"
        packet.update({"job_id": job_id, "protocol_sha256": protocol_hash,
                       "previous_output": raw, "previous_output_sha256": object_digest(raw),
                       "revision_output_instructions": prompt_path.read_text(),
                       "predecessor": {"stage": "development_r2", "arm": "direct", "world_id": world_id,
                                       "second_session_guidance": "same frozen complete semantic guidance as development_revision_v1 graph_prompt_revision; own direct predecessor"}})
        # All semantic guidance remains as strong as in the named graph_prompt
        # control; only the own first-pass output and truthful provenance differ.
        for key in ("world", "public_interaction_features", "shared_repair_instructions", "output_contract",
                    "task_instructions", "method_instructions"):
            if packet[key] != template[key]:
                raise AssertionError(f"Unintended supplemental difference in {key}")
        input_path, run_dir = out / f"{job_id}.input.json", out / job_id
        _write_compact_new(input_path, packet)
        script = str(ROOT / "src" / "revision_io.py")
        record = {"job_id": job_id, "arm": "direct_first_pass_refinement", "world_id": world_id,
                  "session": 2, "model": "gpt-6.1-sol", "reasoning": "low", "fork_turns": "none",
                  "predecessor_stage": "development_r2", "predecessor_arm": "direct",
                  "predecessor_is_graph_prompt": False,
                  "input": str(input_path), "input_sha256": io.digest(input_path),
                  "input_bytes": input_path.stat().st_size,
                  "input_components": _components(packet, input_path.stat().st_size),
                  "world_sha256": object_digest(packet["world"]),
                  "public_features_sha256": object_digest(packet["public_interaction_features"]),
                  "shared_repair_sha256": object_digest(packet["shared_repair_instructions"]),
                  "source_count": len(packet["world"]["sources"]), "target_count": len(packet["world"]["targets"]),
                  "previous_output_path": str(raw_path), "previous_output_file_sha256": io.digest(raw_path),
                  "previous_output_canonical_sha256": object_digest(raw),
                  "first_session_input_bytes": prior_input_path.stat().st_size,
                  "first_session_raw_bytes": raw_path.stat().st_size,
                  "run_dir": str(run_dir), "output": str(run_dir / "raw.json"), "status": "prepared_not_run"}
        record["start_command"] = shlex.join(["python", script, "start", "--input", str(input_path),
            "--run-dir", str(run_dir), "--worker-id", job_id, "--model", "gpt-6.1-sol", "--reasoning", "low",
            "--freeze", str(out / "freeze_receipt.json")])
        record["finish_command"] = shlex.join(["python", script, "finish", "--run-dir", str(run_dir),
            "--output", str(run_dir / "raw.json")])
        record["worker_task"] = (
            "Measured second-session direct-first-pass refinement: actual gpt-6.1-sol / low, fresh fork_turns=none. "
            f"Read only {input_path}; it contains the COMPLETE public world and features, your own development_r2 direct first pass, all semantic guidance, and output schema. "
            "Read all input without source/page/post/comment limits. Do not inspect sibling files, scores, audits, reference claims, labels, other outputs or internet. "
            f"Write the best complete revised direct JSON only to {run_dir / 'raw.json'}; do not edit inputs/code/first passes or grade your answer. "
            "Return only output path and complete-read confirmation.")
        jobs.append(record)
        io.write_new(out / f"{world_id}.jobs.json", {"world_id": world_id, "jobs": [record],
                     "paired_parent_jobs": [f"development_revision_v1_{world_id}_source_graph_patch",
                                            f"development_revision_v1_{world_id}_graph_prompt_revision"],
                     "same_complete_public_world_features_and_shared_checklist": True,
                     "same_strong_second_session_direct_guidance_and_schema": True})
        frozen_paths.update((input_path, prior_input_path, raw_path))
    io.write_new(out / "jobs.json", {"jobs": jobs, "planned_new_sessions": 4,
                 "predecessor_arm": "direct", "no_predictors_called_by_preparation": True,
                 "no_grades_or_private_labels_read": True})
    frozen_paths.update(out.glob("*.json"))
    receipt = {"protocol_version": protocol["protocol_version"],
               "protocol_sha256": protocol_hash,
               "frozen_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
               "status_at_freeze": "prepared_not_run", "planned_new_predictor_sessions": 4,
               "parent_freeze_path": str(parent_receipt_path), "parent_freeze_sha256": parent_receipt_hash,
               "artifacts": [{"path": os.path.relpath(p, out), "sha256": io.digest(p), "bytes": p.stat().st_size}
                             for p in sorted(frozen_paths)],
               "scope": "Four separately frozen direct-predecessor controls. Original eight-job freeze and runtime unchanged. No second-session result, audit or private label read."}
    io.write_new(out / "freeze_receipt.json", receipt)
    if io.digest(parent_receipt_path) != parent_receipt_hash:
        raise AssertionError("Original freeze changed during supplemental preparation")
    print(json.dumps({"experiment": str(out), "frozen_at_utc": receipt["frozen_at_utc"], "jobs": 4,
                      "predecessor_arm": "direct", "parent_freeze_unchanged": True, "predictors_called": 0,
                      "input_bytes": {j["world_id"]: j["input_bytes"] for j in jobs}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
