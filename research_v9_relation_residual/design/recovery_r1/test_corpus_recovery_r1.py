"""Isolated infrastructure checks. No actual study seeds/worlds/model executions.

Every apparent review/execution below is a disposable test double in a temporary
directory. The production generator is mocked whenever an r1_w allocation is
used. Deterministic fixture tokens are not private study seed material.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import corpus_recovery_r1 as r
from corpus_common import digest
from corpus_materialize import make_language_seal, validate_public_archive
from corpus_targets import PROTOCOL_VERSION, select_targets
from recovery_r1_public_audit import public_audit_contract, validate_public_audit_cells


class RecoveryBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="fixture_r1_boundary_")
        self.root = Path(self.temp.name)
        names = set(r.source_hashes(ROOT))
        names.update(json.loads((ROOT / r.REGISTRATION).read_text())["preserved_original_files_raw_sha256"])
        names.add(r.REGISTRATION)
        for name in names:
            destination = self.root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, destination)
        self.write(self.root / r.CLOSURE_MANIFEST, r.source_closure_manifest(self.root))
        # Public, deterministic engineering tokens; no secrets or actual study seeds.
        self.bundle = {"study_id": r.STUDY_ID, "world_seeds": {}, "target_seeds": {}}
        for kind in ("world_seeds", "target_seeds"):
            for allocation in r.ALLOCATIONS:
                self.bundle[kind][allocation] = hashlib.sha256(("DISPOSABLE_FIXTURE_ONLY|" + kind + "|" + allocation).encode()).hexdigest()
        commitments = {"study_id": r.STUDY_ID}
        for kind, name in (("world_seeds", "world_seed_commitments"), ("target_seeds", "target_seed_commitments")):
            commitments[name] = {a: hashlib.sha256(s.encode()).hexdigest() for a, s in self.bundle[kind].items()}
        self.draft = r.freeze_draft(self.root, commitments)
        self.freeze = deepcopy(self.draft)
        self.freeze["status"] = r.FREEZE_STATUS
        self.freeze["root_review"] = {"reviewer": "/root", "reviewed_at": "UNIT_TEST_ONLY",
                                      "scope": "FAKE_REVIEW_FOR_ISOLATED_UNIT_TEST_ONLY_NEVER_PRODUCTION"}
        self.rehash(self.freeze)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def write(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")

    @staticmethod
    def rehash(freeze):
        freeze["freeze_sha256"] = digest({k: v for k, v in freeze.items() if k != "freeze_sha256"})

    def test_original_closure_and_independent_namespace(self):
        manifest = r.source_closure_manifest(self.root)
        self.assertEqual(len(manifest["original_eleven_raw_sha256"]), 11)
        self.assertEqual(len(manifest["complete_source_raw_sha256"]), 14)
        self.assertEqual(set(r.ALLOCATIONS), set(sum(r.SPLITS.values(), [])))
        self.assertEqual(list(map(len, r.SPLITS.values())), [5, 3, 22])
        for invalid in ("w12", "r1_w00", "r1_w31", "fixture_r1_check"):
            with self.assertRaises(ValueError):
                r._allocation(invalid)

    def test_pending_review_blocks_before_draw_reservation(self):
        with patch.object(r, "generate_world") as generator:
            with self.assertRaises(ValueError):
                r.build_registered_world(self.root, "r1_w01", self.bundle, self.draft)
            generator.assert_not_called()
        self.assertFalse((self.root / r.PRIVATE / "draw_reservations").exists())

    def test_all_sixty_commitments_and_distinctness(self):
        r.validate_freeze(self.root, self.freeze)
        missing = deepcopy(self.freeze)
        missing["target_seed_commitments"].pop("r1_w30")
        self.rehash(missing)
        with self.assertRaises(ValueError):
            r.validate_freeze(self.root, missing)
        duplicate = deepcopy(self.freeze)
        duplicate["target_seed_commitments"]["r1_w30"] = duplicate["world_seed_commitments"]["r1_w01"]
        self.rehash(duplicate)
        with self.assertRaises(ValueError):
            r.validate_freeze(self.root, duplicate)

    def test_wrong_seed_and_changed_registration_fail_closed(self):
        bundle = deepcopy(self.bundle)
        bundle["world_seeds"]["r1_w01"] = "0" * 64
        with self.assertRaises(ValueError):
            r.validate_seed_bundle(self.freeze, bundle)
        path = self.root / r.REGISTRATION
        path.write_text(path.read_text() + "\n")
        with self.assertRaises(ValueError):
            r.validate_freeze(self.root, self.freeze)

    def test_changed_original_or_new_source_invalidates_freeze(self):
        for name in ("src/corpus_v92_world.py", "src/corpus_recovery_r1.py"):
            path = self.root / name
            original = path.read_bytes()
            path.write_bytes(original + b"\n# engineering mutation\n")
            with self.assertRaises(ValueError):
                r.validate_freeze(self.root, self.freeze)
            path.write_bytes(original)
        r.validate_freeze(self.root, self.freeze)

    def test_failed_generator_is_reserved_before_call_and_never_redrawn(self):
        reservation = self.root / r.PRIVATE / "draw_reservations/r1_w01.json"
        def failed_draw(*_args, **_kwargs):
            self.assertTrue(reservation.exists())
            raise RuntimeError("A fixture-only exception text that must not enter retained failure metadata")
        with patch.object(r, "generate_world", side_effect=failed_draw) as generator:
            with self.assertRaises(RuntimeError):
                r.build_registered_world(self.root, "r1_w01", self.bundle, self.freeze)
            with self.assertRaises(FileExistsError):
                r.build_registered_world(self.root, "r1_w01", self.bundle, self.freeze)
            self.assertEqual(generator.call_count, 1)
        self.assertEqual(reservation.stat().st_mode & 0o777, 0o600)
        failure = json.loads((self.root / r.PRIVATE / "failed_builds/r1_w01.json").read_text())
        self.assertTrue(failure["reservation_retained"])
        self.assertFalse(failure["structure_retained"])
        self.assertNotIn("exception_text", failure)

    def test_existing_reservation_alone_blocks_generator(self):
        reservation = self.root / r.PRIVATE / "draw_reservations/r1_w02.json"
        r._exclusive_json(reservation, {"engineering_fixture_interrupted_after_reservation": True})
        with patch.object(r, "generate_world") as generator:
            with self.assertRaises(FileExistsError):
                r.build_registered_world(self.root, "r1_w02", self.bundle, self.freeze)
            generator.assert_not_called()

    def test_returned_draw_is_saved_even_if_validator_raises(self):
        returned_fixture = {"fixture_only": True, "not_a_study_world": True}
        with patch.object(r, "generate_world", return_value=returned_fixture), patch.object(r, "validate_world", side_effect=RuntimeError("fixture validator exception")):
            with self.assertRaises(RuntimeError):
                r.build_registered_world(self.root, "r1_w03", self.bundle, self.freeze)
        saved = self.root / r.PRIVATE / "worlds/r1_w03.json"
        self.assertEqual(json.loads(saved.read_text()), returned_fixture)
        failure = json.loads((self.root / r.PRIVATE / "failed_builds/r1_w03.json").read_text())
        self.assertTrue(failure["structure_retained"])

    def test_fixture_cannot_write_actual_corpus_namespace(self):
        with patch.object(r, "original_fixture") as generator:
            with self.assertRaises(ValueError):
                r.fixture(self.root, self.root / r.PRIVATE / "fake", "fixture_r1_check", "public-fixture-token")
            with self.assertRaises(ValueError):
                r.fixture(self.root, self.root / "checks", "r1_w01", "public-fixture-token")
            generator.assert_not_called()

    def test_actual_execution_receipts_do_not_accept_missing_freshness(self):
        receipt = {"model": "gpt-6.1-sol", "reasoning_effort": "high", "execution_id": "FIXTURE_ONLY"}
        with self.assertRaises(ValueError):
            r._configured_execution(receipt)


def fixture_archive():
    actors = [{"actor_id": f"fixture_actor_{i:02d}", "display_name": f"Fixture {i}", "handle": f"fixture_{i}"} for i in range(50)]
    records = [{"record_id": f"fixture_record_{i:04d}", "record_type": "post", "author_id": actors[i % 50]["actor_id"],
                "host_actor_id": actors[i % 50]["actor_id"], "at": "2000-01-01T00:00:00Z", "parent_record_id": None,
                "post_id": f"fixture_record_{i:04d}", "text": "EXPLICIT MECHANICAL TEST FIXTURE; NOT AUTHORED CORPUS LANGUAGE"} for i in range(1050)]
    archive = {"schema_version": r.SCHEMA, "world_id": "fixture_r1_mechanical_public_projection",
               "classification": "PUBLIC_FICTIONAL_AUTHORED_RECORDS", "language_status": "ENGINEERING_FIXTURE_NOT_CORPUS",
               "actors": actors, "records": records}
    archive["archive_sha256"] = digest(archive)
    validate_public_archive(archive)
    return archive


class TargetAndAuditBoundaryTests(unittest.TestCase):
    def test_core_ranking_is_original_and_requires_exact_postseal_binding(self):
        archive = fixture_archive()
        commitment = hashlib.sha256(b"PUBLIC_FIXTURE_TOKEN_NOT_STUDY_SEED").hexdigest()
        protocol = r.target_protocol({"target_seed_commitments": {"r1_w01": commitment}, "registration_raw_sha256": "fixture-only"}, "r1_w01")
        seal = {"status": "authored_language_and_full_coverage_audits_sealed", "archive_sha256": archive["archive_sha256"],
                "targets_selected": False, "author_execution_receipt_sha256": "FIXTURE_ONLY",
                "consistency_audit_receipt_sha256": "FIXTURE_ONLY", "public_support_audit_receipt_sha256": "FIXTURE_ONLY"}
        randomization = {"target_seed": "PUBLIC_FIXTURE_TOKEN_NOT_STUDY_SEED", "public_protocol": protocol}
        result = select_targets(archive, seal, randomization)
        expected = sorted((a["actor_id"] for a in archive["actors"]), key=lambda actor: (digest([PROTOCOL_VERSION, randomization["target_seed"], archive["world_id"], archive["archive_sha256"], actor]), actor))[:5]
        self.assertEqual(result["target_actor_ids"], expected)
        with self.assertRaises(ValueError):
            select_targets(archive, {**seal, "status": "pending"}, randomization)
        with self.assertRaises(ValueError):
            select_targets(archive, seal, {**randomization, "target_seed": "WRONG_PUBLIC_FIXTURE_TOKEN"})

    def test_full_cell_checker_rejects_partial_annotations(self):
        archive = fixture_archive()
        audit_input = {"archive": archive, "world_id": archive["world_id"], "archive_sha256": archive["archive_sha256"],
                       "audit_kind": "public_only_support", "targets": None, "profile_fields": list(r.FIELDS),
                       "annotation_contract": public_audit_contract()}
        audit_input["audit_input_sha256"] = digest(audit_input)
        output = {"audit_kind": "public_only_support", "archive_sha256": archive["archive_sha256"], "status": "failed",
                  "reviewed_record_ids": [x["record_id"] for x in archive["records"]], "issues": [],
                  "annotations": {"attribute_cells": []}}
        with self.assertRaises(ValueError):
            validate_public_audit_cells(audit_input, output)

    def test_same_context_cannot_author_and_audit(self):
        archive = fixture_archive()
        base = {"model": "gpt-6.1-sol", "reasoning_effort": "high", "execution_id": "SAME_FIXTURE_CONTEXT",
                "archive_sha256": archive["archive_sha256"], "input_sha256": "FIXTURE_ONLY", "output_sha256": "FIXTURE_ONLY"}
        with self.assertRaises(ValueError):
            make_language_seal(archive, base, {**base, "audit_kind": "latent_consistency"}, {**base, "audit_kind": "public_only_support"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
