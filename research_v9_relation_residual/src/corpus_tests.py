"""Engineering fixtures only: no authored study language or reader predictions.

Run: python -m unittest discover -s src -p 'corpus_tests.py' -v
Fixture strings are intentionally artificial, never exported as study records.
"""
from __future__ import annotations
from copy import deepcopy
import tempfile
from pathlib import Path
import unittest
from corpus_author_packets import export_author_packets
from corpus_audit import prepare_audit_inputs, finalize_audit_receipt
from corpus_targets import register_target_protocol, select_targets
from corpus_common import digest, read_json
from corpus_materialize import PublicAcquisitionSession, make_language_seal, public_projection, validate_language, validate_public_archive
from corpus_validate import validate_world
from corpus_world import generate_world


class CorpusEngineeringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = generate_world("w97", "PUBLIC_ENGINEERING_FIXTURE_NOT_A_STUDY_SEED", {"posts_per_world": 70, "comments_per_world": 110})
        cls.fixture_rows = [{"record_id": r["record_id"], "text": "ENGINEERING_FIXTURE_ONLY:" + r["record_id"]} for r in cls.world["posts"] + cls.world["comments"]]
        cls.archive, _ = public_projection(cls.world, cls.fixture_rows)

    def test_structural_determinism_and_receipt_temporality(self):
        again = generate_world("w97", "PUBLIC_ENGINEERING_FIXTURE_NOT_A_STUDY_SEED", {"posts_per_world": 70, "comments_per_world": 110})
        self.assertEqual(self.world["structure_sha256"], again["structure_sha256"])
        self.assertEqual(validate_world(self.world)["status"], "passed")
        self.assertEqual(validate_world(self.world)["counts"]["completed_natural_language_records"], 0)

    def test_mutation_comment_without_exposure_fails(self):
        changed = deepcopy(self.world)
        changed["comments"][0]["exposure_id"] = "not-a-view"
        changed["publication_schedule_sha256"] = digest(changed["posts"] + changed["comments"])
        changed["structure_sha256"] = digest({k: v for k, v in changed.items() if k != "structure_sha256"})
        report = validate_world(changed)
        self.assertEqual(report["status"], "failed")
        self.assertIn("comment lacks prior exposure", report["errors"])

    def test_empty_missing_duplicate_and_extra_language_fail(self):
        for rows in (self.fixture_rows[:-1], self.fixture_rows + self.fixture_rows[:1],
                     [{"record_id": r["record_id"], "text": ""} for r in self.fixture_rows],
                     [{**self.fixture_rows[0], "gold": True}] + self.fixture_rows[1:]):
            with self.subTest(records=len(rows)):
                self.assertEqual(validate_language(self.world, rows)["status"], "failed")
                with self.assertRaises(ValueError):
                    public_projection(self.world, rows)

    def test_public_projection_forbids_latent_fields(self):
        validate_public_archive(self.archive)
        for record in self.archive["records"]:
            self.assertNotIn("allowed_fact_ids", record)
            self.assertNotIn("discourse_focus", record)
            self.assertNotIn("exposure_id", record)
        corrupted = deepcopy(self.archive)
        corrupted["relations"] = []
        with self.assertRaises(ValueError):
            validate_public_archive(corrupted)
        with self.assertRaises(ValueError):
            PublicAcquisitionSession(self.world)

    def test_acquisition_full_accounts_without_unvisited_text(self):
        session = PublicAcquisitionSession(self.archive)
        target = self.world["actors"][0]["actor_id"]
        packet = session.acquire_account(target)
        expected = [r for r in self.archive["records"] if r["host_actor_id"] == target]
        self.assertEqual({r["record_id"] for r in packet["records"]}, {r["record_id"] for r in expected})
        self.assertFalse(packet["coverage"]["truncation"])
        self.assertTrue(all(r["host_actor_id"] == target for r in session.acquired_packet()["records"]))
        for actor in self.world["actors"]:
            session.acquire_account(actor["actor_id"])
        self.assertEqual({r["record_id"] for r in session.acquired_packet()["records"]}, {r["record_id"] for r in self.archive["records"]})
        self.assertEqual(len(session.acquired_packet()["records"]), 180)

    def test_compact_packet_exactly_matches_per_slot_allowed_knowledge(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = export_author_packets(self.world, Path(tmp), 20)
            compact = read_json(Path(tmp) / manifest["compact_whole_world_packet"]["file"])
            scheduled = {r["record_id"]: r for r in self.world["posts"] + self.world["comments"]}
            for row in compact["slots"]:
                slot = dict(zip(compact["slot_columns"], row))
                permitted = {fid for at, fids in compact["knowledge_by_actor"][slot["author_id"]].items() if at <= slot["at"] for fid in fids}
                self.assertEqual(permitted, set(scheduled[slot["record_id"]]["allowed_fact_ids"]))
            self.assertEqual(len(compact["slots"]), 180)
            withheld = {f["fact_id"] for f in self.world["facts"] if f["disclosure_policy"] == "withheld"}
            self.assertFalse(withheld & {row[0] for row in compact["facts"]})

    def test_audit_inputs_separate_public_evidence_from_latent_truth(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            prepare_audit_inputs(self.world, self.archive, folder)
            public = read_json(folder / "public_only_support.input.json")
            latent = read_json(folder / "latent_consistency.input.json")
            self.assertNotIn("latent", public)
            self.assertIn("latent", latent)
            output = {"audit_kind": "public_only_support", "archive_sha256": self.archive["archive_sha256"], "status": "passed", "reviewed_record_ids": [r["record_id"] for r in self.archive["records"]], "issues": [], "annotations": []}
            execution = {"model": "gpt-6.1-sol", "reasoning_effort": "high", "execution_id": "ENGINEERING_FIXTURE_ONLY", "input_sha256": digest(public), "output_sha256": digest(output)}
            receipt = finalize_audit_receipt(public, output, execution)
            self.assertFalse(receipt["human_approval_required"])
            with self.assertRaises(ValueError):
                finalize_audit_receipt(public, output, {**execution, "output_sha256": "wrong"})

    def test_target_selection_requires_seal_and_fixed_private_commitment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            protocol = register_target_protocol(root, 5)
            private = read_json(root / "private/corpus_v9/target_randomization.json")
            self.assertNotIn("target_seed", protocol)
            with self.assertRaises(ValueError):
                select_targets(self.archive, {}, private)
            seal = {"status": "authored_language_and_full_coverage_audits_sealed", "archive_sha256": self.archive["archive_sha256"], "targets_selected": False,
                    "author_execution_receipt_sha256": "engineering-fixture-author", "consistency_audit_receipt_sha256": "engineering-fixture-latent", "public_support_audit_receipt_sha256": "engineering-fixture-public"}
            selected = select_targets(self.archive, seal, private)
            self.assertEqual(selected["target_count"], 5)
            self.assertEqual(selected["target_actor_ids"], select_targets(self.archive, seal, private)["target_actor_ids"])
            with self.assertRaises(ValueError):
                register_target_protocol(root, 6)
            with self.assertRaises(ValueError):
                select_targets(self.archive, seal, {**private, "target_seed": "changed"})

    def test_seal_requires_full_independent_audits(self):
        common = {"archive_sha256": self.archive["archive_sha256"], "model": "gpt-6.1-sol", "reasoning_effort": "high", "input_sha256": "fixture-input-hash", "output_sha256": "fixture-output-hash"}
        author = {**common, "execution_id": "fixture-author"}
        reviewed = [r["record_id"] for r in self.archive["records"]]
        consistency = {**common, "execution_id": "fixture-latent-audit", "audit_kind": "latent_consistency", "status": "passed", "reviewed_record_ids": reviewed}
        support = {**common, "execution_id": "fixture-public-audit", "audit_kind": "public_only_support", "status": "passed", "reviewed_record_ids": reviewed}
        seal = make_language_seal(self.archive, author, consistency, support)
        self.assertEqual(seal["counts"]["posts"], 70)
        self.assertFalse(seal["targets_selected"])
        with self.assertRaises(ValueError):
            make_language_seal(self.archive, author, consistency, {**support, "reviewed_record_ids": reviewed[:-1]})
        with self.assertRaises(ValueError):
            make_language_seal(self.archive, author, consistency, {**support, "execution_id": author["execution_id"]})


if __name__ == "__main__":
    unittest.main()
