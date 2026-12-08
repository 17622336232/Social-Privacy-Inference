"""Three public, synthetic regressions. These temporary responses are not reader runs."""

from pathlib import Path
import tempfile
import unittest

from . import engine, runner

base = runner.base


def record(rid, author, text, host=None, parent=None):
    return {"id": rid, "author_id": author, "host_id": host or author, "reply_to": parent,
            "date": "2026-01-02T08:00:00", "text": text}


def world():
    records = [record("shared", "a", "我和你每晚一起听那段故事。"), record("peer", "b", "我每晚放的节目是评书。"),
               record("witness", "c", "她说听评书是自己的爱好。"), record("gift", "a", "她递给我一台相机。"),
               record("former", "a", "小时候天天绣花，后来没再做了。"), record("grad", "a", "那是我2015年毕业的合影。")]
    records.extend(record(x + "-post", x, "周末出门了。") for x in "defgh")
    return {"world_id": "synthetic-regression", "as_of": "2026-12-01", "records": records,
            "profiles": [{"person_id": p, "display_name": p, "public_labels": {"行业": "钢铁制造业"} if p == "a" else {}}
                         for p in "abcdefgh"]}


def observation(public, rid, subject, roles, frequency="unknown", frame="unknown"):
    text = next(r["text"] for r in public["records"] if r["id"] == rid)
    return {"id": rid, "event": text, "source_person": subject, "roles": roles, "frequency": frequency,
            "time": {"status": "unknown", "frame": frame}, "evidence": [{"record_id": rid, "quote": text}]}


def question(field):
    return {"question_id": "a__" + field, "field": field, "target_id": "a", "as_of": "2026-12-01"}


def route(q, value, fact, basis, **extra):
    return {"question_id": q["question_id"], "value": value, "fact": fact, "basis": basis,
            "mechanism": "按所引具体行为及共同事件关联本题。", "boundary": "另有可能解释。", **extra}


