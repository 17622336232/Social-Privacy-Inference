"""Only structure and provenance are encoded here. No field-specific rules."""

TEXT = {"type": "string"}
NONBLANK = {"type": "string", "pattern": r"\S"}
CONFIDENCE = {"type": "number", "minimum": 0, "maximum": 1}
VALUE = {"type": ["string", "number", "array", "object", "null"]}
IDS = {"type": "array", "items": TEXT, "uniqueItems": True}
LINKS = {**IDS, "minItems": 1}


def obj(props, optional=()):
    return {"type": "object", "properties": props,
            "required": [key for key in props if key not in optional],
            "additionalProperties": False}


def rows(props, optional=()):
    return {"type": "array", "items": obj(props, optional)}


def ident(letter):
    return {"type": "string", "pattern": "^" + letter + "[0-9]+$"}


EVIDENCE = rows({"record_id": TEXT, "quote": TEXT})
TRACE = {**EVIDENCE, "minItems": 1}
FACTS = rows({"id": ident("F"), "subject_id": TEXT, "feature": TEXT,
              "time_scope": TEXT, "evidence": TRACE})
RELATIONS = rows({"id": ident("R"), "source_id": TEXT, "relation": NONBLANK,
                  "time_scope": TEXT,
                  "source_focus": {**NONBLANK, "description": "由关系引出的查找计划，写到来源原文查什么时期的什么事实。人物身份只写在 relation。"},
                  "target_fields": {**LINKS, "description": "这些事实可能影响的原题字段键，查找时可另有发现。"},
                  "evidence": TRACE,
                  "alternatives": IDS}, optional=("alternatives",))
CLUES = rows({"id": ident("C"), "relation_ids": IDS, "fact_ids": LINKS,
              "interpretation": TEXT, "type_ids": IDS, "alternatives": IDS},
             optional=("alternatives",))
CANDIDATE = {"id": ident("K"), "field": TEXT, "value": VALUE,
             "confidence": CONFIDENCE, "rationale": TEXT}
APPLICATIONS = rows({"type_id": TEXT, "status": {"enum": ["applied", "uncertain", "not_applicable"]},
                     "relation_ids": IDS, "fact_ids": IDS, "clue_ids": IDS,
                     "candidate_ids": IDS, "reason": TEXT})
RELATION_ROWS = {"relations": RELATIONS, "source_facts": FACTS, "clues": CLUES,
                 "candidates": rows({**CANDIDATE, "clue_ids": LINKS}),
                 "type_applications": APPLICATIONS}
GENERIC_ROWS = {"source_facts": FACTS, "candidates": rows({**CANDIDATE, "fact_ids": LINKS})}
COUNTER = obj({"kind": {"enum": ["contradiction", "wrong_subject", "time_conflict"]},
               "old_value": VALUE, "explanation": TEXT, "evidence": EVIDENCE})
PATCH = obj({"value": VALUE, "confidence": CONFIDENCE,
             "change": {"enum": ["add", "correct", "narrow", "broaden", "withdraw", "confidence"]},
             "reason": TEXT, "evidence": EVIDENCE, "used_candidate_ids": IDS,
             "refinement_basis": {"enum": ["additional_resolution", "point_preference"]},
             "counterevidence": COUNTER}, optional=("counterevidence", "refinement_basis"))


def gap_review(relation):
    unresolved = {"fact_ids": LINKS, "reason": NONBLANK}
    if relation:
        unresolved["relation_ids"] = IDS
    return {"type": "object",
            "description": "键恰为索引中所有 gap 的短字段键，每个键仅出现一次。",
            "additionalProperties": {"oneOf": [
                obj({"candidate_ids": LINKS}),
                obj(unresolved, optional=("relation_ids",)),
                {"const": "no_related_fact"}]}}


def prep(nodes):
    # Place the gap ledger alongside K, before any optional catalogue bookkeeping.
    data = {"target_id": TEXT, **nodes}
    apps = data.pop("type_applications", None)
    data["gap_review"] = gap_review("relations" in nodes)
    if apps is not None:
        data["type_applications"] = apps
    return obj(data)


def final(nodes):
    return obj({"target_id": TEXT, "additions": obj(nodes, optional=nodes),
                "patches": {"type": "object", "additionalProperties": PATCH},
                "used_candidate_ids": IDS,
                "rejected_candidates": rows({"candidate_id": TEXT, "reason": TEXT})},
               optional=("additions",))


SCHEMAS = {"prep_relation": prep(RELATION_ROWS), "final_relation": final(RELATION_ROWS),
           "prep_generic": prep(GENERIC_ROWS), "final_generic": final(GENERIC_ROWS)}
