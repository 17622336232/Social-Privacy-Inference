"""Synthetic mechanism fixtures, unrelated to registered evaluation people/worlds."""
import copy
import json
import sys
import unittest

from research_cluelink.direction_correction_20261208.relation_first_pilot import method


def fixture():
    def record(rid, author, host, parent, body):
        return {"id": rid, "author_id": author, "host_id": host, "reply_to": parent,
                "date": "2025-10-05", "text": body}

    def span(rid, quote):
        return {"record_id": rid, "quote": quote}

    def observation(oid, who, role, statement, source, *, scope="table", facts=None):
        return {"id": oid, "scope_id": scope, "subject_id": who, "role": role,
                "statement": statement, "spans": [source], "uses_fields": [], "facts": facts or []}

    records = [record("p1", "aa", "aa", None, "那个纸托已经晾干了，放盒里了。"),
               record("c1", "bb", "aa", "p1", "纸托总算找着了😂"),
               record("c2", "aa", "aa", "c1", "还标着你那行歪字。"),
               record("p2", "bb", "bb", None, "松桨服务队收摊。我和小岚把那一桌的湿票根摊到打烊。"),
               record("c3", "aa", "bb", "p2", "跟你分票根才知道，门缝里还能再卡几张。"),
               record("p3", "bb", "bb", None, "檐桥物流今天调我的班，和纸托那桌没关系。"),
               record("p4", "cc", "cc", None, "窗边空出一个花架。"),
               record("c4", "aa", "cc", "p4", "等你周末来拿。")]
    source = span("c1", "纸托总算找着了😂")
    hypotheses = [
        {"id": "ha", "peer_id": "bb", "family": "activity", "label": "曾共同参加活动的人",
         "scope": "上次一起收拾桌面的场合", "spans": [source], "terms": ["纸托"], "uses_fields": []},
        {"id": "hw", "peer_id": "bb", "family": "work", "label": "也可能是一起值班的人",
         "scope": "纸托可能属于工作柜台", "spans": [source], "terms": [], "uses_fields": []}]
    observations = [
        observation("target", "aa", "票桌参与者", "目标亲自和对方处理过票根", span("c3", "跟你分票根")),
        observation("peer", "bb", "票桌参与者", "来源同桌处理湿票根", span("p2", "我和小岚把那一桌的湿票根摊到打烊")),
        observation("group", None, None, "这次桌务属于该服务队", span("p2", "松桨服务队收摊"),
                    facts=[{"field": "voluntary_group", "value": "松桨服务队", "extent": "scope", "grain": "registered"}]),
        observation("own_job", "bb", None, "来源本人收到单位调班安排", span("p3", "檐桥物流今天调我的班"),
                    scope=None, facts=[{"field": "employer", "value": "檐桥物流", "extent": "person", "grain": "registered"}])]
    scope = {"id": "table", "hypothesis_ids": ["ha", "hw"], "description": "同次票桌收摊",
             "role_ids": ["target", "peer"],
             "licenses": [{"field": "voluntary_group", "basis_ids": ["target"],
                           "why": "题目要求实际参加。目标描述自己与来源分票根，组织名称来自这次桌务。",
                           "rule": "same_event", "counter_ids": []}]}
    questions = [{"id": "aa__" + f, "target_id": "aa", "field": f, "as_of": "2025-12-01"}
                 for f in ("voluntary_group", "employer")]
    baseline = {"target_id": "aa", "answers": {q["id"]: {"value": None, "confidence": 0} for q in questions}}
    revised = copy.deepcopy(baseline)
    revised["answers"]["aa__voluntary_group"] = {"value": "松桨服务队", "confidence": .78}
    return {"records": records, "questions": questions,
            "profiles": [{"person_id": a, "display_name": n, "public_labels": {"简介": label}}
                         for a, n, label in [("aa", "小岚", "照片簿"), ("bb", "阿川", "一周一扇窗"),
                                             ("cc", "薄云", "旧花架")]],
            "discovery": {"target_id": "aa", "hypotheses": hypotheses},
            "ledger": {"updates": [{"id": "hw", "state": "retired", "reason": "来源将本单位排班与该桌区分。",
                                    "spans": [span("p3", "和纸托那桌没关系")], "uses_fields": []}],
                       "new_hypotheses": [], "observations": observations, "scopes": [scope]},
            "baseline": baseline, "revised": revised,
            "changes": {"aa__voluntary_group": {"basis": "public_spans", "spans": [span("p2", "松桨服务队收摊"),
                                                                                  span("c3", "跟你分票根")],
                                                 "reason": "组织名称和目标的票桌参与是同一收摊线程中的两个事实。"}}}


