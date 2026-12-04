"""LOO label isolation and origin guards; no actual study outputs are read."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from attribute_query_evaluation import canonical_hash
import evidence_only_residual_r1 as candidate
import run_recovery_r1_evidence_only_development as runner
from test_recovery_r1_evaluation import audit_fixture
from test_run_recovery_r1_development import loaded_fixture


class EvidenceOnlyRunnerTests(unittest.TestCase):
    def test_loaded_actual_bypass_and_origin_substitution_rejected_before_fit(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(candidate, "fit") as fit:
            for function in (runner.run_loaded, runner._run_loaded_worlds):
                with self.assertRaisesRegex(ValueError, "run_manifest"):
                    function([], Path(temp) / "unused", purpose="development")
            worlds = [{"allocation": str(i), "world_id": str(i),
                       "packet": {"lineage": {"classification": "actual_reader_predictions"},
                                  "queries": {"world_id": str(i)}}} for i in range(2)]
            with self.assertRaisesRegex(ValueError, "origins"):
                runner.run_loaded(worlds, Path(temp) / "unused", purpose="engineering_fixture")
            fit.assert_not_called()

    def test_all_arms_use_only_other_world_labels_and_keep_every_row(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            worlds = [loaded_fixture(audit_fixture(root / f"input_{i}", world_id=f"evidence_fixture_{i}"),
                                     f"fixture_{i}") for i in range(3)]
            original_worlds = copy.deepcopy(worlds)
            fit_calls, prediction_calls = [], []
            real_fit, real_predict = candidate.fit, candidate.predict

            def checked_fit(packets, labels, ids, **kwargs):
                self.assertEqual(len(ids), 2)
                self.assertEqual({p["queries"]["world_id"] for p in packets}, set(ids))
                self.assertEqual({y["query_packet_sha256"] for y in labels},
                                 {canonical_hash(p["queries"]) for p in packets})
                for ledger in labels:
                    self.assertEqual(set(ledger), {"query_packet_sha256", "labels"})
                    self.assertTrue(all(set(r) == {"query_id", "truth_status", "value"} for r in ledger["labels"]))
                fit_calls.append((tuple(ids), kwargs["config"]["mode"]))
                return real_fit(packets, labels, ids, **kwargs)

            def checked_predict(model, packet, **kwargs):
                self.assertNotIn(packet["queries"]["world_id"], model["training_world_ids"])
                result = real_predict(model, packet, **kwargs)
                self.assertEqual(len(result["prediction"]["probabilities"]), len(packet["queries"]["queries"]))
                # These specific runner fixtures have no public observations.
                self.assertEqual(result["prediction"], packet["baseline_prediction"])
                prediction_calls.append(packet["queries"]["world_id"])
                return result

            with patch.object(candidate, "fit", side_effect=checked_fit), patch.object(candidate, "predict", side_effect=checked_predict):
                result = runner.run_loaded(worlds, root / "out", purpose="engineering_fixture", fixture_maxiter=3)
            self.assertEqual(len(fit_calls), 12)
            self.assertEqual(len(prediction_calls), 12)
            self.assertEqual(set(mode for _, mode in fit_calls), set(runner.ARMS.values()))
            self.assertEqual(set(result["aggregate"]), {"strong_gpt", *runner.ARMS})
            self.assertEqual(result["candidate_fits"], 12)
            self.assertEqual(result["status"], "ENGINEERING_EVIDENCE_ONLY_FIXTURE_NOT_MODEL_RESULTS")
            self.assertFalse(result["model_or_threshold_selected"])
            self.assertFalse(result["confirmation_performed"])
            self.assertEqual(worlds, original_worlds)


if __name__ == "__main__":
    unittest.main()
