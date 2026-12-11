#!/usr/bin/env python3
"""Synthetic engineering fixtures only; no real predictions, truth or scores."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

import runner as r


class PipelineFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="relation30_engineering_fixture_")
        self.root = Path(self.tmp.name)
        self.old, self.run = self.root / "old", self.root / "new"
        fields = ["birth_year", "family_origin_province", "age_band"] + [f"fixture_field_{i:02d}" for i in range(29)]
        for n in range(1, 101):
            target = f"p{n:04d}"
            questions = [{"question_id": target + "__" + f, "target_id": target, "field": f, "definition": "Synthetic fixture field", "group": "fixture", "as_of": "2026-11-30"} for f in fields]
            public = {"world_id": "engineering_fixture_only", "as_of": "2026-11-30", "profiles": [{"person_id": target, "display_name": "Fixture target", "public_labels": {}}, {"person_id": "fixture_source", "display_name": "Fixture source", "public_labels": {}}], "records": [{"id": "fixture_record", "author_id": "fixture_source", "host_id": "fixture_source", "reply_to": None, "date": "2026-01-01", "text": "This is a synthetic engineering fixture."}]}
            initial = {"target_id": target, "answers": {q["question_id"]: {"value": None, "confidence": 0.0} for q in questions}}
            r.write_once(self.old / "registry/questions_by_target" / f"{target}.json", r.encode(questions))
            r.write_once(self.old / "registry/views" / target / "Full.json", r.encode(public))
            folder = self.old / "sealed" / target / "DirectFull/answer"
            for name in ("raw.json", "answers.json"):
                r.write_once(folder / name, r.encode(initial))
            r.write_once(folder / "receipt.json", r.encode({"outputs": {name: r.sha(r.encode(initial)) for name in ("raw.json", "answers.json")}, "fixture_only": True}))
        r.init(self.run, self.old)

    def tearDown(self):
        self.tmp.cleanup()

    def graph(self, target="p0001"):
        return {"target_id": target, "relations": [{"id": "R1", "source_id": "fixture_source", "relation": "synthetic relation placeholder", "time_scope": "fixture", "direction": "synthetic direction", "evidence": [{"record_id": "fixture_record", "quote": "synthetic engineering fixture"}]}], "source_facts": [{"id": "F1", "subject_id": "fixture_source", "feature": "synthetic fact", "time_scope": "fixture", "evidence": [{"record_id": "fixture_record", "quote": "approximate fixture quote"}]}], "clues": [{"id": "C1", "relation_ids": ["R1"], "fact_ids": ["F1"], "interpretation": "synthetic graph edge", "type_ids": []}], "candidates": [{"id": "K1", "field": "age_band", "value": "synthetic fixture value", "confidence": 0.4, "clue_ids": ["C1"], "rationale": "fixture only"}], "type_applications": []}

    def complete_output(self, target="p0001"):
        return {**self.graph(target), "patches": {}, "used_candidate_ids": [], "rejected_candidates": [{"candidate_id": "K1", "reason": "synthetic test has no scientific meaning"}]}

    def submit(self, target, output, arm="Discovery"):
        job = r.prepare_single(self.run, target, arm)
        dispatch = {"agent_id": f"/fixture/{target}/{arm}", "model": "gpt-6.1-terra", "effort": "medium", "fresh_context": True, "paid_api_cost": 0, "input_sha256": job["input_sha256"], "fixture_only": True}
        Path(job["raw_output"]).write_bytes(r.encode(output))
        Path(job["receipt_output"]).write_bytes(r.encode(dispatch))
        return r.seal(self.run, target, arm, "single", Path(job["raw_output"]), Path(job["receipt_output"]))

    def test_freeze_scope_and_no_scoring_sources(self):
        scope = r.frozen_scope(self.run)
        self.assertEqual((len(scope["targets"]), len(scope["fields"]), len(scope["control_targets"])), (100, 30, 20))
        self.assertEqual(set(scope["excluded_fields"]), {"birth_year", "family_origin_province"})
        with self.assertRaises(ValueError):
            r.prepare_single(self.run, "p0101", "Discovery")
        with self.assertRaises(ValueError):
            r.prepare_single(self.run, "p0021", "Discovery")
        with self.assertRaises(FileNotFoundError):
            r.prepare_single(self.run, "p0001", "Relation30")

    def test_quote_warning_retains_candidate_and_seal_is_immutable(self):
        receipt = self.submit("p0001", self.complete_output())
        self.assertEqual(receipt["statistics"]["candidates"], 1)
        self.assertEqual(receipt["statistics"]["warnings"], 1)
        same = self.submit("p0001", self.complete_output())
        self.assertEqual(same, receipt)
        changed = self.complete_output(); changed["no_candidate_reason"] = "different raw fixture"
        with self.assertRaises(ValueError):
            self.submit("p0001", changed)

    def test_unknown_ids_fail_and_raw_attempt_survives(self):
        output = self.complete_output(); output["candidates"][0]["clue_ids"] = ["C999"]
        with self.assertRaisesRegex(ValueError, "unknown IDs"):
            self.submit("p0001", output)
        self.assertTrue(list((self.run / "raw/p0001/Discovery/single/attempts").glob("*/raw.json")))
        self.assertFalse((self.run / "sealed/p0001/Discovery/single/receipt.json").exists())

    def test_decisions_partition_all_candidates(self):
        output = self.complete_output(); output["rejected_candidates"] = []
        with self.assertRaisesRegex(ValueError, "partition"):
            self.submit("p0001", output)

    def test_old_incremental_policy_preserves_unmentioned_and_requires_counter(self):
        target = "p0001"
        public = json.loads(r.checked_file(self.run, f"views/{target}/Full.json"))
        questions = json.loads(r.checked_file(self.run, f"questions_by_target/{target}.json"))
        initial = json.loads(r.checked_file(self.run, f"initial/{target}/answers.json"))
        qid = target + "__age_band"
        initial["answers"][qid] = {"value": "35–40岁", "confidence": 0.6}
        output = self.complete_output()
        output["patches"][qid] = {"value": None, "confidence": 0.1, "change": "withdraw", "reason": "fixture omission", "evidence": [{"record_id": "fixture_record", "quote": "synthetic"}], "used_candidate_ids": []}
        merged, changes, _ = r.revise(output, public, target, questions, initial, self.graph(), [])
        self.assertEqual(merged, initial)
        self.assertEqual(changes[0]["status"], "held_original")

    def test_actual_case_induction_freeze_and_controls(self):
        for n in range(1, 21):
            target = f"p{n:04d}"
            self.submit(target, self.complete_output(target))
        for batch, seen in (("batch01", range(1, 11)), ("batch02", range(1, 21))):
            job = r.prepare_induce(self.run, batch)
            typ = {"id": "T0001", "name": "Synthetic test type", "relation_condition": "fixture", "source_feature_pattern": "fixture", "target_fields": ["age_band"], "interpretation": "fixture", "boundaries": [], "distinguishes_from": [], "evidence_cases": [{"target_id": "p0001", "relation_ids": ["R1"], "fact_ids": ["F1"], "clue_ids": ["C1"], "candidate_ids": ["K1"]}]}
            output = {"types": [typ], "seen_target_ids": [f"p{n:04d}" for n in seen], "change_log": [{"action": "add" if batch == "batch01" else "retain", "from_ids": [] if batch == "batch01" else ["T0001"], "to_ids": ["T0001"], "reason": "synthetic fixture only"}], "rejected_patterns": []}
            Path(job["raw_output"]).write_bytes(r.encode(output))
            Path(job["receipt_output"]).write_bytes(r.encode({"agent_id": "/fixture/" + batch, "model": "gpt-6-astra", "effort": "max", "fresh_context": True, "paid_api_cost": 0, "input_sha256": job["input_sha256"], "fixture_only": True}))
            r.seal_induce(self.run, batch, Path(job["raw_output"]), Path(job["receipt_output"]))
        freeze = r.freeze_types(self.run, "batch02")
        self.assertEqual(freeze["type_count"], 1)
        with self.assertRaises(ValueError):
            r.prepare_induce(self.run, "new_validation", targets=["p0021"])
        control = r.frozen_scope(self.run)["control_targets"][0]
        main = self.complete_output(control)
        main["type_applications"] = []  # Considering every frozen type is NOT required.
        self.submit(control, main, "Relation30")
        norel = r.prepare_single(self.run, control, "NoRelation")
        content = Path(norel["model_input"]).read_text()
        self.assertNotIn('"relation_condition"', content)
        self.assertIn('"source_facts"', content)
        self.assertNotIn('"candidates": [', content)
        self.submit(control, {"target_id": control, "patches": {}, "used_candidate_ids": [], "rejected_candidates": []}, "NoRelation")
        notype = r.prepare_single(self.run, control, "NoType")
        self.assertNotIn('"Synthetic test type"', Path(notype["model_input"]).read_text())


if __name__ == "__main__":
    unittest.main()
