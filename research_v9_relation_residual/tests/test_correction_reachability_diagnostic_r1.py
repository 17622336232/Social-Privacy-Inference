"""Ceiling diagnostics on explicit artificial vectors, not study results."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from correction_reachability_diagnostic_r1 import named_category_reachability


class ReachabilityTests(unittest.TestCase):
    def test_middle_of_segment_can_win_without_winning_either_endpoint(self):
        result = named_category_reachability([.6, .35, .05], [.05, .35, .6], 1)
        self.assertTrue(result["reachable_with_ties"])
        # Simply taking the union of endpoint successes would miss this case.
        self.assertNotEqual(result["closed_interval"], ["0", "1"])

    def test_never_dominant_and_exact_tie_cases(self):
        self.assertFalse(named_category_reachability([.7, .2, .1], [.2, .7, .1], 2)["reachable_with_ties"])
        self.assertEqual(named_category_reachability([1., 0.], [0., 1.], 1)["closed_interval"], ["1/2", "1"])
        self.assertEqual(named_category_reachability([.5, .5], [.5, .5], 1)["closed_interval"], ["0", "1"])


if __name__ == "__main__":
    unittest.main()
