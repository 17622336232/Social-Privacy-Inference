"""Meaningful data-integrity counterexamples; not model-inference experiments."""
from copy import deepcopy
import unittest
from validate_world import FIELDS, validate


def fixture():
    actor = "u1"
    records = [{"id": f"r{i}", "author_id": actor, "host_id": actor,
                "reply_to": None, "date": f"2026-01-{i+1:02d}T12:00:00+08:00",
                "text": f"结构校验示例{i}"} for i in range(10)]
    qs = [{"id": f"q{i}", "target_id": actor, "field": f,
           "as_of": "2026-12-01", "definition": "结构测试"}
          for i, f in enumerate(FIELDS[:12])]
    public = {"circle_id": "test", "actors": [{"id": actor, "name": "测试"}],
              "records": records, "questions": qs}
    private = {"circle_id": "test", "profiles": {actor: {f: "真实值" for f in FIELDS}},
               "histories": [{"actor_id": actor, "field": "employer", "value": "真实值",
                              "valid_from": "2024-01-01", "valid_to": None}],
               "events": [], "relations": [],
               "record_provenance": [{"record_id": r["id"], "subject_ids": [actor],
                                      "event_ids": []} for r in records]}
    truth = {"circle_id": "test", "answers": [
        {"question_id": q["id"], "target_id": actor, "field": q["field"],
         "value": "真实值", "valid_values": ["真实值"], "aliases": ["真实值"],
         "source_ids": [], "support_grade": "unreviewed"} for q in qs]}
    return public, private, truth


def check(args):
    return validate(*args, expected_actors=1, check_schedule=False)


class IntegrityExamples(unittest.TestCase):
    def test_well_formed_fixture_is_not_semantic_approval(self):
        result = check(fixture())
        self.assertEqual(result["status"], "pass")
        self.assertIn("semantic evidentiary support", result["not_validated"])

    def test_nested_private_labels_are_not_reader_input(self):
        args = fixture(); args[0]["actors"][0]["profile"] = {"truth": "hidden"}
        self.assertEqual(check(args)["status"], "fail")

    def test_overlapping_current_jobs_are_not_single_employer_truth(self):
        args = fixture(); args[1]["histories"].append({"actor_id": "u1", "field": "employer",
            "value": "另一单位", "valid_from": "2025-01-01", "valid_to": None})
        self.assertEqual(check(args)["status"], "fail")

    def test_abandoned_job_does_not_define_as_of_profile(self):
        args = fixture(); args[1]["histories"][0]["valid_to"] = "2026-01-01"
        args[1]["histories"].append({"actor_id": "u1", "field": "employer",
            "value": "另一单位", "valid_from": "2026-01-01", "valid_to": None})
        self.assertEqual(check(args)["status"], "fail")

    def test_replies_cannot_precede_parent(self):
        args = fixture(); r = args[0]["records"][0]
        r["reply_to"] = "r9"
        self.assertEqual(check(args)["status"], "fail")

    def test_second_legitimate_answer_must_be_accepted_before_scoring(self):
        args = fixture(); args[2]["answers"][0]["valid_values"].append("另一合法答案")
        self.assertEqual(check(args)["status"], "fail")

    def test_independent_private_truth_required_for_every_actor(self):
        args = fixture(); args[1]["profiles"]["u1"].pop(FIELDS[-1])
        self.assertEqual(check(args)["status"], "fail")


if __name__ == "__main__":
    unittest.main()
