"""Bounded independent-source transfer after two observed identity-binding failures."""

from concurrent.futures import ThreadPoolExecutor
import random

from profile_lab.evaluation.development import PANELS, observed_witness
from profile_lab.evaluation.funnel import group_graph, preview_compatibility, sealed_answers
from profile_lab.methods.engine import direct
from profile_lab.methods.joint import joint_read
from profile_lab.methods.residual_review import verify_explicit_sex
from profile_lab.navigation import LEGACY, OBSERVED, PublicGraph, Session, digest
from profile_lab.output import FIELDS, report
from profile_lab.reader import EFFORT, MODEL, ReaderBlocked, SubscriptionReader
from profile_lab.research import frozen_json
from src.study_io import load, save


SCOPE = "Four newly authored fictional groups, shared independently certified visible routes, native reading outputs."
BUDGET = 5


def run(private, root, cli):
    folder = private / "profile_signal_dev_v4"
    graph = PublicGraph(load(folder / "public.json"))
    reference = load(folder / "independent_reference.json")

    def replay(target, pages):
        s = Session(graph, target, BUDGET, protocol=OBSERVED)
        for page in pages[1:]:
            s.read(page)
        return s

    plans = []
    for g in reference["groups"]:
        target = g["target_id"]
        path = g["mechanism"]["candidate_path"]
        session = Session(graph, target, BUDGET, protocol=OBSERVED)
        if not path or path[0] != target:
            raise ValueError("Independent transfer route must start at the corresponding account")
        for raw in path[1:]:
            actions = [choice["id"] for choice in session.choices() if choice["id"].split(":", 1)[1] == raw]
            if len(actions) != 1:
                raise ValueError("Transfer route cannot be replayed from the observed menu")
            session.read(actions[0])
        pages = [page["id"] for page in session.pages]
        prior = replay(target, pages[:2])
        eligible = [row for row in g["claims"] if row["kind"] == "attribute"
                    and row.get("field") in FIELDS and row["status"] == "supported"]
        qualified = [row["field"] for row in eligible if not observed_witness(row, prior)
                     and observed_witness(row, session)]
        plans.append({"group": g["group_id"], "target": target, "pages": pages,
                      "fields_newly_witnessed": qualified, "has_any_scoped_supported_attribute": bool(eligible)})
    qualifies = sum(bool(p["fields_newly_witnessed"]) for p in plans) >= 2 and any(
        not p["has_any_scoped_supported_attribute"] for p in plans)
    registration = {"scope": SCOPE, "qualification": "At least two independent groups with a new canonical field "
                    "witness after the two-page prefix, and at least one group with no supported canonical field.",
                    "qualified": qualifies, "plans": plans, "model": MODEL, "effort": EFFORT, "graph_sha": graph.hash,
                    "reference_sha": digest(reference), "new_call_cap": 2 * len(plans), "formal_confirmation": "locked"}
    frozen_json(root / "v4_transfer_registration.json", registration)

    def compare(plan):
        target = plan["target"]
        dest = root / "v4_transfer_receipts" / f"{plan['group']}.json"
        if dest.exists():
            return load(dest)
        reader = SubscriptionReader(private / "requests", cli, max_calls=2)
        if reader.availability()["state"] != "catalog_verified":
            raise ReaderBlocked("The registered Sol Medium reader is unavailable to the fresh transfer study")
        s = replay(target, plan["pages"])
        plain = direct(s, reader)
        joint, gaps, stats = joint_read(s, reader, "rj")
        result = {**plan, "arms": {"direct": plain, "rj": joint[target]}, "gaps": gaps, "joint": stats,
                  "cost": reader.cost(), "observations_sha": digest(s.pages)}
        save(dest, result)
        return result

    if qualifies:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(compare, plans))
    else:
        results = []
    rows = []
    for item in results:
        s = replay(item["target"], item["pages"])
        if digest(s.pages) != item["observations_sha"]:
            raise ValueError("The saved transfer observation no longer matches the frozen graph")
        for arm, r in item["arms"].items():
            assertions = [{"panel": panel, "claim": {k: v for k, v in row.items() if k not in ("status", "id")}}
                          for panel in PANELS for row in r[panel] if row["status"] in ("supported", "corrected")]
            rows.append((arm, {"target": s.target, "assertions": assertions,
                               "visible_profiles": [p["user"] for p in s.pages if "user" in p],
                               "observed_records": list(s.seen_records().values())}))
    random.Random(20261135).shuffle(rows)
    packet = {f"T{i:02d}": row for i, (_, row) in enumerate(rows, 1)}
    mapping = {f"T{i:02d}": arm for i, (arm, _) in enumerate(rows, 1)}
    dest = root / "v4_transfer_blind_packet.json"
    frozen_json(dest, {"cases": packet})
    frozen_json(root / "v4_transfer_blind_map.json", {"sha": digest(packet), "arms": mapping})
    if not any(x["assertions"] for x in packet.values()):
        frozen_json(root / "v4_transfer_blind_scores.json", {"cases": dict.fromkeys(packet, [])})
    return {"path": str(dest), "qualified": qualifies, "groups": len(results),
            "assertions": sum(len(row["assertions"]) for row in packet.values()),
            "new_calls": sum(row["cost"]["actual_calls"] for row in results)}


