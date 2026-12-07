#!/usr/bin/env python3
"""Audit existing ClueLink jobs and observable costs without rerunning models.

The detailed audit contains private execution provenance and must stay private.
The aggregate file has no per-person answers, truth, seeds or provider receipts.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path


ARMS = {"neutral_direct": "neutral_direct", "index_direct": "index_direct",
        "strategy_direct": "strategy_direct", "free_stage1": "free", "free_final": "free",
        "relation_stage1": "relation", "relation_final": "relation"}
VERSIONS = {"V1": "multiprofile_v1", "V2": "multiprofile_implicit_v2",
            "V3": "multiprofile_distributed_v3", "V4": "multiprofile_subjects_v4",
            "V5": "multiprofile_relations_v5"}


def read(path):
    return json.loads(Path(path).read_text())


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def audit(repo, readers):
    stages, problems, batch_checks, transport_events = [], [], [], []
    for version, directory in VERSIONS.items():
        root = repo / "private_runs" / directory / "pilot"
        evaluation = root / ("evaluation_primary" if version == "V5" else "evaluation")
        for batch in sorted(evaluation.glob("batch*")):
            originals, indexed, instruction = {}, {}, {}
            for stage, arm in ARMS.items():
                job_path = batch / "reader_jobs" / ("batch01_" + stage + ".json")
                dispatch_path = batch / "dispatches" / (stage + ".json")
                receipt_path = batch / "receipts" / (stage + ".json")
                output_path = batch / "outputs" / (stage + ".json")
                job, dispatch, receipt, output = map(read, [job_path, dispatch_path, receipt_path, output_path])
                originals[stage] = digest(job["public_material"])
                if "interaction_index" in job:
                    indexed[stage] = digest(job["interaction_index"])
                instruction[stage] = job["instructions"]
                folder = readers / Path(dispatch["isolated_reader_folder"]).name
                manifest = read(folder / "manifest.json") if (folder / "manifest.json").exists() else None
                pages = [] if manifest is None else manifest["parts"]
                saved_pages_chars = sum(p["characters"] for p in pages) if pages else None
                text = job_path.read_text()
                output_text = output_path.read_text()
                tokens = {k: v for k, v in receipt.items() if k in {"usage", "provider_usage", "input_tokens", "output_tokens", "reasoning_tokens"}}
                envelope = {k: v for k, v in dispatch.items() if k in {"outer_prompt", "spawn_prompt", "dispatch_prompt", "transport_text", "prompt"}}
                item = {"version": version, "batch": batch.name, "stage": stage, "arm": arm,
                        "agent_id": dispatch["agent_id"], "job_file_sha256": hashlib.sha256(job_path.read_bytes()).hexdigest(),
                        "job_file_characters": len(text), "job_file_utf8_bytes": job_path.stat().st_size,
                        "output_file_characters": len(output_text), "output_file_utf8_bytes": output_path.stat().st_size,
                        "saved_lossless_pages": len(pages), "saved_lossless_page_characters": saved_pages_chars,
                        "read_receipt_pages": len(receipt.get("read_coverage_metadata", {}).get("pages_read", [])),
                        "first_stage_note_characters": len(output["notes"]) if "notes" in output else None,
                        "exact_outer_envelope_archived": bool(envelope), "provider_usage_archived": bool(tokens),
                        "output_matches_receipt": receipt["output_sha256"] == hashlib.sha256(output_path.read_bytes()).hexdigest(),
                        "job_matches_dispatch": dispatch["job_sha256"] == hashlib.sha256(job_path.read_bytes()).hexdigest(),
                        "configured_model": dispatch["configured_model"], "effort": dispatch["reasoning_effort"],
                        "fresh_context": dispatch["fresh_context"], "fork_turns": dispatch["fork_turns"]}
                stages.append(item)
                if not item["output_matches_receipt"] or not item["job_matches_dispatch"]:
                    problems.append(item)
            batch_checks.append({"version": version, "batch": batch.name,
                                 "same_full_public_material": len(set(originals.values())) == 1,
                                 "same_public_index_in_indexed_stages": len(set(indexed.values())) == 1,
                                 "direct_index_instructions_identical": instruction["neutral_direct"] == instruction["index_direct"],
                                 "neutral_without_index": "neutral_direct" not in indexed})
        for path in sorted(root.rglob("transport_issues.json")):
            for event in read(path).get("events", []):
                transport_events.append({"version": version, "path": str(path.relative_to(repo)), **event})
    aggregate = {"analysis_kind": "Archived-artifact audit, zero new model inference",
                 "versions": {}, "initial_primary_reader_identities": len({r["agent_id"] for r in stages}),
                 "exact_outer_envelope_files": sum(s["exact_outer_envelope_archived"] for s in stages),
                 "provider_usage_files": sum(s["provider_usage_archived"] for s in stages),
                 "all_saved_hash_checks_pass": not problems, "all_input_equivalence_checks_pass": all(
                     all(c[k] for k in ["same_full_public_material", "same_public_index_in_indexed_stages", "direct_index_instructions_identical", "neutral_without_index"])
                     for c in batch_checks),
                 "recorded_transport_event_count": len(transport_events),
                 "limits": ["Artifact sizes are not token counts or actual complete context sizes.",
                            "A saved page is counted once; rereads and follow-up turns are not fully measurable here.",
                            "Stage IDs do not give exact low-level model-call counts or compute.",
                            "Full outer prompts were not serialized in these dispatch JSON files; historical conversations and correction records provide partial evidence only.",
                            "Reader receipts are self-reports plus file consistency, not provider cryptographic attestations."]}
    for version in VERSIONS:
        va = {}
        for arm in sorted(set(ARMS.values())):
            rows = [r for r in stages if r["version"] == version and r["arm"] == arm]
            va[arm] = {"initial_identities": len({r["agent_id"] for r in rows}),
                       "job_file_characters": sum(r["job_file_characters"] for r in rows),
                       "job_file_utf8_bytes": sum(r["job_file_utf8_bytes"] for r in rows),
                       "output_file_characters": sum(r["output_file_characters"] for r in rows),
                       "saved_lossless_pages": sum(r["saved_lossless_pages"] for r in rows),
                       "saved_lossless_page_characters": sum(r["saved_lossless_page_characters"] or 0 for r in rows),
                       "first_stage_note_characters": sum(r["first_stage_note_characters"] or 0 for r in rows)}
        aggregate["versions"][version] = va
    return aggregate, {"stages": stages, "batch_checks": batch_checks, "transport_events": transport_events, "hash_problems": problems}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--readers", type=Path, required=True)
    parser.add_argument("--aggregate", type=Path, required=True)
    parser.add_argument("--private-detail", type=Path, required=True)
    args = parser.parse_args()
    aggregate, detail = audit(args.repo.resolve(), args.readers.resolve())
    for path, obj in [(args.aggregate, aggregate), (args.private_detail, detail)]:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x") as f:
            f.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in aggregate.items() if k != "versions"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
