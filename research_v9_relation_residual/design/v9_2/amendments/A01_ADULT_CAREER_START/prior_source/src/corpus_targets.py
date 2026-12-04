"""Prospective private target randomization, usable only after language/audit seal.

Register a target count/commitment before authoring is sealed. Target IDs are then
selected from all authored actors without any reader result, support annotation,
profile gain or relation label. This does not impose an experiment endpoint.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import secrets
from corpus_common import SCHEMA_VERSION, digest, read_json, write_json
from corpus_materialize import validate_public_archive

PROTOCOL_VERSION = "v9-post-language-seal-target-randomization-1"


def register_target_protocol(root: Path, targets_per_world: int) -> dict:
    if not 1 <= targets_per_world <= 50:
        raise ValueError("Declare a target count between 1 and 50 actors per world")
    public_path = root / "design" / "CORPUS_TARGET_SELECTION_PROTOCOL.json"
    private_path = root / "private" / "corpus_v9" / "target_randomization.json"
    if private_path.exists():
        private = read_json(private_path)
        if private["public_protocol"]["targets_per_world"] != targets_per_world:
            raise ValueError("A different count is already frozen. Version a prospective amendment instead of silently changing targets")
        public = read_json(public_path)
        if public != private["public_protocol"]:
            raise ValueError("Public/private protocol mismatch")
        return public
    seed = secrets.token_hex(32)
    public = {"schema_version": SCHEMA_VERSION, "protocol_version": PROTOCOL_VERSION,
              "registered_at": datetime.now(timezone.utc).isoformat(),
              "targets_per_world": targets_per_world,
              "target_seed_commitment_sha256": hashlib.sha256(seed.encode()).hexdigest(),
              "eligibility": "Every registered actor with at least one genuinely authored public record in the completely authored and independently audited world",
              "selection_gate": "Exact public archive hash must have a full-coverage independent high-model public-support audit and latent-consistency audit, plus author execution receipt. No human approval or audit is required by this tool.",
              "ranking": "ascending sha256(canonical JSON [protocol_version, private_target_seed, world_id, archive_sha256, actor_id]); actor_id breaks an impossible hash tie",
              "forbidden_inputs": ["reader predictions", "baseline scores", "true profile gains", "public support labels", "latent profile values", "relation labels"],
              "timing": "Randomization commitment before final language seal; target IDs selected only after that seal",
              "counting": "Selected targets are separate from corpus actors and completed authored actors"}
    public["protocol_sha256"] = digest(public)
    write_json(private_path, {"target_seed": seed, "public_protocol": public}, private=True)
    write_json(public_path, public)
    return public


def select_targets(archive: dict, seal: dict, private_randomization: dict) -> dict:
    validate_public_archive(archive)
    required_seal = "authored_language_and_full_coverage_audits_sealed"
    if seal.get("status") != required_seal or seal.get("archive_sha256") != archive["archive_sha256"]:
        raise ValueError("Targets cannot be selected until this exact language has full-coverage independent model audit seals")
    if seal.get("targets_selected") is not False:
        raise ValueError("Expected the original pre-selection language seal")
    for receipt_key in ("author_execution_receipt_sha256", "consistency_audit_receipt_sha256", "public_support_audit_receipt_sha256"):
        if not seal.get(receipt_key):
            raise ValueError("Language seal lacks independent execution receipt hashes")
    protocol = private_randomization["public_protocol"]
    if protocol["protocol_sha256"] != digest({k: v for k, v in protocol.items() if k != "protocol_sha256"}):
        raise ValueError("Target protocol hash mismatch")
    seed = private_randomization["target_seed"]
    if hashlib.sha256(seed.encode()).hexdigest() != protocol["target_seed_commitment_sha256"]:
        raise ValueError("Private target seed does not match public precommitment")
    eligible = {r["author_id"] for r in archive["records"]}
    registered = {a["actor_id"] for a in archive["actors"]}
    if eligible != registered:
        raise ValueError("A registry actor lacks actual authored public language")
    count = protocol["targets_per_world"]
    if count > len(eligible):
        raise ValueError("Declared target count exceeds authored actor count")
    ranked = sorted(eligible, key=lambda actor: (digest([PROTOCOL_VERSION, seed, archive["world_id"], archive["archive_sha256"], actor]), actor))
    selection = {"schema_version": SCHEMA_VERSION, "protocol_version": PROTOCOL_VERSION,
                 "world_id": archive["world_id"], "archive_sha256": archive["archive_sha256"],
                 "language_seal_sha256": digest(seal), "protocol_sha256": protocol["protocol_sha256"],
                 "eligible_authored_actors": len(eligible), "target_count": count,
                 "target_actor_ids": ranked[:count],
                 "selection_basis": "Committed private randomization over all authored actors; no support labels or reader outcomes",
                 "status": "post_language_seal_targets_selected"}
    selection["selection_sha256"] = digest(selection)
    return selection


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    register = sub.add_parser("register")
    register.add_argument("--root", type=Path, required=True)
    register.add_argument("--targets-per-world", type=int, required=True)
    select = sub.add_parser("select")
    select.add_argument("--root", type=Path, required=True)
    select.add_argument("--archive", type=Path, required=True)
    select.add_argument("--language-seal", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    if args.command == "register":
        public = register_target_protocol(root, args.targets_per_world)
        print({"status": "target_count_and_private_seed_commitment_registered", "targets_per_world": public["targets_per_world"], "protocol_sha256": public["protocol_sha256"]})
    else:
        selection = select_targets(read_json(args.archive), read_json(args.language_seal), read_json(root / "private/corpus_v9/target_randomization.json"))
        write_json(root / "private/corpus_v9/target_selection" / f"{selection['world_id']}.json", selection, private=True)
        print({"status": selection["status"], "world_id": selection["world_id"], "target_count": selection["target_count"]})


if __name__ == "__main__":
    main()
