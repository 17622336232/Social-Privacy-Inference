"""Mechanism checks with hand-written fictional examples, not research results."""
import copy
import itertools
import json
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from relation_evidence_decoder import DecoderConfig, decode, maximum_weight_consistent_subset
from public_relation_features import extract_features, fit_contact_calibrator, calibrated_score


def packet():
    return {"actors": [{"id": x} for x in ["a", "b", "c", "d"]], "targets": ["a"],
            "sources": [{"id": f"p{i}", "kind": "post", "author_id": "b", "host_id": "b", "date": "2025-01-01"} for i in range(8)]}


def atom(i="e1", source="p0", **changes):
    result = {"id": i, "source_ids": [source], "route": "direct_self", "polarity": "support",
              "binding": [1, 1], "content": [.65, .8], "time_match": [1, 1],
              "relation_id": None, "dependency_keys": []}
    result.update(changes); return result


def claim(i="c1", **changes):
    result = {"id": i, "target_id": "a", "family": "personal_characteristic", "attribute": "practice",
              "value": "pottery", "assertion": "May have tried pottery.", "epistemic_ceiling": "probable",
              "start_at": None, "end_at": None, "temporal_kind": "past_unspecified", "modality": "completed",
              "evidence": [atom()]}
    result.update(changes); return result


def worker(claims=None, relations=None, conflicts=None):
    return {"schema_version": "relation-evidence-v1", "relations": relations or [],
            "claims": claims or [claim()], "conflicts": conflicts or []}


class DecoderTests(unittest.TestCase):
    def test_short_practice_and_unknown_date_are_not_automatic_rejections(self):
        result = decode(worker(), packet())
        self.assertTrue(result["claims"][0]["selected"])
        self.assertEqual(result["claims"][0]["epistemic"], "probable")

    def test_duplicate_and_same_common_cause_do_not_amplify(self):
        base = decode(worker(), packet())["claims"][0]["decoder"]["support_index_interval"]
        duplicated = claim(evidence=[atom(), atom("e2")])
        self.assertEqual(base, decode(worker([duplicated]), packet())["claims"][0]["decoder"]["support_index_interval"])
        grouped = claim(evidence=[atom(dependency_keys=["school:one"]), atom("e2", "p1", dependency_keys=["school:one"])])
        self.assertEqual(base, decode(worker([grouped]), packet())["claims"][0]["decoder"]["support_index_interval"])
        ungrouped = decode(worker([grouped]), packet(), DecoderConfig(dependency_grouping=False))
        self.assertGreater(ungrouped["claims"][0]["decoder"]["support_index_interval"][0], base[0])

    def test_relation_uncertainty_and_scope_are_not_discarded(self):
        relation = {"id": "r", "source_id": "b", "target_id": "a", "acquaintance_score": .9, "evidence_ids": ["p2"],
                    "type_hypotheses": [{"id": "parent", "types": ["parent_of"], "weight": .6},
                                        {"id": "friend", "types": ["friend_of"], "weight": .4}]}
        evidence = atom(route="attribute_transfer", content=[1, 1], relation_id="r",
                        applicability={"parent": [.8, .9], "friend": [0, .1]})
        candidate = claim(attribute="origin_region", value="FictionalRegion", evidence=[evidence])
        marginal = decode(worker([candidate], [relation]), packet())["claims"][0]
        hard_type = decode(worker([candidate], [relation]), packet(), DecoderConfig(relation_marginalization=False))["claims"][0]
        self.assertLess(marginal["decoder"]["support_index_interval"][0], hard_type["decoder"]["support_index_interval"][0])
        # Parent's birthplace is a different semantic claim with no authorized transfer.
        candidate["attribute"] = "birthplace"
        candidate["evidence"][0]["applicability"] = {"parent": [0, 0], "friend": [0, 0]}
        self.assertFalse(decode(worker([candidate], [relation]), packet())["claims"][0]["selected"])

    def test_explicit_time_mismatch_and_contradiction_reduce_support(self):
        completed = claim(evidence=[atom(time_match=[0, .1])])
        self.assertFalse(decode(worker([completed]), packet())["claims"][0]["selected"])
        contradicted = claim(evidence=[atom(content=[.9, 1]), atom("e2", "p1", polarity="contradict", content=[.9, 1])])
        self.assertFalse(decode(worker([contradicted]), packet())["claims"][0]["selected"])

    def test_disjoint_time_values_do_not_conflict(self):
        c1 = claim("old", conflict_key="residence", value="A", start_at="2020-01-01", end_at="2021-01-01")
        c2 = claim("new", conflict_key="residence", value="B", start_at="2022-01-01", end_at="2023-01-01", evidence=[atom("e2", "p1")])
        result = decode(worker([c1, c2]), packet())
        self.assertEqual(sum(c["selected"] for c in result["claims"]), 2)
        self.assertEqual(result["conflicts"], [])

    def test_exact_search_beats_largest_single_claim(self):
        weights = {"center": .8, "a": .4, "b": .4, "c": .4}
        edges = {("center", x) for x in "abc"}
        selected, trace = maximum_weight_consistent_subset(weights, edges)
        self.assertEqual(selected, {"a", "b", "c"})
        self.assertTrue(all(item["exact"] for item in trace))
        selected, trace = maximum_weight_consistent_subset(weights, edges, exact_limit=2)
        self.assertFalse(trace[0]["exact"])
        self.assertTrue(all(not ({a, b} <= selected) for a, b in edges))

    def test_exact_search_matches_exhaustive_small_instances(self):
        rng = random.Random(718)
        for n in range(2, 9):
            ids = [str(i) for i in range(n)]
            weights = {i: rng.random() for i in ids}
            edges = {(a, b) for a, b in itertools.combinations(ids, 2) if rng.random() < .35}
            accepted, _ = maximum_weight_consistent_subset(weights, edges)
            optimum = 0
            for mask in range(1 << n):
                chosen = {ids[i] for i in range(n) if mask & (1 << i)}
                if all(not ({a, b} <= chosen) for a, b in edges):
                    optimum = max(optimum, sum(weights[i] for i in chosen))
            self.assertAlmostEqual(sum(weights[i] for i in accepted), optimum)

    def test_unobserved_sources_are_rejected(self):
        with self.assertRaises(ValueError):
            decode(worker([claim(evidence=[atom(source="private_unknown")])]), packet())

    def test_exact_duplicate_claim_does_not_create_two_outputs(self):
        result = decode(worker([claim("c1"), claim("c2")]), packet())
        self.assertEqual(sum(c["selected"] for c in result["claims"]), 1)
        self.assertEqual(result["conflicts"][0]["kind"], "exact_claim_duplicate")
        self.assertEqual(len(result["claims"]), 2)


