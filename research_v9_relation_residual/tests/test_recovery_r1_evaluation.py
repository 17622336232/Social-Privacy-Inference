"""Handwritten engineering fixtures only: no actual author/auditor/reader runs."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import make_queries, raw_hash
from corpus_v92_config import SCHEMA, public_ontology
import recovery_r1_evaluation as ev
from recovery_r1_public_audit import FIELDS, ENTAILMENTS, public_audit_contract, validate_public_audit_cells


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


def audit_fixture(root, world_id="engineering_audit_A", allocation="engineering_fixture_01"):
    """A complete shape fixture whose text/receipts explicitly disclaim authorship."""
    root = Path(root)
    ontology = public_ontology()
    actors = [{"actor_id": world_id + "_actor_" + str(i), "display_name": "ENGINEERING FIXTURE " + str(i), "handle": "fixture_" + str(i)} for i in range(50)]
    records = []
    for i in range(1050):
        author = actors[i % 50]["actor_id"]
        record_id = world_id + "_source_" + str(i)
        is_post = i < 300
        parent = world_id + "_source_" + str((i - 300) % 300) if not is_post else None
        records.append({"record_id": record_id, "record_type": "post" if is_post else "comment", "author_id": author,
                        "host_actor_id": author if is_post else actors[((i - 300) % 300) % 50]["actor_id"],
                        "parent_record_id": parent, "post_id": record_id if is_post else parent,
                        "at": "2026-01-01T00:00:00Z", "text": "DISPOSABLE ENGINEERING SHAPE FIXTURE; not authored social language."})
    archive = {"schema_version": SCHEMA, "world_id": world_id, "classification": "PUBLIC_FICTIONAL_AUTHORED_RECORDS",
               "language_status": "ENGINEERING_FIXTURE_NOT_STUDY_LANGUAGE", "actors": actors, "records": records}
    archive["archive_sha256"] = canonical_hash(archive)
    audit_input = {"world_id": world_id, "archive_sha256": archive["archive_sha256"], "archive": archive,
                   "audit_kind": "public_only_support", "targets": None, "profile_fields": list(FIELDS),
                   "required_model": "mechanical_fixture_no_auditor", "reasoning_effort": None,
                   "fresh_context": False, "annotation_contract": public_audit_contract()}
    audit_input["audit_input_sha256"] = canonical_hash(audit_input)
    cells = []
    for i, actor in enumerate(actors):
        for j, field in enumerate(ontology["fields"]):
            entailment = ENTAILMENTS[(i * 7 + j) % 5]
            cells.append({"actor_id": actor["actor_id"], "field": field["field"],
                          "candidate_values": [field["values"][1]] if entailment == ENTAILMENTS[0] else [],
                          "evidence_strength": "direct_public_assertion" if entailment == ENTAILMENTS[0] else "unresolved",
                          "query_entailment": entailment,
                          "record_ids": [records[0]["record_id"]] if entailment == ENTAILMENTS[0] else [],
                          "relation_premise_record_ids": [], "time_scope": "Handwritten fixture scope; not an auditor judgment.",
                          "identity_resolution_status": "resolved" if entailment == ENTAILMENTS[0] else "unresolved",
                          "reason": "Literal test case; no independent model audit occurred."})
    output = {"audit_kind": "public_only_support", "archive_sha256": archive["archive_sha256"], "status": "passed",
              "reviewed_record_ids": [r["record_id"] for r in records], "issues": [], "annotations": {"attribute_cells": cells}}
    execution = {"classification": "engineering_fixture", "model": "mechanical_fixture_no_auditor",
                 "execution_id": "fixture_no_execution", "input_sha256": canonical_hash(audit_input), "output_sha256": canonical_hash(output)}
    receipt = ev.fixture_audit_receipt(audit_input, output, execution)
    seal = {"classification": "engineering_fixture", "world_id": world_id,
            "status": "authored_language_and_full_coverage_audits_sealed", "archive_sha256": archive["archive_sha256"],
            "public_support_audit_receipt_sha256": canonical_hash(receipt),
            "meaning": "TEST ONLY: this shape fixture is not an actual language seal."}
    registration = {"classification": "engineering_fixture", "study_id": "relation_residual_recovery_r1",
                    "allocations": {"development": [f"r1_w{i:02d}" for i in range(1, 6)]}}
    registration_path = save(root / "registration.json", registration)
    selection = {"classification": "engineering_fixture", "world_id": world_id, "archive_sha256": archive["archive_sha256"],
                 "language_seal_sha256": canonical_hash(seal), "status": "post_language_seal_targets_selected",
                 "target_actor_ids": [a["actor_id"] for a in actors[:5]],
                 "study_id": "relation_residual_recovery_r1", "allocation_id_private": allocation, "phase": "development",
                 "registration_raw_sha256": raw_hash(registration_path)}
    selection["selection_sha256"] = canonical_hash(selection)
    queries, construction = make_queries(archive, seal, selection, ontology, raw_hash(registration_path))
    fit = {"query_packet_sha256": canonical_hash(queries), "labels": [
        {"query_id": q["query_id"], "truth_status": "known", "value": q["values"][0]} for q in queries["queries"]]}
    evaluation = {"classification": "PRIVATE_EVALUATION_ONLY_NEVER_PREDICTOR_INPUT", "query_packet_sha256": canonical_hash(queries),
                  "labels": [{**row, "public_status": "unreviewed", "confirming_fact_ids_private": ["engineering_only_truth_marker"]} for row in fit["labels"]]}
    artifacts = {"archive": archive, "ontology": ontology, "queries": queries, "construction_receipt": construction,
                 "registration": registration, "language_seal": seal, "target_selection": selection,
                 "author_receipt": {"classification": "engineering_fixture", "meaning": "No author execution"},
                 "consistency_receipt": {"classification": "engineering_fixture", "meaning": "No consistency auditor execution"},
                 "public_audit_input": audit_input, "public_audit_output": output, "public_audit_execution": execution,
                 "public_audit_receipt": receipt, "source_evaluation_labels": evaluation, "source_fit_labels": fit}
    paths = {name: save(root / (name + ".json"), value) for name, value in artifacts.items()}
    hashes = {name: raw_hash(path) for name, path in paths.items()}
    joined, minimal, join_receipt = ev.join_public_review(artifacts, hashes, purpose="engineering_fixture")
    return {"artifacts": artifacts, "paths": paths, "hashes": hashes, "evaluation": joined, "fit": minimal, "join_receipt": join_receipt}


def prediction(queries, primary=.8):
    return {"query_packet_sha256": canonical_hash(queries), "probabilities": [
        {"query_id": q["query_id"], "p": {q["values"][0]: primary, q["values"][1]: 1 - primary},
         "default_probability": 0.0, "reason": "Literal engineering probability, not model output."} for q in queries["queries"]]}


class RecoveryEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.fixture = audit_fixture(self.root / "inputs")
        self.a = self.fixture["artifacts"]

    def tearDown(self):
        self.tmp.cleanup()

    def test_checker_retains_all_five_categories_without_filling_or_mutation(self):
        before = copy.deepcopy(self.a)
        report = validate_public_audit_cells(self.a["public_audit_input"], self.a["public_audit_output"])
        self.assertEqual(report["cells"], 350)
        self.assertEqual(set(report["query_entailment_counts"]), set(ENTAILMENTS))
        self.assertFalse(report["missing_cell_filling_performed"])
        self.assertEqual(before, self.a)

    def test_missing_duplicates_enums_and_unknown_citations_fail_closed(self):
        mutations = {
            "missing": lambda out: out["annotations"]["attribute_cells"].pop(),
            "duplicate": lambda out: out["annotations"]["attribute_cells"].__setitem__(1, copy.deepcopy(out["annotations"]["attribute_cells"][0])),
            "unknown_actor": lambda out: out["annotations"]["attribute_cells"][0].update(actor_id="not_a_public_actor"),
            "enum": lambda out: out["annotations"]["attribute_cells"][0].update(query_entailment="probably_correct"),
            "strength": lambda out: out["annotations"]["attribute_cells"][0].update(evidence_strength=.9),
            "confidence": lambda out: out["annotations"]["attribute_cells"][0].update(confidence=.9),
            "citation": lambda out: out["annotations"]["attribute_cells"][0].update(record_ids=["not_a_source"]),
            "relation_citation": lambda out: out["annotations"]["attribute_cells"][0].update(evidence_strength="supported_relational_inference"),
            "coverage": lambda out: out["reviewed_record_ids"].pop(),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                output = copy.deepcopy(self.a["public_audit_output"])
                mutate(output)
                before = copy.deepcopy(output)
                with self.assertRaises(ValueError):
                    validate_public_audit_cells(self.a["public_audit_input"], output)
                self.assertEqual(before, output)

    def test_new_contract_must_have_been_supplied_before_the_audit(self):
        original = copy.deepcopy(self.a["public_audit_input"])
        original["annotation_contract"].pop("identity_resolution_status_values")
        original["audit_input_sha256"] = canonical_hash({k: v for k, v in original.items() if k != "audit_input_sha256"})
        with self.assertRaisesRegex(ValueError, "given to the auditor"):
            validate_public_audit_cells(original, self.a["public_audit_output"])

    def test_join_preserves_truth_even_when_public_candidate_disagrees(self):
        before = copy.deepcopy(self.a)
        joined, fit, receipt = ev.join_public_review(self.a, self.fixture["hashes"], purpose="engineering_fixture")
        self.assertNotEqual(joined["labels"][0]["value"], joined["labels"][0]["independent_public_audit"]["candidate_values"][0])
        self.assertEqual(fit, self.a["source_fit_labels"])
        self.assertEqual(ev._evaluation_truth(self.a["queries"], joined), fit)
        self.assertTrue(all(set(row) == {"query_id", "truth_status", "value"} for row in fit["labels"]))
        self.assertFalse(receipt["truth_changed"])
        self.assertEqual(before, self.a)

    def test_minimal_fit_boundary_rejects_annotation_or_truth_mismatch(self):
        for variant in ("extra_audit", "changed_truth"):
            bad = copy.deepcopy(self.a)
            if variant == "extra_audit":
                bad["source_fit_labels"]["labels"][0]["public_status"] = "supported"
            else:
                bad["source_fit_labels"]["labels"][0]["value"] = self.a["queries"]["queries"][0]["values"][1]
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                ev.join_public_review(bad, self.fixture["hashes"], purpose="engineering_fixture")

    def test_receipt_seal_and_query_chain_cannot_be_rebound(self):
        mutations = {
            "receipt": lambda a: a["public_audit_receipt"].update(extra_annotation="do not loosen exact receipt comparison"),
            "seal": lambda a: a["language_seal"].update(public_support_audit_receipt_sha256="a" * 64),
            "construction": lambda a: a["construction_receipt"].update(model_outcomes_used=True),
            "selection": lambda a: a["target_selection"]["target_actor_ids"].reverse(),
            "audit_output": lambda a: a["public_audit_output"]["annotations"]["attribute_cells"][0].update(reason="Changed after execution receipt"),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                bad = copy.deepcopy(self.a)
                mutate(bad)
                with self.assertRaises(ValueError):
                    ev.join_public_review(bad, self.fixture["hashes"], purpose="engineering_fixture")
        bad_hashes = dict(self.fixture["hashes"], registration="b" * 64)
        with self.assertRaisesRegex(ValueError, "construction chain"):
            ev.join_public_review(self.a, bad_hashes, purpose="engineering_fixture")

    def test_fixture_audit_cannot_be_reclassified_as_actual(self):
        with self.assertRaisesRegex(ValueError, "Fixture audits cannot"):
            ev.join_public_review(self.a, self.fixture["hashes"])

    def test_r1_seal_extensions_are_exact_not_arbitrary_metadata(self):
        # Literal schema fixtures for the original core helper; the actual join
        # rejects engineering execution origin separately. No model was run.
        archive = self.a["archive"]
        common = {"classification": "engineering_fixture", "model": "gpt-6.1-sol", "reasoning_effort": "high",
                  "archive_sha256": archive["archive_sha256"], "input_sha256": "a" * 64, "output_sha256": "b" * 64,
                  "meaning": "Expected configuration strings in a test fixture; not an actual execution receipt."}
        author = {**common, "execution_id": "fixture_author"}
        public = {**common, "execution_id": "fixture_public", "audit_kind": "public_only_support", "status": "passed",
                  "reviewed_record_ids": [r["record_id"] for r in archive["records"]]}
        consistency = {**public, "execution_id": "fixture_consistency", "audit_kind": "latent_consistency"}
        core = ev.make_language_seal(archive, author, consistency, public)
        selection = {"study_id": "relation_residual_recovery_r1", "allocation_id_private": "r1_w01", "phase": "development",
                     "freeze_sha256": "c" * 64, "language_version": "v001", "registration_raw_sha256": "d" * 64}
        seal = {**core, "schema_version": ev.CORPUS_SCHEMA, "corpus_version": ev.CORPUS_VERSION,
                **{k: v for k, v in selection.items() if k != "phase"}, "public_audit_contract_sha256": canonical_hash(public_audit_contract())}
        args = (archive, author, consistency, public)
        self.assertEqual(ev.validate_r1_language_seal(*args, seal, selection, self.a["registration"], "d" * 64), seal)
        for changed in ({**seal, "extra_undocumented_field": True}, {**seal, "schema_version": core["schema_version"]},
                        {**seal, "freeze_sha256": "e" * 64}):
            with self.assertRaisesRegex(ValueError, "exact original core"):
                ev.validate_r1_language_seal(*args, changed, selection, self.a["registration"], "d" * 64)

    def test_missing_audit_is_unavailable_not_unobserved(self):
        report = ev.score_with_independent_audit(self.a["queries"], prediction(self.a["queries"]), self.a["source_evaluation_labels"])
        self.assertFalse(report["independent_public_observability"]["available"])
        self.assertIsNone(report["independent_public_observability"]["strata"])
        scored = ev.score_with_independent_audit(self.a["queries"], prediction(self.a["queries"]), self.fixture["evaluation"])
        strata = scored["independent_public_observability"]["strata"]
        self.assertEqual(set(strata), set(ENTAILMENTS))
        self.assertEqual(sum(s["query_count"] for s in strata.values()), 35)
        self.assertGreater(strata["unresolved"]["query_count"], 0)

    def test_unknown_truth_emissions_and_top1_repairs_are_not_hidden(self):
        labels = copy.deepcopy(self.fixture["evaluation"])
        labels["labels"][2].update(truth_status="missing_label", value=None)
        before = prediction(self.a["queries"])
        after = copy.deepcopy(before)
        # One real repair, one break, one changed answer with unknown truth.
        labels["labels"][0]["value"] = self.a["queries"]["queries"][0]["values"][1]
        for i in (0, 1, 2):
            vals = self.a["queries"]["queries"][i]["values"]
            after["probabilities"][i]["p"] = {vals[0]: .2, vals[1]: .8}
        old = ev.score_with_independent_audit(self.a["queries"], before, labels)
        new = ev.score_with_independent_audit(self.a["queries"], after, labels)
        changes = ev.top1_changes(old, new)
        self.assertEqual(changes["counts"]["repaired"], 1)
        self.assertEqual(changes["counts"]["broken"], 1)
        self.assertEqual(changes["counts"]["missing_truth_changed"], 1)
        self.assertEqual(changes["net_repaired_minus_broken"], 0)
        self.assertEqual(new["policies"][0]["missing_label_named_emissions"], 1)
        self.assertIsNone(new["policies"][0]["named_value_precision"])
        self.assertIsNone(new["policies"][-1]["named_value_precision"])

    def test_failed_join_keeps_original_inputs_and_attempt(self):
        originals = {key: path.read_bytes() for key, path in self.fixture["paths"].items()}
        out = self.root / "failed_join"
        with self.assertRaises(ValueError):
            ev.join_files(self.fixture["paths"], out)
        self.assertTrue((out / "FAILED.json").is_file())
        self.assertFalse((out / "evaluation_labels.json").exists())
        self.assertEqual(originals, {key: path.read_bytes() for key, path in self.fixture["paths"].items()})
        with self.assertRaises(FileExistsError):
            ev.join_files(self.fixture["paths"], out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
