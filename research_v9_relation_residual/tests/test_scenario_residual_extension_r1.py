"""Math and boundary checks on literal fixtures, never study-reader results."""
import copy
from itertools import product
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import scenario_residual_extension_r1 as extension
import typed_temporal_residual_v92 as core
from test_typed_temporal_residual_v92 import fixture, fit_labels, model_with, rehash


def compiled(packet=None, base=None):
    packet = packet or fixture()
    base = base or model_with(**{"relation:education_institution:classmate:historical_overlap": 2.0,
                                "relation:birth_year:classmate:near_age": .7})
    return extension.compile_cases(packet, base, evaluation_mode="engineering_fixture")["cases"][0]


def toy_examples(case):
    targets, weights = [], []
    for field in case["fields"]:
        truth = np.zeros(len(field["values"])); truth[0] = 1
        targets.append(truth); weights.append(1 / len(case["fields"]))
    return [(case, targets, weights, 1 / len(case["fields"]))]


class ScenarioExtensionTests(unittest.TestCase):
    def test_marginals_match_full_joint_enumeration(self):
        case = compiled()
        eta = np.array([.2, -.7, .5, .8, -.4, .3]); alpha = .7
        probabilities, cache = extension.infer_case(case, eta, alpha)
        brute = [np.zeros_like(field["baseline"]) for field in case["fields"]]
        total = 0.0
        for ys in product(*(range(len(field["values"])) for field in case["fields"])):
            original = np.prod([f["baseline"][y] for f, y in zip(case["fields"], ys)])
            experts = sum(cache["scenario_weights"][h] * np.prod([c[h, y] for c, y in zip(case["conditionals"], ys)])
                          for h in range(len(case["hypothesis_prior"])))
            mass = (1 - alpha) * original + alpha * experts
            total += mass
            for marginal, y in zip(brute, ys):
                marginal[y] += mass
        self.assertAlmostEqual(total, 1.0, places=12)
        for actual, expected in zip(probabilities, brute):
            np.testing.assert_allclose(actual, expected, atol=3e-14, rtol=0)

    def test_analytic_gradient_matches_independent_central_differences(self):
        case = compiled()
        # Exercise every derivative independently of which channels the small
        # language fixture happens to activate.
        case["scenario_features"] = np.random.default_rng(9).normal(size=(2, len(extension.FEATURES)))
        examples = toy_examples(case)
        parameters = np.array([.11, -.23, .31, -.17, .12, .09, .63])
        _, analytic = extension.objective(parameters, examples, extension.default_config())
        numeric = np.zeros_like(parameters); step = 1e-6
        for index in range(len(parameters)):
            high, low = parameters.copy(), parameters.copy()
            high[index] += step; low[index] -= step
            numeric[index] = (extension.objective(high, examples, extension.default_config())[0] -
                              extension.objective(low, examples, extension.default_config())[0]) / (2 * step)
        np.testing.assert_allclose(analytic, numeric, atol=2e-9, rtol=0)

    def test_exact_source_view_duplication_changes_neither_gate_nor_output(self):
        packet = fixture(); duplicate = copy.deepcopy(packet)
        observation = copy.deepcopy(duplicate["evidence"]["observations"][0])
        observation["observation_id"] = "alias_of_same_public_school_source"
        duplicate["evidence"]["observations"].append(observation)
        duplicate["evidence"]["target_hypotheses"][0]["hypotheses"][0]["bindings"][observation["observation_id"]] = "opaque_neighbor"
        rehash(duplicate)
        left, right = compiled(packet), compiled(duplicate)
        np.testing.assert_array_equal(left["scenario_features"], right["scenario_features"])
        for a, b in zip(extension.infer_case(left, [.3] * 6, .8)[0], extension.infer_case(right, [.3] * 6, .8)[0]):
            np.testing.assert_array_equal(a, b)

    def test_public_identifier_names_cannot_be_features(self):
        packet = fixture()
        mapping = {"opaque_target": "public-person-z", "opaque_neighbor": "public-person-a",
                   "opaque_other": "public-person-m", "s_school": "public-source-z",
                   "s_relation": "public-source-m", "s_birth": "public-source-a",
                   "engineering_world_A": "engineering_other_world"}
        def rename(value):
            if isinstance(value, str):
                return mapping.get(value, value)
            if isinstance(value, list):
                return [rename(v) for v in value]
            if isinstance(value, dict):
                return {mapping.get(k, k): rename(v) for k, v in value.items()}
            return value
        renamed = rehash(rename(packet))
        left, right = compiled(packet), compiled(renamed)
        np.testing.assert_array_equal(left["scenario_features"], right["scenario_features"])
        for a, b in zip(extension.infer_case(left, [.2] * 6, .9)[0], extension.infer_case(right, [.2] * 6, .9)[0]):
            np.testing.assert_array_equal(a, b)

    def test_zero_mass_scenario_stays_zero_and_cannot_change_features(self):
        packet = fixture(); extra = copy.deepcopy(packet)
        extra["evidence"]["observations"][0]["subject_candidates"].append("opaque_target")
        extra["evidence"]["target_hypotheses"][0]["hypotheses"].append({
            "hypothesis_id": "zero_probability_alternative", "kind": "resolved_hypothesis", "probability": 0,
            "bindings": {"o_school": "opaque_target"}, "relations": []})
        rehash(extra)
        left, right = compiled(packet), compiled(extra)
        np.testing.assert_array_equal(left["scenario_features"], right["scenario_features"][:2])
        actual, cache = extension.infer_case(right, [2] * 6, 1)
        self.assertEqual(cache["scenario_weights"][-1], 0.0)
        for a, b in zip(extension.infer_case(left, [2] * 6, 1)[0], actual):
            np.testing.assert_allclose(a, b, atol=2e-15, rtol=0)

    def test_identity_preserves_compact_rows_and_original_object(self):
        packet = fixture()
        packet["baseline_prediction"]["probabilities"][2].update(
            p={"fixture_alpha": 0, "fixture_beta": 1}, default_probability=0)
        rehash(packet); before = copy.deepcopy(packet)
        base = model_with(**{"relation:education_institution:classmate:historical_overlap": 2})
        model = extension.identity_model(purpose="engineering_fixture")
        for kind in ("identity", "fitted"):
            model["kind"] = kind
            out = extension.predict(model, base, packet, evaluation_mode="engineering_fixture")
            self.assertEqual(out["prediction"], packet["baseline_prediction"])
            self.assertEqual(out["ledger"]["edits"], [])
        self.assertEqual(before, packet)

    def test_mixture_limits_probability_movement_but_can_change_correct_answer(self):
        packet = fixture(role_probability=1.0)
        case = compiled(packet, model_with(**{"relation:education_institution:classmate:historical_overlap": 4}))
        predicted, cache = extension.infer_case(case, [0] * 6, .25)
        for field, p, r in zip(case["fields"], predicted, cache["mixture"]):
            np.testing.assert_allclose(p - field["baseline"], .25 * (r - field["baseline"]), atol=1e-16)
        full, _ = extension.infer_case(case, [0] * 6, 1)
        school = next(i for i, f in enumerate(case["fields"]) if f["field"] == "education_institution")
        self.assertEqual(np.argmax(case["fields"][school]["baseline"]), 1)
        self.assertEqual(np.argmax(full[school]), 0)
        # Taking fixture_beta as truth provides a counterexample to the claim
        # that a residual anchored to GPT cannot make a correct answer wrong.

    def test_source_concentration_is_only_public_overlap_not_raw_count(self):
        case = compiled()
        self.assertEqual(case["scenario_features"][0, 5], 1.0)  # school/birth routes share relation source
        self.assertEqual(case["scenario_features"][1, 5], 0.0)  # unresolved remainder has no routes
        packet = fixture()
        packet["evidence"]["sources"].append({"source_id": "unused", "author_id": "opaque_other", "host_actor_id": "opaque_other",
                                                 "at": "2026-01-04T00:00:00Z", "text": "Unrelated public fixture."})
        rehash(packet)
        np.testing.assert_array_equal(case["scenario_features"], compiled(packet)["scenario_features"])

    def test_evidence_field_experts_are_not_partition_weighted(self):
        case = compiled()
        _, calibrated = extension.infer_case(case, [0] * 6, 1)
        np.testing.assert_allclose(calibrated["scenario_weights"], case["hypothesis_prior"], atol=1e-15)
        theta = model_with(**{"relation:education_institution:classmate:historical_overlap": 2,
                             "relation:birth_year:classmate:near_age": .7})["coefficients"]
        _, old = core._infer_case(case, theta)
        self.assertGreater(abs(old["scenario_weights"][0] - calibrated["scenario_weights"][0]), 1e-3)

    def test_oof_fit_predict_and_leakage_rejection(self):
        packets = [fixture("engineering_oof_A"), fixture("engineering_oof_B")]
        labels = [fit_labels(p) for p in packets]
        worlds = [p["queries"]["world_id"] for p in packets]
        records = []
        for i, packet in enumerate(packets):
            other = 1 - i
            base = core.fit([packets[other]], [labels[other]], [worlds[other]], purpose="engineering_fixture")
            records.append({"packet": packet, "base_model": base, "labels": labels[i]})
        gate = extension.fit_oof(records, worlds, purpose="engineering_fixture")
        self.assertEqual(gate["training_world_ids"], sorted(worlds))
        self.assertLessEqual(gate["fitted_objective"], gate["exact_identity_objective"] + 1e-10)
        self.assertFalse(gate["actual_performance_claim"])
        fixed_q_config = extension.default_config(); fixed_q_config["gate_features"] = []
        fixed_q = extension.fit_oof(records, worlds, purpose="engineering_fixture", config=fixed_q_config)
        self.assertEqual(fixed_q["gate_coefficients"], [0.0] * len(extension.FEATURES))
        base = core.fit(packets, labels, worlds, purpose="engineering_fixture")
        out = extension.predict(gate, base, fixture("engineering_new_C"), evaluation_mode="engineering_fixture")
        self.assertEqual(len(out["prediction"]["probabilities"]), 7)
        contaminated = copy.deepcopy(records)
        contaminated[0]["base_model"]["training_world_ids"].append(worlds[0])
        with self.assertRaisesRegex(ValueError, "exactly the other"):
            extension.fit_oof(contaminated, worlds, purpose="engineering_fixture")
        corrupted = copy.deepcopy(records)
        corrupted[0]["labels"]["query_packet_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "does not bind"):
            extension.fit_oof(corrupted, worlds, purpose="engineering_fixture")
        with self.assertRaisesRegex(ValueError, "Actual and fixture origins"):
            extension.fit_oof(records, worlds, purpose="development")
        with self.assertRaisesRegex(ValueError, "refitted on exactly"):
            extension.predict(gate, records[0]["base_model"], fixture("engineering_new_C"), evaluation_mode="engineering_fixture")


if __name__ == "__main__":
    unittest.main()
