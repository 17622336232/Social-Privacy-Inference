"""Analytical fixtures; not a GPT experiment."""
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from relation_residual import fit_relation_residual, predict_relation_residual


class RelationResidualTests(unittest.TestCase):
    def rows(self):
        return [{"world_id": f"fixture{w}", "source_id": f"s{i}", "target_id": "t",
                 "features": {"reciprocity": float(i)}, "gpt_score": .5, "personal_tie_label": i}
                for w in range(2) for i in range(2)]

    def test_zero_strength_preserves_exact_gpt_endpoints_and_scores(self):
        model = fit_relation_residual(self.rows(), ["fixture0", "fixture1"], ["reciprocity"])
        for p in [0., .123456789, .5, 1.]:
            self.assertEqual(predict_relation_residual(model, p, {"reciprocity": 0}, strength=0), p)

    def test_public_evidence_can_adjust_equal_baseline_scores(self):
        model = fit_relation_residual(self.rows(), ["fixture0", "fixture1"], ["reciprocity"])
        self.assertGreater(predict_relation_residual(model, .5, {"reciprocity": 1}),
                           predict_relation_residual(model, .5, {"reciprocity": 0}))
        self.assertLessEqual(model["fitted_penalized_objective"], model["baseline_penalized_objective"])
        self.assertFalse(model["true_nonregression_guaranteed"])

    def test_hidden_features_and_undeclared_worlds_rejected(self):
        rows = self.rows(); rows[0]["features"]["true_profile_gain"] = 1
        with self.assertRaises(ValueError): fit_relation_residual(rows, ["fixture0", "fixture1"], ["reciprocity"])
        with self.assertRaises(ValueError): fit_relation_residual(self.rows(), ["fixture0"], ["reciprocity"])

    def test_bias_only_is_a_matched_calibration_control(self):
        model = fit_relation_residual(self.rows(), ["fixture0", "fixture1"], [])
        self.assertEqual(model["feature_names"], [])
        self.assertEqual(len(model["coefficients"]), 1)


if __name__ == "__main__":
    unittest.main()
