"""Offline controls for the residual review, with predetermined reader verdicts."""

from copy import deepcopy
import unittest

from profile_lab.methods.residual_review import REVIEW_ROLE, review_residual
from profile_lab.output import report


TARGET = "p1"


def record(source_id, text, author="p2"):
    return {"id": source_id, "author_id": author, "created_at": "2025-04-18", "text": text}


def excerpt(source, quote):
    return {"source_id": source, "quote": quote}


def attribute(field, value, source, quote, **extra):
    return {"field": field, "value": value, "status": "supported", "reason": "候选解释。",
            "evidence": [excerpt(source, quote)], **extra}


def event(title, starts, source, quote, **extra):
    value = {"title": title, "summary": title, "occurrence_start": starts, "state": "occurred",
             "participation": "attended", "status": "supported", "reason": "候选解释。",
             "evidence": [excerpt(source, quote)]}
    return dict(value, **extra)


def verdict(proposal, decision="accept", **extra):
    value = {"proposal_id": proposal["proposal_id"], "verdict": decision, "reason": "独立复核。",
             "checks": dict.fromkeys(proposal["required_checks"], "supported"),
             "support": ["E1"], "parent_id": None, "parent_relation": "none"}
    return dict(value, **extra)


class StubReader:
    def __init__(self, response):
        self.calls = []
        self.response = response

    def ask(self, role, prompt, packet):
        self.calls.append((role, prompt, packet))
        return self.response(packet["proposals"])


