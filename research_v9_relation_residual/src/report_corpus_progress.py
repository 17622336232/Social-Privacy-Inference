"""Count actual authored/sealed content, never equating registry size with data.

The public report contains counts and hashes only. It does not expose seeds,
latent biographies, target selection IDs, private auditor verdicts or real data.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from corpus_materialize import validate_public_archive


def build(root: Path):
    worlds, total = [], {k: 0 for k in (
        "registry_actors", "draft_records", "actors_with_any_draft_record",
        "completed_language_worlds", "actors_in_completed_language_worlds",
        "completed_posts", "completed_comments", "audited_worlds", "audited_actors",
        "audited_posts", "audited_comments", "selected_targets")}
    regimes = {name: {key: 0 for key in total} for name in ("original_generator_pilot", "prospective_relation_mechanism_enrichment", "v92_heterogeneous_histories_speaker_disclosure")}
    seen, allocations = set(), set()
    for original in sorted((root / "private/corpus_v9/structures").glob("w*.json")):
        allocation = original.stem
        if allocation in allocations:
            raise ValueError("An actor allocation must be counted exactly once")
        allocations.add(allocation)
        number = int(allocation[1:])
        revised = number >= 12
        amended = number >= 4
        version = "corpus_v9_2" if revised else "corpus_v9_1" if amended else "corpus_v9"
        regime = "v92_heterogeneous_histories_speaker_disclosure" if revised else "prospective_relation_mechanism_enrichment" if amended else "original_generator_pilot"
        path = root / "private" / version / "structures" / original.name
        if not path.exists():
            if revised:
                worlds.append({"allocation_id":allocation,"world_id":None,"corpus_version":version,
                    "generation_regime":regime,"allocated_actor_slots":50,"registry_actors":0,
                    "structure_status":"pending_v92_reconstruction",
                    "retained_failed_structural_attempt":(root/"private/corpus_v9_2/failed_builds"/original.name).exists(),
                    "language_complete":False,"independent_audits_sealed":False,"targets_selected":0,
                    "legacy_unwritten_structure_preserved_but_not_double_counted":True})
                continue
            raise ValueError("Declared corpus version is missing: " + str(path))
        structure = json.loads(path.read_text())
        wid = structure["world_id"]
        if wid in seen:
            raise ValueError("A world must be counted exactly once across versions")
        seen.add(wid)
        before = total.copy()
        schedule = {r["record_id"]: r for r in structure["posts"] + structure["comments"]}
        draft = root / "private" / version / "authored" / (allocation + ".jsonl")
        rows, invalid = [], 0
        if draft.exists():
            for line in draft.read_text().splitlines():
                try: rows.append(json.loads(line))
                except json.JSONDecodeError: invalid += 1
        ids = {r.get("record_id") for r in rows if isinstance(r.get("text"), str) and r["text"].strip()}
        actors = {schedule[k]["author_id"] for k in ids & set(schedule)}
        record = {"allocation_id": allocation,"world_id": wid, "corpus_version": version, "generation_regime": regime,
                  "allocated_actor_slots":50,"structure_status":"accepted_structure",
                  "registry_actors": len(structure["actors"]),
                  "scheduled_posts": len(structure["posts"]), "scheduled_comments": len(structure["comments"]),
                  "draft_record_rows": len(rows), "draft_unique_nonempty_record_ids": len(ids),
                  "draft_invalid_json_lines": invalid, "actors_with_any_draft_record": len(actors),
                  "language_complete": False, "independent_audits_sealed": False, "targets_selected": 0}
        total["registry_actors"] += record["registry_actors"]
        total["draft_records"] += len(ids & set(schedule))
        total["actors_with_any_draft_record"] += len(actors)
        archive_path = root / "data" / version / allocation / "archive.json"
        if archive_path.exists():
            archive = json.loads(archive_path.read_text()); validate_public_archive(archive)
            if {r["record_id"] for r in archive["records"]} != set(schedule):
                raise ValueError("Materialized world differs from exact schedule")
            record.update(language_complete=True, archive_sha256=archive["archive_sha256"])
            complete_actors = len({r["author_id"] for r in archive["records"]})
            posts = sum(r["record_type"] == "post" for r in archive["records"])
            comments = len(archive["records"]) - posts
            total["completed_language_worlds"] += 1
            total["actors_in_completed_language_worlds"] += complete_actors
            total["completed_posts"] += posts; total["completed_comments"] += comments
            seal_path = archive_path.with_name("language_seal.json")
            if seal_path.exists():
                seal = json.loads(seal_path.read_text())
                if (seal.get("archive_sha256") != archive["archive_sha256"] or
                    seal.get("status") != "authored_language_and_full_coverage_audits_sealed"):
                    raise ValueError("Invalid seal in progress count")
                record["independent_audits_sealed"] = True
                total["audited_worlds"] += 1; total["audited_actors"] += complete_actors
                total["audited_posts"] += posts; total["audited_comments"] += comments
        target_path = root / "private" / version / "target_selection" / (allocation + ".json")
        if target_path.exists():
            selection = json.loads(target_path.read_text())
            if not record["independent_audits_sealed"]:
                raise ValueError("Target selection exists before audit seal")
            record["targets_selected"] = selection["target_count"]
            total["selected_targets"] += selection["target_count"]
        for key in total:
            regimes[regime][key] += total[key] - before[key]
        worlds.append(record)
    return {"schema_version": "v9-actual-language-progress-3",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "classification": "PUBLIC_COUNTS_ONLY",
            "allocated_worlds": len(worlds),"allocated_actor_slots":sum(w["allocated_actor_slots"] for w in worlds),
            "registered_worlds": len(seen), "registered_goal": {"actors": 1500, "posts": 9000, "comments": 22500},
            "actual_counts": total, "counts_by_generation_regime": regimes, "worlds": worlds,
            "complete_1500_actor_language_corpus": total["actors_in_completed_language_worlds"] >= 1500,
            "audited_1500_actor_corpus": total["audited_actors"] >= 1500,
            "counting_warning": "1500 denotes the unchanged actor allocation goal. Active registry counts exclude still-unwritten legacy structures assigned to V9.2 until their corrected new structures exist; old/new versions and failed draws are never extra people. Draft actors and structural slots are not completed or audited language. Model audits do not establish human realism or real-platform validity."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    report = build(args.root)
    output = args.root / "reports/CORPUS_LANGUAGE_PROGRESS.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report["actual_counts"]))


if __name__ == "__main__":
    main()
