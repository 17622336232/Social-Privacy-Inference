"""Analytical fixtures for actual-score preservation and acquisition boundaries."""
import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from test_profile_pipeline import archive_fixture, baseline
from profile_pipeline import acquire_scope, normalize_relation_output, ledger_world
from relation_frontier import extract_frontier, rank_frontier, reader_pair_scores
from relation_residual import fit_relation_residual


class FrontierResidualTests(unittest.TestCase):
    def setUp(self):
        self.packet, _ = acquire_scope(archive_fixture(), ["target"], account_budget=1)
        self.reader = baseline(self.packet)
        self.frontier = extract_frontier(self.packet, ["target"], self.reader)
        self.features = self.frontier["rows"][0]["features"]
        self.model = fit_relation_residual([
            {"world_id": "fixture", "source_id": str(i), "target_id": "t", "features": self.features,
             "gpt_score": p, "personal_tie_label": y}
            for i, (p, y) in enumerate(((.2, 0), (.4, 1), (.7, 1)))
        ], ["fixture"], list(self.features))

    def test_actual_matrix_is_default_and_zero_residual_preserves_exact_score(self):
        direct = rank_frontier(self.frontier)["ranked_accounts"][0]
        self.assertEqual(direct["relationship_priority"], .8)
        self.assertEqual(direct["baseline_relative_score_change"], 0)
        result = rank_frontier(self.frontier, self.model, correction_strength=0)["ranked_accounts"][0]
        self.assertEqual(result["relationship_priority"], direct["relationship_priority"])

    def test_residual_cannot_use_missing_scores_or_historical_weights(self):
        no_reader = extract_frontier(self.packet, ["target"])
        with self.assertRaisesRegex(ValueError, "actual reader score"):
            rank_frontier(no_reader, self.model)
        historical = copy.deepcopy(self.model); historical["purpose"] = "historical_diagnostic"
        with self.assertRaisesRegex(ValueError, "Historical"):
            rank_frontier(self.frontier, historical)

    def test_lossless_normalization_keeps_all_actual_scores(self):
        normalized = {"relations": normalize_relation_output(self.reader, ledger_world(self.packet, ["target"]))}
        ids = [a["actor_id"] for a in self.packet["visible_identities"]]
        self.assertEqual(reader_pair_scores(self.reader, ids, ["target"]),
                         reader_pair_scores(normalized, ids, ["target"]))

    def test_missing_self_or_stale_unseen_pairs_are_rejected(self):
        broken = copy.deepcopy(self.reader)
        broken["acquaintance"]["scores"][0] = [None]
        with self.assertRaises(ValueError):
            extract_frontier(self.packet, ["target"], broken)
        broken = copy.deepcopy(self.reader)
        broken["acquaintance"]["source_order"].append("unseen")
        broken["acquaintance"]["scores"].append([.5])
        with self.assertRaises(ValueError):
            extract_frontier(self.packet, ["target"], broken)


if __name__ == "__main__":
    unittest.main()
