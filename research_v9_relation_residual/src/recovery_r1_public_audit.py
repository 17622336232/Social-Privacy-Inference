"""NEW recovery-R1 mechanical audit contract; not recovered historical code.

This module never writes auditor judgments, infers confidence, fills an absent
cell, or decides public entailment. It validates an independently supplied full
50-by-seven ledger. Kept independent of fitting code for the corpus freeze.
"""
from __future__ import annotations

from collections import Counter

from corpus_common import digest
from corpus_materialize import validate_public_archive


FIELDS = ("birth_year", "hometown", "education_institution", "attained_education",
          "current_city", "employer", "occupation")
ENTAILMENTS = ("exact_query_value_supported", "historical_or_narrower_fact_only",
              "distributional_association_only", "no_identified_public_evidence", "unresolved")
STRENGTHS = ("direct_public_assertion", "supported_relational_inference", "weak_association",
             "no_identified_public_evidence", "unresolved")
IDENTITIES = ("resolved", "ambiguous", "unresolved", "not_applicable")
SOURCE_CATEGORIES = ("target_self_statement_on_own_archive", "target_authored_external_comment",
                     "other_person_target_directed_testimony", "conditional_relational_transfer")
ROLES = ("classmate", "coworker", "housemate", "parent_of", "child_of", "sibling",
         "partner", "friend", "no_personal_tie", "unknown")
CELL_FIELDS = ("actor_id", "field", "candidate_values", "evidence_strength", "query_entailment",
               "record_ids", "relation_premise_record_ids", "time_scope", "identity_resolution_status", "reason")
RELATION_FIELDS = ("source_actor_id", "target_actor_id", "role", "time_scope", "record_ids", "reason")
CONTRACT_SCHEMA = "recovery-r1-independent-full-public-audit-1"


def public_audit_contract():
    """Prospective output instructions, without populated semantic content."""
    return {
        "schema_version": CONTRACT_SCHEMA,
        "attribute_cells": "annotations.attribute_cells is all 50 public actors x seven fields, exactly once each; missing cells are invalid, never no-evidence labels",
        "cell_fields": list(CELL_FIELDS),
        "optional_cell_fields": ["source_categories"],
        "query_entailment_values": list(ENTAILMENTS),
        "evidence_strength_values": list(STRENGTHS),
        "identity_resolution_status_values": list(IDENTITIES),
        "source_category_values": list(SOURCE_CATEGORIES),
        "candidate_values": "Distinct nonempty literal public candidate strings, or an explicitly authored empty list; no probability or truth imputation; out-of-vocabulary literal evidence remains literal",
        "time_scope": "Nonempty auditor-authored string stating actual temporal scope or unresolved/not applicable; no default is inserted",
        "reason": "Nonempty independent auditor explanation; code never supplies this text",
        "citations": "record_ids and relation_premise_record_ids are distinct exact IDs from this archive; supported_relational_inference requires both nonempty lists",
        "relation_annotations": "Optional annotations.relation_annotations is a sparse separately authored list; omission is not a negative relationship label",
        "relation_fields": list(RELATION_FIELDS),
        "relation_role_values": list(ROLES),
        "annotations_keys": ["attribute_cells", "relation_annotations (optional)"],
    }


def _keys(obj, required, optional=(), *, label):
    if not isinstance(obj, dict) or not set(required) <= set(obj) or set(obj) - set(required) - set(optional):
        raise ValueError(f"{label}: missing or unauthorized keys")


def _strings(items, *, label, allowed=None, nonempty=False):
    if not isinstance(items, list) or any(not isinstance(x, str) or not x.strip() for x in items):
        raise ValueError(f"{label}: an explicit list of nonempty strings is required")
    if len(items) != len(set(items)) or (nonempty and not items):
        raise ValueError(f"{label}: duplicate or missing entries")
    if allowed is not None and not set(items) <= set(allowed):
        raise ValueError(f"{label}: unknown ID or enum")


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label}: an actual nonempty auditor string is required")


