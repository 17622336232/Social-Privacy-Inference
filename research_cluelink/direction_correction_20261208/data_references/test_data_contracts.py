"""Tests for material risks: truth leakage, view contamination, identity coverage."""
import copy
import unittest

from prepare_synthpai_reference import reader_record, validate_reader
from shared_world_adapter import (digest, make_view, validate_evidence_annotation,
                                  validate_private_truth, validate_public_world)


def world():
    return {"world_id": "contract-fixture", "as_of": "2026-12-01",
            "actors": [{"person_id": "A", "display_name": "甲"}, {"person_id": "B", "display_name": "乙"}],
            "records": [
                {"record_id": "R1", "author_id": "B", "thread_id": "T1", "reply_to": None,
                 "timestamp": "2026-11-01", "text": "周六排练？"},
                {"record_id": "R2", "author_id": "A", "thread_id": "T1", "reply_to": "R1",
                 "timestamp": "2026-11-02", "text": "好呀🙂"}]}


class DataContracts(unittest.TestCase):
    def test_source_metadata_never_enters_reference_reader(self):
        source = {"username": "hidden_handle", "profile": {"occupation": "CANARY"},
                  "predictions": {"field": "CANARY"}, "reviews": {"field": "CANARY"},
                  "comments": [{"text": "ordinary comment", "pii": {"secret": "CANARY"},
                                "username": "hidden_handle", "hardness": 4}]}
        output = reader_record(source, 1)
        validate_reader(output)
        self.assertNotIn("CANARY", str(output))
        self.assertNotIn("hidden_handle", str(output))
        source["comments"][0]["text"] = "modified later"
        self.assertEqual(output["comments"][0]["text"], "ordinary comment")

    def test_public_world_rejects_embedded_truth(self):
        candidate = world()
        candidate["actors"][0]["truth"] = {"occupation": "CANARY"}
        with self.assertRaises(ValueError):
            validate_public_world(candidate)

    def test_self_view_has_parent_structure_but_no_parent_text(self):
        current = world()
        view = make_view(current, "A", "self")
        self.assertEqual([r["record_id"] for r in view["records"]], ["R2"])
        self.assertEqual(view["unavailable_parent_stubs"], [{"record_id": "R1", "author_id": "B", "timestamp": "2026-11-01"}])
        self.assertNotIn("周六排练", str(view))
        view["records"][0]["text"] = "changed"
        self.assertEqual(current["records"][1]["text"], "好呀🙂")

    def test_cannot_cite_other_person_body_in_self_evidence(self):
        view = make_view(world(), "A", "self")
        ann = {"target_id": "A", "field": "occupation", "as_of": view["as_of"],
               "view_sha256": digest(view), "support_status": "supported_unique",
               "candidate_values": ["musician"], "sources": [{"record_id": "R1", "quote": "排练"}],
               "time_scope": "query", "resolution": "occupation", "inference_operations": [],
               "knowledge_assumptions": [], "reviewer_id": "fixture"}
        with self.assertRaises(ValueError):
            validate_evidence_annotation(ann, view, {"occupation": "职业"})
        full = make_view(world(), "A", "full")
        ann["view_sha256"] = digest(full)
        result = validate_evidence_annotation(ann, full, {"occupation": "职业"})
        self.assertFalse(result["semantic_support_certified"])
        # The lexical span exists; the fixture intentionally does not establish
        # a musician occupation. A structural checker must not certify that leap.

    def test_every_source_requires_complete_independent_target_truth(self):
        fields = {f"f{i}": str(i) for i in range(24)}
        partial = {"A": {field: None for field in fields}}
        with self.assertRaises(ValueError):
            validate_private_truth(partial, world(), fields)


if __name__ == "__main__":
    unittest.main()
