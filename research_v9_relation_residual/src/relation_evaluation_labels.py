"""Evaluation-only latent labels for fictional relation episodes.

Do not import this module into an online reader or acquisition policy. A former
classmate/coworker remains a known person; the shared-context role may have ended.
The truth labels here do not assert that a public reader can observe that truth.
"""
from __future__ import annotations
from datetime import datetime

PERSONAL_ROLES = {"parent_of", "partner_of", "sibling_of", "classmate_of",
                  "coworker_of", "roommate_of", "friend_of"}


def when(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def labels_at(world, target_ids, snapshot_at):
    actors = {a["actor_id"] for a in world["actors"]}
    if not set(target_ids) <= actors or len(target_ids) != len(set(target_ids)):
        raise ValueError("Invalid target list")
    date = when(snapshot_at)
    pairs = {(source, target): [] for target in target_ids for source in sorted(actors) if source != target}
    for episode in world["relations"]:
        role, a, b = episode["role"], episode["a"], episode["b"]
        if role not in PERSONAL_ROLES | {"online_contact_of"}:
            raise ValueError("Unknown relation role")
        if when(episode["valid_from"]) > date:
            continue
        for source, target in ((a, b), (b, a)):
            if (source, target) not in pairs:
                continue
            directed = "child_of" if role == "parent_of" and source == b else role
            current = episode["valid_to"] is None or date < when(episode["valid_to"])
            pairs[(source, target)].append({
                "relation_id": episode["relation_id"], "role": directed,
                "valid_from": episode["valid_from"], "valid_to": episode["valid_to"],
                "state_at_snapshot": "current" if current else "former",
                "personal_tie_episode": role in PERSONAL_ROLES})
    return {"world_id": world["world_id"], "classification": "PRIVATE_SYNTHETIC_EVALUATION_ONLY",
            "snapshot_at": snapshot_at,
            "rows": [{"source_id": s, "target_id": t,
                      "personal_tie_label": int(any(e["personal_tie_episode"] for e in episodes)),
                      "role_episodes": episodes, "public_observability": "requires_independent_public_audit"}
                     for (s, t), episodes in pairs.items()]}
