"""Four-page paired intervention suggested by the independent project adviser."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from profile_lab.evaluation import group_bootstrap
from profile_lab.methods.engine import PLAN, choose, direct
from profile_lab.navigation import PublicGraph, Session, digest
from profile_lab.reader import LEGACY_MODEL, ReaderBlocked, SubscriptionReader
from profile_lab.research import frozen_json
from src.study_io import save


FIRST = PLAN + """
Additionally return verify_action, either null or an existing post entry whose exact displayed preview
contains a concrete attributable clue worth supporting or disproving with this visit. Return null for
generic approval, vague clues or mentions with uncontrolled identity. This is a recommendation, not
an extra page. Both id fields must come from the displayed choices; the action remains your strongest
ordinary choice, including corroboration where useful.
"""
POLICY = {"selector": "gpt"}
REGISTRATION = {"groups": 6, "selection": "first six pilot social groups; first preselected target",
                "material": "separate procedural pilot families", "budget": 4,
                "success": {"more_strict_facts_per_group": 0.5, "positive_groups": 3,
                            "no_extra_wrong_or_unsupported": True},
                "primary": "independently supported opened facts; strictly supported outputs",
                "stages": ["clue", "acquired", "reported"], "mode": "development"}


def score_arm(arm, facts):
    seen = set(arm["record_ids"])
    predictions = arm["prediction"]
    rows = []
    panels = {"attribute": "attributes", "interest": "interests", "event": "experiences"}
    for fact in facts:
        if fact["status"] != "supported":
            continue
        witnesses = set(fact["witness_ids"])
        matching = []
        kind = fact["kind"]
        for claim in predictions[panels[kind]]:
            cited = {item["source_id"] for item in claim["evidence"]}
            if kind == "event":
                if claim["occurrence_start"] != fact["date"]:
                    continue
                matching_event = ((claim["place"] == fact.get("venue") and
                                   fact["title"] in claim["title"]) or bool(witnesses & cited))
                if not matching_event:
                    continue
                correct = (claim["state"] == "occurred" and claim["participation"] == "attended" and
                           (not fact.get("role") or claim["role"] == fact["role"]))
            else:
                if claim["field"] != fact["field"] or claim["value"] != fact["value"]:
                    continue
                correct = True
            matching.append((correct, witnesses <= cited and claim["status"] in ("supported", "corrected")))
        rows.append({"kind": kind, "scope_id": fact["id"], "reachable": fact.get(
                     "benchmark_primary_eligible_in_principle", False), "clue": bool(matching),
                     "acquired": witnesses <= seen, "strict_reported": any(c and e for c, e in matching)})
    counts = {k: {column: sum(row[column] for row in rows if row["kind"] == k)
                  for column in ("reachable", "clue", "acquired", "strict_reported")}
              for k in panels}
    for kind, panel in panels.items():
        counts[kind]["reference"] = sum(row["kind"] == kind for row in rows)
        counts[kind]["asserted"] = sum(p["status"] in ("supported", "corrected") for p in predictions[panel])
        counts[kind]["assertions_pending_or_not_matching_strict"] = max(
            0, counts[kind]["asserted"] - counts[kind]["strict_reported"])
    return {"counts": counts, "fields": rows}


def score_completed(private, reference):
    refs = {(r["group_id"], r["target_id"]): r["facts"]
            for r in json.loads(reference.read_text())["groups"]}
    scope = private / "preview_navigation_v1"
    saved, paired = [], {}
    for p in sorted(scope.glob("[0-9][0-9].json")):
        item = json.loads(p.read_text())
        facts = refs.get((item["group"], item["target"]))
        if facts is None:
            continue
        counts = {arm: score_arm(data, facts) for arm, data in item["arms"].items()}
        saved.append({"group": item["group"], "triggered": item["triggered"], "arms": counts, "cost": item["cost"]})
        paired[item["group"]] = [sum(v["strict_reported"] for v in counts["one_step_verify"]["counts"].values()) -
                                 sum(v["strict_reported"] for v in counts["direct_gpt"]["counts"].values())]
    return {"evaluated": len(saved), "scope": "scoped_strict_independent_witnesses",
            "pairs": saved, "paired_strict_recovery": group_bootstrap(paired) if paired else None,
            "limits": "Unmatched output needs independent semantic and identity adjudication. Exact matches are a lower bound."}


def run_pair(index, graph, target, private, with_cli):
    out = private / "preview_navigation_v1" / f"{index:02d}.json"
    if out.exists():
        return json.loads(out.read_text())
    reader = SubscriptionReader(private / "requests", with_cli, max_calls=9, model=LEGACY_MODEL)
    initial = Session(graph, target, 4)
    try:
        first = reader.ask("paired_preview_first_v1", FIRST, dict(initial.snapshot(), target=target))
        menu = {action["id"]: action["kind"] for action in initial.choices()}
        baseline = first.get("action")
        if not isinstance(baseline, str) or baseline not in menu:
            baseline = choose(initial, POLICY, reader, "", [], None)
        verify = first.get("verify_action")
        eligible = isinstance(verify, str) and verify in menu and menu[verify] == "post" and verify != baseline
        arms = {}
        for mode, initial_choice in (("direct_gpt", baseline), ("one_step_verify", verify if eligible else baseline)):
            s = Session(graph, target, 4)
            s.read(initial_choice)
            while s.choices():
                s.read(choose(s, POLICY, reader, "", [], None))
            prediction = direct(s, reader)
            arms[mode] = {"pages": [p["id"] for p in s.pages], "record_ids": sorted(s.seen_records()),
                          "prediction": prediction}
        result = {"status": "complete", "triggered": eligible, "first": first, "arms": arms,
                  "dataset_sha": graph.hash, "cost": reader.cost(), "target": target,
                  "group": next(iter(graph.users.values()))["group_id"]}
    except ReaderBlocked as exc:
        result = {"status": "blocked", "cost": reader.cost(), "error": str(exc), "target": target}
        save(out.with_name(f"{index:02d}_blocked.json"), result)
        return result
    save(out, result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--private", type=Path, required=True)
    parser.add_argument("--codex", type=Path)
    parser.add_argument("--score", type=Path, help="Read saved answers and independent references without new calls")
    parser.add_argument("--score-out", type=Path)
    args = parser.parse_args()
    if args.score:
        scored = score_completed(args.private, args.score)
        if args.score_out:
            save(args.score_out, scored)
        print(json.dumps(scored, ensure_ascii=False, indent=2))
        return
    base = args.private / "profile_pilot_v1"
    graph = json.loads((base / "public.json").read_text())
    groups = json.loads((base / "truth.json").read_text())["groups"][:6]
    tasks = []
    for index, group in enumerate(groups, 1):
        users = [u for u in graph["users"] if u["group_id"] == group["id"]]
        given = {u["id"] for u in users}
        posts = [p for p in graph["posts"] if p["author_id"] in given]
        ids = {p["id"] for p in posts}
        public = PublicGraph(dict(graph, users=users, posts=posts,
                                  comments=[c for c in graph["comments"] if c["post_id"] in ids]))
        tasks.append((index, public, group["target_ids"][0], args.private, args.codex))
    frozen_json(args.private / "preview_navigation_v1" / "registration.json", {
        **REGISTRATION, "task_sha": digest([(i, g.hash, t) for i, g, t, _, _ in tasks])})
    def run_task(params):
        r = run_pair(*params)
        print(params[0], r["status"], "triggered", r.get("triggered"), "calls", r["cost"]["actual_calls"], flush=True)
        return r
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(run_task, tasks))
    print(json.dumps({"done": sum(r["status"] == "complete" for r in rows),
                      "triggered": sum(r.get("triggered", False) for r in rows),
                      "actual_calls": sum(r["cost"]["actual_calls"] for r in rows)}))


if __name__ == "__main__":
    main()
