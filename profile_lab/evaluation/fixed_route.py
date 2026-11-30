"""Isolate the current joint reader on the exact already-read strong-GPT trajectory."""

from collections import Counter
import random

from profile_lab.app.server import Lab
from profile_lab.evaluation.development import PANELS, VERDICTS
from profile_lab.methods.engine import direct, frozen_snapshot
from profile_lab.methods.joint import joint_read
from profile_lab.methods.residual_review import review_residual
from profile_lab.navigation import OBSERVED, Session, digest
from profile_lab.reader import ReaderBlocked, SubscriptionReader
from profile_lab.research import frozen_json
from src.study_io import load, save


def run(private, root, cli):
    registration = load(root / "paired_registration.json")
    batch = load(root / "observable_navigation.json")
    lab = Lab(registration["public_graph"], private, live=False)
    controls = {}
    prior = {}
    try:
        for item in batch["jobs"]:
            job = lab.get(item["id"])
            if job["status"] != "complete":
                continue
            if job["method_id"] == "gpt_baseline_v2":
                controls[job["target_id"]] = job
            else:
                prior[job["target_id"]] = job
    finally:
        lab.pool.shutdown()
    pairs = [(base, prior[target]) for target, base in controls.items() if target in prior]
    launches = [{"target": base["target_id"], "direct_job": base["id"], "joint_job": joint["id"],
                 "path": base["result"]["opened_pages"]}
                for base, joint in pairs
                if base["result"]["opened_pages"] != joint["result"]["opened_pages"]]
    plan = {"registration_sha": digest(registration),
            "scope": "all completed two-arm groups with divergent paths, shared strong-GPT path",
            "new_requests_per_group_cap": 4,
            "residual_comparison": "same frozen two-page GPT parent, one shared semantic verifier per terminal proposal set",
            "plans": launches}
    frozen_json(root / "fixed_route_registration.json", plan)
    reader = SubscriptionReader(private / "requests", cli, max_calls=4 * len(launches))
    if launches and reader.availability()["state"] != "catalog_verified":
        raise ReaderBlocked("The registered Sol Medium reader is unavailable for fixed-path diagnosis")
    results = []
    for row in launches:
        dest = root / "fixed_route" / (row["target"] + ".json")
        if dest.exists():
            results.append(load(dest))
            continue
        s = Session(lab.graph, row["target"], len(row["path"]), protocol=OBSERVED)
        for page in row["path"][1:]:
            s.read(page)
        if sorted(s.seen_records()) != controls[row["target"]]["result"]["opened_record_ids"]:
            raise ValueError("The direct arm's observation cannot be reproduced")
        first = len(reader.usage)
        try:
            reports, gaps, stats = joint_read(s, reader, "rj")
            prefix = Session(lab.graph, row["target"], len(row["path"]), protocol=OBSERVED)
            prefix.read(row["path"][1])
            parent = direct(prefix, reader)
            parent_id = frozen_snapshot(private / "snapshots", prefix, reader, parent)
            before, seen = prefix.seen_records(), s.seen_records()
            reviews = {}
            for name, candidate in (("direct", controls[row["target"]]["result"]), ("rj", reports[row["target"]])):
                reviewable = {key: candidate[key] for key in ("attributes", "interests", "experiences")}
                after, proposals = review_residual(parent, reviewable, before, parent_id, target=s.target,
                                          seen=seen, reader=reader, opened_pages=s.pages)
                reviews[name] = {"report": after, "changes": proposals}
        except ReaderBlocked as exc:
            failure = {**row, "state": "blocked", "error": str(exc)}
            save(dest.with_suffix(".blocked.json"), failure)
            results.append(failure)
            continue
        direct_report = controls[row["target"]]["result"]
        rj = reports[row["target"]]
        counts = {}
        for name, candidate in (("direct", direct_report), ("rj_same_path", rj)):
            counts[name] = {panel: sum(r["status"] in ("supported", "corrected") for r in candidate[panel])
                            for panel in ("attributes", "interests", "experiences")}
        info = {**row, "state": "complete", "observed_records": list(s.seen_records().values()),
                "report": rj, "gaps": gaps, "joint": stats, "output_counts_not_semantic_scores": counts,
                "common_parent": parent_id, "same_material_residual": reviews,
                "receipts": reader.usage[first:]}
        save(dest, info)
        results.append(info)
    output = {"scope": plan["scope"], "states": dict(Counter(r["state"] for r in results)),
              "actual_calls": sum(not receipt["cached"] for item in results for receipt in item.get("receipts", ())),
              "groups": [{k: v for k, v in row.items() if k not in ("observed_records", "report", "same_material_residual")} for row in results],
              "interpretation": "Only locate read-vs-navigation loss; verify semantics independently. Direct report is reused."}
    path = root / "fixed_route_diagnosis.json"
    save(path, output)
    return {"path": str(path), "states": output["states"], "actual_calls": output["actual_calls"]}


def prepare_review(private, root):
    reg = load(root / "paired_registration.json")
    run = load(root / "fixed_route_diagnosis.json")
    lab = Lab(reg["public_graph"], private, live=False)
    rows = []
    try:
        for item in run["groups"]:
            if item["state"] != "complete":
                continue
            source = load(root / "fixed_route" / f"{item['target']}.json")
            direct_report = lab.get(item["direct_job"])["result"]
            session = Session(lab.graph, item["target"], len(item["path"]), protocol=OBSERVED)
            for action in item["path"][1:]:
                session.read(action)
            for arm, report in (("direct", direct_report), ("rj_same_path", source["report"])):
                assertions = [{"panel": panel, "claim": {k: v for k, v in r.items() if k not in ("status", "id")}}
                              for panel in PANELS for r in report[panel] if r["status"] in ("supported", "corrected")]
                rows.append((arm, {"target": item["target"], "assertions": assertions,
                                   "observed_records": list(session.seen_records().values()),
                                   "visible_profiles": [p["user"] for p in session.pages if "user" in p]}))
    finally:
        lab.pool.shutdown()
    random.Random(20261132).shuffle(rows)
    packet = {f"F{i:02d}": case for i, (_, case) in enumerate(rows, 1)}
    path = root / "fixed_route_blind_packet.json"
    frozen_json(path, {"cases": packet})
    frozen_json(root / "fixed_route_blind_map.json",
                {"sha": digest(packet), "arms": {f"F{i:02d}": arm for i, (arm, _) in enumerate(rows, 1)}})
    return {"path": str(path), "cases": len(rows),
            "assertions": sum(len(case["assertions"]) for case in packet.values())}


def score_review(root, *, stem="fixed_route", scope="Two shared strong-GPT trajectories, native terminal reports."):
    packet = load(root / f"{stem}_blind_packet.json")["cases"]
    mapping = load(root / f"{stem}_blind_map.json")
    scores = load(root / f"{stem}_blind_scores.json")["cases"]
    if scores.keys() != packet.keys() or digest(packet) != mapping["sha"]:
        raise ValueError("Fixed-route review does not match its frozen packet")
    totals = Counter()
    for case, rows in scores.items():
        assertions = packet[case]["assertions"]
        if [r.get("index") for r in rows] != list(range(len(assertions))):
            raise ValueError("Missing or reordered fixed-route assertions")
        for item, row in zip(assertions, rows):
            if row.get("status") not in VERDICTS or not row.get("reason"):
                raise ValueError("Invalid fixed-route verdict")
            totals[":".join((mapping["arms"][case], item["panel"], row["status"]))] += 1
    path = root / f"{stem}_blind_analysis.json"
    result = {"scope": scope, "counts": dict(totals)}
    save(path, result)
    return {"path": str(path), **result}
