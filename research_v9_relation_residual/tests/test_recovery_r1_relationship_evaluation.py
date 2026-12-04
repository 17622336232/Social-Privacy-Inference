"""Small engineering label/probability fixtures, no actual reader or fit."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from test_prepare_v92_reader_sequence import fixture_job
from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import read
import recovery_r1_relationship_jobs as c1
import recovery_r1_relationship_evaluation as ev


class RelationshipEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        initial, _ = fixture_job(self.root)
        archive = read(initial / "public_archive.json")
        queries = c1.relationship_queries(archive, read(initial / "queries.json"))
        self.job = {"archive": archive, "queries": queries}
        self.actors = [a["actor_id"] for a in archive["actors"]]
        a, b, c, d, _ = self.actors
        self.world = {"world_id": archive["world_id"], "actors": archive["actors"], "relations": [
            {"relation_id": "literal_parent_fixture", "a": a, "b": b, "role": "parent_of", "valid_from": "2000-01-01T00:00:00Z", "valid_to": None},
            {"relation_id": "literal_former_class_fixture", "a": b, "b": c, "role": "classmate_of", "valid_from": "2010-01-01T00:00:00Z", "valid_to": "2014-01-01T00:00:00Z"},
            {"relation_id": "literal_online_fixture", "a": c, "b": d, "role": "online_contact_of", "valid_from": "2020-01-01T00:00:00Z", "valid_to": None},
            {"relation_id": "literal_future_fixture", "a": a, "b": d, "role": "coworker_of", "valid_from": "2027-01-01T00:00:00Z", "valid_to": None}]}
        self.labels = ev.private_labels(self.job, self.world)
        self.pairs = {(p["source_id"], p["target_id"]): p["pair_id"] for p in queries["pairs"]}
        self.truth = {r["pair_id"]: r for r in self.labels["labels"]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_directed_parent_inverse_and_ended_context_semantics(self):
        a, b, c, d, _ = self.actors
        forward, reverse = self.truth[self.pairs[(a, b)]], self.truth[self.pairs[(b, a)]]
        self.assertEqual(forward["role_labels"][c1.ROLE_CELLS.index("parent_of:current")], 1)
        self.assertEqual(reverse["role_labels"][c1.ROLE_CELLS.index("child_of:current")], 1)
        old = self.truth[self.pairs[(b, c)]]
        self.assertEqual(old["personal_tie_label"], 1)
        self.assertEqual(old["role_labels"][c1.ROLE_CELLS.index("classmate_of:former")], 1)
        self.assertEqual(old["role_labels"][c1.ROLE_CELLS.index("classmate_of:current")], 0)
        self.assertEqual(self.truth[self.pairs[(c, d)]]["personal_tie_label"], 0)
        self.assertEqual(self.truth[self.pairs[(a, d)]]["personal_tie_label"], 0)

    def test_all_negative_targets_remain_in_error_denominators(self):
        probabilities = {key: .8 if row["personal_tie_label"] else .2 for key, row in self.truth.items()}
        score = ev.score_acquaintance(self.job["queries"], self.labels, probabilities)
        self.assertEqual(score["events"], 20)
        self.assertEqual(score["positive_events"], 4)
        self.assertEqual(score["all_negative_targets"], 2)
        self.assertEqual(score["macro_target_ap"], 1.)
        self.assertEqual((score["tp"], score["fp"], score["fn"], score["tn"]), (4, 0, 0, 16))
        self.assertAlmostEqual(score["binary_brier"], .04)

    def test_typed_scores_include_every_current_and_former_event(self):
        output = {"relationship_queries_sha256": canonical_hash(self.job["queries"]), "pairs": [
            {"pair_id": key, "role_probabilities": [.8 if y else .2 for y in row["role_labels"]]}
            for key, row in self.truth.items()]}
        score = ev.score_roles(self.job["queries"], self.labels, output)
        self.assertEqual(score["events"], 320)
        self.assertEqual(score["positive_events"], 4)
        self.assertEqual(score["tp"], 4)
        self.assertEqual(score["fn"], 0)
        self.assertEqual(len(score["per_role_event"]), 16)

    def test_invalid_labels_missing_events_and_wrong_world_fail_closed(self):
        with self.assertRaises(ValueError):
            ev._binary([.1, 1], [.5, .5])
        wrong = copy.deepcopy(self.world)
        wrong["world_id"] = "another_fixture_world"
        with self.assertRaises(ValueError):
            ev.private_labels(self.job, wrong)
        probabilities = {key: .4 for key in self.truth}
        probabilities.pop(next(iter(probabilities)))
        with self.assertRaises(ValueError):
            ev.score_acquaintance(self.job["queries"], self.labels, probabilities)

    def test_feature_builder_consumes_public_archive_and_actual_scores_only(self):
        output = {"relationship_queries_sha256": canonical_hash(self.job["queries"]), "pairs": [
            {"pair_id": key, "acquaintance_probability": .4, "role_probabilities": [.1] * 16,
             "evidence_ids": [], "reason": "Explicit engineering judgment, not a model result."} for key in self.truth]}
        c1.validate_output(self.job, output)
        before = copy.deepcopy(self.job)
        features = ev.public_feature_rows(self.job, output)
        self.assertEqual(len(features), 20)
        self.assertTrue(all(row["gpt_score"] == .4 for row in features))
        self.assertTrue(all(set(row["features"]) == set(ev.FEATURE_NAMES) for row in features))
        self.assertTrue(all("personal_tie_label" not in row for row in features))
        self.assertEqual(self.job, before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
