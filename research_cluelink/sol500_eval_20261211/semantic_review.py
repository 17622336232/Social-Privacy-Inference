#!/usr/bin/env python3
"""Prepare and seal one-pass arm-blind semantic reviews; never invokes a model.

Rubric comes unchanged from the frozen evaluator. This operator helper only
batches unique candidates, records actual dispatch identities, and checks that
returned decisions cover the immutable input exactly. It does not pick winners.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import evaluate

MODEL = "gpt-6-astra"
EFFORT = "max"


def read(p):
    return json.loads(p.read_text())


def write(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("x") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def batches(run):
    return sorted((run / "semantic_review").glob("batch*/registry.json"))


def prepare(run, scores, count):
    if not 1 <= count <= 100:
        raise ValueError("Use 1 to 100 unique candidates per independent review")
    used = {item for p in batches(run) for item in read(p)["ids"]}
    rows = [r for r in read(scores / "semantic_blind_items.json") if r["id"] not in used][:count]
    if not rows:
        return {"remaining_unassigned": 0}
    folder = run / "semantic_review" / ("batch%04d" % (len(batches(run)) + 1))
    folder.mkdir(parents=True, exist_ok=False)
    inp = folder / "model_input.md"
    inp.write_text(evaluate.semantic_prompt(rows))
    registry = {"schema": "sol500-arm-blind-semantic-review-v1", "ids": [r["id"] for r in rows],
                "model": MODEL, "effort": EFFORT, "fresh_context": True, "paid_api_cost": 0,
                "source_blind_items_sha256": digest(scores / "semantic_blind_items.json"),
                "rubric_file_sha256": digest(Path(evaluate.__file__)),
                "input_sha256": digest(inp), "created_at": datetime.now(timezone.utc).isoformat()}
    write(folder / "registry.json", registry)
    write(folder / "items.json", rows)
    return {"batch": folder.name, "items": len(rows), "input": str(inp.resolve()),
            "raw_output": str((folder / "raw.json").resolve()), "model": MODEL, "effort": EFFORT}


def mark(run, batch, agent):
    folder = run / "semantic_review" / batch
    if not agent or agent.rsplit("/", 1)[-1] != "s5_sem_" + batch:
        raise ValueError("Record the exact fresh review spawn identity")
    registry = read(folder / "registry.json")
    if digest(folder / "model_input.md") != registry["input_sha256"]:
        raise ValueError("Immutable semantic input changed")
    write(folder / "dispatch.json", {"agent_id": agent, "model": MODEL, "effort": EFFORT,
          "fresh_context": True, "paid_api_cost": 0, "input_sha256": registry["input_sha256"],
          "dispatched_at": datetime.now(timezone.utc).isoformat(),
          "identity_evidence": "Actual collaboration.spawn_agent identity recorded by operator; no provider cryptographic attestation"})
    return {"batch": batch, "agent_id": agent}


def finish(run, batch):
    folder = run / "semantic_review" / batch
    dispatch = read(folder / "dispatch.json")
    registry = read(folder / "registry.json")
    if digest(folder / "model_input.md") != registry["input_sha256"]:
        raise ValueError("Immutable semantic input changed")
    obj = read(folder / "raw.json")
    rows = obj.get("decisions") if isinstance(obj, dict) else None
    if not isinstance(rows, list):
        raise ValueError("Expected decisions list")
    if len(rows) != len(registry["ids"]) or {r.get("id") for r in rows} != set(registry["ids"]):
        raise ValueError("Decision IDs must cover the blind input exactly once")
    normalizations = []
    for r in rows:
        if r.get("label") not in {"C", "W", "A", "U"} or not isinstance(r.get("reason"), str):
            raise ValueError("Every decision needs a valid label and a reason")
        for key in ("exact", "coarse_compatible", "any_true", "exact_age", "age_category_match"):
            if key in r and r[key] is not None and type(r[key]) is not bool:
                raise ValueError("Invalid boolean field: " + key)
        if "member_precision" in r and r["member_precision"] is None and r["label"] in {"U", "A"}:
            r.pop("member_precision")
            normalizations.append({"id":r["id"], "field":"member_precision", "action":"omit optional unknown null; label and reason unchanged"})
        if "member_precision" in r and not (isinstance(r["member_precision"], (int, float)) and 0 <= r["member_precision"] <= 1):
            raise ValueError("Invalid member precision")
    obj["transport_normalizations"] = normalizations
    write(folder / "decisions.json", obj)
    write(folder / "receipt.json", {**dispatch, "completed_at": datetime.now(timezone.utc).isoformat(),
          "raw_sha256": digest(folder / "raw.json"), "normalized_sha256": digest(folder / "decisions.json"),
          "transport_normalizations":normalizations, "decision_count": len(rows)})
    return {"batch": batch, "sealed_decisions": len(rows), "model": MODEL, "effort": EFFORT}


def aggregate(run, output):
    rows = {}
    sealed = []
    for reg in batches(run):
        folder = reg.parent
        if not (folder / "receipt.json").exists():
            continue
        for row in read(folder / "decisions.json")["decisions"]:
            if row["id"] in rows:
                raise ValueError("A candidate was semantically judged more than once")
            rows[row["id"]] = row
        sealed.append({"batch": folder.name, "receipt_sha256": digest(folder / "receipt.json")})
    write(output, {"decisions": [rows[k] for k in sorted(rows)], "sealed_batches": sealed})
    return {"decisions": len(rows), "sealed_batches": len(sealed), "output": str(output.resolve())}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("prepare", "mark", "finish", "aggregate"))
    p.add_argument("run", type=Path)
    p.add_argument("arguments", nargs="*")
    a = p.parse_args(); run = a.run.resolve()
    if a.action == "prepare": result = prepare(run, Path(a.arguments[0]), int(a.arguments[1]))
    elif a.action == "mark": result = mark(run, *a.arguments)
    elif a.action == "finish": result = finish(run, *a.arguments)
    else: result = aggregate(run, Path(a.arguments[0]))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
