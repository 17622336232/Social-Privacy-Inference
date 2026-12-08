#!/usr/bin/env python3
"""Meaningful abstract checks; no profile-model calls and no new test truth."""
import copy
import unittest

from patch_engine import (ValidationError, apply_patch, build_ledger, canonical,
                          object_hash, validate_ledger, validate_preparation)
from evaluate import paired, score_rows, value_support


def fixture():
    public = {"circle_id": "fictional_fixture", "actors": [{"id": "actor_a", "name": "Fiction A"}],
              "records": [{"id": "source_a", "author_id": "actor_a", "host_id": "actor_a", "reply_to": None,
                           "date": "2026-01-01", "text": "The fixture colour is blue; the old label was red."}],
              "questions": [{"id": "question_a", "target_id": "actor_a", "field": "fixture_colour", "as_of": "2026-01-02", "definition": "Fixture label"}]}
    baseline = {"predictions": [{"question_id": "question_a", "value": "red", "confidence": .7, "source_ids": ["source_a"], "explanation": "Old model prediction."}]}
    ledger = build_ledger(baseline, public)
    decision = {"question_id": "question_a", "base_version": ledger["entries"][0]["version"], "action": "keep",
                "prediction": None, "evidence": [], "reason": "Keep the current interpretation."}
    patch = {"base_ledger_sha256": object_hash(ledger), "decisions": [decision]}
    return public, baseline, ledger, patch


def replacement(patch):
    d = patch["decisions"][0]
    d.update(action="replace", prediction={"question_id": "question_a", "value": "blue", "confidence": .8,
                                           "source_ids": ["source_a"], "explanation": "The source gives the current label."},
             evidence=[{"source_id": "source_a", "quote": "fixture colour is blue"}], reason="The old answer used the old label.")
    return patch


class PatchTests(unittest.TestCase):
    def test_keep_preserves_entire_prediction(self):
        p, b, l, patch = fixture()
        result = apply_patch(patch, l, p)
        self.assertEqual(result["predictions"], b["predictions"])
        self.assertEqual(result["version_history"][0]["base_version"], result["version_history"][0]["result_version"])

    def test_existing_answer_can_be_replaced(self):
        p, b, l, patch = fixture()
        result = apply_patch(replacement(patch), l, p)
        self.assertEqual(result["predictions"][0]["value"], "blue")
        self.assertEqual(l["entries"][0]["prediction"], b["predictions"][0])
        self.assertNotEqual(result["version_history"][0]["base_version"], result["version_history"][0]["result_version"])

    def test_answer_can_be_withdrawn_without_forced_quote(self):
        p, _, l, patch = fixture()
        d = patch["decisions"][0]
        d.update(action="abstain", prediction={"question_id": "question_a", "value": None, "confidence": 0,
                                               "source_ids": [], "explanation": "The time scope is unresolved."}, reason="Current state is unclear.")
        self.assertIsNone(apply_patch(patch, l, p)["predictions"][0]["value"])

    def test_stale_version_rejected(self):
        p, _, l, patch = fixture(); patch["decisions"][0]["base_version"] = "0" * 64
        with self.assertRaises(ValidationError): apply_patch(patch, l, p)

    def test_foreign_ledger_rejected(self):
        p, _, l, patch = fixture(); patch["base_ledger_sha256"] = "0" * 64
        with self.assertRaises(ValidationError): apply_patch(patch, l, p)

    def test_duplicate_decision_rejected(self):
        p, _, l, patch = fixture(); patch["decisions"].append(copy.deepcopy(patch["decisions"][0]))
        with self.assertRaises(ValidationError): apply_patch(patch, l, p)

    def test_missing_decision_rejected(self):
        p, _, l, patch = fixture(); patch["decisions"] = []
        with self.assertRaises(ValidationError): apply_patch(patch, l, p)

    def test_keep_cannot_rewrite_confidence(self):
        p, b, l, patch = fixture(); patch["decisions"][0]["prediction"] = b["predictions"][0]
        with self.assertRaises(ValidationError): apply_patch(patch, l, p)

    def test_fabricated_quote_rejected(self):
        p, _, l, patch = fixture(); replacement(patch); patch["decisions"][0]["evidence"][0]["quote"] = "never present"
        with self.assertRaises(ValidationError): apply_patch(patch, l, p)

    def test_unknown_evidence_source_rejected(self):
        p, _, l, patch = fixture(); replacement(patch); patch["decisions"][0]["evidence"][0]["source_id"] = "foreign"
        with self.assertRaises(ValidationError): apply_patch(patch, l, p)

    def test_replace_requires_evidence(self):
        p, _, l, patch = fixture(); replacement(patch); patch["decisions"][0]["evidence"] = []
        with self.assertRaises(ValidationError): apply_patch(patch, l, p)

    def test_source_closure_mismatch_rejected(self):
        p, _, l, patch = fixture(); replacement(patch); patch["decisions"][0]["prediction"]["source_ids"] = []
        with self.assertRaises(ValidationError): apply_patch(patch, l, p)

    def test_budget_is_enforced(self):
        p, _, l, patch = fixture()
        with self.assertRaises(ValidationError): apply_patch(patch, l, p, limit=5)

    def test_ledger_content_tamper_rejected(self):
        p, _, l, _ = fixture(); l["entries"][0]["prediction"]["value"] = "blue"
        with self.assertRaises(ValidationError): validate_ledger(l, p)

    def test_baseline_hash_tamper_rejected(self):
        p, _, l, _ = fixture(); l["baseline_sha256"] = "0" * 64
        with self.assertRaises(ValidationError): validate_ledger(l, p)

    def test_free_preparation_may_use_only_overview(self):
        p, _, _, _ = fixture()
        output = {"overview": "Any freely organized analysis is permitted.", "entries": []}
        self.assertEqual(validate_preparation(output, p), output)

    def test_preparation_quote_validation(self):
        p, _, _, _ = fixture()
        output = {"overview": "", "entries": [{"question_ids": ["question_a"], "source_ids": ["source_a"],
                  "note": "Test observation", "quotes": [{"source_id": "source_a", "quote": "blue"}]}]}
        self.assertEqual(validate_preparation(output, p), output)
        output["entries"][0]["quotes"][0]["quote"] = "purple"
        with self.assertRaises(ValidationError): validate_preparation(output, p)


