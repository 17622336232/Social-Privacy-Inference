"""Counterexample fixtures for V9.2 temporal, disclosure and public-boundary risks.

Every generated object is a disposable fixture. Mechanical token strings used
in a projection test are not natural-language corpus records and are never saved.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from corpus_common import digest
from corpus_materialize import public_projection, validate_public_archive, PublicAcquisitionSession
from corpus_v92_world import Builder, generate_world, remap_strings, shared_reference_span, stamp
from corpus_v92_validate import validate_world, slot_permissions
from corpus_v92_authoring import export_writer_packet, make_writer_packet
from corpus_v92_config import public_ontology, FIELDS
from corpus_v92_codec import AuthorCodec, load_author_views, expand_submission
from reader_dictionary_views import Decoder
from corpus_v92_io import (materialize, build_registered_world, source_hashes, validate_freeze,
    validate_logical_repair, retry_logical_build, REGISTERED_ALLOCATIONS, LOGICAL_REPAIR_ID)

SEED = "disposable-fixture-only-20261204-not-a-study-seed"


def rehash(world):
    world["publication_schedule_sha256"] = digest(world["posts"]+world["comments"])
    world["structure_sha256"] = digest({k:v for k,v in world.items() if k != "structure_sha256"})
    return world


def identity_free(world):
    """Compare underlying histories/topology while deliberately ignoring names."""
    w=deepcopy(world)
    for a in w["actors"]:
        a.pop("display_name"); a.pop("handle")
    cross={**w["identity_crosswalk_private"],**w["record_crosswalk_private"]}
    w=remap_strings(w,cross)
    for key in ("world_id","structure_sha256","publication_schedule_sha256","identity_crosswalk_private","record_crosswalk_private"):
        w.pop(key)
    w["actors"].sort(key=lambda a:a["actor_id"])
    return w


class V92RiskFixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=generate_world("fixture_smoke_v92",SEED)

    def reject(self,world,fragment):
        report=validate_world(rehash(world))
        self.assertEqual(report["status"],"failed")
        self.assertTrue(any(fragment in e for e in report["errors"]),report["errors"])

    def test_complete_logic_and_zero_language(self):
        report=validate_world(self.world)
        self.assertEqual(report["status"],"passed",report["errors"])
        self.assertEqual(report["counts"]["actual_language_records"],0)
        self.assertEqual(len(self.world["posts"]),300)
        self.assertEqual(len(self.world["comments"]),750)
        self.assertIsNone(self.world["targets"])

    def test_identity_seed_cannot_change_truth_roles_or_exposure(self):
        other=generate_world("fixture_smoke_v92",SEED,identity_seed="independent-disposable-public-permutation")
        self.assertEqual(identity_free(self.world),identity_free(other))
        self.assertNotEqual({a["actor_id"] for a in self.world["actors"]},{a["actor_id"] for a in other["actors"]})
        self.assertEqual(validate_world(other)["status"],"passed")

    def test_credential_is_completed_history_not_planned_degree(self):
        w=deepcopy(self.world)
        f=next(f for f in w["facts"] if f["key"]=="attained_education" and f["value"]=="高中")
        f["value"]="博士"
        self.reject(w,"Attainment must follow actual completed credentials")

    def test_future_knowledge_is_not_licensed_by_a_valid_actor(self):
        w=deepcopy(self.world)
        p=w["utterance_permissions"][0]
        k=next(k for k in w["knowledge_receipts"]+w["relationship_knowledge_receipts"] if k["receipt_id"]==p["knowledge_receipt_id"])
        k["known_since"]="2035-01-01T00:00:00Z";p["known_since"]=k["known_since"]
        self.reject(w,"Knowledge is future or predates")

    def test_G_restriction_cannot_be_bypassed_by_alter_knowledge(self):
        w=deepcopy(self.world)
        p=next(p for p in w["utterance_permissions"] if p["route"]=="alter_testimony")
        next(f for f in w["facts"] if f["fact_id"]==p["item_id"])["global_direct_restriction"]=True
        self.reject(w,"Globally direct-restricted item has an utterance license")

    def test_self_withholding_does_not_cancel_valid_alter_license(self):
        # Witness fixture only, never an acceptance quota for actual worlds.
        self_items={p["item_id"] for p in self.world["utterance_permissions"] if p["route"]=="self_statement"}
        p=next(p for p in self.world["utterance_permissions"] if p["route"]=="alter_testimony" and p["item_id"] not in self_items)
        f=next(f for f in self.world["facts"] if f["fact_id"]==p["item_id"])
        self.assertNotEqual(p["speaker_actor_id"],f["owner_actor_id"])
        self.assertFalse(f["global_direct_restriction"])
        slot={"author_id":p["speaker_actor_id"],"at":self.world["config"]["snapshot_at"],"permitted_routes":["alter_testimony"]}
        self.assertIn(p["permission_id"],{q["permission_id"] for q in slot_permissions(self.world,slot)})

    def test_shared_context_license_stays_speaker_owned_and_context_specific(self):
        s=deepcopy(next(s for s in self.world["comments"] if s.get("mechanism_opportunity",{}).get("kind")=="shared_context_disclosure"))
        s["permitted_routes"]=["shared_context_self_statement"]
        allowed=slot_permissions(self.world,s)
        facts={f["fact_id"]:f for f in self.world["facts"]}
        self.assertTrue(allowed)
        self.assertTrue(all(facts[p["item_id"]]["owner_actor_id"]==s["author_id"] for p in allowed))
        anchor=s["mechanism_opportunity"]["anchor_permission_id"]
        self.assertIn(anchor,{p["permission_id"] for p in allowed})
        s["mechanism_opportunity"]["shared_context_id"]="absent-context"
        self.assertNotIn(anchor,{p["permission_id"] for p in slot_permissions(self.world,s)})

    def test_ended_license_is_explicitly_historical_and_earlier_access_is_blocked(self):
        facts={f["fact_id"]:f for f in self.world["facts"]}
        p=next(p for p in self.world["utterance_permissions"] if p["item_type"]=="fact" and p["route"]=="self_statement" and facts[p["item_id"]]["valid_to"] is not None)
        slot={"author_id":p["speaker_actor_id"],"at":self.world["config"]["snapshot_at"],"permitted_routes":["self_statement"]}
        q=next(q for q in slot_permissions(self.world,slot) if q["permission_id"]==p["permission_id"])
        self.assertEqual(q["scope_at_slot"],"historical_only")
        slot["at"]="1900-01-01T00:00:00Z"
        self.assertNotIn(p["permission_id"],{q["permission_id"] for q in slot_permissions(self.world,slot)})

    def test_coworker_interval_must_be_inside_both_jobs(self):
        w=deepcopy(self.world)
        rel=next(r for r in w["relations"] if r["role"]=="coworker_of")
        rel["valid_from"]="1900-01-01T00:00:00Z"
        self.reject(w,"Role lacks actual shared-context interval")

    def test_parent_age_gap_is_not_hidden_by_valid_hashes(self):
        w=deepcopy(self.world)
        rel=next(r for r in w["relations"] if r["role"]=="parent_of")
        child=next(a for a in w["actors"] if a["actor_id"]==rel["b"])
        parent=next(a for a in w["actors"] if a["actor_id"]==rel["a"])
        parent["birth_year"]=child["birth_year"]-10
        self.reject(w,"Parent/child chronology invalid")

    def test_sibling_calendar_dates_cannot_hide_an_infeasible_interval(self):
        w=deepcopy(self.world)
        family=w["family_units_private"][0]
        children=[next(a for a in w["actors"] if a["actor_id"]==aid) for aid in family["children"]]
        children[0]["birth_at"]="1995-01-01T00:00:00Z"
        children[1]["birth_at"]="1995-02-01T00:00:00Z"
        self.reject(w,"Sibling dates imply neither twins")

    def test_exposure_context_sampling_is_independent_of_all_G_D_licenses(self):
        left=Builder("fixture_context_boundary_v92",SEED)
        left.life_histories();left.relationships();left.knowledge_and_disclosure()
        right=deepcopy(left)
        right.permissions=[]
        for row in right.facts+right.relations:row["global_direct_restriction"]=True
        left.schedule();right.schedule()
        self.assertEqual(left.exposures,right.exposures)
        keys=("record_id","author_id","host_actor_id","post_id","at","exposure_id",
              "comment_context_draw_private","comment_context_route_private","sampled_context_relation_id_private")
        self.assertEqual([{k:s[k] for k in keys} for s in left.comments],
                         [{k:s[k] for k in keys} for s in right.comments])
        self.assertFalse(any(s.get("mechanism_opportunity") for s in right.comments))
        self.assertEqual(len(right.comments),750)

    def test_housemate_own_residence_is_not_an_unbounded_current_transfer(self):
        rel=next(r for r in self.world["relations"] if r["role"]=="roommate_of")
        contexts={c["context_id"]:c for c in self.world["contexts"]}
        f=next(f for f in self.world["facts"] if f["owner_actor_id"]==rel["a"] and f["key"]=="current_city" and shared_reference_span(f,rel,contexts))
        self.assertEqual(shared_reference_span(f,rel,contexts),(rel["valid_from"],rel["valid_to"]))
        other=deepcopy(f);other["valid_from"]="2027-01-01T00:00:00Z"
        self.assertIsNone(shared_reference_span(other,rel,contexts))
        family=next(r for r in self.world["relations"] if r["role"]=="sibling_of")
        owncity=next(f for f in self.world["facts"] if f["owner_actor_id"]==family["a"] and f["key"]=="current_city")
        self.assertIsNone(shared_reference_span(owncity,family,contexts))

    def test_independent_role_expression_cannot_reuse_a_fact_license(self):
        w=deepcopy(self.world)
        s=next(s for s in w["comments"] if s.get("optional_relationship_permission_id"))
        s["optional_relationship_permission_id"]=next(p["permission_id"] for p in w["utterance_permissions"] if p["item_type"]=="fact")
        self.reject(w,"Optional role expression lacks its own dated")

    def test_concurrent_career_does_not_silently_become_full_time_study(self):
        w=deepcopy(self.world)
        e=next(e for e in w["education_episodes"] if e["attendance_mode"]=="part_time_continuing_education")
        e["attendance_mode"]="full_time"
        self.reject(w,"Concurrent work/study lacks permitted")

    def test_early_school_completion_and_dropout_wait_for_actual18thbirthday(self):
        for dropout in (False,True):
            with self.subTest(dropout=dropout):
                b=Builder("fixture_career_age_boundary_v92",SEED)
                aid=b.uid("person")
                a={"actor_id":aid,"birth_year":2001,"birth_at":"2001-01-15T00:00:00Z"}
                b.actors=[a];b.actor_map={aid:a}
                b.residence=[{"actor_id":aid,"start_at":a["birth_at"],"end_at":None,"city":b.cities[0]}]
                b.education=[{"actor_id":aid,"credential":"高中","start_at":"2015-09-01T00:00:00Z","end_at":"2018-07-01T00:00:00Z","completed":True}]
                if dropout:b.education.append({"actor_id":aid,"credential":"本科","start_at":"2018-09-01T00:00:00Z","end_at":"2018-12-01T00:00:00Z","completed":False})
                ordinary_randint=b.rng["life"].randint
                def fixed_career_delay(low,high):
                    return 30 if (low,high)==(30,365) else ordinary_randint(low,high)
                with patch.object(b.rng["life"],"randint",side_effect=fixed_career_delay):b.jobs(a)
                self.assertEqual(b.employment[0]["start_at"],"2019-01-15T00:00:00Z")

    def test_employment_validator_uses_actual_birthday_not_only_calendar_year(self):
        w=deepcopy(self.world)
        actors={a["actor_id"]:a for a in w["actors"]}
        e=next(e for e in w["employment_episodes"] if actors[e["actor_id"]]["birth_at"][5:10]!="01-01")
        e["start_at"]=stamp(actors[e["actor_id"]]["birth_year"]+18,1,1)
        self.reject(w,"Employment starts before actual18thbirthday")

    def test_imported_legacy_constants_are_inside_source_freeze(self):
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix="v92_dependency_freeze_") as directory:
            target=Path(directory)
            before=source_hashes(root)
            self.assertIn("src/corpus_world.py",before)
            self.assertIn("src/corpus_materialize.py",before)
            for name in before:
                (target/name).parent.mkdir(parents=True,exist_ok=True)
                (target/name).write_bytes((root/name).read_bytes())
            self.assertEqual(before,source_hashes(target))
            dependency=target/"src/corpus_world.py"
            dependency.write_bytes(dependency.read_bytes()+b"\n# disposable dependency mutation\n")
            self.assertNotEqual(before,source_hashes(target))

    def test_freeze_requires_all_seed_commitments_and_unchanged_global_ontology(self):
        root=Path(__file__).resolve().parents[1]
        from corpus_v92_config import DEFAULT_CONFIG
        with tempfile.TemporaryDirectory(prefix="v92_freeze_semantics_") as directory:
            target=Path(directory)
            for name in source_hashes(root):
                (target/name).parent.mkdir(parents=True,exist_ok=True)
                (target/name).write_bytes((root/name).read_bytes())
            design=target/"design/v9_2";design.mkdir(parents=True)
            for name in ("STUDY_REGISTRATION.json","FROZEN_DESIGNED_CONFIG.json","PUBLIC_ATTRIBUTE_ONTOLOGY.json"):
                (design/name).write_bytes((root/"design/v9_2"/name).read_bytes())
            seed="disposable-freeze-validation-only-never-generated"
            receipt={"status":"ROOT_REVIEWED_SOURCE_AND_CONFIG_FREEZE","config_sha256":digest(DEFAULT_CONFIG),
                "source_raw_sha256":source_hashes(target),"registration_raw_sha256":hashlib.sha256((design/"STUDY_REGISTRATION.json").read_bytes()).hexdigest(),
                "world_seed_commitments":{w:hashlib.sha256((seed if w=="w12" else "placeholder-not-an-actual-seed").encode()).hexdigest() for w in REGISTERED_ALLOCATIONS}}
            # Validates only. It does not call generation or create any world.
            validate_freeze(target,receipt,"w12",seed)
            incomplete=deepcopy(receipt);incomplete["world_seed_commitments"].pop("w30")
            with self.assertRaisesRegex(ValueError,"nineteen world seeds"):
                validate_freeze(target,incomplete,"w12",seed)
            path=design/"PUBLIC_ATTRIBUTE_ONTOLOGY.json"
            data=json.loads(path.read_text());data["fields"][0]["values"].pop()
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,"configuration/ontology differs"):
                validate_freeze(target,receipt,"w12",seed)

    def test_logical_repair_retains_failure_same_seeds_and_only_one_reserved_attempt(self):
        # Synthetic guard metadata only; actual generation is mocked before entry.
        root=Path(__file__).resolve().parents[1]
        from corpus_v92_config import DEFAULT_CONFIG
        with tempfile.TemporaryDirectory(prefix="v92_same_seed_repair_guard_") as directory:
            target=Path(directory)
            for name in source_hashes(root):
                (target/name).parent.mkdir(parents=True,exist_ok=True)
                (target/name).write_bytes((root/name).read_bytes())
            design=target/"design/v9_2";design.mkdir(parents=True)
            for name in ("STUDY_REGISTRATION.json","FROZEN_DESIGNED_CONFIG.json","PUBLIC_ATTRIBUTE_ONTOLOGY.json"):
                (design/name).write_bytes((root/"design/v9_2"/name).read_bytes())
            amendment=design/"amendments"/LOGICAL_REPAIR_ID; (amendment/"prior_design").mkdir(parents=True)
            source_amendment=root/"design/v9_2/amendments"/LOGICAL_REPAIR_ID/"AMENDMENT_REGISTRATION.json"
            (amendment/"AMENDMENT_REGISTRATION.json").write_bytes(source_amendment.read_bytes())
            seed="disposable-guard-only-not-an-actual-world-seed"
            commitments={w:hashlib.sha256((seed if w=="w12" else "disposable-placeholder-"+w).encode()).hexdigest() for w in REGISTERED_ALLOCATIONS}
            prior=amendment/"prior_design/ROOT_SOURCE_CONFIG_FREEZE.json"
            prior.write_text(json.dumps({"status":"ROOT_REVIEWED_SOURCE_AND_CONFIG_FREEZE","world_seed_commitments":commitments}))
            failed={"world":{"allocation_id_private":"w12","private_seed_commitment_sha256":hashlib.sha256(seed.encode()).hexdigest(),"language_records_generated":0,"targets":None},"validation":{"status":"failed","errors":["Employment starts before adult history"]}}
            failure=target/"private/corpus_v9_2/failed_builds/w12.json";failure.parent.mkdir(parents=True);failure.write_text(json.dumps(failed));original=failure.read_bytes()
            freeze={"status":"ROOT_REVIEWED_SOURCE_AND_CONFIG_FREEZE","config_sha256":digest(DEFAULT_CONFIG),"source_raw_sha256":source_hashes(target),
                "registration_raw_sha256":hashlib.sha256((design/"STUDY_REGISTRATION.json").read_bytes()).hexdigest(),"world_seed_commitments":commitments}
            review={"status":"ROOT_REVIEWED_LOGICAL_REPAIR_SAME_RETAINED_SEED","amendment_id":LOGICAL_REPAIR_ID,"allocation_id":"w12",
                "failed_build_raw_sha256":hashlib.sha256(original).hexdigest(),"prior_freeze_raw_sha256":hashlib.sha256(prior.read_bytes()).hexdigest(),
                "amendment_registration_raw_sha256":hashlib.sha256((amendment/"AMENDMENT_REGISTRATION.json").read_bytes()).hexdigest(),
                "reviewed_current_freeze_sha256":digest(freeze),"retry_limit_per_allocation":1,"same_seed_commitments_required":True}
            validate_logical_repair(target,"w12",seed,freeze,review)
            with self.assertRaisesRegex(FileExistsError,"overwrite/re-draw"):
                build_registered_world(target,"w12",seed,freeze)
            changed=deepcopy(freeze);changed["world_seed_commitments"]["w30"]="f"*64
            changed_review=deepcopy(review);changed_review["reviewed_current_freeze_sha256"]=digest(changed)
            with self.assertRaisesRegex(ValueError,"nineteen retained seed commitments"):
                validate_logical_repair(target,"w12",seed,changed,changed_review)
            with patch("corpus_v92_io.generate_world",side_effect=RuntimeError("mechanical stop before any actual generation")) as generate:
                with self.assertRaisesRegex(RuntimeError,"mechanical stop before"):
                    retry_logical_build(target,"w12",seed,freeze,review)
                with self.assertRaises(FileExistsError):retry_logical_build(target,"w12",seed,freeze,review)
                self.assertEqual(generate.call_count,1)
            self.assertEqual(failure.read_bytes(),original)
            self.assertFalse((target/"private/corpus_v9_2/structures").exists())

    def test_complete_public_projection_and_no_unvisited_text(self):
        # In-memory mechanical marker strings, not social-media authored language.
        rows=[{"record_id":s["record_id"],"text":"MECHANICAL_TEST_ONLY:"+s["record_id"]} for s in self.world["posts"]+self.world["comments"]]
        archive,_=public_projection(self.world,rows);validate_public_archive(archive)
        self.assertEqual(set(archive["actors"][0]),{"actor_id","display_name","handle"})
        self.assertEqual(set(archive["records"][0]),{"record_id","record_type","author_id","host_actor_id","at","parent_record_id","post_id","text"})
        serialized=json.dumps(archive)
        for private_key in ("global_direct_restriction","disclosure_propensity","permission_id","context_id","private_seed","allocation_id_private"):
            self.assertNotIn(private_key,serialized)
        host=archive["actors"][0]["actor_id"];session=PublicAcquisitionSession(archive)
        page=session.acquire_account(host);expected={r["record_id"] for r in archive["records"] if r["host_actor_id"]==host}
        self.assertEqual({r["record_id"] for r in page["records"]},expected)
        self.assertEqual({r["record_id"] for r in session.acquired_packet()["records"]},expected)
        self.assertFalse(page["coverage"]["truncation"])
        self.assertTrue(all(set(a)=={"actor_id","display_name","handle"} for a in page["linked_accounts"]))
        with self.assertRaisesRegex(ValueError,"fixtures cannot be materialized"):
            materialize(self.world,rows)

    def test_writer_views_restore_complete_truth_and_route_licenses(self):
        with tempfile.TemporaryDirectory(prefix="v92_fixture_writer_") as directory:
            manifest=export_writer_packet(self.world,Path(directory)/"authoring")
            self.assertTrue(manifest["read_views"]["lossless_roundtrip_verified"])
            packet=make_writer_packet(self.world)
            self.assertEqual(packet["counts"]["required_language_records"],1050)
            self.assertEqual(packet["counts"]["permission_buckets"],50)
            self.assertEqual(len(packet["all_latent_truth"]),len(self.world["facts"]))
            self.assertNotIn("allocation_id_private",packet)
            self.assertNotIn("identity_crosswalk_private",packet)
            for row in manifest["read_views"]["files"]:
                path=Path(directory)/"authoring/read_views"/row["file"]
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),row["raw_sha256"])
                self.assertLessEqual(row["unicode_chars"],11001)
            self.assertEqual(len(packet["education_episodes_consistency_only"]),len(self.world["education_episodes"]))
            dictionary=Path(directory)/"authoring/dictionary_views"
            self.assertEqual(load_author_views(dictionary),packet)
            self.assertEqual(packet["contexts_consistency_only"],self.world["contexts"])
            spec=json.loads((dictionary/"manifest.json").read_text())
            self.assertLessEqual(len((dictionary/"manifest.json").read_text()),11000)
            self.assertTrue(all(len((dictionary/name).read_text())<=11000 for name in spec["read_order"]))

    def test_author_dictionary_escapes_literal_reference_syntax(self):
        value={"literal_arrays":[["@O",0,"@S0"],["@L",0],["@D0","@@literal"]],
               "same":{"x":"@S0","y":"中文 narrative unchanged"},
               "repeat":[{"x":"@S0","y":"中文 narrative unchanged"}]*3}
        self.assertEqual(Decoder(AuthorCodec(value).bundle()).decode(),value)

    def test_author_aliases_expand_only_record_ids_and_never_prose(self):
        packet=make_writer_packet(self.world);codec=AuthorCodec(packet)
        index=packet["slot_columns"].index("record_id")
        expected=[row[index] for row in packet["slots"]]
        aliases={value:"@S"+str(i) for i,value in enumerate(codec.strings)}
        literal='MECHANICAL_TEST_ONLY—保留\n引号" & @literal'
        authored=[{"record_id":aliases[rid],"text":literal} for rid in expected]
        with tempfile.TemporaryDirectory(prefix="v92_alias_boundary_") as directory:
            export_writer_packet(self.world,Path(directory)/"authoring")
            views=Path(directory)/"authoring/dictionary_views"
            expanded=expand_submission(views,authored)
            self.assertEqual([r["record_id"] for r in expanded],expected)
            self.assertEqual([r["text"] for r in expanded],[r["text"] for r in authored])
            invalid=deepcopy(authored);invalid[0]["record_id"]=aliases[self.world["facts"][0]["fact_id"]]
            with self.assertRaisesRegex(ValueError,"unique original scheduled record"):
                expand_submission(views,invalid)
            invalid=deepcopy(authored);invalid[0]["text"]="Private alias @S12"
            with self.assertRaisesRegex(ValueError,"may not appear in public prose"):
                expand_submission(views,invalid)
            path=views/"core.json";path.write_text(path.read_text()+" ")
            with self.assertRaisesRegex(ValueError,"dictionary view changed"):
                load_author_views(views)

    def test_common_ontology_covers_histories_without_private_menus(self):
        original=public_ontology()
        other=generate_world("fixture_vocab_v92","another-disposable-test-seed")
        self.assertEqual(original,public_ontology())
        domains={x["field"]:set(x["values"]) for x in original["fields"]}
        self.assertEqual(set(domains),set(FIELDS))
        for f in other["facts"]:
            if f["key"] in domains:self.assertIn(str(f["value"]),domains[f["key"]])
        self.assertEqual(validate_world(other)["status"],"passed")

    def test_actual_generation_is_blocked_before_root_freeze(self):
        with tempfile.TemporaryDirectory(prefix="v92_unfrozen_guard_") as directory:
            with self.assertRaisesRegex(ValueError,"await explicit root review"):
                build_registered_world(Path(directory),"w12","not-a-study-seed",{"status":"not_frozen"})
            self.assertFalse((Path(directory)/"private").exists())


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--report",type=Path)
    args=parser.parse_args();start=time.monotonic()
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(V92RiskFixtures)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    report={"status":"passed" if result.wasSuccessful() else "failed","tests":result.testsRun,
            "failures":len(result.failures),"errors":len(result.errors),"elapsed_seconds":time.monotonic()-start,
            "scope":"Disposable counterexample fixtures only; no actual study world, author, audit, prediction or language was generated",
            "actual_study_worlds_generated":0,"actual_language_records":0,
            "source_raw_sha256":source_hashes(Path(__file__).resolve().parents[1]),
            "test_source_raw_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "world_acceptance_does_not_depend_on_fixture_label_diversity_or_performance":True}
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        with args.report.open("x") as handle:json.dump(report,handle,ensure_ascii=False,indent=2);handle.write("\n")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if not result.wasSuccessful():raise SystemExit(1)


if __name__=="__main__":main()
