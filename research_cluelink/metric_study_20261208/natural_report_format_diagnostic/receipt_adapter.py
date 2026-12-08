"""Post hoc, lossless receipt-manifest compatibility diagnostic.

This is NOT part of the frozen primary experiment. It never changes a reader
file, a probability, a dispatch, or the frozen evidence validator. Two explicit
path-and-SHA256 encodings, observed during the development transport audit, can
be projected to the string-list form required by that validator. Every stated
hash is checked and all other receipt semantics are preserved exactly.
"""
from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path
import re
import sys

FROZEN_CODE = Path(__file__).resolve().parent.parent / "natural_report_validation"
if str(FROZEN_CODE) not in sys.path:
    sys.path.insert(0, str(FROZEN_CODE))
from report_io import strict_loads

READABLE_FILES = ("TASK.md", "INPUT.json", "OUTPUT_SCHEMA.json")


class ManifestAdapterError(ValueError):
    pass


def digest(data):
    return hashlib.sha256(data).hexdigest()


def exact_json(value):
    """Serialize strict JSON without rounding any unrelated decimal token."""
    if value is None:
        return "null"
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) is int:
        return str(value)
    if type(value) is Decimal:
        if not value.is_finite():
            raise ManifestAdapterError("nonfinite_decimal")
        token = str(value)
        # The frozen parser distinguishes JSON int from float/exponent tokens.
        # Decimal('0e0') renders as '0'; preserve its Decimal token class.
        if not any(marker in token for marker in (".", "e", "E")):
            token += "e0"
        return token
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ",".join(exact_json(item) for item in value) + "]"
    if isinstance(value, dict) and all(isinstance(k, str) for k in value):
        return "{" + ",".join(exact_json(k) + ":" + exact_json(v)
                                for k, v in value.items()) + "}"
    raise ManifestAdapterError("unexpected_json_type")


def same_typed_json(left, right):
    """Equality preserving strict-parser types, including Decimal exponents."""
    if type(left) is not type(right):
        return False
    if type(left) is Decimal:
        return left.as_tuple() == right.as_tuple()
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            same_typed_json(left[key], right[key]) for key in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(
            same_typed_json(a, b) for a, b in zip(left, right))
    return left == right


def normalize_receipt(raw_bytes, reader_directory):
    """Return diagnostic bytes and an audit record, or reject the adaptation.

    The unchanged string-list form is left to the original validator. For either
    richer form the projection is accepted only for exactly the three allowed
    task files, with distinct resolved paths and correct explicit SHA256 values.
    Raw snapshots and hashes must still be bound by the original audit caller.
    """
    receipt = strict_loads(raw_bytes.decode("utf-8"))
    if not isinstance(receipt, dict):
        raise ManifestAdapterError("receipt_not_object")
    reported = receipt.get("files_read")
    audit = {"raw_receipt_sha256": digest(raw_bytes), "changed": False,
             "diagnostic_only": True, "source_format": "unrecognized"}
    if isinstance(reported, list) and all(isinstance(x, str) for x in reported):
        audit["source_format"] = "original_string_list"
        return raw_bytes, audit
    if isinstance(reported, dict) and reported:
        entries = list(reported.items())
        audit["source_format"] = "path_to_sha256_map"
    elif isinstance(reported, list) and reported and all(
        isinstance(x, dict) and set(x) == {"path", "sha256"} for x in reported
    ):
        entries = [(item["path"], item["sha256"]) for item in reported]
        audit["source_format"] = "path_sha256_object_list"
    else:
        raise ManifestAdapterError("unsupported_files_read_shape")
    folder = Path(reader_directory).resolve()
    allowed = {(folder / name).resolve() for name in READABLE_FILES}
    resolved_paths, normalized, verified = set(), [], []
    for name, expected in entries:
        if not isinstance(name, str) or not name:
            raise ManifestAdapterError("non_string_or_empty_path")
        if not isinstance(expected, str) or not re.fullmatch("[0-9a-f]{64}", expected):
            raise ManifestAdapterError("invalid_explicit_sha256")
        candidate = Path(name)
        path = (candidate if candidate.is_absolute() else folder / candidate).resolve()
        if path not in allowed:
            raise ManifestAdapterError("forbidden_task_file")
        if path in resolved_paths:
            raise ManifestAdapterError("duplicate_resolved_task_file")
        if digest(path.read_bytes()) != expected:
            raise ManifestAdapterError("stated_file_hash_mismatch")
        resolved_paths.add(path)
        normalized.append(name)
        verified.append({"path_as_reported": name, "sha256": expected})
    if resolved_paths != allowed:
        raise ManifestAdapterError("missing_required_task_file")
    projected = dict(receipt)
    projected["files_read"] = normalized
    adapted = exact_json(projected).encode("utf-8")
    reparsed = strict_loads(adapted.decode("utf-8"))
    if not same_typed_json(reparsed, projected):
        raise ManifestAdapterError("serialization_semantics_changed")
    if not same_typed_json(
        {k: v for k, v in reparsed.items() if k != "files_read"},
        {k: v for k, v in receipt.items() if k != "files_read"}
    ):
        raise ManifestAdapterError("unrelated_field_changed")
    audit.update(changed=True, adapted_receipt_sha256=digest(adapted),
                 verified_manifest_entries=verified,
                 transformation="files_read path/hash representation projected to path list only",
                 original_data_modified=False, access_independently_verified=False)
    return adapted, audit
