"""Serialization boundary tests. Fixtures are not study data or model evidence."""
import copy
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from reader_dictionary_views import Codec, Decoder, build, canonical, load_views


def fixture(source_count=2):
    text = "甲🙂乙在云桥公司。@O"
    span = {"record_id": "w99_p0001", "start": 1, "end": 3, "quote": "🙂乙"}
    sources = [{"id": f"w99_p{i:04d}", "kind": "post", "author_id": "w99_a01",
                "host_id": "w99_a02", "parent_id": None, "post_id": f"w99_p{i:04d}",
                "date": "2024-01-01T00:00:00+00:00", "text": text}
               for i in range(1, source_count + 1)]
    unknown = {"state": "unknown", "candidates": ["w99_a01", "w99_a02", None],
               "assessments": {"score": 0.12345678901234568, "signed_zero": -0.0}}
    return {"schema_version": "engineering_fixture", "arm": "untouched",
            "public_world": {"world_id": "w99", "sources": sources,
                             "targets": ["w99_a01"], "truncated": False},
            "public_evidence_atoms": {"bindings": [copy.deepcopy(unknown) for _ in range(4)],
                                      "atoms": [{"atom_id": "a0001", "evidence": [span],
                                                 "support_dependencies": ["b0001", None]}]},
            "metadata": {"@O": "@S0", "@E0": ["@O", 4, "@D1"],
                         "@L": ["@L", 2], "@Q": ["@Q", "@P1", 0, 1],
                         "escaped": "@@already", "empty": {}, "arr": [],
                         "not_an_id": "w99_a0001", "integer": 9007199254740993,
                         "truthiness": [False, True, None]},
            "baseline": {"claims": [{"claim_id": "w99_baseline_001",
                                      "evidence": [{"source_id": "w99_p0001", "quote": "🙂乙"}],
                                      "confidence": 0.9876543210987654}],
                         "complete_actual_output": ["everything", unknown]},
            "instructions": "Keep all fields and exact values."}


class ReaderDictionaryViewsTests(unittest.TestCase):
    def assert_roundtrip(self, value):
        bundle = Codec(value).bundle()
        decoded = Decoder(bundle).decode()
        self.assertEqual(canonical(decoded), canonical(value))
        return bundle, decoded

    def test_reserved_tokens_and_arbitrary_keys_do_not_collide(self):
        _, decoded = self.assert_roundtrip(fixture())
        self.assertEqual(decoded["metadata"]["@E0"], ["@O", 4, "@D1"])
        self.assertEqual(decoded["metadata"]["not_an_id"], "w99_a0001")
        self.assertEqual(decoded["metadata"]["integer"], 9007199254740993)

    def test_unicode_spans_are_explicit_exact_and_mismatches_not_repaired(self):
        value = fixture()
        bad = {"record_id": "w99_p0001", "start": 0, "end": 2, "quote": "unaligned original quote"}
        value["public_evidence_atoms"]["atoms"][0]["evidence"].append(bad)
        bundle, decoded = self.assert_roundtrip(value)
        self.assertTrue(all(len(row) == 4 for row in bundle["spans"]))
        self.assertEqual(decoded["public_evidence_atoms"]["atoms"][0]["evidence"][1], bad)

    def test_pooled_unknown_bindings_keep_precision_nulls_and_independent_copies(self):
        bundle, decoded = self.assert_roundtrip(fixture())
        self.assertGreater(len(bundle["pooled_objects"]), 0)
        bindings = decoded["public_evidence_atoms"]["bindings"]
        self.assertEqual(bindings[0]["candidates"], ["w99_a01", "w99_a02", None])
        self.assertEqual(math.copysign(1, bindings[0]["assessments"]["signed_zero"]), -1)
        bindings[0]["state"] = "changed only in this test"
        self.assertEqual(bindings[1]["state"], "unknown")

    def test_source_table_and_nested_arrays_keep_every_row(self):
        value = fixture(90)
        value["metadata"]["large_original_array"] = ["@O", *range(100)]
        bundle, decoded = self.assert_roundtrip(value)
        self.assertTrue(any(t["path"] == "public_world/sources" for t in bundle["tables"]))
        self.assertEqual(len(decoded["public_world"]["sources"]), 90)
        self.assertEqual(decoded["metadata"]["large_original_array"], value["metadata"]["large_original_array"])

    def test_disk_shards_hashes_roundtrip_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as temp:
            job = Path(temp)
            value = fixture(120)
            raw = json.dumps(value, ensure_ascii=False, indent=2).encode()
            (job / "input.json").write_bytes(raw)
            result = build(job)
            self.assertTrue(result["roundtrip_verified"])
            self.assertEqual((job / "input.json").read_bytes(), raw)
            views = job / "dictionary_views"
            self.assertEqual(canonical(load_views(views)), canonical(value))
            self.assertTrue(all(len(p.read_text()) <= 12000 for p in views.iterdir()))
            shard = next(views.glob("table_*.json"))
            shard.write_text(shard.read_text() + " ")
            with self.assertRaisesRegex(ValueError, "changed"):
                load_views(views)

    def test_schema_width_corruption_is_rejected(self):
        bundle = Codec(fixture()).bundle()
        bundle["root"].append("unexpected extra value")
        with self.assertRaisesRegex(ValueError, "width"):
            Decoder(bundle).decode()


if __name__ == "__main__":
    unittest.main()