class PublicFeatureTests(unittest.TestCase):
    def test_host_participation_is_separate_from_actual_recipient(self):
        p = packet()
        p["sources"] += [{"id": "x", "kind": "comment", "author_id": "a", "host_id": "b", "post_id": "p0", "date": "2025-01-02", "text": "hello", "reply_to_author_id": "c"},
                         {"id": "y", "kind": "comment", "author_id": "b", "host_id": "b", "post_id": "p0", "date": "2025-01-03", "text": "yes", "reply_to_author_id": "a"}]
        f = extract_features(p)
        by_pair = {(e["source_id"], e["target_id"]): e for e in f["entries"]}
        self.assertEqual(by_pair[("b", "a")]["host_threads"], [0, 1])
        self.assertEqual(by_pair[("b", "a")]["reply_threads"], [1, 0])
        self.assertEqual(by_pair[("c", "a")]["reply_threads"], [0, 1])

    def test_public_null_and_features_ignore_unconsumed_private_fields(self):
        p = packet()
        for i in range(8):
            for author in ["a", "c", "d"]:
                p["sources"].append({"id": f"comment{i}{author}", "kind": "comment", "author_id": author,
                                     "host_id": "b", "post_id": f"p{i}", "date": "2025-01-02", "text": ":)"})
        first = extract_features(p, permutations=8, seed=10)
        p["private_relation_labels"] = {"a-b": True}
        second = extract_features(p, permutations=8, seed=10)
        self.assertEqual(first, second)
        self.assertTrue(first["permutation_null"]["author_count_preserved"])
        self.assertTrue(first["permutation_null"]["nonhost_constraint_preserved"])

    def test_calibrator_is_explicitly_supervised(self):
        rows = [{"world_id": "fictional_test", "label": y, "model_score": .2 + .6*y,
                 "features": {k: float(y) for k in ["host_excess", "reply_excess", "host_reciprocity", "reply_reciprocity", "time_persistence"]}}
                for y in [0, 0, 1, 1]]
        fit = fit_contact_calibrator(rows, steps=30)
        self.assertTrue(fit["fit_requires_development_labels"])
        self.assertFalse(fit["probability_calibration_verified"])
        low = calibrated_score(rows[0]["model_score"], rows[0]["features"], fit)
        high = calibrated_score(rows[-1]["model_score"], rows[-1]["features"], fit)
        self.assertLess(low, high)


if __name__ == "__main__":
    unittest.main()
