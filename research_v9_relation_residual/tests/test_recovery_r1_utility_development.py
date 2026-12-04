"""Outer/inner world isolation for utility-gate engineering fixtures only."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_recovery_r1_utility_development as runner
import correction_utility_gate_r1 as extension
import typed_temporal_residual_v92 as core
from test_recovery_r1_evaluation import audit_fixture
from test_run_recovery_r1_development import loaded_fixture


class NestedRunnerTests(unittest.TestCase):
    def test_two_worlds_cannot_supply_an_inner_and_outer_holdout(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "three to five"):
                runner.run_loaded([{}, {}], Path(temp) / "out", purpose="engineering_fixture")

    def test_origin_guard_precedes_fitting(self):
        worlds = [{"world_id": str(i), "packet": {"lineage": {"classification": "actual_reader_predictions"},
                                                    "queries": {"world_id": str(i)}}} for i in range(3)]
        with tempfile.TemporaryDirectory() as temp, patch.object(core, "fit") as fit:
            with self.assertRaisesRegex(ValueError, "origins"):
                runner.run_loaded(worlds, Path(temp) / "out", purpose="engineering_fixture")
            fit.assert_not_called()

    def test_nested_full_run_keeps_outer_labels_out_and_reuses_identical_training_sets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            worlds = []
            for i in range(3):
                # audit_fixture expects a directory and creates literal,
                # explicitly tagged engineering labels and public judgments.
                bundle = audit_fixture(root / f"source{i}", world_id=f"utility_nested_fixture_{i}")
                worlds.append(loaded_fixture(bundle, f"fixture_{i}"))
            original_fit, original_predict, original_gate = core.fit, extension.predict, extension.fit_oof
            core_calls, gate_calls, prediction_calls = [], [], []

            def checked_fit(packets, labels, ids, **kwargs):
                self.assertEqual(set(ids), {p["queries"]["world_id"] for p in packets})
                for label in labels:
                    self.assertEqual(set(label), {"query_packet_sha256", "labels"})
                    self.assertTrue(all(set(row) == {"query_id", "truth_status", "value"} for row in label["labels"]))
                core_calls.append((tuple(sorted(ids)), kwargs["config"]["mode"]))
                return original_fit(packets, labels, ids, **kwargs)

            def checked_gate(records, ids, **kwargs):
                for record in records:
                    wid = record["packet"]["queries"]["world_id"]
                    self.assertEqual(set(record["base_model"]["training_world_ids"]), set(ids) - {wid})
                gate_calls.append(tuple(sorted(ids)))
                return original_gate(records, ids, **kwargs)

            def checked_predict(model, base, packet, **kwargs):
                held = packet["queries"]["world_id"]
                self.assertNotIn(held, model["training_world_ids"])
                self.assertNotIn(held, base["training_world_ids"])
                self.assertEqual(set(base["training_world_ids"]), set(model["training_world_ids"]))
                prediction_calls.append(held)
                return original_predict(model, base, packet, **kwargs)

            with patch.object(core, "fit", side_effect=checked_fit), \
                 patch.object(extension, "fit_oof", side_effect=checked_gate), \
                 patch.object(extension, "predict", side_effect=checked_predict):
                summary = runner.run_loaded(worlds, root / "nested", purpose="engineering_fixture", fixture_maxiter=2)
            self.assertEqual(summary["status"], "ENGINEERING_NESTED_UTILITY_FIXTURE_NOT_MODEL_RESULTS")
            self.assertEqual(summary["core_fits"], 35)  # seven distinct nonempty subsets x five modes
            self.assertEqual(len(core_calls), len(set(core_calls)))
            self.assertEqual(len(prediction_calls), 3 * len(runner.ARMS))
            self.assertEqual(len(gate_calls), 4 * len(runner.ARMS))
            self.assertEqual(set(summary["aggregate"]), {"strong_gpt", *runner.ARMS})
            self.assertFalse(summary["model_or_threshold_selected"])
            self.assertFalse(summary["gate_training_losses_are_heldout_results"])
            self.assertEqual(set(summary["final_candidates"]), set(runner.ARMS))
            self.assertTrue((root / "nested/summary.private.json").is_file())


if __name__ == "__main__":
    unittest.main()
