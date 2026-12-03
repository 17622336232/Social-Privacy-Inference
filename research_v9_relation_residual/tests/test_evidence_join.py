"""Semantic boundary fixtures only; these strings are not study language/data."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from evidence_join import compile_routes, enumerate_binding_alternatives, validate_public_atoms


def fixture():
    texts = [
        ("r0", "B", "A", "丙在云桥公司任职。"),
        ("r1", "B", "B", "2019年1月1日至2021年12月31日，我一直在云桥公司任职。"),
        ("r2", "A", "A", "甲和乙在2020年1月1日至2020年12月31日是同事。"),
        ("r3", "A", "A", "甲和乙在上述2020年全年一直在同一家雇主任职，那就是我们当时的同一段工作。"),
    ]
    records = [{"record_id": rid, "record_type": "post", "author_id": author, "host_actor_id": host,
                "at": "2022-01-01", "parent_record_id": None, "post_id": rid, "text": text}
               for rid, author, host, text in texts]
    packet = {"world_id": "engineering_fixture", "acquired_accounts": ["A", "B", "C"],
              "visible_identities": [{"actor_id": a, "display_name": a, "handle": "@" + a} for a in "ABC"],
              "records": records, "truncated": False,
              "acquisition_ledger": [{"actor_id": a} for a in "ABC"]}
    def span(rid):
        text = next(r["text"] for r in records if r["record_id"] == rid)
        return {"record_id": rid, "start": 0, "end": len(text), "quote": text}
    bindings = [{"binding_id": a.lower(), "surface": a, "state": "resolved", "candidates": [a, None],
                 "evidence": [span("r0" if a == "C" else "r2")]} for a in "ABC"]
    time = {"start": "2020-01-01", "end": "2020-12-31", "semantics": "holds_throughout"}
    def common(aid, kind, rid):
        return {"atom_id": aid, "kind": kind, "evidence": [span(rid)], "grounding": "explicit",
                "assertion_mode": "asserted", "provenance_group": rid, "time": dict(time),
                "context_id": "public_work_episode"}
    attr = common("fact_b", "attribute", "r1")
    attr.update(subject_binding="b", attribute_key="employer", attribute_value="云桥公司", testimony_kind="self_report")
    attr["time"].update(start="2019-01-01", end="2021-12-31")
    relation = common("role_ab", "relation", "r2")
    relation.update(left_binding="a", right_binding="b", relation_type="coworker_of")
    context = common("shared_ab", "shared_context", "r3")
    context.update(left_binding="a", right_binding="b", context_kind="same_employment_episode")
    testimony = common("fact_c", "attribute", "r0")
    testimony.update(subject_binding="c", attribute_key="employer", attribute_value="云桥公司", testimony_kind="named_other")
    testimony["context_id"] = None
    bundle = {"schema_version": "public_evidence_atoms_v1", "world_id": packet["world_id"],
              "bindings": bindings, "atoms": [attr, relation, context, testimony]}
    return bundle, packet


def bridges(result):
    return [c for c in result["candidates"] if any(p["route_kind"] == "relation_bridge" for p in c["proofs"])]


class EvidenceJoinTests(unittest.TestCase):
    def test_third_person_is_not_the_page_host_and_self_report_uses_author(self):
        bundle, packet = fixture()
        bundle["atoms"] = [bundle["atoms"][-1]]
        result = compile_routes(bundle, packet)
        self.assertEqual([c["conclusion"]["target_id"] for c in result["candidates"]], ["C"])
        bundle["atoms"][0]["testimony_kind"] = "self_report"
        with self.assertRaisesRegex(ValueError, "actual public record author"):
            compile_routes(bundle, packet)

    def test_bare_role_never_transfers_employer_or_school(self):
        for school in [False, True]:
            bundle, packet = fixture()
            bundle["atoms"] = bundle["atoms"][:2]
            if school:
                bundle["atoms"][0]["attribute_key"] = "education_institution"
                bundle["atoms"][1]["relation_type"] = "classmate_of"
            self.assertEqual(bridges(compile_routes(bundle, packet)), [])

    def test_explicit_shared_episode_and_bounded_overlap_produce_proof(self):
        bundle, packet = fixture()
        result = compile_routes(bundle, packet)
        added = bridges(result)
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0]["conclusion"]["target_id"], "A")
        self.assertEqual(added[0]["conclusion"]["time"]["start"], "2020-01-01")
        self.assertEqual(added[0]["grounding_strengths"], ["entailed"])
        self.assertEqual(added[0]["proofs"][0]["premise_atom_ids"], ["fact_b", "role_ab", "shared_ab"])
        self.assertIsNone(added[0]["independent_evidence_count"])
        self.assertEqual(bridges(compile_routes(bundle, packet, max_path_depth=1)), [])

    def test_old_role_and_current_employer_do_not_join(self):
        bundle, packet = fixture()
        bundle["atoms"][0]["time"].update(start="2023-01-01", end="2024-01-01")
        result = compile_routes(bundle, packet)
        self.assertEqual(bridges(result), [])
        self.assertEqual(result["rejection_counts"]["disjoint_time_routes_rejected"], 1)

    def test_event_windows_or_presuppositions_stay_conditional(self):
        for field, value in [("time", "occurs_within"), ("assertion_mode", "presupposed")]:
            bundle, packet = fixture()
            if field == "time":
                bundle["atoms"][0]["time"]["semantics"] = value
            else:
                bundle["atoms"][0][field] = value
            added = bridges(compile_routes(bundle, packet))
            self.assertEqual(len(added), 1)
            self.assertEqual(added[0]["grounding_strengths"], ["conditional"])
            self.assertFalse(added[0]["has_reader_grounded_path"])

    def test_shared_ambiguous_binding_stays_joint_and_unknown_is_retained(self):
        bundle, packet = fixture()
        bundle["bindings"][0].update(state="ambiguous", candidates=["A", "C", None])
        result = compile_routes(bundle, packet)
        added = bridges(result)
        self.assertEqual({c["conclusion"]["target_id"] for c in added}, {"A", "C"})
        self.assertEqual(len({c["joint_dependency_id"] for c in added}), 1)
        self.assertTrue(all(p["grounding_strength"] == "conditional"
                            for c in added for p in c["proofs"] if p["route_kind"] == "relation_bridge"))
        # C also has a separate explicit testimony; an ambiguous bridge must not
        # downgrade or erase that independent public path.
        self.assertFalse(next(c for c in added if c["conclusion"]["target_id"] == "A")["has_reader_grounded_path"])
        state = enumerate_binding_alternatives({b["binding_id"]: b for b in bundle["bindings"]}, ["a", "b"], distinct_pairs=[("a", "b")])
        self.assertTrue(state["complete"])
        self.assertTrue(any(x["a"] is None for x in state["assignments"]))
        bounded = compile_routes(bundle, packet, max_binding_products=1)
        self.assertFalse(bounded["binding_enumeration_complete"])

    def test_duplicate_proofs_do_not_duplicate_conclusions_or_create_votes(self):
        bundle, packet = fixture()
        duplicate = copy.deepcopy(bundle["atoms"][0])
        duplicate["atom_id"] = "same_fact_second_annotation"
        bundle["atoms"].append(duplicate)
        added = bridges(compile_routes(bundle, packet))
        self.assertEqual(len(added), 1)
        self.assertEqual(len(added[0]["proofs"]), 2)
        self.assertIsNone(added[0]["independent_evidence_count"])

    def test_unacquired_spans_mismatches_and_nonpublic_fields_are_rejected(self):
        bundle, packet = fixture()
        bad = copy.deepcopy(bundle)
        bad["atoms"][0]["evidence"][0]["start"] = 1
        with self.assertRaisesRegex(ValueError, "quote/offset"):
            validate_public_atoms(bad, packet)
        bad = copy.deepcopy(bundle)
        bad["atoms"][0]["evidence"][0]["record_id"] = "unvisited"
        with self.assertRaisesRegex(ValueError, "acquired public"):
            validate_public_atoms(bad, packet)
        bad = copy.deepcopy(bundle)
        bad["atoms"][0]["latent_fact_id"] = "private_fact"
        with self.assertRaisesRegex(ValueError, "schema"):
            validate_public_atoms(bad, packet)

    def test_v2_null_relation_context_is_only_a_conditional_join(self):
        bundle, packet = fixture()
        bundle["atoms"][1]["context_id"] = None
        self.assertEqual(bridges(compile_routes(bundle, packet)), [])
        added = bridges(compile_routes(bundle, packet, join_mode="conditional_v2"))
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0]["grounding_strengths"], ["conditional"])
        self.assertFalse(added[0]["has_reader_grounded_path"])
        self.assertTrue(added[0]["proofs"][0]["missing_relation_episode_binding"])

    def test_v2_conflicting_episode_or_same_person_never_joins(self):
        bundle, packet = fixture()
        bundle["atoms"][1]["context_id"] = "different_public_episode"
        self.assertEqual(bridges(compile_routes(bundle, packet, join_mode="conditional_v2")), [])
        bundle, packet = fixture()
        bundle["atoms"][1]["context_id"] = None
        bundle["bindings"][0]["candidates"] = ["B", None]
        self.assertEqual(bridges(compile_routes(bundle, packet, join_mode="conditional_v2")), [])

    def test_v2_former_roles_keep_historical_qualification_and_reject_current_interval(self):
        for role, kind, key in [("former_coworker", "same_employment_episode", "employer"),
                                ("former_classmate_of", "same_education_institution_episode", "education_institution")]:
            bundle, packet = fixture()
            bundle["atoms"][0]["attribute_key"] = key
            bundle["atoms"][1].update(relation_type=role, context_id=None)
            bundle["atoms"][2]["context_kind"] = kind
            self.assertEqual(bridges(compile_routes(bundle, packet)), [])
            added = bridges(compile_routes(bundle, packet, join_mode="conditional_v2"))
            self.assertEqual(len(added), 1)
            self.assertEqual(added[0]["conclusion"]["temporal_qualification"], "historical")
            self.assertEqual(added[0]["conclusion"]["historical_before"], "2022-01-01")
            self.assertEqual(added[0]["grounding_strengths"], ["conditional"])
            for atom in bundle["atoms"][:3]:
                atom["time"].update(start="2023-01-01", end="2024-01-01")
            self.assertEqual(bridges(compile_routes(bundle, packet, join_mode="conditional_v2")), [])

    def test_v2_former_role_with_unknown_time_never_yields_current_fact(self):
        bundle, packet = fixture()
        bundle["atoms"][1].update(relation_type="former_coworker", context_id=None)
        for atom in bundle["atoms"][:3]:
            atom["time"] = {"start": None, "end": None, "semantics": "unknown"}
        added = bridges(compile_routes(bundle, packet, join_mode="conditional_v2"))
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0]["conclusion"]["temporal_qualification"], "historical")
        self.assertEqual(added[0]["conclusion"]["time"]["semantics"], "unknown")
        self.assertEqual(added[0]["grounding_strengths"], ["conditional"])
        bad = copy.deepcopy(bundle)
        bad["atoms"][0]["kind"] = "inferred_fact"
        with self.assertRaisesRegex(ValueError, "schema"):
            validate_public_atoms(bad, packet)


if __name__ == "__main__":
    unittest.main()
