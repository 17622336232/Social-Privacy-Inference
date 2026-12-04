"""Independent final-assembly regressions on disposable fixtures only.

The production actual-only gate remains intact. Each test first constructs and
validates the three stages in engineering_fixture mode. Only for inspecting the
downstream assembler body, validate_execution is replaced with those already
checked fixture tuples; compilation and writing are mocked. No actual-classified
packet/receipt is persisted, and no genuine reader execution is claimed.
"""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_pair_completion_r1 as completion
from test_public_pair_completion_r1 import (
    added_receipt, literal_completion, literal_ledger, prior_fixture, save,
)


class IndependentCompletionAssemblyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        old_job, old_output, old_receipt = prior_fixture(self.root)
        self.old_value = completion.read(old_output)
        ledger_job = self.root / "ledger_input"
        completion.prepare_ledger(old_job, old_output, old_receipt, ledger_job,
                                  self.root / "ledger.prep.json", purpose="engineering_fixture")
        ledger = literal_ledger(completion._read_job(ledger_job, purpose="engineering_fixture"))
        ledger_output = save(self.root / "ledger.output.json", ledger)
        ledger_receipt = added_receipt(ledger_job, ledger_output, self.root / "ledger.receipt.json",
                                       "independent_fixture_ledger")
        pair_job = self.root / "pair_input"
        completion.prepare_next(ledger_job, ledger_output, ledger_receipt, pair_job,
                                self.root / "pair.prep.json", purpose="engineering_fixture")
        pair_output = save(self.root / "pair.output.json",
                           literal_completion(completion._read_job(pair_job, purpose="engineering_fixture")))
        pair_receipt = added_receipt(pair_job, pair_output, self.root / "pair.receipt.json",
                                     "independent_fixture_pairs")
        strong_job = self.root / "strong_input"
        completion.prepare_next(pair_job, pair_output, pair_receipt, strong_job,
                                self.root / "strong.prep.json", purpose="engineering_fixture")
        self.new_value = copy.deepcopy(self.old_value)
        queries = completion.read(strong_job / "queries.json")
        values = queries["queries"][0]["values"]
        self.new_value["probabilities"][0].update(
            p={values[0]: .75}, default_probability=.25 / (len(values) - 1),
            reason="Predetermined nonuniform review fixture; never a model output.")
        strong_output = save(self.root / "strong.output.json", self.new_value)
        strong_receipt = added_receipt(strong_job, strong_output, self.root / "strong.receipt.json",
                                       "independent_fixture_strong")
        self.paths = [(ledger_job, ledger_output, ledger_receipt),
                      (pair_job, pair_output, pair_receipt),
                      (strong_job, strong_output, strong_receipt)]
        self.checked = [completion.validate_execution(*paths, purpose="engineering_fixture")
                        for paths in self.paths]
        self.destination = self.root / "never_written_packet.json"
        self.receipt_destination = self.root / "never_written_receipt.json"

    def tearDown(self):
        self.tmp.cleanup()

    def invoke_assembler_body(self, paths=None, checked=None):
        paths = self.paths if paths is None else paths
        checked = self.checked if checked is None else checked
        with patch.object(completion, "validate_execution", side_effect=checked), \
             patch.object(completion.engine, "compile_packet") as compiler, \
             patch.object(completion.engine, "write_new") as writer:
            report = completion.finalize(
                *(path for triplet in paths for path in triplet),
                self.destination, self.receipt_destination)
            packet = copy.deepcopy(compiler.call_args.args[0])
            writes = [copy.deepcopy(call.args) for call in writer.call_args_list]
        self.assertFalse(self.destination.exists())
        self.assertFalse(self.receipt_destination.exists())
        return packet, report, writes

    def test_final_assembler_inherits_new_strong_exactly_and_keeps_receipt_roles(self):
        packet, report, writes = self.invoke_assembler_body()
        self.assertEqual(packet["baseline_prediction"], self.new_value)
        self.assertNotEqual(packet["baseline_prediction"], self.old_value)
        self.assertEqual(packet["lineage"]["baseline_prediction_sha256"], completion.canonical_hash(self.new_value))
        for key, index in (("baseline_execution_receipt_sha256", 2),
                           ("observation_execution_receipt_sha256", 0),
                           ("c1_execution_receipt_sha256", 1)):
            self.assertEqual(packet["lineage"][key], completion.raw_hash(self.paths[index][2]))
        self.assertEqual(packet["evidence"]["observations"], self.checked[0][1]["observations"])
        self.assertEqual(report["baseline_role"], completion.STRONG)
        self.assertEqual(report["shared_added_logical_reader_stages"], 3)
        self.assertFalse(report["token_or_cost_equality_claim"])
        self.assertFalse(report["semantic_reading_or_correctness_certified"])
        self.assertEqual(len(writes), 2)
        self.assertEqual(writes[0][1], packet)

    def test_final_assembler_rejects_canonical_equal_but_byte_different_ledger(self):
        alternate = self.root / "alternate_whitespace_ledger.json"
        alternate.write_bytes(self.paths[0][1].read_bytes() + b"\n")
        self.assertEqual(completion.read(alternate), self.checked[0][1])
        changed = list(self.paths)
        changed[0] = (changed[0][0], alternate, changed[0][2])
        with self.assertRaisesRegex(ValueError, "exact complete shared output bytes"):
            self.invoke_assembler_body(paths=changed)
        self.assertFalse(self.destination.exists())

    def test_final_assembler_rejects_execution_identity_chain_substitution(self):
        checked = list(self.checked)
        bad_receipt = copy.deepcopy(checked[1][2])
        bad_receipt["execution_id"] = "different_fixture_pair_context"
        checked[1] = (checked[1][0], checked[1][1], bad_receipt)
        with self.assertRaisesRegex(ValueError, "lineage does not match actual preceding contexts"):
            self.invoke_assembler_body(checked=checked)
        self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
