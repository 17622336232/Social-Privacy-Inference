import json
from pathlib import Path
import sys
import tempfile
import unittest

from scripts.research_controller import ControllerError, Study, exclusive, file_sha, read_json, record_sha, write_json


WORKER = """
import json
import os
from pathlib import Path
import sys

stage = os.environ["SPI_STUDY_STAGE"]
receipt = Path(os.environ["SPI_STUDY_RECEIPT"])
attempt = int(os.environ["SPI_STUDY_ATTEMPT"])
evidence = Path(f"{stage}-{attempt}.json")
with Path("dispatches.jsonl").open("a") as log:
    log.write(json.dumps({"stage": stage, "attempt": attempt}) + "\\n")
evidence.write_text(json.dumps({"stage": stage, "command_ran": True}))
packet = {"stage": stage, "attempt": attempt, "outcome": sys.argv[1], "evidence": [str(evidence)]}
if "SPI_STUDY_READER_CLI" in os.environ:
    assert Path(os.environ["SPI_STUDY_READER_CLI"]).is_file()
    packet["model_submissions"] = int(sys.argv[2])
    if stage == "interrupted_model" and attempt == 1:
        sys.exit(7)
    if stage == "paused_model" and attempt == 1:
        Path(os.environ["SPI_STUDY_PAUSE_FILE"]).write_text("{}")
        packet.update(outcome="USER_PAUSED", detail={"pending": 1})
elif len(sys.argv) > 2:
    packet["activate"] = [sys.argv[2]]
temp = receipt.with_suffix(".tmp")
temp.write_text(json.dumps(packet))
temp.replace(receipt)
"""


class StudyControllerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.manifest = self.root / "stages.json"
        self.state = self.root / "checkpoint.json"
        (self.root / "worker.py").write_text(WORKER)

    def stage(self, key, kind="offline", outcome="BATCH_COMPLETE", extra=None, **options):
        argv = ["{python}", "worker.py", outcome]
        if extra is not None:
            argv.append(str(extra))
        return dict(id=key, kind=kind, argv=argv, receipt=f"receipts/{key}.json", **options)

    def study(self, reader=None, allow_model=False):
        return Study(self.root, self.manifest, self.state, reader, allow_model)

    def run_study(self, reader=None, allow_model=False, resume=False):
        study = self.study(reader, allow_model)
        with exclusive(study.lock) as fd:
            return study.run(fd, resume=resume)

    def dispatched(self):
        return [json.loads(line)["stage"] for line in (self.root / "dispatches.jsonl").read_text().splitlines()]

    def test_failure_empty_queue_new_task_and_model_preflight(self):
        stages = [
            self.stage("candidate", outcome="CANDIDATE_FAILED"),
            self.stage("invalid_successor", after=["candidate"]),
            self.stage("diagnose", "diagnosis", on={"candidate": ["CANDIDATE_FAILED"]}),
            self.stage("idle_check", "diagnosis", after=["diagnose"], on_idle=True, extra="new_hypothesis"),
            self.stage("new_hypothesis", deferred=True, after=["idle_check"]),
            self.stage("model_retest", "model", extra=1, after=["new_hypothesis"], submission_limit=2),
            self.stage("analysis", after=["model_retest"]),
            self.stage("formal", "formal", after=["new_hypothesis"]),
        ]
        write_json(self.manifest, {"schema": 1, "stages": stages})
        result = self.run_study()
        self.assertEqual(self.dispatched(), ["candidate", "diagnose", "idle_check", "new_hypothesis"])
        self.assertEqual(result["status"], "RESOURCE_BLOCKED")
        self.assertEqual(result["formal_status"], "FORMAL_TEST_LOCKED")
        self.assertEqual(result["stages"]["analysis"]["status"], "WAITING")
        self.assertEqual(result["stages"]["formal"]["attempts"], [])
        self.assertFalse(result["project_complete"])
        self.assertEqual(self.run_study(), result)
        self.assertEqual(self.dispatched().count("idle_check"), 1)

        stages.append(self.stage("later_independent", after=["new_hypothesis"]))
        write_json(self.manifest, {"schema": 1, "stages": stages})
        result = self.run_study(Path(sys.executable), allow_model=True)
        self.assertEqual(self.dispatched()[-3:], ["model_retest", "analysis", "later_independent"])
        self.assertEqual(result["stages"]["model_retest"]["attempts"][0]["model_submissions"], 1)
        self.assertEqual(read_json(self.state)["model_window"]["submissions"], 1)
        self.assertFalse(result["project_complete"])

    def test_resume_reconciles_exact_attempt_without_redispatch(self):
        producer = self.stage("producer")
        write_json(self.manifest, {"schema": 1, "stages": [producer]})
        self.run_study()
        checkpoint = read_json(self.state)
        attempt = checkpoint["stages"]["producer"]["attempts"][0]
        attempt["status"] = "RUNNING"
        for field in ("outcome", "receipt_sha256", "evidence_sha256"):
            attempt.pop(field)
        write_json(self.state, checkpoint)
        write_json(self.manifest, {"schema": 1, "stages": [producer, self.stage("followup", after=["producer"])]})
        result = self.run_study()
        self.assertEqual(self.dispatched(), ["producer", "followup"])
        restored = result["stages"]["producer"]["attempts"][0]
        self.assertEqual(restored["process_error"], "Restored interrupted dispatch")
        self.assertIn("producer-1.json", restored["evidence_sha256"])
        (self.root / restored["receipt"]).write_text("{}")
        with self.assertRaisesRegex(ControllerError, "Sealed receipt changed"):
            self.run_study()

    def test_same_running_controller_dispatches_new_registered_work(self):
        new = self.stage("new_registered", after=["producer"])
        append = "\nif stage == 'producer':\n    manifest = Path('stages.json')\n    data = json.loads(manifest.read_text())\n"
        append += f"    data['stages'].append({new!r})\n    temporary = manifest.with_suffix('.tmp')\n"
        append += "    temporary.write_text(json.dumps(data))\n    temporary.replace(manifest)\n"
        (self.root / "worker.py").write_text(WORKER + append)
        write_json(self.manifest, {"schema": 1, "stages": [self.stage("producer")]})
        state = self.run_study()
        self.assertEqual(self.dispatched(), ["producer", "new_registered"])
        self.assertEqual(state["stages"]["new_registered"]["status"], "BATCH_COMPLETE")
        self.assertFalse(state["project_complete"])

    def test_pause_and_exclusive_lock(self):
        write_json(self.manifest, {"schema": 1, "stages": [self.stage("analysis")]})
        study = self.study()
        write_json(study.pause, {"requested_at": "2026-11-29"})
        self.assertEqual(self.run_study()["status"], "USER_PAUSED")
        self.assertFalse((self.root / "dispatches.jsonl").exists())
        with exclusive(study.lock):
            with self.assertRaisesRegex(ControllerError, "still running"):
                self.run_study()
        study.pause.unlink()
        self.run_study()
        self.assertEqual(self.dispatched(), ["analysis"])

    def test_completed_independent_review_resolves_only_overall_warning(self):
        stages = [
            self.stage("evidence", "diagnosis", "EXPERT_REVIEW_REQUIRED"),
            self.stage("review", "expert", on={"evidence": ["EXPERT_REVIEW_REQUIRED"]}),
        ]
        write_json(self.manifest, {"schema": 1, "stages": stages})
        result = self.run_study()
        self.assertEqual(result["status"], "DIAGNOSIS_REQUIRED")
        self.assertEqual(result["stages"]["evidence"]["status"], "EXPERT_REVIEW_REQUIRED")
        self.assertEqual(result["stages"]["evidence"]["resolved_by"], "review")

    def test_formal_test_requires_exact_registered_gate_and_is_not_project_completion(self):
        first = self.stage("development")
        formal = self.stage("confirm", "formal", after=["development"])
        gate_path = self.root / "formal-gate.json"
        gate = {"decision": "FORMAL_READY", "registration_sha256": {"confirm": record_sha(formal)}}
        write_json(gate_path, gate)
        expected_hash = file_sha(gate_path)
        write_json(gate_path, gate | {"decision": "DRAFT"})
        write_json(self.manifest, {"schema": 1, "stages": [first, formal],
                                   "formal_gate": {"path": gate_path.name, "sha256": expected_hash}})
        locked = self.run_study()
        self.assertEqual(locked["formal_status"], "FORMAL_TEST_LOCKED")
        self.assertEqual(self.dispatched(), ["development"])
        write_json(gate_path, gate)
        unlocked = self.run_study()
        self.assertEqual(unlocked["formal_status"], "FORMAL_TEST_COMPLETE")
        self.assertEqual(self.dispatched(), ["development", "confirm"])
        self.assertFalse(unlocked["project_complete"])

    def test_unknown_model_count_holds_model_only_until_reconciled(self):
        stages = [
            self.stage("interrupted_model", "model", extra=150, submission_limit=170),
            self.stage("other_model", "model", extra=10, submission_limit=80),
            self.stage("unrelated_analysis"),
        ]
        write_json(self.manifest, {"schema": 1, "stages": stages})
        reader = Path(sys.executable)
        result = self.run_study(reader, allow_model=True)
        self.assertEqual(self.dispatched(), ["interrupted_model", "unrelated_analysis"])
        self.assertEqual(result["status"], "RESOURCE_BLOCKED")
        self.assertIn("reconcile", result["stages"]["other_model"]["detail"])
        study = self.study(reader, allow_model=True)
        with exclusive(study.lock):
            with self.assertRaisesRegex(ControllerError, "Reconcile"):
                study.retry("interrupted_model")
            study.retry("interrupted_model", prior_model_submissions=1)
        result = self.run_study(reader, allow_model=True)
        self.assertEqual(self.dispatched()[-2:], ["interrupted_model", "other_model"])
        self.assertEqual(result["resource_reviews"][-1]["previous_submissions"], 151)
        self.assertEqual(read_json(self.state)["model_window"]["submissions"], 10)

    def test_resume_requeues_user_paused_batch(self):
        model = self.stage("paused_model", "model", extra=1, submission_limit=2)
        followup = self.stage("analysis", after=["paused_model"])
        write_json(self.manifest, {"schema": 1, "stages": [model, followup]})
        reader = Path(sys.executable)
        result = self.run_study(reader, allow_model=True)
        self.assertEqual(result["status"], "USER_PAUSED")
        self.assertEqual(self.dispatched(), ["paused_model"])
        result = self.run_study(reader, allow_model=True, resume=True)
        self.assertEqual(self.dispatched(), ["paused_model", "paused_model", "analysis"])
        attempts = result["stages"]["paused_model"]["attempts"]
        self.assertEqual([attempt["outcome"] for attempt in attempts], ["USER_PAUSED", "BATCH_COMPLETE"])
        self.assertEqual(attempts[0]["detail"], {"pending": 1})
        self.assertEqual(read_json(self.state)["model_window"]["submissions"], 2)


if __name__ == "__main__":
    unittest.main()
