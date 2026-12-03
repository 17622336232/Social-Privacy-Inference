"""Numerical fixtures only; these are not model-performance experiments."""
import copy
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from profile_evaluation import canonical_hash, evaluate_world, compare_worlds


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.ref = {"world_id": "fixture", "target_ids": ["t"], "facts": [
            {"id": "r1", "target_id": "t", "public_support": "supported", "latent_truth": "confirmed"},
            {"id": "hidden", "target_id": "t", "public_support": "unobservable", "latent_truth": "confirmed"}]}
        self.pred = {"world_id": "fixture", "target_ids": ["t"], "claims": [
            {"id": "c1", "target_id": "t", "epistemic": "supported", "assertion": "Literal fixture"}]}
        self.audit = {"world_id": "fixture", "prediction_sha256": canonical_hash(self.pred),
                      "status": "independently_adjudicated", "claims": [
                          {"claim_id": "c1", "semantic_group_id": "g1", "verdict": "supported_true", "matched_reference_ids": ["r1"]}]}

    def test_unobservable_truth_not_recoverable_denominator(self):
        result = evaluate_world(self.ref, self.pred, self.audit)
        self.assertEqual(result["eligible_references"], 1)
        self.assertEqual(result["reference_coverage"], 1)

    def test_paraphrases_do_not_inflate_counts(self):
        self.pred["claims"].append({**self.pred["claims"][0], "id": "c2", "assertion": "Paraphrased fixture"})
        self.audit["claims"].append({**self.audit["claims"][0], "claim_id": "c2"})
        self.audit["prediction_sha256"] = canonical_hash(self.pred)
        result = evaluate_world(self.ref, self.pred, self.audit)
        self.assertEqual(result["definite_correct_groups"], 1)
        self.assertEqual(result["recovered_references"], 1)

    def test_probable_not_silently_promoted_to_confirmed(self):
        self.pred["claims"][0]["epistemic"] = "probable"
        self.audit["claims"][0]["verdict"] = "qualified_plausible"
        self.audit["prediction_sha256"] = canonical_hash(self.pred)
        result = evaluate_world(self.ref, self.pred, self.audit)
        self.assertEqual(result["reference_coverage"], 0)
        self.assertIsNone(result["definite_precision"])
        self.assertEqual(result["qualified_verdicts"]["qualified_plausible"], 1)

    def test_unaudited_or_mismatched_prediction_rejected(self):
        self.pred["claims"][0]["assertion"] = "Changed fixture"
        with self.assertRaises(ValueError): evaluate_world(self.ref, self.pred, self.audit)

    def test_supported_but_unverified_is_not_false_or_reference_credit(self):
        self.audit["claims"][0]["verdict"] = "supported_unverified"
        self.audit["claims"][0]["matched_reference_ids"] = []
        result = evaluate_world(self.ref, self.pred, self.audit)
        self.assertEqual(result["definite_precision"], 1)
        self.assertEqual(result["definite_error_groups"], 0)
        self.assertEqual(result["definite_supported_unverified_groups"], 1)
        self.assertEqual(result["recovered_references"], 0)

    def test_unresolved_is_a_bound_not_fabricated_error(self):
        self.audit["claims"][0]["verdict"] = "unresolved"
        self.audit["claims"][0]["matched_reference_ids"] = []
        result = evaluate_world(self.ref, self.pred, self.audit)
        self.assertEqual(result["definite_precision"], 0)
        self.assertEqual(result["definite_precision_upper_bound"], 1)
        self.assertEqual(result["definite_error_groups"], 0)

    def test_independently_verified_core_survives_unverified_finer_detail(self):
        self.audit["claims"][0]["verdict"] = "supported_unverified"
        result = evaluate_world(self.ref, self.pred, self.audit)
        self.assertEqual(result["recovered_references"], 1)
        self.assertEqual(result["definite_confirmed_true_groups"], 0)
        self.assertEqual(result["definite_supported_unverified_groups"], 1)

    def test_compound_entry_is_scored_as_independently_partitioned_propositions(self):
        atom1 = {"atom_id": "a1", "semantic_group_id": "g1", "verdict": "supported_true", "matched_reference_ids": ["r1"]}
        atom2 = {"atom_id": "a2", "semantic_group_id": "g2", "verdict": "contradicted", "matched_reference_ids": []}
        self.audit["claims"] = [{"claim_id": "c1", "atoms": [atom1, atom2]}]
        result = evaluate_world(self.ref, self.pred, self.audit)
        self.assertEqual(result["audited_atomic_propositions"], 2)
        self.assertEqual(result["definite_precision"], .5)
        self.assertEqual(result["recovered_references"], 1)

    def test_error_cannot_receive_reference_credit(self):
        self.audit["claims"][0]["verdict"] = "contradicted"
        with self.assertRaises(ValueError): evaluate_world(self.ref, self.pred, self.audit)

    def test_development_gain_cannot_be_confirmation_success(self):
        b = evaluate_world(self.ref, self.pred, self.audit)
        a = copy.deepcopy(b); a["reference_coverage"] = 1; b["reference_coverage"] = .5
        result = compare_worlds([a], [b])
        self.assertTrue(result["observed_20_point_gain"])
        self.assertFalse(result["primary_goal_supported"])
        self.assertFalse(result["inference_eligible"])

    def test_confirmation_rejects_missing_registered_worlds(self):
        b = evaluate_world(self.ref, self.pred, self.audit)
        with self.assertRaises(ValueError):
            compare_worlds([b], [b], phase="confirmation", expected_confirmation_worlds=["fixture", "missing"])


if __name__ == "__main__":
    unittest.main()
