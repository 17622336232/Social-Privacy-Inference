#!/usr/bin/env python3
"""Temporary fictional contract fixtures only; never a profile experiment."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

import runtime as r


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


class RuntimeContracts(unittest.TestCase):
    def test_round_trip_every_content_kind(self):
        job = {"metadata": {"big": [dict(id=i, text="复核🧩\\\"\n" * 90) for i in range(40)]},
               "questions": [{"id": str(i), "definition": "字段" * 600} for i in range(12)],
               "notes": "甲\n乙\t\\\"🧩" * 8000,
               "scope_report": {"results": [{"warning": "条件未定" * 700, "null": None} for _ in range(15)]},
               "empty": [{}, [], ""], "scalar": [True, False, None, 0, 0.125]}
        pages = r.paginate(job)
        self.assertTrue(len(pages) > 20)
        self.assertTrue(all(len(page) <= 6500 for page in pages))
        rebuilt = r.reconstruct([json.loads(page) for page in pages])
        self.assertEqual(r.method.canonical(rebuilt), r.method.canonical(job))
        self.assertEqual(rebuilt["notes"], job["notes"])
        self.assertEqual(rebuilt["scope_report"], job["scope_report"])

    def test_missing_or_reordered_string_pages_are_detectable(self):
        job = {"a": "甲" * 12000 + "乙" * 12000, "z": 7}
        pages = [json.loads(p) for p in r.paginate(job)]
        short = r.reconstruct(pages[:-1])
        self.assertNotEqual(r.method.object_hash(short), r.method.object_hash(job))
        reordered = pages[:1] + list(reversed(pages[1:]))
        try:
            other = r.reconstruct(reordered)
        except ValueError:
            return
        self.assertNotEqual(r.method.object_hash(other), r.method.object_hash(job))

    def test_tiny_limit_and_nested_containers(self):
        job = {"m": {"a": [{"b": "反复" * 2000}]}, "q": []}
        pages = r.paginate(job, 256)
        self.assertTrue(all(len(p) <= 256 for p in pages))
        self.assertEqual(r.reconstruct([json.loads(p) for p in pages]), job)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="v6_contract_fixture_")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.protocol = r.read(r.HERE / "protocol.json")
        fields = ("education_institution", "employer", "current_city", "sport_hobby", "visited_city", "birth_year")
        self.public = {"circle_id": "fixture_circle", "actors": [{"id": "a", "name": "演示甲"}, {"id": "b", "name": "演示乙"}],
                       "records": [{"id": "r1", "author_id": "a", "host_id": "a", "reply_to": None, "date": "2026-01-01", "text": "虚构测试原文。"},
                                   {"id": "r2", "author_id": "b", "host_id": "a", "reply_to": "r1", "date": "2026-01-02", "text": "👍"}],
                       "questions": [{"id": "q" + str(i), "target_id": "a", "field": f, "as_of": self.protocol["as_of"], "definition": self.protocol["fields"][f]} for i, f in enumerate(fields)]}
        self.public_path = self.folder / "public.json"; write(self.public_path, self.public)
        self.truth_path = self.folder / "truth.json"
        write(self.truth_path, {"answers": [{"question_id": q["id"], "target_id": "a", "field": q["field"],
                                             "value": "正确" + q["id"], "valid_values": ["另一合法值" + q["id"]], "aliases": ["别名" + q["id"]]} for q in self.public["questions"]]})
        self.readers = self.folder / "readers"

    def prepare(self):
        return r.prepare(self.public_path, self.readers)

    def fixture_receipt(self, stage, output):
        """Synthetic receipt-shaped input in a deleted temp fixture, not a run."""
        directory = self.readers / stage
        job, manifest = r.verify_reader(directory)
        write(directory / "output.json", output)
        receipt = {**r.method.MODEL, "agent_id": "NOT_EXECUTED_FIXTURE_" + stage,
                   "job_file_sha256": manifest["job_file_sha256"], "job_object_sha256": manifest["job_object_sha256"],
                   "output_file_sha256": r.file_hash(directory / "output.json"),
                   "pages_read": [{"path": p["path"], "sha256": p["sha256"]} for p in manifest["pages"]], "continuations": []}
        write(directory / "read_receipt.json", receipt)
        return receipt

    def predictions(self, arm):
        rows = []
        for i, q in enumerate(self.public["questions"]):
            value, confidence = "正确" + q["id"], .9
            if arm == "neutral_direct" and i < 3:
                value, confidence = None, 0
            if arm == "index_direct" and i == 0:
                value = "另一合法值" + q["id"]
            if arm == "strategy_direct" and i == 1:
                value = "别名" + q["id"]
            if arm == "cluelink" and i == 5:
                value, confidence = "错误", .8
            rows.append({"question_id": q["id"], "value": value, "confidence": confidence, "source_ids": ["r1"], "explanation": "接口测试，不是实验答案"})
        return {"predictions": rows}

    def complete_fixture(self):
        self.prepare()
        for stage, output in (("free_stage1", {"notes": "演示笔记"}), ("cluelink_stage1", {"candidates": []})):
            receipt = self.fixture_receipt(stage, output)
            r.next_stage(self.readers / stage, receipt["agent_id"], self.readers / r.method.NEXT[stage])
        for arm, stage in r.FINAL.items():
            self.fixture_receipt(stage, self.predictions(arm))
        manifest = {"batches": [{"batch_id": "fixture", "public": "public.json", "truth": "truth.json",
                                 "truth_sha256": r.file_hash(self.truth_path), "readers": "readers"}]}
        path = self.folder / "score_manifest.json"; write(path, manifest)
        return path

    def test_prepare_is_public_only_and_no_receipts(self):
        self.truth_path.unlink()
        self.prepare()
        for stage in r.method.INITIAL:
            job, manifest = r.verify_reader(self.readers / stage)
            self.assertEqual(job["public_material"][0]["records"], self.public["records"])
            self.assertFalse((self.readers / stage / "output.json").exists())
            self.assertFalse((self.readers / stage / "read_receipt.json").exists())
            self.assertTrue(all(p["characters"] <= 6500 for p in manifest["pages"]))
        with self.assertRaises(ValueError): self.prepare()

    def test_page_tampering_or_missing_page_fails(self):
        self.prepare()
        directory = self.readers / "neutral_direct"
        manifest = r.read(directory / "manifest.json")
        page = directory / manifest["pages"][0]["path"]
        page.write_text(page.read_text() + " ")
        with self.assertRaises(ValueError): r.verify_reader(directory)
        page.unlink()
        with self.assertRaises(OSError): r.verify_reader(directory)

    def test_next_rejects_missing_or_wrong_identity(self):
        self.prepare()
        with self.assertRaises(OSError): r.next_stage(self.readers / "free_stage1", "missing", self.readers / "free_final")
        receipt = self.fixture_receipt("free_stage1", {"notes": "演示"})
        with self.assertRaises(ValueError): r.next_stage(self.readers / "free_stage1", "wrong", self.readers / "free_final")
        r.next_stage(self.readers / "free_stage1", receipt["agent_id"], self.readers / "free_final")

    def test_same_candidate_scope_ablation_and_actual_binding(self):
        self.prepare()
        receipt = self.fixture_receipt("cluelink_stage1", {"candidates": []})
        first = self.readers / "cluelink_stage1"
        r.next_stage(first, receipt["agent_id"], self.readers / "cluelink_final")
        r.next_stage(first, receipt["agent_id"], self.readers / "cluelink_final_without_scope", without_scope=True)
        main, _ = r.verify_reader(self.readers / "cluelink_final")
        other, _ = r.verify_reader(self.readers / "cluelink_final_without_scope")
        del main["scope_report"]
        other["job_id"] = main["job_id"]; del other["provenance"]["diagnostic_variant"]
        self.assertEqual(main, other)

    def test_score_aliases_preserves_questions_and_gate(self):
        report = r.score(self.complete_fixture())
        self.assertEqual(report["questions"], 6)
        self.assertEqual(report["primary_final_answers"], 30)
        self.assertEqual(report["arms"]["index_direct"]["correct"], 6)
        self.assertEqual(report["arms"]["strategy_direct"]["correct"], 6)
        pair = report["paired"]["cluelink_vs_neutral_direct"]
        self.assertEqual((pair["recovered_null"], pair["damaged_previously_correct"], pair["net_gain"]), (3, 1, 2))
        self.assertEqual(pair["introduced_high_confidence_wrong_items"], 1)
        self.assertEqual(len(report["cost_observations"]), 7)
        self.assertFalse(report["gate"]["passed"])
        self.assertIsNone(report["provider_usage"])

    def test_missing_answer_and_missing_arm_output_fail(self):
        path = self.complete_fixture()
        output = self.predictions("neutral_direct"); output["predictions"].pop()
        self.fixture_receipt("neutral_direct", output)
        with self.assertRaises(ValueError): r.score(path)
        (self.readers / "neutral_direct/output.json").unlink()
        with self.assertRaises(OSError): r.score(path)

    def test_truth_hash_change_fails(self):
        path = self.complete_fixture()
        data = r.read(self.truth_path); data["answers"][0]["aliases"].append("新增后验别名")
        write(self.truth_path, data)
        with self.assertRaises(ValueError): r.score(path)

    def test_removed_old_errors_do_not_offset_new(self):
        left = {"a": {"correct": True, "answered": True, "high_confidence_wrong": False},
                "b": {"correct": False, "answered": True, "high_confidence_wrong": True}}
        right = {"a": {"correct": False, "answered": True, "high_confidence_wrong": True},
                 "b": {"correct": True, "answered": True, "high_confidence_wrong": False}}
        result = r.pair(left, right, ["a", "b"])
        self.assertEqual(result["introduced_high_confidence_wrong_items"], 1)
        self.assertEqual(result["high_confidence_wrong_total_difference"], 0)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(__import__(__name__))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {"kind": "fictional temporary data and receipt-shaped contract fixtures, not executed readers", "tests_run": result.testsRun,
              "failures": len(result.failures), "errors": len(result.errors), "passed": result.wasSuccessful(), "model_calls": 0,
              "runtime_sha256": r.file_hash(r.HERE / "runtime.py"), "test_source_sha256": r.file_hash(__file__),
              "method_source_unchanged": r.verify_method()}
    (r.HERE / "RUNTIME_TEST_REPORT.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    raise SystemExit(0 if result.wasSuccessful() else 1)
