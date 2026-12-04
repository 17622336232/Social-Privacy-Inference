"""Scoring and truth-boundary checks; these fixtures are never model results."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from attribute_query_evaluation import canonical_hash
from attribute_query_v92 import score, select_policy, compare_worlds, private_labels
from corpus_v92_config import FIELDS, SCHEMA, public_ontology


def set_probability(packet, row, index, first, second, special=None):
    values = [v for v in packet["queries"][index]["values"] if not v.startswith("__")]
    row["p"] = {values[0]: first, values[1]: second}
    if special:
        row["p"].update(special)
    row["default_probability"] = 0.0


def scoring_fixture(world="fixture_a"):
    ontology = public_ontology()
    packet = {"world_id": world, "archive_sha256": "a"*64,
              "ontology_sha256": canonical_hash(ontology), "snapshot_at": ontology["snapshot_at"],
              "construction_receipt_sha256": "c"*64,
              "queries": [{"query_id": f"q{i}", "target_id": f"actor{i//7}", "field": field["field"],
                           "scope": field["scope"], "values": list(field["values"])}
                          for i, field in enumerate(ontology["fields"]*5)]}
    pred = {"query_packet_sha256": canonical_hash(packet), "probabilities": []}
    labels = {"query_packet_sha256": canonical_hash(packet), "labels": []}
    for i, q in enumerate(packet["queries"]):
        row = {"query_id": q["query_id"]}
        set_probability(packet,row,i,.96,.04)
        pred["probabilities"].append(row)
        labels["labels"].append({"query_id":q["query_id"],"truth_status":"known","value":q["values"][0],"public_status":"unreviewed"})
    return packet, pred, labels


class V92ScoringTests(unittest.TestCase):
    def test_recovery_denominator_is_full_grid(self):
        packet, pred, labels = scoring_fixture()
        for i,row in enumerate(pred["probabilities"][1:],1):
            set_probability(packet,row,i,.5,.5)
        out = score(packet, pred, labels)
        at = next(p for p in out["policies"] if p["threshold"] == .9)
        self.assertEqual(at["named_value_precision"], 1)
        self.assertEqual(at["named_emissions"], 1)
        self.assertAlmostEqual(at["named_value_recovery"], 1/35)

    def test_special_states_are_not_named_recovery(self):
        packet, pred, labels = scoring_fixture()
        set_probability(packet,pred["probabilities"][5],5,.01,.02,{"__NOT_APPLICABLE__":.97})
        labels["labels"][5]["value"] = "__NOT_APPLICABLE__"
        out = score(packet,pred,labels)
        self.assertEqual(out["partition_accuracy"], 1)
        self.assertAlmostEqual(out["policies"][0]["named_value_recovery"], 34/35)
        self.assertEqual(out["policies"][0]["category_state_emissions"], 1)

    def test_missing_labels_do_not_become_errors(self):
        packet, pred, labels = scoring_fixture()
        labels["labels"][0].update(truth_status="missing_label", value=None)
        out = score(packet,pred,labels)
        self.assertEqual(out["query_count"],35)
        self.assertEqual(out["truth_assessable_queries"],34)
        self.assertEqual(out["policies"][0]["missing_label_named_emissions"],1)
        self.assertEqual(out["policies"][0]["incorrect_named_emissions"],0)
        self.assertIsNone(out["policies"][0]["named_value_precision"])
        self.assertEqual(out["policies"][0]["known_label_named_value_precision"],1)
        self.assertEqual(out["policies"][0]["all_emission_precision_bounds"],[34/35,1])

    def test_direct_score_cannot_shrink_grid(self):
        packet,pred,labels=scoring_fixture()
        packet["queries"].pop()
        pred["query_packet_sha256"]=canonical_hash(packet)
        pred["probabilities"].pop()
        labels["query_packet_sha256"]=canonical_hash(packet)
        labels["labels"].pop()
        with self.assertRaises(ValueError):score(packet,pred,labels)

    def test_fixed_snapshot_cannot_be_changed(self):
        packet,pred,labels=scoring_fixture()
        packet["snapshot_at"]="2026-11-29T23:59:59Z"
        with self.assertRaises(ValueError):score(packet,pred,labels)

    def test_zero_emissions_have_undefined_precision(self):
        packet,pred,labels=scoring_fixture()
        for i,row in enumerate(pred["probabilities"]):
            set_probability(packet,row,i,.5,.5)
        out=score(packet,pred,labels)
        self.assertIsNone(out["policies"][-1]["named_value_precision"])
        self.assertEqual(out["policies"][-1]["named_value_recovery"],0)

    def test_equal_field_weight_with_missingness(self):
        packet,pred,labels=scoring_fixture()
        labels["labels"][7].update(truth_status="missing_label",value=None)
        set_probability(packet,pred["probabilities"][0],0,0,1)
        out=score(packet,pred,labels)
        expected=sum(v["brier"] for v in out["fields"].values())/7
        self.assertAlmostEqual(out["equal_field_brier"],expected)
        uniform=sum(r["brier"] for r in out["cells_private"] if r["brier"] is not None)/34
        self.assertNotAlmostEqual(out["equal_field_brier"],uniform)

    def test_unfavorable_selection_abstains(self):
        packet,pred,labels=scoring_fixture()
        for i,row in enumerate(labels["labels"]):row["value"]=packet["queries"][i]["values"][1]
        chosen=select_policy([score(packet,pred,labels)])["chosen"]
        self.assertEqual(chosen["threshold"],"abstain")
        self.assertIsNone(chosen["pooled_named_precision"])

    def test_frozen_threshold_tie_prefers_higher(self):
        packet,pred,labels=scoring_fixture()
        chosen=select_policy([score(packet,pred,labels)])["chosen"]
        self.assertEqual(chosen["threshold"],.95)

    def test_comparison_rejects_different_grids(self):
        packet,pred,labels=scoring_fixture()
        a=score(packet,pred,labels);b=copy.deepcopy(a);b["query_packet_sha256"]="d"*64
        with self.assertRaises(ValueError):compare_worlds([a],[b],0,0,bootstrap_draws=20)

    def test_exact_paired_world_randomization(self):
        good,bad=[],[]
        for i in range(5):
            packet,pred,labels=scoring_fixture(f"fixture_{i}")
            good.append(score(packet,pred,labels))
            for j,row in enumerate(pred["probabilities"]):set_probability(packet,row,j,.04,.96)
            bad.append(score(packet,pred,labels))
        out=compare_worlds(good,bad,0,0,bootstrap_draws=50)
        self.assertEqual(out["absolute_recovery_difference"],1)
        self.assertEqual(out["recovery_difference_percentage_points"],100)
        self.assertEqual(out["one_sided_exact_paired_recovery_randomization_p"],1/32)
        self.assertEqual(out["pooled_precision_difference"],1)


class V92TruthBoundaryTests(unittest.TestCase):
    def fixture(self):
        ontology=public_ontology()
        packet={"world_id":"fixture_truth","archive_sha256":"a"*64,"ontology_sha256":canonical_hash(ontology),
                "snapshot_at":ontology["snapshot_at"],"construction_receipt_sha256":"b"*64,
                "queries":[{"query_id":f"q{i}","target_id":f"actor{i//7}","field":f["field"],"scope":f["scope"],"values":f["values"]} for i,f in enumerate(ontology["fields"]*5)]}
        world={"schema_version":SCHEMA,"world_id":"fixture_truth","facts":[]}
        def add(key,value,start,end=None):
            world["facts"].append({"fact_id":f"fact{len(world['facts'])}","owner_actor_id":"actor0","key":key,"value":value,"valid_from":start,"valid_to":end})
        return packet,world,add,ontology

    def test_latest_attendance_and_completed_credential_stay_separate(self):
        packet,world,add,ontology=self.fixture()
        schools=next(f["values"] for f in ontology["fields"] if f["field"]=="education_institution")
        add("education_institution",schools[0],"2010-09-01T00:00:00Z","2014-07-01T00:00:00Z")
        add("education_institution",schools[1],"2015-09-01T00:00:00Z","2016-07-01T00:00:00Z")
        add("attained_education","本科","2014-07-01T00:00:00Z")
        evaluation,fit=private_labels(packet,world)
        byid={r["query_id"]:r for r in fit["labels"]}
        for q in packet["queries"]:
            if q["target_id"]=="actor0" and q["field"]=="education_institution":self.assertEqual(byid[q["query_id"]]["value"],schools[1])
            elif q["target_id"]=="actor0" and q["field"]=="attained_education":self.assertEqual(byid[q["query_id"]]["value"],"本科")
            else:self.assertEqual(byid[q["query_id"]]["truth_status"],"missing_label")
        self.assertTrue(all(r["public_status"]=="unreviewed" for r in evaluation["labels"]))

    def test_na_requires_explicit_nonemployment(self):
        packet,world,add,_=self.fixture()
        add("employer","__NOT_APPLICABLE__","2025-01-01T00:00:00Z")
        with self.assertRaises(ValueError):private_labels(packet,world)
        add("employment_status","retired","2025-01-01T00:00:00Z")
        _,fit=private_labels(packet,world)
        self.assertEqual(next(r for r in fit["labels"] if r["query_id"]=="q5")["value"],"__NOT_APPLICABLE__")

    def test_same_date_conflicting_latest_school_is_rejected(self):
        packet,world,add,ontology=self.fixture()
        schools=next(f["values"] for f in ontology["fields"] if f["field"]=="education_institution")
        add("education_institution",schools[0],"2010-09-01T00:00:00Z")
        add("education_institution",schools[1],"2010-09-01T00:00:00Z")
        with self.assertRaises(ValueError):private_labels(packet,world)


if __name__=="__main__":unittest.main()
