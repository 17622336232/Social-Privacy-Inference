"""Frozen-prefix C/E collection from actual shared reader answers. Train only."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from inspect import getfile
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory

from profile_lab.methods.joint import joint_read
from profile_lab.methods.value import ValueNetwork, features
from profile_lab.navigation import PublicGraph, Session, digest
from profile_lab.output import FIELDS, field_value, evidence_spans
from profile_lab.reader import LEGACY_MODEL, ReaderBlocked, SubscriptionReader
from src.study_io import save

REVIEW = """Independently judge the public observations of a fictional world. You see no hidden truth
or candidate answer. Review current attributes in the eight fields: age (5 year bins), education
completed, sex explicitly stated, occupation, relationship_status, usual city location, place_of_birth,
and pretax annual RMB income. For each visible source, track authorship, modality, and possible
contradiction. Do not infer from names, ambiguous mentions, visits, enrollment, generic greetings,
birthdays without an age, or speculative comments. Produce {people:{person_id:[
{field,value,status,evidence:[{source_id,quote}],counterevidence:[{source_id,quote}]}]}}.
Only enter explicitly established independent findings as status supported; ambiguous values may be
recorded status uncertain. Use the canonical categories. Exact contiguous quotations are required.
Keep each person's evidence separate. This packet may support very few values."""


def frozen_json(path, item):
    if path.exists():
        if json.loads(path.read_text()) != item:
            raise ValueError("A frozen experiment input has changed")
    else:
        save(path, item)


def selection(session, rng):
    choices = session.choices()
    if rng.random() < .5:
        return rng.choice(choices)["id"]
    kind = rng.choice(sorted({action["kind"] for action in choices}))
    return rng.choice([action["id"] for action in choices if action["kind"] == kind])


def walk(graph, target, budget, route):
    session = Session(graph, target, budget)
    for key in route:
        session.read(key)
    return session


def plan_group(graph, target, i):
    rng = random.Random(2611300 + i)
    budget = 24
    start_session = Session(graph, target, budget)
    # Early and later reachable prefixes are fixed before observing any returns from a reader.
    planned = [rng.randint(1, 3), rng.randint(5, 8)]
    prefix = []
    result = []
    for depth in planned:
        while len(start_session.pages) < depth and start_session.choices():
            action = selection(start_session, rng)
            start_session.read(action)
            prefix.append(action)
        if len(start_session.pages) != depth:
            continue
        branches = []
        pool = start_session.choices()
        for action in sorted(rng.sample(pool, min(3, len(pool))), key=lambda row: row["id"]):
            saved = [action["id"]]
            end = walk(graph, target, budget, prefix + saved)
            for _ in range(2):
                if not end.choices():
                    break
                extra = selection(end, rng)
                end.read(extra)
                saved.append(extra)
            branches.append(saved)
        result.append({"prefix": prefix[:], "branches": branches, "depth": depth, "view_budget": budget,
                       "available_actions": len(pool), "retention_probability": 1.})
    return result


def audited_review(raw, union, truth):
    people = raw.get("people", {})
    if not isinstance(people, dict):
        return {}
    certified = {}
    for p, rows in people.items():
        if p not in truth or not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict) or row.get("status") != "supported" or row.get("field") not in FIELDS:
                continue
            field = row["field"]
            value = field_value(field, row.get("value"))
            witness = evidence_spans(row.get("evidence"), union)
            anti = evidence_spans(row.get("counterevidence"), union)
            if value and value == field_value(field, truth[p]["attributes"][field]) and witness and not anti:
                certified[(p, field)] = {"value": value, "witness": [c["source_id"] for c in witness]}
    return certified


def ce(rows, labels, person, seen):
    outcomes = []
    for item in rows:
        field = item["field"]
        label = labels.get((person, field))
        if item["status"] not in ("supported", "corrected"):
            outcomes.append((0, 0, True))
        elif label is None:
            outcomes.append((0, 0, False))
        else:
            enough = set(label["witness"]) <= set(seen)
            cited = set(label["witness"]) <= {c["source_id"] for c in item["evidence"]}
            if item["value"] != label["value"]:
                outcomes.append((0, 1, True))
            elif enough and cited:
                outcomes.append((1, 0, True))
            else:
                # Any plausible alternative witness is kept open until independently checked.
                outcomes.append((0, 0, False))
    return outcomes


def supervise_one(index, graph, group, plan, truth, store, reader_cli, cap):
    result = store / f"group_{index:02d}.json"
    if result.exists():
        return json.loads(result.read_text())
    partial = store / f"group_{index:02d}_status.json"
    reader = SubscriptionReader(store.parent / "requests", reader_cli, max_calls=cap, model=LEGACY_MODEL)
    union = {}
    target = group["target_ids"][0]
    for pref in plan:
        for branch in pref["branches"]:
            s = walk(graph, target, pref["view_budget"], pref["prefix"] + branch)
            union.update(s.seen_records())
    ready = []
    labels = {}
    try:
        review = reader.ask("independent_public_support_v1", REVIEW,
                            {"fictional": True, "public_observations": list(union.values()),
                             "people": list(graph.users.values())})
        labels = audited_review(review, union, truth)
        for pref in plan:
            budget = pref["view_budget"]
            initial = walk(graph, target, budget, pref["prefix"])
            start, gaps, _ = joint_read(initial, reader)
            persons = initial.seen_people()
            for branch in pref["branches"]:
                end = walk(graph, target, budget, pref["prefix"] + branch)
                finish, _, _ = joint_read(end, reader)
                action = next(a for a in initial.choices() if a["id"] == branch[0])
                relevant = [p in group["target_ids"] for p in persons]
                delta, validity = [], []
                for p in persons:
                    before = ce(start[p]["attributes"], labels, p, initial.seen_records())
                    after = ce(finish[p]["attributes"], labels, p, end.seen_records())
                    change = [(y[0] - x[0], y[1] - x[1], x[2] and y[2]) for x, y in zip(before, after)]
                    delta.append([cell[0] for cell in change] + [cell[1] for cell in change])
                    validity.append([cell[2] for cell in change] * 2)
                ready.append({"features": features(initial, action, gaps).tolist(), "changes": delta,
                              "mask": validity, "target_mask": relevant, "path_cost": len(branch),
                              "group": group["id"], "people": persons, "prefix": pref["prefix"],
                              "branch": branch, "retention_probability": pref["retention_probability"]})
                save(partial, {"status": "collecting", "count": len(ready),
                               "reviewed_cells": len(labels), "cost": reader.cost()})
    except ReaderBlocked as exc:
        progress = {"status": "resource_blocked", "error": str(exc), "rows": ready,
                    "count": len(ready), "reviewed_cells": len(labels), "cost": reader.cost()}
        save(partial, progress)
        return progress
    value = {"status": "complete", "rows": ready, "count": len(ready),
             "reviewed_cells": len(labels), "cost": reader.cost(), "plan_sha": digest(plan)}
    save(result, value)
    save(partial, {k: v for k, v in value.items() if k != "rows"})
    return value


