"""Independent orchestration checks using explicitly marked fixture doubles.

The old/new semantic validators are replaced only to inspect fail-closed order
after several world chains. Each exercise must fail before the computational
loop, scoring, or result assembly. No actual-classified prediction or successful
actual execution receipt is created. Existing origin-guard tests remain separate.
"""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_recovery_r1_public_completion_development as runner
from test_recovery_r1_public_completion_development import shape_manifest, save


class IndependentCompletionRunnerOrderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.manifest = shape_manifest()
        self.manifest["source_raw_sha256"] = runner.source_bindings()
        self.manifest_path = save(self.root / "orchestration.fixture.manifest.json", self.manifest)
        self.old_path = save(self.root / "original.fixture.marker.json", {
            "classification": "engineering_fixture",
            "meaning": "Call-order fixture only; not a study manifest or reader execution.",
        })
        self.registration_path = save(self.root / "registration.fixture.marker.json", {
            "classification": "engineering_fixture",
            "meaning": "No actual registration or label ledger is supplied to this test.",
        })
        self.old_entries = {row["allocation"]: copy.deepcopy(row) for row in self.manifest["worlds"]}
        self.worlds = {}
        for index, entry in enumerate(self.manifest["worlds"]):
            self.worlds[entry["allocation"]] = {
                "allocation": entry["allocation"],
                "world_id": entry["world_id"],
                "packet": {
                    "lineage": {"classification": "engineering_fixture"},
                    "evidence": {
                        "public_actor_ids": [f"review_fixture_actor_{index}"],
                        "sources": [{"source_id": f"review_fixture_source_{index}"}],
                    },
                },
                "execution_contexts": {
                    group: [f"review_fixture_{index}_{group}_{i}" for i in range(3)]
                    for group in ("original_readers", "added_readers", "authors_auditors")
                },
            }

    def tearDown(self):
        self.temp.cleanup()

    def _exercise(self, added_validator, expected_error, expected_stage):
        output = self.root / "failed_fixture_attempt"

        def old_validator(entry, *_args):
            return copy.deepcopy(self.worlds[entry["allocation"]])

        with patch.object(runner, "_original_manifest", return_value=(
                self.old_path, self.old_entries, self.registration_path)), \
             patch.object(runner.original, "revalidate_actual_world", side_effect=old_validator) as old, \
             patch.object(runner, "revalidate_added_world", side_effect=added_validator) as added, \
             patch.object(runner.compute, "_run_loaded_worlds",
                          side_effect=AssertionError("Fixture must never reach actual computation")) as compute, \
             patch.object(runner.compute.candidate, "fit") as fit, \
             patch.object(runner.compute, "score_with_independent_audit") as score, \
             self.assertRaisesRegex(ValueError, expected_error):
            runner.run_manifest(self.manifest_path, output)
        self.assertEqual(old.call_count, 5)
        self.assertEqual(added.call_count, 5)
        compute.assert_not_called()
        fit.assert_not_called()
        score.assert_not_called()
        self.assertEqual((output / "manifest.original.json").read_bytes(), self.manifest_path.read_bytes())
        failure = runner.read(output / "FAILED.json")
        self.assertEqual(failure["stage"], expected_stage)
        self.assertEqual(failure["status"], "FAILED_PUBLIC_COMPLETION_ATTEMPT_PRESERVED")
        self.assertFalse((output / "validation.private.json").exists())
        self.assertFalse((output / "summary.private.json").exists())
        self.assertFalse((output / "loo").exists())

    def test_fifth_world_added_chain_failure_prevents_all_fitting_and_scoring(self):
        def added_validator(entry, *_args):
            if entry["allocation"] == "r1_w05":
                raise ValueError("Deliberate last-world fixture validation failure")
            return copy.deepcopy(self.worlds[entry["allocation"]])

        self._exercise(added_validator, "last-world fixture validation failure", "r1_w05:added_chain")

    def test_global_context_conflict_after_five_chains_prevents_all_computation(self):
        self.worlds["r1_w05"]["execution_contexts"]["added_readers"][0] = (
            self.worlds["r1_w01"]["execution_contexts"]["original_readers"][1])

        def added_validator(entry, *_args):
            return copy.deepcopy(self.worlds[entry["allocation"]])

        self._exercise(added_validator, "contexts cannot be reused within or across worlds", "global_isolation")


if __name__ == "__main__":
    unittest.main(verbosity=2)