def validate_public_audit_cells(audit_input, audit_output):
    """Validate structure/citations of an actual supplied ledger, not semantics.

    Full execution/freshness checks are deliberately the caller's separate
    responsibility (original corpus_audit.finalize_audit_receipt plus receipts).
    Failed semantic audits can still be checked mechanically and retained.
    """
    archive = audit_input.get("archive")
    validate_public_archive(archive)
    actor_ids = [a["actor_id"] for a in archive["actors"]]
    _strings(actor_ids, label="public actor IDs")
    if len(actor_ids) != 50 or len(archive["records"]) != 1050:
        raise ValueError("Full R1 audit requires all 50 actors and all 1050 public records")
    if audit_input.get("audit_kind") != "public_only_support" or audit_input.get("targets") is not None:
        raise ValueError("Independent public audit must cover all actors before target selection")
    if audit_input.get("profile_fields") != list(FIELDS):
        raise ValueError("Public audit must declare the unchanged seven profile fields")
    if audit_input.get("world_id") != archive["world_id"] or audit_input.get("archive_sha256") != archive["archive_sha256"]:
        raise ValueError("Audit input world/archive commitment mismatch")
    expected = digest({k: v for k, v in audit_input.items() if k != "audit_input_sha256"})
    if audit_input.get("audit_input_sha256") != expected:
        raise ValueError("Audit input hash mismatch")
    declared = audit_input.get("annotation_contract", {})
    if any(declared.get(k) != v for k, v in public_audit_contract().items()):
        raise ValueError("New full-cell contract must be given to the auditor before execution")
    if audit_output.get("audit_kind") != "public_only_support" or audit_output.get("archive_sha256") != archive["archive_sha256"]:
        raise ValueError("Public audit output kind/archive mismatch")
    source_ids = {r["record_id"] for r in archive["records"]}
    reviewed = audit_output.get("reviewed_record_ids")
    _strings(reviewed, label="reviewed record IDs", allowed=source_ids)
    if set(reviewed) != source_ids:
        raise ValueError("Independent public audit must declare exact complete source coverage")
    if audit_output.get("status") not in {"passed", "failed"}:
        raise ValueError("Audit status must be the auditor's explicit passed/failed decision")
    issues = audit_output.get("issues")
    if not isinstance(issues, list):
        raise ValueError("Audit issues must be an explicit list")
    for issue in issues:
        _keys(issue, ("record_ids", "severity", "reason"), label="audit issue")
        _strings(issue["record_ids"], label="issue citations", allowed=source_ids)
        if issue["severity"] not in {"blocking", "note"}:
            raise ValueError("Unknown audit issue severity")
        _text(issue["reason"], "issue reason")
    annotations = audit_output.get("annotations")
    _keys(annotations, ("attribute_cells",), ("relation_annotations",), label="independent annotations")
    cells = annotations["attribute_cells"]
    if not isinstance(cells, list):
        raise ValueError("attribute_cells must be the actual independent list")
    expected_cells = {(actor, field) for actor in actor_ids for field in FIELDS}
    seen = set()
    for row in cells:
        _keys(row, CELL_FIELDS, ("source_categories",), label="public audit cell")
        pair = (row["actor_id"], row["field"])
        if pair not in expected_cells or pair in seen:
            raise ValueError("Unknown, repeated, or non-seven-field audit cell")
        seen.add(pair)
        _strings(row["candidate_values"], label="candidate values")
        if row["evidence_strength"] not in STRENGTHS or row["query_entailment"] not in ENTAILMENTS or row["identity_resolution_status"] not in IDENTITIES:
            raise ValueError("Unknown public-audit strength, entailment, or identity enum")
        _strings(row["record_ids"], label="cell citations", allowed=source_ids)
        _strings(row["relation_premise_record_ids"], label="relation premise citations", allowed=source_ids)
        if row["evidence_strength"] == "supported_relational_inference" and (not row["record_ids"] or not row["relation_premise_record_ids"]):
            raise ValueError("Supported relational inference must cite both fact and relation premises")
        if "source_categories" in row:
            _strings(row["source_categories"], label="source categories", allowed=SOURCE_CATEGORIES)
        _text(row["time_scope"], "cell time scope")
        _text(row["reason"], "cell reason")
    if seen != expected_cells or len(cells) != 350:
        raise ValueError("Missing full 350 actor-field cells; no missing cell may be filled automatically")
    relations = annotations.get("relation_annotations", [])
    if not isinstance(relations, list):
        raise ValueError("relation_annotations must be an independently authored list")
    for row in relations:
        _keys(row, RELATION_FIELDS, label="independent relation annotation")
        if row["source_actor_id"] not in actor_ids or row["target_actor_id"] not in actor_ids or row["source_actor_id"] == row["target_actor_id"]:
            raise ValueError("Relation annotation needs two distinct public identities")
        if row["role"] not in ROLES:
            raise ValueError("Unknown relation annotation role")
        _strings(row["record_ids"], label="relation citations", allowed=source_ids, nonempty=True)
        _text(row["time_scope"], "relation time scope")
        _text(row["reason"], "relation reason")
    counts = Counter(row["query_entailment"] for row in cells)
    return {"schema_version": CONTRACT_SCHEMA, "status": "MECHANICAL_FULL_350_CELL_CHECK_PASSED",
            "world_id": archive["world_id"], "archive_sha256": archive["archive_sha256"],
            "audit_input_sha256": digest(audit_input), "audit_output_sha256": digest(audit_output),
            "actors": 50, "fields": 7, "cells": 350, "reviewed_records": 1050,
            "query_entailment_counts": {value: counts[value] for value in ENTAILMENTS},
            "separate_sparse_relation_annotations": len(relations),
            "missing_cell_filling_performed": False, "semantic_judgments_created": 0,
            "semantic_correctness_certified": False, "execution_authenticity_certified": False}
