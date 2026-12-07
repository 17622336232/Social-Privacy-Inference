#!/usr/bin/env python3
"""Fix two-circle evaluation batches using public IDs, without model calls.

Every unique question has one primary batch. If the circle count is odd, the
last batch uses the first circle as companion input and retains its repeated
questions separately. Repeats can never be selected for a better score.
"""
import argparse
import hashlib
import json
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assign(public_dir, expected_targets):
    public_dir = Path(public_dir).resolve()
    circles, ids, targets, questions = [], set(), set(), set()
    for path in sorted(public_dir.rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert set(data) == {"circle_id", "actors", "records", "questions"}
        assert len(data["actors"]) == 32 and len(data["questions"]) == 4
        cid = data["circle_id"]
        assert cid not in ids
        ids.add(cid)
        for question in data["questions"]:
            assert question["id"] not in questions
            assert question["target_id"] not in targets
            questions.add(question["id"])
            targets.add(question["target_id"])
        circles.append({"circle_id": cid, "source": path.relative_to(public_dir).as_posix(),
                        "sha256": sha(path), "questions": data["questions"]})
    assert len(circles) >= 2, "At least two complete circles are required"
    assert len(targets) == expected_targets
    circles.sort(key=lambda c: c["circle_id"])
    paired = [circles[i:i+2] for i in range(0, len(circles), 2)]
    if len(paired[-1]) == 1:
        paired[-1].append(circles[0])
    primary, batches = {}, []
    for index, pair in enumerate(paired, 1):
        batch_id = f"batch{index:03d}"
        local = []
        for circle in pair:
            for q in circle["questions"]:
                primary.setdefault(q["id"], batch_id)
                local.append({"question_id": q["id"], "target_id": q["target_id"],
                              "circle_id": circle["circle_id"], "primary_batch": primary[q["id"]],
                              "is_primary": primary[q["id"]] == batch_id})
        assert len(local) == 8 and len({q["question_id"] for q in local}) == 8
        batches.append({"batch_id": batch_id,
                        "circles": [{k: v for k, v in c.items() if k != "questions"} for c in pair],
                        "questions": local})
    occurrences = sum(len(b["questions"]) for b in batches)
    main_count = sum(q["is_primary"] for b in batches for q in b["questions"])
    assert main_count == len(targets)
    return {"schema_version": "public-two-circle-assignment-v1",
            "rule": "Sort circle IDs; pair consecutively; odd final circle uses the first circle as companion.",
            "selection_uses_model_outputs": False,
            "registration_timing": "The caller must freeze this manifest before actual predictions; this tool cannot authenticate that timing.",
            "built_unique_targets": len(targets), "evaluation_assigned_unique_targets": len(targets),
            "circle_count": len(circles), "batch_count": len(batches),
            "question_occurrences": occurrences, "replayed_question_occurrences": occurrences-main_count,
            "expected_five_arm_primary_predictions": 5*main_count,
            "expected_five_arm_replayed_predictions": 5*(occurrences-main_count),
            "expected_reader_stages_if_fully_run": 7*len(batches),
            "actual_reader_stages_created_by_this_tool": 0,
            "actual_prediction_rows_created_by_this_tool": 0,
            "batches": batches}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public-dir", type=Path, required=True)
    p.add_argument("--expected-targets", type=int, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    public_dir = args.public_dir.resolve()
    output = args.output.resolve()
    assert public_dir not in output.parents, "Keep the manifest outside the corpus directory"
    report = assign(public_dir, args.expected_targets)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as f:
        f.write(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "batches"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
