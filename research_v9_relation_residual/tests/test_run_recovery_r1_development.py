"""New runner engineering tests; no actual measured reader or corpus results."""
import copy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import export_sources, raw_hash
import prepare_v92_reader_sequence as seq
import run_recovery_r1_development as run
import typed_temporal_residual_v92 as engine
from test_recovery_r1_evaluation import audit_fixture, prediction, save


def fixture_packet(bundle, primary=.8):
    a = bundle["artifacts"]
    archive, queries, ontology = a["archive"], a["queries"], a["ontology"]
    baseline = prediction(queries, primary)
    evidence = {"archive_sha256": archive["archive_sha256"], "observations": [],
                "target_hypotheses": [{"target_id": target, "hypotheses": [{"hypothesis_id": "fixture_unresolved", "kind": "unresolved_remainder",
                     "probability": 1.0, "bindings": {}, "relations": []}]} for target in dict.fromkeys(q["target_id"] for q in queries["queries"])],
                "scenario_prior_assumption": "engineering_fixture",
                "public_actor_ids": [actor["actor_id"] for actor in archive["actors"]],
                "sources": [{"source_id": r["record_id"], "author_id": r["author_id"], "host_actor_id": r["host_actor_id"],
                             "at": r["at"], "text": r["text"]} for r in archive["records"]]}
    prior = {row["field"]: {v: 1 / len(row["values"]) for v in row["values"]} for row in ontology["fields"]}
    return {"schema_version": engine.SCHEMA, "queries": queries, "public_ontology": ontology,
            "baseline_prediction": baseline, "evidence": evidence, "public_prior": prior,
            "lineage": {"classification": "engineering_fixture", "baseline_prediction_sha256": canonical_hash(baseline),
                        "evidence_sha256": canonical_hash(evidence), "public_prior_sha256": canonical_hash(prior),
                        "baseline_execution_receipt_sha256": None, "c1_execution_receipt_sha256": None,
                        "observation_execution_receipt_sha256": None, "c1_kind": "engineering_fixture",
                        "c1_training_world_ids": [], "c1_prediction_world_id": queries["world_id"]}}


def loaded_fixture(bundle, allocation):
    return {"allocation": allocation, "world_id": bundle["artifacts"]["queries"]["world_id"],
            "packet": fixture_packet(bundle), "fit_labels": bundle["fit"], "evaluation_labels": bundle["evaluation"]}


def fixture_execution(job, output, stage, receipt_path, execution_id):
    parsed = seq._read_public_job(job, purpose="engineering_fixture", expected_stage=stage)
    receipt = {"classification": "engineering_fixture", "execution_id": execution_id,
               "configured_model": "mechanical_fixture_no_reader", "reasoning_effort": None, "fork_turns": "none",
               "status": "complete", "coverage_complete": True,
               "input_raw_sha256": {name: raw_hash(path) for name, path in parsed["required_inputs"].items()},
               "output_raw_sha256": raw_hash(output), "reviewed_source_ids": [r["record_id"] for r in parsed["archive"]["records"]],
               "meaning": "Explicitly handwritten fixture receipt; no reader execution occurred."}
    if stage == seq.STRONG:
        receipt["input_c1_evidence_raw_sha256"] = raw_hash(job / "public_evidence.json")
    return save(receipt_path, receipt)


