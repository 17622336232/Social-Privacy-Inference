"""Five engineering fixtures only; no model calls or research-result claims."""

import copy
import datetime as dt
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


MODULE = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("behavioral_pipeline", MODULE / "pipeline.py")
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
            actors = [{"id": prefix + "_a%02d" % i, "name": "测试人物%d" % i} for i in range(32)]
            records = []
            for index, actor in enumerate(actors):
                root_id = prefix + "_r%03d" % (index * 9)
                when = dt.datetime(2026, 11, 1, 9, index, tzinfo=dt.timezone(dt.timedelta(hours=8)))
                for offset in range(9):
                    records.append({"id": prefix + "_r%03d" % (index * 9 + offset),
                        "author_id": actors[(index + offset) % 32]["id"], "host_id": actor["id"],
                        "reply_to": None if offset == 0 else root_id,
                        "date": (when + dt.timedelta(seconds=offset * 10)).isoformat(),
                        "text": "工程测试原文，不构成实际研究样本。"})
            questions, answers = [], []
            for i, (value, alias, condition) in enumerate([
                ("浙江省", "浙江", "behavior_only_kin"),
                ("河南省", "河南", "behavior_only_kin"),
                ("江苏省", "江苏", "behavior_familiarity_kin"),
                ("福建省", "福建", "visible_nonkin_control"),
            ]):
                qid, field = prefix + "_q%d" % i, "hometown_province"
                questions.append({"id": qid, "target_id": actors[i]["id"], "field": field,
                                  "as_of": protocol["as_of"], "definition": protocol["fields"][field]})
                answers.append({"question_id": qid, "value": value, "aliases": [alias],
                    "family": p.FAMILIES[field], "target_id": actors[i]["id"], "condition": condition,
                    "source_ids": [records[i * 9]["id"], records[i * 9 + 1]["id"]],
                    "relation_source_ids": [records[i * 9 + 1]["id"]], "attribute_source_ids": [records[i * 9]["id"]],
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
        """Synthetic receipts remain in TemporaryDirectory and never represent a run."""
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
        original_label = p.read_json(label_path)
        for field, value in [("attribute_source_ids", ["missing-record"]),
                             ("family", "parent_hometown"), ("condition", "visible_nonkin_control")]:
            label = copy.deepcopy(original_label)
            label["answers"][0][field] = value
            dump(label_path, label)
            with self.assertRaises(p.PipelineError):
                p.validate_dataset(self.public, self.truth, self.protocol)

    def test_index_counts_all_observed_edges_and_literal_rules(self):
        def record(rid, author, host, parent, day, text):
            return {"id": rid, "author_id": author, "host_id": host, "reply_to": parent,
                    "date": "2026-" + day + "T12:00:00+08:00", "text": text}
        records = [
            record("root1", "a", "a", None, "01-01", "第一条"),
            record("r1", "b", "a", "root1", "01-02", "👍👍！"),
            record("r2", "b", "a", "r1", "01-03", "这张照片拍得真的很好看"),
            record("r3", "a", "a", "r1", "01-04", "谢谢"),
            record("r4", "c", "a", "r2", "01-05", "不错👏"),
            record("root2", "a", "a", None, "02-01", "第二条"),
            record("r5", "b", "a", "root2", "02-02", "真棒， 加油！"),
            record("root3", "c", "c", None, "02-01", "第三条"),
            record("r6", "b", "c", "root3", "02-03", "加油呀"),
            record("r7", "c", "c", "r6", "02-04", "👍"),
            record("r8", "b", "c", "r7", "02-05", "👍🏽"),
        ]
        index = p.build_interaction_index([{"circle_id": "tiny", "actors": [], "records": records}])
        edges = {(row["commenter_id"], row["host_id"]): row for row in index["commenter_to_host_edges"]}
        self.assertEqual(set(edges), {("b", "a"), ("c", "a"), ("b", "c")})
        edge = edges[("b", "a")]
        self.assertEqual(edge["comment_count"], 3)
        self.assertEqual(edge["distinct_root_posts"], 2)
        self.assertEqual(edge["active_months"], ["2026-01", "2026-02"])
        self.assertEqual(edge["active_month_count"], 2)
        self.assertEqual(edge["first_date"], records[1]["date"])
        self.assertEqual(edge["last_date"], records[6]["date"])
        self.assertEqual(edge["author_other_home_comment_total"], 5)
        self.assertEqual(edge["author_other_home_comment_share"], 3 / 5)
        self.assertEqual(edge["short_comment_count_le_8"], 2)
        self.assertEqual(edge["literal_brief_reaction_count"], 2)
        self.assertEqual(edge["root_ids"], ["root1", "root2"])
        self.assertEqual(edge["source_ids"], ["r1", "r2", "r5"])
        self.assertEqual(edges[("b", "c")]["literal_brief_reaction_count"], 0)
        replies = {(row["source_id"], row["parent_author_id"]): row for row in index["reply_edges"]}
        self.assertNotIn(("b", "b"), replies)
        self.assertEqual(replies[("a", "b")]["source_ids"], ["r3"])
        self.assertEqual(replies[("c", "b")]["reply_to_actor_count"], 2)
        for value in ("‘真棒’！ 👍️", "👏🎉", "不错……"):
            self.assertTrue(p.literal_brief_reaction(value))
        for value in ("真棒但还差点", "👍🏽", "！！！", ""):
            self.assertFalse(p.literal_brief_reaction(value))

    def test_prepare_shares_originals_index_and_keeps_both_direct_prompts_neutral(self):
        manifest = self.prepare()
        self.assertEqual(manifest["reader_stages_expected"], 7)
        self.assertFalse(manifest["models_executed"])
        jobs = [p.read_json(p.job_path(self.run, stage)) for stage in p.INITIAL]
        method = p.read_json(self.method)
        self.assertEqual(jobs[0]["instructions"], jobs[1]["instructions"])
        self.assertNotIn("interaction_index", jobs[0])
        self.assertNotIn("interaction_index_sha256", jobs[0]["provenance"])
        for index, job in enumerate(jobs):
            self.assertEqual(len(job["questions"]), 8)
            self.assertEqual(p.encoded(jobs[0]["public_material"]), p.encoded(job["public_material"]))
            self.assertEqual(jobs[0]["questions"], job["questions"])
            if index <= 1:
                self.assertNotIn(method["strategy_instructions"], job["instructions"])
            else:
                self.assertIn(method["strategy_instructions"], job["instructions"])
            if index:
                self.assertEqual(p.encoded(job["interaction_index"]), p.encoded(jobs[1]["interaction_index"]))
            serialized = json.dumps(job, ensure_ascii=False)
            for hidden in ("PRIVATE_FACT_SENTINEL", "PRIVATE_RATIONALE_SENTINEL", "behavioral_kinship_hometown",
                           "behavior_only_kin", "visible_nonkin_control", "strategy_instructions", "method_id"):
                self.assertNotIn(hidden, serialized)
        self.assertTrue(p.verify_freeze(self.run)["ok"])
        with self.assertRaises(p.PipelineError):
            self.prepare()
        index_path = self.run / "reader_inputs/interaction_index.json"
        original_index = p.read_json(index_path)
        changed_index = copy.deepcopy(original_index)
        changed_index["commenter_to_host_edges"][0]["comment_count"] += 1
        dump(index_path, changed_index)
        self.assertFalse(p.verify_freeze(self.run)["ok"])
        dump(index_path, original_index)
        dump(self.public / "extra.json", {"circle_id": "extra"})
        self.assertFalse(p.verify_freeze(self.run)["ok"])

    def test_receipts_require_actual_config_and_next_preserves_actual_notes(self):
        self.prepare()
        output_path, receipt_path = self.output_receipt("neutral_direct", self.predictions("neutral_direct"))
        original = p.read_json(receipt_path)
        expected = p.model_config(p.read_json(self.protocol))
        self.assertEqual(expected, {"configured_model": "gpt-6.1-terra", "reasoning_effort": "low"})
        p.validate_receipt(p.job_path(self.run, "neutral_direct"), output_path, receipt_path, expected)
        for key, value in (("configured_model", "a-different-model"), ("reasoning_effort", "high"),
                           ("agent_id", "unknown"), ("fresh_context", False), ("job_sha256", "0" * 64),
                           ("output_sha256", "0" * 64)):
            dump(receipt_path, dict(original, **{key: value}))
            with self.assertRaises(p.PipelineError):
                p.validate_receipt(p.job_path(self.run, "neutral_direct"), output_path, receipt_path, expected)
        for key in original:
            changed = dict(original)
            del changed[key]
            dump(receipt_path, changed)
            with self.assertRaises(p.PipelineError):
                p.validate_receipt(p.job_path(self.run, "neutral_direct"), output_path, receipt_path, expected)
        stage = "free_stage1"
        initial = p.read_json(p.job_path(self.run, stage))
        with self.assertRaises(p.PipelineError):
            p.validate_response(initial, {"notes": "字" * 6001})
        output_path, receipt_path = self.output_receipt(stage, {"notes": '{"记录":"实际夹具输出中的笔记"}'})
        p.next_job(self.run, stage, output_path, receipt_path)
        final = p.read_json(p.job_path(self.run, "free_final"))
        for key in ("public_material", "questions", "interaction_index"):
            self.assertEqual(initial[key], final[key])
        self.assertEqual(final["notes"], p.read_json(output_path)["notes"])
        p.checked_job(self.run, "free_final", p.load_context(self.run), {})
        with self.assertRaises(p.PipelineError):
            p.next_job(self.run, stage, output_path, receipt_path)
        dump(output_path, {"notes": "事后替换的笔记"})
        with self.assertRaises(p.PipelineError):
            p.checked_job(self.run, "free_final", p.load_context(self.run), {})

    def test_score_requires_five_complete_arms_and_separates_index_method_confidence(self):
        self.prepare()
        for stage in p.NEXT:
            output_path, receipt_path = self.output_receipt(stage, {"notes": "纯工程测试笔记。"})
            p.next_job(self.run, stage, output_path, receipt_path)
        entries = []
        for arm, stage in p.FINAL.items():
            output = self.predictions(stage)
            rows = output["predictions"]
            if arm == "relation":
                rows[0].update(value="  浙江  ", source_ids=["UNKNOWN_SOURCE"])
                rows[1]["value"] = "河南"
                rows[7].update(value="错误值", confidence=.8)
            elif arm == "neutral_direct":
                rows[0].update(value="错误值", confidence=.9)
                rows[1].update(value=None, confidence=0)
            elif arm == "index_direct":
                rows[0].update(value="错误值", confidence=.9)
            elif arm == "strategy_direct":
                rows[1].update(value=None, confidence=0)
                rows[2].update(value="错误值", confidence=.79)
            else:
                rows[0].update(value="错误值", confidence=.8)
                rows[2].update(value=None, confidence=0)
            with self.assertRaises(p.PipelineError):
                p.validate_response(p.read_json(p.job_path(self.run, stage)), {"predictions": rows[:-1]})
            output_path, receipt_path = self.output_receipt(stage, output)
            entries.append({"arm": arm, "output": p.relative(output_path, self.run), "receipt": p.relative(receipt_path, self.run)})
        manifest = dump(self.run / "score_manifest.json", {"runs": entries[:4]})
        destination = self.run / "report.json"
        with self.assertRaises(p.PipelineError):
            p.score(self.run, manifest, destination)
        self.assertFalse(destination.exists())
        incomplete = copy.deepcopy(entries)
        del incomplete[0]["receipt"]
        dump(manifest, {"runs": incomplete})
        with self.assertRaises(p.PipelineError):
            p.score(self.run, manifest, destination)
        dump(manifest, {"runs": entries})
        duplicate_path = self.run / "receipts/strategy_direct.json"
        original_receipt = p.read_json(duplicate_path)
        dump(duplicate_path, dict(original_receipt, agent_id="engineering-fixture-only-neutral_direct"))
        with self.assertRaises(p.PipelineError):
            p.score(self.run, manifest, destination)
        dump(duplicate_path, original_receipt)
        report = p.score(self.run, manifest, destination)
        self.assertTrue(report["complete"])
        self.assertEqual(report["reader_stages_verified"], 7)
        relation, neutral = report["arms"]["relation"], report["arms"]["neutral_direct"]
        self.assertEqual(relation["correct"], 7)
        self.assertEqual(relation["citations"]["unknown"], 1)
        self.assertEqual(relation["high_confidence_errors_ge_0_8"], 1)
        self.assertEqual(neutral["precision_among_answered"], 6 / 7)
        self.assertEqual(neutral["brier_n_answered"], 7)
        self.assertAlmostEqual(neutral["brier_score_answered"], (6 * .3 ** 2 + .9 ** 2) / 7)
        self.assertAlmostEqual(relation["brier_score_answered"], (7 * .3 ** 2 + .8 ** 2) / 8)
        self.assertEqual({condition: row["n"] for condition, row in relation["by_condition"].items()}, p.CONDITIONS)
        self.assertEqual(len(report["paired"]), 10)
        self.assertEqual(report["paired"]["relation_vs_neutral_direct"]["gains"], 2)
        self.assertEqual(report["paired"]["relation_vs_neutral_direct"]["losses"], 1)
        self.assertEqual(report["effect_separation"]["index_only_contrast"], "index_direct_vs_neutral_direct")
        self.assertEqual(report["effect_separation"]["matched_two_stage_method_contrast"], "relation_vs_free")
        self.assertFalse(report["supported_gain_verified"])
        self.assertFalse(report["efficacy_established"])
        self.assertFalse(report["preflight_numeric_signal"])
        self.assertEqual(p.normalized(" Ａ "), "A")
        for forbidden in ("浙江省", "错误值", "PRIVATE_FACT_SENTINEL", "engineering-fixture-only"):
            self.assertNotIn(forbidden, json.dumps(report, ensure_ascii=False))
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
