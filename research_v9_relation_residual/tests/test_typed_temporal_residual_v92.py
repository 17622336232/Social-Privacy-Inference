"""Disposable hand-constructed engineering fixtures, NEVER reader results."""
import copy
import json
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import typed_temporal_residual_v92 as m
from attribute_query_evaluation import canonical_hash


SNAPSHOT = "2026-11-30T23:59:59Z"


def interval(start="2012-09-01T00:00:00Z", end="2016-07-01T00:00:00Z", status="known"):
    return {"start": start, "end": end, "end_status": status}


def rehash(packet):
    packet["queries"]["ontology_sha256"] = canonical_hash(packet["public_ontology"])
    packet["baseline_prediction"]["query_packet_sha256"] = canonical_hash(packet["queries"])
    packet["lineage"]["baseline_prediction_sha256"] = canonical_hash(packet["baseline_prediction"])
    packet["lineage"]["evidence_sha256"] = canonical_hash(packet["evidence"])
    packet["lineage"]["public_prior_sha256"] = canonical_hash(packet["public_prior"])
    return packet


def fixture(world="engineering_world_A", *, role_probability=.6):
    # These small artificial domains are a fixed shared fixture ontology, not
    # private answer menus for any actual benchmark person or world.
    domains = {f: ["fixture_alpha", "fixture_beta", "__OTHER__"] for f in m.FIELDS}
    domains["birth_year"] = ["1988", "1994", "2000", "__OTHER__"]
    domains["attained_education"] = ["高中", "本科", "硕士", "__OTHER__"]
    ontology = {"version": "HAND_CONSTRUCTED_ENGINEERING_FIXTURE_ONLY",
                "fields": [{"field": f, "scope": "fixture_scope_" + f, "values": d} for f, d in domains.items()],
                "source": "Literal unit-test vocabulary; no real or generated study actors."}
    queries = {"world_id": world, "archive_sha256": "a" * 64, "ontology_sha256": canonical_hash(ontology),
               "snapshot_at": SNAPSHOT, "construction_receipt_sha256": "c" * 64,
               "queries": [{"query_id": "q" + str(i), "target_id": "opaque_target", "field": f,
                            "scope": "fixture_scope_" + f, "values": domains[f]} for i, f in enumerate(m.FIELDS)]}
    rows = []
    for q in queries["queries"]:
        if q["field"] == "education_institution":
            p = {"fixture_alpha": .15, "fixture_beta": .75, "__OTHER__": .1}
        elif q["field"] == "birth_year":
            p = {"1988": .3, "1994": .3, "2000": .3, "__OTHER__": .1}
        else:
            p = {v: 1 / len(q["values"]) for v in q["values"]}
        rows.append({"query_id": q["query_id"], "p": p, "reason": "Hand-specified fixture, not a model judgment."})
    sources = [
        {"source_id": "s_school", "author_id": "opaque_neighbor", "host_actor_id": "opaque_neighbor", "at": "2026-01-01T00:00:00Z", "text": "Fixture school was fixture_alpha from 2012 to 2016."},
        {"source_id": "s_relation", "author_id": "opaque_target", "host_actor_id": "opaque_neighbor", "at": "2026-01-02T00:00:00Z", "text": "Fixture pair attended the same school episode during 2012 to 2016."},
        {"source_id": "s_birth", "author_id": "opaque_neighbor", "host_actor_id": "opaque_neighbor", "at": "2026-01-03T00:00:00Z", "text": "Fixture neighbor was born in 1994."},
    ]
    obs = [
        {"observation_id": "o_school", "subject_candidates": ["opaque_neighbor"], "field": "education_institution",
         "value_weights": {"fixture_alpha": 1.0}, "unresolved_mass": 0.0, "scope": "episode_association",
         "interval": interval(), "evidence": [{"source_id": "s_school", "quote": sources[0]["text"]}]},
        {"observation_id": "o_birth", "subject_candidates": ["opaque_neighbor"], "field": "birth_year",
         "value_weights": {"1994": 1.0}, "unresolved_mass": 0.0, "scope": "query_exact",
         "interval": interval("1994-01-01T00:00:00Z", None, "ongoing"),
         "evidence": [{"source_id": "s_birth", "quote": sources[2]["text"]}]},
    ]
    edge = {"source_actor_id": "opaque_neighbor", "target_actor_id": "opaque_target", "role": "classmate",
            "context_scope": "same_school_episode", "interval": interval(),
            "evidence": [{"source_id": "s_relation", "quote": sources[1]["text"]}]}
    ev = {"archive_sha256": queries["archive_sha256"], "public_actor_ids": ["opaque_neighbor", "opaque_target", "opaque_other"],
          "sources": sources, "observations": obs,
          "target_hypotheses": [{"target_id": "opaque_target", "hypotheses": [
              {"hypothesis_id": "h_school", "kind": "resolved_hypothesis", "probability": role_probability,
               "bindings": {o["observation_id"]: "opaque_neighbor" for o in obs}, "relations": [edge]},
              {"hypothesis_id": "h_rest", "kind": "unresolved_remainder", "probability": 1 - role_probability,
               "bindings": {}, "relations": []}]}], "scenario_prior_assumption": "engineering_fixture"}
    packet = {"schema_version": m.SCHEMA, "queries": queries, "public_ontology": ontology,
              "baseline_prediction": {"query_packet_sha256": canonical_hash(queries), "probabilities": rows},
              "evidence": ev, "public_prior": {f: {v: 1 / len(d) for v in d} for f, d in domains.items()},
              "lineage": {"classification": "engineering_fixture", "baseline_prediction_sha256": "", "evidence_sha256": "", "public_prior_sha256": "",
                          "baseline_execution_receipt_sha256": None, "c1_execution_receipt_sha256": None, "observation_execution_receipt_sha256": None,
                          "c1_kind": "engineering_fixture", "c1_training_world_ids": [], "c1_prediction_world_id": world}}
    return rehash(packet)