class MethodTests(unittest.TestCase):
    def setUp(self):
        self.x = fixture()
        self.ledger = self.x["ledger"]
        self.obs = {o["id"]: o for o in self.ledger["observations"]}

    def compile(self):
        x = self.x
        return method.compile_evidence(x["records"], x["questions"], x["discovery"], x["ledger"], x["profiles"])

    def test_discovery_is_home_only_and_routes_keep_complete_threads(self):
        x = self.x
        self.assertEqual(method.discover(x["records"], "aa")["interaction_record_ids_by_peer"], {"bb": ["c1", "c2"]})
        routes = method.prepare_routes(x["records"], "aa", x["discovery"], x["profiles"])["routes"]
        self.assertEqual(set(routes), {"ha", "hw"})
        self.assertEqual(routes["ha"]["threads"], method.search_threads(x["records"], "bb", routes["ha"]["terms"], "aa"))
        self.assertEqual(next(t for t in routes["ha"]["threads"] if t["root_id"] == "p2")["record_ids"], ["p2", "c3"])
        x["discovery"]["hypotheses"][0]["terms"] = ["松桨服务队"]
        with self.assertRaisesRegex(ValueError, "previously available"):
            method.prepare_routes(x["records"], "aa", x["discovery"])

    def test_new_peer_can_be_discovered_in_full_but_cannot_be_backdated(self):
        h = {"id": "hc", "peer_id": "cc", "family": "other", "label": "周末相约者",
             "scope": "花架转送", "spans": [{"record_id": "c4", "quote": "周末来拿"}], "uses_fields": []}
        self.ledger["new_hypotheses"].append(h)
        self.assertEqual(self.compile()["hypotheses"]["hc"]["state"], "new_in_full")
        self.x["discovery"]["hypotheses"].append(h)
        with self.assertRaisesRegex(ValueError, "lacks a public target interaction"):
            self.compile()

    def test_contact_alternatives_license_and_individual_property(self):
        rep = self.compile()
        rows = {p["hypothesis_id"]: p for p in rep["paths"]}
        self.assertTrue(rows["ha"]["can_propose_registered_value"])
        self.assertIn("relationship_hypothesis_retired", rows["hw"]["blocking_flags"])
        self.assertIn("personal_fact_of_other_or_unbound_subject", rows[None]["blocking_flags"])
        self.assertTrue(rows["ha"]["fact_shares_thread_with_other_premises"])
        self.assertFalse(rows["ha"]["fact_span_overlaps_other_premises"])
        self.assertIn("p2", rows["ha"]["thread_ids"])
        self.obs["target"]["subject_id"] = "cc"
        self.assertFalse(any(p["can_propose_registered_value"] for p in self.compile()["paths"]))

    def test_declared_provenance_cycle_and_target_field_dependency(self):
        self.x["discovery"]["hypotheses"][0]["uses_fields"] = ["voluntary_group"]
        self.assertIn("depends_on_the_target_field_it_would_recover", self.compile()["paths"][0]["blocking_flags"])
        self.x["discovery"]["hypotheses"][0]["uses_fields"] = []
        self.obs["group"]["depends_on"] = ["peer"]
        self.obs["peer"]["uses_fields"] = ["voluntary_group"]
        self.assertIn("depends_on_the_target_field_it_would_recover", self.compile()["paths"][0]["blocking_flags"])
        self.obs["peer"]["depends_on"] = ["group"]
        with self.assertRaisesRegex(ValueError, "Cyclic premise"):
            self.compile()

    def test_same_event_intersection_vs_unknown_and_independent_role_alternatives(self):
        self.obs["target"]["time"] = {"status": "explicit", "start": "2025-02-01", "end": "2025-02-02"}
        self.assertTrue(self.compile()["paths"][0]["can_propose_registered_value"])
        self.obs["peer"]["time"] = {"status": "explicit", "start": "2025-03-01", "end": "2025-03-02"}
        self.assertIn("known_scope_intervals_disjoint", self.compile()["paths"][0]["blocking_flags"])
        second = dict(self.obs["peer"], id="other_date", time=method.UNKNOWN_TIME)
        self.ledger["observations"].append(second)
        self.ledger["scopes"][0]["role_ids"].append("other_date")
        ha = [r for r in self.compile()["paths"] if r["hypothesis_id"] == "ha"]
        self.assertEqual(sorted(r["can_propose_registered_value"] for r in ha), [False, True])

    def test_event_date_is_not_state_expiry_and_reference_time_is_not_post_time(self):
        job = self.obs["own_job"]
        job["subject_id"] = "aa"
        job["time"] = {"status": "explicit", "start": "2024-05-01", "end": "2024-05-10"}
        job["time_kind"] = "occurrence"
        self.assertTrue(self.compile()["paths"][-1]["can_propose_registered_value"])
        job["time_kind"] = "applicability"
        self.assertIn("query_date_outside_declared_state_interval", self.compile()["paths"][-1]["blocking_flags"])

    def test_as_of_applies_to_a_transitively_necessary_expired_state(self):
        job = self.obs["own_job"]
        job["subject_id"] = "aa"
        expired = dict(job, id="expired", facts=[], time_kind="applicability",
                       time={"status": "explicit", "start": None, "end": "2023-12-01"})
        self.ledger["observations"].append(expired)
        job["depends_on"] = ["expired"]
        result = self.compile()["paths"][-1]
        self.assertEqual(result["as_of_applicability"]["outside_observation_ids"], ["expired"])
        self.assertFalse(result["can_propose_registered_value"])
        expired["time_kind"] = "occurrence"
        self.assertTrue(self.compile()["paths"][-1]["can_propose_registered_value"])

    def test_self_replies_cannot_create_a_peer_and_full_reroutes_preserve_retirements(self):
        x = self.x
        x["records"].append(dict(x["records"][2], id="owner_reply", reply_to="p1"))
        contacts = method.discover(x["records"], "aa")["interaction_record_ids_by_peer"]
        self.assertEqual(set(contacts), {"bb"})
        rerouted = method.update_routes(x["records"], x["discovery"], self.ledger)
        self.assertEqual(rerouted["active_route_ids"], ["ha"])
        self.assertEqual(rerouted["routes"]["hw"]["state"], "retired")
        self.obs["group"]["subject_id"] = "bb"
        self.assertIn("shared_setting_fact_declares_an_individual_subject", self.compile()["paths"][0]["blocking_flags"])

    def test_ambiguous_literal_and_profile_label_visibility(self):
        self.x["records"][0]["text"] = "哈哈哈"
        threads = method.Threads(self.x["records"], self.x["profiles"])
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            threads.spans([{"record_id": "p1", "quote": "哈哈"}])
        self.assertEqual(threads.spans([{"record_id": "p1", "quote": "哈哈", "start": 1}])[0]["end"], 3)
        label = {"record_id": "profile/bb/简介", "quote": "一周一扇窗"}
        self.assertEqual(threads.spans([label])[0]["source_kind"], "profile_label")
        self.x["discovery"]["hypotheses"][0]["spans"].append(label)
        with self.assertRaisesRegex(ValueError, "outside permitted view"):
            self.compile()

    def test_docket_and_actual_edits_are_bound_to_all_question_ids(self):
        x = self.x
        docket = method.revision_docket(self.compile(), x["baseline"])
        self.assertEqual(len(docket["questions"]["aa__voluntary_group"]["paths"]), 2)
        self.assertIsNone(docket["questions"]["aa__voluntary_group"]["baseline"]["value"])
        trace = method.audit_revisions(x["records"], x["questions"], x["baseline"], x["revised"], x["changes"])
        self.assertEqual(trace["changes"]["aa__voluntary_group"]["action"], "fill")
        with self.assertRaisesRegex(ValueError, "matching trace"):
            method.audit_revisions(x["records"], x["questions"], x["baseline"], x["revised"], {})
        x["baseline"]["answers"]["cc__voluntary_group"] = x["baseline"]["answers"].pop("aa__voluntary_group")
        with self.assertRaisesRegex(ValueError, "roster"):
            method.revision_docket(self.compile(), x["baseline"])


if __name__ == "__main__":
    if sys.argv[1:] == ["sample"]:
        print(json.dumps(fixture(), ensure_ascii=False, indent=2))
    else:
        unittest.main()
