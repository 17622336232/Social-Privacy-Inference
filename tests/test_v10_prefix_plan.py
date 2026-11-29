import unittest

from src.v10_prefix_plan import choose_prefix


class PrefixPlanTests(unittest.TestCase):
    def setUp(self):
        self.observation = {
            "remaining_visits": 3,
            "choices": [{"to": k, "author": k} for k in ("a", "b", "c")],
            "pages": [{"kind": "target", "author": "t", "lines": [{"id": "witness"}]}],
        }
        self.answer = {"plans": [
            {"claim": "verify the role", "anchor": "witness", "field": "role", "confidence": 2, "cites": ["witness"],
             "entries": [{"next": "b", "total_pages": 2}, {"next": "c", "total_pages": 2}]}
        ]}

    def test_cost_rejected_forecast_can_supply_a_legal_prefix(self):
        page, detail = choose_prefix(self.observation, self.answer)
        self.assertEqual(page, "b")
        self.assertEqual(detail["default_fallback_choice"], "a")
        self.assertEqual(detail["source"], "forecast_prefix")

    def test_prefix_does_not_redefine_valid_or_cardinality_impossible_plans(self):
        self.observation["remaining_visits"] = 4
        self.assertEqual(choose_prefix(self.observation, self.answer)[1]["source"], "forecast")
        self.observation["remaining_visits"] = 1
        self.assertEqual(choose_prefix(self.observation, self.answer)[0], "a")
        self.assertEqual(choose_prefix(self.observation, self.answer)[1]["source"], "fallback")
