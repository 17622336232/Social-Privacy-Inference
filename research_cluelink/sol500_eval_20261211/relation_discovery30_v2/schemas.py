"""Only structure and provenance are encoded here. No field-specific rules."""

TEXT = {"type": "string"}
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
RELATIONS = rows({"id": ident("R"), "source_id": TEXT, "relation": TEXT,
                  "time_scope": TEXT, "direction": TEXT, "evidence": TRACE,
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
             "counterevidence": COUNTER}, optional=("counterevidence",))


def prep(nodes):
    return obj({"target_id": TEXT, **nodes, "no_candidate_reason": TEXT},
               optional=("no_candidate_reason",))


def final(nodes):
    return obj({"target_id": TEXT, "additions": obj(nodes, optional=nodes),
                "patches": {"type": "object", "additionalProperties": PATCH},
                "used_candidate_ids": IDS,
                "rejected_candidates": rows({"candidate_id": TEXT, "reason": TEXT})},
               optional=("additions",))


SCHEMAS = {"prep_relation": prep(RELATION_ROWS), "final_relation": final(RELATION_ROWS),
           "prep_generic": prep(GENERIC_ROWS), "final_generic": final(GENERIC_ROWS)}
