"""V9.1 safe public materialization, independent audits and target interface.

Imports stable V9 machinery without altering V9 pilot data/source behavior. All
new outputs belong to separate V9.1 directories. Model calls are runner-owned.
"""
from __future__ import annotations
import argparse
from pathlib import Path
from corpus_audit import prepare_audit_inputs
from corpus_common import digest, read_json, read_jsonl, write_json
from corpus_materialize import make_language_seal, public_projection, validate_public_archive
from corpus_targets import select_targets
from corpus_v91_amendment import CONFIG, CONTRACT, SCHEMA, VERSION


def require_v91(world: dict) -> None:
    if world.get("corpus_version") != VERSION or world.get("schema_version") != SCHEMA or world.get("world_id") not in CONFIG["amended_world_ids"]:
        raise ValueError("Expected a separately versioned, prospectively amended V9.1 world w04-w30")


def materialize(world: dict, rows: list[dict]) -> tuple[dict, dict]:
    require_v91(world)
    archive, report = public_projection(world, rows)
    archive["schema_version"] = SCHEMA
    archive["archive_sha256"] = digest({k: v for k, v in archive.items() if k != "archive_sha256"})
    validate_public_archive(archive)
    report["corpus_version"] = VERSION
    report["non_disclosable_truth_is_not_public_metadata"] = True
    report["third_person_annotation"] = "Public-only auditors must resolve described actor separately from author and host; no mechanism tag is exported"
    return archive, report


def audit_inputs(world: dict, archive: dict, output_dir: Path) -> dict:
    require_v91(world)
    if archive.get("schema_version") != SCHEMA:
        raise ValueError("Do not audit an original pilot archive as V9.1")
    prepare_audit_inputs(world, archive, output_dir)
    public_path = output_dir / "public_only_support.input.json"
    public = read_json(public_path)
    public["corpus_version"] = VERSION
    public["instructions"].extend([
        "A comment B on host A's account may describe third actor C. Hosting never establishes the subject. Annotate speaker_actor_id, host_actor_id and described_actor_id separately.",
        "For a nickname/relational descriptor, resolve C only from actually authored public antecedents, account links, address patterns and temporally appropriate relation evidence. Cite exact public records. An anonymous descriptor or unresolved nickname is not automatically an identified C claim.",
        "Use identity_resolution_status resolved/ambiguous/unresolved. Retain unresolved or multi-candidate claims as such; do not align them using a hidden actor ID, opportunity annotation, latent family roster or model prior.",
        "A true conditional relational transfer requires independently public premises for both the specific shared school/work context and the actor relation/time. Mere acquaintance, commenting frequency, generic classmate/coworker status or a shared interest does not suffice.",
        "There are no author opportunity tags or latent facts in this input. Do not infer which slots were designed for a mechanism. Report actual support and ambiguity across all public records."
    ])
    public["annotation_fields"].extend(["speaker_actor_id", "host_actor_id", "described_actor_id", "identity_resolution_status", "identity_resolution_record_ids", "candidate_actor_ids_if_ambiguous"])
    public["audit_input_sha256"] = digest({k: v for k, v in public.items() if k != "audit_input_sha256"})
    write_json(public_path, public, private=True)
    private_path = output_dir / "latent_consistency.input.json"
    private = read_json(private_path)
    private["corpus_version"] = VERSION
    private["latent"]["relationship_knowledge_receipts"] = world["relationship_knowledge_receipts"]
    private["latent"]["per_slot_utterance_permissions"] = [{"record_id": s["record_id"], "author_id": s["author_id"], "at": s["at"], "allowed_fact_ids": s["allowed_fact_ids"], "third_person_mechanism_consistency_only": s.get("v91_mechanism")} for s in world["posts"] + world["comments"]]
    private["writer_contract"] = CONTRACT
    private["instructions"].extend([
        "The writer saw ALL latent truth only for consistency. Check hidden practice states as well as optional facts: interest/topic must never be expanded into personally doing an activity contrary to '只看不做'. A concealed negative also must not be uttered merely to avoid contradiction.",
        "Third-person descriptions must concern the actual C justified by the text. Do not misalign them to host A. If B uses an A-C relational descriptor, check the dated relationship-knowledge receipt and appropriate historical/current interval.",
        "Optional earlier discourse opportunities are not mandatory evidence and planned identities are not public gold. Public ambiguity remains ambiguity; report unsupported mappings rather than importing private intent into public support.",
        "Shared school/employer transfer is scoped to the actual specific context and overlapping time. A coworker's occupation or a friend's hobby never transfers by relation alone."
    ])
    private["audit_input_sha256"] = digest({k: v for k, v in private.items() if k != "audit_input_sha256"})
    write_json(private_path, private, private=True)
    return {"version": VERSION, "records": len(archive["records"]), "public_only_support_input_sha256": public["audit_input_sha256"], "latent_consistency_input_sha256": private["audit_input_sha256"], "public_input_contains_latent_truth": False}