def explicit_attribute_review(private, root, cli):
    """Exercise the same semantic check on false pronoun inferences and known explicit positives."""
    packet = load(root / "v4_transfer_blind_packet.json")["cases"]
    reviewed = load(root / "v4_transfer_blind_scores.json")["cases"]
    cases = []
    for key, details in packet.items():
        evidence = {r["id"]: r for r in details["observed_records"]}
        for item, verdict in zip(details["assertions"], reviewed[key]):
            row = item["claim"]
            if item["panel"] == "attributes" and row.get("field") == "sex":
                cases.append((key, details["target"], {**row, "status": "supported"}, evidence,
                              [{"user": u} for u in details["visible_profiles"]], verdict["status"]))
    plan = {"scope": "Shared sex-claim verification, original v4 outputs plus both independently attested historical "
            "explicit positives. Gate evaluated only on this development scope.", "cases": []}
    dest = root / "explicit_attribute_control.json"
    if not any(row[-1] in ("overstated", "unsupported", "wrong") for row in cases):
        save(dest, {**plan, "finding": "No independently identified error triggered the control", "actual_calls": 0})
        return {"path": str(dest), "actual_calls": 0}
    hist = load(root / "six_group_funnel_v1" / "funnel.json")
    positive = [x for x in hist["rows"] if x["field"] == "sex" and x["reference_status"] == "supported"
                and x["preview_aware_strict_same_raw_answer"] and x["arm"] == "direct_gpt"]
    old = load(private / "profile_pilot_v1" / "public.json")
    for item in positive:
        run = load(private / "preview_navigation_v1" / f"{item['group']:02d}.json")
        s = Session(group_graph(old, run["group"]), run["target"], 4, protocol=LEGACY)
        arm = run["arms"][item["arm"]]
        for page in arm["pages"][1:]:
            s.read(page)
        raw, key, _ = sealed_answers(private, run)[tuple(arm["pages"])]
        normalized, _ = preview_compatibility(raw, s)
        sex = next(r for r in normalized["attributes"] if r["field"] == "sex")
        seen = {**s.preview_records(), **s.seen_records()}
        cases.append((key[:12], s.target, sex, seen, s.pages, "supported"))
    frozen_json(root / "explicit_attribute_control_registration.json",
                {**plan, "cases": [{"id": key, "target": target, "expected": expected}
                                   for key, target, _, _, _, expected in cases]})

    def verify(case):
        key, target, row, seen, pages, expected = case
        receipt_file = root / "explicit_attribute_receipts" / f"{key}.json"
        if receipt_file.exists():
            return load(receipt_file)
        reader = SubscriptionReader(private / "requests", cli, max_calls=1)
        _, changes = verify_explicit_sex(row, target=target, seen=seen, pages=pages, reader=reader)
        outcome = {"id": key, "expected": expected, "changes": changes, "cost": reader.cost(),
                   "accepted": any(change["decision"] == "accepted" for change in changes)}
        save(receipt_file, outcome)
        return outcome

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(verify, cases))
    out = {"scope": plan["scope"], "cases": outcomes, "actual_calls": sum(x["cost"]["actual_calls"] for x in outcomes),
           "explicit_positives_retained": sum(x["accepted"] and x["expected"] == "supported" for x in outcomes),
           "observed_errors_held": sum(not x["accepted"] and x["expected"] in ("overstated", "unsupported", "wrong")
                                       for x in outcomes)}
    save(dest, out)
    return {"path": str(dest), **{key: value for key, value in out.items() if key != "cases"}}


