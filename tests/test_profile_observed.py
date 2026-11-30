import json
from pathlib import Path
import tempfile
import unittest

from profile_lab.app.server import DEFAULT_DATA
from profile_lab.methods.planning import build_plan
from profile_lab.navigation import LEGACY, OBSERVED, PublicGraph, Session
from profile_lab.output import FIELDS, evidence_spans, report
from profile_lab.registry import DEFAULT_METHOD, Registry


class ObservedProtocolTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(DEFAULT_DATA.read_text())
        self.target = self.data["users"][0]["id"]

    def test_citable_preview_never_includes_suffix_or_comments(self):
        post = next(x for x in self.data["posts"] if x["author_id"] == self.target)
        post["text"] = "只在预览中已经看到的内容。" + "甲" * 96 + "只在展开后可见。"
        graph = PublicGraph(self.data)
        session = Session(graph, self.target, 3, protocol=OBSERVED)
        detail_id = "post:" + post["id"]
        if detail_id not in session.available():
            next_page = next(x["id"] for x in session.choices() if x["kind"] == "posts")
            session.read(next_page)
        seen = session.seen_records()
        visible = evidence_spans([{"source_id": detail_id, "quote": "只在预览中已经看到的内容。"}], seen)
        self.assertEqual(visible[0]["view"], "preview")
        self.assertNotIn("post_id", seen[post["id"]])
        secret = [{"source_id": detail_id, "quote": "只在展开后可见。"}]
        self.assertEqual(evidence_spans(secret, seen), [])
        session.read(detail_id)
        self.assertEqual(len(evidence_spans(secret, session.seen_records())), 1)

    def test_full_menu_and_legacy_shortlist_have_distinct_semantics(self):
        graph = PublicGraph(self.data)
        for initial in Session(graph, self.target, 4).choices():
            old = Session(graph, self.target, 4, protocol=LEGACY)
            old.read(initial["id"])
            for second in old.choices():
                reduced = Session(graph, self.target, 4, protocol=LEGACY)
                wide = Session(graph, self.target, 4, protocol=OBSERVED)
                for step in (initial, second):
                    reduced.read(step["id"])
                    wide.read(step["id"])
                omitted = set(wide.available()) - {x["id"] for x in reduced.choices()}
                if omitted:
                    self.assertEqual(len(wide.choices()), len(wide.available()))
                    missing = min(omitted)
                    with self.assertRaises(ValueError):
                        reduced.read(missing)
                    wide.read(missing)
                    return
        self.fail("The public fixture must contain a genuinely clipped frontier")

    def test_plan_contains_current_status_for_every_field_and_legal_event_entry(self):
        graph = PublicGraph(self.data)
        session = Session(graph, self.target, 4, protocol=OBSERVED)
        session.read(next(x["id"] for x in session.choices() if x["kind"] == "post"))
        allowed = session.choices()[0]["id"]
        output = report({}, session.seen_records(), self.target)
        p = build_plan(session, output, [{"person": self.target, "activity": "Test",
                       "possible_entries": [allowed, "post:unobserved"]}])
        fields = {v["id"] for v in p["evidence_gaps"] if v["kind"] == "attribute"}
        self.assertEqual(fields, {"attribute:" + field for field in FIELDS})
        self.assertEqual(p["evidence_gaps"][-1]["possible_entries"], [allowed])
        self.assertTrue(any(v["timeline"] for v in p["interlocutors"]))

    def test_default_and_forked_acceptor_share_the_observed_contract(self):
        with tempfile.TemporaryDirectory() as temp:
            registry = Registry(Path(temp), True)
            self.assertEqual(registry.get(DEFAULT_METHOD)["observation_protocol"], OBSERVED)
            fork = registry.fork("residual_semantic_v3", "review_hold_v1", acceptor="defer")
            self.assertEqual(fork["observation_protocol"], OBSERVED)
            self.assertEqual(fork["proposal_policy"], "defer")
            self.assertEqual(registry.get("residual_semantic_v3")["proposal_policy"], "verified")


if __name__ == "__main__":
    unittest.main()