def execute(benchmark, private, stage, count, cli, max_calls):
    if not 1 <= count <= 8:
        raise ValueError("The frozen pilot preselects the first 1 to 8 training groups")
    benchmark, private = Path(benchmark), Path(private)
    truth = json.loads((benchmark / "truth.json").read_text())
    preselected = [group for group in truth["groups"] if group["split"] == "train"][:8]
    if len(preselected) != 8:
        raise ValueError("The planned first eight train groups are missing")
    packetdir = benchmark.parent / "review_packets"
    public_manifest = json.loads((packetdir / "benchmark_first8_public_review_manifest.json").read_text())
    tasks = []
    store = private / "value_pilot_v2"
    for i, group in enumerate(preselected, 1):
        body = (packetdir / f"benchmark_train{i:02d}_blind.json").read_bytes()
        if sha256(body).hexdigest() != public_manifest["packets"][i - 1]["sha256"]:
            raise ValueError("A public training packet failed SHA-256 verification")
        graph = PublicGraph(json.loads(body))
        if set(u["group_id"] for u in graph.users.values()) != {group["id"]}:
            raise ValueError("Training packet does not match its preregistered group")
        plan = plan_group(graph, group["target_ids"][0], i)
        frozen_json(store / f"plan_{i:02d}.json", {"group": group["id"], "dataset": graph.hash,
                                                 "target": group["target_ids"][0], "plan": plan})
        tasks.append((i, graph, group, plan))
    if stage == "branch_plan":
        return {"groups": len(tasks), "branches": sum(len(p["branches"]) for *_, plan in tasks for p in plan)}
    if stage == "supervise":
        selected_lookup = {item["target_id"]: item for item in truth["users"]
                           if item["group_id"] in {r[2]["id"] for r in tasks[:count]}}
        limit = max(0, max_calls // count)
        def run_task(args):
            index, graph, group, plan = args
            local_truth = {p: selected_lookup[p] for p in graph.users}
            return supervise_one(index, graph, group, plan, local_truth, store, cli, limit)
        with ThreadPoolExecutor(max_workers=2) as workers:
            values = list(workers.map(run_task, tasks[:count]))
        return {"groups": Counter(v["status"] for v in values), "branches": sum(v["count"] for v in values),
                "reviewed_cells": sum(v["reviewed_cells"] for v in values)}
    rows = []
    for i in range(1, count + 1):
        result = store / f"group_{i:02d}.json"
        if not result.is_file():
            raise ValueError("Complete the actual supervision stage before training")
        rows.extend(json.loads(result.read_text())["rows"])
    if not any(value != 0 and valid for row in rows
               for deltas, mask in zip(row["changes"], row["mask"]) for value, valid in zip(deltas, mask)):
        raise ValueError("The reviewed reader differences have no nonzero C/E contrast")
    supervision_sha = digest(rows)
    network_sha = sha256(Path(getfile(ValueNetwork)).read_bytes()).hexdigest()
    versions = store / f"engineering_{count}_groups"
    weights = versions / digest([supervision_sha, network_sha, 128, 60, 42])
    versions.mkdir(parents=True, exist_ok=True)
    if not weights.exists():
        base = {"group_count": count, "branches": len(rows), "valid_cells": sum(
            sum(sum(row_mask) for row_mask in row["mask"]) for row in rows),
            "registration": "native_rj_profile_v1", "supervision_sha": supervision_sha,
            "network_sha": network_sha, "models": {}, "activated_in_registry": False}
        with TemporaryDirectory(dir=versions) as staging:
            attempt = Path(staging) / "verified"
            attempt.mkdir()
            for mode in ("b", "q"):
                net = ValueNetwork(mode, 128, len(rows[0]["features"][0]))
                training = net.train(rows)
                file = attempt / f"{mode}.npz"
                net.save(file)
                base["models"][mode] = {**training, "weights": file.name,
                                        "sha256": sha256(file.read_bytes()).hexdigest()}
            save(attempt / "training.json", base)
            try:
                attempt.rename(weights)
            except OSError:
                if not weights.is_dir():
                    raise
    manifest = json.loads((weights / "training.json").read_text())
    for mode in ("b", "q"):
        if manifest["models"][mode]["sha256"] != sha256((weights / f"{mode}.npz").read_bytes()).hexdigest():
            raise ValueError("Staged weights failed SHA-256 verification")
    return manifest
