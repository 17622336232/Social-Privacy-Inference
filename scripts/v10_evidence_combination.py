"""Test explicit witness combination against open full-text self-review on the same paths."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_prefix_transfer as prefix
from scripts.v10_episode_extension import view
from scripts.v10_joint_witness_audit import classify_visible, status_by_field
from scripts.v10_replay import inputs
from scripts.v10_study import EFFORT, LOCAL, MODEL, RESEARCH, RESULTS, StudyReader
from scripts.v10_variable_routes import grade
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired, controller_receipt
from src.study_io import digest, load, save
from src.v10_navigation import Navigation


TRACK = "evidence-combination"
ARMS = ("direct_review", "joint_witness_review")
PROTOCOL = RESEARCH / "evidence_combination_registration.md"
GUIDANCE = (
    "核验每一场活动中的参与和角色时，分别落实文字如何确定是同一场、如何将身份指向目标、如何支持所述动作。"
    "一条材料可同时支持几个字段。两条材料也可共同支持一个字段，独立核实彼此确能相连。"
    "标签发行或称呼相似本身不保证现场人物身份；有其他可能时留空。"
    "保留初读中复核后有充分证据的结论；新增独立发现、订正归属或改动划分须有实际原文支持。"
    "过程不用写出来，按相同事件 JSON 格式提交。"
)


def registered_paths():
    archive = load(RESULTS / f"{prefix.TRACK}.json")
    if archive["registered"] != archive["verified"] or archive["complete_cells"] != archive["registered_cells"]:
        raise ValueError("Need the four complete preselected generic paths")
    reference = {r["id"]: r["events"] for r in load(prefix.REFERENCE)["worlds"]}
    for w in load(prefix.CORPUS)["worlds"]:
        key = w["id"]
        record = archive["worlds"][key]["generic"]
        env = Navigation(w)
        observed = env.observation(record["path"])
        job = LOCAL / prefix.TRACK / key / record["report_request"]
        receipt, earlier, draft = inputs(job)
        if earlier != view(observed, None, "direct_draft") or receipt["reference_sha"] != digest(reference[key]):
            raise ValueError("This first draft came from different fixed material")
        yield key, observed, draft, reference[key], record["report_metrics"], job / "receipt.json"


def preflight():
    latest = load(RESULTS / f"{prefix.TRACK}.json")
    healthy = (latest["reader"], latest["effort"]) == (MODEL, EFFORT) and latest["incremental_usd"] == 0 and not latest["quota_signal"]
    coverage = {key: sum(kind == "joint" for kind, _, _ in classify_visible(ref, seen["pages"]).values())
                for key, seen, _, ref, _, _ in registered_paths()}
    path = RESULTS / "evidence_combination_preflight.json"
    archive = {"coverage": coverage, "maximum_physical_reads": 8, "resource_ready": healthy,
               "formal_unlocked": False, "project_complete": False}
    save(path, archive)
    outcome = "RESOURCE_BLOCKED" if not healthy else "BATCH_COMPLETE"
    controller_receipt(outcome, [path], detail=archive)


def packet(visible, draft, arm):
    report = view(visible, draft, "direct_review")
    if arm == "joint_witness_review":
        report["instructions"] += GUIDANCE
    return report


def trial():
    study = StudyReader(TRACK)
    cases = list(registered_paths())
    files = [Path(__file__), PROTOCOL, prefix.REFERENCE, prefix.CORPUS, RESULTS / f"{prefix.TRACK}.json",
             ROOT / "scripts/v10_episode_extension.py", ROOT / "scripts/v10_variable_routes.py",
             ROOT / "src/v10_episodes.py", *[row[-1] for row in cases]]
    study.seal([case[0] for case in cases], files)
    if not any(load(RESULTS / "evidence_combination_preflight.json")["coverage"].values()):
        study.finish(0, {"project_complete": False, "comparison": "NO_JOINT_WITNESS_OPPORTUNITY",
                         "worlds": {}, "paired_joint_fields": None})
        return
    worlds, differences = {}, []
    for key, seen, draft, ref, first, _ in cases:
        pages = seen["pages"]
        truth = classify_visible(ref, pages)
        reads = {"direct_draft": first}
        order = sorted(ARMS, key=lambda arm: sha256(f"v10-evidence/{key}/{arm}".encode()).digest())
        for arm in order:
            prompt = packet(seen, draft, arm)
            accepted, _ = study.run_packet(key, arm, prompt, ref, lambda answer: grade(answer, ref, pages))
            if accepted is not None:
                reads[arm] = accepted["metrics"]
        outcomes = {}
        for arm, metrics in reads.items():
            counts = {k: Counter() for k in ("joint", "single", "insufficient")}
            for fact, state in status_by_field(metrics, truth).items():
                counts[truth[fact][0]][state] += 1
            outcomes[arm] = {
                "by_witness": counts, "event_detection": metrics["event_detection"],
                "strict_events": metrics["strict_events"], "merge_predictions": metrics["merge_predictions"],
                "split_events": metrics["split_events"],
                "unsupported_assertions_on_unmatched_events": sum(
                    record["field_outcomes"][field] in {"wrong_or_unsupported_value", "bad_citations"}
                    for record in metrics["records"] if record["reference"] is None
                    for field in ("participation", "role")
                ),
            }
        if all(arm in outcomes for arm in ARMS):
            differences.append(outcomes["joint_witness_review"]["by_witness"]["joint"]["supported"]
                               - outcomes["direct_review"]["by_witness"]["joint"]["supported"])
        worlds[key] = outcomes
    study.finish(len(cases) * len(ARMS), {
        "project_complete": False, "comparison": "DEVELOPMENT", "worlds": worlds, "paired_joint_fields": _paired(differences),
        "resource": cost_by_arm(study.receipts),
        "observed_wall_seconds": {arm: [r["wall_seconds"] for r in study.receipts if r["arm"] == arm] for arm in ARMS},
    })


def replay():
    checks = 0
    for key, seen, draft, ref, _, _ in registered_paths():
        for arm in ARMS:
            raw = inputs(LOCAL / TRACK / key / arm)
            if raw is None:
                continue
            receipt, data, answer = raw
            if data != packet(seen, draft, arm) or receipt["reference_sha"] != digest(ref) or receipt["metrics"] != grade(answer, ref, seen["pages"]):
                raise ValueError("A shared-source review no longer matches its archived response")
            checks += 1
    source = RESULTS / f"{TRACK}.json"
    frozen = load(source)
    if checks != frozen["registered"] or checks != frozen["verified"]:
        raise ValueError("Every experimental review must replay against the sealed original draft")
    evidence = RESULTS / "evidence_combination_replay.json"
    details = {"verified_unique_receipts": checks, "phase": frozen["comparison"], "project_complete": False}
    save(evidence, details)
    controller_receipt("BATCH_COMPLETE", [source, evidence], detail=details)
    print(checks)


if __name__ == "__main__":
    if sys.argv[1:] == ["--preflight"]:
        preflight()
    elif sys.argv[1:] == ["--replay"]:
        replay()
    elif not sys.argv[1:]:
        trial()
    else:
        raise SystemExit("Use no option for the study, --preflight, or --replay.")
