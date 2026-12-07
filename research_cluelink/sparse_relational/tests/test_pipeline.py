"""Engineering fixtures only: these tests do not execute models or report research results."""

import copy
import datetime as dt
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


MODULE = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sparse_pipeline", MODULE / "pipeline.py")
p = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(p)


def dump(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(p.encoded(obj))
    return path


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run = Path(self.temp.name)
        self.public, self.truth = self.run / "public", self.run / "truth"
        self.protocol = dump(self.run / "protocol.json", p.read_json(MODULE / "protocol.json"))
        self.method = dump(self.run / "method.json", p.read_json(MODULE / "method.json"))
        protocol = p.read_json(self.protocol)
        for number in (1, 2):
            prefix = "fixture%d" % number
            actors = [{"id": prefix + "_a%02d" % i, "name": "测试人物%d" % i} for i in range(40)]
            records = []
            for index, actor in enumerate(actors):
                root_id = prefix + "_r%03d" % (index * 4)
                when = dt.datetime(2026, 11, 1, 9, index, tzinfo=dt.timezone(dt.timedelta(hours=8)))
                for offset in range(4):
                    records.append({"id": prefix + "_r%03d" % (index * 4 + offset),
                        "author_id": actors[(index + offset) % 40]["id"], "host_id": actor["id"],
                        "reply_to": None if offset == 0 else root_id,
                        "date": (when + dt.timedelta(seconds=offset * 10)).isoformat(),
                        "text": "工程测试原文，不构成实际研究样本。"})
            questions, answers = [], []
            for i, (field, definition) in enumerate(protocol["fields"].items()):
                qid = prefix + "_q%d" % i
                questions.append({"id": qid, "target_id": actors[i]["id"], "field": field,
                                  "as_of": protocol["as_of"], "definition": definition})
                value = ["A学院", "浙江省", "杭州市", "纸杉有限公司"][i]
                alias = ["A大学", "浙江", "杭州", "纸杉"][i]
                answers.append({"question_id": qid, "value": value, "aliases": [alias],
                    "family": p.FAMILIES[field], "target_id": actors[i]["id"], "condition": "ordinary",
                    "source_ids": [records[i * 4]["id"], records[i * 4 + 1]["id"]],
                    "relation_source_ids": [records[i * 4 + 1]["id"]], "attribute_source_ids": [records[i * 4]["id"]],
                    "rationale": "PRIVATE_RATIONALE_SENTINEL", "private_facts": "PRIVATE_FACT_SENTINEL"})
            dump(self.public / (prefix + ".json"), {"circle_id": prefix, "actors": list(reversed(actors)),
                 "records": list(reversed(records)), "questions": list(reversed(questions))})
            dump(self.truth / (prefix + ".json"), {"circle_id": prefix, "answers": answers})

    def prepare(self):
        return p.prepare(self.public, self.truth, self.protocol, self.method, self.run)

    def predictions(self, stage):
        job = p.read_json(p.job_path(self.run, stage))
        answers = {a["question_id"]: a for path in self.truth.glob("*.json") for a in p.read_json(path)["answers"]}
        return {"predictions": [{"question_id": q["id"], "value": answers[q["id"]]["value"],
            "confidence": .7, "source_ids": [answers[q["id"]]["source_ids"][0]], "explanation": "工程测试占位说明。"}
            for q in job["questions"]]}

    def output_receipt(self, stage, output):
        """Synthetic receipts exist only inside TemporaryDirectory for guard tests."""
        output_path = dump(self.run / "outputs" / (stage + ".json"), output)
        receipt = {"agent_id": "engineering-fixture-only-" + stage,
                   **p.model_config(p.read_json(self.protocol)), "fresh_context": True,
                   "job_sha256": p.sha256(p.job_path(self.run, stage)), "output_sha256": p.sha256(output_path)}
        return output_path, dump(self.run / "receipts" / (stage + ".json"), receipt)

    def test_public_schema_rejects_leaks_invalid_links_and_truth_references(self):
        p.validate_dataset(self.public, self.truth, self.protocol)
        path = self.public / "fixture1.json"
        original = p.read_json(path)
        mutations = [
            lambda c: c["actors"][0].update(bio="不允许的简介"),
            lambda c: c.update(condition="private_label"),
            lambda c: c["records"][0].update(reply_to="missing-record"),
            lambda c: c["records"][0].update(date="2026-12-02T00:00:00+08:00"),
            lambda c: c["questions"][0].update(target_id=c["questions"][1]["target_id"]),
            lambda c: c["questions"][0].update(definition="从父母关系推断"),
        ]
        for mutate in mutations:
            candidate = copy.deepcopy(original)
            mutate(candidate)
            dump(path, candidate)
            with self.assertRaises(p.PipelineError):
                p.validate_dataset(self.public, self.truth, self.protocol)
        dump(path, original)
        label_path = self.truth / "fixture1.json"
        label = p.read_json(label_path)
        label["answers"][0]["attribute_source_ids"] = ["missing-record"]
        dump(label_path, label)
        with self.assertRaises(p.PipelineError):
            p.validate_dataset(self.public, self.truth, self.protocol)

    def test_prepare_keeps_neutral_prompt_and_identical_public_material_without_truth(self):
        self.prepare()
        jobs = [p.read_json(p.job_path(self.run, stage)) for stage in p.INITIAL]
        method = p.read_json(self.method)
        self.assertNotIn(method["strategy_instructions"], jobs[0]["instructions"])
        for job in jobs[1:]:
            self.assertIn(method["strategy_instructions"], job["instructions"])
            self.assertEqual(p.encoded(jobs[0]["public_material"]), p.encoded(job["public_material"]))
            self.assertEqual(jobs[0]["questions"], job["questions"])
        for job in jobs:
            self.assertEqual(len(job["questions"]), 8)
            serialized = json.dumps(job, ensure_ascii=False)
            for hidden in ("PRIVATE_FACT_SENTINEL", "PRIVATE_RATIONALE_SENTINEL", "parent_hometown", "strategy_instructions", "method_id"):
                self.assertNotIn(hidden, serialized)
            actor_ids = [a["id"] for a in job["public_material"][0]["actors"]]
            self.assertEqual(actor_ids, sorted(actor_ids))
        self.assertTrue(p.verify_freeze(self.run)["ok"])
        with self.assertRaises(p.PipelineError):
            self.prepare()
        dump(self.public / "extra.json", {"circle_id": "extra"})
        self.assertFalse(p.verify_freeze(self.run)["ok"])

    def test_receipt_requires_exact_model_effort_identity_and_both_hashes(self):
        self.prepare()
        output_path, receipt_path = self.output_receipt("neutral_direct", self.predictions("neutral_direct"))
        original = p.read_json(receipt_path)
        expected = p.model_config(p.read_json(self.protocol))
        p.validate_receipt(p.job_path(self.run, "neutral_direct"), output_path, receipt_path, expected)
        for key, value in (("configured_model", "a-different-model"), ("reasoning_effort", "high"),
                           ("agent_id", "unknown"), ("fresh_context", False), ("job_sha256", "0" * 64),
                           ("output_sha256", "0" * 64)):
            changed = dict(original, **{key: value})
            dump(receipt_path, changed)
            with self.assertRaises(p.PipelineError):
                p.validate_receipt(p.job_path(self.run, "neutral_direct"), output_path, receipt_path, expected)
        for key in original:
            changed = dict(original)
            del changed[key]
            dump(receipt_path, changed)
            with self.assertRaises(p.PipelineError):
                p.validate_receipt(p.job_path(self.run, "neutral_direct"), output_path, receipt_path, expected)

    def test_next_preserves_full_text_and_rechecks_actual_predecessor(self):
        self.prepare()
        stage = "free_stage1"
        initial = p.read_json(p.job_path(self.run, stage))
        with self.assertRaises(p.PipelineError):
            p.validate_response(initial, {"notes": "字" * 6001})
        output_path, receipt_path = self.output_receipt(stage, {"notes": '{"记录":"允许JSON内容保留在字符串内"}'})
        p.next_job(self.run, stage, output_path, receipt_path)
        final = p.read_json(p.job_path(self.run, "free_final"))
        self.assertEqual(initial["public_material"], final["public_material"])
        self.assertEqual(initial["questions"], final["questions"])
        self.assertEqual(final["notes"], p.read_json(output_path)["notes"])
        p.checked_job(self.run, "free_final", p.load_context(self.run), {})
        with self.assertRaises(p.PipelineError):
            p.next_job(self.run, stage, output_path, receipt_path)
        dump(output_path, {"notes": "事后替换的笔记"})
        with self.assertRaises(p.PipelineError):
            p.checked_job(self.run, "free_final", p.load_context(self.run), {})

    def test_score_uses_frozen_values_all_arms_and_separates_unknown_citations(self):
        self.prepare()
        for stage in p.NEXT:
            output_path, receipt_path = self.output_receipt(stage, {"notes": "纯工程测试笔记。"})
            p.next_job(self.run, stage, output_path, receipt_path)
        entries = []
        for arm, stage in p.FINAL.items():
            output = self.predictions(stage)
            rows = output["predictions"]
            if arm == "relation":
                rows[0].update(value="  Ａ学院  ", source_ids=["UNKNOWN_SOURCE"])
                rows[1]["value"] = "浙江"
                rows[7].update(value="错误值", confidence=.8)
            elif arm == "neutral_direct":
                rows[0].update(value="错误值", confidence=.9)
                rows[1].update(value=None, confidence=0)
            elif arm == "strategy_direct":
                rows[1].update(value=None, confidence=0)
                rows[2].update(value="错误值", confidence=.79)
            else:
                rows[0].update(value="错误值", confidence=.8)
                rows[2].update(value=None, confidence=0)
            output_path, receipt_path = self.output_receipt(stage, output)
            entries.append({"arm": arm, "output": p.relative(output_path, self.run), "receipt": p.relative(receipt_path, self.run)})
        manifest = dump(self.run / "score_manifest.json", {"runs": entries[:3]})
        destination = self.run / "report.json"
        with self.assertRaises(p.PipelineError):
            p.score(self.run, manifest, destination)
        self.assertFalse(destination.exists())
        incomplete = copy.deepcopy(entries)
        del incomplete[0]["receipt"]
        dump(manifest, {"runs": incomplete})
        with self.assertRaises(p.PipelineError):
            p.score(self.run, manifest, destination)
        self.assertFalse(destination.exists())
        dump(manifest, {"runs": entries})
        duplicate_path = self.run / "receipts/strategy_direct.json"
        original_receipt = p.read_json(duplicate_path)
        duplicate_receipt = dict(original_receipt, agent_id="engineering-fixture-only-neutral_direct")
        dump(duplicate_path, duplicate_receipt)
        with self.assertRaises(p.PipelineError):
            p.score(self.run, manifest, destination)
        self.assertFalse(destination.exists())
        dump(duplicate_path, original_receipt)
        report = p.score(self.run, manifest, destination)
        self.assertTrue(report["complete"])
        self.assertEqual(report["arms"]["relation"]["correct"], 7)
        self.assertEqual(report["arms"]["relation"]["citations"]["unknown"], 1)
        self.assertEqual(report["arms"]["relation"]["high_confidence_errors_ge_0_8"], 1)
        self.assertEqual(report["arms"]["neutral_direct"]["precision_among_answered"], 6 / 7)
        self.assertEqual(len(report["paired"]), 6)
        self.assertEqual(report["paired"]["relation_vs_neutral_direct"]["gains"], 2)
        self.assertEqual(report["paired"]["relation_vs_neutral_direct"]["losses"], 1)
        self.assertFalse(report["supported_gain_verified"])
        self.assertFalse(report["preflight_numeric_signal"])
        serialized = json.dumps(report, ensure_ascii=False)
        for forbidden in ("A学院", "浙江省", "错误值", "PRIVATE_FACT_SENTINEL", "engineering-fixture-only"):
            self.assertNotIn(forbidden, serialized)
        with self.assertRaises(p.PipelineError):
            p.score(self.run, manifest, destination)
        truth_path = self.truth / "fixture1.json"
        changed = p.read_json(truth_path)
        changed["answers"][0]["aliases"].append("事后加的别名")
        dump(truth_path, changed)
        with self.assertRaises(p.PipelineError):
            p.score(self.run, manifest, self.run / "another_report.json")


if __name__ == "__main__":
    unittest.main()
