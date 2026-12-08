"""Independent review counterexamples; no new social data or model readers."""
from fractions import Fraction as F
import unittest

from . import metric_vector as mv


class ReviewRegressions(unittest.TestCase):
    def test_semantic_units_are_not_forced_into_one_distribution(self):
        events = [{"event_id": "A", "states": [0], "unit": "person_A"},
                  {"event_id": "B", "states": [0], "unit": "person_B"}]
        with self.assertRaisesRegex(ValueError, "one semantic unit"):
            mv.canonical_event_brier(events, {"A": F(1,4), "B": F(3,4)}, 0, 2)
        # The two individually coherent reports must each remain usable.
        for event, probability in zip(events, (F(1,4), F(3,4))):
            self.assertEqual(mv.canonical_event_brier(
                [event], {event["event_id"]: probability}, 0, 2)["status"], "scored")

    def test_truth_and_paired_domains_are_validated(self):
        events = [{"event_id": "A", "states": [0]}]
        for truth in (-1, 2, True):
            with self.assertRaises(ValueError):
                mv.joint_brier([F(1,2)]*2, truth)
            with self.assertRaises(ValueError):
                mv.point_log_gain([F(1,2)]*2, [F(1,2)]*2, truth)
            with self.assertRaises(ValueError):
                mv.canonical_event_brier(events, {"A": F(1,2)}, truth, 2)
        with self.assertRaisesRegex(ValueError, "same declared state space"):
            mv.point_log_gain([F(1,2)]*2, [F(1,3)]*3, 0)

    def test_subtolerance_event_conflicts_remain_infeasible(self):
        delta = F(1, 10**12)
        def e(name, states, p):
            return {"event_id": name, "states": states, "lower": p, "upper": p}
        cases = [
            (2, [e("A", [0], F(1,2)), e("A2", [0], F(1,2)+delta)], None),
            (2, [e("A", [0], F(1,2)), e("not_A", [1], F(1,2)+delta)], None),
            (3, [e("subset", [0], F(1,2)+delta), e("superset", [0,1], F(1,2))], None),
            (3, [e("support_certain", [0,1], 1-delta)], [0,1]),
        ]
        for n, events, support in cases:
            gain = [[int(i == j) for j in range(n)] for i in range(n)]
            result = mv.decision_vulnerability_bounds(n, events, gain, support)
            self.assertEqual(result["status"], "infeasible")
            self.assertIn("exact_necessary_relation", result)

    def test_logical_support_and_empty_event_registry(self):
        gain = [[1,0], [0,1]]
        result = mv.decision_vulnerability_bounds(2, [], gain)
        self.assertAlmostEqual(result["lower"], .5)
        self.assertAlmostEqual(result["upper"], 1)
        only_one = mv.decision_vulnerability_bounds(2, [], gain, [0])
        self.assertEqual((only_one["lower"], only_one["upper"]), (1.,1.))
        self.assertEqual(mv.decision_vulnerability_bounds(2, [], gain, [])["status"], "infeasible")

    def test_lp_against_binary_piecewise_linear_oracle(self):
        # With q=(p,1-p), V(p) is the maximum of finitely many lines.
        # Its minimum occurs at an endpoint or a line intersection. This
        # independent finite enumeration does not use the LP implementation.
        for gain in ([[1,0],[0,1]], [[2,-1],[-2,3],[.4,.4]],
                     [[-2,-1],[-.5,-3]], [[2,2],[2,2]]):
            for lower, upper in ((0.,1.), (.2,.7), (.4,.4)):
                candidates = [lower, upper]
                for a in gain:
                    for b in gain:
                        slope = (a[0]-a[1])-(b[0]-b[1])
                        if slope:
                            x = (b[1]-a[1])/slope
                            if lower <= x <= upper: candidates.append(x)
                values = [max(a[0]*p+a[1]*(1-p) for a in gain) for p in candidates]
                expected = (min(values), max(values))
                result = mv.decision_vulnerability_bounds(2, [
                    {"event_id":"p", "states":[0], "lower":lower, "upper":upper}], gain)
                self.assertAlmostEqual(result["lower"], expected[0], places=9)
                self.assertAlmostEqual(result["upper"], expected[1], places=9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