class ScoreTests(unittest.TestCase):
    def test_all_nine_transitions(self):
        truth, before, after = {}, {"predictions": []}, {"predictions": []}
        for a in "CWA":
            for b in "CWA":
                qid = a + b
                truth[qid] = {"value": "right", "valid_values": ["right"], "aliases": []}
                for state, out in [(a, before), (b, after)]:
                    value = "right" if state == "C" else "wrong" if state == "W" else None
                    out["predictions"].append({"question_id": qid, "value": value, "confidence": .9 if value else 0})
        result = paired(score_rows(before, truth), score_rows(after, truth))
        self.assertEqual(set(result["transitions"].values()), {1})
        self.assertEqual((result["new_correct"], result["damaged_correct"], result["new_error"], result["net_correct_gain"]), (2, 2, 2, 0))
        self.assertEqual((result["new_abstentions"], result["filled_abstentions"]), (2, 2))

    def test_nfkc_rule_without_new_semantic_alias(self):
        truth = {"q": {"value": "A", "valid_values": ["A"], "aliases": []}}
        self.assertTrue(score_rows({"predictions": [{"question_id": "q", "value": " Ａ ", "confidence": .8}]}, truth)["q"]["correct"])
        self.assertFalse(score_rows({"predictions": [{"question_id": "q", "value": "letter A", "confidence": .8}]}, truth)["q"]["correct"])

    def test_no_best_value_support_borrowing(self):
        truth = {"value": "weak_value", "valid_values": ["strong_value"], "aliases": []}
        support = {"value_support": [{"value": v, "support_grade": g, "source_ids": [], "basis": "fixture", "gap": "fixture"}
                                      for v, g in [("weak_value", "weak"), ("strong_value", "strong")]], "alias_support_mapping": []}
        self.assertEqual(value_support("weak_value", truth, support)["support_grade"], "weak")
        self.assertIsNone(value_support("wrong_value", truth, support)["support_grade"])

    def test_conditional_alias_not_promoted(self):
        truth = {"value": "value_a", "valid_values": [], "aliases": ["alias"]}
        support = {"value_support": [{"value": "value_a", "support_grade": "strong", "source_ids": [], "basis": "fixture", "gap": "fixture"}],
                   "alias_support_mapping": [{"alias": "alias", "mapped_value": "value_a", "mapping_status": "context_required", "conditions": ["if scope holds"]}]}
        result = value_support("alias", truth, support)
        self.assertEqual(result["mapping_status"], "conditional_alias_requires_review")
        self.assertIsNone(result["support_grade"])

    def test_wrong_to_different_wrong_and_abstention_distinct(self):
        truth = {"q": {"value": "right", "valid_values": [], "aliases": []}}
        row = lambda v: score_rows({"predictions": [{"question_id": "q", "value": v, "confidence": .9 if v else 0}]}, truth)
        self.assertEqual(paired(row("wrong_1"), row("wrong_2"))["wrong_to_different_wrong"], 1)
        self.assertEqual(paired(row("wrong_1"), row(None))["transitions"]["W_to_A"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
