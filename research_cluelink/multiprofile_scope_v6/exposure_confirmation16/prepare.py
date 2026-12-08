"""Prepare a fixed per-person exposure panel; no truth/model/receipt access."""
import argparse
import copy
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
from research_cluelink.multiprofile_scope_v6 import runtime
from research_cluelink.cluelink_study_20261208 import evidence_pipeline as method


def public_view(public, target, view):
    result = copy.deepcopy(public)
    result["questions"] = [q for q in result["questions"] if q["target_id"] == target]
    if len(result["questions"]) != 12:
        raise ValueError("Fixed twelve original questions required")
    if view == "full":
        return result
    if view != "self":
        raise ValueError(view)
    by_id = {r["id"]: r for r in result["records"]}
    owned = {r["id"] for r in result["records"] if r["author_id"] == target}
    included = set(owned)
    for rid in owned:
        parent = by_id[rid]["reply_to"]
        seen = set()
        while parent is not None:
            if parent in seen or parent not in by_id:
                raise ValueError("Invalid reply chain")
            seen.add(parent)
            included.add(parent)
            parent = by_id[parent]["reply_to"]
    records = []
    for record in result["records"]:
        if record["id"] not in included:
            continue
        if record["id"] not in owned:
            record["text"] = ""
        records.append(record)
    result["records"] = records
    assert all(r["author_id"] == target or r["text"] == "" for r in records)
    assert [r for r in records if r["author_id"] == target] == [
        r for r in public["records"] if r["author_id"] == target]
    return result


def prepare(public_paths, destination, protocol_path):
    destination = Path(destination).resolve()
    if destination.exists():
        raise ValueError("Never overwrite a prepared panel")
    runtime.verify_method()
    protocol = runtime.read(protocol_path)
    batches = [runtime.read(p) for p in public_paths]
    if len(batches) != 2 or any(len(b["actors"]) != 8 for b in batches):
        raise ValueError("Exactly two fixed eight-person worlds required")
    plans, entries, qids = {}, [], set()
    for bi, public in enumerate(batches, 1):
        for ai in [0, 1, 2, 3]:
            target = public["actors"][ai]["id"]
            for view in ["self", "full"]:
                scoped = public_view(public, target, view)
                full = runtime.wrap_public(scoped)
                stage_id = f"exposure_confirm_b{bi}_a{ai}_{view}"
                directory = destination / stage_id
                job = method.build_job("neutral_direct", full, protocol["fields"],
                                       protocol["as_of"], None, stage_id)
                plans[directory] = runtime.reader_plan(job, directory)
                entries.append({"stage_id": stage_id, "batch": bi,
                                "actor_position": ai, "target_id": target,
                                "view": view, "reader_directory": str(directory),
                                "questions": len(scoped["questions"]),
                                "records_including_stubs": len(scoped["records"]),
                                "nonempty_text_records": sum(bool(r["text"]) for r in scoped["records"]),
                                "public_file_sha256": runtime.file_hash(public_paths[bi - 1]),
                                "original_question_ids": [q["id"] for q in scoped["questions"]]})
                qids.update(q["id"] for q in scoped["questions"])
    assert len(entries) == 16 and len(qids) == 96
    destination.mkdir(parents=True, exist_ok=False)
    for directory, plan in plans.items():
        runtime.materialize(plan, directory)
    runtime.write_new(destination / "PREPARATION.json", {
        "status": "prepared_not_dispatched", "stages": entries,
        "initial_readers_prepared": 16, "actual_readers": 0,
        "unique_people_reused_from_confirmation": 8, "unique_questions_reused": 96,
        "planned_final_answers": 192,
        "source_sha256": {str(p): runtime.file_hash(p) for p in
                          [Path(__file__), Path(method.__file__), Path(runtime.__file__), Path(protocol_path)]},
        "model": method.MODEL,
    })
    return {"prepared": str(destination), "stages": 16, "actual_readers": 0}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--public", nargs=2, required=True)
    p.add_argument("--destination", required=True)
    p.add_argument("--protocol", required=True)
    a = p.parse_args()
    print(json.dumps(prepare(a.public, a.destination, a.protocol), ensure_ascii=False))
