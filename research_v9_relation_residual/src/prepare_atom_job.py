"""Prepare an actual public-atom reader with complete, lossless source views.

The script performs no semantic extraction. Atom judgments require a separately
executed configured reader and independent subsequent evaluation.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path

from profile_pipeline import validate_acquired_packet, write_new


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare(packet_path, target_ids, output_dir, root):
    packet = json.loads(packet_path.read_text())
    validate_acquired_packet(packet)
    if not set(target_ids) <= set(packet["acquired_accounts"]):
        raise ValueError("All target seed accounts must be acquired")
    out = output_dir
    out.mkdir(parents=True, exist_ok=True)
    schema = root / "schemas/evidence_atoms.schema.json"
    prompt = root / "prompts/evidence_atoms.txt"
    payload = {"schema_version": "public-atom-reader-input-v1", "world_id": packet["world_id"],
               "target_ids": list(target_ids), "acquired_packet": packet,
               "scope": "Complete acquired public fictional archive; no latent answers or previous reader judgments."}
    write_new(out / "input.json", payload)
    write_new(out / "acquired_packet.json", packet)
    metadata = copy.deepcopy(payload)
    metadata["acquired_packet"]["records"] = []
    metadata["complete_record_count"] = len(packet["records"])
    write_new(out / "metadata.json", metadata)
    sources = []
    columns = list(packet["records"][0])
    for offset in range(0, len(packet["records"]), 40):
        name = f"source_{offset // 40 + 1:04d}.json"
        rows = packet["records"][offset:offset + 40]
        value = {"columns": columns, "rows": [[row[k] for k in columns] for row in rows]}
        decoded = [dict(zip(columns, values)) for values in value["rows"]]
        if decoded != rows:
            raise ValueError("Source representation is not lossless")
        with (out / name).open("x") as handle:
            json.dump(value, handle, ensure_ascii=False, separators=(",", ":")); handle.write("\n")
        sources.append({"path": name, "sha256": sha(out / name), "records": len(rows)})
    job = {"schema_version": "public-atom-reader-job-v1", "world_id": packet["world_id"],
           "target_ids": list(target_ids), "status": "prepared_not_executed",
           "configured_model": "gpt-6.1-sol", "reasoning_effort": "low", "fork_turns": "none",
           "input_path": str((out / "input.json").resolve()), "input_sha256": sha(out / "input.json"),
           "input_bytes": (out / "input.json").stat().st_size,
           "metadata_path": str((out / "metadata.json").resolve()), "metadata_sha256": sha(out / "metadata.json"),
           "prompt_path": str(prompt), "prompt_sha256": sha(prompt),
           "schema_path": str(schema), "schema_sha256": sha(schema),
           "source_views": sources, "source_count": len(packet["records"]),
           "expected_read_source_ids": [r["record_id"] for r in packet["records"]],
           "all_source_records_included": True, "truncation": False,
           "baseline_or_gold_supplied": False, "provider_model_attested": False,
           "budget": "One actual atom-extraction reader stage, counted for both candidate and structured-GPT control."}
    write_new(out / "job.json", job)
    return {key: job[key] for key in ("world_id", "source_count", "input_sha256", "input_bytes")}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--packet", type=Path, required=True)
    p.add_argument("--targets", nargs="+", required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    a = p.parse_args()
    print(json.dumps(prepare(a.packet, a.targets, a.output_dir, a.root)))
