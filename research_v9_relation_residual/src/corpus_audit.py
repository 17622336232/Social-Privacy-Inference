"""Prepare independent high-model audit inputs; validate genuine audit outputs.

This does not call, impersonate, or fabricate an auditor. The runner must launch
fresh gpt-6.1-sol / high contexts, retain their inputs/outputs/read coverage and
supply truthful execution receipts. Human approval is not a gate.
"""
from __future__ import annotations
import argparse
from pathlib import Path
from corpus_common import SCHEMA_VERSION, digest, read_json, write_json
from corpus_materialize import validate_public_archive

SOURCE_CATEGORIES = ["target_self_statement_on_own_archive", "target_authored_external_comment", "other_person_target_directed_testimony", "conditional_relational_transfer"]


def prepare_audit_inputs(world: dict, archive: dict, output_dir: Path) -> dict:
    validate_public_archive(archive)
    if world["world_id"] != archive["world_id"]:
        raise ValueError("World/archive mismatch")
    shared = {"schema_version": SCHEMA_VERSION, "world_id": archive["world_id"],
              "archive_sha256": archive["archive_sha256"], "required_model": "gpt-6.1-sol",
              "reasoning_effort": "high", "fresh_context": True,
              "coverage": "Read every record. Return reviewed_record_ids covering each exact ID once; retain source/input/output execution hashes. Do not claim unread coverage.",
              "targets": None, "output_schema": {"audit_kind": "exact input audit_kind", "archive_sha256": "exact input hash",
                                                  "status": "passed or failed", "reviewed_record_ids": ["every reviewed record ID"],
                                                  "issues": [{"record_ids": ["IDs"], "severity": "blocking or note", "reason": "specific evidence"}],
                                                  "annotations": "audit-specific structured evidence annotations"},
              "archive": archive}
    public = {**shared, "audit_kind": "public_only_support",
              "instructions": ["You receive public authored language only. Annotate all actors, without selecting targets or consulting latent truth.",
                               "Extract only publicly supported atomic time-scoped claims and relation premises with exact record IDs and subject attribution. Ordinary reactions can support no profile claim.",
                               "Distinguish the four source categories; a target's own comment on another account is still a target self-statement. Other-person testimony and conditional relational transfer must truly concern the profiled actor.",
                               "For conditional transfer cite both the shared-context fact and public evidence for the relevant relation and overlapping time interval. Never transfer the commenter's hobby, job, possessions, travel or taste by mere acquaintance.",
                               "Do not equate frequent commenting with acquaintance; do not assert historical classmate/roommate/coworker status as current without support.",
                               "Omission is not falsehood. Unknown latent truth is not available to you. Do not invent an unobservable-gold denominator.",
                               "Flag unnatural templating/repetition, task-like captions and excessive biography dumps with specific IDs. Audit failure requires concrete blocking issues; no desired method gain is relevant."],
              "source_categories": SOURCE_CATEGORIES,
              "annotation_fields": ["actor_id", "key", "value", "valid_time", "source_category", "record_ids", "relation_premise_record_ids", "subject_scope", "support_strength"]}
    private = {**shared, "audit_kind": "latent_consistency",
               "instructions": ["Check the complete public language against time-indexed latent facts, specific knowledge receipts, relation histories and withheld disclosure policy.",
                                "Flag factual contradictions, future knowledge, prohibited direct disclosures, impossible chronology, mistaken person attribution and relation/time contradictions. Cite exact public IDs and latent entries.",
                                "Do not require biographies or relation labels to appear. Missing disclosure and genuine unobservable truth are valid outcomes, never recoverable errors.",
                                "Distinguish direct-withheld facts from facts nevertheless indirectly inferable through legitimately public shared context. Do not automatically mark every withheld truth unobservable.",
                                "Independent public support annotation determines available evidence. Latent truth alone never makes a public inference supported. Do not repair texts based on reader scores."],
               "latent": {key: world[key] for key in ("actors", "facts", "relations", "contexts", "knowledge_receipts")},
               "annotation_fields": ["record_ids", "latent_fact_or_relation_ids", "consistency", "knowledge_validity", "temporal_validity", "disclosure_validity", "reason"]}
    for name, packet in (("public_only_support", public), ("latent_consistency", private)):
        packet["audit_input_sha256"] = digest(packet)
        write_json(output_dir / f"{name}.input.json", packet, private=True)
    return {"public_only_support_input_sha256": public["audit_input_sha256"], "latent_consistency_input_sha256": private["audit_input_sha256"],
            "records": len(archive["records"]), "targets_present": False}


def finalize_audit_receipt(audit_input: dict, audit_output: dict, execution: dict) -> dict:
    expected_hash = digest({k: v for k, v in audit_input.items() if k != "audit_input_sha256"})
    if audit_input.get("audit_input_sha256") != expected_hash:
        raise ValueError("Audit input hash mismatch")
    if audit_output.get("audit_kind") != audit_input["audit_kind"] or audit_output.get("archive_sha256") != audit_input["archive_sha256"]:
        raise ValueError("Audit output kind/archive mismatch")
    expected_ids = {r["record_id"] for r in audit_input["archive"]["records"]}
    covered = audit_output.get("reviewed_record_ids", [])
    if len(covered) != len(set(covered)) or set(covered) != expected_ids:
        raise ValueError("Audit output does not truthfully declare complete exact record coverage")
    if execution.get("model") != "gpt-6.1-sol" or execution.get("reasoning_effort") != "high" or not execution.get("execution_id"):
        raise ValueError("A genuine configured high-model execution receipt is required")
    if execution.get("input_sha256") != digest(audit_input) or execution.get("output_sha256") != digest(audit_output):
        raise ValueError("Execution receipt input/output hashes do not match audit artifacts")
    issues = audit_output.get("issues")
    if not isinstance(issues, list):
        raise ValueError("Audit issues must be an explicit list")
    blocked = any(issue.get("severity") == "blocking" for issue in issues)
    if audit_output.get("status") != "passed" or blocked:
        raise ValueError("Independent auditor has not passed this exact language; preserve failures and revise prospectively with an explicit repair record")
    return {"schema_version": SCHEMA_VERSION, "audit_kind": audit_input["audit_kind"], "status": "passed",
            "archive_sha256": audit_input["archive_sha256"], "reviewed_record_ids": covered,
            "model": execution["model"], "reasoning_effort": execution["reasoning_effort"],
            "execution_id": execution["execution_id"], "input_sha256": digest(audit_input),
            "output_sha256": digest(audit_output), "execution_receipt_sha256": digest(execution),
            "issues_count": len(issues), "human_approval_required": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--world", type=Path, required=True)
    prepare.add_argument("--archive", type=Path, required=True)
    prepare.add_argument("--output-dir", type=Path, required=True)
    finalize = sub.add_parser("finalize")
    finalize.add_argument("--audit-input", type=Path, required=True)
    finalize.add_argument("--audit-output", type=Path, required=True)
    finalize.add_argument("--execution-receipt", type=Path, required=True)
    finalize.add_argument("--receipt-output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        print(prepare_audit_inputs(read_json(args.world), read_json(args.archive), args.output_dir))
    else:
        receipt = finalize_audit_receipt(read_json(args.audit_input), read_json(args.audit_output), read_json(args.execution_receipt))
        write_json(args.receipt_output, receipt, private=True)
        print({"status": receipt["status"], "audit_kind": receipt["audit_kind"]})


if __name__ == "__main__":
    main()
