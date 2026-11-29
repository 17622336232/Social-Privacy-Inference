"""Triage completed identity-bridge output and prepare a blinded semantic audit."""

from hashlib import sha256
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_identity_bridge as bridge
from scripts.v10_replay import inputs
from scripts.v10_study import LOCAL, RESULTS
from scripts.v9_study import controller_receipt
from src.study_io import digest, load, save


def main():
    frozen = RESULTS / "identity-bridge.json"
    result = load(frozen)
    if result["verified"] != 72 or result["registered"] != 72:
        raise ValueError("This diagnosis requires the sealed identity-bridge batch")
    worlds = load(bridge.CORPUS)["worlds"]
    pairs = ("direct_review", "bridge_review")
    differences = {}
    controls = {}
    for world in worlds:
        g = world["id"]
        direct, candidate = (result["worlds"][g][method] for method in pairs)
        attr_changed = direct["bridge_outcomes"] != candidate["bridge_outcomes"]
        detection_changed = any(direct[k] != candidate[k] for k in ("strict_events", "merge_predictions", "split_events", "missed_events"))
        if attr_changed or detection_changed:
            differences[g] = world
        else:
            controls.setdefault(world["variant"], []).append(world)

    audit_worlds = list(differences.values())
    for group in controls.values():
        audit_worlds.append(min(group, key=lambda w: sha256(f"v10-bridge-control/{w['id']}".encode()).digest()))
    anonymized, key = {}, []
    for world in audit_worlds:
        uid = world["id"]
        for method in pairs:
            _, packet, answer = inputs(LOCAL / "identity-bridge" / uid / method)
            anonymous = digest([packet["target"], packet["pages"], answer])[:16]
            anonymized[anonymous] = {"case": anonymous, "target": packet["target"], "pages": packet["pages"], "answer": answer}
            key.append({"case": anonymous, "world": uid, "method": method, "reason": "differs" if uid in differences else "matched_control"})
    save(LOCAL / "identity_bridge_audit_blind.json", {"cases": [anonymized[k] for k in sorted(anonymized)]})
    save(LOCAL / "identity_bridge_audit_key.json", {"mapping": key})
    totals = {arm: result["by_arm"][arm]["bridge_fields"] for arm in pairs}
    quality = {arm: {k: result["by_arm"][arm][k] for k in ("strict_events", "event_detection")} for arm in pairs}

    def complete_supported(track):
        return sum(track.get(f"{condition}_supported", 0) for condition in bridge.VARIANTS)

    def unsupported(track):
        return sum(v for k, v in track.items() if k.endswith("_unsupported"))

    control, proposed = (totals[name] for name in pairs)
    fewer_with_preserved_coverage = (
        unsupported(proposed) < unsupported(control)
        and complete_supported(proposed) >= complete_supported(control)
        and proposed["other_supported_target_fields"] >= control["other_supported_target_fields"]
        and quality["bridge_review"]["event_detection"]["tp"] >= quality["direct_review"]["event_detection"]["tp"]
    )
    out = RESULTS / "identity_bridge_diagnosis.json"
    save(out, {"variant_and_transfer_fields": totals, "open_and_complete_events": quality,
               "both_reviewers_answered_fields": result["common_answered_fields"], "paired_counts": result["paired"],
               "discordant_worlds": len(differences), "worlds_in_semantic_audit": len(audit_worlds),
               "unique_blind_raw_answers": len(anonymized),
               "literal_scoring_screen": "REQUIRES_SEMANTIC_CONFIRMATION" if fewer_with_preserved_coverage else "NO_GAIN_AT_FIXED_COVERAGE",
               "scope": "Blinded auditing explains strict score discrepancies. It does not reweight or replace any frozen score.",
               "project_complete": False, "formal_unlocked": False})
    if os.getenv("SPI_STUDY_RECEIPT"):
        controller_receipt("BATCH_COMPLETE", [out, frozen], detail={"discordant_worlds": len(differences), "project_complete": False})


if __name__ == "__main__":
    main()
