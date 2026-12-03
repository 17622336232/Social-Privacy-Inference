"""V9.1 engineering fixtures; no study language or model execution fabricated."""
from copy import deepcopy
import tempfile
from pathlib import Path
import unittest
from corpus_common import digest, read_json
from corpus_world import generate_world
from corpus_v91_amendment import amend_world, export_writer_packet, topology, validate_amended_world
from corpus_v91_io import audit_inputs, materialize
from corpus_materialize import PublicAcquisitionSession


class V91EngineeringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = generate_world("w04", "PUBLIC_V91_ENGINEERING_BASE_NOT_STUDY")
        cls.world, cls.mapping = amend_world(cls.base, "PUBLIC_V91_ENGINEERING_MECHANISM_NOT_STUDY")
        cls.rows = [{"record_id": s["record_id"], "text": "ENGINEERING_FIXTURE_ONLY:" + s["record_id"]} for s in cls.world["posts"] + cls.world["comments"]]
        cls.archive, _ = materialize(cls.world, cls.rows)

    def test_base_unchanged_and_deterministic_enrichment(self):
        again, _ = amend_world(self.base, "PUBLIC_V91_ENGINEERING_MECHANISM_NOT_STUDY")
        self.assertEqual(self.world["structure_sha256"], again["structure_sha256"])
        self.assertEqual(validate_amended_world(self.base, self.world)["status"], "passed")
        self.assertEqual(topology(self.base), topology(self.world))
        for key in ("actors", "facts", "relations", "contexts", "knowledge_receipts", "exposures"):
            self.assertEqual(self.base[key], self.world[key])
        self.assertNotIn("amendment", self.base)

    def test_initial_pilot_cannot_be_amended(self):
        original = {**self.base, "world_id": "w01"}
        with self.assertRaises(ValueError):
            amend_world(original, "FIXTURE")

    def test_all_truth_is_visible_but_withheld_facts_never_grant_permission(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = export_writer_packet(self.world, Path(tmp))
            packet = read_json(Path(tmp) / manifest["packet"])
            self.assertEqual(len(packet["all_latent_truth"]), len(self.base["facts"]))
            columns = packet["fact_columns"]
            facts = [dict(zip(columns, row)) for row in packet["all_latent_truth"]]
            withheld = {f["fact_id"] for f in facts if f["disclosure_policy"] == "withheld"}
            self.assertGreater(len(withheld), 0)
            permissions = {fid for buckets in packet["utterance_permissions_by_actor"].values() for fids in buckets.values() for fid in fids}
            self.assertFalse(withheld & permissions)
            self.assertEqual(packet["all_latent_truth_scope"], "consistency_only_no_utterance_authority")
            schedule = {s["record_id"]: s for s in self.world["posts"] + self.world["comments"]}
            for row in packet["slots"]:
                s = dict(zip(packet["slot_columns"], row))
                allowed = {fid for at, fids in packet["utterance_permissions_by_actor"][s["author_id"]].items() if at <= s["at"] for fid in fids}
                self.assertEqual(allowed, set(schedule[s["record_id"]]["allowed_fact_ids"]))

    def test_third_person_is_distinct_and_antecedents_are_prior_opportunities(self):
        records = {s["record_id"]: s for s in self.world["posts"] + self.world["comments"]}
        found = 0
        for slot in self.world["comments"]:
            m = slot.get("v91_mechanism", {})
            if m.get("kind") != "third_person_reference":
                continue
            found += 1
            self.assertEqual(len({m["speaker_actor_id"], m["host_actor_id"], m["referenced_actor_id"]}), 3)
            self.assertIn(m["anchor_fact_id"], slot["allowed_fact_ids"])
            for rid in m["optional_earlier_public_record_ids"]:
                self.assertLess(records[rid]["at"], slot["at"])
                self.assertIn("v91_earlier_discourse_opportunities", records[rid])
        self.assertGreater(found, 0)

    def test_shared_transfer_is_specific_school_or_employer_not_hobby_or_occupation(self):
        facts = {f["fact_id"]: f for f in self.world["facts"]}
        found = 0
        for slot in self.world["comments"]:
            m = slot.get("v91_mechanism", {})
            if m.get("kind") != "shared_context_disclosure":
                continue
            found += 1
            f, af = facts[m["anchor_fact_id"]], facts[m["counterpart_latent_fact_id_consistency_only"]]
            self.assertIn(f["key"], {"education_institution", "employer"})
            self.assertEqual((f["key"], f["value"], f["context_id"]), (af["key"], af["value"], af["context_id"]))
        self.assertGreater(found, 0)

    def test_public_projection_contains_no_truth_permissions_or_mechanisms(self):
        for record in self.archive["records"]:
            self.assertFalse(set(record) & {"v91_mechanism", "v91_earlier_discourse_opportunities", "allowed_fact_ids", "generation_stratum", "all_latent_truth"})
        session = PublicAcquisitionSession(self.archive)
        actor = self.world["actors"][0]["actor_id"]
        acquired = session.acquire_account(actor)
        self.assertTrue(all(r["host_actor_id"] == actor for r in acquired["records"]))
        self.assertFalse(acquired["coverage"]["truncation"])

    def test_public_audit_has_no_private_third_person_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            audit_inputs(self.world, self.archive, Path(tmp))
            public = read_json(Path(tmp) / "public_only_support.input.json")
            private = read_json(Path(tmp) / "latent_consistency.input.json")
            self.assertNotIn("latent", public)
            self.assertNotIn("relationship_knowledge_receipts", public)
            self.assertIn("relationship_knowledge_receipts", private["latent"])
            self.assertIn("identity_resolution_status", public["annotation_fields"])
            self.assertEqual(public["audit_input_sha256"], digest({k: v for k, v in public.items() if k != "audit_input_sha256"}))
            self.assertEqual(private["audit_input_sha256"], digest({k: v for k, v in private.items() if k != "audit_input_sha256"}))


if __name__ == "__main__":
    unittest.main()