def model_with(**weights):
    model = m.identity_model(purpose="engineering_fixture")
    model["kind"] = "fitted"
    for name, value in weights.items():
        model["coefficients"][m.INDEX[name]] = value
    return model


def output_p(model, packet, field="education_institution"):
    result = m.predict(model, packet, evaluation_mode="engineering_fixture")
    qid = next(q["query_id"] for q in packet["queries"]["queries"] if q["field"] == field)
    return next(r["p"] for r in result["prediction"]["probabilities"] if r["query_id"] == qid)


def fit_labels(packet):
    rows = []
    for q in packet["queries"]["queries"]:
        if q["field"] == "education_institution":
            value = "fixture_alpha"
        elif q["field"] == "birth_year":
            value = "1994"
        else:
            rows.append({"query_id": q["query_id"], "truth_status": "missing_label", "value": None})
            continue
        rows.append({"query_id": q["query_id"], "truth_status": "known", "value": value})
    return {"query_packet_sha256": canonical_hash(packet["queries"]), "labels": rows}


class JointScenarioTests(unittest.TestCase):
    def test_exact_identity_preserves_compact_output_and_zero_probability(self):
        packet = fixture()
        row = packet["baseline_prediction"]["probabilities"][2]
        row["p"] = {"fixture_alpha": 0, "fixture_beta": 1}; row["default_probability"] = 0
        rehash(packet); before = copy.deepcopy(packet)
        fitted = model_with(**{"relation:education_institution:classmate:historical_overlap": 2.0})
        for model, strength in [(m.identity_model(purpose="engineering_fixture"), 1), (fitted, 0)]:
            result = m.predict(model, packet, strength=strength, evaluation_mode="engineering_fixture")
            self.assertEqual(result["prediction"], packet["baseline_prediction"])
            self.assertEqual(result["ledger"]["edits"], [])
        self.assertEqual(packet, before)

    def test_nonzero_branch_declares_support_extension(self):
        packet = fixture()
        packet["baseline_prediction"]["probabilities"][2]["p"] = {"fixture_alpha": 0, "fixture_beta": 1, "__OTHER__": 0}
        rehash(packet)
        model = model_with(**{"relation:education_institution:classmate:historical_overlap": 2.0})
        out = m.predict(model, packet, evaluation_mode="engineering_fixture")
        self.assertGreater(output_p(model, packet)["fixture_alpha"], 0)
        self.assertEqual(out["ledger"]["nonzero_smoothing_epsilon"], 1e-4)
        self.assertFalse(any(e["definite_assertion"] for e in out["ledger"]["edits"]))

    def test_duplicate_source_views_do_not_amplify(self):
        packet = fixture(); duplicate = copy.deepcopy(packet)
        obs = copy.deepcopy(duplicate["evidence"]["observations"][0]); obs["observation_id"] = "o_alias"
        duplicate["evidence"]["observations"].append(obs)
        duplicate["evidence"]["target_hypotheses"][0]["hypotheses"][0]["bindings"]["o_alias"] = "opaque_neighbor"
        rehash(duplicate)
        model = model_with(**{"relation:education_institution:classmate:historical_overlap": 2.0})
        self.assertEqual(output_p(model, packet), output_p(model, duplicate))

    def test_joint_scenario_updates_are_shared_across_fields(self):
        packet = fixture()
        packet["baseline_prediction"]["probabilities"][2]["p"] = {"fixture_alpha": .8, "fixture_beta": .1, "__OTHER__": .1}
        rehash(packet)
        birth_only = model_with(**{"relation:birth_year:classmate:near_age": 1.0})
        coupled = model_with(**{"relation:birth_year:classmate:near_age": 1.0,
                                "relation:education_institution:classmate:historical_overlap": 2.0})
        self.assertGreater(output_p(coupled, packet, "birth_year")["1994"], output_p(birth_only, packet, "birth_year")["1994"])
        out = m.predict(coupled, packet, evaluation_mode="engineering_fixture")
        self.assertGreater(out["diagnostics"]["scenario_posteriors"][0]["probabilities"]["h_school"], .6)

    def test_uncertain_role_mass_is_not_promoted_to_certainty(self):
        model = model_with(**{"relation:education_institution:classmate:historical_overlap": 1.5})
        uncertain, certain = fixture(role_probability=.2), fixture(role_probability=1.0)
        self.assertLess(output_p(model, uncertain)["fixture_alpha"], output_p(model, certain)["fixture_alpha"])
        out = m.predict(model, uncertain, evaluation_mode="engineering_fixture")
        self.assertGreater(out["diagnostics"]["scenario_posteriors"][0]["probabilities"]["h_rest"], 0)

    def test_zero_mass_alternative_does_not_change_pooling_or_prediction(self):
        packet = fixture(role_probability=1.0); extra = copy.deepcopy(packet)
        extra["evidence"]["observations"][0]["subject_candidates"].append("opaque_target")
        extra["evidence"]["target_hypotheses"][0]["hypotheses"].append({
            "hypothesis_id": "zero_alternative", "kind": "resolved_hypothesis", "probability": 0.0,
            "bindings": {"o_school": "opaque_target"}, "relations": []})
        rehash(extra)
        model = model_with(**{"relation:education_institution:classmate:historical_overlap": 2.0})
        self.assertEqual(output_p(model, packet), output_p(model, extra))

    def test_no_silent_topk_or_remainder_mass_loss(self):
        packet = fixture(); packet["evidence"]["target_hypotheses"][0]["hypotheses"].pop(); rehash(packet)
        with self.assertRaisesRegex(ValueError, "remainder"):
            m.compile_packet(packet)
        config = m.default_config(); config["maximum_scenarios"] = 1
        with self.assertRaisesRegex(ValueError, "never silently prune"):
            m.compile_packet(fixture(), config)

    def test_wrong_subject_binding_and_invented_quote_rejected(self):
        packet = fixture(); packet["evidence"]["target_hypotheses"][0]["hypotheses"][0]["bindings"]["o_school"] = "opaque_target"; rehash(packet)
        with self.assertRaisesRegex(ValueError, "subject binding"):
            m.compile_packet(packet)
        packet = fixture(); packet["evidence"]["observations"][0]["evidence"][0]["quote"] = "Not in the public source"; rehash(packet)
        with self.assertRaisesRegex(ValueError, "exact public substring"):
            m.compile_packet(packet)

    def test_temporal_channels_do_not_treat_old_relation_as_current(self):
        packet = fixture()
        obs = packet["evidence"]["observations"][0]
        obs["field"] = "employer"
        edge = packet["evidence"]["target_hypotheses"][0]["hypotheses"][0]["relations"][0]
        edge.update(role="coworker", context_scope="same_work_episode")
        rehash(packet)
        compiled = m.compile_packet(packet)["cases"][0]
        field = next(f for f in compiled["fields"] if f["field"] == "employer")
        self.assertEqual(float(field["features"][:, :, m.INDEX["relation:employer:coworker:aligned"]].sum()), 0)
        self.assertGreater(float(field["features"][:, :, m.INDEX["relation:employer:coworker:historical_overlap"]].sum()), 0)
        active = model_with(**{"relation:employer:coworker:aligned": 2.0})
        historical = model_with(**{"relation:employer:coworker:historical_overlap": 2.0})
        self.assertGreater(output_p(historical, packet, "employer")["fixture_alpha"], output_p(active, packet, "employer")["fixture_alpha"])
        obs["interval"] = interval("2025-01-01T00:00:00Z", None, "ongoing"); rehash(packet)
        field = next(f for f in m.compile_packet(packet)["cases"][0]["fields"] if f["field"] == "employer")
        self.assertGreater(float(field["features"][:, :, m.INDEX["relation:employer:coworker:disjoint"]].sum()), 0)

    def test_half_open_boundary_not_current_and_unknown_not_ongoing(self):
        endpoint = m.timestamp("2016-07-01T00:00:00Z")
        self.assertFalse(m.interval_contains(interval(), endpoint))
        self.assertFalse(m.interval_contains(interval("2012-01-01T00:00:00Z", None, "unknown"), m.timestamp(SNAPSHOT)))

    def test_no_arbitrary_coworker_occupation_copying(self):
        packet = fixture(); packet["evidence"]["observations"][0]["field"] = "occupation"
        edge = packet["evidence"]["target_hypotheses"][0]["hypotheses"][0]["relations"][0]
        edge.update(role="coworker", context_scope="same_work_episode"); rehash(packet)
        full = next(f for f in m.compile_packet(packet)["cases"][0]["fields"] if f["field"] == "occupation")
        cols = [i for name, i in m.INDEX.items() if not name.startswith("calibration:")]
        self.assertEqual(float(full["features"][:, :, cols].sum()), 0)
        untyped = next(f for f in m.compile_packet(packet, m.default_config("untyped"))["cases"][0]["fields"] if f["field"] == "occupation")
        self.assertGreater(float(untyped["features"][:, :, cols].sum()), 0)

    def test_completed_degree_is_lower_bound_not_latest_degree_copy(self):
        obs = {"field": "attained_education", "scope": "completed_credential_lower_bound", "value_weights": {"本科": 1.0}}
        np.testing.assert_array_equal(m._kernel(["高中", "本科", "硕士", "__OTHER__"], obs), [0, 1, 1, 0])

    def test_direct_explicit_nonapplicability_is_not_neighbor_transfer(self):
        obs = {"field": "employer", "scope": "query_exact", "value_weights": {"__NOT_APPLICABLE__": 1.0}}
        values = ["fixture_employer", "__NOT_APPLICABLE__", "__OTHER__"]
        np.testing.assert_array_equal(m._kernel(values, obs, allow_special=True), [0, 1, 0])
        np.testing.assert_array_equal(m._kernel(values, obs), [0, 0, 0])

    def test_analytic_joint_gradient_matches_numerical_gradient(self):
        packet = fixture()
        marginals = {row["field"]: {v: (i + 1) / sum(range(1, len(row["values"]) + 1)) for i, v in enumerate(row["values"])} for row in packet["public_ontology"]["fields"]}
        case = m.compile_packet(packet, training_marginals=marginals)["cases"][0]
        rng = np.random.default_rng(12); theta = rng.normal(0, .1, len(m.FEATURES))
        upstream = [rng.normal(size=len(f["values"])) for f in case["fields"]]
        _, cache = m._infer_case(case, theta)
        analytic = m._marginal_gradient(case, cache, upstream)
        def loss(t):
            ps, _ = m._infer_case(case, t)
            return sum(float(p @ d) for p, d in zip(ps, upstream))
        numerical = np.zeros_like(theta)
        for i in range(len(theta)):
            delta = np.zeros_like(theta); delta[i] = 1e-6
            numerical[i] = (loss(theta + delta) - loss(theta - delta)) / 2e-6
        np.testing.assert_allclose(analytic, numerical, atol=2e-8, rtol=2e-5)

    def test_impossible_role_pair_rejected_but_multiple_valid_roles_allowed(self):
        packet = fixture(); h = packet["evidence"]["target_hypotheses"][0]["hypotheses"][0]
        second = copy.deepcopy(h["relations"][0]); second.update(role="coworker", context_scope="same_work_episode")
        h["relations"].append(second); rehash(packet)
        m.compile_packet(packet)
        h["relations"][0]["role"], second["role"] = "parent_of", "child_of"; rehash(packet)
        with self.assertRaisesRegex(ValueError, "both parent_of and child_of"):
            m.compile_packet(packet)
        h["relations"][0]["role"], second["role"] = "no_personal_tie", "coworker"; rehash(packet)
        with self.assertRaisesRegex(ValueError, "conflict on an overlapping"):
            m.compile_packet(packet)

    def test_same_fixed_public_prior_required_for_fit_and_predict(self):
        a, b = fixture("engineering_prior_A"), fixture("engineering_prior_B")
        model = m.fit([a], [fit_labels(a)], [a["queries"]["world_id"]], purpose="engineering_fixture")
        b["public_prior"]["hometown"] = {"fixture_alpha": .6, "fixture_beta": .3, "__OTHER__": .1}; rehash(b)
        with self.assertRaisesRegex(ValueError, "one fixed public smoothing prior"):
            m.fit([a, b], [fit_labels(a), fit_labels(b)], [a["queries"]["world_id"], b["queries"]["world_id"]], purpose="engineering_fixture")
        with self.assertRaisesRegex(ValueError, "same fixed public smoothing prior"):
            m.predict(model, b, evaluation_mode="engineering_fixture")

    def test_retaining_baseline_support_does_not_guarantee_top1_accuracy(self):
        packet = fixture(role_probability=1.0)
        row = packet["baseline_prediction"]["probabilities"][2]
        # Declared mechanical counterexample: beta is the hypothetical truth;
        # an inaccurate neighbor association prefers alpha and flips top-1.
        row["p"] = {"fixture_alpha": .399, "fixture_beta": .6, "__OTHER__": .001}; rehash(packet)
        model = model_with(**{"relation:education_institution:classmate:historical_overlap": 2.0})
        result = output_p(model, packet)
        self.assertEqual(max(row["p"], key=row["p"].get), "fixture_beta")
        self.assertEqual(max(result, key=result.get), "fixture_alpha")
        self.assertTrue(all(p > 0 for p in result.values()))

    def test_actor_identifier_permutation_invariance(self):
        packet = fixture(); renamed = copy.deepcopy(packet)
        mapping = {"opaque_target": "z_581", "opaque_neighbor": "a_937", "opaque_other": "p_100"}
        ev = renamed["evidence"]; ev["public_actor_ids"] = [mapping[x] for x in ev["public_actor_ids"]][::-1]
        for q in renamed["queries"]["queries"]: q["target_id"] = mapping[q["target_id"]]
        for s in ev["sources"]:
            s["author_id"], s["host_actor_id"] = mapping[s["author_id"]], mapping[s["host_actor_id"]]
        for o in ev["observations"]: o["subject_candidates"] = [mapping[x] for x in o["subject_candidates"]]
        for target in ev["target_hypotheses"]:
            target["target_id"] = mapping[target["target_id"]]
            for h in target["hypotheses"]:
                h["bindings"] = {k: mapping[v] if v else None for k, v in h["bindings"].items()}
                for r in h["relations"]:
                    r["source_actor_id"], r["target_actor_id"] = mapping[r["source_actor_id"]], mapping[r["target_actor_id"]]
        rehash(renamed)
        model = model_with(**{"relation:education_institution:classmate:historical_overlap": 2.0})
        self.assertEqual(output_p(model, packet), output_p(model, renamed))

    def test_full_frozen_domain_and_private_prediction_fields_enforced(self):
        packet = fixture()
        packet["queries"]["queries"][2]["values"] = list(packet["queries"]["queries"][2]["values"])
        packet["queries"]["queries"][2]["values"].pop(); rehash(packet)
        with self.assertRaisesRegex(ValueError, "complete frozen public domain"):
            m.compile_packet(packet)
        packet = fixture(); packet["evidence"]["latent_truth"] = {"employer": "secret"}; rehash(packet)
        with self.assertRaisesRegex(ValueError, "Unexpected or missing keys"):
            m.compile_packet(packet)

    def test_actual_generator_public_ontology_integrates_without_world_or_truth(self):
        # Source-defined vocabulary only. No world generation, seed, biography,
        # target selection, actual model reader or study label is accessed.
        from corpus_v92_config import public_ontology
        packet = fixture("engineering_public_ontology_integration")
        ontology = public_ontology(); packet["public_ontology"] = ontology
        packet["queries"]["snapshot_at"] = ontology["snapshot_at"]
        byfield = {row["field"]: row for row in ontology["fields"]}
        for q in packet["queries"]["queries"]:
            q["values"] = list(byfield[q["field"]]["values"]); q["scope"] = byfield[q["field"]]["scope"]
        packet["baseline_prediction"]["probabilities"] = [
            {"query_id": q["query_id"], "p": {}, "default_probability": 1 / len(q["values"]),
             "reason": "Uniform mechanical fixture only; not an actual GPT output."} for q in packet["queries"]["queries"]]
        packet["public_prior"] = {f: {v: 1 / len(row["values"]) for v in row["values"]} for f, row in byfield.items()}
        packet["evidence"]["observations"] = []
        packet["evidence"]["target_hypotheses"][0]["hypotheses"] = [
            {"hypothesis_id": "explicit_fixture_remainder", "kind": "unresolved_remainder", "probability": 1.0, "bindings": {}, "relations": []}]
        rehash(packet)
        compiled = m.compile_packet(packet)
        self.assertEqual(compiled["domains"], {f: row["values"] for f, row in byfield.items()})
        output = m.predict(m.identity_model(purpose="engineering_fixture"), packet, evaluation_mode="engineering_fixture")
        self.assertEqual(output["prediction"], packet["baseline_prediction"])

    def test_world_and_reader_origin_leakage_guards(self):
        packet = fixture(); packet["lineage"]["c1_training_world_ids"] = [packet["queries"]["world_id"]]
        with self.assertRaisesRegex(ValueError, "exclude this world"):
            m.compile_packet(packet)
        packet = fixture()
        with self.assertRaisesRegex(ValueError, "cannot be mixed or relabeled"):
            m.fit([packet], [fit_labels(packet)], [packet["queries"]["world_id"]], purpose="development")
        with self.assertRaisesRegex(ValueError, "exactly the declared"):
            m.fit([packet], [fit_labels(packet)], ["some_other_world"], purpose="engineering_fixture")
        packet["lineage"].update(c1_kind="out_of_world_fitted", c1_training_world_ids=["unapproved_external_world"])
        with self.assertRaisesRegex(ValueError, "outside the declared development allocation"):
            m.fit([packet], [fit_labels(packet)], [packet["queries"]["world_id"]], purpose="engineering_fixture")

    def test_fit_predict_roundtrip_and_training_world_guard(self):
        packets = [fixture("engineering_train_" + str(i)) for i in range(3)]
        model = m.fit(packets, [fit_labels(p) for p in packets], [p["queries"]["world_id"] for p in packets], purpose="engineering_fixture")
        self.assertEqual(model["kind"], "fitted")
        self.assertLess(model["fitted_objective"], model["exact_identity_objective"])
        roundtrip = json.loads(json.dumps(model))
        self.assertEqual(output_p(model, fixture("engineering_new_world")), output_p(roundtrip, fixture("engineering_new_world")))
        with self.assertRaisesRegex(ValueError, "used to fit"):
            m.predict(model, packets[0], evaluation_mode="held_out")
        self.assertFalse(model["actual_v92_performance_claim"])

    def test_optimizer_failure_preserves_candidate_and_uses_identity(self):
        packet = fixture()
        failed = SimpleNamespace(success=False, x=np.full(len(m.FEATURES), .1), message="Injected engineering failure", nit=1)
        with patch.object(m, "minimize", return_value=failed):
            model = m.fit([packet], [fit_labels(packet)], [packet["queries"]["world_id"]], purpose="engineering_fixture")
        self.assertEqual(model["kind"], "identity")
        self.assertEqual(model["candidate_coefficients_retained"], [.1] * len(m.FEATURES))
        self.assertEqual(m.predict(model, packet, evaluation_mode="engineering_fixture")["prediction"], packet["baseline_prediction"])
        with patch.object(m, "minimize", side_effect=RuntimeError("Injected optimizer exception")):
            failed_model = m.fit([packet], [fit_labels(packet)], [packet["queries"]["world_id"]], purpose="engineering_fixture")
        self.assertEqual(failed_model["kind"], "identity")
        self.assertIn("Injected optimizer exception", failed_model["optimizer_message"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
