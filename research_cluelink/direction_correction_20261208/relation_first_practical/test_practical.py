"""Two public-only regression cases for the previously observed failure modes."""

import unittest

from research_cluelink.direction_correction_20261208.relation_first_practical import engine


class PracticalTest(unittest.TestCase):
    def setUp(self):
        self.public = {"profiles": [{"person_id": p, "public_labels": {}} for p in ("a", "b")],
                       "records": [{"id": "home", "author_id": "b", "host_id": "a", "text": "你小时候我就年年带你回老家。"},
                                   {"id": "source", "author_id": "b", "host_id": "b", "text": "我老家在江西。"},
                                   {"id": "counter", "author_id": "a", "host_id": "a", "text": "那是表姐的猫，我没有养猫。"}]}
        self.qs = [{"question_id": "a__home", "target_id": "a", "field": "hometown_province", "as_of": "2026-12-01"},
                   {"question_id": "a__pet", "target_id": "a", "field": "pet_species", "as_of": "2026-12-01"}]
        self.home_quote = {"record_id": "home", "quote": "年年带你回老家"}
        self.source_quote = {"record_id": "source", "quote": "我老家在江西"}

    def test_unknown_time_kinship_keeps_original_fact_and_relation(self):
        home = {"target_id": "a", "relations": [{"relation_id": "r", "peer_id": "b", "label": "照看过目标的长辈亲属",
                                                 "evidence": [self.home_quote]}]}
        full = {"target_id": "a", "cards": [{"question_id": "a__home", "source_person": "b", "fact": self.source_quote,
                                             "target_link": "来源常带目标回老家，其籍贯提高同籍可能性。", "candidate": "江西",
                                             "uncertainty": "具体亲等未明", "time": {"status": "unknown"}}]}
        result = engine.compile_cards(self.public, self.qs, home, full)
        self.assertEqual(result["held"], [])
        card, = result["cards"]
        self.assertEqual((card["question_id"], card["relation_id"], card["source_person"], card["candidate"]),
                         ("a__home", "r", "b", "江西"))
        self.assertEqual(card["link_evidence"], [self.home_quote])

    def test_hold_unsubstantiated_withdrawal_and_apply_documented_conflict(self):
        initial = {"target_id": "a", "answers": {"a__home": {"value": "江西", "confidence": 0.6},
                                                 "a__pet": {"value": "猫", "confidence": 0.75}}}
        patches = {"target_id": "a", "patches": {
            "a__home": {"value": None, "confidence": 0, "reason": "没有给出父母身份。", "evidence": [],
                        "counterevidence": {"kind": "contradiction", "explanation": "未明说。"}},
            "a__pet": {"value": None, "confidence": 0, "reason": "原先把表姐的猫算到本人名下。",
                       "evidence": [{"record_id": "counter", "quote": "那是表姐的猫，我没有养猫。"}],
                       "counterevidence": {"kind": "wrong_subject", "explanation": "原句明确该猫属于表姐。"}}}}
        merged, history = engine.apply_patch(self.public, self.qs, initial, patches)
        self.assertEqual([item["status"] for item in history], ["held", "applied"])
        self.assertEqual(merged["answers"]["a__home"], initial["answers"]["a__home"])
        self.assertIsNone(merged["answers"]["a__pet"]["value"])


if __name__ == "__main__":
    unittest.main()
