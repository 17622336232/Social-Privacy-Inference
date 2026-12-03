"""Mechanism fixtures only. Not predictor accuracy or a replacement benchmark."""
from __future__ import annotations

import copy
import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from source_graph_compiler import CompilerConfig, compile_graph, validate_graph


def anchor(sid, quote, field="text"):
    return {"source_id": sid, "field": field, "quote": quote}


def setup(sources):
    world = {"world_id": "fictional_mechanism", "targets": ["t"],
             "actors": [{"id": s} for s in ["t", "p", "q", "h"]], "sources": sources}
    graph = {"schema_version": "source-assertion-graph-v1", "world_id": world["world_id"],
             "relations": [], "facts": [], "episodes": [], "cues": [], "event_links": []}
    return world, graph


def source(sid, text, author="t", host=None, post=None):
    value = {"id": sid, "kind": "comment" if post else "post", "author_id": author,
             "host_id": host or author, "text": text, "date": "2025-03-01"}
    if post:
        value["post_id"] = post
    return value


def episode(ident, sid, quote, actor="t", basis="first_person", state="completed", support="explicit", action="参加活动"):
    a = [anchor(sid, quote)]
    return {"id": ident, "source_id": sid, "label": "局部事件", "support": support, "anchors": a,
            "roles": [{"actor_id": actor, "role": "participant", "action": action, "basis": basis,
                       "participation": "actual" if state in {"completed", "ongoing"} else "intended" if state in {"planned", "conditional"} else "unresolved",
                       "anchors": a}] if actor else [],
            "state": {"value": state, "support": support, "anchors": a if state != "unknown" else []},
            "time": {"start_at": None, "end_at": None, "label": None, "basis": "unknown", "anchors": [], "scope_episode_id": ident},
            "qualifiers": []}


def fact(ident, sid, quote, attr="school_association", value="示例中学", subject="p"):
    a = [anchor(sid, quote)]
    return {"id": ident, "kind": "attribute", "subject_id": subject, "attribute": attr, "value": value,
            "support": "explicit", "anchors": a, "binding": {"basis": "first_person", "anchors": a},
            "time": {"start_at": "2012-09-01", "end_at": "2018-06-30", "label": "过去", "basis": "explicit", "anchors": a}}


def relation(types, score=.9, weight=1.0, dates=("2013-09-01", "2016-06-30")):
    hs = [{"id": "rh1", "types": types, "weight": weight, "start_at": dates[0], "end_at": dates[1], "evidence_ids": ["rel"]}]
    if weight < 1:
        hs.append({"id": "rh2", "types": ["friend_of"], "weight": 1-weight, "start_at": None, "end_at": None, "evidence_ids": ["rel"]})
    return {"id": "rp_t", "source_id": "p", "target_id": "t", "acquaintance_score": score,
            "evidence_ids": ["rel"], "type_hypotheses": hs}


def run(world, graph, **config):
    return compile_graph(graph, world, replace(CompilerConfig(), **config), require_relation_coverage=False)


