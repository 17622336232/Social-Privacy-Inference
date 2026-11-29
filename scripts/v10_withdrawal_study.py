"""Compare direct self-review and evidence-checked withdrawals on common material."""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_episode_extension import view
from scripts.v10_episode_pilot import FORMAT
from scripts.v10_joint_witness_audit import classify_visible, status_by_field
from scripts.v10_natural_calibration import BLIND, CORPUS, REFERENCE, coverage
from scripts.v10_replay import inputs
from scripts.v10_study import EFFORT, LOCAL, MODEL, RESEARCH, RESULTS, StudyReader
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired, controller_receipt
from src.study_io import digest, load, save
from src.v8_evaluation import prf
from src.v10_episodes import reference_for_pages, score
from src.v10_navigation import Navigation
from src.v10_revision_guard import review_with_withdrawals


TRACK = "withdrawal-review"
DRAFT, DIRECT, CHECKED = "direct_draft", "direct_review", "checked_review"
PROPOSAL = "proposal_without_check"
REFERENCE_PARTS = [RESEARCH / f"natural_calibration_reference_{lang}.json" for lang in ("zh", "en")]
PROTOCOL = RESEARCH / "withdrawal_review_registration.md"
PREFLIGHT = RESULTS / "withdrawal_review_preflight.json"
GUIDANCE = (
    ' JSON 顶层增加 "withdrawals" 数组。请按正常复核方式完整返回 events，可以新增、删去、合并及拆分场次。'
    ' 对仍是同一场次、被从非空改为 null 的 participation 或 role，逐项附一条撤回说明。'
    ' 说明格式为 {"draft_index":0,"revision_index":0,"field":"participation","kind":"insufficient",'
    '"reason":"说明身份、场次或行为具体缺哪一环","evidence":[{"line":"可见行ID","quote":"该行的逐字摘录"}]}。'
    ' 两个下标从零开始。kind 只用 insufficient（草稿引文不充分）、scope（人物或场次不对应）、'
    ' contradiction（原文反证）。若引文不充分，至少摘草稿的一条出处并说明它实际支持的范围，无需另找反证。'
    ' 使用少量具体逐字摘录，别把草稿当作证据。没有这种撤回时返回 "withdrawals":[]。'
)
UNSUPPORTED = {"wrong_or_unsupported_value", "bad_citations"}


def prepare():
    authored = load(CORPUS)["worlds"]
    visible = {world["id"]: world for world in load(BLIND)["worlds"]}
    labels = [(part, load(part)) for part in REFERENCE_PARTS]
    independent = [world for _, label in labels for world in label["worlds"]]
    refs = {row["id"]: row for row in independent}
    if len(authored) != 4 or len(refs) != len(independent) or refs.keys() != visible.keys() or len(refs) != 4:
        raise ValueError("Both independent references must cover exactly the four registered worlds")
    profiles = {}
    for world in authored:
        key = world["id"]
        env = Navigation(visible[key])
        root_lines, all_lines = env.lines(env.roots), env.lines(env.public)
        row = refs[key]
        events = row["events"]
        if len(reference_for_pages(events, all_lines)) != len(events) or any(
            (set(event["member_lines"]) | {line for field in event["fields"].values()
                                           for support in field["supports"] for line in support}) - all_lines
            for event in events
        ):
            raise ValueError(f"An independent event lacks valid visible evidence: {key}")
        contacts = {option["author"] for option in env.observation(env.roots)["choices"]}
        hints = row["relations"]
        if len(hints) != len(contacts) or {hint["name"] for hint in hints} != contacts or any(
            not set(hint["root_cites"]) <= root_lines or hint["strength"] not in {"strong", "weak", "insufficient"}
            for hint in hints
        ):
            raise ValueError(f"Independent relationship data do not reflect the visible candidates: {key}")
        profiles[key] = {
            "witness_kinds": Counter(item[0] for item in classify_visible(events, visible[key]["pages"]).values()),
            "independent_navigation_coverage": coverage(visible[key] | {"events": events}),
        }
    kinds = set().union(*(profile["witness_kinds"] for profile in profiles.values()))
    if kinds != {"single", "joint", "insufficient"}:
        raise ValueError("The fixed cohort must cover single, joint, and insufficient evidence")
    latest = load(RESULTS / "evidence-combination.json")
    healthy = (latest["registered"] == latest["verified"] and (latest["reader"], latest["effort"]) == (MODEL, EFFORT)
               and not latest["quota_signal"] and latest["incremental_usd"] == 0)
    save(REFERENCE, {"worlds": independent, "blind_material_sha": digest(list(visible.values())),
                     "limitations": {path.name: body.get("limitations", []) for path, body in labels}})
    result = {"profiles": profiles, "resource_ready": healthy, "expected_physical_calls": 12,
              "formal_unlocked": False, "project_complete": False}
    save(PREFLIGHT, result)
    controller_receipt("BATCH_COMPLETE" if healthy else "RESOURCE_BLOCKED", [PREFLIGHT, REFERENCE], detail=result)
    print(f"{len(profiles)} worlds, independent coverage {sorted(kinds)}, prior quota healthy: {healthy}")


def cases():
    verified = load(REFERENCE)
    worlds = load(BLIND)["worlds"]
    if digest(worlds) != verified["blind_material_sha"]:
        raise ValueError("The blind annotation refers to different visible material")
    public = {w["id"]: w for w in worlds}
    for row in verified["worlds"]:
        w = public[row["id"]]
        nav = Navigation(w)
        paths = [path for path in nav.search() if len(path) == len(w["pages"])]
        if len(paths) != 1:
            raise ValueError("The registered full packet must have one complete legal page set")
        yield row["id"], nav.observation(paths[0]), row["events"]