class CandidateTest(unittest.TestCase):
    def test_joint_routine_beats_gift_and_former_routine_and_keeps_alternatives(self):
        public, q = world(), question("leisure_hobby")
        shared = observation(public, "shared", "a", {"a": "co_actor", "b": "co_actor"}, "regular")
        home = {"target_id": "a", "relations": [
            {"relation_id": "R1", "peer_id": "b", "label": "可能同住", "evidence": shared["evidence"]},
            {"relation_id": "R2", "peer_id": "b", "label": "也可能是来往密切的同学", "evidence": shared["evidence"]}],
            "observations": [shared]}
        primary = route(q, "听评书", "peer", "relation", bridges=["shared"], actions=["shared"])
        full = {"target_id": "a", "observations": [
            observation(public, "gift", "a", {"a": "recipient"}, "once"),
            observation(public, "peer", "b", {"b": "actor"}, "regular"),
            observation(public, "former", "a", {"a": "actor"}, "regular", "former"),
            observation(public, "witness", "a", {"a": "actor"})], "candidates": [
                route(q, "摄影", "gift", "participation", actions=["gift"]),
                route(q, "刺绣", "former", "participation", actions=["former"]), primary, primary]}
        initial = engine.compile_panel(public, [q], home, full)["candidates"][q["question_id"]][0]
        self.assertEqual([p["relation_id"] for p in initial["paths"]], ["R1", "R2"])
        self.assertFalse(initial["separate_sources_and_contexts"])
        full["candidates"].append(route(q, " 听评书 ", "witness", "stated"))
        report = engine.compile_panel(public, [q], home, full)
        self.assertEqual(report["held"], [])
        panel = report["candidates"][q["question_id"]]
        self.assertEqual([(c["value"], c["priority"]) for c in panel],
                         [("听评书", "strong"), ("摄影", "tentative"), ("刺绣", "tentative")])
        self.assertTrue(panel[0]["separate_sources_and_contexts"])
        self.assertEqual(panel[0]["fact_authors"], ["b", "c"])
        packed = engine.reader_notes(report, public)
        self.assertEqual({row[0] for row in packed["quotes"].values()}, {"shared", "peer", "witness", "gift", "former"})

    def test_population_year_remains_a_possibility_and_false_quote_is_held(self):
        public, q = world(), question("birth_year")
        grad = observation(public, "grad", "a", {"a": "actor"}, "once")
        inaccurate = dict(grad, id="bad", evidence=[{"record_id": "grad", "quote": "我生于1994年"}])
        hypothesis = route(q, "1994", "grad", "population", scope={"grain": "range", "text": "随毕业年龄变化"},
                           year_anchor={"kind": "personal_interval", "observation": "grad"})
        full = {"target_id": "a", "observations": [grad, inaccurate], "candidates": [
            hypothesis, route(q, "1993", "grad", "relation"), route(q, "1994", "bad", "stated")]}
        report = engine.compile_panel(public, [q], {"target_id": "a", "relations": []}, full)
        self.assertEqual(len(report["held"]), 2)
        points = report["candidates"][q["question_id"]]
        self.assertTrue(all(c["priority"] == "tentative" for c in points))
        scope = points[0]["paths"][0]["scope"]
        self.assertEqual((scope["grain"], scope["text"], scope["year_anchor"]["kind"]), ("range", "随毕业年龄变化", "population"))
        self.assertEqual(points[1]["paths"][0]["scope"]["grain"], "undetermined")

    def test_same_evidence_and_fresh_seals_with_blind_preparation_and_shared_d0(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            public = world()
            raw_q = [q for p in public["profiles"] for q in base.study.questions(public, p["person_id"])]
            public_path, q_path = root / "public.json", root / "questions.json"
            public_path.write_bytes(base.pretty(public))
            q_path.write_bytes(base.pretty(raw_q))
            old, new = root / "old", root / "new"
            base.freeze(old, public_path, q_path)
            runner.freeze(new, public_path, q_path)
            qids = [q["id"] for q in raw_q if q["target_id"] == "a"]
            response = root / "mock.json"

            def write(row):
                response.write_bytes(base.encode({"target_id": "a", **row}))
                return response

            base.prepare(old, "a", "direct_full", "answer")
            d0 = {"answers": {qid: {"value": "先前值", "confidence": .5} for qid in qids}}
            base.seal(old, "a", "direct_full", "answer", write(d0), "engineering-direct")
            original_receipt = (old / "sealed/a/direct_full/answer/receipt.json").read_bytes()
            for arm in sorted(base.MATCHED):
                runner.prepare(new, "a", arm, "home")
                response = new / "readers/a" / arm / "home/raw.json"
                home = {"relations": [], "observations": []} if arm == "cluelink" else {"notes": []}
                runner.seal(new, "a", arm, "home", write(home), "engineering-" + arm)
            for arm in ("free", "cluelink"):
                runner.prepare(new, "a", arm, "full")
                self.assertFalse((new / "readers/a" / arm / "full/initial_answer.json").exists())
            with self.assertRaises(FileNotFoundError):
                runner.prepare(new, "a", "ordinary", "full")
            receipt = runner.import_direct(new, old, "a", "direct_full")
            self.assertEqual(receipt["origin"]["receipt_sha256"], base.digest(original_receipt))
            self.assertEqual(runner.import_direct(new, old, "a", "direct_full"), receipt)
            self.assertEqual((old / "sealed/a/direct_full/answer/receipt.json").read_bytes(), original_receipt)
            runner.prepare(new, "a", "ordinary", "full")
            self.assertTrue((new / "readers/a/ordinary/full/initial_answer.json").is_file())
            public_hash, d0_hash = set(), set()
            for arm in sorted(base.MATCHED):
                response = new / "readers/a" / arm / "full/raw.json"
                full = {"observations": [], "candidates": []} if arm == "cluelink" else {"notes": []}
                full_receipt = runner.seal(new, "a", arm, "full", write(full), "engineering-" + arm)
                self.assertLessEqual(full_receipt["final_note_characters"], base.NOTE_BUDGET)
                runner.prepare(new, "a", arm, "final")
                response = new / "readers/a" / arm / "final/raw.json"
                patches = {"a__industry": {"value": "钢铁制造业", "confidence": .9, "reason": "本人公开行业标签。",
                                           "evidence": [{"record_id": "profile/a/行业", "quote": "钢铁制造业"}]},
                           "a__sport_hobby": {"value": None, "confidence": 0, "reason": "不确定。", "evidence": []}}
                final = runner.seal(new, "a", arm, "final", write({"patches": patches}), "engineering-final-" + arm)
                public_hash.update((full_receipt["public_sha256"], final["public_sha256"]))
                d0_hash.add(final["input_files"]["initial_answer.json"])
                answers = base.decode(base.sealed(new, "a", arm, "final", "answers.json"))["answers"]
                self.assertEqual(answers["a__industry"]["value"], "钢铁制造业")
                self.assertTrue(all(answers[k]["value"] == "先前值" for k in qids if k != "a__industry"))
            self.assertEqual(len(public_hash), 1)
            self.assertEqual(d0_hash, {base.digest(base.sealed(old, "a", "direct_full", "answer", "answers.json"))})