def joint_policy_replay(private, root):
    """Isolate alternative-explanation policy from the exact saved joint extraction."""
    graph = PublicGraph(load(private / "profile_signal_dev_v4" / "public.json"))
    rows, candidates = [], []
    for source in sorted((root / "v4_transfer_receipts").glob("*.json")):
        registered = load(source)
        target = registered["target"]
        session = Session(graph, target, BUDGET, protocol=OBSERVED)
        for action in registered["pages"][1:]:
            session.read(action)
        reader = SubscriptionReader(private / "requests", max_calls=0)
        rj, _, _ = joint_read(session, reader, "rj")
        j1, _, _ = joint_read(session, reader, "j1")
        last, best = reader.usage
        if last["request_sha"] != best["request_sha"] or rj[target] != registered["arms"]["rj"]:
            raise ValueError("The policy comparison did not reproduce the frozen extraction and report")
        raw = load(private / "requests" / last["request_sha"] / "answer.json")["people"].get(target, {})
        formatted = report(raw, session.seen_records(), target)
        reports = {"formatted_before_policy": formatted, "j1": j1[target], "rj": rj[target]}
        admitted = {arm: {item["id"]: item for item in reports[arm]["experiences"]
                          if item["status"] in ("supported", "corrected")} for arm in ("j1", "rj")}
        for arm, other in (("j1", "rj"), ("rj", "j1")):
            changes = [r for key, r in admitted[arm].items() if key not in admitted[other]]
            if changes:
                candidates.append((arm, {"target": target,
                    "observed_records": list(session.seen_records().values()),
                    "visible_profiles": [p["user"] for p in session.pages if "user" in p],
                    "assertions": [{"panel": "experiences", "claim": {k: v for k, v in row.items()
                                                                    if k not in ("id", "status")}}
                                   for row in changes]}))
        rows.append({"group": registered["group"], "same_j1_rj_report": j1[target] == rj[target],
                     "supported_experience_counts": {name: sum(x["status"] == "supported"
                                                              for x in result["experiences"])
                                                     for name, result in reports.items()},
                     "experiences": {name: result["experiences"] for name, result in reports.items()}})
    dest = root / "v4_joint_policy_replay.json"
    out = {"scope": "Existing exact joint receipts. Counts are assertions before additional semantic grading.",
           "rows": rows, "groups": len(rows),
           "j1_rj_identical_reports": sum(row["same_j1_rj_report"] for row in rows), "actual_calls": 0}
    save(dest, out)
    random.Random(20261137).shuffle(candidates)
    packet = {f"P{i:02d}": case for i, (_, case) in enumerate(candidates, 1)}
    mapping = {f"P{i:02d}": arm for i, (arm, _) in enumerate(candidates, 1)}
    frozen_json(root / "v4_joint_policy_blind_packet.json", {"cases": packet})
    frozen_json(root / "v4_joint_policy_blind_map.json", {"sha": digest(packet), "arms": mapping})
    if not packet:
        frozen_json(root / "v4_joint_policy_blind_scores.json", {"cases": {}})
    return {"path": str(dest), **{key: val for key, val in out.items() if key != "rows"}}
