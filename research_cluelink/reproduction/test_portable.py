"""Run with python -m unittest research_cluelink.reproduction.test_portable -v"""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from . import backends, experiment as exp, protocol as p
from .mock import respond
from .scoring import decision_map, score


class PortableTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.run = self.base / "run"
        self.reader = backends.settings("manual", "fixture-only", None, None, 10)

    def test_release_and_public_scope(self):
        report = p.verify_release()
        self.assertEqual((report["public"]["records"], report["views"]["checked"]), (6772, 1000))
        self.assertEqual((report["cards"], report["card_field_links"]), (23, 37))
        self.assertEqual(len(p.control_targets()), 20)
        with patch.object(exp, "verify_release"):
            info = exp.init(self.run, self.reader, "first100", historical=True)
        self.assertEqual(info["scheduled_stages"], 440)
        with exp.locked(self.run) as cfg:
            task = p.make_task(cfg, "p0001", "DirectHome", "answer")
            self.assertEqual(len(task.direct), 32)
            self.assertEqual(len(task.questions), 30)
            self.assertEqual(len(task.view["records"]), 17)
            self.assertEqual(next(x for x in task.view["profiles"] if x["person_id"] == "p0002")["public_labels"], {})
            self.assertEqual(task.request["prompt"].splitlines()[0], p.legacy.PROTOCOL["direct_instruction"])
            # Public text and question definitions only. Pin both complete original
            # Direct prompts so a strategy hint or a 30-question rewrite cannot slip in.
            for arm, digest in (
                ("DirectHome", "50b4c2f2b837ef4b39ad3492777198459f1008cb976459f35ac26b056a91c1b3"),
                ("DirectFull", "84b30f4ac98b646cd7d6f33612d536649e41fdfc7c3cac705a8be9116c45c3b7"),
            ):
                original = p.make_task(cfg, "p0001", arm, "answer")
                self.assertEqual(p.sha(original.request["prompt"].encode("utf-8")), digest)
            self.assertNotIn("source_focus", task.request["prompt"])
            self.assertNotIn("T0001", task.request["prompt"])
            with self.assertRaises(ValueError):
                respond(task.request)
            with self.assertRaisesRegex(ValueError, "finish all"):
                score(self.run, cfg, self.base / "not-readable")
            self.assertEqual(exp.scan(self.run, cfg)[0]["arms"]["ClueLink"]["abstentions"], 0)

    def test_manual_recovery_and_scoring(self):
        with patch.object(exp, "verify_release"):
            exp.init(self.run, self.reader, "", fixture=True)
        with exp.locked(self.run) as cfg:
            expected = None
            for i, job in enumerate(exp.plan(cfg)):
                task, info = exp.export(self.run, cfg, job)
                req = task.request
                if job[1] != "DirectHome":
                    expected = expected or req["material_sha256"]
                    self.assertEqual(expected, req["material_sha256"])
                if job[2] == "prep":
                    self.assertIn("初答字段索引", req["prompt"])
                    self.assertNotIn("普通 DirectFull 初答原值", req["prompt"])
                if job[1] == "MatchedGeneric":
                    for part in ["T0001", "source_focus", "relation_condition"]:
                        self.assertNotIn(part, req["prompt"])
                if job[1:] == ("ClueLink", "prep"):
                    self.assertEqual(len(task.cards), 23)
                    self.assertFalse(any("example" in row for row in task.cards))
                if job[1:] == ("ClueLink", "final"):
                    self.assertEqual([c["id"] for c in task.cards], ["T0001"])
                response = self.base / "response.json"
                value = respond(req)
                response.write_bytes(p.encode(value))
                opts = {"response":response, "task_id":info["task_id"], "context":str(i)}
                if not i:
                    with self.assertRaisesRegex(ValueError, "task ID"):
                        exp.operate(self.run, cfg, "import", **{**opts, "task_id":"wrong"})
                else:
                    with self.assertRaisesRegex(ValueError, "distinct"):
                        exp.operate(self.run, cfg, "import", **{**opts, "context":"0"})
                if job[2] == "prep":
                    invalid = deepcopy(value)
                    invalid["source_facts"][0]["evidence"][0]["record_id"] = "absent"
                    with self.assertRaisesRegex(ValueError, "unknown public"):
                        p.validate(task, p.encode(invalid))
                if job[2] == "final":
                    invalid = deepcopy(value)
                    invalid["fact_review"] = {}
                    with self.assertRaisesRegex(ValueError, "fact_review"):
                        p.validate(task, p.encode(invalid))
                result = exp.operate(self.run, cfg, "import", **opts)
                self.assertEqual(result["completed"], i+1)
            self.assertEqual(result["pending"], 0)
            outcome = score(self.run, cfg, p.DEMO/"reference.json")
            main = p.read(outcome["report"])["full_supported_plus_partial"]["arms"]
            self.assertEqual({row["n"] for row in main.values()}, {5})
            self.assertEqual(main["ClueLink"]["C"], 2)
            self.assertTrue((self.run / "summary.json").exists())
            (self.run / "jobs/demo/DirectHome/answer/sealed/answers.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "digest"):
                exp.scan(self.run, cfg)

    def test_command_v3_retry_and_resume(self):
        reader = backends.settings("command", "fixture", None,
                                    f'"{sys.executable}" -m research_cluelink.reproduction.mock', 30)
        with patch.object(exp, "verify_release"):
            exp.init(self.run, reader, "", method="v3", fixture=True)
        with exp.locked(self.run) as cfg:
            with patch.object(backends, "invoke", return_value=b"{"):
                with self.assertRaises(ValueError):
                    exp.operate(self.run, cfg, "run")
            with self.assertRaisesRegex(ValueError, "--retry"):
                exp.operate(self.run, cfg, "run")
            self.assertEqual(exp.operate(self.run, cfg, "run", retry=True)["completed"], 1)
        with exp.locked(self.run) as cfg:
            self.assertEqual(exp.operate(self.run, cfg, "run", count=None)["completed"], 6)
            with patch.object(backends, "invoke", side_effect=AssertionError("duplicate dispatch")):
                self.assertEqual(exp.operate(self.run, cfg, "run")["completed"], 6)

    def test_single_blind_review_and_retained_u(self):
        reader = backends.settings("demo", "fixture-only", None, None, 10)
        with patch.object(exp, "verify_release"):
            exp.init(self.run, reader, "", fixture=True)
        with exp.locked(self.run) as cfg:
            exp.operate(self.run, cfg, "run", count=None)
            # A synonym in an independent fixture requires one review across four arms.
            reference = self.base / "fixture.json"
            doc = p.read(p.DEMO / "reference.json")
            doc["truth"]["demo"]["commute_mode"] = "单车"
            reference.write_bytes(p.encode(doc))
            first = score(self.run, cfg, reference)
            self.assertEqual(first["semantic_items_pending"], 1)
            out = Path(first["report"]).parent
            prompt = (out / "review_prompts/batch0001.md").read_text(encoding="utf-8")
            for hidden in ("DirectHome", "ClueLink", "demo__", "confidence"):
                self.assertNotIn(hidden, prompt)
            key = p.read(out / "review_items.json")[0]["id"]
            row = {"id": key, "label": "U", "reason": "fixture"}
            for bad in ({key: None}, {"decisions": [row, row]}, {key: {"id": "other", "label": "C"}}):
                with self.assertRaises(ValueError):
                    decision_map(bad)
            decisions = self.base / "decisions.json"
            decisions.write_bytes(p.encode({"decisions": [row]}))
            second = score(self.run, cfg, reference, decisions)
            self.assertEqual(second["semantic_items_pending"], 0)
            self.assertTrue(all(v["U"] == 1 for v in p.read(second["report"])["all_30"]["arms"].values()))
            self.assertFalse((Path(second["report"]).parent / "review_prompts").exists())

    def test_http_contract_without_network(self):
        with self.assertRaises(ValueError):
            backends.endpoint_parts("http://example.com/chat")
        with self.assertRaises(ValueError):
            backends.endpoint_parts("https://key@example.com/chat")
        reader = backends.settings("http","demo-model","http://127.0.0.1:9999/v1/chat/completions",None,9)
        with patch.object(exp, "verify_release"):
            exp.init(self.run, reader, "", fixture=True)
        with exp.locked(self.run) as cfg, patch("http.client.HTTPConnection") as conn:
            req = exp.task_for(self.run, cfg, exp.plan(cfg)[0]).request
            resp = conn.return_value.getresponse.return_value
            resp.status = 200
            resp.read.return_value = p.encode({"choices":[{"message":{"content":p.encode(respond(req)).decode()}}]})
            self.assertEqual(exp.operate(self.run, cfg, "run")["completed"], 1)
            payload = json.loads(conn.return_value.request.call_args.kwargs["body"])
            self.assertEqual(payload, {"model":"demo-model","messages":[{"role":"user","content":req["prompt"]}],"stream":False})
            conn.return_value.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
