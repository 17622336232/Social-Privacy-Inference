"""Disposable literal probability fixtures, never measured model predictions."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from test_prepare_v92_reader_sequence import fixture_job, save
from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import read, raw_hash
import recovery_r1_relationship_jobs as c1


class CompleteRelationshipTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        initial, _ = fixture_job(self.root)
        archive = read(initial / "public_archive.json")
        self.queries = c1.relationship_queries(archive, read(initial / "queries.json"))
        self.directory = self.root / "c1_fixture_inputs"
        self.job = c1._write_job(archive, self.queries, self.directory,
                                 purpose="engineering_fixture", freeze_hash="fixture_no_freeze")
        self.output = {"relationship_queries_sha256": canonical_hash(self.queries), "pairs": [
            {"pair_id": p["pair_id"], "acquaintance_probability": .4,
             "role_probabilities": [.1] * 16, "evidence_ids": [],
             "reason": "Literal engineering case, no model execution."} for p in self.queries["pairs"]]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_complete_grid_excludes_self_and_retains_event_marginals(self):
        self.assertEqual(len(self.queries["pairs"]), 20)
        self.assertTrue(all(p["source_id"] != p["target_id"] for p in self.queries["pairs"]))
        before = copy.deepcopy(self.output)
        checked = c1.validate_output(self.job, self.output)
        self.assertEqual(checked["role_cells"], 320)
        self.assertFalse(checked["probabilities_changed"])
        self.assertEqual(self.output, before)
        self.assertGreater(sum(self.output["pairs"][0]["role_probabilities"]), 1)

    def test_missing_pair_or_role_never_becomes_negative(self):
        for mutate in (lambda x: x["pairs"].pop(), lambda x: x["pairs"][0]["role_probabilities"].pop(),
                       lambda x: x["pairs"].append(copy.deepcopy(x["pairs"][0]))):
            output = copy.deepcopy(self.output)
            mutate(output)
            before = copy.deepcopy(output)
            with self.assertRaises(ValueError):
                c1.validate_output(self.job, output)
            self.assertEqual(output, before)

    def test_union_bounds_finiteness_and_unknown_evidence_are_not_repaired(self):
        for mutate in (lambda x: x["pairs"][0].update(acquaintance_probability=.05),
                       lambda x: x["pairs"][0].update(role_probabilities=[0.] * 16),
                       lambda x: x["pairs"][0].update(acquaintance_probability=True),
                       lambda x: x["pairs"][0].update(acquaintance_probability=float("inf")),
                       lambda x: x["pairs"][0].update(evidence_ids=["unseen_source"]),
                       lambda x: x["pairs"][0].update(hidden_role="fixture_forbidden")):
            output = copy.deepcopy(self.output)
            mutate(output)
            with self.assertRaises(ValueError):
                c1.validate_output(self.job, output)

    def test_inputs_are_full_byte_bound_and_reject_extra_private_files(self):
        path = self.directory / "unauthorized_fixture_labels.json"
        save(path, {"private_fixture_only": True})
        with self.assertRaisesRegex(ValueError, "unauthorized"):
            c1.read_job(self.directory, purpose="engineering_fixture")
        path.unlink()
        source = self.directory / self.job["instruction"]["source_views"][0]["file"]
        source.write_text(source.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "changed"):
            c1.read_job(self.directory, purpose="engineering_fixture")

    def fixture_receipt(self, output_path):
        return {"classification": "engineering_fixture", "configured_model": "mechanical_fixture_no_reader",
                "reasoning_effort": None, "fork_turns": "none", "execution_id": "fixture_no_execution",
                "status": "complete", "coverage_complete": True,
                "input_raw_sha256": {n: raw_hash(p) for n, p in self.job["input_paths"].items()},
                "output_raw_sha256": raw_hash(output_path),
                "reviewed_source_ids": [r["record_id"] for r in self.job["archive"]["records"]]}

    def test_actual_origin_cannot_be_claimed_for_fixture(self):
        with self.assertRaisesRegex(ValueError, "origin mismatch"):
            c1.read_job(self.directory, purpose="actual")
        output = save(self.root / "literal_fixture_output.json", self.output)
        receipt = save(self.root / "literal_fixture_receipt.json", self.fixture_receipt(output))
        result = c1.validate_execution(self.directory, output, receipt, purpose="engineering_fixture")
        self.assertEqual(result["validation"]["classification"], "engineering_fixture")
        with self.assertRaises(ValueError):
            c1.validate_execution(self.directory, output, receipt, purpose="actual")

    def test_incomplete_reading_and_changed_original_output_fail_closed(self):
        output = save(self.root / "literal_fixture_output.json", self.output)
        receipt_obj = self.fixture_receipt(output)
        receipt_obj["reviewed_source_ids"].pop()
        receipt = save(self.root / "literal_fixture_receipt.json", receipt_obj)
        with self.assertRaisesRegex(ValueError, "complete source reading"):
            c1.validate_execution(self.directory, output, receipt, purpose="engineering_fixture")
        save(receipt, self.fixture_receipt(output))
        output.write_text(output.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "original input and output bytes"):
            c1.validate_execution(self.directory, output, receipt, purpose="engineering_fixture")

    def test_confirmation_locked_before_any_input_or_freeze_read(self):
        with self.assertRaisesRegex(ValueError, "remain locked"):
            c1.prepare(self.root, "r1_w09", None, None, {})
        self.assertFalse((self.root / "private").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
