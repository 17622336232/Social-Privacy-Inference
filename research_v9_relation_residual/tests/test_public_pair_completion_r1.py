"""Disposable public-only fixtures: no actual study people, labels or readers."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_pair_completion_r1 as completion
import prepare_v92_reader_sequence as seq
from test_prepare_v92_reader_sequence import fixture_job, fixture_receipt, fixture_evidence, save


def prior_fixture(root):
    initial, initial_output = fixture_job(root)
    initial_receipt = fixture_receipt(initial, initial_output, seq.INITIAL, root / "initial.receipt.json", "fixture_original_initial")
    evidence_job = root / "old_evidence_input"
    seq.prepare_evidence(initial, initial_output, initial_receipt, evidence_job, root / "old_evidence.prep.json", purpose="engineering_fixture")
    evidence_output = save(root / "old_evidence.json", fixture_evidence(initial))
    evidence_receipt = fixture_receipt(evidence_job, evidence_output, seq.EVIDENCE, root / "old_evidence.receipt.json", "fixture_original_evidence")
    strong_job = root / "old_strong_input"
    seq.prepare_strong(initial, initial_output, initial_receipt, evidence_job, evidence_output, evidence_receipt,
                       strong_job, root / "old_strong.prep.json", purpose="engineering_fixture")
    strong_output = save(root / "old_strong.json", seq.read(initial_output))
    strong_receipt = fixture_receipt(strong_job, strong_output, seq.STRONG, root / "old_strong.receipt.json", "fixture_original_strong")
    return strong_job, strong_output, strong_receipt


def literal_ledger(job):
    """Fixed literal semantic fixtures; loops serialize their declared grid only."""
    actors = [a["actor_id"] for a in job["archive"]["actors"]]
    domains = {f["field"]: f["values"] for f in job["ontology"]["fields"]}
    records = job["archive"]["records"]
    def quote(index):
        return [{"source_id": records[index]["record_id"], "quote": records[index]["text"]}]
    observations = [
        {"observation_id": "fixture_employer_source", "subject_candidates": [actors[0]], "field": "employer",
         "value_weights": {domains["employer"][0]: 1.0}, "unresolved_mass": 0.0, "scope": "query_exact",
         "interval": {"start": "2020-01-01T00:00:00Z", "end": None, "end_status": "ongoing"}, "evidence": quote(0)},
        {"observation_id": "fixture_employer_target", "subject_candidates": [actors[1]], "field": "employer",
         "value_weights": {domains["employer"][1]: 1.0}, "unresolved_mass": 0.0, "scope": "query_exact",
         "interval": {"start": "2025-01-01T00:00:00Z", "end": None, "end_status": "ongoing"}, "evidence": quote(1)},
        {"observation_id": "fixture_birth_source", "subject_candidates": [actors[0]], "field": "birth_year",
         "value_weights": {domains["birth_year"][10]: .8}, "unresolved_mass": .2, "scope": "query_exact",
         "interval": {"start": None, "end": None, "end_status": "unknown"}, "evidence": quote(0)},
    ]
    relations = [
        {"relation_id": "fixture_coworker", "edge": {"source_actor_id": actors[0], "target_actor_id": actors[1], "role": "coworker", "context_scope": "same_work_episode",
          "interval": {"start": "2019-01-01T00:00:00Z", "end": "2024-01-01T00:00:00Z", "end_status": "known"}, "evidence": quote(1)},
         "premise_status": "explicit", "reason": "Literal mechanical relation fixture; no semantic truth is asserted."},
        {"relation_id": "fixture_parent", "edge": {"source_actor_id": actors[0], "target_actor_id": actors[2], "role": "parent_of", "context_scope": "association_only",
          "interval": {"start": None, "end": None, "end_status": "unknown"}, "evidence": quote(2)},
         "premise_status": "ambiguous", "reason": "Literal inverse-direction fixture, not a study judgment."},
    ]
    rows = []
    for actor in actors:
        for field in completion.engine.FIELDS:
            ids = [o["observation_id"] for o in observations if o["field"] == field and actor in o["subject_candidates"]]
            rows.append({"actor_id": actor, "field": field, "status": "observed" if ids else "no_identified_evidence", "observation_ids": ids,
                         "reason": "Predetermined disposable fixture cell; this is not model-authored evidence."})
    provenance = [{"observation_id": o["observation_id"], "origin_kind": "direct_assertion", "depends_on_observation_ids": [], "depends_on_relation_ids": [], "reason": "Declared fixture premise."} for o in observations]
    review = []
    for record in records:
        sid = record["record_id"]
        obs = [o["observation_id"] for o in observations if sid in {q["source_id"] for q in o["evidence"]}]
        rel = [r["relation_id"] for r in relations if sid in {q["source_id"] for q in r["edge"]["evidence"]}]
        review.append({"source_id": sid, "review_status": "candidate_evidence" if obs or rel else "no_identified_candidate", "observation_ids": obs, "relation_ids": rel})
    return {"schema_version": completion.SCHEMA, "archive_sha256": job["archive"]["archive_sha256"], "actor_field_ledger": rows,
            "observations": observations, "observation_provenance": provenance, "relation_candidates": relations, "source_review": review}


def added_receipt(job_dir, output, path, execution_id):
    job = completion._read_job(job_dir, purpose="engineering_fixture")
    return save(path, {"classification": "engineering_fixture", "execution_id": execution_id,
        "configured_model": "mechanical_fixture_no_reader", "reasoning_effort": None, "fork_turns": "none", "status": "complete", "coverage_complete": True,
        "input_raw_sha256": job["manifest"]["input_raw_sha256"], "output_raw_sha256": completion.raw_hash(output),
        "reviewed_source_ids": [r["record_id"] for r in job["archive"]["records"]], "reviewed_actor_ids": [a["actor_id"] for a in job["archive"]["actors"]],
        "reviewed_fields": list(completion.engine.FIELDS), "reviewed_source_views": job["instruction"]["source_views"],
        "meaning": "Declared engineering fixture metadata, not actual reader coverage."})


def literal_completion(job):
    ledger = completion.read(job["directory"] / "public_ledger.json")
    targets = sorted({q["target_id"] for q in job["queries"]["queries"]})
    families = [{"target_id": target, "hypotheses": [{"hypothesis_id": "fixture_remainder", "kind": "unresolved_remainder", "probability": 1.0, "bindings": {}, "relations": []}]} for target in targets]
    target = next(r["edge"]["target_actor_id"] for r in ledger["relation_candidates"] if r["relation_id"] == "fixture_coworker")
    family = next(f for f in families if f["target_id"] == target)
    family["hypotheses"][0]["probability"] = .4
    family["hypotheses"].append({"hypothesis_id": "fixture_known_role", "kind": "resolved_hypothesis", "probability": .6,
        "bindings": {"fixture_employer_source": ledger["observations"][0]["subject_candidates"][0]}, "relations": [copy.deepcopy(ledger["relation_candidates"][0]["edge"])]})
    pairs = [{"accounting": a, "decision": "eligible_uncertain" if a["source_observation_ids"] else "no_source_witness", "reason": "Literal fixture decision; no empirical value."} for a in completion.required_pair_accounting(job, ledger)]
    return {"schema_version": completion.SCHEMA, "archive_sha256": job["archive"]["archive_sha256"], "ledger_output_raw_sha256": completion.raw_hash(job["directory"] / "public_ledger.json"),
        "pair_completion": pairs, "evidence": {"archive_sha256": job["archive"]["archive_sha256"], "observations": copy.deepcopy(ledger["observations"]), "target_hypotheses": families, "scenario_prior_assumption": "engineering_fixture"}}


class PublicPairCompletionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        self.prior_job, self.prior_output, self.prior_receipt = prior_fixture(self.root)
        self.ledger_dir = self.root / "ledger_input"
        completion.prepare_ledger(self.prior_job, self.prior_output, self.prior_receipt, self.ledger_dir, self.root / "ledger.prep.json", purpose="engineering_fixture")
        self.job = completion._read_job(self.ledger_dir, purpose="engineering_fixture")
        self.ledger = literal_ledger(self.job)

    def tearDown(self): self.tmp.cleanup()

    def completion_stage(self, ledger=None):
        output = save(self.root / "ledger.output.json", ledger if ledger is not None else self.ledger)
        receipt = added_receipt(self.ledger_dir, output, self.root / "ledger.receipt.json", "fixture_added_ledger")
        directory = self.root / "completion_input"
        completion.prepare_next(self.ledger_dir, output, receipt, directory, self.root / "completion.prep.json", purpose="engineering_fixture")
        return completion._read_job(directory, purpose="engineering_fixture"), output, receipt

    def test_complete_grid_source_review_and_ambiguous_subject_accounting(self):
        result = completion.validate_ledger(self.job, self.ledger)
        self.assertEqual(len(result["rows"]), 35)
        bad = copy.deepcopy(self.ledger); bad["actor_field_ledger"].pop()
        with self.assertRaisesRegex(ValueError, "Complete actor-by-seven"): completion.validate_ledger(self.job, bad)
        bad = copy.deepcopy(self.ledger); bad["actor_field_ledger"].append(copy.deepcopy(bad["actor_field_ledger"][0]))
        with self.assertRaisesRegex(ValueError, "Duplicate"): completion.validate_ledger(self.job, bad)
        bad = copy.deepcopy(self.ledger); bad["source_review"].pop()
        with self.assertRaisesRegex(ValueError, "Every source"): completion.validate_ledger(self.job, bad)
        bad = copy.deepcopy(self.ledger); bad["observations"][0]["subject_candidates"].append("fixture_person_3")
        with self.assertRaisesRegex(ValueError, "actor-field observation accounting"): completion.validate_ledger(self.job, bad)

    def test_invalid_values_quotes_temporal_bounds_and_dependency_cycles_fail(self):
        for change, expected in (
            (lambda x: x["observations"][0].update(value_weights={"NOT_A_PUBLIC_VALUE": 1.0}), "outside the frozen public domain"),
            (lambda x: x["observations"][0]["evidence"][0].update(quote="invented quotation not present"), "exact public substring"),
            (lambda x: x["observations"][0]["interval"].update(start="2030-01-01T00:00:00Z"), "Future public applicability"),
            (lambda x: x["observation_provenance"][0].update(origin_kind="public_inference", depends_on_observation_ids=["fixture_employer_source"]), "Cyclic observation"),
        ):
            bad = copy.deepcopy(self.ledger); change(bad)
            with self.subTest(expected=expected), self.assertRaisesRegex(ValueError, expected):
                completion.validate_ledger(self.job, bad)

    def test_direction_joint_time_disagreements_and_duplicate_source_projection(self):
        pairs = completion.required_pair_accounting(self.job, self.ledger)
        self.assertEqual(len(pairs), 6)
        reverse = next(p for p in pairs if p["pair_id"] == "fixture_parent:reverse:birth_year")
        self.assertEqual((reverse["role"], reverse["source_actor_id"], reverse["target_actor_id"]), ("child_of", "fixture_person_2", "fixture_person_0"))
        forward = next(p for p in pairs if p["pair_id"] == "fixture_coworker:forward:employer")
        self.assertEqual(forward["temporal_checks"][0]["joint_interval"], {"start": "2020-01-01T00:00:00Z", "end": "2024-01-01T00:00:00Z", "end_status": "known"})
        self.assertEqual(forward["candidate_disagreement_pairs"], [["fixture_employer_source", "fixture_employer_target"]])
        self.assertEqual(forward["shared_source_ids"], ["fixture_source_1"])

    def test_pair_omission_changed_direction_and_silent_observation_patch_fail(self):
        job, _, _ = self.completion_stage(); output = literal_completion(job)
        completion.validate_completion(job, output)
        bad = copy.deepcopy(output); bad["pair_completion"].pop()
        with self.assertRaisesRegex(ValueError, "Every typed relation"): completion.validate_completion(job, bad)
        bad = copy.deepcopy(output); bad["evidence"]["observations"][0]["scope"] = "episode_association"
        with self.assertRaisesRegex(ValueError, "silently add, remove or rewrite"): completion.validate_completion(job, bad)
        bad = copy.deepcopy(output)
        edge = next(h["relations"][0] for f in bad["evidence"]["target_hypotheses"] for h in f["hypotheses"] if h["relations"])
        edge["role"] = "housemate"
        with self.assertRaisesRegex(ValueError, "exact ledger premise"): completion.validate_completion(job, bad)

    def test_circular_target_feedback_cannot_be_routed_back(self):
        ledger = copy.deepcopy(self.ledger)
        ledger["observation_provenance"][0].update(origin_kind="public_inference", depends_on_observation_ids=["fixture_employer_target"])
        job, _, _ = self.completion_stage(ledger); output = literal_completion(job)
        accounting = next(r["accounting"] for r in output["pair_completion"] if r["accounting"]["pair_id"] == "fixture_coworker:forward:employer")
        self.assertEqual(accounting["circular_observation_ids"], ["fixture_employer_source"])
        with self.assertRaisesRegex(ValueError, "Circular target-derived"): completion.validate_completion(job, output)

    def test_three_stage_shared_bytes_snapshot_and_changed_receipts(self):
        job, ledger_output, ledger_receipt = self.completion_stage()
        output = save(self.root / "completion.output.json", literal_completion(job))
        receipt = added_receipt(job["directory"], output, self.root / "completion.receipt.json", "fixture_added_completion")
        strong_dir = self.root / "new_strong_input"
        completion.prepare_next(job["directory"], output, receipt, strong_dir, self.root / "new_strong.prep.json", purpose="engineering_fixture")
        for name, path in (("public_ledger.json", ledger_output), ("public_completion.json", output), ("inherited_probabilities.json", self.prior_output)):
            self.assertEqual((strong_dir / name).read_bytes(), Path(path).read_bytes())
        self.assertEqual((strong_dir / "required_pair_accounting.json").read_bytes(), (job["directory"] / "required_pair_accounting.json").read_bytes())
        self.assertEqual(completion.read(strong_dir / "required_pair_accounting.json"), completion.required_pair_accounting(job, self.ledger))
        instruction = completion.read(strong_dir / "reader_instruction.json")
        self.assertEqual(instruction["query_snapshot_at"], "2026-11-30T23:59:59Z")
        self.assertTrue(any("THIS final actual output" in rule for rule in instruction["rules"]))
        strong_output = save(self.root / "new_strong.output.json", completion.read(self.prior_output))
        strong_receipt = added_receipt(strong_dir, strong_output, self.root / "new_strong.receipt.json", "fixture_added_strong")
        completion.validate_execution(strong_dir, strong_output, strong_receipt, purpose="engineering_fixture")
        bad = completion.read(strong_receipt); bad["reviewed_source_ids"].pop(); save(strong_receipt, bad)
        with self.assertRaisesRegex(ValueError, "reviewed source coverage"):
            completion.validate_execution(strong_dir, strong_output, strong_receipt, purpose="engineering_fixture")
        bad["reviewed_source_ids"].append("fixture_source_2"); bad["input_raw_sha256"]["public_ledger.json"] = "0" * 64; save(strong_receipt, bad)
        with self.assertRaisesRegex(ValueError, "raw hash mismatch"):
            completion.validate_execution(strong_dir, strong_output, strong_receipt, purpose="engineering_fixture")

    def test_unauthorized_inputs_context_reuse_and_actual_promotion_fail(self):
        output = save(self.root / "ledger.output.json", self.ledger)
        receipt = added_receipt(self.ledger_dir, output, self.root / "ledger.receipt.json", "fixture_original_strong")
        with self.assertRaisesRegex(ValueError, "distinct fresh context"):
            completion.validate_execution(self.ledger_dir, output, receipt, purpose="engineering_fixture")
        save(self.ledger_dir / "unapproved_fixture_answers.json", {"never_actual_data": True})
        with self.assertRaisesRegex(ValueError, "unauthorized extra"):
            completion._read_job(self.ledger_dir, purpose="engineering_fixture")
        with self.assertRaisesRegex(ValueError, "cannot be finalized"):
            completion.finalize(*([None] * 11), purpose="engineering_fixture")
        with self.assertRaisesRegex(ValueError, "Only the five frozen"):
            completion._actual_guard(self.job, "actual")


if __name__ == "__main__": unittest.main(verbosity=2)
