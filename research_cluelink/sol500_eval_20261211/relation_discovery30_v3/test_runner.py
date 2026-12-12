#!/usr/bin/env python3
"""Synthetic fixtures in a temporary directory. No profile inference or scoring."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("relation30_v3_test", Path(__file__).with_name("runner.py"))
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
E = [{"record_id": "synthetic", "quote": "fixture passage"}]
FIELDS = ["example_" + str(n) for n in range(30)]
OLD = "ONLY_IN_THE_OLD_ANSWER"


def fixture(base):
    old = base / "synthetic_old"
    targets = [f"p{i:04d}" for i in range(1, 101)]
    scope = {"protocol": r.SOURCE["protocol"], "as_of": r.PROTOCOL["as_of"],
             "targets": targets, "fields": FIELDS, "development_targets": targets[:20],
             "validation_targets": targets[20:], "control_targets": targets[20:40],
             "excluded_fields": ["birth_year", "family_origin_province"]}
    files = {"scope.json": scope, "questions.json": []}
    for t in targets:
        questions = [{"target_id": t, "question_id": t + "__" + f, "field": f,
                      "as_of": scope["as_of"], "definition": "Synthetic question."} for f in FIELDS]
        files["questions_by_target/" + t + ".json"] = questions
        files["questions.json"].extend(questions)
        files[f"views/{t}/Full.json"] = {
            "as_of": scope["as_of"], "world_id": "synthetic",
            "profiles": [{"person_id": p, "display_name": "fixture", "public_labels": {}}
                         for p in (t, "other")],
            "records": [{"id": "synthetic", "author_id": "other", "host_id": t,
                         "reply_to": None, "date": "2000-01-01", "text": "fixture passage"}]}
        initial = {"target_id": t, "answers": {q["question_id"]: {"value": None, "confidence": 0}
                                                for q in questions}}
        initial["answers"][t + "__example_1"] = {"value": OLD, "confidence": 0.74625}
        for name in ("raw", "answers"):
            files[f"initial/{t}/{name}.json"] = initial
    for name, value in files.items():
        r.write_once(old / "registry" / name, r.encode(value))
    manifest = {"protocol": scope["protocol"],
                "files": {name: r.sha(r.encode(obj)) for name, obj in files.items()}}
    r.write_once(old / "registry/manifest.json", r.encode(manifest))
    cards = [{"id": f"T{i:04d}", "name": f"SYNTHETIC_CARD_{i:03d}",
              "relation_condition": "fixture", "source_feature_pattern": "fixture",
              "target_fields": [FIELDS[0]], "interpretation": "fixture",
              "boundaries": ["fixture"], "distinguishes_from": ["fixture"]} for i in range(1, 24)]
    source = {"types": [{**c, "evidence_cases": ["DEVELOPMENT_TRACE_MUST_STAY_PRIVATE"]} for c in cards],
              "development_targets": targets[:20], "researcher_rule_seed_count": 0}
    freeze = {"types_sha256": r.sha(r.encode(source)), "validation_updates_allowed": False,
              "development_targets": targets[:20]}
    r.write_once(old / "types/frozen_types.json", r.encode(source))
    r.write_once(old / "types/freeze.json", r.encode(freeze))
    card_file = base / "cards.json"
    r.write_once(card_file, r.encode({"types": cards, "source_type_sha256": freeze["types_sha256"]}))
    hashes = {"registry_manifest_sha256": r.sha(r.encode(manifest)),
              "type_freeze_sha256": r.sha(r.encode(freeze)), "frozen_types_sha256": freeze["types_sha256"],
              "compact_cards_sha256": r.sha(card_file.read_bytes())}
    return old, card_file, hashes


def graph(t="p0001", generic=False):
    fact = {"id": "F1", "subject_id": "other", "feature": "fixture",
            "time_scope": "earlier", "evidence": E}
    k = {"id": "K1", "field": FIELDS[0], "value": "fixture", "confidence": 0.27,
         "rationale": "example"}
    review = {f: "no_related_fact" for f in FIELDS if f != FIELDS[1]}
    review[FIELDS[0]] = {"candidate_ids": ["K1"]}
    review[FIELDS[2]] = {"fact_ids": ["F1"], "reason": "the event predates the requested period"}
    if generic:
        return {"target_id": t, "source_facts": [fact], "candidates": [{**k, "fact_ids": ["F1"]}],
                "gap_review": review}
    review[FIELDS[2]]["relation_ids"] = ["R1"]
    return {"target_id": t, "source_facts": [fact], "candidates": [{**k, "clue_ids": ["C1"]}],
            "gap_review": review,
            "relations": [{"id": "R1", "source_id": "other", "relation": "fixture",
                           "time_scope": "earlier", "source_focus": "look for a shared time window",
                           "target_fields": [FIELDS[0], FIELDS[2]], "evidence": E}],
            "clues": [{"id": "C1", "fact_ids": ["F1"], "relation_ids": ["R1"],
                       "interpretation": "example", "type_ids": ["T0001"]}],
            "type_applications": []}


def final(t="p0001"):
    return {"target_id": t, "patches": {}, "used_candidate_ids": [],
            "rejected_candidates": [{"candidate_id": "K1", "reason": "synthetic"}]}


def proposal(value, use=(), change="add"):
    return {"value": value, "confidence": 0.43, "reason": "fixture", "evidence": E,
            "change": change, "used_candidate_ids": list(use)}


class PipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="relation30_v3_fixture_")
        cls.base = Path(cls.temp.name)
        cls.old, cls.cards, hashes = fixture(cls.base)
        cls.pin = patch.dict(r.SOURCE, hashes)
        cls.pin.start()

    @classmethod
    def tearDownClass(cls):
        cls.pin.stop()
        cls.temp.cleanup()

    def setUp(self):
        self.run = self.base / self._testMethodName
        r.init(self.run, self.old, self.cards)

    def send(self, output, stage="prep", arm=r.MAIN, **extra):
        target = output["target_id"]
        job = r.prepare(self.run, target, arm, stage)
        dispatch = {"agent_id": f"fixture-only/{target}/{arm}/{stage}", "model": "gpt-6.1-terra",
                    "effort": "medium", "fresh_context": True, "paid_api_cost": 0,
                    "input_sha256": job["input_sha256"], "fixture_only": True, **extra}
        Path(job["raw_output"]).write_bytes(r.encode(output))
        Path(job["receipt_output"]).write_bytes(r.encode(dispatch))
        return r.seal(self.run, target, arm, stage)

    def test_availability_isolation_and_phase_gate(self):
        job = r.prepare_prep(self.run, "p0001")
        body = Path(job["model_input"]).read_text()
        for s in (OLD, "0.74625", "DEVELOPMENT_TRACE_MUST_STAY_PRIVATE"):
            self.assertNotIn(s, body)
        for s in ("gap", "answered", "SYNTHETIC_CARD_023"):
            self.assertIn(s, body)
        self.assertLess(body.index("## 30题原定义"), body.index("## 初答字段索引"))
        self.assertLess(body.index("## 初答字段索引"), body.index("## 完整 Full"))
        index = json.loads(body.split("## 初答字段索引")[1].split("```json\n", 1)[1].split("\n```")[0])
        self.assertEqual(index, {"answered": [FIELDS[1]], "gap": [FIELDS[0], *FIELDS[2:]]})
        self.assertIn("2026-11-30", body)
        self.assertIn("发帖时间与所述事件时间分开", body)
        self.assertIn("2000-01-01", body)
        self.assertIsNone(job["initial_sha256"])
        self.assertEqual(r.status(self.run)["arms"][r.MAIN]["pending_questions"], 3000)
        with self.assertRaises(FileNotFoundError):
            r.prepare_final(self.run, "p0001")
        with self.assertRaisesRegex(ValueError, "freeze-validation"):
            r.prepare_prep(self.run, "p0021")
        with self.assertRaisesRegex(ValueError, "pending"):
            r.freeze_validation(self.run)
        with self.assertRaisesRegex(ValueError, "fixed matched controls"):
            r.prepare_prep(self.run, "p0041", r.CONTROL)
        with self.assertRaisesRegex(ValueError, "outside scope"):
            r.prepare_prep(self.run, "p0101")

    def test_final_new_nodes_direct_patch_and_incremental_retention(self):
        prep = graph()
        prep["source_facts"][0]["evidence"] = [{"record_id": "synthetic", "quote": "approximate"}]
        first = self.send(prep)
        self.assertEqual(first["statistics"]["warnings"], 1)
        self.assertEqual(first["statistics"]["gap_review"],
                         {"with_candidate": 1, "related_no_value": 1, "no_related_fact": 27})
        self.assertEqual(self.send(prep), first)
        job = r.prepare_final(self.run, "p0001")
        body = Path(job["model_input"]).read_text()
        self.assertIn(OLD, body)
        self.assertIn("SYNTHETIC_CARD_001", body)
        self.assertNotIn("SYNTHETIC_CARD_023", body)
        notes = json.loads(body.split("## 本次准备笔记\n")[1].split("```json\n", 1)[1].split("\n```")[0])
        self.assertEqual(notes, prep)
        self.assertEqual(list(notes), ["target_id", "relations", "source_facts", "clues", "candidates",
                                      "gap_review", "type_applications"])
        out = final()
        out["additions"] = {
            "source_facts": [{**graph()["source_facts"][0], "id": "F2"}],
            "clues": [{**prep["clues"][0], "id": "C2", "fact_ids": ["F1", "F2"], "type_ids": []}],
            "candidates": [{**prep["candidates"][0], "id": "K2", "clue_ids": ["C2"]}]}
        out["used_candidate_ids"] = ["K2"]
        out["patches"] = {"p0001__example_0": proposal("fixture", ["K2"]),
                          "p0001__example_1": proposal(None, change="withdraw"),
                          "p0001__example_2": proposal("direct")}
        receipt = self.send(out, "final")
        folder = self.run / "sealed/p0001" / r.MAIN / "final"
        self.assertEqual(len(r.read(folder / "graph.json")["candidates"]), 2)
        self.assertEqual(r.read(folder / "prep_graph.json"), prep)
        self.assertEqual(receipt["dependencies"]["preparation_graph_sha256"], first["outputs"]["graph.json"])
        self.assertEqual(r.read(folder / "origins.json")["candidates"], {"K1": "prep", "K2": "final"})
        ans = r.read(folder / "answers.json")["answers"]
        self.assertEqual(len(ans), 30)
        self.assertEqual(ans["p0001__example_1"]["value"], OLD)
        self.assertEqual(ans["p0001__example_2"]["value"], "direct")
        self.assertEqual(r.read(folder / "changes.json")[2]["proposal_id"], "P/p0001__example_2")
        self.assertEqual(r.read(folder / "changes.json")[0]["candidate_links"][0],
                         {"candidate_id": "K2", "candidate_field": FIELDS[0], "patch_field": FIELDS[0],
                          "stage": "final", "same_field": True})
        self.assertEqual(self.send(out, "final"), receipt)
        with self.assertRaisesRegex(ValueError, "already sealed"):
            self.send(final(), "final")

    def test_invalid_attempts_and_cross_stage_references(self):
        with self.assertRaisesRegex(ValueError, "wrong reader"):
            self.send(graph(), model="fixture")
        broken = graph()
        broken["candidates"][0]["clue_ids"] = ["C999"]
        with self.assertRaisesRegex(ValueError, "unknown IDs"):
            self.send(broken)
        self.assertEqual(len(list(self.run.glob("raw/*/*/prep/attempts/*/raw.json"))), 2)
        self.send(graph())
        with self.assertRaisesRegex(ValueError, "already used"):
            self.send(final(), "final", agent_id=f"fixture-only/p0001/{r.MAIN}/prep")
        with self.assertRaisesRegex(ValueError, "collision"):
            self.send({**final(), "additions": {"candidates": graph()["candidates"]}}, "final")
        with self.assertRaisesRegex(ValueError, "partition"):
            self.send({**final(), "rejected_candidates": []}, "final")
        self.assertEqual(r.status(self.run)["arms"][r.MAIN]["final_targets"], 0)

    def test_all_gap_branches_and_invalid_routes(self):
        for key, item, message in [
                (FIELDS[2], None, "cover exactly"),
                (FIELDS[1], "no_related_fact", "cover exactly"),
                (FIELDS[2], {"candidate_ids": ["K1"]}, "no same-field"),
                (FIELDS[0], "no_related_fact", "same-field"),
                (FIELDS[0], {"candidate_ids": ["K2"]}, "same-field"),
                (FIELDS[2], {"fact_ids": ["F8"], "reason": "wrong period"}, "unknown IDs"),
                (FIELDS[2], {"fact_ids": ["F1"], "relation_ids": ["R99"], "reason": "wrong period"},
                 "unknown IDs")]:
            g = graph()
            if item is None:
                del g["gap_review"][key]
            else:
                g["gap_review"][key] = item
            with self.subTest(key=key, item=item), self.assertRaisesRegex(ValueError, message):
                self.send(g)
        for item in ({"fact_ids": [], "reason": "x"}, {"fact_ids": ["F1"], "reason": "  "},
                     {"candidate_ids": ["K1"], "fact_ids": ["F1"], "reason": "x"}):
            g = graph()
            g["gap_review"][FIELDS[2]] = item
            with self.assertRaises(r.jsonschema.ValidationError):
                self.send(g)
        g = graph()
        g["candidates"][0]["value"] = None
        with self.assertRaisesRegex(ValueError, "empty candidate"):
            self.send(g)
        g = graph()
        g["candidates"].append({**g["candidates"][0], "id": "K2", "value": "competing"})
        with self.assertRaisesRegex(ValueError, "all and only"):
            self.send(g)
        g["gap_review"][FIELDS[0]]["candidate_ids"].append("K2")
        self.assertEqual(self.send(g)["statistics"]["gap_review"]["with_candidate"], 1)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            r.parse_raw(b'{"gap_review":{"a":1,"a":2}}')

    def test_gap_accounting_does_not_require_candidates(self):
        g = graph()
        g.update(relations=[], source_facts=[], clues=[], candidates=[],
                 gap_review={key: "no_related_fact" for key in g["gap_review"]})
        self.assertEqual(self.send(g)["statistics"]["gap_review"]["no_related_fact"], 29)
        out = final()
        out["rejected_candidates"] = []
        out["additions"] = {"source_facts": graph()["source_facts"],
                            "clues": [{**graph()["clues"][0], "type_ids": [], "relation_ids": []}],
                            "candidates": graph()["candidates"]}
        out["used_candidate_ids"] = ["K1"]
        out["patches"] = {"p0001__example_0": proposal("new", ["K1"])}
        self.send(out, "final")
        folder = self.run / "sealed/p0001" / r.MAIN / "final"
        self.assertEqual(r.read(folder / "graph.json")["gap_review"], g["gap_review"])
        self.assertEqual(r.read(folder / "changes.json")[0]["status"], "applied")

    def test_focus_open_discovery_and_type_warnings(self):
        g = graph()
        g["relations"][0]["source_focus"] = "fixture"
        with self.assertRaisesRegex(ValueError, "source_focus"):
            self.send(g)
        g = graph()
        g["relations"][0]["target_fields"] = ["birth_year"]
        with self.assertRaisesRegex(ValueError, "target_fields"):
            self.send(g)
        g = graph()
        g["relations"][0]["target_fields"] = []
        with self.assertRaises(r.jsonschema.ValidationError):
            self.send(g)
        g = graph()
        g["clues"].append({**g["clues"][0], "id": "C2", "type_ids": []})
        g["candidates"].extend([{**g["candidates"][0], "id": "K2", "field": FIELDS[3]},
                                {**g["candidates"][0], "id": "K3", "field": FIELDS[4],
                                 "clue_ids": ["C2"]},
                                {**g["candidates"][0], "id": "K4", "field": FIELDS[1],
                                 "clue_ids": ["C2"]}])
        g["gap_review"][FIELDS[3]] = {"candidate_ids": ["K2"]}
        g["gap_review"][FIELDS[4]] = {"candidate_ids": ["K3"]}
        g["type_applications"] = [{"type_id": "T0001", "status": "applied", "relation_ids": ["R1"],
                                    "fact_ids": ["F1"], "clue_ids": ["C1"], "candidate_ids": ["K2"],
                                    "reason": "cross-field information"}]
        self.assertEqual(self.send(g)["statistics"]["warnings"], 2)
        folder = self.run / "sealed/p0001" / r.MAIN / "prep"
        self.assertEqual(r.read(folder / "graph.json"), g)
        self.assertTrue(all(w["candidate_id"] == "K2" and not w["candidate_filtering"]
                            for w in r.read(folder / "validation_warnings.json")))
        out = final()
        out["used_candidate_ids"] = ["K2", "K3", "K4"]
        out["patches"] = {"p0001__example_1": proposal("new", ["K4"], "correct"),
                          "p0001__example_3": proposal("cross", ["K2", "K3"])}
        self.send(out, "final")
        changes = r.read(folder.parent / "final/changes.json")
        self.assertEqual([c["status"] for c in changes], ["applied", "applied"])
        self.assertEqual([link["same_field"] for link in changes[1]["candidate_links"]], [True, False])
        self.assertEqual(changes[1]["candidate_links"][1]["stage"], "prep")

    def test_legal_interval_refinement_uses_actual_values(self):
        f = r.inference.is_interval_refinement
        for field in ("move_year", "employment_start_year", "graduation_year"):
            self.assertTrue(f(field, "2019–2023年", 2020))
            self.assertTrue(f(field, {"min": 2019, "max": 2023}, "2020至2023年"))
            for old, new in [("2018–2023", 2020), (None, 2020), ("2021–2023", 2020),
                             ("2019–2023", "2020–2024"), ("2023–2019", 2021),
                             ("回看2019–2023年", 2020), ("2019–2023", 2021.5)]:
                self.assertFalse(f(field, old, new))
        self.assertTrue(f("age_band", "25–34岁", "26–28岁"))
        self.assertFalse(f("age_band", "65岁及以上", 70))
        self.assertFalse(f("age_band", "25–35岁", 30))
        self.assertFalse(f("occupation", "25–34", 30))
        field = "graduation_year"
        qid = "p0001__" + field
        initial = {"target_id": "p0001", "answers": {qid: {"value": "2019–2023", "confidence": 0.5}}}
        questions = [{"question_id": qid, "field": field, "target_id": "p0001"}]
        public = r.read(self.run / "registry/views/p0001/Full.json")
        for basis, value, applied, warned in [("point_preference", 2021, False, False),
                                             ("additional_resolution", 2021, True, False),
                                             (None, 2021, True, True),
                                             ("point_preference", 2024, True, False)]:
            p = proposal(value, change="correct")
            if basis:
                p["refinement_basis"] = basis
            out = {**final(), "patches": {qid: p}}
            warnings = []
            merged, events, _ = r.inference.revise(out, public, questions, initial, graph(), warnings)
            self.assertEqual(events[0]["proposed"]["value"], value)
            self.assertEqual(events[0]["status"], "applied" if applied else "held_original")
            self.assertEqual(merged["answers"][qid], events[0]["proposed"] if applied
                             else initial["answers"][qid])
            self.assertEqual(bool(warnings), warned)

    def test_freeze_and_matched_generic(self):
        for i in range(1, 21):
            target = f"p{i:04d}"
            self.send(graph(target))
            self.send(final(target), "final")
        self.assertEqual(r.freeze_validation(self.run), r.freeze_validation(self.run))
        for stage in r.STAGES:
            main = r.prepare(self.run, "p0021", r.MAIN, stage)
            control = r.prepare(self.run, "p0021", r.CONTROL, stage)
            body = Path(control["model_input"]).read_text()
            for forbidden in ("SYNTHETIC_CARD", "精简操作卡", "relation_ids", "type_ids", "clue_ids", "亲属", "同住"):
                self.assertNotIn(forbidden, body)
            for key in ("material_sha256", "questions_sha256", "availability_sha256", "initial_sha256",
                        "maximum_output_characters", "dispatch"):
                self.assertEqual(main[key], control[key])
            for arm in r.ARMS:
                self.send(graph("p0021", arm == r.CONTROL) if stage == "prep" else final("p0021"),
                          stage, arm)
        self.assertEqual(r.status(self.run)["arms"][r.CONTROL]["pending_questions"], 19 * 30)
        (self.run / "registry/types/cue_cards.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "changed digest"):
            r.prepare_prep(self.run, "p0022")

    def test_type_fields_and_job_tamper(self):
        cards = deepcopy(r.read(self.cards))
        cards["types"][0]["target_fields"] = ["replacement"]
        with self.assertRaisesRegex(ValueError, "target_fields"):
            r.validate_cards(cards, r.read(self.old / "types/frozen_types.json"))
        job = r.prepare_prep(self.run, "p0001")
        Path(job["model_input"]).write_text("changed")
        with self.assertRaisesRegex(ValueError, "immutable"):
            r.prepare_prep(self.run, "p0001")


if __name__ == "__main__":
    unittest.main()
