"""Mechanical fixtures only: these tests create no experimental/model results."""

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


MODULE_PATH = Path(__file__).resolve().parents[1] / "pipeline.py"
SPEC = importlib.util.spec_from_file_location("relational_pilot_pipeline", MODULE_PATH)
pipeline = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pipeline)


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="relational_pipeline_unit_")
        self.base = Path(self.temp.name)
        self.public = self.base / "public"
        self.labels = self.base / "mechanical_labels"
        self.protocol = self.base / "protocol.json"
        self.method = self.base / "method.json"
        self.run = self.base / "run"
        self.answers = {}
        for i in range(8):
            cid = "c%02d" % i
            actors = [{"id": "%s_a%02d" % (cid, j), "name": "fixture_%d" % j,
                       "bio": "public_profile_%s_%d" % (cid, j)} for j in range(16)]
            records = [{"id": "%s_r%d" % (cid, j), "author_id": actors[j]["id"],
                        "host_id": actors[j]["id"], "reply_to": None,
                        "date": "2026-01-01T00:00:00Z", "text": "own_text_%s_%d" % (cid, j)}
                       for j in range(4)]
            records.extend([
                {"id": cid + "_remote", "author_id": actors[0]["id"], "host_id": actors[4]["id"],
                 "reply_to": None, "date": "2026-01-02T00:00:00Z", "text": "target_on_other_home_" + cid},
                {"id": cid + "_visitor", "author_id": actors[4]["id"], "host_id": actors[0]["id"],
                 "reply_to": cid + "_r0", "date": "2026-01-02T00:00:00Z", "text": "other_author_on_target_home_" + cid},
            ])
            questions = [{"id": "%s_q%d" % (cid, j), "target_id": actors[j]["id"],
                          "field": ("hometown_province", "attended_school", "residence_city", "employer")[j],
                          "as_of": "2026-01-03", "definition": "mechanical fixture field %d" % j}
                         for j in range(4)]
            answers = [{"question_id": q["id"], "value": "VALUE-" + q["id"],
                        "aliases": ["Alias-" + q["id"]], "mechanism": "fixture_mechanism_%d" % j,
                        "condition": "fixture_condition_%d" % (i % 2),
                        "evidence_ids": [records[j]["id"]], "relation_pairs": [
                            {"source_id": actors[4 + j]["id"], "target_id": actors[j]["id"],
                             "relation": "fixture_relation"}], "notes": "PRIVATE_CANARY_DO_NOT_SHIP"}
                       for j, q in enumerate(questions)]
            self.answers.update({a["question_id"]: a for a in answers})
            dump(self.public / (cid + ".json"), {"circle_id": cid, "actors": actors,
                                                  "records": records, "questions": questions})
            dump(self.labels / (cid + ".json"), {"circle_id": cid, "answers": answers,
                "relation_masks": [{"record_id": cid + "_visitor", "text": "neutral_masked_fixture_" + cid,
                                    "reply_to": None}]})
        dump(self.protocol, {"protocol_id": "unit-test-only-no-model-experiment"})
        dump(self.method, {"method_id": "mechanical-fixture", "shared_instructions": "Fixture instruction.",
                           "stages": {s: {"instructions": s + " fixture instruction."} for s in pipeline.STAGE_ARM}})

    def tearDown(self):
        self.temp.cleanup()

    def prepare(self):
        return pipeline.prepare(self.public, self.labels, self.protocol, self.method, self.run)

    def job(self, batch, stage):
        path = self.run / "reader_jobs" / (batch + "_" + stage + ".json")
        return path, pipeline.read_json(path)

    def prediction(self, question, value=None, confidence=0.6):
        qid = question["id"]
        return {"question_id": qid,
                "value": self.answers[qid]["value"] if value is None else value,
                "confidence": confidence, "source_ids": [qid.replace("_q", "_r")],
                "evidence_kind": "weak", "explanation": "Mechanical test fixture, not a model prediction."}

    def test_private_labels_blocked_and_masks_project_only_public_fields(self):
        manifest = self.prepare()
        self.assertEqual(len(manifest["jobs"]), 10)
        self.assertTrue(manifest["validation"]["warnings"])  # Six records is valid, not silently padded to 72.
        for entry in manifest["jobs"]:
            job = pipeline.read_json(self.run / entry["job"])
            pipeline.assert_reader_safe(job)
            serialized = json.dumps(job, ensure_ascii=False)
            self.assertNotIn("PRIVATE_CANARY", serialized)
            self.assertNotIn("VALUE-c00_q0", serialized)
            self.assertNotIn("fixture_condition", serialized)
            self.assertNotIn("fixture_mechanism", serialized)
        _, masked = self.job("batch01", "masked_direct")
        _, full = self.job("batch01", "full_direct")
        self.assertEqual(len(full["dossiers"]), 4)
        self.assertEqual(json.dumps(full).count("own_text_c00_0"), 1)
        masked_visitor = next(r for r in masked["dossiers"][0]["records"] if r["id"] == "c00_visitor")
        self.assertEqual(masked_visitor["text"], "neutral_masked_fixture_c00")
        self.assertIsNone(masked_visitor["reply_to"])
        self.assertEqual(full["dossiers"][0]["records"][-1]["text"], "other_author_on_target_home_c00")
        path = self.public / "c00.json"
        tainted = pipeline.read_json(path)
        tainted["questions"][0]["condition"] = "must_not_pass"
        dump(path, tainted)
        with self.assertRaisesRegex(pipeline.PipelineError, "forbidden private key"):
            pipeline.validate_dataset(self.public, self.labels)

    def test_alias_exactness_errors_null_coverage_and_independent_citations(self):
        self.prepare()
        entries = []
        for batch in ("batch01", "batch02"):
            job_path, job = self.job(batch, "full_direct")
            predictions = [self.prediction(q) for q in job["questions"]]
            if batch == "batch01":
                alias = self.answers[predictions[0]["question_id"]]["aliases"][0]
                predictions[0]["value"] = " " + "".join(chr(ord(ch) + 0xFEE0) if 33 <= ord(ch) <= 126 else ch for ch in alias) + " "
                predictions[0]["confidence"] = 0.9
                predictions[1].update(value="wrong concrete candidate", confidence=0.9, source_ids=["missing_source"])
                predictions[2].update(value=None, confidence=0, source_ids=[])
                predictions[3].update(value=predictions[3]["value"].lower(), confidence=0.85)
            output_path = self.run / "outputs" / (batch + "_full.json")
            dump(output_path, {"predictions": predictions})
            entries.append({"arm": "full_direct", "batch": batch,
                            "job": str(job_path), "output": str(output_path),
                            "receipt": {"agent_id": "unit-test-fixture-no-model-executed", "model": None,
                                        "job_sha256": pipeline.sha256(job_path),
                                        "output_sha256": pipeline.sha256(output_path)}})
        manifest = self.run / "score_manifest.json"
        dump(manifest, {"runs": entries})
        report = pipeline.score(self.labels, [manifest], self.run / "score.json")
        result = report["arms"]["full_direct"]
        self.assertEqual((result["n"], result["correct"], result["answered_n"]), (32, 29, 31))
        self.assertAlmostEqual(result["answered_coverage"], 31 / 32)
        self.assertAlmostEqual(result["conditional_precision"], 29 / 31)
        self.assertEqual(result["high_confidence_errors_ge_0_8"], 2)
        self.assertAlmostEqual(result["confidence_brier"], (0.01 + 0.81 + 0.7225 + 28 * 0.16) / 31)
        self.assertEqual(result["citation_existence"]["unknown_or_out_of_scope"], 1)
        self.assertTrue(report["inputs_unchanged_during_scoring"])
        self.assertTrue(all(x["ok"] for x in report["freeze_verification_after"].values()))
        partial_manifest = self.run / "partial_manifest.json"
        dump(partial_manifest, {"runs": entries[:1]})
        with self.assertRaisesRegex(pipeline.PipelineError, "all 32 unique"):
            pipeline.score(self.labels, [partial_manifest], self.run / "not_written.json")
        partial = pipeline.score(self.labels, [partial_manifest], self.run / "partial.json", partial=True)
        self.assertEqual(partial["arms"]["full_direct"]["n"], 16)
        duplicate_manifest = self.run / "duplicate_manifest.json"
        dump(duplicate_manifest, {"runs": entries + entries[:1]})
        with self.assertRaisesRegex(pipeline.PipelineError, "Duplicate arm/batch"):
            pipeline.score(self.labels, [duplicate_manifest], self.run / "duplicate_not_written.json")

    def test_s0_scope_keeps_only_self_authored_self_hosted_text_per_question(self):
        self.prepare()
        _, job = self.job("batch01", "s0_direct")
        self.assertEqual((len(job["questions"]), len(job["dossiers"])), (16, 16))
        self.assertTrue(job["observation"]["batch_reader"])
        self.assertFalse(job["observation"]["independent_per_target_sessions"])
        dossiers = {d["id"]: d for d in job["dossiers"]}
        scopes, _ = pipeline.citation_scopes(job)
        for question in job["questions"]:
            dossier = dossiers[question["dossier_id"]]
            target = question["target_id"]
            self.assertEqual([a["id"] for a in dossier["actors"]], [target])
            self.assertEqual(len(dossier["records"]), 1)
            self.assertTrue(all(r["author_id"] == r["host_id"] == target for r in dossier["records"]))
        self.assertNotIn("c00_r1", scopes["c00_q0"])
        self.assertNotIn("c00_remote", scopes["c00_q0"])
        self.assertNotIn("c00_visitor", scopes["c00_q0"])
        self.assertIn("c00_a00", scopes["c00_q0"])

    def test_actual_notes_and_direct_first_draft_are_preserved_in_next_jobs(self):
        self.prepare()
        for source_stage, output_key, attached_key in (("free_stage1", "notes", "stage1_notes"),
                                                       ("relation_stage1", "notes", "stage1_notes"),
                                                       ("full_direct", "predictions", "initial_predictions")):
            job_path, job = self.job("batch01", source_stage)
            if output_key == "notes":
                content = [{"relation": "actual fixture note", "condition": "publicly inferred scope"}] if source_stage == "relation_stage1" else {"public_note": "actual fixture note", "truth": "reader's tentative hypothesis"}
                items = [{"question_id": q["id"], "content": content,
                          "source_ids": [q["id"].replace("_q", "_r")]} for q in job["questions"]]
            else:
                items = [self.prediction(q, value="wrong candidate retained verbatim", confidence=0.2) for q in job["questions"]]
            output = self.run / "outputs" / (source_stage + ".json")
            dump(output, {output_key: items})
            digest_before = pipeline.sha256(output)
            destination = self.run / "reader_jobs" / ("batch01_" + pipeline.NEXT_STAGE[source_stage] + ".json")
            pipeline.next_job(job_path, output, self.method, destination)
            final = pipeline.read_json(destination)
            self.assertEqual(final["questions"], job["questions"])
            self.assertEqual(final["dossiers"], job["dossiers"])
            self.assertEqual(final[attached_key], items)
            self.assertEqual(final["provenance"]["previous_output_sha256"], digest_before)
            self.assertEqual(pipeline.sha256(output), digest_before)
            with self.assertRaisesRegex(pipeline.PipelineError, "overwrite"):
                pipeline.next_job(job_path, output, self.method, destination)

    def test_paired_gain_loss_conservation_and_freeze_change_detection(self):
        left = {"q1": {"correct": True}, "q2": {"correct": False}, "q3": {"correct": True}, "q4": {"correct": True}}
        right = {"q1": {"correct": False}, "q2": {"correct": True}, "q3": {"correct": False}, "q4": {"correct": True}}
        paired = pipeline.paired_comparison(left, right)
        self.assertEqual((paired["gains"], paired["losses"], paired["net_correct"]), (2, 1, 1))
        self.assertEqual(paired["net_correct"], sum(r["correct"] for r in left.values()) - sum(r["correct"] for r in right.values()))
        self.assertEqual(paired["gains"] + paired["losses"] + paired["both_correct"] + paired["both_wrong"], paired["n_paired"])
        self.prepare()
        freeze = self.run / "freeze.json"
        self.assertTrue(pipeline.verify_freeze(freeze)["ok"])
        method = pipeline.read_json(self.method)
        method["shared_instructions"] += " changed after freeze"
        dump(self.method, method)
        changed = pipeline.verify_freeze(freeze)
        self.assertFalse(changed["ok"])
        self.assertTrue(any(x["kind"] == "method" for x in changed["mismatches"]))


if __name__ == "__main__":
    unittest.main()
