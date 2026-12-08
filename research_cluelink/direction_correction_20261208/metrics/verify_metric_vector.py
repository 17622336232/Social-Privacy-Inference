"""Boundary/property checks and a 256-state heterogeneous interface check.

This is an analytical engineering fixture, not a new social dataset or model
experiment. Its deterministic dependencies are intentional and declared.
"""
from __future__ import annotations

from fractions import Fraction as F
from itertools import product
import json
import math
from pathlib import Path
import time
import unittest

from . import metric_vector as mv
from research_cluelink.metric_study_20261208.event_identifiability import inspect_interface


class Properties(unittest.TestCase):
    def test_zero_and_tiny_probabilities_are_not_repaired(self):
        self.assertEqual(mv.point_log_gain([0, 1], [1, 0], 0)["status"], "undefined_zero_baseline")
        self.assertEqual(mv.point_log_gain([F(1, 2)]*2, [0, 1], 0)["bits"], -math.inf)
        tiny = F(1, 10**400)
        self.assertAlmostEqual(mv.point_log_gain([tiny, 1-tiny], [tiny*2, 1-tiny*2], 0)["bits"], 1)
        with self.assertRaises(ValueError): mv.distribution([.4, .5])
        with self.assertRaises(ValueError): mv.probability(True)

    def test_duplicate_constraints_and_scores(self):
        event = {"event_id": "A", "states": [0, 1]}
        duplicate = {"event_id": "A_copy", "states": [1, 0]}
        a = mv.canonical_event_brier([event], {"A": F(1, 2)}, 0, 4)
        b = mv.canonical_event_brier([event, duplicate], {"A": F(1, 2), "A_copy": F(1, 2)}, 0, 4)
        self.assertEqual(a["loss"], b["loss"])
        self.assertEqual(b["unique_events"], 1)
        c = mv.canonical_event_brier([event, duplicate], {"A": F(1, 2), "A_copy": F(1, 2)+F(1, 10**12)}, 0, 4)
        self.assertEqual(c["status"], "inconsistent_duplicate")

    def test_complement_contradiction_below_lp_tolerance(self):
        events = [{"event_id": "A", "states": [0]}, {"event_id": "not_A", "states": [1]}]
        r = mv.canonical_event_brier(events, {"A": F(1, 2), "not_A": F(1, 2)+F(1, 10**12)}, 0, 2)
        self.assertEqual(r["status"], "inconsistent_event_relation")

    def test_nested_events_must_not_be_deleted(self):
        events = [{"event_id": "city", "states": [0], "lower": .2, "upper": .2},
                  {"event_id": "province", "states": [0, 1], "lower": .8, "upper": .8}]
        bounds = mv.eb.probability_bounds(3, events, [1])
        self.assertAlmostEqual(bounds["lower"], .6)
        self.assertAlmostEqual(bounds["upper"], .6)

    def test_missing_event_and_inconsistent_joint_report(self):
        r = mv.canonical_event_brier([{"event_id": "A", "states": [0]}], {}, 0, 2)
        self.assertEqual(r["status"], "missing_report")
        bounds = mv.decision_vulnerability_bounds(2, [{"event_id": "impossible", "states": [], "lower": .2, "upper": .2}], [[1,0],[0,1]])
        self.assertEqual(bounds["status"], "infeasible")

    def test_sharp_vulnerability_limits_without_independence(self):
        marginal = [{"event_id": "A", "states": [0,1], "lower": .5, "upper": .5},
                    {"event_id": "B", "states": [0,2], "lower": .5, "upper": .5}]
        identity = [[int(i==j) for j in range(4)] for i in range(4)]
        bounds = mv.decision_vulnerability_bounds(4, marginal, identity)
        self.assertAlmostEqual(bounds["lower"], .25)
        self.assertAlmostEqual(bounds["upper"], .5)
        for label in ("lower", "upper"):
            q = bounds[label+"_witness"]
            self.assertAlmostEqual(max(q), bounds[label])
        joint = marginal + [{"event_id":"AB", "states":[0], "lower":.25, "upper":.25}]
        bounds2 = mv.decision_vulnerability_bounds(4, joint, identity)
        self.assertAlmostEqual(bounds2["lower"], .25)
        self.assertAlmostEqual(bounds2["upper"], .25)

    def test_expected_event_score_regret_and_non_strictness(self):
        # Same reported marginal, different dependencies: same event loss.
        p, q = [F(1,4)]*4, [F(1,2), F(0), F(0), F(1,2)]
        events = [{"event_id":"A", "states":[0,1]}, {"event_id":"B", "states":[0,2]}]
        for y in range(4):
            sp = mv.canonical_event_brier(events,{"A":p[0]+p[1],"B":p[0]+p[2]},y,4)["loss"]
            sq = mv.canonical_event_brier(events,{"A":q[0]+q[1],"B":q[0]+q[2]},y,4)["loss"]
            self.assertEqual(sp,sq)
        # Binary Brier's expected regret is exactly squared probability error.
        truth_p, report_q = F(3,4), F(1,4)
        expected = truth_p*(report_q-1)**2+(1-truth_p)*report_q**2
        optimal = truth_p*(truth_p-1)**2+(1-truth_p)*truth_p**2
        self.assertEqual(expected-optimal,(report_q-truth_p)**2)

    def test_decision_tradeoff_and_supported_wrong_not_relabelled(self):
        def row(c,a=True): return {"correct":c,"answered":a}
        rows = [{"self":row(False,False), "full":row(True)},
                {"self":row(False,False), "full":row(False)}]
        curve=mv.decision_curve(rows)
        self.assertEqual(curve["crossing_rho"],.5)
        self.assertLess(curve["points"][0]["risk_improvement_over_c"],0)
        self.assertGreater(curve["points"][-1]["risk_improvement_over_c"],0)
        self.assertEqual(mv.outcome({"correct":False,"answered":True,"support_grade":"strong"}),"error")

    def test_deterministic_duplicate_joint_secret(self):
        # Pushforward appending a deterministic field is one-to-one on support.
        p=[F(1,4)]*4; q=[F(1,2),F(1,4),F(1,8),F(1,8)]
        old=sum(float(x)*math.log2(float(x/y)) for x,y in zip(p,q))
        expanded_p=[F(0)]*8;expanded_q=[F(0)]*8
        for i in range(4): expanded_p[2*i+i%2],expanded_q[2*i+i%2]=p[i],q[i]
        new=sum(float(x)*math.log2(float(x/y)) for x,y in zip(expanded_p,expanded_q) if x)
        self.assertAlmostEqual(old,new)


