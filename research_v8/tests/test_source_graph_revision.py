"""Structural safety fixtures; not model predictions or research outcomes."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evidence_output_policies import citation_closure
from source_graph_revision import VERSION, apply_patch, object_digest


def anchor(source, quote, field="text"):
    return {"source_id": source, "field": field, "quote": quote}


def time_value(episode=None):
    result = {"start_at": None, "end_at": None, "label": None, "basis": "unknown", "anchors": []}
    if episode:
        result["scope_episode_id"] = episode
    return result


class GraphRevisionTests(unittest.TestCase):
    def setUp(self):
        self.schema = json.loads((ROOT / "design" / "SOURCE_GRAPH_V2.schema.json").read_text())
        self.world = {"world_id": "fixture", "actors": [{"id": "a01"}, {"id": "a02"}], "targets": ["a01"],
                      "sources": [
                          {"id": "p1", "kind": "post", "author_id": "a01", "host_id": "a01",
                           "text": "我喜欢青色。今天我搭好书架。先把螺钉旋松一点。"},
                          {"id": "c1", "kind": "comment", "post_id": "p1", "author_id": "a02", "host_id": "a01",
                           "reply_to_comment_id": None, "text": "书架搭好了。"},
                          {"id": "c2", "kind": "comment", "post_id": "p1", "author_id": "a01", "host_id": "a01",
                           "reply_to_comment_id": None, "text": "是我搭的，你也帮忙了。"},
                          {"id": "p2", "kind": "post", "author_id": "a02", "host_id": "a02", "text": "另一件事情。"}]}
        self.relation = {"id": "r1", "source_id": "a02", "target_id": "a01", "acquaintance_score": 0.5,
                         "evidence_ids": ["c1"], "type_hypotheses": [
                             {"id": "h1", "types": ["unknown"], "weight": 1, "start_at": None,
                              "end_at": None, "evidence_ids": ["c1"]}]}
        self.fact = {"id": "f1", "kind": "preference", "subject_id": "a01", "attribute": "colour_preference",
                     "value": "青色", "support": "explicit", "anchors": [anchor("p1", "我喜欢青色")],
                     "binding": {"basis": "first_person", "anchors": [anchor("p1", "我喜欢青色")]},
                     "time": time_value()}
        self.cue = {"id": "cue1", "source_id": "p1", "speaker_id": "a01", "domain": "书架装配",
                    "detail": "先把螺钉旋松一点。", "cue_type": "technical_advice", "support": "implied",
                    "anchors": [anchor("p1", "先把螺钉旋松一点。") ]}
        self.graph = {"schema_version": "source-assertion-graph-v2", "world_id": "fixture",
                      "relations": [self.relation], "facts": [self.fact], "episodes": [],
                      "cues": [self.cue], "event_links": [], "contexts": []}

    def patch(self, edits=None, relations=None):
        return {"schema_version": VERSION, "world_id": "fixture", "base_sha256": object_digest(self.graph),
                "edits": edits or [], "relation_updates": relations or []}

    def edit(self, operation, collection, ident, value=None):
        result = {"op": operation, "collection": collection, "id": ident, "reason_codes": ["citation_support"]}
        if value is not None:
            result["value"] = value
        return result

    def apply(self, patch):
        return apply_patch(self.graph, patch, self.world, self.schema)

    def episode(self, ident="e1"):
        return {"id": ident, "source_id": "c1", "label": "搭书架", "support": "implied",
                "anchors": [anchor("c1", "书架搭好了")],
                "roles": [{"actor_id": "a01", "role": "agent", "action": "搭书架", "basis": "first_person",
                           "participation": "actual", "anchors": [anchor("c2", "是我搭的")]},
                          {"actor_id": "a02", "role": "participant", "action": "帮忙搭书架", "basis": "contextual",
                           "participation": "actual", "anchors": [anchor("c2", "你也帮忙了")]}],
                "state": {"value": "completed", "support": "explicit", "anchors": [anchor("c1", "书架搭好了")]},
                "time": time_value(ident), "qualifiers": []}

    def test_add_replace_remove_and_original_immutability(self):
        before = copy.deepcopy(self.graph)
        replacement = copy.deepcopy(self.cue)
        replacement["support"] = "explicit"
        added = copy.deepcopy(self.fact)
        added["id"] = "f2"
        result, report = self.apply(self.patch([
            self.edit("replace", "cues", "cue1", replacement),
            self.edit("remove", "facts", "f1"), self.edit("add", "facts", "f2", added)]))
        self.assertEqual(self.graph, before)
        self.assertTrue(report["original_unchanged"])
        self.assertEqual(result["facts"][0]["id"], "f2")
        self.assertEqual(result["cues"][0]["support"], "explicit")
        self.assertNotIn("claims", result)
        result["cues"][0]["anchors"][0]["quote"] = "mutated derivative"
        self.assertEqual(self.graph, before)

    def test_invalid_unknown_duplicate_and_overwritten_ids_rejected(self):
        cases = [
            [self.edit("add", "facts", "f1", self.fact)],
            [self.edit("remove", "facts", "missing")],
            [self.edit("replace", "facts", "f1", {**self.fact, "id": "f2"})],
            [self.edit("remove", "facts", "f1"), self.edit("add", "facts", "f1", self.fact)],
            [self.edit("add", "facts", "bad/id", {**self.fact, "id": "bad/id"})],
            [self.edit("add", "facts", "r1", {**self.fact, "id": "r1"})]]
        for edits in cases:
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                self.apply(self.patch(edits))

    def test_base_hash_and_world_identity_rejected(self):
        for key, value in (("base_sha256", "0" * 64), ("world_id", "another")):
            patch = self.patch()
            patch[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.apply(patch)

    def test_literal_anchor_and_metadata_laundering_rejected(self):
        for false_anchor in (anchor("p1", "没有出现的引文"), anchor("p1", "a01", "author_id"), anchor("missing", "anything")):
            cue = copy.deepcopy(self.cue)
            cue["anchors"] = [false_anchor]
            with self.subTest(anchor=false_anchor), self.assertRaises(ValueError):
                self.apply(self.patch([self.edit("replace", "cues", "cue1", cue)]))

    def test_arbitrary_biography_payload_rejected(self):
        variants = [{**self.fact, "value": "擅长所有领域"}, {**self.cue, "detail": "我是专业工程师"},
                    {**self.cue, "assertion": "完整画像"}]
        for item in variants:
            collection = "facts" if item["id"] == "f1" else "cues"
            with self.subTest(item=item), self.assertRaises(ValueError):
                self.apply(self.patch([self.edit("replace", collection, item["id"], item)]))
        patch = self.patch()
        patch["claims"] = []
        with self.assertRaises(ValueError):
            self.apply(patch)

    def test_sibling_support_is_allowed_and_closure_is_not_expanded(self):
        self.assertNotIn("c2", citation_closure(["c1"], self.world)["citation_source_ids"])
        graph, _ = self.apply(self.patch([self.edit("add", "episodes", "e1", self.episode())]))
        from source_graph_compiler_v3 import compile_graph
        compiled = compile_graph(graph, self.world)
        claim = next(c for c in compiled["claims"] if c["family"] == "experience")
        self.assertIn("c2", claim["anchor_source_ids"])
        self.assertIn("a02", [c["actor_id"] for c in claim["value"]["co_participants"]])
        self.assertNotIn("c2", citation_closure(["c1"], self.world)["citation_source_ids"])

    def test_episode_time_scope_and_cross_thread_anchor_rejected(self):
        wrong_scope = self.episode()
        wrong_scope["time"]["scope_episode_id"] = "other"
        cross_thread = self.episode()
        cross_thread["roles"][1]["anchors"] = [anchor("p2", "另一件事情")]
        for episode in (wrong_scope, cross_thread):
            with self.subTest(episode=episode), self.assertRaises(ValueError):
                self.apply(self.patch([self.edit("add", "episodes", "e1", episode)]))

    def test_relation_replacement_preserves_uncertainty_and_requires_quotes(self):
        relation = copy.deepcopy(self.relation)
        relation["type_hypotheses"][0]["weight"] = 0.4
        relation["type_hypotheses"].append({**copy.deepcopy(relation["type_hypotheses"][0]),
                                             "id": "h2", "weight": 0.6, "types": ["acquaintance_of"]})
        update = {"id": "r1", "value": relation, "anchors": [anchor("c1", "书架搭好了")],
                  "reason_codes": ["relation_uncertainty"]}
        graph, _ = self.apply(self.patch(relations=[update]))
        self.assertEqual([h["weight"] for h in graph["relations"][0]["type_hypotheses"]], [0.4, 0.6])
        for change in ("missing_anchor", "changed_endpoint", "extra_profile"):
            invalid = copy.deepcopy(update)
            if change == "missing_anchor": invalid["anchors"] = []
            elif change == "changed_endpoint": invalid["value"]["target_id"] = "a02"
            else: invalid["value"]["finalclaims"] = []
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.apply(self.patch(relations=[invalid]))

    def test_dangling_reference_rejects_transaction_without_mutation(self):
        before = copy.deepcopy(self.graph)
        link = {"id": "link1", "left_id": "missing1", "right_id": "missing2", "basis": "explicit_reference",
                "support": "implied", "anchors": [anchor("p1", "搭好书架")]}
        with self.assertRaises(ValueError):
            self.apply(self.patch([self.edit("remove", "facts", "f1"), self.edit("add", "event_links", "link1", link)]))
        self.assertEqual(self.graph, before)


if __name__ == "__main__":
    unittest.main()
