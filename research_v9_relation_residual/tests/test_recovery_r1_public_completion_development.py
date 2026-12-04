"""Ingestion regressions on disposable fixtures; no actual model outputs.

Fixture revalidation tests deliberately reach an unchanged actual-origin guard
and fail before assembly or fitting. A narrowly scoped test double bypasses only
the first two job reads to inspect the added finalizer call; its own actual guard
is then invoked unmodified. No actual-classified packet is manufactured.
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
import prepare_v92_reader_sequence as seq
import run_recovery_r1_public_completion_development as run
from test_public_pair_completion_r1 import prior_fixture, literal_ledger, literal_completion, added_receipt, save
from test_recovery_r1_evaluation import audit_fixture
from test_run_recovery_r1_development import fixture_manifest_entry


def added_fixture(root):
    old_job, old_output, old_receipt = prior_fixture(root)
    ledger_job = root / "ledger_input"
    completion.prepare_ledger(old_job, old_output, old_receipt, ledger_job, root / "ledger.prep.json",
                              purpose="engineering_fixture")
    ledger_parsed = completion._read_job(ledger_job, purpose="engineering_fixture")
    ledger_output = save(root / "ledger.output.json", literal_ledger(ledger_parsed))
    ledger_receipt = added_receipt(ledger_job, ledger_output, root / "ledger.receipt.json", "fixture_added_ledger")
    pair_job = root / "pair_input"
    completion.prepare_next(ledger_job, ledger_output, ledger_receipt, pair_job, root / "pair.prep.json",
                            purpose="engineering_fixture")
    pair_output = save(root / "pair.output.json", literal_completion(completion._read_job(pair_job, purpose="engineering_fixture")))
    pair_receipt = added_receipt(pair_job, pair_output, root / "pair.receipt.json", "fixture_added_pairs")
    strong_job = root / "new_strong_input"
    completion.prepare_next(pair_job, pair_output, pair_receipt, strong_job, root / "strong.prep.json",
                            purpose="engineering_fixture")
    strong_parsed = completion._read_job(strong_job, purpose="engineering_fixture")
    new_prediction = copy.deepcopy(completion.read(old_output))
    values = strong_parsed["queries"]["queries"][0]["values"]
    new_prediction["probabilities"][0].update(p={values[0]: .75}, default_probability=.25 / (len(values) - 1),
        reason="Literal nonuniform engineering fixture; no reader made this judgment.")
    strong_output = save(root / "new_strong.output.json", new_prediction)
    strong_receipt = added_receipt(strong_job, strong_output, root / "new_strong.receipt.json", "fixture_added_strong")
    packet = completion._packet(strong_parsed, new_prediction, completion.read(pair_output)["evidence"],
        classification="engineering_fixture", baseline_receipt=completion.raw_hash(strong_receipt),
        observation_receipt=completion.raw_hash(ledger_receipt), scenario_receipt=completion.raw_hash(pair_receipt))
    paths = {"ledger_output": ledger_output, "ledger_receipt": ledger_receipt,
             "completion_output": pair_output, "completion_receipt": pair_receipt,
             "strong_output": strong_output, "strong_receipt": strong_receipt,
             "packet": save(root / "packet.fixture.json", packet),
             "assembly_receipt": save(root / "assembly.fixture.json", {"classification": "engineering_fixture",
                 "meaning": "Not an actual-finalizer output; cannot pass actual ingestion."})}
    jobs = {"ledger": ledger_job, "completion": pair_job, "strong": strong_job}
    entry = {"allocation": "r1_w01", "world_id": strong_parsed["archive"]["world_id"],
             "reader_jobs": {name: str(path) for name, path in jobs.items()},
             "reader_job_raw_sha256": {name: run._inventory(path) for name, path in jobs.items()},
             "artifacts": {name: {"path": str(path), "raw_sha256": completion.raw_hash(path)} for name, path in paths.items()}}
    return {"entry": entry, "paths": paths, "jobs": jobs, "ledger_job": ledger_parsed,
            "old_job": seq._read_public_job(old_job, purpose="engineering_fixture", expected_stage=seq.STRONG),
            "old_output": old_output, "old_receipt": old_receipt, "packet": packet}


def shape_manifest():
    worlds = []
    for i, allocation in enumerate(run.original.DEVELOPMENT):
        worlds.append({"allocation": allocation, "world_id": f"shape_fixture_{i}",
            "reader_jobs": {key: f"fixture_{key}" for key in run.JOB_KEYS},
            "reader_job_raw_sha256": {key: {} for key in run.JOB_KEYS},
            "artifacts": {key: {"path": "fixture", "raw_sha256": "a" * 64} for key in run.ARTIFACT_KEYS}})
    return {"schema_version": run.MANIFEST_SCHEMA, "study_id": run.original.STUDY_ID,
            "purpose": "development", "original_manifest": {"path": "fixture", "raw_sha256": "a" * 64},
            "source_raw_sha256": {}, "worlds": worlds}


class PublicCompletionRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_development_scope_and_pinned_sources(self):
        manifest = shape_manifest()
        self.assertEqual(len(run.validate_manifest_shape(manifest)), 5)
        self.assertEqual(run.source_bindings()[run.PLAN], run.PLAN_RAW_SHA256)
        bad = copy.deepcopy(manifest); bad["worlds"].pop()
        with self.assertRaisesRegex(ValueError, "all five"):
            run.validate_manifest_shape(bad)
        for allocation in ("r1_w06", "r1_w09"):
            bad = copy.deepcopy(manifest); bad["worlds"][0]["allocation"] = allocation
            with self.subTest(allocation=allocation), self.assertRaisesRegex(ValueError, "Only r1_w01"):
                run.validate_manifest_shape(bad)
        bad = copy.deepcopy(manifest); bad["worlds"][1]["world_id"] = bad["worlds"][0]["world_id"]
        with self.assertRaisesRegex(ValueError, "distinct"):
            run.validate_manifest_shape(bad)

    def test_exact_upstream_bytes_identity_receipt_and_common_inputs(self):
        bundle = added_fixture(self.root)
        args = (bundle["old_job"], bundle["old_output"], bundle["old_receipt"])
        run._verify_parent_binding(*args, bundle["ledger_job"])
        different_output = self.root / "whitespace_output.json"
        different_output.write_bytes(bundle["old_output"].read_bytes() + b"\n")
        self.assertEqual(completion.read(different_output), completion.read(bundle["old_output"]))
        with self.assertRaisesRegex(ValueError, "exact original strong output bytes"):
            run._verify_parent_binding(args[0], different_output, args[2], bundle["ledger_job"])
        different_receipt = self.root / "whitespace_receipt.json"
        different_receipt.write_bytes(bundle["old_receipt"].read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "exact original strong receipt bytes"):
            run._verify_parent_binding(args[0], args[1], different_receipt, bundle["ledger_job"])
        bad = copy.deepcopy(bundle["ledger_job"]); bad["manifest"]["upstream_execution_ids"] = ["fixture_substituted_parent"]
        with self.assertRaisesRegex(ValueError, "upstream identity"):
            run._verify_parent_binding(*args, bad)
        changed_query = self.root / "whitespace_query.json"
        changed_query.write_bytes((bundle["ledger_job"]["directory"] / "queries.json").read_bytes() + b"\n")
        bad = copy.deepcopy(bundle["ledger_job"]); bad["common_files"]["queries.json"] = changed_query
        with self.assertRaisesRegex(ValueError, "same complete public input bytes"):
            run._verify_parent_binding(*args, bad)

    def test_baseline_is_new_strong_not_old_or_wrong_receipt(self):
        bundle = added_fixture(self.root)
        paths, packet = bundle["paths"], bundle["packet"]
        self.assertEqual(packet["lineage"]["classification"], "engineering_fixture")
        self.assertNotEqual(completion.read(bundle["old_output"]), completion.read(paths["strong_output"]))
        run._verify_new_baseline(packet, paths["strong_output"], paths["strong_receipt"])
        wrong = copy.deepcopy(packet); wrong["baseline_prediction"] = completion.read(bundle["old_output"])
        wrong["lineage"]["baseline_prediction_sha256"] = completion.canonical_hash(wrong["baseline_prediction"])
        with self.assertRaisesRegex(ValueError, "exact NEW matched strong"):
            run._verify_new_baseline(wrong, paths["strong_output"], paths["strong_receipt"])
        with self.assertRaisesRegex(ValueError, "NEW strong prediction and receipt"):
            run._verify_new_baseline(packet, paths["strong_output"], bundle["old_receipt"])

    def test_reader_context_reuse_across_worlds_and_authorities_rejected(self):
        worlds = [{"packet": {"evidence": {"public_actor_ids": [f"fixture_actor_{i}"],
                    "sources": [{"source_id": f"fixture_source_{i}"}]}},
                   "execution_contexts": {group: [f"fixture_{i}_{group}_{j}" for j in range(3)]
                       for group in ("original_readers", "added_readers", "authors_auditors")}} for i in range(2)]
        self.assertEqual(run._verify_world_isolation(worlds)["distinct_recorded_reader_execution_ids"], 12)
        bad = copy.deepcopy(worlds)
        bad[0]["execution_contexts"]["added_readers"][0] = bad[1]["execution_contexts"]["original_readers"][1]
        with self.assertRaisesRegex(ValueError, "across worlds"):
            run._verify_world_isolation(bad)
        bad = copy.deepcopy(worlds)
        bad[0]["execution_contexts"]["added_readers"][0] = bad[1]["execution_contexts"]["authors_auditors"][1]
        with self.assertRaisesRegex(ValueError, "author or auditor"):
            run._verify_world_isolation(bad)
        bad = copy.deepcopy(worlds); bad[1]["packet"]["evidence"]["sources"] = bad[0]["packet"]["evidence"]["sources"]
        with self.assertRaisesRegex(ValueError, "public identities or records"):
            run._verify_world_isolation(bad)

    def test_actual_runner_revalidates_original_chain_rejects_fixture_and_preserves_attempt(self):
        audit = audit_fixture(self.root / "audit", "fixture_original_chain", "r1_w01")
        entry, paths, jobs = fixture_manifest_entry(self.root / "original_sequence", audit, "r1_w01")
        # The four clones are deliberately metadata-only fixture entries. No
        # assertion is made that they are distinct data or actual executions.
        old_entries = []
        for i, allocation in enumerate(run.original.DEVELOPMENT):
            clone = copy.deepcopy(entry)
            clone.update(allocation=allocation, world_id="fixture_original_chain" if i == 0 else f"fixture_metadata_only_{i}")
            old_entries.append(clone)
        old_manifest = save(self.root / "old.fixture.manifest.json", {
            "schema_version": run.original.MANIFEST_SCHEMA, "study_id": run.original.STUDY_ID,
            "registration": {"path": str(paths["registration"]), "raw_sha256": completion.raw_hash(paths["registration"])},
            "worlds": old_entries})
        specs = [{"allocation": old["allocation"], "world_id": old["world_id"],
                  "reader_jobs": {key: jobs["strong"] for key in run.JOB_KEYS},
                  "artifacts": {key: paths["strong_receipt"] if "receipt" in key else paths["strong_output"]
                                for key in run.ARTIFACT_KEYS}} for old in old_entries]
        manifest_path = self.root / "new.fixture.manifest.json"
        with patch.object(run.compute.candidate, "fit") as fitter:
            run.prepare_manifest(old_manifest, specs, manifest_path)
            fitter.assert_not_called()
        original_bytes = manifest_path.read_bytes()
        out = self.root / "fixture_rejection"
        with patch.object(run.original, "revalidate_actual_world", wraps=run.original.revalidate_actual_world) as old_validator, \
             patch.object(completion, "finalize", wraps=completion.finalize) as new_finalizer, \
             patch.object(run.compute.candidate, "fit") as fitter, self.assertRaises(ValueError):
            run.run_manifest(manifest_path, out)
        old_validator.assert_called_once()
        new_finalizer.assert_not_called(); fitter.assert_not_called()
        self.assertEqual((out / "manifest.original.json").read_bytes(), original_bytes)
        self.assertEqual(completion.read(out / "FAILED.json")["stage"], "r1_w01:original_chain")
        self.assertFalse((out / "loo").exists())
        self.assertFalse((out / "summary.private.json").exists())
        with self.assertRaises(FileExistsError):
            run.run_manifest(manifest_path, out)

    def test_added_path_calls_unchanged_actual_finalizer_and_fixture_cannot_pass(self):
        bundle = added_fixture(self.root)
        paths = {"strong_output": bundle["old_output"], "strong_receipt": bundle["old_receipt"],
                 "initial_receipt": self.root / "initial.receipt.json",
                 "evidence_receipt": self.root / "old_evidence.receipt.json"}
        for role in run.AUTHORITY_RECEIPTS:
            paths[role] = save(self.root / (role + ".fixture.json"), {"classification": "engineering_fixture",
                              "execution_id": "fixture_" + role, "meaning": "No actual author or auditor."})
        old_item = {"allocation": "r1_w01", "world_id": bundle["entry"]["world_id"],
                    "reader_jobs": {"initial": str(self.root / "initial_inputs"),
                                    "evidence": str(self.root / "old_evidence_input"),
                                    "strong": str(bundle["old_job"]["directory"])},
                    "artifacts": {name: {"path": str(path), "raw_sha256": completion.raw_hash(path)} for name, path in paths.items()}}
        old_world = {"allocation": "r1_w01", "world_id": old_item["world_id"]}
        real_read_job = completion._read_job
        first = True

        def initial_fixture_job_then_actual(directory, *, purpose):
            nonlocal first
            if first:
                first = False
                self.assertEqual(purpose, "actual")
                return real_read_job(directory, purpose="engineering_fixture")
            return real_read_job(directory, purpose=purpose)

        # This isolates whether the added runner calls the *actual* finalizer.
        # The finalizer's subsequent job read remains unchanged and rejects the
        # engineering origin. No actual-classified packet can be written.
        with patch.object(seq, "_read_public_job", return_value=bundle["old_job"]), \
             patch.object(completion, "_read_job", side_effect=initial_fixture_job_then_actual), \
             patch.object(completion, "finalize", wraps=completion.finalize) as finalizer, \
             patch.object(run.compute.candidate, "fit") as fitter, self.assertRaisesRegex(ValueError, "Wrong completion stage or fixture origin"):
            run.revalidate_added_world(bundle["entry"], self.root, old_item, self.root, old_world, self.root / "added_rejection")
        finalizer.assert_called_once()
        self.assertEqual(finalizer.call_args.kwargs["purpose"], "actual")
        self.assertEqual(finalizer.call_args.kwargs["strong_output"], bundle["paths"]["strong_output"])
        fitter.assert_not_called()
        self.assertFalse((self.root / "added_rejection/reassembled_packet.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