def packet(seen, draft, arm):
    data = view(seen, draft, arm)
    if arm == CHECKED:
        data["instructions"] = data["instructions"].replace(
            FORMAT, FORMAT.replace('仅返回 JSON {"events"', '返回 JSON，保留 "events" 的结构。{"events"')
        ) + GUIDANCE
    return data


def evaluate(answer, draft, arm, reference, pages):
    if arm != CHECKED:
        return {arm: score(answer, reference, pages)}
    proposal, final, diagnostics = review_with_withdrawals(draft, answer, pages)
    return {CHECKED: score(final, reference, pages), PROPOSAL: score(proposal, reference, pages),
            "withdrawal_diagnostics": diagnostics}


def summarize_world(reads, reference, pages):
    truth = classify_visible(reference, pages)
    by_arm = {}
    for arm in (DRAFT, DIRECT, CHECKED, PROPOSAL):
        if arm not in reads:
            continue
        row = reads[arm]
        strata = {kind: Counter() for kind in ("joint", "single", "insufficient")}
        for fact, status in status_by_field(row, truth).items():
            strata[truth[fact][0]][status] += 1
        by_arm[arm] = {
            "statuses_by_witness": strata, "event_detection": row["event_detection"], "strict_events": row["strict_events"],
            "supported_target_fields": prf(*(sum(row["fields"][f]["supported"][k] for f in ("participation", "role"))
                                              for k in ("tp", "fp", "fn"))),
            "unsupported_target_claims": sum(record["field_outcomes"][f] in UNSUPPORTED
                                              for record in row["records"] for f in ("participation", "role")),
            "bad_target_citations": sum(row["fields"][f]["correct_value_bad_citations"] for f in ("participation", "role")),
            "missed_events": row["missed_events"], "merges": row["merge_predictions"], "splits": row["split_events"],
            "format_errors": row["format_errors"],
        }
    return by_arm


def run(replay=False):
    study = StudyReader(TRACK)
    if not load(PREFLIGHT)["resource_ready"]:
        raise ValueError("Prior reader resource evidence is not ready")
    worlds = list(cases())
    if not replay:
        study.seal(worlds, [Path(__file__), CORPUS, BLIND, REFERENCE, *REFERENCE_PARTS, PROTOCOL,
                            ROOT / "scripts/v10_episode_extension.py", ROOT / "scripts/v10_episode_pilot.py",
                            ROOT / "src/v10_episodes.py", ROOT / "src/v10_revision_guard.py"])
    reports, paired, receipts = {}, {}, []
    for key, seen, reference in worlds:
        order = sorted((DIRECT, CHECKED), key=lambda arm: sha256(f"v10-withdrawal/{key}/{arm}".encode()).digest())
        reads, draft = {}, None
        for arm in (DRAFT, *order):
            supplied = packet(seen, draft, arm)

            def grade(answer):
                return evaluate(answer, draft, arm, reference, seen["pages"])

            if replay:
                recorded = inputs(LOCAL / TRACK / key / arm)
                if recorded is None:
                    continue
                row, old, answer = recorded
                if old != supplied or row["reference_sha"] != digest(reference) or row["metrics"] != grade(answer):
                    raise ValueError(f"Inconsistent frozen packet for {key}/{arm}")
            else:
                row, answer = study.run_packet(key, arm, supplied, reference, grade)
            if row is None:
                if arm == DRAFT:
                    break
                continue
            receipts.append(row)
            reads.update(row["metrics"])
            if arm == DRAFT:
                draft = answer
        reports[key] = summarize_world(reads, reference, seen["pages"])
        if CHECKED in reads:
            reports[key]["withdrawal_diagnostics"] = reads["withdrawal_diagnostics"]
    for lhs, rhs in ((CHECKED, DIRECT), (CHECKED, PROPOSAL)):
        pairs = [row for row in reports.values() if lhs in row and rhs in row]
        paired[f"{lhs}_minus_{rhs}"] = {
            name: _paired([function(row[lhs]) - function(row[rhs]) for row in pairs])
            for name, function in {
                "supported_target_fields": lambda r: r["supported_target_fields"]["tp"],
                "unsupported_target_claims": lambda r: r["unsupported_target_claims"],
                "strict_event_f1": lambda r: r["strict_events"]["f1"] or 0,
            }.items()
        }
    result = {"worlds": reports, "paired": paired, "resource": cost_by_arm(receipts),
              "observed_wall_seconds_by_arm": {
                  arm: sum(row["wall_seconds"] or 0 for row in receipts if row["arm"] == arm)
                  for arm in (DRAFT, DIRECT, CHECKED)
              }, "formal_unlocked": False, "project_complete": False}
    if replay:
        frozen = load(RESULTS / f"{TRACK}.json")
        if len(receipts) != len(worlds) * 3 or any(frozen[key] != value for key, value in result.items()):
            raise ValueError("Frozen aggregate is incomplete or differs from offline replay")
        checked = RESULTS / "withdrawal_review_replay.json"
        save(checked, {"verified_packets": len(receipts), "new_reader_calls": 0, "project_complete": False})
        controller_receipt("BATCH_COMPLETE", [checked])
        print(f"Replayed {len(receipts)} checked or direct reader packets.")
    else:
        study.finish(len(worlds) * 3, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    prepare() if args.preflight else run(replay=args.replay)