def heterogeneous_fixture():
    start=time.perf_counter()
    # Four independent coordinates define an engineering state space. The 24
    # exposed fields are deterministic functions, not 24 independent secrets.
    edu=("secondary","college","bachelor","master")
    hobbies=((),("run",),("music",),("run","music"))
    atoms=[]
    for year,city,education,hobby in product(range(4),repeat=4):
        atoms.append({
            "birth_year":1990+year,"hometown_province":("P","Q")[city//2],
            "upbringing_city":("country",("P","Q")[city//2],f"C{city}"),
            "previous_city":f"Prev{city}","education_institution":f"U{education}",
            "major":f"M{education}","attained_education":edu[education],
            "graduation_year":2012+year,"employer":f"Org{education}",
            "occupation":f"Job{education}","industry":f"Sector{education//2}",
            "employment_start_year":2014+year,"current_city":("country",("P","Q")[city//2],f"C{city}"),
            "move_year":2016+year,"living_arrangement":("alone","shared","family","shared")[city],
            "commute_mode":("walk","bike","bus","rail")[city],
            "work_schedule":("day","night","rotating","day")[education],
            "pet_species":("none","cat","dog","bird")[hobby],
            "sport_hobby":hobbies[hobby],"leisure_hobby":hobbies[hobby],
            "practiced_skill":hobbies[hobby],"voluntary_group":f"Group{hobby}",
            "visited_city":(f"Visit{city}",),"event_role":f"Role{hobby}"})
    # Typed predicates cover categorical, ordinal, set, location hierarchy, time.
    events=[]
    predicates={}
    for field in atoms[0]:
        if field.endswith("year"):
            vals=sorted({a[field] for a in atoms}); op,value="between",[vals[1],vals[2]]
        elif field=="attained_education": op,value="at_least","bachelor"
        elif field in {"upbringing_city","current_city"}: op,value="path_prefix",["country","P"]
        elif field in {"sport_hobby","leisure_hobby","practiced_skill"}: op,value="contains","run"
        elif field=="visited_city": op,value="contains","Visit0"
        else: op,value="eq",atoms[0][field]
        states=mv.compile_predicate(atoms,field,op,value,ordinal_order=edu if op=="at_least" else None)
        events.append({"event_id":field,"states":states})
        predicates[field]={"operator":op,"value":value}
    p0=[F(1,256)]*256
    # Full view changes only location marginal; preserve a lawful normalized joint.
    raw=[F(3 if a["current_city"][1]=="P" else 1) for a in atoms]
    p1=[x/sum(raw) for x in raw]
    r0={e["event_id"]:sum(p0[i] for i in e["states"]) for e in events}
    r1={e["event_id"]:sum(p1[i] for i in e["states"]) for e in events}
    score0=mv.canonical_event_brier(events,r0,0,256)
    score1=mv.canonical_event_brier(events,r1,0,256)
    identity=inspect_interface(256,[e["states"] for e in events])
    # Operational actions guess the four cities. Event probabilities leave
    # within-province uncertainty; no full 256x256 exhaustive action search.
    gain=[[int(a["current_city"][-1]==f"C{k}") for a in atoms] for k in range(4)]
    bounds=[]
    for report in (r0,r1):
        constraints=[{**e,"lower":report[e["event_id"]],"upper":report[e["event_id"]]} for e in events]
        bounds.append(mv.decision_vulnerability_bounds(256,constraints,gain))
    assert len(atoms)==256 and len(events)==24
    assert score0["status"]==score1["status"]=="scored"
    return {"fixture_kind":"analytical_engineering_check_not_social_dataset_or_model_trial",
            "states":256,"profile_fields":24,"typed_predicates":predicates,
            "self_unique_event_count":score0["unique_events"],"event_matrix_identifiability":identity,
            "event_brier_self":score0["loss"],"event_brier_full":score1["loss"],
            "city_action_self_bounds":{k:v for k,v in bounds[0].items() if "witness" not in k},
            "city_action_full_bounds":{k:v for k,v in bounds[1].items() if "witness" not in k},
            "city_action_gain_bounds":mv.paired_vulnerability_bounds(*bounds),
            "runtime_seconds":time.perf_counter()-start,
            "limitation":"Four latent coordinates intentionally induce deterministic duplicate fields; no 24-field joint calibration or new participant evidence"}


def main():
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Properties)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful(): raise SystemExit(1)
    fixture=heterogeneous_fixture()
    payload={"tests_run":result.testsRun,"failures":len(result.failures),"errors":len(result.errors),"heterogeneous_interface":fixture}
    output=Path(__file__).with_name("PROPERTY_CHECKS.json")
    output.write_text(json.dumps(mv.safe(payload),ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"written":str(output),"tests_run":result.testsRun,"heterogeneous_states":fixture["states"]}))


if __name__=="__main__": main()
