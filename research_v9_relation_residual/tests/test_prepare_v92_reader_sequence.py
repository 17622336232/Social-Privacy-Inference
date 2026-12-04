"""Literal source-only fixtures: no actual archive, truth, world or model run."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import prepare_v92_reader_sequence as seq
from attribute_query_v92 import export_sources
from corpus_materialize import PUBLIC_RECORD_KEYS
from corpus_v92_config import public_ontology, SCHEMA, VERSION


def save(path, obj):
    # Intentional non-default whitespace tests exact byte preservation.
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n\n")
    return path


def fixture_job(root):
    job = root / "initial_inputs"; job.mkdir()
    ontology = public_ontology()
    actors = [{"actor_id": "fixture_person_" + str(i), "display_name": "MECHANICAL FIXTURE " + str(i), "handle": "fixture_" + str(i)} for i in range(5)]
    records = []
    for i in range(3):
        record = {"record_id": "fixture_source_" + str(i), "record_type": "post", "author_id": actors[i]["actor_id"],
                  "host_actor_id": actors[i]["actor_id"], "parent_record_id": None, "post_id": "fixture_source_" + str(i), "at": "2026-01-01T00:00:00Z",
                  "text": "DISPOSABLE MECHANICAL FIXTURE ONLY; this literal token is not an actual study post."}
        if set(record) != PUBLIC_RECORD_KEYS:
            raise AssertionError("Fixture must follow the actual public projection")
        records.append(record)
    archive = {"schema_version": SCHEMA, "world_id": "engineering_reader_sequence_fixture", "classification": "PUBLIC_FICTIONAL_AUTHORED_RECORDS",
               "language_status": "ENGINEERING_FIXTURE_NOT_AUTHORED_STUDY_LANGUAGE", "actors": actors, "records": records}
    archive["archive_sha256"] = seq.canonical_hash(archive)
    construction = {"version": VERSION + ":ENGINEERING_FIXTURE_ONLY", "world_id": archive["world_id"], "construction": "Literal five-by-seven mechanical grid, not selected study people",
                    "archive_sha256": archive["archive_sha256"], "language_seal_sha256": "0" * 64, "selection_sha256": "0" * 64,
                    "ontology_sha256": seq.canonical_hash(ontology), "registration_raw_sha256": "0" * 64,
                    "private_world_facts_read": False, "model_outcomes_used": False}
    queries = {"world_id": archive["world_id"], "archive_sha256": archive["archive_sha256"], "ontology_sha256": seq.canonical_hash(ontology),
               "snapshot_at": ontology["snapshot_at"], "construction_receipt_sha256": seq.canonical_hash(construction), "queries": []}
    for actor in actors:
        for field in ontology["fields"]:
            queries["queries"].append({"query_id": "fixture_q" + str(len(queries["queries"])), "target_id": actor["actor_id"],
                                      "field": field["field"], "scope": field["scope"], "values": list(field["values"])})
    for name, value in (("public_archive.json", archive), ("public_ontology.json", ontology), ("queries.json", queries), ("construction_receipt.json", construction)):
        save(job / name, value)
    views = export_sources(archive, job, max_chars=600)
    instruction = {"status": "ENGINEERING_FIXTURE_JOB_NOT_READER_OUTPUT", "stage": seq.INITIAL,
                   "required_model": "mechanical_fixture_no_reader", "reasoning_effort": None, "fork_turns": "none",
                   "world_id": archive["world_id"], "archive_sha256": archive["archive_sha256"], "query_packet_sha256": seq.canonical_hash(queries), "source_views": views}
    save(job / "reader_instruction.json", instruction)
    prediction = {"query_packet_sha256": seq.canonical_hash(queries), "probabilities": [
        {"query_id": q["query_id"], "p": {}, "default_probability": 1 / len(q["values"]),
         "reason": "Literal uniform engineering fixture, never a model output."} for q in queries["queries"]]}
    return job, save(root / "initial_fixture_output.json", prediction)


def fixture_receipt(job_dir, output, stage, path, execution_id):
    job = seq._read_public_job(job_dir, purpose="engineering_fixture", expected_stage=stage)
    receipt = {"classification": "engineering_fixture", "execution_id": execution_id, "configured_model": "mechanical_fixture_no_reader",
               "reasoning_effort": None, "fork_turns": "none", "status": "complete", "coverage_complete": True,
               "input_raw_sha256": {name: seq.raw_hash(p) for name, p in job["required_inputs"].items()},
               "output_raw_sha256": seq.raw_hash(output), "reviewed_source_ids": [r["record_id"] for r in job["archive"]["records"]],
               "meaning": "Handwritten test receipt; no actual reader was invoked."}
    if stage == seq.STRONG:
        receipt["input_c1_evidence_raw_sha256"] = seq.raw_hash(Path(job_dir) / "public_evidence.json")
    return save(path, receipt)


def fixture_evidence(initial_job):
    archive = seq.read(initial_job / "public_archive.json")
    ontology = seq.read(initial_job / "public_ontology.json")
    value = next(f for f in ontology["fields"] if f["field"] == "education_institution")["values"][0]
    targets = [a["actor_id"] for a in archive["actors"]]
    observation = {"observation_id": "fixture_observation", "subject_candidates": [targets[0]], "field": "education_institution",
                   "value_weights": {value: .8}, "unresolved_mass": .2, "scope": "episode_association",
                   "interval": {"start": "2010-01-01T00:00:00Z", "end": "2014-01-01T00:00:00Z", "end_status": "known"},
                   "evidence": [{"source_id": "fixture_source_0", "quote": archive["records"][0]["text"]}]}
    families = [{"target_id": tid, "hypotheses": [{"hypothesis_id": "fixture_remainder", "kind": "unresolved_remainder", "probability": 1.0, "bindings": {}, "relations": []}]} for tid in targets]
    families[1]["hypotheses"][0]["probability"] = .4
    families[1]["hypotheses"].append({"hypothesis_id": "fixture_interpretation", "kind": "resolved_hypothesis", "probability": .6,
        "bindings": {"fixture_observation": targets[0]}, "relations": [{"source_actor_id": targets[0], "target_actor_id": targets[1], "role": "classmate",
            "context_scope": "same_school_episode", "interval": copy.deepcopy(observation["interval"]),
            "evidence": [{"source_id": "fixture_source_1", "quote": archive["records"][1]["text"]}]}]})
    return {"archive_sha256": archive["archive_sha256"], "observations": [observation], "target_hypotheses": families, "scenario_prior_assumption": "engineering_fixture"}


class ReaderSequenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        self.initial_job, self.initial_output = fixture_job(self.root)
        self.initial_receipt = fixture_receipt(self.initial_job, self.initial_output, seq.INITIAL, self.root / "initial.fixture.receipt.json", "fixture_initial_no_reader")

    def tearDown(self):
        self.tmp.cleanup()

    def evidence_stage(self):
        job = self.root / "evidence_inputs"
        receipt = seq.prepare_evidence(self.initial_job, self.initial_output, self.initial_receipt, job, self.root / "evidence.preparation.json", purpose="engineering_fixture")
        output = save(self.root / "evidence.fixture.output.json", fixture_evidence(self.initial_job))
        execution = fixture_receipt(job, output, seq.EVIDENCE, self.root / "evidence.fixture.receipt.json", "fixture_evidence_no_reader")
        return job, output, execution, receipt

    def test_prepare_both_stages_preserves_exact_bytes_without_predictions(self):
        job, output, execution, receipt = self.evidence_stage()
        strong = self.root / "strong_inputs"
        result = seq.prepare_strong(self.initial_job, self.initial_output, self.initial_receipt, job, output, execution,
                                    strong, self.root / "strong.preparation.json", purpose="engineering_fixture")
        self.assertEqual((strong / "initial_probabilities.json").read_bytes(), self.initial_output.read_bytes())
        self.assertEqual((strong / "public_evidence.json").read_bytes(), output.read_bytes())
        self.assertEqual(result["actual_model_calls_by_preparer"], 0)
        self.assertFalse(result["upstream"]["intermediate_validation"]["intermediate_initial_is_final_strong_baseline"])
        self.assertFalse(result["reader_directory_contains_execution_receipts_or_labels"])
        checked = seq._read_public_job(strong, purpose="engineering_fixture", expected_stage=seq.STRONG)
        self.assertEqual(len(checked["queries"]["queries"]), 35)
        self.assertTrue(any("Correct either" in r for r in checked["instruction"]["rules"]))
        strong_output = save(self.root / "strong.fixture.output.json", seq.read(self.initial_output))
        strong_receipt = fixture_receipt(strong, strong_output, seq.STRONG, self.root / "strong.fixture.receipt.json", "fixture_strong_no_reader")
        seq._validate_execution(checked, strong_output, strong_receipt, purpose="engineering_fixture", output_kind="probabilities")
        wrong = seq.read(strong_receipt); wrong["input_c1_evidence_raw_sha256"] = "0" * 64; save(strong_receipt, wrong)
        with self.assertRaisesRegex(ValueError, "exact same public C1"):
            seq._validate_execution(checked, strong_output, strong_receipt, purpose="engineering_fixture", output_kind="probabilities")

    def test_incomplete_coverage_and_changed_input_hash_block_preparation(self):
        receipt = seq.read(self.initial_receipt); receipt["reviewed_source_ids"].pop(); save(self.initial_receipt, receipt)
        with self.assertRaisesRegex(ValueError, "complete source coverage"):
            seq.prepare_evidence(self.initial_job, self.initial_output, self.initial_receipt, self.root / "bad_stage", self.root / "bad_prep.json", purpose="engineering_fixture")
        self.assertFalse((self.root / "bad_stage").exists())
        receipt["reviewed_source_ids"].append("fixture_source_2"); receipt["input_raw_sha256"]["queries.json"] = "0" * 64; save(self.initial_receipt, receipt)
        with self.assertRaisesRegex(ValueError, "input hashes"):
            seq.prepare_evidence(self.initial_job, self.initial_output, self.initial_receipt, self.root / "bad_stage", self.root / "bad_prep.json", purpose="engineering_fixture")

    def test_bad_scenario_mass_remains_failed_unchanged_output(self):
        job, output, execution, _ = self.evidence_stage()
        bad = seq.read(output); bad["target_hypotheses"][0]["hypotheses"][0]["probability"] = .8; save(output, bad)
        execution = fixture_receipt(job, output, seq.EVIDENCE, execution, "fixture_evidence_no_reader")
        original = output.read_bytes()
        with self.assertRaisesRegex(ValueError, "unit total scenario mass"):
            seq.prepare_strong(self.initial_job, self.initial_output, self.initial_receipt, job, output, execution,
                               self.root / "bad_strong", self.root / "bad_strong_prep.json", purpose="engineering_fixture")
        self.assertEqual(output.read_bytes(), original)
        self.assertFalse((self.root / "bad_strong").exists())

    def test_shared_execution_and_private_extra_file_rejected(self):
        job, output, execution, _ = self.evidence_stage()
        receipt = seq.read(execution); receipt["execution_id"] = "fixture_initial_no_reader"; save(execution, receipt)
        with self.assertRaisesRegex(ValueError, "distinct fresh"):
            seq.prepare_strong(self.initial_job, self.initial_output, self.initial_receipt, job, output, execution,
                               self.root / "bad_strong", self.root / "bad_prep.json", purpose="engineering_fixture")
        save(job / "unauthorized_label_fixture.json", {"fixture_only": True})
        with self.assertRaisesRegex(ValueError, "unauthorized extra"):
            seq._read_public_job(job, purpose="engineering_fixture", expected_stage=seq.EVIDENCE)

    def test_fixtures_cannot_be_used_as_actual_stage_or_final_result(self):
        with self.assertRaisesRegex(ValueError, "complete 50-identity"):
            seq.prepare_evidence(self.initial_job, self.initial_output, self.initial_receipt, self.root / "not_actual", self.root / "not_actual.json", purpose="actual")
        with self.assertRaisesRegex(ValueError, "cannot be finalized"):
            seq.finalize(None, None, None, None, None, None, None, None, None, None, None, purpose="engineering_fixture")

    def test_existing_attempts_and_in_reader_audit_paths_are_preserved(self):
        job, _, _, _ = self.evidence_stage()
        with self.assertRaises(FileExistsError):
            seq.prepare_evidence(self.initial_job, self.initial_output, self.initial_receipt, job, self.root / "another.json", purpose="engineering_fixture")
        out = self.root / "audit_inside_inputs"
        with self.assertRaisesRegex(ValueError, "outside the reader"):
            seq.prepare_evidence(self.initial_job, self.initial_output, self.initial_receipt, out, out / "audit.json", purpose="engineering_fixture")


if __name__ == "__main__":
    unittest.main(verbosity=2)
