"""Meaningful evidence-only checks on literal engineering fixtures only."""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_only_residual_r1 as model
import typed_temporal_residual_v92 as core
from test_typed_temporal_residual_v92 import fixture, fit_labels, rehash


def weighted_model():
    result = model.identity_model(purpose="engineering_fixture")
    result["kind"] = "fitted"
    result["coefficients"][model.FEATURES.index("relation:education_institution:classmate:historical_overlap")] = 2.0
    result["coefficients"][model.FEATURES.index("relation:birth_year:classmate:near_age")] = 0.7
    return result


class EvidenceOnlyTests(unittest.TestCase):
    def test_active_joint_objective_gradient_and_inactive_constant_loss(self):
        packet = fixture()
        labels = fit_labels(packet)
        # Add an incorrect but known inactive field. It must contribute its
        # constant Brier loss and weight, without becoming a learned marginal.
        labels["labels"][1].update(truth_status="known", value="fixture_beta")
        config = model.default_config()
        compiled, examples = model._training_examples([packet], [labels], [packet["queries"]["world_id"]],
                                                     config, "engineering_fixture")
        self.assertEqual(sum(f["active"] for f in compiled[0]["cases"][0]["fields"]), 2)
        theta = np.linspace(-0.2, 0.3, len(model.FEATURES))
        loss, gradient = model._objective(theta, examples, config)
        numeric = np.empty_like(theta)
        for i in range(len(theta)):
            step = np.zeros_like(theta); step[i] = 1e-6
            numeric[i] = (model._objective(theta + step, examples, config)[0]
                          - model._objective(theta - step, examples, config)[0]) / 2e-6
        np.testing.assert_allclose(gradient, numeric, rtol=2e-6, atol=2e-8)
        case, targets, weights, _ = examples[0]
        self.assertEqual(weights[1], 1 / 3)
        self.assertAlmostEqual(sum(weights), 1.0)
        values, _ = model._infer_case(case, theta)
        self.assertIs(values[1], case["fields"][1]["baseline"])
        self.assertGreater(loss, weights[1] * np.sum((values[1] - targets[1]) ** 2))

    def test_inactive_sparse_rows_and_zero_branches_preserve_exact_original_objects(self):
        packet = fixture()
        row = packet["baseline_prediction"]["probabilities"][1]
        row.update(p={"fixture_alpha": 0, "fixture_beta": 1}, default_probability=0,
                   evidence_ids=[], reason="Literal fixture row with exact zero and sparse tail.")
        rehash(packet)
        before = copy.deepcopy(packet)
        output = model.predict(weighted_model(), packet, evaluation_mode="engineering_fixture")
        self.assertEqual(output["prediction"]["probabilities"][1], row)
        self.assertNotEqual(output["prediction"]["probabilities"][2], packet["baseline_prediction"]["probabilities"][2])
        self.assertEqual(len(output["ledger"]["edits"]), 2)
        for fitted, strength in ((model.identity_model(purpose="engineering_fixture"), 1), (weighted_model(), 0)):
            exact = model.predict(fitted, packet, strength=strength, evaluation_mode="engineering_fixture")
            self.assertEqual(exact["prediction"], packet["baseline_prediction"])
            self.assertEqual(exact["ledger"]["edits"], [])
        self.assertEqual(packet, before)

    def test_zero_prior_evidence_and_no_evidence_are_inactive_and_global_features_are_removed(self):
        packet = fixture(role_probability=0.0)
        compiled = model.compile_packet(packet)
        for field in compiled["cases"][0]["fields"]:
            self.assertFalse(field["active"])
            self.assertTrue(np.all(field["features"][:, :, model.REMOVED_INDICES] == 0))
        output = model.predict(weighted_model(), packet, evaluation_mode="engineering_fixture")
        self.assertEqual(output["prediction"], packet["baseline_prediction"])
        self.assertEqual(output["ledger"]["edits"], [])
        self.assertTrue(all(not name.startswith(("calibration:", "training_marginal:")) for name in model.FEATURES))
        poisoned = weighted_model(); poisoned["training_marginals"] = {}
        with self.assertRaisesRegex(ValueError, "forbidden"):
            model.predict(poisoned, fixture(), evaluation_mode="engineering_fixture")

    def test_fit_boundaries_and_failure_fallback_keep_exact_baseline(self):
        packet = fixture(); labels = fit_labels(packet); wid = packet["queries"]["world_id"]
        with patch.object(model, "minimize", side_effect=RuntimeError("fixture optimizer failure")):
            failed = model.fit([packet], [labels], [wid], purpose="engineering_fixture")
        self.assertEqual(failed["kind"], "identity")
        self.assertIn("fixture optimizer failure", failed["optimizer_message"])
        self.assertEqual(model.predict(failed, packet, evaluation_mode="engineering_fixture")["prediction"],
                         packet["baseline_prediction"])
        with self.assertRaisesRegex(ValueError, "Held-out"):
            model.predict(failed, packet, evaluation_mode="held_out")
        contaminated = copy.deepcopy(labels); contaminated["labels"][0]["public_observability"] = "forbidden"
        with self.assertRaises(ValueError):
            model.fit([packet], [contaminated], [wid], purpose="engineering_fixture")
        extra = fit_labels(fixture("unseen_world"))
        with self.assertRaisesRegex(ValueError, "exactly"):
            model.fit([packet], [labels, extra], [wid], purpose="engineering_fixture")
        with self.assertRaisesRegex(ValueError, "origins"):
            model.fit([packet], [labels], [wid], purpose="development")
        trained = model.fit([packet], [labels], [wid], purpose="engineering_fixture")
        self.assertEqual(trained["kind"], "fitted")
        self.assertLessEqual(trained["fitted_objective"], trained["exact_identity_objective"])
        self.assertNotIn("training_marginals", trained)
        self.assertEqual(trained["training_world_ids"], [wid])


if __name__ == "__main__":
    unittest.main()
