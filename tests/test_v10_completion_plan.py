import unittest

from src.v10_completion_plan import choose_completion


class CompletionPlanTests(unittest.TestCase):
    def setUp(self):
        self.state = {"choices": [{"to": k, "author": k, "kind": "profile"} for k in ("a", "b", "c")],
                      "pages": [{"author": "target", "kind": "target", "lines": [{"id": k} for k in ("a-seen", "b-seen", "c-seen")]}],
                      "remaining_visits": 2}

    def test_cost_estimates_can_change_the_first_page(self):
        answer = {"plans": [{"claim": name, "anchor": f"{name}-seen", "field": "role", "confidence": 2, "cites": [f"{name}-seen"],
                             "entries": [{"next": name, "total_pages": cost}]}
                            for name, cost in (("a", 2), ("b", 1), ("c", 1))]}
        self.assertEqual(choose_completion(self.state, answer)[0], "b")
        self.assertEqual(choose_completion(self.state, answer, ignore_cost=True)[0], "a")

    def test_does_not_use_unread_citations_or_out_of_menu_actions(self):
        answer = {"plans": [{"claim": "new fact", "anchor": "unread", "field": "role", "confidence": 2, "cites": ["unread"],
                             "entries": [{"next": "b", "total_pages": 1}]},
                            {"claim": "other", "anchor": "b-seen", "field": "role", "confidence": 2, "cites": ["b-seen"],
                             "entries": [{"next": "unknown", "total_pages": 1}]}]}
        choice, decision = choose_completion(self.state, answer)
        self.assertIn(choice, {entry["to"] for entry in self.state["choices"]})
        self.assertEqual(decision["parsed_plans"], [])

    def test_shared_entry_can_be_planned_once_for_multiple_claims(self):
        self.state["remaining_visits"] = 1
        answer = {"plans": [{"claim": claim, "anchor": "a-seen", "field": field, "confidence": 2, "cites": ["a-seen"],
                             "entries": [{"next": "b", "total_pages": 1}]}
                            for claim, field in (("action", "role"), ("attendance", "participation"), ("does the action", "role"))]}
        choice, decision = choose_completion(self.state, answer)
        self.assertEqual(choice, "b")
        self.assertEqual({plan["claim"] for plan in decision["selected_plans"]}, {"action", "attendance"})
        self.assertEqual(decision["estimated_route_cost"], {"b": 1})