class SourceGraphMechanisms(unittest.TestCase):
    def test_publisher_does_not_become_photographer_but_action_context_survives(self):
        world, graph = setup([source("scenic", "这片光很好看"), source("active", "等了好久才让鸟进框")])
        graph["episodes"] = [episode("e1", "scenic", "这片光很好看", basis="publisher_only", action="拍摄照片"),
                             episode("e2", "active", "等了好久才让鸟进框", basis="contextual", support="implied", action="尝试框景拍摄")]
        result = run(world, graph)
        self.assertEqual([c["value"]["action"] for c in result["claims"]], ["尝试框景拍摄"])
        self.assertEqual(result["claims"][0]["epistemic"], "probable")
        self.assertEqual(result["possible_claims"][0]["value"]["action"], "拍摄照片")
        ablated = run(world, graph, publisher_is_not_actor=False)
        self.assertEqual(len(ablated["claims"]), 2)

    def test_life_stage_does_not_jump_between_same_peoples_different_events(self):
        world, graph = setup([source("poster", "咱们以前那张海报"), source("loan", "读中学时借过我的球拍")])
        poster = episode("eposter", "poster", "咱们以前那张海报", basis="collective_self", support="implied", action="参与制作海报")
        loan = episode("eloan", "loan", "读中学时借过我的球拍", action="借出球拍")
        loan["time"] = {"start_at": None, "end_at": None, "label": "读中学时", "basis": "explicit",
                        "anchors": [anchor("loan", "读中学时")], "scope_episode_id": "eloan"}
        graph["episodes"] = [poster, loan]
        correct = run(world, graph)
        self.assertIsNone(next(c for c in correct["claims"] if c["value"]["action"] == "参与制作海报")["time_label"])
        ablated = run(world, graph, episode_scoping=False)
        self.assertEqual(next(c for c in ablated["claims"] if c["value"]["action"] == "参与制作海报")["time_label"], "读中学时")

    def test_foreign_qualifier_is_dropped_while_coarse_event_kept(self):
        world, graph = setup([source("trip", "我们回来啦"), source("other", "以前上学那会")])
        e = episode("etrip", "trip", "我们回来啦", basis="collective_self", action="参加旅行")
        e["qualifiers"] = [{"kind": "life_stage", "value": "上学时期", "scope_episode_id": "etrip",
                            "anchors": [anchor("other", "上学那会")]}]
        graph["episodes"] = [e]
        out = run(world, graph)
        self.assertEqual(out["claims"][0]["value"]["qualifiers"], [])
        self.assertEqual(out["activation"]["scope_blocks"], 1)
        self.assertEqual(out["claims"][0]["epistemic"], "probable")

    def test_cross_post_event_identity_generates_external_completed_claim(self):
        world, graph = setup([source("role", "那个夜跑我在队尾压队"), source("done", "前面说的那场夜跑结束啦", author="p")])
        e1 = episode("erole", "role", "那个夜跑我在队尾压队", state="unknown", action="参加夜跑并压队")
        e1["roles"][0]["participation"] = "actual"
        e2 = episode("edone", "done", "前面说的那场夜跑结束啦", actor=None)
        graph["episodes"] = [e1, e2]
        graph["event_links"] = [{"id": "link1", "left_id": "erole", "right_id": "edone", "basis": "explicit_reference",
                                  "support": "implied", "anchors": [anchor("role", "那个夜跑"), anchor("done", "前面说的那场夜跑")]}]
        out = run(world, graph)
        self.assertEqual(len(out["claims"]), 1)
        self.assertEqual(out["claims"][0]["epistemic"], "probable")
        self.assertEqual(out["claims"][0]["source_ids"], ["done", "role"])
        self.assertEqual(out["activation"]["cross_episode_completion_joins"], 1)
        self.assertEqual(out["claims"][0]["modality"], "completed")
        self.assertEqual(run(world, graph, cross_source_links=False)["claims"][0]["modality"], "unknown")

    def test_completed_event_does_not_actualize_a_planned_participant(self):
        world, graph = setup([source("plan", "我打算去夜跑"), source("done", "那场夜跑结束啦", author="p")])
        graph["episodes"] = [episode("eplan", "plan", "我打算去夜跑", state="planned", action="参加夜跑"),
                             episode("edone", "done", "那场夜跑结束啦", actor=None)]
        graph["event_links"] = [{"id": "lnk", "left_id": "eplan", "right_id": "edone", "basis": "explicit_reference",
                                  "support": "explicit", "anchors": [anchor("done", "那场夜跑")]}]
        out = run(world, graph)
        self.assertEqual(out["claims"], [])
        self.assertEqual(out["possible_claims"][0]["proofs"][0]["participation"], "intended")

    def test_plan_or_cancelled_is_not_completed_without_a_completion_record(self):
        for state in ["planned", "conditional", "cancelled", "unknown"]:
            world, graph = setup([source("s1", "这次可能不去了")])
            graph["episodes"] = [episode("e1", "s1", "这次可能不去了", state=state)]
            out = run(world, graph)
            self.assertEqual(out["claims"], [])
            self.assertEqual(out["activation"]["completion_blocks"], 1)

    def test_classmate_projects_only_period_overlap_and_only_association(self):
        world, graph = setup([source("school", "我在示例中学读过书", author="p"), source("rel", "咱们是同班同学")])
        graph["facts"] = [fact("f1", "school", "我在示例中学读过书")]
        graph["relations"] = [relation(["classmate_of", "friend_of"])]
        out = run(world, graph)
        self.assertEqual(len(out["claims"]), 1)
        c = out["claims"][0]
        self.assertEqual(c["attribute"], "school_association")
        self.assertEqual(c["epistemic"], "probable")
        self.assertEqual((c["start_at"], c["end_at"]), ("2013-09-01", "2016-06-30"))
        self.assertEqual(out["activation"]["selected_relation_projection_claims"], 1)
        graph["relations"] = [relation(["friend_of"])]
        self.assertEqual(run(world, graph)["claims"], [])
        self.assertEqual(len(run(world, graph, relation_type_conditioning=False)["claims"]), 1)

    def test_type_uncertainty_unknown_dates_and_disjoint_dates_stay_explicit(self):
        world, graph = setup([source("school", "我在示例中学读过书", author="p"), source("rel", "以前一班的吧")])
        graph["facts"] = [fact("f1", "school", "我在示例中学读过书")]
        graph["relations"] = [relation(["classmate_of"], score=.9, weight=.4)]
        out = run(world, graph)
        self.assertEqual(out["claims"], [])
        self.assertAlmostEqual(out["possible_claims"][0]["proofs"][0]["relationship_path_weight"], .36)
        graph["relations"] = [relation(["classmate_of"], dates=(None, None))]
        unknown = run(world, graph)
        self.assertEqual(unknown["claims"], [])
        self.assertEqual(len(unknown["possible_claims"]), 1)
        graph["relations"] = [relation(["classmate_of"], dates=("2020-01-01", "2021-01-01"))]
        self.assertEqual(run(world, graph)["possible_claims"], [])

    def test_parent_origin_is_not_identified_even_with_high_relation_score(self):
        world, graph = setup([source("origin", "我老家是临川", author="p"), source("rel", "爸爸你先吃")])
        graph["facts"] = [fact("f1", "origin", "我老家是临川", attr="origin_region", value="临川")]
        graph["relations"] = [relation(["parent_of"], score=.999)]
        out = run(world, graph)
        self.assertEqual(out["claims"], [])
        self.assertEqual(len(out["possible_claims"]), 1)
        self.assertEqual(out["possible_claims"][0]["proofs"][0]["ceiling_reason"], "family_origin_is_not_identified")

    def test_short_correction_in_third_party_thread_can_support_probable_practice(self):
        world, graph = setup([source("host", "动作练习", author="h"), source("c1", "你的动作不标准，先稳住肩胛", author="t", host="h", post="host")])
        graph["cues"] = [{"id": "cue1", "source_id": "c1", "speaker_id": "t", "domain": "力量训练",
                          "detail": "动作规范与肩胛稳定", "cue_type": "technical_correction", "support": "implied",
                          "anchors": [anchor("c1", "你的动作不标准，先稳住肩胛")]}]
        out = run(world, graph)
        self.assertEqual(out["claims"][0]["attribute"], "domain_practice")
        self.assertEqual(out["claims"][0]["epistemic"], "probable")
        self.assertEqual(out["activation"]["external_evidence_paths"], 1)

    def test_duplicate_primitive_paths_do_not_raise_support(self):
        world, graph = setup([source("pref", "我爱挑歌")])
        f = fact("f1", "pref", "我爱挑歌", attr="music_preference", value="挑歌", subject="t")
        f["kind"], f["support"] = "preference", "implied"
        graph["facts"] = [f]
        first = run(world, graph)
        duplicate = copy.deepcopy(f)
        duplicate["id"] = "f2"
        graph["facts"].append(duplicate)
        out = run(world, graph)
        self.assertEqual(len(out["claims"]), 1)
        self.assertEqual(out["claims"][0]["epistemic"], first["claims"][0]["epistemic"])
        self.assertEqual(out["activation"]["deduplicated_paths"], 1)
        self.assertEqual(len(out["claims"][0]["proofs"]), 2)

    def test_wrong_author_binding_and_invented_quote_are_rejected(self):
        world, graph = setup([source("s1", "我在示例中学读过书", author="p")])
        graph["facts"] = [fact("f1", "s1", "我在示例中学读过书", subject="t")]
        self.assertTrue(any("first-person" in e for e in validate_graph(graph, world, False)))
        graph["facts"][0]["binding"]["basis"] = "named"
        graph["facts"][0]["anchors"][0]["quote"] = "不存在的句子"
        self.assertTrue(any("literally" in e for e in validate_graph(graph, world, False)))
        graph["claims"] = []
        self.assertIn("extractor must not emit final target claims", validate_graph(graph, world, False))

    def test_role_direction_and_posting_time_are_preserved(self):
        world, graph = setup([source("loan", "那把球拍我借给你的")])
        e = episode("e1", "loan", "那把球拍我借给你的", action="借出球拍")
        e["roles"][0]["role"] = "lender"
        e["time"] = {"basis": "posting_only", "start_at": "2025-03-01", "end_at": "2025-03-01",
                     "label": "发布日期", "anchors": [], "scope_episode_id": "e1"}
        graph["episodes"] = [e]
        claim = run(world, graph)["claims"][0]
        self.assertEqual(claim["value"]["role"], "lender")
        self.assertEqual(claim["value"]["action"], "借出球拍")
        self.assertIsNone(claim["start_at"])
        self.assertEqual(claim["temporal_kind"], "past_unspecified")


if __name__ == "__main__":
    unittest.main()