def fixture_manifest_entry(root, bundle, allocation):
    """All actual-shaped references point to explicitly tagged fixture artifacts."""
    root = Path(root)
    a = bundle["artifacts"]
    initial = root / "initial_inputs"
    initial.mkdir(parents=True)
    for name, role in (("public_archive.json", "archive"), ("public_ontology.json", "ontology"),
                       ("queries.json", "queries"), ("construction_receipt.json", "construction_receipt")):
        (initial / name).write_bytes(bundle["paths"][role].read_bytes())
    views = export_sources(a["archive"], initial)
    instruction = {"status": "ENGINEERING_FIXTURE_JOB_NOT_READER_OUTPUT", "stage": seq.INITIAL,
                   "required_model": "mechanical_fixture_no_reader", "reasoning_effort": None, "fork_turns": "none",
                   "world_id": a["archive"]["world_id"], "archive_sha256": a["archive"]["archive_sha256"],
                   "query_packet_sha256": canonical_hash(a["queries"]), "source_views": views}
    save(initial / "reader_instruction.json", instruction)
    initial_prediction = save(root / "initial.fixture.output.json", prediction(a["queries"], .8))
    initial_receipt = fixture_execution(initial, initial_prediction, seq.INITIAL, root / "initial.fixture.execution.json", "fixture_initial")
    evidence_job = root / "evidence_inputs"
    seq.prepare_evidence(initial, initial_prediction, initial_receipt, evidence_job, root / "evidence.preparation.json", purpose="engineering_fixture")
    packet = fixture_packet(bundle, .6)
    evidence = {key: packet["evidence"][key] for key in ("archive_sha256", "observations", "target_hypotheses", "scenario_prior_assumption")}
    evidence_output = save(root / "evidence.fixture.output.json", evidence)
    evidence_receipt = fixture_execution(evidence_job, evidence_output, seq.EVIDENCE, root / "evidence.fixture.execution.json", "fixture_evidence")
    strong_job = root / "strong_inputs"
    seq.prepare_strong(initial, initial_prediction, initial_receipt, evidence_job, evidence_output, evidence_receipt,
                       strong_job, root / "strong.preparation.json", purpose="engineering_fixture")
    strong_output = save(root / "strong.fixture.output.json", packet["baseline_prediction"])
    strong_receipt = fixture_execution(strong_job, strong_output, seq.STRONG, root / "strong.fixture.execution.json", "fixture_strong")
    paths = dict(bundle["paths"])
    paths.update(initial_prediction=initial_prediction, initial_receipt=initial_receipt,
                 evidence_output=evidence_output, evidence_receipt=evidence_receipt,
                 strong_output=strong_output, strong_receipt=strong_receipt,
                 packet=save(root / "packet.fixture.json", packet),
                 assembly_receipt=save(root / "assembly.fixture.receipt.json", {"classification": "engineering_fixture", "meaning": "Never assembled as actual"}),
                 fit_labels=save(root / "fit.fixture.json", bundle["fit"]),
                 evaluation_labels=save(root / "evaluation.fixture.json", bundle["evaluation"]),
                 join_receipt=save(root / "join.fixture.json", bundle["join_receipt"]))
    jobs = {"initial": initial, "evidence": evidence_job, "strong": strong_job}
    return {"allocation": allocation, "world_id": a["archive"]["world_id"],
            "reader_jobs": {key: str(path) for key, path in jobs.items()},
            "reader_job_raw_sha256": {key: {p.name: raw_hash(p) for p in path.iterdir()} for key, path in jobs.items()},
            "artifacts": {key: {"path": str(path), "raw_sha256": raw_hash(path)} for key, path in paths.items()}}, paths, jobs


class RecoveryDevelopmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.a = audit_fixture(self.root / "a", "engineering_loo_A", "r1_w01")
        self.b = audit_fixture(self.root / "b", "engineering_loo_B", "r1_w02")

    def tearDown(self):
        self.tmp.cleanup()

    def test_whole_world_loo_passes_only_training_truth_to_fitter(self):
        worlds = [loaded_fixture(self.a, "engineering_fixture_01"), loaded_fixture(self.b, "engineering_fixture_02")]
        original = copy.deepcopy(worlds)
        fit_calls, predict_calls = [], []
        real_fit, real_predict = engine.fit, engine.predict

        def checked_fit(packets, labels, declared, **kwargs):
            self.assertEqual(len(packets), 1)
            self.assertEqual({p["queries"]["world_id"] for p in packets}, set(declared))
            self.assertEqual({l["query_packet_sha256"] for l in labels}, {canonical_hash(p["queries"]) for p in packets})
            self.assertTrue(all(set(row) == {"query_id", "truth_status", "value"} for ledger in labels for row in ledger["labels"]))
            self.assertNotIn("independent_public_audit", json.dumps(packets))
            self.assertNotIn("engineering_only_truth_marker", json.dumps(packets))
            fit_calls.append((list(declared), kwargs["config"]["mode"]))
            return real_fit(packets, labels, declared, **kwargs)

        def checked_predict(model, packet, **kwargs):
            self.assertNotIn(packet["queries"]["world_id"], model["training_world_ids"])
            self.assertEqual(kwargs["evaluation_mode"], "engineering_fixture")
            predict_calls.append(packet["queries"]["world_id"])
            return real_predict(model, packet, **kwargs)

        with patch.object(engine, "fit", side_effect=checked_fit), patch.object(engine, "predict", side_effect=checked_predict):
            result = run.run_engineering_fixture_loo(worlds, self.root / "loo", maxiter=3)
        self.assertEqual(len(fit_calls), 10)
        self.assertEqual(len(predict_calls), 10)
        self.assertEqual({mode for _, mode in fit_calls}, set(engine.MODES))
        self.assertEqual(result["fixed_modes"], list(run.MODES))
        self.assertEqual(result["status"], "ENGINEERING_FIXTURE_LOO_NOT_MODEL_RESULTS")
        self.assertFalse(result["model_or_threshold_selected"])
        self.assertIsNone(result["twenty_percentage_point_goal_achieved"])
        self.assertEqual(worlds, original)
        for world in worlds:
            inherited = json.loads((self.root / "loo" / world["allocation"] / "strong_gpt.inherited_prediction.json").read_text())
            self.assertEqual(inherited, world["packet"]["baseline_prediction"])
        self.assertEqual(len(result["aggregate"]["full"]["policies"]), 5)
        self.assertTrue(result["aggregate"]["full"]["independent_public_observability"]["available"])

    def test_optimizer_failure_retains_all_candidate_weights_and_exact_identity(self):
        worlds = [loaded_fixture(self.a, "engineering_fixture_01"), loaded_fixture(self.b, "engineering_fixture_02")]
        candidate = np.full(len(engine.FEATURES), .02)
        failure = SimpleNamespace(x=candidate, success=False, message="ENGINEERING FORCED OPTIMIZER FAILURE", nit=1)
        with patch.object(engine, "minimize", return_value=failure):
            result = run.run_engineering_fixture_loo(worlds, self.root / "failed_optimizer")
        for fold in result["folds"]:
            for mode, info in fold["models"].items():
                self.assertFalse(info["optimizer_success"])
                self.assertEqual(info["candidate_coefficients_retained"], candidate.tolist())
                self.assertEqual(info["coefficients"], [0.0] * len(candidate))
                self.assertTrue(info["identity_branch"])
                prediction_path = self.root / "failed_optimizer" / fold["allocation"] / (mode + ".prediction.json")
                emitted = json.loads(prediction_path.read_text())["prediction"]
                self.assertEqual(canonical_hash(emitted), fold["strong_baseline_sha256"])
        self.assertEqual(result["top1_changes"]["full"]["counts"]["broken"], 0)

    def test_extra_audit_fields_on_fit_boundary_are_rejected_and_attempt_preserved(self):
        worlds = [loaded_fixture(self.a, "engineering_fixture_01"), loaded_fixture(self.b, "engineering_fixture_02")]
        worlds[0]["fit_labels"]["labels"][0]["independent_public_audit"] = {"forbidden": True}
        with patch.object(engine, "fit") as fit, self.assertRaisesRegex(ValueError, "minimal fit row"):
            run.run_engineering_fixture_loo(worlds, self.root / "leak_attempt")
        fit.assert_not_called()
        self.assertTrue((self.root / "leak_attempt" / "FAILED.json").is_file())

    def test_manifest_rejects_holdout_allocations_missing_audit_and_duplicate_worlds(self):
        base_entry = {"allocation": "r1_w01", "world_id": "shape_fixture_A", "reader_jobs": {k: "fixture" for k in run.JOB_KEYS},
                      "reader_job_raw_sha256": {k: {} for k in run.JOB_KEYS},
                      "artifacts": {k: {"path": "fixture", "raw_sha256": "a" * 64} for k in run.ARTIFACT_KEYS}}
        second = copy.deepcopy(base_entry)
        second.update(allocation="r1_w02", world_id="shape_fixture_B")
        manifest = {"schema_version": run.MANIFEST_SCHEMA, "study_id": run.STUDY_ID,
                    "registration": {"path": "fixture", "raw_sha256": "a" * 64}, "worlds": [base_entry, second]}
        for allocation in ("r1_w06", "r1_w09", "w12"):
            bad = copy.deepcopy(manifest)
            bad["worlds"][0]["allocation"] = allocation
            with self.subTest(allocation=allocation), self.assertRaisesRegex(ValueError, "Only r1_w01"):
                run.validate_manifest_shape(bad)
        bad = copy.deepcopy(manifest)
        del bad["worlds"][0]["artifacts"]["public_audit_output"]
        with self.assertRaises(ValueError):
            run.validate_manifest_shape(bad)
        bad = copy.deepcopy(manifest)
        bad["worlds"][1]["world_id"] = bad["worlds"][0]["world_id"]
        with self.assertRaisesRegex(ValueError, "distinct"):
            run.validate_manifest_shape(bad)

    def test_actual_revalidation_calls_original_finalizer_and_rejects_fixtures(self):
        entry, paths, _ = fixture_manifest_entry(self.root / "sequence", self.a, "r1_w01")
        with patch.object(seq, "finalize", wraps=seq.finalize) as original, self.assertRaisesRegex(ValueError, "Reader stage/origin"):
            run.revalidate_actual_world(entry, self.root, paths["registration"], self.root / "verify_fixture")
        original.assert_called_once()
        self.assertEqual(original.call_args.kwargs["purpose"], "actual")
        self.assertEqual(original.call_args.kwargs["strong_output"], paths["strong_output"])

    def test_manifest_preparation_records_exact_bytes_but_does_not_attest_a_reader(self):
        _, paths, jobs = fixture_manifest_entry(self.root / "sequence", self.a, "r1_w01")
        specs = [{"allocation": "r1_w01", "world_id": "engineering_manifest_fixture_A", "reader_jobs": jobs, "artifacts": paths},
                 {"allocation": "r1_w02", "world_id": "engineering_manifest_fixture_B", "reader_jobs": jobs, "artifacts": paths}]
        out = self.root / "prepared.fixture.manifest.json"
        with patch.object(seq, "finalize") as finalizer, patch.object(engine, "fit") as fit:
            manifest = run.prepare_manifest(paths["registration"], specs, out)
        finalizer.assert_not_called()
        fit.assert_not_called()
        self.assertEqual(manifest["worlds"][0]["artifacts"]["strong_output"]["raw_sha256"], raw_hash(paths["strong_output"]))
        self.assertEqual(manifest["worlds"][0]["reader_job_raw_sha256"]["initial"]["queries.json"], raw_hash(jobs["initial"] / "queries.json"))
        with self.assertRaises(FileExistsError):
            run.prepare_manifest(paths["registration"], specs, out)

    def test_raw_byte_tampering_fails_before_finalizer_or_fit(self):
        entry, paths, _ = fixture_manifest_entry(self.root / "sequence", self.a, "r1_w01")
        with paths["strong_output"].open("a") as handle:
            handle.write("\n")
        with patch.object(seq, "finalize") as finalizer, self.assertRaisesRegex(ValueError, "raw hash changed"):
            run.revalidate_actual_world(entry, self.root, paths["registration"], self.root / "bad_raw")
        finalizer.assert_not_called()

    def test_exact_receipt_equality_cannot_ignore_enriched_metadata(self):
        entry, paths, _ = fixture_manifest_entry(self.root / "sequence", self.a, "r1_w01")
        fixture_receipt = {"classification": "engineering_fixture", "meaning": "Handwritten test-double receipt"}

        def mechanical_test_double(**kwargs):
            # No claim that this is the actual finalizer or actual reader output.
            save(kwargs["packet_output"], json.loads(paths["packet"].read_text()))
            save(kwargs["assembly_receipt"], fixture_receipt)
            return fixture_receipt

        with patch.object(seq, "finalize", side_effect=mechanical_test_double), self.assertRaisesRegex(ValueError, "exact original three-stage"):
            run.revalidate_actual_world(entry, self.root, paths["registration"], self.root / "mismatched_receipt")

    def test_actual_run_preserves_failed_manifest_and_does_not_fit(self):
        entry, paths, _ = fixture_manifest_entry(self.root / "sequence", self.a, "r1_w01")
        second = copy.deepcopy(entry)
        second.update(allocation="r1_w02", world_id="engineering_fixture_B_manifest_only")
        manifest = {"schema_version": run.MANIFEST_SCHEMA, "study_id": run.STUDY_ID,
                    "registration": {"path": str(paths["registration"]), "raw_sha256": raw_hash(paths["registration"])},
                    "worlds": [entry, second]}
        manifest_path = save(self.root / "manifest.fixture.json", manifest)
        original_bytes = manifest_path.read_bytes()
        out = self.root / "actual_rejection"
        with patch.object(engine, "fit") as fit, self.assertRaises(ValueError):
            run.run_manifest(manifest_path, out)
        fit.assert_not_called()
        self.assertEqual((out / "manifest.original.json").read_bytes(), original_bytes)
        self.assertTrue((out / "FAILED.json").is_file())
        self.assertFalse((out / "loo").exists())
        with self.assertRaises(FileExistsError):
            run.run_manifest(manifest_path, out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
