"""Strict JSON and exact numeric objects for the frozen reader contract.

JSON decimal tokens are retained with Decimal. Internal test fixtures using
float are interpreted via str(float). No duplicate key or non-JSON constant is
silently accepted. These helpers never alter original reader bytes.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path


class ReportJSONError(ValueError):
    def __init__(self, kind, detail):
        self.kind = kind
        super().__init__(f"{kind}:{detail}")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ReportJSONError("duplicate_json_key", key)
        result[key] = value
    return result


def _forbidden_constant(value):
    raise ReportJSONError("non_json_numeric_constant", value)


def strict_loads(text):
    try:
        return json.loads(text, parse_float=Decimal, object_pairs_hook=_unique_object,
                          parse_constant=_forbidden_constant)
    except ReportJSONError:
        raise
    except json.JSONDecodeError as exc:
        raise ReportJSONError("invalid_json_syntax", str(exc)) from exc
    except ValueError as exc:
        raise ReportJSONError("invalid_json_numeric_token", str(exc)) from exc


def load_json(path):
    return strict_loads(Path(path).read_text())


def parse_iso_timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", value
    ):
        raise ValueError("An ISO-8601 date-time with seconds and timezone is required")
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Timestamp must identify a timezone")
    return stamp.astimezone(timezone.utc)


def rational(value):
    if type(value) is Fraction:
        return value
    if type(value) is int:
        return Fraction(value)
    if type(value) in (float, Decimal):
        return Fraction(str(value))
    raise TypeError("A non-boolean numeric probability is required")


def is_probability(value):
    if type(value) not in (int, float, Decimal, Fraction):
        return False
    if type(value) is Decimal and not value.is_finite():
        return False
    if type(value) is float and not math.isfinite(value):
        return False
    return 0 <= value <= 1


def safe(value):
    """Evaluator details retain exact numbers alongside display approximations."""
    if isinstance(value, Fraction):
        return {"exact_fraction": str(value), "display_float": float(value)}
    if isinstance(value, Decimal):
        return {"exact_decimal_token": str(value), "display_float": safe(float(value))}
    if isinstance(value, float) and not math.isfinite(value):
        return "undefined" if math.isnan(value) else "+infinity" if value > 0 else "-infinity"
    if isinstance(value, dict):
        return {key: safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [safe(item) for item in value]
    return value


def snapshot_transport_state(raw_bytes):
    """Completeness only; a complete but invalid report must not be replaced.

Duplicate keys, nonfinite tokens, wrong fields and missing rows are scientific
or schema failures in the first complete snapshot, not a license to elicit a
second semantic answer. Only missing bytes or JSON syntax failure is eligible
for the one predeclared transport continuation.
"""
    if raw_bytes is None:
        return {"state": "missing", "complete": False, "repair_eligible": True}
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return {"state": "invalid_utf8_transport", "complete": False, "repair_eligible": True}
    try:
        strict_loads(text)
    except ReportJSONError as exc:
        if exc.kind == "invalid_json_syntax":
            return {"state": "invalid_json_syntax_transport", "complete": False, "repair_eligible": True}
        return {"state": exc.kind, "complete": True, "repair_eligible": False}
    return {"state": "complete_json", "complete": True, "repair_eligible": False}
