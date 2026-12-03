"""Mechanical checks on hand-built fixtures, never an unopened study world.

No author model, predictor, scores, published posts, or real account data are
loaded. Reports contain fixture counts and checks, not experimental accuracy.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import life_agenda as la

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_SEED = "mechanical-fixture-only-seed-not-study"


def fixture_world(index:int=0)->dict:
    ids=[f"a{i:02}" for i in range(1,9)]
    homes=["河南","山东","福建","湖北","云南","安徽","浙江","山东"]
    residences=["天津","四川","天津","天津","江苏","河南","浙江","河南"]
    domains=list(la.DOMAIN_ATOMS)
    profiles=[]
    for i,a in enumerate(ids):
        profiles.append({"actor_id":a,"birth_date":"1974-05-03" if a=="a02" else f"{1997+i%4}-05-03",
            "age_at_snapshot":52 if a=="a02" else 29-i%4,"origin_region":homes[i],
            "birthplace_region":"四川" if a=="a01" else homes[i],"residence_coarse":residences[i],
            "platform_ip_region":"江苏" if a=="a01" else residences[i],
            "school_history":[],"work_history":[],"residence_history":[],
            "interest":domains[i],"practice":domains[(i+2)%12],"skill":domains[(i+2)%12] if i%3==0 else None,
            "habit":{"activity":domains[(i+4)%12],"frequency":"经常" if i%2 else "偶尔"}})
    contexts=[
        {"id":"family01","kind":"family","member_ids":["a01","a02"],"start_at":"1997-05-03","end_at":None,
         "family_origin_region":"山东","child_childhood_region":"河南","migration_before_childhood":True},
        {"id":"school01","kind":"school","member_ids":["a01","a06"],"start_at":"2018-09-01","end_at":"2022-07-01","school":"虚构临川学院","region":"安徽"},
        {"id":"room01","kind":"co_residence","member_ids":["a01","a04"],"start_at":"2024-03-01","end_at":None,"region":"天津"},
        {"id":"work01","kind":"work","member_ids":["a03","a05"],"start_at":"2022-03-01","end_at":"2025-06-01","region":"天津",
         "member_work_modes":{"a03":{"location_mode":"on_site"},"a05":{"location_mode":"remote_or_hybrid"}}},
    ]
    pm={p["actor_id"]:p for p in profiles}
    for a in ["a01","a06"]:
        pm[a]["school_history"].append({"context_id":"school01","school":"虚构临川学院","region":"安徽","start_at":"2018-09-01","end_at":"2022-07-01","study_mode":"full_time"})
    for a in ["a03","a05"]:
        pm[a]["work_history"].append({"context_id":"work01","region":"天津","start_at":"2022-03-01","end_at":"2025-06-01",**contexts[3]["member_work_modes"][a]})
    relations=[]
    def pair(a,b,typ,start,context=None,reverse=None):
        relations.extend([{"source_id":a,"target_id":b,"relation_type":typ,"start_at":start,"end_at":None,"context_id":context},
            {"source_id":b,"target_id":a,"relation_type":reverse or typ,"start_at":start,"end_at":None,"context_id":context}])
    pair("a02","a01","parent_of","1997-05-03","family01","child_of")
    pair("a01","a08","cousin_of","2014-01-01")
    pair("a01","a06","classmate_of","2018-09-01","school01")
    pair("a01","a04","roommate_of","2024-03-01","room01")
    pair("a01","a03","friend_of","2020-01-01")
    pair("a03","a04","friend_of","2023-01-01")
    pair("a03","a05","coworker_of","2022-03-01","work01")
    return {"world_id":f"mechanical_fixture_{index:03}","reference_date":"2026-11-30","synthetic":True,
        "actors_private_seed":profiles,"typed_relations":relations,"private_contexts":contexts,
        "fixture_only":True,"not_a_registered_study_world":True}


def fixture_schedule(world:dict)->tuple[dict,list[dict]]:
    slots=[];exposures=[]
    ids=[p["actor_id"] for p in world["actors_private_seed"]]
    topics=list(la.DOMAIN_ATOMS)[:12]
    start=date(2024,1,1)
    for i in range(240):
        author=ids[i%len(ids)]
        when=(start+timedelta(days=4*i)).isoformat()
        post=f"p{i+1:04}"
        comments=[]
        for slot,guest in enumerate([ids[(i+1)%8],"a07",author],1):
            timestamp=when+f"T1{slot}:00:00"
            rid=f"view:{post}:{slot}"
            comments.append({"slot":slot,"suggested_author":guest,"date":when,"timestamp":timestamp,
                "reply_to_slot":None if slot==1 else 1,"view_receipt_id":rid})
            if guest!=author:
                exposures.append({"receipt_id":rid,"post_id":post,"viewer_id":guest,"host_id":author,"viewed":True,
                    "observed_before_snapshot":True,"observed_at":when+"T09:30:00"})
        slots.append({"id":post,"author_id":author,"date":when,"communicative_intent":"feeling_or_reaction",
            "topic":topics[i%len(topics)],"comment_count":3,"comment_slots":comments})
    return {"world_id":world["world_id"],"post_slots":slots},exposures


def protected_hashes()->dict:
    """Only already authored inputs, never prediction files or scores."""
    result={}
    for wid in sorted(la.PROTECTED_WORLDS):
        for folder,names in [("private_base",["latent_world.json","schedule.json","exposure_log.json"]),
                             ("authored",["plan.json","post_rows.jsonl","public.json","private.json"])]:
            for name in names:
                path=ROOT/"data"/folder/wid/name
                if path.is_file():result[str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def must_fail(fn)->None:
    try:fn()
    except (AssertionError,ValueError,KeyError):return
    raise AssertionError("Invalid fixture unexpectedly passed")


def run_checks()->dict:
    before=protected_hashes();checks=[];totals=Counter();event_types=Counter();statuses=Counter();roles=Counter()
    example=None
    for index in range(24):
        world=fixture_world(index);schedule,exposures=fixture_schedule(world)
        original=(copy.deepcopy(world),copy.deepcopy(schedule),copy.deepcopy(exposures))
        agenda=la.build_private_agenda(world,seed=FIXTURE_SEED)
        assert agenda==la.build_private_agenda(copy.deepcopy(world),seed=FIXTURE_SEED)
        bindings=la.bind_agenda_to_schedule(agenda,schedule,exposures,seed=FIXTURE_SEED)
        assert bindings==la.bind_agenda_to_schedule(agenda,copy.deepcopy(schedule),copy.deepcopy(exposures),seed=FIXTURE_SEED)
        assert original==(world,schedule,exposures)
        result=la.validate_agenda(world,agenda,schedule,bindings)
        totals.update({k:result[k] for k in ["events","information_receipts","covered_actor_domains","checked_scene_bindings"]})
        totals.update({k:bindings["coverage"][k] for k in ["silent_events","events_with_multiple_speakers"]})
        event_types.update(e["event_type"] for e in agenda["events"])
        statuses.update(e["status"] for e in agenda["events"])
        for e in agenda["events"]:
            for values in e["actual_roles"].values():roles.update(values)
        empty=la.bind_agenda_to_schedule(agenda,{"world_id":world["world_id"],"post_slots":[]},[],seed=FIXTURE_SEED)
        assert empty["coverage"]["silent_events"]==len(agenda["events"])
        assert empty["agenda_sha256"]==la.canonical_hash(agenda)
        packet=la.author_packet(agenda,bindings,schedule)
        assert packet["plan_fragments"]["agenda_sha256"]==la.canonical_hash(agenda)
        assert len(packet["plan_fragments"]["episodes"])==len(agenda["events"])
        for r in packet["plan_fragments"]["information_receipts"]:
            assert r["route_type"] in {"self_participation","direct_coordination","third_party_report","background_knowledge"}
            if r["route_type"] in {"direct_coordination","third_party_report"}:assert r["sender_id"] and r["private_scene_id"]
        public={"world_id":world["world_id"],"actors":[{"id":a["actor_id"],"profile_fields":[]} for a in world["actors_private_seed"]],
            "posts":[{"id":"unchanged-post","text":"fixture marker"}],"comments":[]}
        amended=la.attach_public_profile_additions(public,agenda)
        assert public["posts"]==amended["posts"] and public["comments"]==amended["comments"]
        assert all(not a["profile_fields"] for a in public["actors"])
        assert sum(len(a["profile_fields"]) for a in amended["actors"])==len(agenda["public_profile_additions"])
        if example is None and any(e["event_type"]=="vehicle_use" for e in agenda["events"]):example=(world,agenda,schedule,bindings,exposures)
    checks.extend(["deterministic_keyed_generation_and_binding_24_fixtures","pure_input_nonmutation_24_fixtures",
        "latent_agenda_independent_of_empty_or_full_posting_schedule","finite_states_and_event_receipt_invariants_24_fixtures",
        "profile_metadata_adapter_preserves_posts_comments_and_original_object","legacy_author_plan_adapter_structure"])
    assert set(statuses)=={"completed","planned","cancelled"}
    assert set(event_types)==set(la.COMPATIBLE_TOPICS)
    assert {"driver","passenger","lender","borrower"}<=set(roles)
    assert totals["silent_events"]>0
    checks.append("all_defined_event_statuses_types_and_vehicle_roles_exercised_without_rate_changes")
    # Explicit counterexamples test scope, not retrieval performance.
    minimal={"snapshot_at":"2026-11-30","domain_states":[{"actor_id":"a01","domain":"健身","familiarity":"informed",
        "practice":"none","competence":"undetermined","interest":None,"habit":None,"valid_from":"2024-01-01","valid_until":None}]}
    assert la.query_domain_truth(minimal,"a01","健身","familiarity")["value"]=="informed"
    assert la.query_domain_truth(minimal,"a01","健身","practice")["value"]=="none"
    for domain,facet in [("园艺","practice"),("健身","competence"),("健身","interest"),("健身","specific_squat_knowledge")]:
        assert la.query_domain_truth(minimal,"a01",domain,facet)["status"]=="undetermined"
    assert la.query_domain_truth(minimal,"a01","健身","practice","2023-01-01")["status"]=="undetermined"
    checks.append("knowledge_without_practice_and_uncovered_or_temporally_unknown_is_not_false")
    # Prior states remain available for temporal scoring, never rewritten from text.
    change=copy.deepcopy(minimal);state=change["domain_states"][0]
    state["prior_state"]={**copy.deepcopy(state),"valid_until":"2025-01-01"}
    state.update(valid_from="2025-01-01",practice="some")
    assert la.query_domain_truth(change,"a01","健身","practice","2024-12-31")["value"]=="none"
    assert la.query_domain_truth(change,"a01","健身","practice","2025-01-01")["value"]=="some"
    checks.append("domain_state_transition_has_half_open_time_intervals")
    # A report of a plan is still only a plan even after the true event finished.
    stale={"information_receipts":[{"id":"s1","event_id":"e1","receiver_id":"a01","received_at":"2025-01-01","stage":"planned","payload":{"status":"planned"}}]}
    assert la.latest_receipts(stale,"a01","2026-01-01")["e1"]["payload"]["status"]=="planned"
    checks.append("stale_plan_receipt_does_not_automatically_become_completion")
    world,agenda,schedule,bindings,exposures=example
    tampered=copy.deepcopy(agenda)
    next(e for e in tampered["events"] if e["event_type"]=="vehicle_use")["facts"]["owner_id"]="not-an-actor"
    must_fail(lambda:la.validate_agenda(world,tampered))
    tampered=copy.deepcopy(agenda)
    event=next(e for e in tampered["events"] if "a07" not in e["intended_roles"])
    event["intended_roles"]["a07"]=["traveler"]
    if event["status"]=="completed":event["actual_roles"]["a07"]=["traveler"]
    must_fail(lambda:la.validate_agenda(world,tampered))
    tampered=copy.deepcopy(agenda);tampered["information_receipts"][0]["received_at"]="1900-01-01"
    must_fail(lambda:la.validate_agenda(world,tampered))
    unseen=copy.deepcopy(exposures);unseen[0]["viewed"]=False
    must_fail(lambda:la.bind_agenda_to_schedule(agenda,schedule,unseen,seed=FIXTURE_SEED))
    if bindings["post_scene_bindings"]:
        tampered=copy.deepcopy(bindings);tampered["post_scene_bindings"][0]["knowledge_payload"]["made_up"]=True
        must_fail(lambda:la.validate_agenda(world,agenda,schedule,tampered))
    target_input=copy.deepcopy(world);target_input["targets"]=["a01"]
    must_fail(lambda:la.build_private_agenda(target_input,seed=FIXTURE_SEED))
    protected=copy.deepcopy(world);protected["world_id"]="w01"
    must_fail(lambda:la.build_private_agenda(protected,seed=FIXTURE_SEED))
    must_fail(lambda:la.bind_agenda_to_schedule(agenda,schedule,exposures,seed="different-fixture-seed"))
    checks.append("rejects_wrong_owner_new_relationship_future_knowledge_unseen_comment_and_tampered_payload")
    checks.append("rejects_target_inputs_protected_old_world_augmentation_and_mismatched_binding_seed")
    child=world["actors_private_seed"][0]
    assert len({child["origin_region"],child["birthplace_region"],child["residence_coarse"],child["platform_ip_region"]})==4
    assert world["private_contexts"][0]["family_origin_region"]!=child["origin_region"]
    assert before==protected_hashes(),"A protected authored input changed during the fixture checks"
    checks.extend(["fixture_separates_family_origin_childhood_birthplace_current_residence_and_ip",
                   "protected_development_input_hashes_unchanged_during_check"])
    return {"status":"passed","created_at_utc":datetime.now(timezone.utc).isoformat(),"version":la.VERSION,
        "scope":"Hand-built mechanical fixtures only. No study world w05+ instantiated; no natural-language data or model calls; no prediction artifacts read.",
        "fixture_count":24,"registered_study_world_count_generated":0,"checks":checks,
        "fixture_branch_counts":{"totals":dict(totals),"event_types":dict(event_types),"status":dict(statuses),"actual_roles":dict(roles)},
        "counts_are_not_platform_or_benchmark_prevalence_estimates":True,
        "protected_input_file_hashes":before,"protocol_sha256":la.canonical_hash(la.protocol()),
        "source_sha256":{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(la.__file__),Path(__file__)]},
        "not_checked":["real social media realism","actual authored text adherence","public event identifiability","method accuracy or advantage","future study-world coverage"]}


def main()->None:
    parser=argparse.ArgumentParser();parser.add_argument("--report",type=Path);args=parser.parse_args()
    report=run_checks()
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({"status":report["status"],"fixture_count":report["fixture_count"],"checks":len(report["checks"]),
                      "registered_study_world_count_generated":0,"fixture_branch_counts":report["fixture_branch_counts"]},ensure_ascii=False,indent=2))


if __name__=="__main__":main()
