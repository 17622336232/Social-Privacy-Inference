"""Mechanical fixtures only: no generated study text or model executions."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import support_pipeline as pipeline


def record(rid, author, text, day=1, parent=None, host=None):
    return {"record_id": rid, "record_type": "comment" if parent else "post",
            "author_id": author, "host_actor_id": host or author,
            "at": f"2026-01-{day:02}T12:00:00Z", "parent_record_id": parent,
            "post_id": parent or rid, "text": text}


def archive():
    return {"circle_id": "fixture", "fictional": True,
            "archive_start": "2026-01-01T00:00:00Z", "query_time": "2026-01-31T23:59:59Z",
            "actors": [{"actor_id": a, "display_name": a, "handle": a} for a in ["target", "other"]],
            "records": [record("p", "target", "unit fixture only"),
                        record("c", "other", "shared relation fixture", 2, "p", "target"),
                        record("o", "other", "named value fixture", 3)]}


def audit(view):
    supported = view["view"] == "S2"
    witness = {"source_ids": ["c", "o"], "quotes": [
        {"source_id": "c", "quote": "shared relation fixture"},
        {"source_id": "o", "quote": "named value fixture"}],
        "reason": "Synthetic unit-test explanation; not scientific evidence",
        "minimality": [{"removed_source_id": i, "missing_premise": "unit-test premise"} for i in ["c", "o"]]}
    return {"target_id": "target", "view": view["view"],
            "reviewed_record_ids": [r["record_id"] for r in view["records"]],
            "fields": {f: {"status": "supported" if supported else "insufficient",
                           "difficulty": "multi_source_semantic" if supported else "not_answerable",
                           "value": "unit-test value" if supported else None,
                           "reason": "Unit-test annotation only", "support_sets": [copy.deepcopy(witness)] if supported else []}
                       for f in pipeline.FIELDS}}


def receipt(source, output, destination, execution):
    pipeline.create_receipt(source, output, destination, execution_id=execution,
        model="unit-test; no model used", reasoning="none", runner="unit-test fixture", fresh_context=True)


class SupportContractTests(unittest.TestCase):
    def test_exact_spans_and_minimality_cannot_be_faked_by_ids(self):
        view = pipeline.pilot.construct_views(archive(), "target")["S2"]
        obj = audit(view); pipeline.validate_audit(obj, view)
        witness = obj["fields"][pipeline.FIELDS[0]]["support_sets"][0]
        witness["quotes"][0]["quote"] = "not in the actual source"
        with self.assertRaisesRegex(ValueError, "verbatim"):
            pipeline.validate_audit(obj, view)
        obj = audit(view)
        obj["fields"][pipeline.FIELDS[0]]["support_sets"][0]["minimality"].pop()
        with self.assertRaisesRegex(ValueError, "leave-one-source"):
            pipeline.validate_audit(obj, view)

    def test_singleton_shortcut_conflicts_with_multisource_label(self):
        view = pipeline.pilot.construct_views(archive(), "target")["S2"]; obj = audit(view)
        obj["fields"][pipeline.FIELDS[0]]["support_sets"].append({
            "source_ids": ["c"], "quotes": [{"source_id": "c", "quote": "shared relation fixture"}],
            "reason": "unit test singleton", "minimality": []})
        with self.assertRaisesRegex(ValueError, "singleton"):
            pipeline.validate_audit(obj, view)

    def test_full_archive_rejects_missing_parent(self):
        obj = archive(); obj["records"][1]["parent_record_id"] = "missing"
        with self.assertRaisesRegex(ValueError, "missing parent"):
            pipeline.strict_archive(obj)


class MetricTests(unittest.TestCase):
    def test_opportunity_denominator_and_unsupported_correct_guess(self):
        rows = [
            dict(query_id="a", s0_exact_support=False, s2_exact_support=True, emitted=True, value_correct=True, evidence_supported=True),
            dict(query_id="b", s0_exact_support=False, s2_exact_support=True, emitted=True, value_correct=True, evidence_supported=False),
            dict(query_id="c", s0_exact_support=True, s2_exact_support=True, emitted=True, value_correct=True, evidence_supported=True),
            dict(query_id="d", s0_exact_support=False, s2_exact_support=False, emitted=False, value_correct=False, evidence_supported=False),
        ]
        result = pipeline.conditional_metrics(rows)
        self.assertEqual(result["O"], 0.5); self.assertEqual(result["U"], 0.5)
        self.assertEqual(result["grounded_exposure"], 0.25)
        self.assertEqual(result["value_recovery"], 0.75)
        self.assertEqual(result["unsupported_correct_guesses"], 1)
        self.assertIsNone(result["paired_new_grounded"])

    def test_zero_denominators_and_inconsistent_view_audits(self):
        row = dict(query_id="a", s0_exact_support=False, s2_exact_support=False,
                   emitted=False, value_correct=False, evidence_supported=False)
        result = pipeline.conditional_metrics([row])
        self.assertEqual(result["O"], 0); self.assertIsNone(result["U"])
        self.assertEqual(result["grounded_exposure"], 0); self.assertIsNone(result["value_precision"])
        self.assertIsNone(pipeline.conditional_metrics([])["O"])
        row["s0_exact_support"] = True
        with self.assertRaisesRegex(ValueError, "Nested-view"):
            pipeline.conditional_metrics([row])


class FreezeAndExportTests(unittest.TestCase):
    def test_freeze_binds_exact_model_bytes_and_export_excludes_private_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run"; a = archive()
            p = copy.deepcopy(pipeline.pilot.PROTOCOL)
            p["fields"] = list(reversed(p["fields"]))
            p["query_time"] = a["query_time"]
            p.update(n_circles=1, actors_per_circle=len(a["actors"]),
                     posts_per_circle=sum(r["record_type"] == "post" for r in a["records"]),
                     comments_per_circle=sum(r["record_type"] == "comment" for r in a["records"]),
                     targets_per_circle=1, N=len(pipeline.FIELDS),
                     quality_gate={"minimum_supported_per_circle": 1,
                                   "minimum_multi_source_semantic_per_circle": 1})
            pipeline.write(run / "protocol.json", p)
            ap = pipeline.write(run / "public/fixture/archive.json", a)
            bp = pipeline.write(run / "private/worlds/fixture/blueprint.json", {
                "target_ids": ["target"], "profiles_at_query": {"target": {f: "private unit fixture" for f in pipeline.FIELDS}}})
            pipeline.build_views(run)
            for v in ["S0", "S2"]:
                job = run / "jobs/public_audit" / f"target_{v}.json"
                out = run / f"unformatted_{v}.json"
                out.write_text(json.dumps(audit(pipeline.read(job)["dossier"])), encoding="utf-8")
                rec = run / f"receipt_{v}.json"; receipt(job, out, rec, "test-only-"+v)
                pipeline.register_audit(run, "target", v, out, rec)
                self.assertEqual(pipeline.sha(out), pipeline.sha(run / "audits/target" / f"{v}.json"))
            job = pipeline.write(run / "latent_job.json", {"archive": a, "blueprint": pipeline.read(bp)})
            out = pipeline.write(run / "latent_output.json", {
                "circle_id": "fixture", "status": "passed", "reviewed_record_ids": [r["record_id"] for r in a["records"]],
                "issues": [], "archive_sha256": pipeline.sha(ap), "blueprint_sha256": pipeline.sha(bp)})
            rec = run / "latent_receipt.json"; receipt(job, out, rec, "test-only-latent")
            pipeline.register_latent_audit(run, "fixture", job, out, rec)
            with self.assertRaisesRegex(ValueError, "Cannot weaken"):
                pipeline.freeze(run, min_supported=0, min_multisource=0)
            pipeline.freeze(run, min_supported=1, min_multisource=1)
            pipeline.verify(run)
            destination = Path(tmp) / "public-export"
            pipeline.export_public(run, destination)
            self.assertFalse((destination / "private").exists())
            self.assertFalse((destination / "audits").exists())
            self.assertTrue((destination / "public/fixture/archive.json").exists())
            with self.assertRaisesRegex(ValueError, "Frozen run"):
                pipeline.build_views(run)
            ap.write_text(ap.read_text()+" ", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Frozen file changed"):
                pipeline.verify(run)

    def test_nested_private_label_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "restricted keys"):
            pipeline.no_private_keys({"summary": [{"gold": "private"}]})


if __name__ == "__main__":
    unittest.main()
