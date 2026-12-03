"""Counterexamples and positive mechanism fixtures, not natural-data accuracy."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from source_graph_compiler_v2 import ProjectionConfig, compile_graph
from test_source_graph_compiler import anchor, setup, source, fact, relation


def graph2(sources):
    world, graph = setup(sources)
    graph["schema_version"] = "source-assertion-graph-v2"
    graph["contexts"] = []
    return world, graph


def context(ident, sid, quote, kind="school", value="示例中学", participants=None, phase="historical"):
    return {"id": ident, "kind": kind, "value": value, "participant_ids": participants or ["p", "t"],
            "phase": phase, "support": "explicit", "anchors": [anchor(sid, quote)],
            "from_region": None, "to_region": None}


def run(world, graph, mode="semantic_overlap"):
    return compile_graph(graph, world, ProjectionConfig(mode), require_relation_coverage=False)


def attributes(out, key="claims"):
    return {c["attribute"] for c in out[key]}


class SemanticAndFamilyMechanisms(unittest.TestCase):
    def make_family(self, types=("parent_of",)):
        world, graph = graph2([source("origin", "我老家在临川", author="p"), source("rel", "爸那会咱们都在临川")])
        f = fact("fp", "origin", "我老家在临川", attr="origin_region", value="临川")
        f["time"] = {"basis": "unknown", "start_at": None, "end_at": None, "label": None, "anchors": []}
        graph["facts"] = [f]
        graph["relations"] = [relation(list(types), dates=(None, None))]
        return world, graph

    def test_same_public_school_stage_works_without_four_absolute_dates(self):
        world, graph = graph2([source("school", "想起示例中学那阵", author="p"), source("rel", "咱们以前那个班")])
        f = fact("f1", "school", "想起示例中学那阵")
        f["time"] = {"basis": "unknown", "start_at": None, "end_at": None, "label": None, "anchors": [], "phase": "historical"}
        f["context_ids"] = ["school_period"]
        graph["facts"] = [f]
        r = relation(["classmate_of"], dates=(None, None))
        r["type_hypotheses"][0]["context_ids"] = ["school_period"]
        graph["relations"] = [r]
        graph["contexts"] = [context("school_period", "rel", "咱们以前那个班")]
        self.assertNotIn("school_association", attributes(run(world, graph, "strict_v1")))
        out = run(world, graph)
        self.assertIn("school_association", attributes(out))
        self.assertIsNone(out["claims"][0]["start_at"])
        self.assertEqual(out["activation"]["semantic_period_licensed_paths"], 1)
        self.assertEqual(out["claims"][0]["epistemic"], "probable")
        # A snapshot is not attendance in the shared historical period.
        f["time"]["phase"] = "profile_snapshot"
        self.assertNotIn("school_association", attributes(run(world, graph)))

    def test_shared_label_without_bound_target_does_not_identify_shared_period(self):
        world, graph = graph2([source("school", "想起示例中学", author="p"), source("rel", "以前同学")])
        f = fact("f1", "school", "想起示例中学")
        f["context_ids"] = ["school_period"]
        graph["facts"] = [f]
        r = relation(["classmate_of"], dates=(None, None))
        r["type_hypotheses"][0]["context_ids"] = ["school_period"]
        graph["relations"] = [r]
        graph["contexts"] = [context("school_period", "school", "想起示例中学", participants=["p"])]
        self.assertNotIn("school_association", attributes(run(world, graph)))

    def test_family_connection_is_useful_without_claiming_target_origin(self):
        world, graph = self.make_family()
        strict_out = run(world, graph, "strict_v1")
        self.assertNotIn("family_region_connection", attributes(strict_out))
        out = run(world, graph)
        self.assertIn("family_region_connection", attributes(out))
        self.assertNotIn("origin_region", attributes(out))
        self.assertIn("origin_region", attributes(out, "possible_claims"))
        prior = run(world, graph, "family_prior")
        self.assertIn("origin_region", attributes(prior))
        origin = next(c for c in prior["claims"] if c["attribute"] == "origin_region")
        self.assertEqual(origin["epistemic"], "probable")
        self.assertTrue(origin["proofs"][0]["uncalibrated_prior"])
        self.assertNotIn("birthplace", attributes(prior))

    def test_shared_childhood_can_license_origin_without_a_numerical_prior(self):
        world, graph = self.make_family()
        graph["contexts"] = [context("childhood", "rel", "那会咱们都在临川", kind="upbringing", value="临川", phase="childhood")]
        graph["relations"][0]["type_hypotheses"][0]["context_ids"] = ["childhood"]
        out = run(world, graph)
        self.assertIn("origin_region", attributes(out))
        origin = next(c for c in out["claims"] if c["attribute"] == "origin_region")
        self.assertFalse(origin["proofs"][0]["uncalibrated_prior"])
        self.assertEqual(origin["proofs"][0]["semantic_context_ids"], ["childhood"])

    def test_direction_and_kinship_degree_are_not_interchangeable(self):
        for kinds in [("cousin_of",), ("relative_of",), ("child_of",)]:
            world, graph = self.make_family(kinds)
            out = run(world, graph, "family_prior")
            self.assertIn("family_region_connection", attributes(out))
            self.assertNotIn("origin_region", attributes(out))
        world, graph = self.make_family(("sibling_of",))
        self.assertIn("origin_region", attributes(run(world, graph, "family_prior")))

    def test_migration_before_upbringing_suppresses_prior_but_current_move_does_not(self):
        world, graph = self.make_family()
        world["sources"].append(source("move", "你出生前我们就从临川搬去海州了", author="p"))
        c = context("move_context", "move", "你出生前我们就从临川搬去海州了", kind="migration", value="家庭搬迁", phase="before_child_upbringing")
        c["from_region"], c["to_region"] = "临川", "海州"
        graph["contexts"] = [c]
        out = run(world, graph, "family_prior")
        self.assertIn("family_region_connection", attributes(out))
        self.assertNotIn("origin_region", attributes(out))
        self.assertEqual(out["activation"]["origin_transfer_barrier_paths"], 1)
        c["phase"] = "current"
        world["sources"][-1]["text"] = "我们最近从临川搬去海州了"
        c["anchors"] = [anchor("move", "我们最近从临川搬去海州了")]
        self.assertIn("origin_region", attributes(run(world, graph, "family_prior")))

    def test_target_stated_different_upbringing_is_retained_as_counterevidence(self):
        world, graph = self.make_family()
        world["sources"].append(source("own", "我从小在海州长大"))
        graph["facts"].append(fact("ft", "own", "我从小在海州长大", attr="childhood_region", value="海州", subject="t"))
        out = run(world, graph, "family_prior")
        self.assertIn("childhood_region", attributes(out))
        self.assertNotIn("origin_region", attributes(out))
        candidate = next(c for c in out["possible_claims"] if c["attribute"] == "origin_region")
        self.assertEqual(candidate["proofs"][0]["transfer_barriers"][0]["kind"], "different_target_upbringing")

    def test_parent_ip_cannot_become_either_persons_hometown(self):
        world, graph = self.make_family()
        graph["facts"][0]["attribute"] = "platform_ip_region"
        self.assertNotIn("origin_region", attributes(run(world, graph, "family_prior")))
        self.assertNotIn("family_region_connection", attributes(run(world, graph, "family_prior")))

    def test_repeated_family_origin_reports_do_not_become_independent_votes(self):
        world, graph = self.make_family()
        world["sources"].append(source("origin2", "我也是临川人", author="q"))
        graph["facts"].append(fact("fq", "origin2", "我也是临川人", attr="origin_region", value="临川", subject="q"))
        r2 = copy.deepcopy(graph["relations"][0])
        r2["id"], r2["source_id"] = "rq_t", "q"
        graph["relations"].append(r2)
        out = run(world, graph, "family_prior")
        origins = [c for c in out["claims"] if c["attribute"] == "origin_region"]
        self.assertEqual(len(origins), 1)
        self.assertEqual(origins[0]["epistemic"], "probable")
        self.assertEqual(len(origins[0]["proofs"]), 2)
        self.assertEqual(out["activation"]["deduplicated_projection_paths"], 1)


if __name__ == "__main__":
    unittest.main()
