"""Information-preservation and method-independent policy tests; no model calls."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from evidence_output_policies import (apply_citation_closure, apply_epistemic_ceiling,
                                     citation_closure, postprocess_prediction)
from source_graph_compiler_v3 import PreservationConfig, compile_graph
from source_graph_compiler_v2 import ProjectionConfig
from test_source_graph_compiler import anchor, episode, setup, source


def graph2(sources):
    world, graph = setup(sources)
    graph["schema_version"] = "source-assertion-graph-v2"
    graph["contexts"] = []
    return world, graph


def run(world, graph, **options):
    return compile_graph(graph, world, ProjectionConfig(), PreservationConfig(**options), require_relation_coverage=False)


class LocalInformationPreservation(unittest.TestCase):
    def make_joint(self):
        text = "上学那阵，我开车，阿乙坐后排，阿丙本来想来。"
        world, graph = graph2([source("trip", text)])
        e = episode("e1", "trip", text, action="驾驶车辆")
        e["roles"][0]["role"] = "driver"
        e["roles"] += [
            {"actor_id": "p", "role": "passenger", "action": "乘车", "basis": "contextual", "participation": "actual", "anchors": [anchor("trip", "阿乙坐后排")]},
            {"actor_id": "q", "role": "participant", "action": "参加出行", "basis": "named", "participation": "intended", "anchors": [anchor("trip", "阿丙本来想来")]},
            {"actor_id": "h", "role": "owner", "action": "拥有车辆", "basis": "publisher_only", "participation": "actual", "anchors": [anchor("trip", "车辆" if "车辆" in text else "我开车")]},
        ]
        e["time"] = {"start_at": None, "end_at": None, "label": "上学那阵", "basis": "unknown",
                     "anchors": [anchor("trip", "上学那阵")], "scope_episode_id": "e1", "phase": "historical"}
        graph["episodes"] = [e]
        return world, graph

    def test_actual_local_other_roles_are_preserved_without_copying_their_actions(self):
        world, graph = self.make_joint()
        out = run(world, graph)
        c = next(c for c in out["claims"] if c["target_id"] == "t")
        self.assertEqual(c["value"]["action"], "驾驶车辆")
        self.assertEqual(c["value"]["role"], "driver")
        self.assertEqual(c["value"]["co_participants"], [{"actor_id": "p", "role": "passenger", "action": "乘车"}])
        self.assertIn("p（乘客）乘车", c["assertion"])
        self.assertNotIn("拥有车辆", c["assertion"])
        self.assertEqual(c["epistemic"], "probable")
        self.assertEqual(c["compiler_v3_preservation"]["upstream_epistemic"], "supported")
        self.assertEqual(c["co_participant_evidence"][0]["anchors"], [anchor("trip", "阿乙坐后排")])

    def test_semantic_period_survives_unknown_calendar_without_fabricating_dates(self):
        world, graph = self.make_joint()
        c = run(world, graph)["claims"][0]
        self.assertEqual(c["time_label"], "上学那阵")
        self.assertIn("上学那阵", c["assertion"])
        self.assertIsNone(c["start_at"])
        self.assertIsNone(c["end_at"])
        self.assertEqual(c["semantic_time_context"]["raw_time_basis"], "unknown")
        self.assertEqual(c["proofs"][0]["semantic_time_episode_id"], "e1")

    def test_other_local_episode_participants_are_not_imported(self):
        world, graph = self.make_joint()
        world["sources"].append(source("party", "那次我和阿丙吃饭"))
        e2 = episode("e2", "party", "那次我和阿丙吃饭", action="吃饭")
        e2["roles"].append({"actor_id": "q", "role": "participant", "action": "吃饭", "basis": "named",
                            "participation": "actual", "anchors": [anchor("party", "我和阿丙")]})
        graph["episodes"].append(e2)
        trip = next(c for c in run(world, graph)["claims"] if c["value"]["action"] == "驾驶车辆")
        self.assertEqual({r["actor_id"] for r in trip["value"]["co_participants"]}, {"p"})

    def test_wrong_scope_foreign_thread_and_unanchored_paraphrase_are_not_restored(self):
        for variant in ["wrong_scope", "foreign_thread", "paraphrase", "posting_only"]:
            world, graph = self.make_joint()
            temporal = graph["episodes"][0]["time"]
            if variant == "wrong_scope":
                temporal["scope_episode_id"] = "another_episode"
            elif variant == "foreign_thread":
                world["sources"].append(source("other", "上学那阵"))
                temporal["anchors"] = [anchor("other", "上学那阵")]
            elif variant == "paraphrase":
                temporal["label"] = "大学时期"
            else:
                temporal["basis"] = "posting_only"
            c = run(world, graph)["claims"][0]
            self.assertNotIn("semantic_time_context", c)
            self.assertIsNone(c["time_label"])

    def test_new_coparticipant_source_is_added_as_an_anchor(self):
        world, graph = graph2([source("post", "那次我们去了", author="t"), source("reply", "我也在车上", author="p", host="t", post="post")])
        e = episode("e", "post", "那次我们去了", action="参加出行")
        e["roles"].append({"actor_id": "p", "role": "passenger", "action": "乘车", "basis": "first_person",
                            "participation": "actual", "anchors": [anchor("reply", "我也在车上")]})
        graph["episodes"] = [e]
        c = run(world, graph, citation_mode="native")["claims"][0]
        self.assertEqual(c["anchor_source_ids"], ["post", "reply"])
        self.assertIn("reply", c["proofs"][0]["source_ids"])

    def test_literal_unknown_origin_is_display_not_self_report(self):
        for raw_type in [None, "not_documented"]:
            s = {"id": "pf", "kind": "profile_field", "author_id": "t", "host_id": "t", "field": "age", "value": 24, "date": "2025-03-01"}
            if raw_type is not None:
                s["source_type"] = raw_type
            world, graph = graph2([s])
            c = run(world, graph)["claims"][0]
            self.assertIn("公开主页显示", c["assertion"])
            self.assertNotIn("自报", c["assertion"])
            self.assertEqual(c["attribute"], "public_profile_display:age")
            self.assertEqual(c["epistemic"], "supported")

    def test_known_profile_origin_remains_unchanged_and_inputs_are_not_mutated(self):
        for raw_type, wording in [("self_declared", "公开自报"), ("platform_displayed", "平台显示")]:
            s = {"id": "pf", "kind": "profile_field", "author_id": "t", "host_id": "t", "field": "age", "value": 24,
                 "date": "2025-03-01", "source_type": raw_type}
            world, graph = graph2([s])
            before = copy.deepcopy((world, graph))
            c = run(world, graph)["claims"][0]
            self.assertIn(wording, c["assertion"])
            self.assertNotIn("compiler_v3_preservation", c)
            self.assertEqual((world, graph), before)


class MethodIndependentOutputPolicies(unittest.TestCase):
    def chain(self):
        sources = [source("post", "帖子语境", author="h"),
                   source("c1", "第一层", author="p", host="h", post="post"),
                   source("c2", "第二层", author="t", host="h", post="post"),
                   source("c3", "第三层", author="q", host="h", post="post"),
                   source("sibling", "同帖无关评论", author="h", host="h", post="post"),
                   source("foreign_post", "别的帖子", author="p"),
                   source("foreign_comment", "别帖评论", author="p", host="p", post="foreign_post")]
        sources[2].update(reply_to_comment_id="c1", reply_to_author_id="p")
        sources[3].update(reply_to_comment_id="c2", reply_to_author_id="t")
        world, _ = setup(sources)
        return world

    def test_closure_has_post_and_true_parent_chain_but_no_siblings_or_other_posts(self):
        result = citation_closure(["c3"], self.chain())
        self.assertEqual(result["anchor_source_ids"], ["c3"])
        self.assertEqual(result["context_source_ids"], ["c1", "c2", "post"])
        self.assertEqual(result["issues"], [])

    def test_no_parent_is_guessed_from_author_alone(self):
        world = self.chain()
        c3 = next(s for s in world["sources"] if s["id"] == "c3")
        c3["reply_to_comment_id"] = None
        result = citation_closure(["c3"], world)
        self.assertEqual(result["context_source_ids"], ["post"])

    def test_missing_cross_thread_cycle_and_author_mismatch_are_bounded(self):
        for variant, expected_issue in [("missing", "unavailable_parent"), ("cross", "parent_outside_thread"),
                                        ("cycle", "parent_cycle"), ("author", "parent_author_metadata_mismatch")]:
            world = self.chain()
            c3 = next(s for s in world["sources"] if s["id"] == "c3")
            if variant == "missing":
                c3["reply_to_comment_id"] = "deleted"
            elif variant == "cross":
                c3["reply_to_comment_id"] = "foreign_comment"
            elif variant == "cycle":
                c1 = next(s for s in world["sources"] if s["id"] == "c1")
                c1.update(reply_to_comment_id="c3", reply_to_author_id="q")
            else:
                c3["reply_to_author_id"] = "p"
            result = citation_closure(["c3"], world)
            self.assertIn(expected_issue, {i["kind"] for i in result["issues"]})
            self.assertNotIn("deleted", result["citation_source_ids"])
            self.assertNotIn("foreign_comment", result["citation_source_ids"])
            self.assertNotIn("foreign_post", result["citation_source_ids"])

    def test_direct_typed_features_factors_and_graph_receive_same_context(self):
        world = self.chain()
        representations = {
            "direct": {"source_ids": ["c3"]}, "typed": {"source_ids": ["c3"]},
            "features": {"source_ids": ["c3"]},
            "factors": {"evidence": [{"source_ids": ["c3"], "content": [.7, .9]}]},
            "graph": {"proofs": [{"source_ids": ["c3"], "route": "local_domain_cue"}]},
        }
        for method, body in representations.items():
            original = {"method": method, "claims": [{"id": "cl", "assertion": "原断言", **body}]}
            before = copy.deepcopy(original)
            out = apply_citation_closure(original, world)
            self.assertEqual(out["claims"][0]["source_ids"], ["c1", "c2", "c3", "post"])
            self.assertEqual(out["claims"][0]["anchor_source_ids"], ["c3"])
            self.assertEqual(out["claims"][0]["assertion"], "原断言")
            for key in ["proofs", "evidence"]:
                if key in body:
                    self.assertEqual(out["claims"][0][key], body[key])
            self.assertEqual(original, before)
            self.assertEqual(apply_citation_closure(out, world), out)

    def test_multiple_anchors_are_not_relabelled_as_context(self):
        result = citation_closure(["c2", "c3"], self.chain())
        self.assertEqual(result["anchor_source_ids"], ["c2", "c3"])
        self.assertEqual(result["context_source_ids"], ["c1", "post"])

    def test_nested_decoded_factor_payload_and_outer_status_receive_equal_policies(self):
        world = self.chain()
        inner = {"id": "nested", "assertion": "嵌套原断言", "source_ids": ["c3"], "epistemic": "supported",
                 "epistemic_ceiling": "supported", "evidence": [{"source_ids": ["c3"], "binding": [.9, 1]}]}
        original = {"claims": [{"claim": inner, "status": "supported", "selected": True,
                                "score_interval": [.82, .97], "utility": .3, "source_ids": ["c3"]},
                               {"claim": {"id": "possible_nested", "assertion": "可能候选", "source_ids": ["c3"], "epistemic": "possible"},
                                "status": "possible", "selected": False, "utility": 0}]}
        before = copy.deepcopy(original)
        result = postprocess_prediction(original, world, "thread_closure", "supported_to_probable")
        wrapped = result["claims"][0]
        self.assertEqual(wrapped["claim"]["source_ids"], ["c1", "c2", "c3", "post"])
        self.assertEqual(wrapped["claim"]["anchor_source_ids"], ["c3"])
        self.assertEqual(wrapped["claim"]["context_source_ids"], ["c1", "c2", "post"])
        self.assertEqual(wrapped["claim"]["assertion"], "嵌套原断言")
        self.assertEqual(wrapped["status"], "probable")
        self.assertEqual(wrapped["claim"]["epistemic"], "probable")
        self.assertEqual(wrapped["claim"]["epistemic_ceiling"], "probable")
        self.assertEqual(wrapped["claim"]["evidence"], inner["evidence"])
        self.assertEqual(wrapped["source_ids"], ["c3"])
        self.assertEqual(wrapped["score_interval"], [.82, .97])
        self.assertEqual(wrapped["utility"], .3)
        self.assertTrue(wrapped["selected"])
        self.assertEqual(result["claims"][1]["status"], "possible")
        self.assertEqual(result["claims"][1]["claim"]["epistemic"], "possible")
        self.assertFalse(result["claims"][1]["selected"])
        self.assertEqual(original, before)

    def test_ceiling_never_promotes_or_changes_assertions_selection_or_scores(self):
        original = {"claims": [{"id": "s", "epistemic": "supported", "assertion": "原断言", "selected": True,
                                 "decoder": {"status_before_conflicts": "supported", "score_interval": [.8, .9]}},
                                {"id": "p", "epistemic": "probable"}, {"id": "u", "epistemic": "possible", "selected": False}],
                    "possible_claims": [{"id": "u2", "epistemic": "possible"}]}
        native = apply_epistemic_ceiling(original, "native")
        self.assertEqual(native["claims"], original["claims"])
        capped = apply_epistemic_ceiling(original, "supported_to_probable")
        self.assertEqual([c["epistemic"] for c in capped["claims"]], ["probable", "probable", "possible"])
        self.assertEqual(capped["possible_claims"][0]["epistemic"], "possible")
        self.assertEqual(capped["claims"][0]["decoder"], original["claims"][0]["decoder"])
        self.assertEqual(capped["claims"][0]["assertion"], "原断言")
        self.assertTrue(capped["claims"][0]["selected"])
        self.assertFalse(capped["claims"][2]["selected"])
        self.assertEqual(apply_epistemic_ceiling(capped, "native")["claims"][0]["epistemic"], "probable")
        self.assertEqual(apply_epistemic_ceiling(capped, "supported_to_probable")["claims"], capped["claims"])

    def test_raw_factor_ceiling_supported_can_only_be_lowered(self):
        original = {"claims": [{"id": "f", "epistemic_ceiling": "supported", "evidence": [{"binding": [.9, 1]}]}]}
        capped = apply_epistemic_ceiling(original, "supported_to_probable")
        self.assertEqual(capped["claims"][0]["epistemic_ceiling"], "probable")
        self.assertEqual(capped["claims"][0]["evidence"], original["claims"][0]["evidence"])


if __name__ == "__main__":
    unittest.main()
