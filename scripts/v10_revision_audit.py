"""Measure real revision gains and losses and replay a simple protection ablation."""

from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_episode_extension as extension, v10_evidence_combination as evidence
from scripts import v10_identity_bridge as bridge, v10_joint_transfer as joint
from scripts.v10_joint_witness_audit import classify_visible, status_by_field
from scripts.v10_replay import inputs
from scripts.v10_study import LOCAL, RESULTS
from src.study_io import load, save
from src.v10_episodes import score
from src.v10_navigation import Navigation
from src.v10_revision_guard import protect_unexplained_erasures


RISK_COUNTS = (
    "draft_supported_erased_by_review",
    "draft_unsupported_correctly_withdrawn_by_review",
    "guard_recovers_strict_fact",
    "guard_restores_unsupported_assertion",
)


def fixed_pairs(module, track, arms, extract):
    reference = {row["id"]: extract(row) for row in load(module.REFERENCE)["worlds"]}
    for world in load(module.CORPUS)["worlds"]:
        key = world["id"]
        root = LOCAL / track / key
        yield (track, key, world["pages"], reference[key], inputs(root / "direct_draft"),
               {arm: inputs(root / arm) for arm in arms})


def crossed_pairs():
    report = load(RESULTS / "joint-transfer.json")
    for track, module, candidate in joint.TRACKS:
        sources = load(RESULTS / f"{track}.json")["worlds"]
        references = {row["id"]: row["events"] for row in load(module.REFERENCE)["worlds"]}
        for world in load(module.CORPUS)["worlds"]:
            key = world["id"]
            nav = Navigation(world)
            for arm in ("generic", candidate):
                cell = report["worlds"][key]["cells"][arm]
                source = sources[key]["policies"][arm]
                original = inputs(LOCAL / track / key / source["report_request"])
                reviews = {read: inputs(LOCAL / "joint-transfer" / key / out["request"])
                           for read, out in cell["readers"].items()}
                yield ("joint-transfer", f"{key}/{arm}", nav.observation(cell["path"])["pages"],
                       references[key], original, reviews)


def stored_metrics(receipt):
    item = receipt["metrics"]
    return item.get("independent", item)


def measure(original, revision, pages, ref):
    guard, edits = protect_unexplained_erasures(original, revision, pages)
    truth = classify_visible(ref, pages)
    metrics = [score(answer, ref, pages) for answer in (original, revision, guard)]
    before, after, protected = [status_by_field(answer, truth) for answer in metrics]
    transitions = Counter()
    changes = []
    for target, witness in truth.items():
        a, b, c = (entry[target] for entry in (before, after, protected))
        transitions[f"{a}->{b}"] += 1
        if len({a, b, c}) > 1:
            changes.append({"event": target[0], "field": target[1], "witness": witness[0],
                            "draft": a, "review": b, "guarded_replay": c})
    unsupported = ("wrong_or_unsupported_value", "bad_citations")
    risk = Counter(dict.fromkeys(RISK_COUNTS, 0))
    for change in changes:
        a, b, c = [change[name] for name in ("draft", "review", "guarded_replay")]
        outcomes = {"draft_supported_erased_by_review": a == "supported" and b == "missing_value",
                     "draft_unsupported_correctly_withdrawn_by_review": a in unsupported and b == "correct_unknown",
                     "guard_recovers_strict_fact": b != "supported" and c == "supported",
                     "guard_restores_unsupported_assertion": b not in unsupported and c in unsupported}
        risk.update({name: int(occurred) for name, occurred in outcomes.items()})
    return metrics, {"field_transitions": transitions, "affected_fields": changes, "applied_edits": edits, "risk": risk}


def main():
    extension_pairs = fixed_pairs(extension, "episode-extension", extension.REVIEW_ARMS, lambda row: row["events"])
    identity_pairs = fixed_pairs(bridge, "identity-bridge", ("direct_review", "bridge_review"), lambda row: row["events"])
    evidence_pairs = (("evidence-combination", key, state["pages"], ref, inputs(original.parent),
                       {arm: inputs(LOCAL / evidence.TRACK / key / arm) for arm in evidence.ARMS})
                      for key, state, _, ref, _, original in evidence.registered_paths())
    report, counts = defaultdict(dict), defaultdict(lambda: defaultdict(Counter))
    packets = defaultdict(lambda: defaultdict(set))
    for batch in (extension_pairs, identity_pairs, crossed_pairs(), evidence_pairs):
        for track, key, pages, ref, (first_receipt, first_packet, draft), reviews in batch:
            for arm, (receipt, packet, answer) in reviews.items():
                if packet["draft"] != draft or any(packet[k] != first_packet[k] for k in ("target", "pages")):
                    raise ValueError(f"Reader saw different first draft or material in {track}/{key}/{arm}")
                metrics, evidence_row = measure(draft, answer, pages, ref)
                for metric, stored in zip(metrics[:2], (stored_metrics(first_receipt), stored_metrics(receipt))):
                    if any(metric[k] != stored[k] for k in metric):
                        raise ValueError(f"Frozen metric mismatch in {track}/{key}/{arm}")
                report[track].setdefault(key, {})[arm] = evidence_row
                counts[track][arm].update(evidence_row["risk"])
                counts[track][arm].update({"path_cells": 1, "all_applied_edits": len(evidence_row["applied_edits"])})
                packets[track][arm].add(receipt["input_sha"])
    for track, arms in packets.items():
        for arm, unique_packets in arms.items():
            counts[track][arm]["distinct_review_packets"] = len(unique_packets)
    save(RESULTS / "revision_trajectory_audit.json", {
        "by_track_and_reviewer": counts, "case_details": report, "new_reader_calls": 0,
        "scope": ("Retrospective deterministic replay on every archived path in these four development cohorts. "
                  "Path cells can share an original fictional world or source documents. "
                  "Counts use the frozen strict benchmark and do not establish semantic validity for copied citations."),
    })
    for track, arms in counts.items():
        print(track, {arm: dict(row) for arm, row in arms.items()})


if __name__ == "__main__":
    main()
