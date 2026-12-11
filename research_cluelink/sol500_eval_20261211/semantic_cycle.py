#!/usr/bin/env python3
"""Metadata-only scheduling for the existing arm-blind semantic scorer.

This helper never calls a model or changes a scientific rubric. A cycle takes
one fixed snapshot of sealed predictions, prepares at most 100 unique items per
review, and reports dispatch metadata without printing references or arm scores.
Actual spawn identities and completed returns are handled by semantic_review.py.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import evaluate
import metrics
import runner
import semantic_review as review


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    temp.replace(path)


def cycles(run):
    return sorted((run / "operator/semantic_cycles").glob("cycle*/manifest.json"))


def latest_combined(run):
    files = [p for p in (run / "semantic_review").glob("combined*.json")
             if re.fullmatch(r"combined\d+\.json", p.name)]
    return max(files, key=lambda p: int(re.search(r"\d+", p.name).group())) if files else None


def score(run, truth, semantic, out):
    # analyze reads only sealed outputs. The cycle then keeps these rows fixed.
    summary, items, blind = evaluate.analyze(run, truth, semantic)
    out.mkdir(parents=True, exist_ok=False)
    for name, obj in (("summary.json", summary), ("scores_private.json", items),
                      ("semantic_blind_items.json", blind)):
        (out / name).write_bytes(runner.encode(obj))
    (out / "semantic_review_input.md").write_text(evaluate.semantic_prompt(blind))


def describe(run, manifest):
    ready, active, sealed = [], [], []
    for batch in manifest.get("batches", []):
        folder = run / "semantic_review" / batch
        reg = review.read(folder / "registry.json")
        meta = {"batch": batch, "items": len(reg["ids"]),
                "input": str(folder / "model_input.md"),
                "raw_output": str(folder / "raw.json"),
                "model": review.MODEL, "effort": review.EFFORT,
                "task_name": "s5_sem_" + batch}
        if (folder / "receipt.json").exists():
            sealed.append(batch)
        elif (folder / "dispatch.json").exists():
            active.append({**meta, "agent_id": review.read(folder / "dispatch.json")["agent_id"]})
        else:
            ready.append(meta)
    return {"cycle": manifest["cycle"], "milestone": manifest["milestone"],
            "state": manifest["state"], "ready": ready, "active": active,
            "sealed_batches": sealed, "scoring_snapshot": manifest["scoring_snapshot"],
            "combined": manifest.get("combined"), "final_output": manifest.get("final_output")}


def begin(run, truth, milestone):
    if milestone not in (100, 200, 300, 400, 500):
        raise ValueError("Use the fixed 100, 200, 300, 400, or 500 milestone")
    complete = sum(all((run / "sealed" / ("p%04d" % i) / arm / stage / "receipt.json").is_file()
                       for arm, stage in (("DirectHome", "answer"), ("DirectFull", "answer"),
                                          ("ClueFull", "prepare"), ("ClueFull", "final")))
                   for i in range(1, 501))
    if complete < milestone:
        raise ValueError("This fixed target milestone has not completed")
    if milestone == 500 and len(list((run / "sealed").glob("*/*/*/receipt.json"))) != 2200:
        raise ValueError("The final cycle requires all 2200 stages, including the fixed control subset")
    found = [p for p in cycles(run) if review.read(p)["milestone"] == milestone]
    if found:
        path = found[0]; manifest = review.read(path)
    else:
        if any(review.read(p)["state"] != "closed" for p in cycles(run)):
            raise ValueError("Finish the current cycle before starting another")
        cycle = "cycle%04d" % (len(cycles(run)) + 1)
        path = run / "operator/semantic_cycles" / cycle / "manifest.json"
        combined = latest_combined(run)
        manifest = {"cycle": cycle, "milestone": milestone, "state": "preparing",
                    "created_at": now(), "truth_path": str(truth),
                    "semantic_input": str(combined) if combined else None,
                    "scoring_snapshot": str(run / ("scoring_" + cycle)),
                    "batches_before": [p.parent.name for p in review.batches(run)],
                    "model": review.MODEL, "effort": review.EFFORT,
                    "fresh_context": True, "model_calls_by_helper": 0}
        save(path, manifest)
    if manifest["state"] in ("reviewing", "closed"):
        return describe(run, manifest)
    out = Path(manifest["scoring_snapshot"])
    if not out.exists():
        semantic = Path(manifest["semantic_input"]) if manifest["semantic_input"] else None
        score(run, Path(manifest["truth_path"]), semantic, out)
    required = ("summary.json", "scores_private.json", "semantic_blind_items.json", "semantic_review_input.md")
    if not all((out / name).is_file() for name in required):
        raise ValueError("Interrupted scoring snapshot needs inspection; do not overwrite it")
    while review.prepare(run, out, 100).get("remaining_unassigned") != 0:
        pass
    manifest["batches"] = [p.parent.name for p in review.batches(run)
                           if p.parent.name not in manifest["batches_before"]]
    manifest["state"] = "reviewing"
    manifest["snapshot_sha256"] = review.digest(out / "scores_private.json")
    save(path, manifest)
    return describe(run, manifest)


def close(run, cycle):
    path = run / "operator/semantic_cycles" / cycle / "manifest.json"
    manifest = review.read(path)
    if manifest["state"] == "closed":
        return describe(run, manifest)
    if manifest["state"] != "reviewing":
        raise ValueError("Preparation must finish before closing a cycle")
    pending = [p.parent.name for p in review.batches(run) if not (p.parent / "receipt.json").exists()]
    if pending:
        raise ValueError("Unsealed semantic batches remain: " + ", ".join(pending))
    if "combined" not in manifest:
        last = latest_combined(run)
        index = int(re.search(r"\d+", last.name).group()) + 1 if last else 1
        manifest["combined"] = str(run / "semantic_review" / ("combined%04d.json" % index))
        save(path, manifest)
    combined = Path(manifest["combined"])
    if not combined.exists():
        review.aggregate(run, combined)
    manifest["state"] = "closed"; manifest["closed_at"] = now()
    manifest["combined_sha256"] = review.digest(combined)
    save(path, manifest)
    return describe(run, manifest)


def final(run, truth):
    if len(list((run / "sealed").glob("*/*/*/receipt.json"))) != 2200:
        raise ValueError("Final scoring requires all 2200 sealed profile stages")
    if not cycles(run) or any(review.read(p)["state"] != "closed" for p in cycles(run)):
        raise ValueError("Close all semantic cycles first")
    if not any(review.read(p)["milestone"] == 500 for p in cycles(run)):
        raise ValueError("Complete the final 500-person semantic cycle first")
    out = run / "scoring_final_500"
    if not out.exists():
        score(run, truth, latest_combined(run), out)
    required = ("summary.json", "scores_private.json", "semantic_blind_items.json", "semantic_review_input.md")
    if not all((out / name).is_file() for name in required):
        raise ValueError("Interrupted final scoring needs inspection; do not overwrite")
    judged = {key for p in review.batches(run) for key in review.read(p)["ids"]}
    unreviewed = [r["id"] for r in review.read(out / "semantic_blind_items.json") if r["id"] not in judged]
    if unreviewed:
        raise ValueError("Final snapshot still has never-reviewed candidates; inspect the 500 cycle cutoff")
    output = out / "metrics.json"
    if not output.exists():
        result = metrics.analyze(review.read(out / "scores_private.json"), review.read(Path(runner.__file__).parent / "protocol.json"))
        result["source_hashes"].update({"scores": review.digest(out / "scores_private.json"),
            "protocol": review.digest(Path(runner.__file__).parent / "protocol.json"),
            "metric_registration": review.digest(Path(runner.__file__).parent / "METRIC_REGISTRATION.json"),
            "metrics_code": review.digest(Path(metrics.__file__))})
        review.write(output, result)
    return {"state": "final_scored", "profile_stages": 2200, "main_targets": 500,
            "output": str(out), "residual_U_retained": True, "model_calls_by_helper": 0}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("begin", "status", "close", "final"))
    p.add_argument("run", type=Path)
    p.add_argument("arguments", nargs="*")
    a = p.parse_args(); run = a.run.resolve()
    try:
        if a.action == "begin": result = begin(run, Path(a.arguments[0]).resolve(), int(a.arguments[1]))
        elif a.action == "close": result = close(run, a.arguments[0])
        elif a.action == "final": result = final(run, Path(a.arguments[0]).resolve())
        else: result = [describe(run, review.read(path)) for path in cycles(run)]
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        p.exit(2, "semantic_cycle: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
