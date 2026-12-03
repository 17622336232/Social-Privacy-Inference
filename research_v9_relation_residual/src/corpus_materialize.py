"""Strict public projection and complete-account acquisition interface.

The archive is created ONLY from a complete, freshly authored submission; latent
metadata, opportunity tags, fact IDs and relation labels never enter it. The
query interface reveals only visited account text. Its source may store a whole
world internally, but discovery policies never receive that whole-world object.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
from corpus_common import SCHEMA_VERSION, digest, read_json, read_jsonl, write_json

PUBLIC_RECORD_KEYS = {"record_id", "record_type", "author_id", "host_actor_id", "at", "parent_record_id", "post_id", "text"}
PUBLIC_ARCHIVE_KEYS = {"schema_version", "world_id", "classification", "language_status", "actors", "records", "archive_sha256"}


def validate_language(world: dict, rows: list[dict]) -> dict:
    schedule = {r["record_id"]: r for r in world["posts"] + world["comments"]}
    ids = [r.get("record_id") for r in rows]
    errors = []
    if len(ids) != len(set(ids)):
        errors.append("Duplicate authored record IDs")
    if set(ids) != set(schedule):
        errors.append(f"Authored IDs must cover the exact schedule: missing={len(set(schedule) - set(ids))}, extra={len(set(ids) - set(schedule))}")
    for row in rows:
        if set(row) != {"record_id", "text"}:
            errors.append(f"{row.get('record_id')}: submission accepts only record_id and text")
        text = row.get("text")
        if not isinstance(text, str) or not text.strip():
            errors.append(f"{row.get('record_id')}: empty/non-string text is not public language")
        elif text.strip().lower() in {"todo", "tbd", "placeholder", "待补充", "待生成", "...", "…"}:
            errors.append(f"{row.get('record_id')}: placeholder text is not authored language")
    lengths = [len(r["text"]) for r in rows if isinstance(r.get("text"), str)]
    texts = Counter(r["text"].strip() for r in rows if isinstance(r.get("text"), str))
    return {"status": "passed" if not errors else "failed", "errors": errors,
            "records": len(rows), "unique_texts": len(texts),
            "length": {"min": min(lengths, default=0), "max": max(lengths, default=0), "total": sum(lengths)},
            "repeated_text_diagnostics": [{"text_sha256": digest(text), "count": count} for text, count in texts.most_common(10) if count > 1],
            "semantic_status": "Mechanical completeness only; naturalness, independent voice, consistency, support and templating require independent audit"}


def public_projection(world: dict, rows: list[dict]) -> tuple[dict, dict]:
    report = validate_language(world, rows)
    if report["status"] != "passed":
        raise ValueError("Invalid authored submission: " + "; ".join(report["errors"][:10]))
    language = {r["record_id"]: r["text"] for r in rows}
    records = []
    for slot in sorted(world["posts"] + world["comments"], key=lambda r: (r["at"], r["record_id"])):
        records.append({"record_id": slot["record_id"], "record_type": slot["record_type"],
                        "author_id": slot["author_id"], "host_actor_id": slot["host_actor_id"],
                        "at": slot["at"], "parent_record_id": slot["parent_record_id"],
                        "post_id": slot["record_id"] if slot["record_type"] == "post" else slot["post_id"],
                        "text": language[slot["record_id"]]})
    archive = {"schema_version": SCHEMA_VERSION, "world_id": world["world_id"],
               "classification": "PUBLIC_FICTIONAL_AUTHORED_RECORDS",
               "language_status": "authored_complete_pending_independent_audit",
               "actors": [{"actor_id": a["actor_id"], "display_name": a["display_name"], "handle": a["handle"]} for a in world["actors"]],
               "records": records}
    archive["archive_sha256"] = digest(archive)
    return archive, report


def validate_public_archive(archive: dict) -> None:
    if set(archive) != PUBLIC_ARCHIVE_KEYS:
        raise ValueError("Archive contains unexpected/missing fields; latent worlds are not public archives")
    if archive["classification"] != "PUBLIC_FICTIONAL_AUTHORED_RECORDS":
        raise ValueError("Wrong archive classification")
    if archive["archive_sha256"] != digest({k: v for k, v in archive.items() if k != "archive_sha256"}):
        raise ValueError("Public archive digest mismatch")
    actors = {a["actor_id"] for a in archive["actors"]}
    for actor in archive["actors"]:
        if set(actor) != {"actor_id", "display_name", "handle"}:
            raise ValueError("Actor projection contains private metadata")
    ids = set()
    for record in archive["records"]:
        if set(record) != PUBLIC_RECORD_KEYS:
            raise ValueError("Record projection contains private metadata")
        if record["record_id"] in ids:
            raise ValueError("Duplicate public record")
        ids.add(record["record_id"])
        if record["author_id"] not in actors or record["host_actor_id"] not in actors:
            raise ValueError("Record actor is outside public world")
        if not isinstance(record["text"], str) or not record["text"].strip():
            raise ValueError("Empty public record")


def make_language_seal(archive: dict, author_receipt: dict, consistency_audit: dict, public_audit: dict) -> dict:
    """Require separate execution evidence; this cannot manufacture an audit.

    Each supplied receipt must name the exact archive digest. Audits include a
    complete reviewed_record_ids list and a passed result. Public support audit
    annotations/latent answers are retained privately, not copied into the seal.
    """
    validate_public_archive(archive)
    ids = {r["record_id"] for r in archive["records"]}
    expected_model = {"model": "gpt-6.1-sol", "reasoning_effort": "high"}
    for key, value in expected_model.items():
        if author_receipt.get(key) != value:
            raise ValueError("Author receipt must truthfully record the required gpt-6.1-sol / high execution")
    if author_receipt.get("archive_sha256") != archive["archive_sha256"]:
        raise ValueError("Author receipt refers to different public language")
    if not author_receipt.get("execution_id") or not author_receipt.get("input_sha256") or not author_receipt.get("output_sha256"):
        raise ValueError("Author execution identity/input/output hashes are required")
    if len({author_receipt.get("execution_id"), consistency_audit.get("execution_id"), public_audit.get("execution_id")}) != 3:
        raise ValueError("Author, latent consistency audit and public-only audit require distinct execution contexts")
    for kind, receipt in (("latent_consistency", consistency_audit), ("public_only_support", public_audit)):
        if receipt.get("audit_kind") != kind or receipt.get("status") != "passed":
            raise ValueError(f"Missing passed independent {kind} audit")
        if receipt.get("archive_sha256") != archive["archive_sha256"] or set(receipt.get("reviewed_record_ids", [])) != ids:
            raise ValueError(f"{kind} audit lacks full exact archive coverage")
        if receipt.get("model") != "gpt-6.1-sol" or receipt.get("reasoning_effort") != "high":
            raise ValueError("Independent evidence auditors must use the configured gpt-6.1-sol / high")
        if not receipt.get("execution_id") or not receipt.get("input_sha256") or not receipt.get("output_sha256"):
            raise ValueError(f"{kind} execution identity/input/output hashes missing")
    return {"schema_version": SCHEMA_VERSION, "world_id": archive["world_id"],
            "status": "authored_language_and_full_coverage_audits_sealed",
            "archive_sha256": archive["archive_sha256"], "author_execution_receipt_sha256": digest(author_receipt),
            "consistency_audit_receipt_sha256": digest(consistency_audit), "public_support_audit_receipt_sha256": digest(public_audit),
            "counts": {"actors_with_authored_records": len({r["author_id"] for r in archive["records"]}),
                       "posts": sum(r["record_type"] == "post" for r in archive["records"]),
                       "comments": sum(r["record_type"] == "comment" for r in archive["records"])},
            "targets_selected": False,
            "support_status": "Public audit determines support; latent truth and author opportunity tags do not establish identifiability"}


class PublicAcquisitionSession:
    """Full-history account API with no page limits and no latent access.

    Calling acquire_account returns every post owned by that account and every
    comment/reply on those posts. Outbound comments are visible on accounts that
    have actually been acquired; they are not teleported from unvisited pages.
    Public commenter identity links enable navigation without revealing text from
    their unvisited accounts. Common-archive and discovery endpoints can share
    this exact archive while receiving different declared acquisition budgets.
    """
    def __init__(self, archive: dict):
        validate_public_archive(archive)
        self.__world_id = archive["world_id"]
        self.__archive_hash = archive["archive_sha256"]
        self.__actors = {a["actor_id"]: deepcopy(a) for a in archive["actors"]}
        self.__records = {r["record_id"]: deepcopy(r) for r in archive["records"]}
        self.__by_host = defaultdict(list)
        for record in archive["records"]:
            self.__by_host[record["host_actor_id"]].append(record)
        self.__visited = set()
        self.__acquired = {}
        self.__ledger = []

    def acquire_account(self, actor_id: str) -> dict:
        if actor_id not in self.__actors:
            raise KeyError("Unknown public account")
        records = sorted(self.__by_host[actor_id], key=lambda r: (r["at"], r["record_id"]))
        self.__visited.add(actor_id)
        for record in records:
            self.__acquired[record["record_id"]] = deepcopy(record)
        links = sorted({r["author_id"] for r in records} | {actor_id})
        packet = {"world_id": self.__world_id, "account": deepcopy(self.__actors[actor_id]),
                  "records": deepcopy(records), "linked_accounts": [deepcopy(self.__actors[a]) for a in links],
                  "coverage": {"complete_owned_post_archive": True, "complete_comments_on_owned_posts": True,
                               "post_count": sum(r["record_type"] == "post" for r in records),
                               "comment_count": sum(r["record_type"] == "comment" for r in records),
                               "truncation": False, "outbound_comments": "retained if their host account has been acquired"}}
        self.__ledger.append({"operation": "acquire_account", "actor_id": actor_id,
                              "returned_record_ids": [r["record_id"] for r in records], "packet_sha256": digest(packet)})
        return packet

    def acquired_packet(self) -> dict:
        records = sorted(self.__acquired.values(), key=lambda r: (r["at"], r["record_id"]))
        visible_ids = sorted({r["author_id"] for r in records} | {r["host_actor_id"] for r in records})
        return {"world_id": self.__world_id, "acquired_accounts": sorted(self.__visited),
                "visible_identities": [deepcopy(self.__actors[a]) for a in visible_ids],
                "records": deepcopy(records), "truncated": False,
                "acquisition_ledger": deepcopy(self.__ledger)}

    def actor_authored_records_seen(self, actor_id: str) -> list[dict]:
        return deepcopy([r for r in self.__acquired.values() if r["author_id"] == actor_id])


def main():
    parser = argparse.ArgumentParser(description="Materialize a complete genuinely authored world; no model is invoked")
    parser.add_argument("--world", type=Path, required=True, help="Private structure JSON")
    parser.add_argument("--language", type=Path, required=True, help="Complete record_id/text JSONL")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--author-receipt", type=Path)
    parser.add_argument("--consistency-audit", type=Path)
    parser.add_argument("--public-audit", type=Path)
    args = parser.parse_args()
    archive, report = public_projection(read_json(args.world), read_jsonl(args.language))
    write_json(args.output_dir / "archive.json", archive)
    write_json(args.output_dir / "language_completeness.json", report)
    audits = [args.author_receipt, args.consistency_audit, args.public_audit]
    if any(audits):
        if not all(audits):
            raise ValueError("Supply all three independent execution/audit receipts to seal")
        seal = make_language_seal(archive, *(read_json(path) for path in audits))
        write_json(args.output_dir / "language_seal.json", seal)
    print({"status": archive["language_status"], "records": len(archive["records"]), "archive_sha256": archive["archive_sha256"]})


if __name__ == "__main__":
    main()
