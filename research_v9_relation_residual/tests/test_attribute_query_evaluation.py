"""Metric-integrity boundaries on explicitly artificial engineering fixtures."""
import copy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from attribute_query_evaluation import canonical_hash, evaluate, validate_prediction, validate_queries
from prepare_attribute_query_job import build_private_labels, public_ontology


class QueryIntegrity(unittest.TestCase):
    def fixture(self):
        packet = {"world_id": "engineering_fixture", "archive_sha256": "a", "ontology_sha256": "o",
                  "construction_receipt_sha256": "c", "queries": [
                      {"query_id": "q1", "target_id": "a", "field": "place", "scope": "snapshot",
                       "values": ["A", "B", "__OTHER__"]},
                      {"query_id": "q2", "target_id": "b", "field": "place", "scope": "snapshot",
                       "values": ["A", "B", "__OTHER__"]}]}
        sha = canonical_hash(packet)
        pred = {"query_packet_sha256": sha, "probabilities": [
            {"query_id": "q1", "p": {"A": .8, "B": .1, "__OTHER__": .1}},
            {"query_id": "q2", "p": {"A": .1, "B": .1, "__OTHER__": .8}}]}
        gold = {"query_packet_sha256": sha, "labels": [
            {"query_id": "q1", "truth_status": "known", "value": "A", "public_status": "unobserved"},
            {"query_id": "q2", "truth_status": "known", "value": "__OTHER__", "public_status": "qualified"}]}
        return packet, pred, gold

    def test_unobserved_truth_and_other_do_not_become_false_or_exact_recovery(self):
        q, p, y = self.fixture(); r = evaluate(q, p, y)
        self.assertEqual(r["overall"]["partition_accuracy"], 1)
        self.assertEqual(r["overall"]["exact_named_value_recovery"], .5)
        self.assertAlmostEqual(r["overall"]["brier"], .06)
        self.assertAlmostEqual(r["overall"]["log_loss"], -math.log(.8))
        self.assertEqual(r["public_support_strata"]["unobserved"]["query_count"], 1)

    def test_missing_or_extra_query_cannot_change_denominator(self):
        q, p, _ = self.fixture(); p["probabilities"].pop()
        with self.assertRaises(ValueError): validate_prediction(q, p)

    def test_invalid_mass_and_nonfinite_predictions_fail(self):
        q, p, _ = self.fixture()
        for invalid in (.9, float("nan"), True):
            altered = copy.deepcopy(p); altered["probabilities"][0]["p"]["A"] = invalid
            with self.assertRaises(ValueError): validate_prediction(q, altered)

    def test_missing_truth_is_retained_and_not_a_negative(self):
        q, p, y = self.fixture(); y["labels"][1].update(truth_status="missing_label", value=None)
        r = evaluate(q, p, y)
        self.assertEqual(r["overall"]["query_count"], 2)
        self.assertEqual(r["overall"]["truth_assessable_queries"], 1)
        self.assertEqual(r["overall"]["partition_accuracy"], 1)
        self.assertEqual(r["selective"][0]["coverage_all_queries"], 1)

    def test_uncertainty_is_not_a_truth_category(self):
        q, _, _ = self.fixture(); q["queries"][0]["values"].append("__UNKNOWN__")
        with self.assertRaises(ValueError): validate_queries(q)

    def test_query_hash_binds_candidate_space(self):
        q, p, y = self.fixture(); q["queries"][0]["values"].append("C")
        with self.assertRaises(ValueError): evaluate(q, p, y)

    def test_explicit_equal_tail_is_lossless_not_imputed(self):
        q, p, y = self.fixture()
        original = evaluate(q, p, y)
        p["probabilities"][0] = {"query_id": "q1", "p": {"A": .8}, "default_probability": .1}
        compressed = evaluate(q, p, y)
        self.assertEqual(original["overall"], compressed["overall"])
        del p["probabilities"][0]["default_probability"]
        with self.assertRaises(ValueError): validate_prediction(q, p)

    def test_past_school_is_retained_but_missing_current_employer_is_not_unemployment(self):
        q = {"world_id": "engineering_fixture", "archive_sha256": "a", "ontology_sha256": "o",
             "construction_receipt_sha256": "c", "snapshot_at": "2026-11-30T23:59:59Z", "queries": [
                 {"query_id": "school", "target_id": "a", "field": "education_institution", "scope": "historical",
                  "values": ["S", "__OTHER__"]},
                 {"query_id": "employer", "target_id": "a", "field": "employer", "scope": "snapshot",
                  "values": ["E", "__OTHER__"]}]}
        private = {"world_id": "engineering_fixture", "facts": [
            {"fact_id": "f1", "owner_actor_id": "a", "key": "education_institution", "value": "S",
             "valid_from": "2000-01-01T00:00:00Z", "valid_to": "2004-01-01T00:00:00Z"},
            {"fact_id": "f2", "owner_actor_id": "a", "key": "employer", "value": "E",
             "valid_from": "2004-01-01T00:00:00Z", "valid_to": "2024-01-01T00:00:00Z"}]}
        labels = build_private_labels(q, private)["labels"]
        self.assertEqual(labels[0]["value"], "S")
        self.assertEqual(labels[1]["truth_status"], "missing_label")
        self.assertIsNone(labels[1]["value"])
        self.assertTrue(all(r["public_status"] == "unreviewed" for r in labels))

    def test_ontology_has_no_world_or_target_dependent_input(self):
        x = public_ontology()
        self.assertEqual(len(x["fields"]), 7)
        self.assertEqual(len({f["field"] for f in x["fields"]}), 7)
        self.assertTrue(all(f["values"][-1] == "__OTHER__" for f in x["fields"]))


if __name__ == "__main__":
    unittest.main()
