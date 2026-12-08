"""Append-only pre-reader source revisions and review-bound formal freezes.

The original registration, preparation manifest, seeds and payload bytes are
never rewritten. Hashes bind versions, not model service or file-access truth.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from report_io import load_json, parse_iso_timestamp

REQUIRED_ISSUES = {f"R{k}" for k in range(1, 7)}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_new(path, data):
    path = Path(path)
    if path.exists():
        raise ValueError(f"Refuse overwrite of provenance file: {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def within(root, relative):
    if not isinstance(relative, str) or Path(relative).is_absolute():
        raise ValueError("A relative provenance path is required")
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Provenance path escapes this study")
    return path


def verify_hash_files(root, entries):
    for relative, expected in entries.items():
        path = within(root, relative)
        if not path.is_file() or sha(path) != expected:
            raise ValueError(f"Hash mismatch: {relative}")


def verify_baseline_private(root):
    base = load_json(root / "PREPARATION_MANIFEST.json")
    verify_hash_files(root, base["private_file_sha256"])
    return base


def ensure_no_execution(root):
    if (root / "FREEZE.json").exists():
        raise ValueError("Formal freeze already exists")
    if load_json(root / "dispatches.json")["records"]:
        raise ValueError("Actual dispatch exists before this prereader revision/freeze")
    for filename in ("predictions.json", "receipt.json"):
        if any((root / "readers").rglob(filename)):
            raise ValueError("Reader output exists before this prereader revision/freeze")


def create_source_revision(root, code_dir, source_hashes, review_path, disposition_path, instrument_path):
    """Register revision 001 after checks; no seed or payload mutation."""
    root, code_dir = root.resolve(), code_dir.resolve()
    ensure_no_execution(root)
    base = verify_baseline_private(root)
    archive = root / "versions/pre_review_v1"
    original_archive = load_json(archive / "ARCHIVE_MANIFEST.json")
    verify_hash_files(archive, original_archive["file_sha256"])
    dependency_archive = load_json(archive / "DEPENDENCY_ARCHIVE_MANIFEST.json")
    verify_hash_files(archive, dependency_archive["file_sha256"])
    review = load_json(review_path)
    if review.get("verdict") != "revise" or review["reviewed_snapshot"]["source_sha256"] != base["source_sha256"]:
        raise ValueError("Revision must bind the actual preflight revise verdict and source snapshot")
    disposition = load_json(disposition_path)
    if not REQUIRED_ISSUES.issubset(set(disposition.get("addressed_issue_ids", []))):
        raise ValueError("Revision disposition must explicitly address R1-R6")
    check = load_json(instrument_path)
    if check.get("status") != "all_prereader_revision_checks_passed" or check.get("actual_reader_calls") != 0:
        raise ValueError("Revision instrument checks are not complete")
    for relative, expected in source_hashes.items():
        if sha(code_dir / relative) != expected:
            raise ValueError("Source changed while registering revision")
    bound = {}
    for path in (review_path, disposition_path, instrument_path,
                 root / "independent_review/INSTRUMENT_DIAGNOSTICS.json",
                 root / "revisions/revision_001/PAYLOAD_PRESERVATION.json",
                 root / "revisions/revision_001/SOURCE_DIFF.patch",
                 archive / "ARCHIVE_MANIFEST.json", archive / "DEPENDENCY_ARCHIVE_MANIFEST.json"):
        resolved = path.resolve()
        if not resolved.is_relative_to(root):
            raise ValueError("Revision evidence belongs in this study's private directory")
        bound[str(resolved.relative_to(root))] = sha(resolved)
    revision = {
        "schema": "natural-report-source-revision-v1", "revision_id": "source_revision_001",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "source_revised_not_frozen_pending_independent_rereview",
        "base_preparation_manifest_sha256": sha(root / "PREPARATION_MANIFEST.json"),
        "original_registration_sha256": sha(root / "PREREGISTRATION_DRAFT.json"),
        "prior_source_sha256": base["source_sha256"], "source_sha256": source_hashes,
        "evidence_file_sha256": bound, "protected_private_file_sha256": base["private_file_sha256"],
        "addressed_issue_ids": sorted(REQUIRED_ISSUES),
        "reader_contract_changed": False, "payloads_resampled": False,
        "actual_reader_calls": 0, "formal_freeze_created": False,
        "source_identity": "Implementation revision, not new reader data or changed generation law",
    }
    path = root / "SOURCE_REVISION_001.json"
    write_new(path, revision)
    write_new(root / "ACTIVE_SOURCE_REVISION.json", {"revision_path": path.name, "revision_sha256": sha(path)})
    return revision


def verify_revision_chain(root, pointer, base, seen=None):
    """Verify immutable ancestor records before checking the active live code.

    Revision 001 retains its original schema and original-source predecessor.
    Later revisions bind that exact record and an archived source snapshot.
    """
    seen = set() if seen is None else seen
    revision_path = within(root, pointer["revision_path"])
    if revision_path in seen:
        raise ValueError("Source revision chain contains a cycle")
    seen.add(revision_path)
    if sha(revision_path) != pointer["revision_sha256"]:
        raise ValueError("Active or ancestor source revision digest mismatch")
    revision = load_json(revision_path)
    if revision["base_preparation_manifest_sha256"] != sha(root / "PREPARATION_MANIFEST.json"):
        raise ValueError("Original preparation manifest changed after revision")
    if revision["original_registration_sha256"] != sha(root / "PREREGISTRATION_DRAFT.json"):
        raise ValueError("Original registration changed after revision")
    if revision["protected_private_file_sha256"] != base["private_file_sha256"]:
        raise ValueError("Protected payload selection changed")
    verify_hash_files(root, revision["evidence_file_sha256"])
    parent_pointer = revision.get("parent_source_revision")
    chain = []
    if parent_pointer is not None:
        parent, chain = verify_revision_chain(root, parent_pointer, base, seen)
        prior_source = parent["source_sha256"]
        archive_path = within(root, revision["source_archive_manifest_path"])
        archive = load_json(archive_path)
        verify_hash_files(archive_path.parent, archive["file_sha256"])
        if archive.get("source_revision_sha256") != parent_pointer["revision_sha256"] or archive.get("source_sha256") != prior_source:
            raise ValueError("Source archive does not bind the exact parent revision")
        archived_pointer = archive_path.parent / "private/ACTIVE_SOURCE_REVISION.json"
        if load_json(archived_pointer) != parent_pointer or sha(archived_pointer) != revision.get("prior_active_pointer_sha256"):
            raise ValueError("Archived prior active pointer does not match the revision chain")
    else:
        prior_source = base["source_sha256"]
    if revision["prior_source_sha256"] != prior_source:
        raise ValueError("Prior source snapshot does not match its immutable predecessor")
    return revision, chain + [{"revision_id": revision["revision_id"], **pointer}]


def append_source_revision(root, code_dir, source_hashes, review_path, disposition_path, instrument_path, archive_manifest_path):
    """Append source_revision_002 without rewriting the 001 record or inputs.

    Only the active-head pointer is advanced; its exact old bytes were already
    archived. This function cannot freeze, dispatch, or draw any new sample.
    """
    root, code_dir = root.resolve(), code_dir.resolve()
    ensure_no_execution(root)
    base = verify_baseline_private(root)
    pointer_path = root / "ACTIVE_SOURCE_REVISION.json"
    prior_pointer_sha = sha(pointer_path)
    pointer = load_json(pointer_path)
    parent, _ = verify_revision_chain(root, pointer, base)
    if parent.get("revision_id") != "source_revision_001":
        raise ValueError("This append operation requires the exact revision 001 head")
    archive_manifest_path = archive_manifest_path.resolve()
    if not archive_manifest_path.is_relative_to(root):
        raise ValueError("Archive must belong to this study")
    archive = load_json(archive_manifest_path)
    verify_hash_files(archive_manifest_path.parent, archive["file_sha256"])
    if archive.get("source_revision_sha256") != pointer["revision_sha256"] or archive.get("source_sha256") != parent["source_sha256"]:
        raise ValueError("Archive does not bind current revision 001")
    if archive.get("active_pointer_sha256") != prior_pointer_sha or sha(archive_manifest_path.parent / "private/ACTIVE_SOURCE_REVISION.json") != prior_pointer_sha:
        raise ValueError("Exact prior active pointer was not archived")
    review = load_json(review_path)
    snapshot = review.get("reviewed_snapshot", {})
    if (review.get("verdict") != "revise" or snapshot.get("source_sha256") != parent["source_sha256"]
            or snapshot.get("source_revision_sha256") != pointer["revision_sha256"]
            or snapshot.get("prepared_manifest_sha256") != sha(root / "PREPARATION_MANIFEST.json")):
        raise ValueError("Rereview is not bound to the current immutable parent revision")
    review_issues = {item["id"] for item in review.get("remaining_required_findings", [])}
    if review_issues != {"RR1", "RR2"}:
        raise ValueError("Revision 002 requires the actual RR1/RR2 rereview")
    required_issues = REQUIRED_ISSUES | review_issues
    disposition = load_json(disposition_path)
    addressed = set(disposition.get("addressed_issue_ids", []))
    carried = set(disposition.get("carried_forward_resolved_issue_ids", []))
    if not required_issues.issubset(addressed | carried) or "C2" not in disposition.get("addressed_recommendation_ids", []):
        raise ValueError("Revision disposition must address RR1/RR2/C2 and retain R1-R6")
    check = load_json(instrument_path)
    if check.get("status") != "all_prereader_revision_checks_passed" or type(check.get("actual_reader_calls")) is not int or check["actual_reader_calls"] != 0:
        raise ValueError("Revision instrument checks are not complete")
    for relative, expected in source_hashes.items():
        if sha(code_dir / relative) != expected:
            raise ValueError("Source changed while registering revision")
    bound = {}
    for path in (review_path, disposition_path, instrument_path, archive_manifest_path,
                 root / "independent_rereview/DIAGNOSTICS.json", root / "independent_rereview/receipt.json",
                 root / "revisions/revision_002/PAYLOAD_PRESERVATION.json", root / "revisions/revision_002/SOURCE_DIFF.patch"):
        resolved = path.resolve()
        if not resolved.is_relative_to(root):
            raise ValueError("Revision evidence belongs in this study's private directory")
        bound[str(resolved.relative_to(root))] = sha(resolved)
    revision = {
        "schema": "natural-report-source-revision-v2", "revision_id": "source_revision_002",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "source_revised_not_frozen_pending_independent_rereview",
        "base_preparation_manifest_sha256": sha(root / "PREPARATION_MANIFEST.json"),
        "original_registration_sha256": sha(root / "PREREGISTRATION_DRAFT.json"),
        "parent_source_revision": pointer, "prior_active_pointer_sha256": prior_pointer_sha,
        "source_archive_manifest_path": str(archive_manifest_path.relative_to(root)),
        "prior_source_sha256": parent["source_sha256"], "source_sha256": source_hashes,
        "evidence_file_sha256": bound, "protected_private_file_sha256": base["private_file_sha256"],
        "addressed_issue_ids": sorted(addressed), "carried_forward_resolved_issue_ids": sorted(carried),
        "addressed_recommendation_ids": ["C2"], "required_review_issue_ids": sorted(required_issues),
        "reader_contract_changed": False, "payloads_resampled": False,
        "actual_reader_calls": 0, "formal_freeze_created": False,
        "source_identity": "Implementation boundary and evidence-binding corrections; no new reader data or changed generation law",
    }
    path = root / "SOURCE_REVISION_002.json"
    write_new(path, revision)
    new_pointer = {"revision_path": path.name, "revision_sha256": sha(path)}
    verify_revision_chain(root, new_pointer, base)
    if sha(pointer_path) != prior_pointer_sha:
        raise ValueError("Active pointer changed while registering revision; refusing to advance it")
    write_new(root / "revisions/revision_002/POINTER_TRANSITION.json", {
        "created_utc": datetime.now(timezone.utc).isoformat(), "previous_pointer": pointer,
        "previous_pointer_sha256": prior_pointer_sha, "new_pointer": new_pointer,
        "scope": "Mutable head advanced; all referenced source revision records remain append-only"})
    pending = root / "ACTIVE_SOURCE_REVISION.pending.json"
    write_new(pending, new_pointer)
    pending.replace(pointer_path)
    return revision


def verify_preparation(root, code_dir):
    root, code_dir = root.resolve(), code_dir.resolve()
    base = verify_baseline_private(root)
    pointer_path = root / "ACTIVE_SOURCE_REVISION.json"
    revision = None
    pointer = None
    chain = []
    if pointer_path.exists():
        pointer = load_json(pointer_path)
        revision, chain = verify_revision_chain(root, pointer, base)
        archive = root / "versions/pre_review_v1"
        for name in ("ARCHIVE_MANIFEST.json", "DEPENDENCY_ARCHIVE_MANIFEST.json"):
            verify_hash_files(archive, load_json(archive / name)["file_sha256"])
        source_hashes = revision["source_sha256"]
    else:
        source_hashes = base["source_sha256"]
    for relative, expected in source_hashes.items():
        path = (code_dir / relative).resolve()
        if not path.is_file() or sha(path) != expected:
            raise ValueError(f"Current source hash mismatch: {relative}")
    return {"base": base, "revision": revision, "pointer": pointer, "source_sha256": source_hashes,
            "audit": {"status": "passed", "source_files": len(source_hashes),
                "private_files": len(base["private_file_sha256"]),
                "source_revision": revision["revision_id"] if revision else "original_pre_review_v1",
                "source_revision_sha256": pointer["revision_sha256"] if pointer else None,
                "source_revision_chain": chain,
                "original_preparation_manifest_preserved": True}}


def validate_final_review(root, path, binding):
    review = load_json(path)
    if review.get("verdict") != "pass":
        raise ValueError("Formal freeze requires a new independent review with verdict=pass")
    snapshot = review.get("reviewed_snapshot", {})
    if snapshot.get("source_sha256") != binding["source_sha256"]:
        raise ValueError("Final review is not bound to the current source snapshot")
    pointer = binding["pointer"]
    if pointer is None or snapshot.get("source_revision_sha256") != pointer["revision_sha256"]:
        raise ValueError("Final review does not bind the explicit source revision")
    if snapshot.get("prepared_manifest_sha256") != sha(root / "PREPARATION_MANIFEST.json"):
        raise ValueError("Final review does not bind the preserved payload manifest")
    required = set((binding.get("revision") or {}).get("required_review_issue_ids", REQUIRED_ISSUES))
    if not required.issubset(set(review.get("resolved_issue_ids", []))):
        raise ValueError("Final review must explicitly resolve " + ",".join(sorted(required)))
    parse_iso_timestamp(review.get("created_utc"))
    return review


def create_formal_freeze(root, code_dir, final_review_path):
    root = root.resolve()
    ensure_no_execution(root)
    binding = verify_preparation(root, code_dir)
    final_review_path = final_review_path.resolve()
    if not final_review_path.is_relative_to(root):
        raise ValueError("Final review must be preserved inside this study's private directory")
    review = validate_final_review(root, final_review_path, binding)
    now = datetime.now(timezone.utc)
    if parse_iso_timestamp(review["created_utc"]) > now:
        raise ValueError("Final review timestamp is in the future")
    freeze = {**binding["base"], "status": "frozen_not_executed", "source_sha256": binding["source_sha256"],
        "frozen_utc": now.isoformat(), "prepared_manifest_sha256": sha(root / "PREPARATION_MANIFEST.json"),
        "original_registration_sha256": sha(root / "PREREGISTRATION_DRAFT.json"),
        "active_source_revision": binding["pointer"],
        "final_review_path": str(final_review_path.relative_to(root)), "final_review_sha256": sha(final_review_path),
        "final_review_verdict": "pass", "actual_readers": 0,
        "evidence_limit": "Version hashes and parent-observed execution records do not authenticate provider internals or unseen file access"}
    write_new(root / "FREEZE.json", freeze)
    return freeze


def verify_formal_freeze(root, code_dir):
    binding = verify_preparation(root, code_dir)
    freeze = load_json(root / "FREEZE.json")
    if freeze.get("source_sha256") != binding["source_sha256"]:
        raise ValueError("Frozen source set differs from the active source revision")
    if freeze.get("private_file_sha256") != binding["base"]["private_file_sha256"]:
        raise ValueError("Frozen private payload set changed")
    if freeze.get("prepared_manifest_sha256") != sha(root / "PREPARATION_MANIFEST.json"):
        raise ValueError("Formal freeze does not match the original preparation manifest")
    if freeze.get("original_registration_sha256") != sha(root / "PREREGISTRATION_DRAFT.json"):
        raise ValueError("Formal freeze does not match the original registration")
    if freeze.get("active_source_revision") != binding["pointer"]:
        raise ValueError("Formal freeze revision chain mismatch")
    review_path = within(root, freeze.get("final_review_path"))
    if sha(review_path) != freeze.get("final_review_sha256"):
        raise ValueError("Frozen final review changed")
    review = validate_final_review(root, review_path, binding)
    if parse_iso_timestamp(freeze.get("frozen_utc")) < parse_iso_timestamp(review["created_utc"]):
        raise ValueError("Formal freeze predates its passing review")
    return {**binding["audit"], "formal_review_chain_verified": True,
            "final_review_sha256": freeze["final_review_sha256"]}
