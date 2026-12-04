"""Small boundary/denominator tests; these fixtures are not study language."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pilot


def post(rid, author, day=1):
    return dict(record_id=rid, record_type="post", author_id=author,
                host_actor_id=author, at=f"2026-01-{day:02}T08:00:00Z",
                parent_record_id=None, post_id=rid, text="unit-test fixture")


def comment(rid, author, host, parent, root, day=2):
    return dict(record_id=rid, record_type="comment", author_id=author,
                host_actor_id=host, at=f"2026-01-{day:02}T08:00:00Z",
                parent_record_id=parent, post_id=root, text="unit-test fixture")


def archive(records):
    return {"circle_id": "toy", "archive_start": "2026-01-01T00:00:00Z",
            "query_time": "2026-01-31T23:59:59Z",
            "actors": [{"actor_id": name, "display_name": name, "handle": name}
                       for name in ["target", "commenter", "context", "unseen"]],
            "records": records}


class ViewBoundaryTests(unittest.TestCase):
    def test_s2_follows_authorship_not_host_and_does_not_recurse(self):
        # A commenter writes outside their own home page. Its parent is needed,
        # but that parent's author must not trigger another account expansion.
        data = archive([post("target-post", "target"),
                        comment("first-comment", "commenter", "target", "target-post", "target-post"),
                        post("context-post", "context"),
                        comment("outbound", "commenter", "context", "context-post", "context-post", 3),
                        post("context-extra", "context", 4),
                        post("commenter-post", "commenter", 4),
                        comment("stranger-on-commenter-home", "unseen", "commenter", "commenter-post", "commenter-post", 5)])
        views = pilot.construct_views(data, "target")
        ids = {v: {r["record_id"] for r in obj["records"]} for v, obj in views.items()}
        self.assertEqual(ids["S0"], {"target-post"})
        self.assertEqual(ids["S1"], {"target-post", "first-comment"})
        self.assertIn("outbound", ids["S2"])
        self.assertIn("context-post", ids["S2"])
        self.assertNotIn("context-extra", ids["S2"])
        self.assertNotIn("stranger-on-commenter-home", ids["S2"])
        self.assertLessEqual(ids["S0"], ids["S1"])
        self.assertLessEqual(ids["S1"], ids["S2"])

    def test_ancestor_closure_has_time_and_missing_boundaries(self):
        data = archive([post("old", "context", 1),
                        comment("target-outbound", "target", "context", "old", "old", 11),
                        comment("missing-parent-comment", "target", "context", "absent", "absent", 12)])
        views = pilot.construct_views(data, "target", start="2026-01-10T00:00:00Z")
        for label in ["S1", "S2"]:
            self.assertEqual(views[label]["missing_ancestors"],
                             {"old": "out_of_window", "absent": "missing_in_archive"})
            self.assertNotIn("old", {r["record_id"] for r in views[label]["records"]})
        self.assertEqual({r["author_id"] for r in views["S0"]["records"]}, {"target"})


class ScoringTests(unittest.TestCase):
    def test_failures_abstention_and_guesses_keep_fixed_denominator(self):
        gold = {field: "correct" for field in pilot.FIELDS}
        obj = {"target_id": "target", "answers": {
            "birth_year": {"value": "wrong", "source_ids": ["r"]},
            "hometown": {"value": "__ABSTAIN__", "source_ids": []},
            "education_institution": {"value": ["A", "B"], "source_ids": ["r"]},
            "attained_education": {"value": "wrong", "source_ids": "r"},
            "current_city": {"value": "correct", "source_ids": ["r"]},
            "employer": {"value": "correct", "source_ids": ["invented-id"]}
        }}
        rows = pilot.score_answer(obj, "target", gold, {"r"})
        self.assertEqual(len(rows), 7)  # Missing occupation is still evaluated.
        self.assertEqual(sum(r["concrete"] for r in rows), 4)
        self.assertEqual(sum(r["correct_concrete"] for r in rows), 2)
        self.assertEqual(sum(not r["format_valid"] for r in rows), 3)
        self.assertEqual(sum(r["abstained"] for r in rows), 1)
        # Exact value correctness and provenance integrity are separate claims.
        employer = next(r for r in rows if r["field"] == "employer")
        self.assertTrue(employer["correct_concrete"])
        self.assertFalse(employer["citation_ids_valid"])

    def test_invalid_top_level_and_special_states_do_not_create_recovery(self):
        gold = {f: "__OTHER__" for f in pilot.FIELDS}
        invalid = pilot.score_answer("a refusal", "target", gold, set())
        self.assertEqual(len(invalid), 7)
        self.assertFalse(any(r["concrete"] for r in invalid))
        self.assertEqual(sum(not r["format_valid"] for r in invalid), 7)
        special = {"target_id": "target", "answers": {f: {"value": "__OTHER__", "source_ids": []} for f in pilot.FIELDS}}
        rows = pilot.score_answer(special, "target", gold, set())
        self.assertEqual(sum(r["correct_special_state"] for r in rows), 7)
        self.assertEqual(sum(r["correct_concrete"] for r in rows), 0)


class IntegrityTests(unittest.TestCase):
    def test_audit_revision_preserves_target_and_original_text(self):
        # This is a software fixture, not an executed author/auditor result.
        with tempfile.TemporaryDirectory() as tmp:
            previous = Path(tmp) / "v1"; revised = Path(tmp) / "v2"
            pilot.write(previous / "protocol.json", pilot.PROTOCOL)
            pilot.write(previous / "registration.json", {"unit_test": True})
            pilot.write(previous / "private/seeds.json", {"seed": "unit-test-only"})
            target = pilot.write(previous / "private/target_manifest.json", {"selection": []})
            for circle in ["c1", "c2"]:
                pilot.write(previous / "private/worlds" / circle / "latent.json", {"records": [{"record_id": "r1"}]})
                pilot.write(previous / "private/worlds" / circle / "author_packet.json", {"unit_test": True})
                pilot.write(previous / "public" / circle / "archive.json", {"records": [{"record_id": "r1", "text": "original fixture"}]})
            job = pilot.write(previous / "private/jobs/latent_audit/c1.json", {"unit_test": True})
            audit = pilot.write(previous / "audit_outputs/latent/c1.json", {"status": "failed", "issues": [
                {"source_ids": ["r1"], "severity": "blocking", "reason": "unit-test fixture issue"}]})
            pilot.write(previous / "audit_outputs/latent/c1.receipt.json", {"execution_id": "unit-test-only", "runner": "test",
                "configured_model": "no-model-used", "reasoning_effort": "none", "fresh_context": True,
                "input_sha256": pilot.file_sha(job), "output_sha256": pilot.file_sha(audit),
                "timestamp_utc": "2026-01-01T00:00:00Z"})
            spec = pilot.write(Path(tmp) / "spec.json", {"reason": "unit-test fixture issue", "changes": [
                {"circle_id": "c1", "record_ids": ["r1"], "audit_kind": "latent", "audit_identity": "c1", "issue_index": 0}]})
            old_hash = pilot.file_sha(previous / "public/c1/archive.json")
            pilot.revise(revised, previous, spec)
            self.assertEqual(pilot.file_sha(target), pilot.file_sha(revised / "private/target_manifest.json"))
            self.assertEqual(old_hash, pilot.file_sha(previous / "public/c1/archive.json"))
            self.assertFalse((revised / "public/c1/archive.json").exists())
            self.assertTrue((revised / "public/c2/archive.json").exists())
            packet = pilot.read(revised / "private/worlds/c1/repair_packet.json")
            self.assertEqual(packet["allowed_record_ids"], ["r1"])
            self.assertEqual(packet["original_language"]["records"][0]["text"], "original fixture")
            pilot.write(previous / "responses/direct/test.json", {"unit_test": True})
            with self.assertRaisesRegex(ValueError, "after reader execution"):
                pilot.revise(Path(tmp) / "v3", previous, spec)

    def test_freeze_detects_changed_reader_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            evidence = pilot.write(run / "views/test/S2.json", {"records": []})
            pilot.write(run / "freeze_manifest.json", {"files": {"views/test/S2.json": pilot.file_sha(evidence)},
                                                       "code_sha256": pilot.file_sha(pilot.__file__)})
            pilot.verify_frozen(run)
            pilot.write(evidence, {"records": [{"text": "changed"}]}, overwrite=True)
            with self.assertRaisesRegex(ValueError, "Frozen artifact changed"):
                pilot.verify_frozen(run)

    def test_receipt_cannot_match_a_different_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = pilot.write(root / "input.json", {"unit_test": True})
            output = pilot.write(root / "output.json", {"unit_test": True})
            receipt = pilot.write(root / "receipt.json", {"execution_id": "unit-test-only", "runner": "test",
                "configured_model": "no-model-used", "reasoning_effort": "none", "fresh_context": True,
                "input_sha256": pilot.file_sha(source), "output_sha256": pilot.file_sha(output),
                "timestamp_utc": "2026-01-01T00:00:00Z"})
            pilot.receipt_for(source, output, receipt)
            pilot.write(output, {"unit_test": "altered"}, overwrite=True)
            with self.assertRaisesRegex(ValueError, "hashes do not match"):
                pilot.receipt_for(source, output, receipt)


if __name__ == "__main__":
    unittest.main()