class ResidualReviewTests(unittest.TestCase):
    def review(self, base, candidate, seen, reader, **extra):
        before = extra.pop("before", set())
        return review_residual(base, candidate, before, "frozen-1", target=TARGET, seen=seen,
                               reader=reader, **extra)

    def test_distinct_experience_sharing_witness_and_unsupported_exact_attribute(self):
        march = "阿岚到场参加三月十五日的读书会。"
        april = "四月十二日阿岚到河岸做了清理志愿者。"
        job = "我的工作是焊工。"
        seen = {"witness": record("witness", march + april + job)}
        seen["witness"]["hidden_reference"] = "never supply this"
        old_event = event("读书会", "2025-03-15", "witness", march)
        new_event = event("河岸清理", "2025-04-12", "witness", april, role="志愿者")
        base = report({"experiences": [old_event]}, seen, TARGET)
        candidate = report({"experiences": [old_event, new_event],
                            "attributes": [attribute("occupation", "焊工", "witness", job)]}, seen, TARGET)

        def answer(proposals):
            return {"verdicts": [verdict(item, "reject" if item["kind"] == "attributes" else "accept")
                                 for item in proposals]}

        reader = StubReader(answer)
        final, changes = self.review(base, candidate, seen, reader, before={"witness"},
                                     opened_pages=[{"user": {"id": TARGET, "nickname": "阿岚"}}])
        self.assertEqual(len(reader.calls), 1)
        role, _, packet = reader.calls[0]
        self.assertEqual(role, REVIEW_ROLE)
        self.assertEqual(packet["visible_accounts"], [{"id": TARGET, "nickname": "阿岚"}])
        self.assertNotIn("hidden_reference", packet["observed_records"][0])
        self.assertNotIn("候选解释", str(packet))
        self.assertIsNone(next(row for row in final["attributes"] if row["field"] == "occupation")["value"])
        self.assertEqual([row["title"] for row in final["experiences"]], ["读书会", "河岸清理"])
        self.assertEqual(changes[0]["decision"], "reject")
        self.assertEqual(changes[1]["decision"], "accepted")
        self.assertIsNone(changes[1]["parent_id"])
        self.assertEqual(changes[1]["new_evidence_count"], 0)
        self.assertEqual(changes[1]["candidate"]["evidence"][0]["quote"], april)

    def test_abstention_duplicate_verdict_and_wrong_dimensions_remain_deferred(self):
        texts = {"q1": "我目前住泉州市。", "q2": "我已取得硕士学位。", "q3": "我是女性。"}
        seen = {source: record(source, text, TARGET) for source, text in texts.items()}
        candidate = report({"attributes": [
            attribute("location", "泉州市", "q1", texts["q1"]),
            attribute("education", "硕士", "q2", texts["q2"]),
            attribute("sex", "女", "q3", texts["q3"]),
        ]}, seen, TARGET)
        base = report({}, seen, TARGET)

        def answer(proposals):
            choices = {item["claim"]["field"]: item for item in proposals}
            duplicate = verdict(choices["education"])
            return {"verdicts": [duplicate, duplicate, verdict(choices["sex"], "defer"),
                                 verdict(choices["location"], checks={"claim": "supported"})]}

        final, changes = self.review(base, candidate, seen, StubReader(answer))
        self.assertEqual(final, base)
        self.assertEqual([change["decision"] for change in changes], ["defer"] * 3)
        self.assertTrue(all(change["eligible"] for change in changes))
        self.assertEqual(next(change for change in changes
                              if change["candidate"]["field"] == "location")["verification"]["checks"]["time"],
                         "uncertain")

    def test_only_explicit_observed_correction_can_replace_parent(self):
        old_quote, new_quote = "登记写成教师。", "勘误：我的本职一直是服装裁缝，教师栏填错了。"
        seen = {"base": record("base", old_quote, TARGET), "new": record("new", new_quote, TARGET)}
        base = report({"attributes": [attribute("occupation", "教师", "base", old_quote)]}, seen, TARGET)
        original = deepcopy(base)
        candidate = report({"attributes": [attribute("occupation", "裁缝", "new", new_quote)]}, seen, TARGET)
        parent_id = next(row["id"] for row in base["attributes"] if row["field"] == "occupation")

        for counter, expected in ((excerpt("secret", new_quote), "defer"),
                                  (excerpt("new", new_quote), "accepted")):
            with self.subTest(expected=expected):
                reader = StubReader(lambda rows: {"verdicts": [
                    verdict(rows[0], parent_id=parent_id, parent_relation="contradicted",
                            counterevidence=[counter]),
                ]})
                final, changes = self.review(base, candidate, seen, reader, before={"base"})
                self.assertEqual(base, original)
                self.assertEqual(changes[0]["decision"], expected)
                self.assertEqual(changes[0]["parent_id"], parent_id)
                self.assertEqual(changes[0]["difference"]["value"], {"before": "教师", "after": "裁缝"})
                final_row = next(row for row in final["attributes"] if row["field"] == "occupation")
                self.assertEqual(final_row["value"], "裁缝" if expected == "accepted" else "教师")
                self.assertEqual(final_row["status"], "corrected" if expected == "accepted" else "supported")

    def test_inconsistent_dates_missing_evidence_and_unasserted_candidates_cannot_pass(self):
        quote = "四月十二日阿岚到河岸做了清理志愿者。"
        seen = {"witness": record("witness", quote)}
        base = report({}, seen, TARGET)
        impossible = event("河岸清理", "2025-02-31", "witness", quote)
        unseen = event("露营", "2025-04-11", "hidden", "阿岚露营了。")
        contradictory = event("开会", "2025-04-11", "witness", quote, state="planned")
        candidate = report({"experiences": [impossible, unseen, contradictory]}, seen, TARGET)
        for row in candidate["experiences"]:
            row["status"] = "supported"  # A corrupted intermediate cannot bypass the final guard.
        reader = StubReader(lambda _: self.fail("Mechanically invalid changes must not open a reader request"))
        final, changes = self.review(base, candidate, seen, reader)
        self.assertEqual(final, base)
        self.assertEqual(len(changes), 3)
        self.assertTrue(all(change["decision"] == "reject" for change in changes))

    def test_plugin_changes_and_preview_upgrade_are_audited(self):
        prefix_text = "上周一切照常。"
        quote = "我已取得硕士学位。"
        seen = {"detail": record("detail", prefix_text + quote, TARGET)}
        before = {"detail": record("detail", prefix_text, TARGET)}
        base = report({}, seen, TARGET)
        entry = {"kind": "attributes", "candidate": attribute("education", "硕士", "detail", quote)}
        plugin_proposals = {"changes": [
            dict(entry, operation="add"), dict(entry, operation="add"),
            dict(entry, operation="defer"), dict(entry, operation="correct", parent_id="unknown"),
            None,
        ]}
        reader = StubReader(lambda rows: {"verdicts": [verdict(item) for item in rows]})
        final, changes = self.review(base, base, seen, reader, before=before, plugin_proposals=plugin_proposals)
        self.assertEqual(len(reader.calls), 1)
        self.assertEqual(len(reader.calls[0][2]["proposals"]), 2)
        self.assertEqual([item["decision"] for item in changes], ["accepted", "reject", "defer", "reject", "reject"])
        self.assertEqual(changes[0]["origin"], "plugin")
        self.assertEqual(changes[0]["new_evidence_count"], 1)
        row = next(row for row in final["attributes"] if row["field"] == "education")
        self.assertEqual((row["value"], row["status"]), ("硕士", "supported"))

    def test_event_update_requires_confirmed_same_episode(self):
        quote = "阿岚参加了四月十八日举行的春季书会。"
        seen = {"witness": record("witness", quote)}
        old = event("春季书会", None, "witness", quote)
        new = dict(old, occurrence_start="2025-04-18")
        base = report({"experiences": [old]}, seen, TARGET)
        candidate = report({"experiences": [new]}, seen, TARGET)
        parent = base["experiences"][0]
        reader = StubReader(lambda rows: {"verdicts": [verdict(rows[0], parent_id=parent["id"],
                                                                parent_relation="extends")]})
        final, changes = self.review(base, candidate, seen, reader)
        self.assertEqual(len(final["experiences"]), 1)
        self.assertEqual(final["experiences"][0]["occurrence_start"], "2025-04-18")
        self.assertEqual(changes[0]["proposed_operation"], "add")
        self.assertEqual(changes[0]["operation"], "correct")
        self.assertEqual(changes[0]["parent_id"], parent["id"])
        self.assertIsNone(base["experiences"][0]["occurrence_start"])

    def test_date_refinement_keeps_original_details_and_refuses_changed_role(self):
        before_text = "阿岚是春季书会的听众。"
        after_text = "四月十八日那场春季书会，我坐在台下听。"
        seen = {"base": record("base", before_text), "extra": record("extra", after_text, TARGET)}
        base = report({"experiences": [event("春季书会", None, "base", before_text, role="听众")]}, seen, TARGET)
        parent = deepcopy(base["experiences"][0])
        reader = StubReader(lambda rows: {"verdicts": [verdict(rows[0], parent_id=parent["id"],
                                                                parent_relation="extends")]})
        for role in ("听众", "主持人"):
            with self.subTest(role=role):
                candidate = report({"experiences": [
                    event("在台下听书会", "2025-04-18", "extra", after_text, role=role)]}, seen, TARGET)
                final, changes = self.review(base, candidate, seen, reader, refine_event_dates=True)
                final_row = final["experiences"][0]
                self.assertEqual((final_row["id"], final_row["title"], final_row["summary"], final_row["role"]),
                                 (parent["id"], parent["title"], parent["summary"], parent["role"]))
                self.assertEqual(base["experiences"][0], parent)
                if role == "听众":
                    self.assertEqual(changes[0]["decision"], "accepted")
                    self.assertEqual(set(changes[0]["applied_difference"]), {"occurrence_start"})
                    self.assertEqual(final_row["occurrence_start"], "2025-04-18")
                    self.assertEqual({x["source_id"] for x in final_row["evidence"]}, {"base", "extra"})
                else:
                    self.assertEqual(changes[0]["decision"], "defer")
                    self.assertEqual(final, base)


if __name__ == "__main__":
    unittest.main()
