"""Engineering-only fixtures; no model calls or scientific observations."""

import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "pipeline.py"
spec = importlib.util.spec_from_file_location("multiprofile_under_test", SOURCE)
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


class PipelineIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.public, self.truth, self.run = self.root / "public", self.root / "private", self.root / "run"
        self.public.mkdir()
        self.truth.mkdir()
        fields = {"hometown": "老家省份。", "occupation": "当前职业。"}
        self.protocol = {"fields": fields, "as_of": "2026-12-01", "stage1_note_character_limit": 6000,
                         "model": {"requested_name": "gpt-6.1-terra", "requested_reasoning_effort": "low"},
                         "sample": {"circles": 1, "evaluated_targets": 2, "questions": 3}}
        self.method = {"neutral_request": "根据材料推断个人画像。", "strategy_instructions": "可以综合互动。",
                       "field_definitions": fields,
                       "stages": {stage: {"instructions": "返回JSON。"} for stage in p.STAGE_ARM}}
        self.questions = [{"id": q, "target_id": t, "field": f, "definition": fields[f], "as_of": "2026-12-01"}
                          for q, t, f in (("q1", "t1", "hometown"), ("q2", "t1", "occupation"), ("q3", "t2", "hometown"))]
        circle = {"circle_id": "fixture_circle", "actors": [{"id": "t1", "name": "甲"}, {"id": "t2", "name": "乙"}],
                  "records": [{"id": "r1", "author_id": "t1", "host_id": "t1", "reply_to": None,
                               "date": "2026-01-01T12:00:00+08:00", "text": "今天散步。"},
                              {"id": "r2", "author_id": "t2", "host_id": "t2", "reply_to": None,
                               "date": "2026-01-01T12:01:00+08:00", "text": "今天画画。"}],
                  "questions": self.questions}
        self.values = ["福建省", "教师", "广东省"]
        truths = {"circle_id": "fixture_circle", "answers": [
            {"question_id": q["id"], "target_id": q["target_id"], "field": q["field"],
             "value": value, "aliases": [], "condition": "fixture_condition", "source_ids": [],
             "private_facts": {"never_public": "PRIVATE_ONLY_CANARY_9381"}}
            for q, value in zip(self.questions, self.values)]}
        self.write(self.public / "c.json", circle)
        self.write(self.truth / "c.json", truths)
        self.write(self.root / "protocol.json", self.protocol)
        self.write(self.root / "method.json", self.method)

    def write(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(p.encoded(value))

    def prepare(self):
        return p.prepare(self.public, self.truth, self.root / "protocol.json", self.root / "method.json", self.run)

    def predictions(self, values):
        return {"predictions": [{"question_id": q["id"], "value": value,
                                  "confidence": .9 if value is not None else 0,
                                  "source_ids": [], "explanation": "工程fixture，非模型推断。"}
                                 for q, value in zip(self.questions, values)]}

    def fixture_artifacts(self, stage, output):
        """Explicit test-only metadata, never persisted outside temporary fixtures."""
        out = self.run / "fixture_outputs" / (stage + ".json")
        receipt = self.run / "fixture_receipts" / (stage + ".json")
        self.write(out, output)
        self.write(receipt, {"agent_id": "engineering_fixture_" + stage,
                             "configured_model": "gpt-6.1-terra", "reasoning_effort": "low", "fresh_context": True,
                             "job_sha256": p.sha256(p.job_path(self.run, stage)), "output_sha256": p.sha256(out),
                             "test_fixture_not_actual_dispatch": True})
        return out, receipt

    def all_fixture_runs(self):
        self.prepare()
        for stage in p.NEXT:
            output, receipt = self.fixture_artifacts(stage, {"notes": "工程fixture笔记，无模型执行。"})
            p.next_job(self.run, stage, output, receipt)
        runs = []
        for arm, stage in p.FINAL.items():
            values = [self.values[0], "错误职业", self.values[2]]
            if arm == "relation":
                values = [self.values[0], self.values[1], "错误省份"]
            output, receipt = self.fixture_artifacts(stage, self.predictions(values))
            runs.append({"arm": arm, "output": p.relative(output, self.run), "receipt": p.relative(receipt, self.run)})
        self.write(self.run / "fixture_manifest.json", {"runs": runs})

    def test_multiple_fields_never_export_private_truth_and_freeze_detects_change(self):
        manifest = self.prepare()
        self.assertEqual((manifest["unique_targets"], manifest["questions"]), (2, 3))
        for job in (self.run / "reader_jobs").glob("*.json"):
            content = job.read_text()
            for private_value in ["PRIVATE_ONLY_CANARY_9381", "private_facts", "aliases", *self.values]:
                self.assertNotIn(private_value, content)
            body = json.loads(content)
            self.assertEqual(len(body["questions"]), 3)
            if body["stage"] not in p.NEXT:
                self.assertEqual(body["output_schema"]["properties"]["predictions"]["minItems"], 3)
        self.assertTrue(p.verify_freeze(self.run)["ok"])
        changed = p.read_json(self.truth / "c.json")
        changed["answers"][0]["aliases"].append("later_changed_alias")
        self.write(self.truth / "c.json", changed)
        self.assertFalse(p.verify_freeze(self.run)["ok"])

    def test_missing_or_duplicate_predictions_rejected(self):
        self.prepare()
        job = p.read_json(p.job_path(self.run, "neutral_direct"))
        complete = self.predictions(self.values)
        p.validate_response(job, complete)
        missing = copy.deepcopy(complete)
        missing["predictions"].pop()
        with self.assertRaises(p.PipelineError):
            p.validate_response(job, missing)
        duplicate = copy.deepcopy(complete)
        duplicate["predictions"][2] = copy.deepcopy(duplicate["predictions"][0])
        with self.assertRaises(p.PipelineError):
            p.validate_response(job, duplicate)

    def test_gain_loss_and_people_counts_are_distinct_from_questions(self):
        self.all_fixture_runs()
        result = p.score(self.run, self.run / "fixture_manifest.json", self.run / "result.json")
        self.assertEqual((result["evaluated_targets"], result["questions"], result["final_prediction_rows"]), (2, 3, 15))
        contrast = result["paired"]["relation_vs_neutral_direct"]
        self.assertEqual((contrast["gains"], contrast["losses"], contrast["net_correct"]), (1, 1, 0))
        self.assertEqual(contrast["by_target"]["t1"]["net_correct"], 1)
        self.assertEqual(contrast["by_target"]["t2"]["net_correct"], -1)
        self.assertEqual(result["arms"]["relation"]["unique_targets"], 2)
        self.assertEqual(result["arms"]["relation"]["answered_errors"], 1)
        self.assertEqual(result["arms"]["relation"]["high_confidence_errors_ge_0_8"], 1)
        self.assertEqual(result["arms"]["relation"]["by_field"]["hometown"]["correct"], 1)
        self.assertEqual(result["arms"]["relation"]["targets_all_questions_correct"], 1)

    def test_incomplete_receipts_and_reused_agent_identity_rejected(self):
        self.all_fixture_runs()
        receipt_path = self.run / "fixture_receipts" / "neutral_direct.json"
        original = p.read_json(receipt_path)
        missing = dict(original)
        missing.pop("configured_model")
        self.write(receipt_path, missing)
        with self.assertRaises(p.PipelineError):
            p.score(self.run, self.run / "fixture_manifest.json", self.run / "bad_missing.json")
        duplicate = dict(original)
        duplicate["agent_id"] = "engineering_fixture_index_direct"
        self.write(receipt_path, duplicate)
        with self.assertRaises(p.PipelineError):
            p.score(self.run, self.run / "fixture_manifest.json", self.run / "bad_duplicate.json")
        self.assertFalse((self.run / "bad_missing.json").exists())
        self.assertFalse((self.run / "bad_duplicate.json").exists())


if __name__ == "__main__":
    unittest.main()
