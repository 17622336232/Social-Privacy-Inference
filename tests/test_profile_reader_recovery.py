import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from profile_lab.reader import LEGACY_MODEL, MODEL, ReaderBlocked, SubscriptionReader
from src.study_io import save


class ReaderRecoveryTest(unittest.TestCase):
    def test_completed_turn_can_be_sealed_without_dispatch(self):
        with TemporaryDirectory() as directory:
            first = SubscriptionReader(Path(directory) / "requests", max_calls=1)
            path = self.interrupted(first)
            recovered = SubscriptionReader(first.root, max_calls=0)
            with patch("profile_lab.reader.model_request") as sender:
                self.assertEqual(recovered.ask("test", "Use the packet.", {"x": 1}), {"x": 1})
                sender.assert_not_called()
            manifest = json.loads((path / "receipt.json").read_text())
            self.assertEqual(manifest["model"], MODEL)
            self.assertTrue(manifest["recovered_from_completed_turn"])
            self.assertEqual(recovered.cost()["actual_calls"], 0)

    def test_recovery_does_not_accept_other_provider_model(self):
        with TemporaryDirectory() as directory:
            first = SubscriptionReader(Path(directory) / "requests", max_calls=1)
            attempt = self.interrupted(first)
            meta = json.loads((attempt / "run.json").read_text())
            save(attempt / "run.json", {**meta, "model": LEGACY_MODEL})
            recovered = SubscriptionReader(first.root, max_calls=0)
            with patch("profile_lab.reader.model_request") as sender:
                with self.assertRaisesRegex(ReaderBlocked, "inspect its private receipt"):
                    recovered.ask("test", "Use the packet.", {"x": 1})
                sender.assert_not_called()
            self.assertFalse((attempt / "receipt.json").exists())

    def interrupted(self, reader):
        def leave_completed_turn(cli, prompt, attempt, meta, timeout, paused):
            save(attempt / "run.json", {**meta, "status": "started"})
            save(attempt / "response.txt", {"x": 1})
            (attempt / "events.jsonl").write_text('{"type":"turn.started"}\n{"type":"turn.completed","usage":{}}\n')
            raise KeyboardInterrupt

        with patch.object(reader, "status", return_value=True), patch(
                "profile_lab.reader.model_request", side_effect=leave_completed_turn):
            with self.assertRaises(KeyboardInterrupt):
                reader.ask("test", "Use the packet.", {"x": 1})
        return next(reader.root.iterdir())


if __name__ == "__main__":
    unittest.main()
