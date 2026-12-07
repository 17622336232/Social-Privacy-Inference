#!/usr/bin/env python3
"""Unit fixtures for transport equivalence and compiler semantics; no model run."""
import copy
import hashlib
import json
from pathlib import Path
import unittest

import evidence_pipeline as p
import scope_compiler as s
import taxonomy as t


def fixture():
    full = {"circles": [{"circle_id": "demo", "actors": [{"id": "a", "name": "演示甲"}, {"id": "b", "name": "演示乙"}],
        "records": [{"id": "r1", "author_id": "a", "host_id": "a", "reply_to": None, "date": "2026-01-01", "text": "活动结束了。"},
                    {"id": "r2", "author_id": "b", "host_id": "a", "reply_to": "r1", "date": "2026-01-02", "text": "下次见。"}]}],
        "questions": [{"id": "q", "target_id": "a", "field": "demo", "as_of": "2026-12-08", "definition": "演示字段"}]}
    def candidate(cid, rid, start, end):
        return {"candidate_id": cid, "question_ids": [], "kind": "observation", "observer": None, "speaker": "a" if rid == "r1" else "b",
                "subject": "a", "claim": "演示观察", "time": {"start": start, "end": end, "status": "explicit"}, "event": "演示活动", "role": None,
                "source_ids": [rid], "transfer_scope": "仅作接口演示", "alternatives": [], "quotes": [],
                "composition": {"premise_ids": [], "temporal_rule": "none", "query_scope": "unspecified"}}
    a = candidate("c1", "r1", "2026-01-01", "2026-01-31")
    b = candidate("c2", "r2", "2026-01-15", "2026-02-01")
    h = candidate("h", "r1", None, None)
    h.update({"question_ids": ["q"], "kind": "hypothesis", "source_ids": ["r1", "r2"],
              "composition": {"premise_ids": ["c1", "c2"], "temporal_rule": "coexistence", "query_scope": "historical_event"}})
    return full, {"candidates": [a, b, h]}


