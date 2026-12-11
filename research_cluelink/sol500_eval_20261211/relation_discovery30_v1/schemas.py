"""JSON Schema for syntax and explicit graph references; no truth-based gates."""
from copy import deepcopy

TEXT = {"type": "string"}
ID_LIST = {"type": "array", "items": TEXT, "uniqueItems": True}
EVIDENCE = {"type": "array", "items": {"type": "object", "required": ["record_id", "quote"], "properties": {"record_id": TEXT, "quote": TEXT}, "additionalProperties": False}}
VALUE = {"type": ["string", "number", "array", "object", "null"]}

def obj(properties, required=None):
    return {"type": "object", "properties": properties, "required": list(properties) if required is None else required, "additionalProperties": False}

def rows(properties, required=None):
    return {"type": "array", "items": obj(properties, required)}

GRAPH = obj({
    "target_id": TEXT,
    "relations": rows({"id": {"type": "string", "pattern": "^R[0-9]+$"}, "source_id": TEXT, "relation": TEXT, "time_scope": TEXT, "direction": TEXT, "evidence": EVIDENCE, "alternatives": {"type": "array", "items": TEXT}}, ["id", "source_id", "relation", "time_scope", "direction", "evidence"]),
    "source_facts": rows({"id": {"type": "string", "pattern": "^F[0-9]+$"}, "subject_id": TEXT, "feature": TEXT, "time_scope": TEXT, "evidence": EVIDENCE}),
    "clues": rows({"id": {"type": "string", "pattern": "^C[0-9]+$"}, "relation_ids": ID_LIST, "fact_ids": ID_LIST, "interpretation": TEXT, "type_ids": ID_LIST, "alternatives": {"type": "array", "items": TEXT}}, ["id", "relation_ids", "fact_ids", "interpretation", "type_ids"]),
    "candidates": rows({"id": {"type": "string", "pattern": "^K[0-9]+$"}, "field": TEXT, "value": VALUE, "confidence": {"type": "number", "minimum": 0, "maximum": 1}, "clue_ids": ID_LIST, "rationale": TEXT}),
    "type_applications": rows({"type_id": TEXT, "status": {"enum": ["applied", "not_applicable", "uncertain"]}, "relation_ids": ID_LIST, "fact_ids": ID_LIST, "clue_ids": ID_LIST, "candidate_ids": ID_LIST, "reason": TEXT}),
    "no_candidate_reason": TEXT
}, ["target_id", "relations", "source_facts", "clues", "candidates", "type_applications"])

PATCH = obj({"value": VALUE, "confidence": {"type": "number", "minimum": 0, "maximum": 1}, "change": {"enum": ["add", "correct", "narrow", "broaden", "withdraw", "confidence"]}, "reason": TEXT, "evidence": EVIDENCE, "used_candidate_ids": ID_LIST, "counterevidence": obj({"kind": {"enum": ["contradiction", "wrong_subject", "time_conflict"]}, "old_value": VALUE, "explanation": TEXT, "evidence": EVIDENCE})}, ["value", "confidence", "change", "reason", "evidence", "used_candidate_ids"])
FINAL = obj({"target_id": TEXT, "patches": {"type": "object", "additionalProperties": PATCH}, "used_candidate_ids": ID_LIST, "rejected_candidates": rows({"candidate_id": TEXT, "reason": TEXT})})
SINGLE = deepcopy(GRAPH)
SINGLE["properties"].update(FINAL["properties"])
SINGLE["required"] += ["patches", "used_candidate_ids", "rejected_candidates"]
CASE = obj({"target_id": TEXT, "relation_ids": ID_LIST, "fact_ids": ID_LIST, "clue_ids": ID_LIST, "candidate_ids": ID_LIST})
TYPE = obj({"id": {"type": "string", "pattern": "^T[0-9]{4,}$"}, "name": TEXT, "relation_condition": TEXT, "source_feature_pattern": TEXT, "target_fields": ID_LIST, "interpretation": TEXT, "boundaries": {"type": "array", "items": TEXT}, "distinguishes_from": {"type": "array", "items": TEXT}, "evidence_cases": {"type": "array", "items": CASE, "minItems": 1}})
INDUCE = obj({"types": {"type": "array", "items": TYPE}, "seen_target_ids": ID_LIST, "change_log": rows({"action": {"enum": ["add", "retain", "revise", "merge", "split", "reject", "retire"]}, "from_ids": ID_LIST, "to_ids": ID_LIST, "reason": TEXT}), "rejected_patterns": rows({"description": TEXT, "reason": TEXT, "case_target_ids": ID_LIST})})
SCHEMAS = {"graph": GRAPH, "final": FINAL, "single": SINGLE, "induce": INDUCE}
