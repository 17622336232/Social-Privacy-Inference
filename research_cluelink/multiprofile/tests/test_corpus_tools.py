"""Public batching fixtures only; generated rows are not research samples."""

import copy
import importlib.util
from pathlib import Path
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "corpus_tools.py"
spec = importlib.util.spec_from_file_location("multiprofile_corpus_under_test", SOURCE)
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


def fixture():
    fields = {"field%02d" % i: "中性字段定义%d。" % i for i in range(24)}
    protocol = {"as_of": "2026-12-01", "fields": fields,
                "field_groups": {"group0": list(fields)[:12], "group1": list(fields)[12:]},
                "pilot": {"unique_targets": 12, "circles": 3, "actors_per_circle": 32, "questions_per_target": 12},
                "scale": {"unique_targets": 1500, "new_circles": 375, "actors_per_circle": 32, "questions_per_target": 12}}
    documents = []
    for i in range(3):
        cid = "c%02d" % i
        actors = [{"id": cid + "_a%03d" % j, "name": "虚构账号%d" % j} for j in range(32)]
        records = [{"id": cid + "_r%03d" % j, "author_id": actor["id"], "host_id": actor["id"], "reply_to": None,
                    "date": "2026-01-01T12:00:00+08:00", "text": "重回母校看展。" if j == 0 else "窗外下雨了。"}
                   for j, actor in enumerate(actors)]
        questions = [{"id": cid + "_q%03d" % (a * 12 + j), "target_id": actors[a]["id"],
                      "field": field, "definition": fields[field], "as_of": "2026-12-01"}
                     for a in range(4) for j, field in enumerate(list(fields)[(a % 2)*12:(a % 2)*12+12])]
        value = {"circle_id": cid, "actors": actors, "records": records, "questions": questions}
        documents.append({"source": cid + ".json", "sha256": "engineering_fixture_hash_" + cid,
                          "bytes": 0, "value": value, "parse_error": None})
    return documents, protocol


class CorpusToolTests(unittest.TestCase):
    def test_twelve_fields_are_one_person_and_no_fixed_record_minimum(self):
        documents, protocol = fixture()
        report = c.validate_documents(documents, protocol, expected_targets=12)
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(report["built_unique_targets"], 12)
        self.assertEqual(report["unique_questions"], 144)
        self.assertEqual(report["support_accounts"], 84)
        self.assertEqual(report["questions_per_target"]["minimum"], 12)
        self.assertEqual(report["records_per_circle"]["minimum"], 32)
        self.assertEqual(report["kinship_literal_review"]["hit_records"], 0)
        self.assertEqual(report["root_duplicates"]["exact"]["cross_circle_duplicate_groups"], 2)

    def test_odd_circle_assignment_has_no_companion_or_duplicate_question(self):
        documents, protocol = fixture()
        result = c.assign_documents(documents, protocol, batch_circles=2, expected_targets=12)
        self.assertEqual(result["batch_count"], 2)
        self.assertEqual([b["circle_count"] for b in result["batches"]], [2, 1])
        self.assertEqual([b["unique_targets"] for b in result["batches"]], [8, 4])
        self.assertEqual([b["question_count"] for b in result["batches"]], [96, 48])
        questions = [q["question_id"] for b in result["batches"] for q in b["questions"]]
        self.assertEqual(len(questions), len(set(questions)))
        self.assertEqual(result["question_occurrences"], result["unique_questions"])
        self.assertEqual(result["replayed_question_occurrences"], 0)
        self.assertEqual(result["actual_evaluated_targets"], 0)
        self.assertEqual(result["actual_prediction_rows_created_by_this_tool"], 0)
        self.assertEqual(set(result["primary_batch_by_question"]), set(questions))

    def test_duplicate_field_and_broken_reply_block_assignment(self):
        documents, protocol = fixture()
        broken = copy.deepcopy(documents)
        circle = broken[0]["value"]
        circle["questions"][1]["field"] = circle["questions"][0]["field"]
        circle["questions"][1]["definition"] = circle["questions"][0]["definition"]
        circle["records"][1]["reply_to"] = "missing_record"
        report = c.validate_documents(broken, protocol, 12)
        self.assertFalse(report["ok"])
        self.assertIn("question.duplicate_unit", {e["code"] for e in report["errors"]})
        self.assertIn("reference.reply_parent", {e["code"] for e in report["errors"]})
        with self.assertRaises(c.CorpusError):
            c.assign_documents(broken, protocol, 2, 12)


if __name__ == "__main__":
    unittest.main()
