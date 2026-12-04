"""Independent math, identity and leakage checks; fixtures are not results."""
import copy
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import correction_utility_gate_r1 as gate
import typed_temporal_residual_v92 as core
from test_typed_temporal_residual_v92 import fixture, fit_labels, model_with, rehash


class UtilityGateTests(unittest.TestCase):
    def test_quadratic_equals_direct_brier_change_and_gradient(self):
        rng = np.random.default_rng(301)
        b = rng.dirichlet(np.ones(6), size=11)
        r = rng.dirichlet(np.ones(6), size=11)
        y = np.eye(6)[rng.integers(0, 6, size=11)]
        d = r - b
        a = (d * d).sum(axis=1)
        t = (d * (y - b)).sum(axis=1)
        x = rng.uniform(-.2, .2, size=(11, len(gate.FEATURES)))
        x[:, 0] = 1
        w = np.arange(1, 12, dtype=float); w /= w.sum()
        v = np.repeat(1 / 11, 11)
        config = gate.default_config()
        h, g = gate.quadratic_problem(x, a, t, w, v, config)
        beta = rng.normal(0, .03, len(gate.FEATURES)); beta[0] = .45
        alpha = x @ beta
        p = b + alpha[:, None] * d
        ridge = (config["shared_ridge"] * np.square(beta[:len(gate.SHARED_FEATURES)]).sum()
                 + config["field_ridge"] * np.square(beta[len(gate.SHARED_FEATURES):]).sum())
        direct = float(w @ (np.square(p - y).sum(axis=1) - np.square(b - y).sum(axis=1)))
        direct += config["baseline_distance"] * float(v @ np.square(p - b).sum(axis=1)) + ridge
        self.assertAlmostEqual(.5 * beta @ h @ beta + g @ beta, direct, places=12)
        self.assertGreaterEqual(np.linalg.eigvalsh(h).min(), -1e-12)
        numeric = np.zeros_like(beta)
        for i in range(len(beta)):
            plus, minus = beta.copy(), beta.copy(); plus[i] += 1e-6; minus[i] -= 1e-6
            f = lambda z: .5 * z @ h @ z + g @ z
            numeric[i] = (f(plus) - f(minus)) / 2e-6
        np.testing.assert_allclose(h @ beta + g, numeric, atol=2e-10, rtol=0)

    def test_zero_gate_keeps_exact_original_compact_rows(self):
        packet = fixture()
        packet["baseline_prediction"]["probabilities"][2]["p"] = {"fixture_beta": 1}
        packet["baseline_prediction"]["probabilities"][2]["default_probability"] = 0
        rehash(packet)
        before = copy.deepcopy(packet)
        base = model_with(**{"relation:birth_year:classmate:near_age": 1.5})
        result = gate.predict(gate.identity_model(purpose="engineering_fixture"), base, packet,
                              evaluation_mode="engineering_fixture")
        self.assertEqual(result["prediction"], before["baseline_prediction"])
        self.assertEqual(result["ledger"]["edits"], [])
        self.assertEqual(packet, before)

    def test_field_gate_changes_only_its_selected_row_and_clips_unseen_score(self):
        packet = fixture()
        base = model_with(**{"relation:birth_year:classmate:near_age": 1.5,
                             "relation:education_institution:classmate:historical_overlap": 2})
        model = gate.identity_model(purpose="engineering_fixture"); model["kind"] = "fitted"
        model["coefficients"][0] = 1 / len(core.FIELDS)
        model["coefficients"][gate.FEATURES.index("field_bias:birth_year")] = 1
        result = gate.predict(model, base, packet, evaluation_mode="engineering_fixture")
        self.assertEqual(len(result["ledger"]["edits"]), 1)
        self.assertEqual(result["ledger"]["edits"][0]["field"], "birth_year")
        for old, new, query in zip(packet["baseline_prediction"]["probabilities"], result["prediction"]["probabilities"], packet["queries"]["queries"]):
            if query["field"] != "birth_year":
                self.assertEqual(new, old)
        model["coefficients"] = [0.0] * len(gate.FEATURES); model["coefficients"][0] = 2
        high = gate.predict(model, base, packet, evaluation_mode="engineering_fixture")
        self.assertTrue(all(s["clipped_strength"] == 1 for s in high["diagnostics"]["strengths"]))
        model["coefficients"][0] = -2
        low = gate.predict(model, base, packet, evaluation_mode="engineering_fixture")
        self.assertEqual(low["prediction"], packet["baseline_prediction"])

    def test_oof_fit_and_origin_leakage_rejections(self):
        packets = [fixture("utility_fixture_A"), fixture("utility_fixture_B")]
        worlds = [p["queries"]["world_id"] for p in packets]
        labels = [fit_labels(p) for p in packets]
        records = []
        for i in range(2):
            other = 1 - i
            base = core.fit([packets[other]], [labels[other]], [worlds[other]], purpose="engineering_fixture")
            records.append({"packet": packets[i], "base_model": base, "labels": labels[i]})
        model = gate.fit_oof(records, worlds, purpose="engineering_fixture")
        self.assertEqual(model["training_world_ids"], sorted(worlds))
        self.assertLessEqual(model["fitted_objective_difference"], 0)
        base = core.fit(packets, labels, worlds, purpose="engineering_fixture")
        result = gate.predict(model, base, fixture("utility_fixture_C"), evaluation_mode="engineering_fixture")
        core.validate_prediction(fixture("utility_fixture_C")["queries"], result["prediction"])
        contaminated = copy.deepcopy(records)
        contaminated[0]["base_model"]["training_world_ids"].append(worlds[0])
        with self.assertRaisesRegex(ValueError, "exactly the other"):
            gate.fit_oof(contaminated, worlds, purpose="engineering_fixture")
        extra_truth = copy.deepcopy(records)
        extra_truth[0]["labels"]["labels"][0]["public_audit"] = "forbidden"
        with self.assertRaises(ValueError):
            gate.fit_oof(extra_truth, worlds, purpose="engineering_fixture")
        with self.assertRaisesRegex(ValueError, "same purpose"):
            gate.fit_oof(records, worlds, purpose="development")
        with self.assertRaisesRegex(ValueError, "refitted on exactly"):
            gate.predict(model, records[0]["base_model"], fixture("utility_fixture_C"), evaluation_mode="engineering_fixture")

    def test_duplicate_same_source_observation_does_not_change_public_gate_features(self):
        packet = fixture()
        base = model_with(**{"relation:education_institution:classmate:historical_overlap": 2})
        original, _, _ = gate.compile_items(packet, base, evaluation_mode="engineering_fixture")
        copied = copy.deepcopy(packet)
        observation = copy.deepcopy(copied["evidence"]["observations"][0]); observation["observation_id"] = "o_duplicate"
        copied["evidence"]["observations"].append(observation)
        copied["evidence"]["target_hypotheses"][0]["hypotheses"][0]["bindings"]["o_duplicate"] = "opaque_neighbor"
        rehash(copied)
        duplicate, _, _ = gate.compile_items(copied, base, evaluation_mode="engineering_fixture")
        for a, b in zip(original, duplicate):
            np.testing.assert_allclose(a["features"], b["features"], atol=1e-14, rtol=0)
            np.testing.assert_allclose(a["candidate"], b["candidate"], atol=1e-14, rtol=0)


if __name__ == "__main__":
    unittest.main()
