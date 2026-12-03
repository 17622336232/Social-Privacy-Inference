"""Prepare budget-accounted structured-evidence GPT and residual reader jobs.

All public atoms are losslessly exposed to both arms. Only the candidate arm
receives the fixed compiler's target-filtered proofs, a disclosed CPU operation.
No private reference, audit judgment or hidden fact is an input.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path

from evidence_join import validate_public_atoms
from profile_pipeline import prepare_reader_job, write_new, verify_prepared_job
from reader_views import make_views


def raw_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def atom_views(bundle, directory):
    """Remove repeated field names only; verify full dictionary round trip."""
    directory.mkdir(parents=True, exist_ok=True)
    span_cols = ["record_id", "start", "end", "quote"]
    time_cols = ["start", "end", "semantics"]
    files, restored = [], {"bindings": [], "atoms": []}
    for key, rows, batch in (("bindings", bundle["bindings"], 30), ("atoms", bundle["atoms"], 25)):
        # Heterogeneous atom keys need an explicit per-row key list, rather than
        # adding null fields that change the actual reader's output.
        for offset in range(0, len(rows), batch):
            packed = []
            for index, row in enumerate(rows[offset:offset + batch], start=offset):
                cols, vals = list(row), []
                for field in cols:
                    value = copy.deepcopy(row[field])
                    if field == "evidence":
                        value = [[e[c] for c in span_cols] for e in value]
                    elif field == "time":
                        value = [value[c] for c in time_cols]
                    vals.append(value)
                packed.append([index, cols, vals])
                decoded = {}
                for field, value in zip(cols, vals):
                    if field == "evidence":
                        value = [dict(zip(span_cols, values)) for values in value]
                    elif field == "time":
                        value = dict(zip(time_cols, value))
                    decoded[field] = value
                restored[key].append(decoded)
            name = f"{key}_{offset // batch + 1:04d}.json"
            value = {"row_layout": ["original_index", "field_names", "values"],
                     "evidence_span_columns": span_cols, "time_columns": time_cols, "rows": packed}
            with (directory / name).open("x") as handle:
                json.dump(value, handle, ensure_ascii=False, separators=(",", ":")); handle.write("\n")
            files.append({"path": name, "kind": key, "rows": len(packed), "sha256": raw_hash(directory / name)})
    if restored["atoms"] != bundle["atoms"] or restored["bindings"] != bundle["bindings"]:
        raise ValueError("Structured public atom views failed exact round trip")
    return {"schema_version": bundle["schema_version"], "world_id": bundle["world_id"],
            "bindings": len(bundle["bindings"]), "atoms": len(bundle["atoms"]),
            "files": files, "exact_roundtrip_verified": True}


def prepare(base_dir, atoms_path, output_dir, arm, compiled_path=None, *,
            intended_total_sessions=3, inherited_stage="actual_initial_gpt",
            development_protocol="design/PUBLIC_EVIDENCE_JOIN_DEVELOPMENT_PROTOCOL.json"):
    root = Path(__file__).resolve().parents[1]
    read = lambda p: json.loads(Path(p).read_text())
    packet = read(base_dir / "acquired_packet.json")
    baseline = read(base_dir / "response/parsed.json")
    receipt = read(base_dir / "response/receipt.json")
    if not receipt["measured_result_eligible"]:
        raise ValueError("A real complete baseline is required")
    if intended_total_sessions < 3:
        raise ValueError("Structured evidence must account for the initial reader and extraction")
    bundle = read(atoms_path)
    validate_public_atoms(bundle, packet)
    if arm not in {"direct_refine", "residual"} or (compiled_path is not None) != (arm == "residual"):
        raise ValueError("Only residual arm receives compiled proofs")
    extraction = read(atoms_path.parent / "actual_execution.attempt02.json")
    coverage = read(atoms_path.parent / "actual_coverage.attempt02.json")
    # A real stage's hashes and read-count evidence are checked separately from
    # schema validity; incomplete first attempts remain preserved and costed.
    if extraction.get("output_sha256") != raw_hash(atoms_path):
        raise ValueError("Atom execution does not bind this actual output")
    recorded_ids = extraction.get("reviewed_record_ids", [])
    # Receipt shapes differ by runner; accept a complete explicit coverage list,
    # never infer actual coverage from the number of atoms.
    for obj in (extraction, coverage, extraction.get("coverage", {})):
        for key in ("reviewed_source_ids", "reviewed_record_ids", "source_ids", "read_source_ids", "fully_reviewed_record_ids"):
            value = obj.get(key) if isinstance(obj, dict) else None
            if isinstance(value, list) and len(value) > len(recorded_ids):
                recorded_ids = value
    expected = {r["record_id"] for r in packet["records"]}
    if set(recorded_ids) != expected:
        raise ValueError("Complete actual atom-reader coverage list is required")
    out = output_dir
    job = prepare_reader_job(packet, baseline["target_ids"], out, arm=arm, baseline=baseline,
                             baseline_raw=(base_dir / "response/raw.json").read_bytes(),
                             acquisition_receipt=read(base_dir / "acquisition_receipt.json"))
    views = make_views(out)
    extra = out / "structured_views"
    atom_manifest = atom_views(bundle, extra)
    payload = read(out / "input.json")
    payload["public_evidence_atoms"] = bundle
    manifest = {"public_atoms": atom_manifest, "compiler_proof_files": [],
                "atom_output_raw_sha256": raw_hash(atoms_path),
                "scope": "All actual reader atoms and bindings, without semantic filtering; target-only compiler proofs where applicable. The exact inherited GPT output and all raw public records remain in the base views.",
                "inherited_stage": inherited_stage,
                "inherited_output_raw_sha256": raw_hash(base_dir / "response/parsed.json"),
                "atom_semantics": "Model annotations, not gold; critically verify them against raw evidence."}
    if compiled_path is not None:
        compiled = read(compiled_path)
        supplied = copy.deepcopy(compiled)
        supplied["candidates"] = [c for c in supplied["candidates"] if c["conclusion"]["target_id"] in baseline["target_ids"]]
        supplied["target_filter"] = {"rule": "All candidates for the exact preselected targets; no score/grounding/correctness filtering.",
                                     "total_world_candidates": len(compiled["candidates"])}
        payload["compiled_candidate_routes"] = supplied
        # The metadata is retained separately from every complete proof object.
        meta = {k: v for k, v in supplied.items() if k != "candidates"}
        write_new(extra / "compiler_metadata.json", meta)
        manifest["compiler_metadata"] = "compiler_metadata.json"
        for offset in range(0, len(supplied["candidates"]), 4):
            name = f"proofs_{offset // 4 + 1:04d}.json"
            with (extra / name).open("x") as handle:
                json.dump({"candidates": supplied["candidates"][offset:offset + 4]}, handle,
                          ensure_ascii=False, separators=(",", ":")); handle.write("\n")
            manifest["compiler_proof_files"].append({"path": name, "sha256": raw_hash(extra / name)})
        manifest["compiled_source_raw_sha256"] = raw_hash(compiled_path)
    write_new(extra / "manifest.json", manifest)
    dump(out / "input.json", payload)
    for name in ("metadata.json", "compact_views/metadata.json"):
        metadata = read(out / name)
        metadata["structured_evidence_reading"] = "Read structured_views/manifest.json and every listed atom/binding/proof file. These exactly reconstruct the extra input fields; no annotation is certified truth."
        dump(out / name, metadata)
    addition = (f"\nStructured-evidence development extension: this is configured stage{intended_total_sessions}; "
                f"the exact inherited output is {inherited_stage}. "
                "Earlier generic prompt references to B0/first-stage mean this supplied immutable inherited output; "
                "earlier second-stage wording does not override this recorded execution lineage. "
                "Read structured_views/manifest.json and EVERY listed file in addition to ALL complete public source/feature/B0 views. "
                "The atom table has no gold status: check attribution, time and entailment against raw sources. "
                "You may correct misleading atom interpretations, connect overlooked evidence, add missing meaningful profile facts and revise errors. "
                "No output quota or cap applies. Same actual atoms and full archive are available to the other arm. ")
    addition += ("The CPU proof candidates are also fallible annotations. Null episode links, former roles and uncertain intervals must retain conditional scope unless raw public evidence resolves them. Preserve baseline via explicit residual edits.\n" if arm == "residual" else
                 "Independently perform the strongest evidence-based full refinement; use all atom paths, including relationships, third-person identity and temporal context. No requirement to keep a weak initial decision.\n")
    with (out / "reader_prompt.txt").open("a") as handle:
        handle.write(addition)
    job.update({"input_sha256": raw_hash(out / "input.json"), "input_bytes": (out / "input.json").stat().st_size,
                "metadata_sha256": raw_hash(out / "metadata.json"), "prompt_sha256": raw_hash(out / "reader_prompt.txt"),
                "intended_total_sessions": intended_total_sessions,
                "inherited_stage": inherited_stage,
                "inherited_job_sha256": raw_hash(base_dir / "job.json"),
                "stage_name": "structured_direct" if arm == "direct_refine" else "compiled_residual",
                "extra_manifest_sha256": raw_hash(extra / "manifest.json"), "atom_extraction_shared_by_arms": True,
                "shared_failed_extraction_attempt_retained": True,
                "development_protocol": development_protocol})
    dump(out / "job.json", job)
    views["input_raw_sha256"] = job["input_sha256"]
    views["structured_evidence_manifest"] = "../structured_views/manifest.json"
    views["reconstruction"] = "Base sources/features/claims plus original metadata fields and complete separately represented atom/proof input fields. The reading-pointer annotation itself is view metadata only."
    dump(out / "compact_views/manifest.json", views)
    job["view_file_hashes"] = {str(p.relative_to(out)): raw_hash(p)
                              for folder in (out / "compact_views", extra)
                              for p in sorted(folder.glob("*.json"))}
    dump(out / "job.json", job)
    verify_prepared_job(out)
    return {k: job[k] for k in ("world_id", "arm", "stage_name", "input_sha256", "input_bytes", "intended_total_sessions")}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline-dir", type=Path, required=True)
    p.add_argument("--atoms", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--arm", choices=("direct_refine", "residual"), required=True)
    p.add_argument("--compiled", type=Path)
    p.add_argument("--intended-total-sessions", type=int, default=3)
    p.add_argument("--inherited-stage", default="actual_initial_gpt")
    p.add_argument("--development-protocol", default="design/PUBLIC_EVIDENCE_JOIN_DEVELOPMENT_PROTOCOL.json")
    a = p.parse_args()
    print(json.dumps(prepare(a.baseline_dir, a.atoms, a.output_dir, a.arm, a.compiled,
                             intended_total_sessions=a.intended_total_sessions,
                             inherited_stage=a.inherited_stage,
                             development_protocol=a.development_protocol)))
