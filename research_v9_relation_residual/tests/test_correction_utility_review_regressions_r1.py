"""Independent review regressions on literal fixtures, never study results."""
import copy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import correction_utility_gate_r1 as gate
import run_recovery_r1_utility_development as runner
import typed_temporal_residual_v92 as core
from test_typed_temporal_residual_v92 import fixture, fit_labels, model_with, rehash


class IndependentUtilityRegressions(unittest.TestCase):
    def test_zero_mass_empty_scenario_changes_neither_features_nor_output(self):
        packet = fixture()
        extra = copy.deepcopy(packet)
        extra["evidence"]["target_hypotheses"][0]["hypotheses"].append({
            "hypothesis_id": "review_zero_mass_alternative", "kind": "resolved_hypothesis",
            "probability": 0.0, "bindings": {}, "relations": []})
        rehash(extra)
        base = model_with(**{"relation:education_institution:classmate:historical_overlap": 2.0})
        left, _, _ = gate.compile_items(packet, base, evaluation_mode="engineering_fixture")
        right, _, _ = gate.compile_items(extra, base, evaluation_mode="engineering_fixture")
        for a, b in zip(left, right):
            np.testing.assert_array_equal(a["candidate"], b["candidate"])
            np.testing.assert_array_equal(a["features"], b["features"])
        model = gate.identity_model(purpose="engineering_fixture")
        model["kind"] = "fitted"
        model["coefficients"][gate.FEATURES.index("scenario_entropy")] = 0.5
        a = gate.predict(model, base, packet, evaluation_mode="engineering_fixture")
        b = gate.predict(model, base, extra, evaluation_mode="engineering_fixture")
        self.assertEqual(a["prediction"], b["prediction"])

    def test_empty_accepted_mask_returns_exact_identity_and_retains_lineage(self):
        packets = [fixture("review_empty_mask_A"), fixture("review_empty_mask_B")]
        labels = [fit_labels(p) for p in packets]
        worlds = [p["queries"]["world_id"] for p in packets]
        records = []
        for i in range(2):
            other = 1 - i
            base = core.fit([packets[other]], [labels[other]], [worlds[other]], purpose="engineering_fixture")
            records.append({"packet": packets[i], "base_model": base, "labels": labels[i]})
        config = gate.default_config()
        config["gate_features"] = []
        model = gate.fit_oof(records, worlds, config=config, purpose="engineering_fixture")
        self.assertEqual(model["kind"], "identity")
        self.assertEqual(model["coefficients"], [0.0] * len(gate.FEATURES))
        self.assertEqual(model["training_world_ids"], sorted(worlds))
        self.assertEqual(model["fitted_deployed_clipped_objective_difference"], 0.0)
        base = core.fit(packets, labels, worlds, purpose="engineering_fixture")
        held = fixture("review_empty_mask_held")
        result = gate.predict(model, base, held, evaluation_mode="engineering_fixture")
        self.assertEqual(result["prediction"], held["baseline_prediction"])
        self.assertEqual(result["ledger"]["edits"], [])

    def test_clipping_can_reverse_a_tolerance_feasible_objective_sign(self):
        # Pure numeric counterexample; no actual reader or corpus values.
        baseline = np.array([[.8, .2], [.8, .2]])
        proposal = np.array([[.6, .4], [.79, .21]])
        truth = np.array([[1., 0.], [1., 0.]])
        displacement = proposal - baseline
        a = np.square(displacement).sum(axis=1)
        t = (displacement * (truth - baseline)).sum(axis=1)
        x = np.zeros((2, len(gate.FEATURES)))
        column = gate.FEATURES.index("field_bias:birth_year")
        x[:, column] = [-1 / 7, 6 / 7]
        beta = np.zeros(len(gate.FEATURES))
        beta[column] = 3.5e-8
        raw = x @ beta
        weights = np.array([.5, .5])
        config = gate.default_config()
        h, g = gate.quadratic_problem(x, a, t, weights, weights, config)
        unclipped = .5 * beta @ h @ beta + g @ beta
        alpha = np.clip(raw, 0., 1.)
        # Evaluate Brier differences directly, independently of the helper.
        p = baseline + alpha[:, None] * displacement
        expected = weights @ (np.square(p - truth).sum(axis=1) - np.square(baseline - truth).sum(axis=1))
        expected += config["baseline_distance"] * (weights @ np.square(p - baseline).sum(axis=1))
        expected += config["field_ridge"] * float(beta @ beta)
        deployed = gate.clipped_objective_difference(beta, x, a, t, weights, weights, config)
        self.assertTrue(np.all(raw >= -1e-8))
        self.assertLess(unclipped, -1e-12)
        self.assertGreater(deployed, 1e-12)
        self.assertAlmostEqual(deployed, expected, delta=2e-17)

    def test_optimizer_tolerance_witness_is_rejected_by_deployed_guard(self):
        # The compiler and optimizer are stubbed only to isolate the acceptance
        # decision. The records remain complete, literal engineering fixtures.
        packets = [fixture("review_clip_A"), fixture("review_clip_B")]
        worlds = [p["queries"]["world_id"] for p in packets]
        records = []
        for i, packet in enumerate(packets):
            label = fit_labels(packet)
            for row in label["labels"]:
                if row["query_id"] == "q0":
                    row["value"] = "1988"
            base = core.identity_model(purpose="engineering_fixture")
            base["training_world_ids"] = [worlds[1 - i]]
            records.append({"packet": packet, "base_model": base, "labels": label})

        def numeric_items(packet, base, **kwargs):
            self.assertEqual(kwargs["evaluation_mode"], "engineering_fixture")
            items = []
            for q in packet["queries"]["queries"]:
                b = np.zeros(len(q["values"])); b[:2] = [.8, .2]
                r = b.copy()
                if q["field"] == "education_institution":
                    r[:2] = [.6, .4]
                elif q["field"] == "birth_year":
                    r[:2] = [.79, .21]
                x = np.zeros(len(gate.FEATURES)); x[0] = 1.0
                for field in core.FIELDS:
                    x[gate.FEATURES.index("field_bias:" + field)] = float(q["field"] == field) - 1 / 7
                items.append({"query_id": q["query_id"], "field": q["field"], "values": q["values"],
                              "baseline": b, "candidate": r, "features": x})
            data = {"ontology_sha256": packet["queries"]["ontology_sha256"],
                    "public_prior_sha256": core.canonical_hash(packet["public_prior"]),
                    "packet_sha256": core.canonical_hash(packet)}
            return items, data, None

        beta = np.zeros(len(gate.FEATURES))
        beta[gate.FEATURES.index("field_bias:birth_year")] = 3.5e-8
        optimizer = SimpleNamespace(x=beta, success=True, nit=1, message="ENGINEERING TOLERANCE WITNESS")
        config = gate.default_config(); config["gate_features"] = ["field_bias:birth_year"]
        with patch.object(gate, "compile_items", side_effect=numeric_items), patch.object(gate, "minimize", return_value=optimizer):
            model = gate.fit_oof(records, worlds, config=config, purpose="engineering_fixture")
        attempt = model["optimizer_attempt"]
        self.assertTrue(attempt["success"])
        self.assertTrue(attempt["feasible_within_recorded_tolerance"])
        self.assertLess(attempt["objective_difference"], -1e-12)
        self.assertGreater(attempt["deployed_clipped_objective_difference"], 1e-12)
        self.assertEqual(attempt["candidate_coefficients"], beta.tolist())
        self.assertEqual(model["kind"], "identity")
        self.assertEqual(model["coefficients"], [0.0] * len(gate.FEATURES))

    def test_loaded_actual_entry_is_rejected_before_reading_or_fitting(self):
        # Empty payloads deliberately cannot attest any actual model execution.
        with tempfile.TemporaryDirectory(prefix="utility_review_boundary_") as temp:
            with patch.object(core, "fit") as fitter, patch.object(runner, "score_with_independent_audit") as scorer:
                for entry in (runner.run_loaded, runner._run_loaded_worlds):
                    with self.subTest(entry=entry.__name__), self.assertRaisesRegex(ValueError, "run_manifest"):
                        entry([{}, {}, {}], Path(temp) / entry.__name__, purpose="development")
                fitter.assert_not_called()
                scorer.assert_not_called()
            self.assertEqual(list(Path(temp).iterdir()), [])

    def test_top_category_overlap_is_invariant_to_a_tied_category_order(self):
        baseline = np.array([.5, .5, 0.])
        proposal = np.array([.1, .8, .1])
        field = {"field": "hometown", "features": np.zeros((1, 3, len(core.FEATURES)))}
        family = [{"kind": "unresolved_remainder"}]
        left = gate._features(field, baseline, proposal, np.array([1.]), family, np.array([0.]))
        permutation = [1, 0, 2]
        right = gate._features(field, baseline[permutation], proposal[permutation], np.array([1.]), family, np.array([0.]))
        column = gate.FEATURES.index("top_category_disagreement")
        self.assertEqual(left[column], 0.0)
        np.testing.assert_allclose(left, right, atol=1e-15, rtol=0)
        disjoint = gate._features(field, baseline, np.array([.1, .1, .8]), np.array([1.]), family, np.array([0.]))
        self.assertEqual(disjoint[column], 1.0)

    def test_score_only_calibration_control_is_invariant_to_scenario_mass(self):
        a, b = fixture(role_probability=.15), fixture(role_probability=.65)
        base = model_with(**{"calibration:education_institution": .4})
        base["config"]["mode"] = "calibration_only"
        left, _, _ = gate.compile_items(a, base, evaluation_mode="engineering_fixture")
        right, _, _ = gate.compile_items(b, base, evaluation_mode="engineering_fixture")
        index = gate.FEATURES.index("scenario_entropy")
        self.assertGreater(abs(left[0]["features"][index] - right[0]["features"][index]), .1)
        config = gate.default_config(); config["gate_features"] = list(runner.SCORE_ONLY_FEATURES)
        model = gate.identity_model(purpose="engineering_fixture", config=config)
        model["kind"] = "fitted"; model["coefficients"][0] = .25
        model["coefficients"][gate.FEATURES.index("candidate_entropy")] = .1
        outputs = [gate.predict(model, base, packet, evaluation_mode="engineering_fixture") for packet in (a, b)]
        for ra, rb in zip(outputs[0]["prediction"]["probabilities"], outputs[1]["prediction"]["probabilities"]):
            np.testing.assert_allclose(list(ra["p"].values()), list(rb["p"].values()), atol=2e-15, rtol=0)


if __name__ == "__main__":
    unittest.main()