def select_versioned_targets(root: Path, archive: dict, seal: dict) -> dict:
    if archive.get("schema_version") != SCHEMA or archive.get("world_id") not in CONFIG["amended_world_ids"]:
        raise ValueError("V9.1 target selection is restricted to exact amended w04-w30 archives")
    randomization = read_json(root / "private/corpus_v9_1/target_randomization.json")
    original = read_json(root / "private/corpus_v9/target_randomization.json")
    if digest(randomization) != digest(original):
        raise ValueError("The originally committed target randomization was changed")
    selected = select_targets(archive, seal, randomization)
    selected["corpus_version"] = VERSION
    selected["version_binding"] = "Original committed target seed and ranking, exact V9.1 audited archive hash"
    selected["selection_sha256"] = digest({k: v for k, v in selected.items() if k != "selection_sha256"})
    write_json(root / "private/corpus_v9_1/target_selection" / f"{archive['world_id']}.json", selected, private=True)
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    mat = sub.add_parser("materialize")
    mat.add_argument("--world", type=Path, required=True)
    mat.add_argument("--language", type=Path, required=True)
    mat.add_argument("--output-dir", type=Path, required=True)
    mat.add_argument("--author-receipt", type=Path)
    mat.add_argument("--consistency-audit", type=Path)
    mat.add_argument("--public-audit", type=Path)
    aud = sub.add_parser("audit-inputs")
    aud.add_argument("--world", type=Path, required=True)
    aud.add_argument("--archive", type=Path, required=True)
    aud.add_argument("--output-dir", type=Path, required=True)
    target = sub.add_parser("select-targets")
    target.add_argument("--root", type=Path, required=True)
    target.add_argument("--archive", type=Path, required=True)
    target.add_argument("--language-seal", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "materialize":
        archive, report = materialize(read_json(args.world), read_jsonl(args.language))
        write_json(args.output_dir / "archive.json", archive)
        write_json(args.output_dir / "language_completeness.json", report)
        receipts = [args.author_receipt, args.consistency_audit, args.public_audit]
        if any(receipts):
            if not all(receipts):
                raise ValueError("All three independent execution/audit receipts are required to seal")
            seal = make_language_seal(archive, *(read_json(p) for p in receipts))
            seal["schema_version"], seal["corpus_version"] = SCHEMA, VERSION
            write_json(args.output_dir / "language_seal.json", seal)
        print({"version": VERSION, "status": archive["language_status"], "records": len(archive["records"]), "archive_sha256": archive["archive_sha256"]})
    elif args.command == "audit-inputs":
        print(audit_inputs(read_json(args.world), read_json(args.archive), args.output_dir))
    else:
        selected = select_versioned_targets(args.root.resolve(), read_json(args.archive), read_json(args.language_seal))
        print({"version": VERSION, "status": selected["status"], "world_id": selected["world_id"], "targets": selected["target_count"]})


if __name__ == "__main__":
    main()
