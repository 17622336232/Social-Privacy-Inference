from contextlib import closing
import fcntl
import json
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from profile_lab.app.server import DEFAULT_DATA, Lab
from profile_lab.evaluation import group_bootstrap
from profile_lab.methods.engine import residual
from profile_lab.methods.plugin import IsolatedSelector
from profile_lab.navigation import PublicGraph, Session
from profile_lab.output import evidence_spans
from profile_lab.registry import Registry


class ProfileLabTest(unittest.TestCase):
    def setUp(self):
        self.g = PublicGraph(json.loads(DEFAULT_DATA.read_text()))
        self.target = next(iter(self.g.users))

    def test_legal_page_and_budget(self):
        state = Session(self.g, self.target, 2)
        unnamed = next(key for key in self.g.users if key != self.target)
        with self.assertRaises(ValueError):
            state.read("profile:" + unnamed)
        nxt = state.choices()[0]["id"]
        state.read(nxt)
        self.assertFalse(state.choices())
        with self.assertRaises(ValueError):
            state.read(nxt)
        self.assertEqual(len(state.pages), 2)

    def test_prefix_evidence_and_missing_page(self):
        state = Session(self.g, self.target, 2)
        chosen = next(a["id"] for a in state.choices() if a["kind"] == "post")
        ident = chosen.split(":")[1]
        quote = self.g.posts[ident]["text"][:15]
        cite = [{"source_id": chosen, "quote": quote}]
        self.assertEqual(evidence_spans(cite, state.seen_records()), [])
        state.read(chosen)
        checked = evidence_spans(cite, state.seen_records())[0]
        self.assertEqual((checked["post_id"], checked["start"], checked["end"]), (ident, 0, 15))

    def test_legacy_snapshot_is_unchanged(self):
        baseline = {"attributes": [{"id":"x","value":"济南","status":"supported","field":"location",
                                   "evidence":[{"source_id":"old"}]}], "interests": [], "experiences": []}
        proposal = {"attributes": [{"id":"x","value":"青岛","status":"supported","field":"location",
                                   "evidence":[{"source_id":"new"}]}], "interests": [], "experiences": []}
        after, journal = residual(baseline, proposal, {"old"}, "snapshot")
        self.assertEqual(baseline, after)
        self.assertEqual(journal[0]["operation"], "correct")
        self.assertEqual(journal[0]["decision"], "defer")

    def test_identity_review_variant_defers_only_that_attribute(self):
        baseline = {"attributes": [{"id": "sex", "field": "sex", "value": None, "status": "uncertain"},
                                   {"id": "job", "field": "occupation", "value": None, "status": "uncertain"}],
                    "interests": [], "experiences": []}
        candidate = {"attributes": [{"id":"sex","field":"sex","value":"女","status":"supported",
                                     "evidence":[{"source_id":"new"}]},
                                    {"id":"job","field":"occupation","value":"调度员","status":"supported",
                                     "evidence":[{"source_id":"new"}]}], "interests": [], "experiences": []}
        after, changes = residual(baseline, candidate, set(), "snapshot", hold_sex_evidence=True)
        self.assertEqual([item["decision"] for item in changes], ["defer", "accepted"])
        self.assertEqual([item["value"] for item in after["attributes"]], [None, "调度员"])

    def test_method_versions_preserve_components(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "patch.txt"
            p.write_text("a new dataset-only prompt")
            methods = Registry(Path(folder) / "registered", False)
            methods.fork("gpt_baseline_v1", "demo_fork", prompt=p)
            p.write_text("another revision")
            self.assertEqual(methods.component(methods.get("demo_fork"), "prompt.txt").read_text(),
                             "a new dataset-only prompt")

    def test_value_fork_requires_weights_and_records_their_version(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            methods = Registry(root, True)
            methods.fork("original_b_rj_v1", "value_fork")
            self.assertFalse(methods.get("value_fork")["ready"])
            weights = root / "value_weights" / "b.npz"
            weights.parent.mkdir()
            weights.write_bytes(b"first-weight-file")
            row = methods.get("value_fork")
            self.assertTrue(row["ready"])
            weights.write_bytes(b"second-weight-file")
            self.assertNotEqual(methods.version(row), methods.version(methods.get("value_fork")))

    def test_resume_reuses_a_blocked_job_without_submitting_a_new_id(self):
        with tempfile.TemporaryDirectory() as folder:
            lab = Lab(DEFAULT_DATA, folder, live=False)
            registry = Registry(Path(folder) / "methods", True)
            lab.registry = lambda: registry
            dispatched = []
            lab.execute = lambda job_id: dispatched.append(job_id)
            request = {"target_id": self.target, "method_id": "gpt_baseline_v1",
                       "budget": 4, "idempotency_key": "same-offline-job"}
            with self.assertRaisesRegex(ValueError, "没有匹配"):
                lab.submit(request, resume=True)
            job = lab.submit(request)
            with closing(lab.connect()) as db, db:
                db.execute("UPDATE jobs SET status='blocked' WHERE id=?", (job["id"],))
            self.assertEqual(lab.submit(request)["status"], "blocked")
            self.assertEqual(lab.submit(request, resume=True)["id"], job["id"])
            self.assertEqual(lab.submit(request, resume=True)["status"], "queued")
            lab.pool.shutdown()
            self.assertEqual(dispatched, [job["id"], job["id"]])
            self.assertEqual(lab.get(job["id"])["method_version"],
                             registry.version(registry.get("gpt_baseline_v1")))

    def test_recovery_waits_until_the_preceding_worker_releases_its_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            lab = Lab(DEFAULT_DATA, folder, live=False)
            lock_dir = Path(folder) / "job_locks"
            lock_dir.mkdir()
            claim_reached = Event()
            waiting = Event()
            lab.execute_locked = lambda job_id: claim_reached.set()
            flock = fcntl.flock

            def observed_lock(file, flags):
                waiting.set()
                self.assertEqual(flags, fcntl.LOCK_EX)
                return flock(file, flags)

            with (lock_dir / "same-job").open("a") as lock:
                flock(lock, fcntl.LOCK_EX)
                with patch("profile_lab.app.server.fcntl.flock", side_effect=observed_lock):
                    future = lab.pool.submit(lab.execute, "same-job")
                    self.assertTrue(waiting.wait(2))
                    flock(lock, fcntl.LOCK_UN)
                    future.result(timeout=2)
            self.assertTrue(claim_reached.is_set())
            lab.pool.shutdown()

    def test_saved_job_keeps_configured_reader_across_server_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            lab = Lab(DEFAULT_DATA, folder, live=False, model="gpt-6.1-terra", effort="max")
            registry = Registry(Path(folder) / "methods", True)
            with patch.object(lab, "registry", return_value=registry), patch.object(lab.pool, "submit"):
                job = lab.submit({"target_id": self.target, "method_id": "gpt_baseline_v2",
                                  "budget": 4, "idempotency_key": "terra-restart-test"})
            lab.pool.shutdown()
            restarted = Lab(DEFAULT_DATA, folder, live=False)
            saved = restarted.get(job["id"])
            self.assertEqual((saved["reader_model"], saved["reader_effort"]), ("gpt-6.1-terra", "max"))
            restarted.pool.shutdown()

    def test_private_plugin_cannot_open_workspace_file(self):
        if not IsolatedSelector.available():
            self.skipTest("bwrap not installed")
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            marker = root / "reference.json"
            marker.write_text("outside")
            plugin = root / "sandbox_probe.py"
            plugin.write_text("from pathlib import Path\nfrom socket import if_nameindex\n"
                              "class Plugin:\n def initialize(self, target, config, baseline):\n"
                              "  return [Path(target).is_file(), [name for _, name in if_nameindex()]]\n")
            file_visible, interfaces = IsolatedSelector(plugin).call("initialize", str(marker), {}, None)
            self.assertFalse(file_visible)
            self.assertNotIn("eth0", interfaces)

    def test_pair_statistics(self):
        actual = group_bootstrap({"one": [0, 2], "two": [3]})
        self.assertEqual(actual["mean"], 2)
        self.assertEqual(actual["95_percent"], [1, 3])


if __name__ == "__main__":
    unittest.main()
