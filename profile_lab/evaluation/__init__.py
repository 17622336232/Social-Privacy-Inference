"""Offline result integrity, method comparisons and evidence exports."""

import csv
import json
from pathlib import Path
import random

from profile_lab.navigation import LEGACY, Session, digest


def replay(lab, identity):
    job = lab.get(identity)
    if not job or job["status"] != "complete":
        raise ValueError("Select a completed run")
    result = job["result"]
    route = result["opened_pages"]
    session = Session(lab.graph, job["target_id"], job["budget"],
                      protocol=result.get("observation_protocol", LEGACY))
    if session.pages[0]["id"] != route[0]:
        raise ValueError("Wrong starting page")
    for recorded, entry in zip(route[1:], result["trace"]):
        if (entry["action"] != recorded or entry["opened_before"] != [row["id"] for row in session.pages]
                or entry["step"] != len(session.pages) + 1):
            raise ValueError("Saved path cannot be reproduced")
        session.read(recorded)
    seen = session.seen_records()
    if len(route) != len(session.pages) or sorted(seen) != result["opened_record_ids"]:
        raise ValueError("Mismatch in visited pages or evidence")
    checked = 0
    outputs = [result]
    if result.get("native_report"):
        outputs.append(result["native_report"])
    for output in outputs:
        for panel in ("attributes", "interests", "experiences"):
            for item in output[panel]:
                for cite in item["evidence"]:
                    source = seen.get(cite["source_id"])
                    if not source or source["text"][cite["start"]:cite["end"]] != cite["quote"]:
                        raise ValueError("Citation does not match the actual read page")
                    if (source.get("post_id", cite["source_id"]) != cite["post_id"] or
                            source["author_id"] != cite["author_id"]):
                        raise ValueError("Citation does not match source attribution")
                    checked += 1
    receipts = result["cost"]["receipts"]
    for entry in receipts:
        folder = lab.private / "requests" / entry["request_sha"]
        saved = json.loads((folder / "receipt.json").read_text())
        answer = json.loads((folder / "answer.json").read_text())
        if digest(answer) != entry["response_sha"] or saved["request_sha"] != entry["request_sha"]:
            raise ValueError("A sealed model answer failed integrity verification")
    if result.get("baseline_snapshot_id"):
        value = result["baseline_snapshot_id"]
        snapshot = json.loads((lab.private / "snapshots" / (value + ".json")).read_text())
        if digest(snapshot) != value or snapshot["base_pages"] != route[:len(snapshot["base_pages"])]:
            raise ValueError("Frozen baseline or its trajectory changed")
    return {"run_id": identity, "manifest_sha": digest(result), "pages": len(route), "evidence_spans": checked,
            "verified_receipts": len(receipts), "new_reader_calls": 0, "dataset": result["dataset"]}


def public_replay(lab, identity):
    path = Path(__file__).resolve().parents[2] / "datasets/profile_demo_v1/replay.json"
    payload = json.loads(path.read_text())
    saved = next((row for row in payload["jobs"] if row["id"] == identity), None)
    if not saved:
        raise ValueError("Unknown public replay")
    result = saved["result"]
    if digest(result) != saved["projection_sha"] or result["dataset_sha"] != lab.graph.hash:
        raise ValueError("Public replay data do not match its sealed projection")
    session = Session(lab.graph, saved["target_id"], saved["budget"])
    for page in result["opened_pages"][1:]:
        session.read(page)
    visible = session.seen_records()
    checked = 0
    for kind in ("attributes", "interests", "experiences"):
        for claim in result[kind]:
            for cite in claim["evidence"]:
                if visible[cite["source_id"]]["text"][cite["start"]:cite["end"]] != cite["quote"]:
                    raise ValueError("Public replay excerpt failed verification")
                checked += 1
    return {"run_id": identity, "pages": len(session.pages), "evidence_spans": checked,
            "new_reader_calls": 0, "scope": "public_projection", "job": saved}


def counts(rows, public_count):
    correct = sum(x["outcome"] == "supported_correct" for x in rows)
    mismatched = sum(x["outcome"] == "wrong" for x in rows)
    unsupported = sum(x["outcome"] == "unsupported" for x in rows)
    unresolved = sum(x["outcome"] == "disputed" for x in rows)
    asserted = correct + mismatched + unsupported
    precision = correct / asserted if asserted else None
    recall = correct / public_count if public_count else None
    return {"correct": correct, "wrong": mismatched, "unsupported": unsupported,
            "disputed": unresolved, "unknown": sum(x["outcome"] == "unknown" for x in rows),
            "publicly_supported": public_count, "precision": precision, "recall": recall,
            "f1": (2 * precision * recall / (precision + recall) if precision + recall else 0.)
                  if precision is not None and recall is not None else None,
            "utility": correct - 2 * (mismatched + unsupported),
            "utility_bounds": [correct - 2 * (mismatched + unsupported + unresolved),
                               correct - 2 * (mismatched + unsupported) + unresolved]}


def group_bootstrap(differences, draws=10000, seed=20261130):
    groups = sorted(differences)
    if not groups:
        raise ValueError("No independently paired groups")
    group_means = [sum(differences[k]) / len(differences[k]) for k in groups]
    average = sum(group_means) / len(groups)
    if len(groups) < 2:
        return {"groups": len(groups), "mean": average, "95_percent": None}
    rng = random.Random(seed)
    generated = sorted(sum(rng.choices(group_means, k=len(groups))) / len(groups) for _ in range(draws))
    return {"groups": len(groups), "mean": average,
            "95_percent": [generated[int(draws * .025)], generated[int(draws * .975)]]}


def export(lab, identity, fmt, out):
    verification = replay(lab, identity)
    job = lab.get(identity)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    result = job["result"]
    if fmt == "json":
        (out / "result.json").write_text(json.dumps(job, ensure_ascii=False, indent=2) + "\n")
    else:
        for panel in ("attributes", "interests", "experiences"):
            rows = result[panel]
            fields = sorted({key for row in rows for key in row}) or ["id"]
            with (out / (panel + ".csv")).open("w", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=fields)
                writer.writeheader()
                for row in rows:
                    writer.writerow({key: json.dumps(val, ensure_ascii=False)
                                     if isinstance(val, (list, dict)) else val for key, val in row.items()})
    if fmt == "paper":
        count = {k: sum(row["status"] in ("supported", "corrected") for row in result[k])
                 for k in ("attributes", "interests", "experiences")}
        (out / "readout.tex").write_text(
            "\\begin{tabular}{lrrr}\n\\" + "toprule\n"
            "Run & Profile claims & Interest claims & Experience claims \\\\ \n"
            "\\midrule\n" + identity[:8] + " & " + " & ".join(str(v) for v in count.values()) +
            " \\\\ \n\\bottomrule\n\\end{tabular}\n")
        (out / "SCOPE.md").write_text(
            "# 单次答卷导出\n\n表中是方法自报且通过逐字引文检查的条数。正式优劣比较需要独立核验标签。\n")
    (out / "verification.json").write_text(json.dumps(verification, ensure_ascii=False, indent=2) + "\n")
    return {"out": str(out.resolve()), "format": fmt, "verification": verification}