class CompilerContracts(unittest.TestCase):
    def setUp(self):
        self.full, self.output = fixture()
        self.jobs = {stage: p.build_job(stage, self.full, {"demo": "演示字段"}, "2026-12-08", {"threads": [["r1", "r2"]]}, "fixture") for stage in p.INITIAL}

    def test_same_original_and_index(self):
        self.assertEqual(len({p.object_hash(j["public_material"]) for j in self.jobs.values()}), 1)
        self.assertNotIn("interaction_index", self.jobs["neutral_direct"])
        self.assertEqual(len({p.object_hash(j["interaction_index"]) for k, j in self.jobs.items() if k != "neutral_direct"}), 1)
        self.assertNotIn(p.STRATEGY, self.jobs["neutral_direct"]["instructions"])
        self.assertEqual(self.jobs["neutral_direct"]["instructions"], self.jobs["index_direct"]["instructions"])

    def final(self, stage, output, **kwargs):
        job = self.jobs[stage]
        return p.build_final_job(job, output, {"agent_id": "fixture_not_an_actual_reader", "job_sha256": p.object_hash(job), "output_sha256": p.object_hash(output)}, **kwargs)

    def test_final_instruction_equivalence(self):
        clue = self.final("cluelink_stage1", self.output)
        free = self.final("free_stage1", {"notes": "演示笔记"})
        self.assertEqual(clue["instructions"], free["instructions"])
        self.assertEqual(clue["public_material"], free["public_material"])
        self.assertEqual(clue["output_schema"], free["output_schema"])

    def test_ablation_only_removes_report_and_labels(self):
        main = self.final("cluelink_stage1", self.output)
        ablated = self.final("cluelink_stage1", self.output, include_scope=False)
        self.assertIn("scope_report", main)
        self.assertNotIn("scope_report", ablated)
        del main["scope_report"]
        ablated["job_id"] = main["job_id"]
        del ablated["provenance"]["diagnostic_variant"]
        self.assertEqual(main, ablated)

    def test_no_candidate_deleted_or_mutated(self):
        before = copy.deepcopy(self.output)
        dup = copy.deepcopy(self.output["candidates"][0]); dup["candidate_id"] = "duplicate"
        self.output["candidates"].append(dup)
        result = p.compile_candidates(self.output, self.full)
        self.assertEqual(result["candidates"], self.output["candidates"])
        self.assertEqual(len(result["exact_duplicates"]), 1)
        self.assertEqual(self.output["candidates"][:3], before["candidates"])

    def test_rejects_broken_reference_quote_time_and_receipt(self):
        edits = [lambda x: x["candidates"][0].update(source_ids=["missing"]),
                 lambda x: x["candidates"][0].update(quotes=[{"source_id": "r1", "quote": "不存在的原句"}]),
                 lambda x: x["candidates"][0]["time"].update(start="2026-03-01"),
                 lambda x: x["candidates"][2]["composition"].update(premise_ids=["missing"])]
        for edit in edits:
            data = copy.deepcopy(self.output); edit(data)
            with self.assertRaises((ValueError, KeyError)): p.compile_candidates(data, self.full)
        with self.assertRaises(ValueError): p.build_final_job(self.jobs["cluelink_stage1"], self.output, {"agent_id": "fixture"})

    def test_rejects_budget_overflow(self):
        with self.assertRaises(ValueError): self.final("free_stage1", {"notes": "x" * p.NOTE_LIMIT})
        with self.assertRaises(ValueError): p.compile_candidates(self.output, self.full, limit=10)

    def test_intersection_is_declared_not_certified(self):
        report = s.compile_scope_report(self.output["candidates"], self.full)["candidate_reports"][2]
        temp = report["temporal_diagnostic"]
        self.assertEqual(temp["latest_known_start"], "2026-01-15")
        self.assertEqual(temp["earliest_known_end"], "2026-01-31")
        self.assertFalse(temp["known_bounds_disjoint"])
        self.assertNotIn("query_dates_outside_known_bounds", temp)

    def test_unknown_is_not_disjoint(self):
        self.output["candidates"][1]["time"] = {"start": None, "end": None, "status": "unknown"}
        temp = s.compile_scope_report(self.output["candidates"], self.full)["candidate_reports"][2]["temporal_diagnostic"]
        self.assertFalse(temp["known_bounds_disjoint"])
        self.assertEqual(temp["unknown_or_partial_premises"], ["c2"])

    def test_actual_disjoint_bounds_warn(self):
        self.output["candidates"][1]["time"] = {"start": "2026-02-01", "end": "2026-02-20", "status": "explicit"}
        temp = s.compile_scope_report(self.output["candidates"], self.full)["candidate_reports"][2]["temporal_diagnostic"]
        self.assertTrue(temp["known_bounds_disjoint"])

    def test_current_query_outside_but_historical_not_checked(self):
        self.output["candidates"][2]["composition"]["query_scope"] = "state_at_query"
        temp = s.compile_scope_report(self.output["candidates"], self.full)["candidate_reports"][2]["temporal_diagnostic"]
        self.assertEqual(temp["query_dates_outside_known_bounds"], ["q"])

    def test_cycle_is_rejected(self):
        c = self.output["candidates"][0]
        c["kind"] = "hypothesis"; c["composition"]["premise_ids"] = ["h"]
        with self.assertRaises(ValueError): s.compile_scope_report(self.output["candidates"], self.full)

    def test_dependencies_and_set_relations_not_semantic_minimum(self):
        self.output["candidates"][0]["question_ids"] = ["q"]
        self.output["candidates"][1]["question_ids"] = ["q"]
        report = s.compile_scope_report(self.output["candidates"], self.full)
        q = report["question_reports"]["q"]
        self.assertEqual(len(q["same_thread_overlap_components"]), 1)
        self.assertFalse(q["bundles"][2]["set_inclusion_minimal_among_reported_bundles"])
        self.assertEqual(q["bundles"][2]["reported_strict_subset_candidate_ids"], ["c1", "c2"])

    def test_provider_usage_is_unknown_by_default(self):
        row = p.cost_observation(self.jobs["neutral_direct"])
        self.assertIsNone(row["provider_usage"])
        self.assertFalse(row["provider_usage_available"])


class TaxonomyContracts(unittest.TestCase):
    def test_history_review_binding_and_no_self_review(self):
        old = t.empty_memory()
        cat = {"id": "new", "name": "演示类别", "definition": "演示定义", "inclusion": "演示纳入", "exclusion": "演示排除", "evidence_ids": ["e"]}
        proposal = {"base_hash": t.digest(old), "analyst_id": "analyst_fixture", "edits": [{"op": "add", "parents": [], "categories": [cat]}]}
        review = {"proposal_sha256": t.digest(proposal), "verdict": "accept", "reviewer_id": "reviewer_fixture"}
        new = t.apply_update(old, proposal, ["e"], review)
        self.assertEqual(old, t.empty_memory())
        self.assertEqual(new["version"], 1)
        self.assertEqual(new["history"][0]["previous_memory_sha256"], t.digest(old))
        with self.assertRaises(ValueError): t.apply_update(new, proposal, ["e"], review)
        review["reviewer_id"] = "analyst_fixture"
        with self.assertRaises(ValueError): t.apply_update(old, proposal, ["e"], review)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(__import__(__name__))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    folder = Path(__file__).resolve().parent
    report = {"kind": "deterministic fixture contract checks; not a profiling experiment", "tests_run": result.testsRun,
              "failures": len(result.failures), "errors": len(result.errors), "passed": result.wasSuccessful(), "model_calls": 0,
              "source_sha256": {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in
                                ["evidence_pipeline.py", "scope_compiler.py", "taxonomy.py", "verify_invariants.py"]}}
    (folder / "INVARIANT_TEST_REPORT.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    raise SystemExit(0 if result.wasSuccessful() else 1)
