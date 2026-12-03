"""Display full V8 author schedules and validate authored utterances.

Authors supply the language. This helper neither invents utterances nor selects
prediction targets. Chunked display is bookkeeping; compile requires every post.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROUTES={"self_participation","direct_coordination","public_read","third_party_report","background_knowledge"}


def sha(path:Path)->str:return hashlib.sha256(path.read_bytes()).hexdigest()


def new(path:Path,value:object)->None:
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf-8") as handle:json.dump(value,handle,ensure_ascii=False,indent=2);handle.write("\n")


def main()->None:
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["info","context","slots","freeze-plan","compile"])
    parser.add_argument("--world",required=True)
    parser.add_argument("--start",type=int,default=1)
    parser.add_argument("--count",type=int,default=12)
    parser.add_argument("--revision",help="Named pre-prediction repair; preserves all earlier author output")
    parser.add_argument("--plan-revision",help="Read/freeze a preserved named plan under plan_revisions/NAME; never overwrite the original plan")
    parser.add_argument("--rows",type=Path)
    parser.add_argument("--agenda-dir",type=Path,help="Prospectively frozen V8.2 private agenda supplement; never apply to existing authored development worlds")
    args=parser.parse_args()
    source=ROOT/"data/private_base"/args.world
    sp=source/"schedule.json";wp=source/"latent_world.json"
    schedule=json.loads(sp.read_text());world=json.loads(wp.read_text())
    out=ROOT/"data/authored"/args.world;out.mkdir(parents=True,exist_ok=True)
    if args.action=="info":
        print(json.dumps({"world":args.world,"actors":len(schedule["actors_private_seed"]),"posts":len(schedule["post_slots"]),
            "comments":sum(p["comment_count"] for p in schedule["post_slots"]),"activity":schedule["posting_activity"],
            "plan":str(out/"plan.json"),"rows":str(out/"post_rows.jsonl"),"protocol":str(ROOT/"design/AUTHORING_PROTOCOL.txt")},ensure_ascii=False,indent=2));return
    if args.action=="context":
        print(json.dumps({k:schedule[k] for k in ["world_id","reference_date","actors_private_seed","typed_relations","private_contexts","authoring_scope","author_may_adjust","time_scope_note"]},ensure_ascii=False,indent=2));return
    if args.action=="slots":
        for p in schedule["post_slots"][args.start-1:args.start-1+args.count]:
            public_view={k:p[k] for k in ["id","author_id","date","communicative_intent","topic","comment_count","host_participates","exposed_actor_ids"]}
            public_view["comment_slots"]=[{k:c[k] for k in ["slot","suggested_author","date","timestamp","reply_to_slot"]} for c in p["comment_slots"]]
            print(json.dumps(public_view,ensure_ascii=False,separators=(",",":")))
        return
    if args.plan_revision and (Path(args.plan_revision).name != args.plan_revision or args.plan_revision in {'.','..'}):
        raise ValueError('plan revision must be a simple name')
    plan_root=out/'plan_revisions'/args.plan_revision if args.plan_revision else out
    pp=plan_root/"plan.json";plan=json.loads(pp.read_text())
    agenda=None;agenda_provenance={}
    if args.agenda_dir:
        from life_agenda import canonical_hash,attach_public_profile_additions,validate_imported_receipt_uses
        ap=args.agenda_dir/'private_life_agenda.json'
        bp=args.agenda_dir/'private_scene_bindings.json'
        up=args.agenda_dir/'private_author_supplement.json'
        fp=args.agenda_dir/'agenda_freeze.json'
        agenda=json.loads(ap.read_text());bindings=json.loads(bp.read_text())
        supplement=json.loads(up.read_text());agenda_freeze=json.loads(fp.read_text())
        assert agenda['world_id']==bindings['world_id']==supplement['world_id']==args.world
        assert canonical_hash(agenda)==agenda_freeze['agenda_sha256']==bindings['agenda_sha256']
        assert canonical_hash(bindings)==agenda_freeze['bindings_sha256']
        assert canonical_hash(schedule)==bindings['schedule_sha256']
        assert canonical_hash(world)==agenda['base_world_canonical_sha256']
        for key in ['episodes','information_receipts']:
            imported={v['id']:v for v in supplement['plan_fragments'][key]}
            planned={v['id']:v for v in plan[key]}
            assert all(planned.get(k)==v for k,v in imported.items()),'Frozen agenda fragments changed or omitted'
        agenda_provenance={name:{'path':str(path.resolve()),'sha256':sha(path)} for name,path in [('agenda',ap),('bindings',bp),('supplement',up),('freeze',fp)]}
    elif plan.get('agenda_version') or any(e.get('generated_agenda_version') for e in plan.get('episodes',[])):
        raise ValueError('Agenda-backed plan requires the same --agenda-dir at freeze and compile')
    actors={a["actor_id"] for a in schedule["actors_private_seed"]}
    assert plan["world_id"]==args.world
    assert {a["id"] for a in plan["actors"]}==actors and len(plan["actors"])==len(actors)
    assert len({a["nickname"] for a in plan["actors"]})==len(actors)
    episodes={e["id"]:e for e in plan["episodes"]};assert len(episodes)==len(plan["episodes"])
    contexts={c["id"]:c for c in schedule["private_contexts"]}
    for e in episodes.values():
        assert set(e["participant_roles"])<=actors
        assert e["status"] in {"completed","planned","cancelled","ongoing"}
        assert e.get("start_at") or e.get("date"),"Each latent episode needs actual/planned time"
        if e.get("end_at") and e.get("start_at"):assert e["start_at"]<=e["end_at"]
    receipts={r["id"]:r for r in plan["information_receipts"]};assert len(receipts)==len(plan["information_receipts"])
    for r in receipts.values():
        assert r["receiver_id"] in actors and r["route_type"] in ROUTES
        assert r.get("episode_id") in episodes or r.get("episode_id") is None
        assert r.get("sender_id") in actors or r.get("sender_id") is None
        assert isinstance(r["payload"],str) and r["payload"] and r["channel"] and r["received_at"]
        if r["route_type"]=="public_read":assert r.get("source_ids")
        if r["route_type"] in {"direct_coordination","third_party_report"}:
            assert (r.get("sender_id") and r.get("private_scene_id")) or r.get("source_ids")
        if r["route_type"]=="self_participation" and r.get("episode_id"):
            assert r["receiver_id"] in episodes[r["episode_id"]]["participant_roles"]
        if r.get("context_id"):
            context=contexts[r["context_id"]]
            assert r["receiver_id"] in context["member_ids"]
            assert context["start_at"]<=r["received_at"]
    # New personal-contact transitions require a separate logged structural repair,
    # rather than silently changing the pre-language relation truth.
    assert not plan.get("contact_transitions"),"Contact history is frozen; request a documented pre-prediction structural repair"
    if args.action=="freeze-plan":
        new(plan_root/"plan.receipt.json",{"world_id":args.world,"frozen_at_utc":datetime.now(timezone.utc).isoformat(),
            "plan_sha256":sha(pp),"schedule_sha256":sha(sp),"latent_world_sha256":sha(wp),
            "episodes":len(episodes),"information_receipts":len(receipts),
            "life_agenda":agenda_provenance,
            "scope":"Mechanical consistency; not proof of semantic realism or author cognitive isolation"})
        print(json.dumps({"status":"plan_frozen","world":args.world}));return
    frozen=json.loads((plan_root/"plan.receipt.json").read_text())
    assert frozen["plan_sha256"]==sha(pp) and frozen["schedule_sha256"]==sha(sp) and frozen["latent_world_sha256"]==sha(wp)
    assert frozen.get('life_agenda',{})==agenda_provenance,'Agenda supplement changed after plan freeze'
    rp=args.rows.resolve() if args.rows else out/"post_rows.jsonl"
    rows=[json.loads(line) for line in rp.read_text().splitlines() if line.strip()]
    rm={r["id"]:r for r in rows};assert len(rm)==len(rows)
    assert set(rm)=={p["id"] for p in schedule["post_slots"]},"Every generated post must be authored once"
    public_actors=[]
    seed={a["actor_id"]:a for a in schedule["actors_private_seed"]}
    for a in plan["actors"]:
        s=seed[a["id"]];flags=s["public_labels_decision"];fields=[]
        for flag,key,value in [("show_age","age",s["age_at_snapshot"]),("show_education","education",s["education_attained"]),
            ("show_occupation","occupation",s["occupation_current"]),("show_school","school",s.get("school")),
            ("show_platform_region","platform_ip_region",s["platform_ip_region"])]:
            if flags.get(flag) and value is not None:
                fields.append({"field":key,"value":value,"source_type":"platform_displayed" if key=="platform_ip_region" else "self_declared","observed_at":schedule["reference_date"]})
        public_actors.append({"id":a["id"],"nickname":a["nickname"],"bio":a.get("bio",""),"profile_fields":fields})
    posts=[];comments=[];usage=[];source_dates={};source_authors={}
    for slot in schedule["post_slots"]:
        r=rm[slot["id"]]
        assert isinstance(r["text"],str) and isinstance(r["media"],str)
        assert len(r["comments"])==slot["comment_count"]
        if slot["communicative_intent"]=="blank_caption":assert not r["text"].strip(),f'{r["id"]}: caption must stay blank'
        posts.append({"id":r["id"],"author_id":slot["author_id"],"date":slot["date"],"text":r["text"],"media_description":r["media"]})
        source_dates[r["id"]]=slot["date"];source_authors[r["id"]]=slot["author_id"]
        usage.append({"source_id":r["id"],"author_id":slot["author_id"],"receipt_ids":r.get("uses",[]),"communicative_intent":slot["communicative_intent"]})
        for i,(c,cs) in enumerate(zip(r["comments"],slot["comment_slots"]),1):
            assert len(c)==4,"comment row must be [author_id,parent_slot_or_null,text,receipt_ids]"
            author,parent,text,uses=c
            assert author==cs["suggested_author"],f'{r["id"]}_c{i:02}: commenter cannot be reassigned'
            assert parent==cs["reply_to_slot"],f'{r["id"]}_c{i:02}: reply parent cannot be rewritten'
            assert isinstance(text,str) and isinstance(uses,list)
            cid=f'{r["id"]}_c{i:02}';parent_id=None if parent is None else f'{r["id"]}_c{parent:02}'
            recipient=None if parent is None else r["comments"][parent-1][0]
            comments.append({"id":cid,"post_id":r["id"],"author_id":author,"reply_to_comment_id":parent_id,
                "reply_to_author_id":recipient,"text":text,"date":cs["date"],"timestamp":cs["timestamp"]})
            source_dates[cid]=cs["date"];source_authors[cid]=author
            usage.append({"source_id":cid,"author_id":author,"receipt_ids":uses})
    for r in receipts.values():
        assert set(r.get("source_ids",[]))<=set(source_dates)
        for sid in r.get("source_ids",[]):assert source_dates[sid]<=r["received_at"],f'{r["id"]}: future source'
    for u in usage:
        assert set(u["receipt_ids"])<=set(receipts)
        for rid in u["receipt_ids"]:
            receipt=receipts[rid]
            assert receipt["receiver_id"]==u["author_id"]
            assert receipt["received_at"]<=source_dates[u["source_id"]],f'{u["source_id"]}: knowledge arrives later'
    public={"world_id":args.world,"synthetic":True,"snapshot_at":schedule["reference_date"],"actors":public_actors,"posts":posts,"comments":comments}
    agenda_use_validation=None
    if agenda is not None:
        agenda_use_validation=validate_imported_receipt_uses(rows,agenda,schedule)
        public=attach_public_profile_additions(public,agenda)
    private={"world_id":args.world,"schedule_sha256":sha(sp),"latent_world_sha256":sha(wp),"plan_sha256":sha(pp),"post_rows_sha256":sha(rp),
        "private_seed_profiles":schedule["actors_private_seed"],"initial_relation_history":schedule["initial_relation_history"],
        "typed_relations":schedule["typed_relations"],"private_contexts":schedule["private_contexts"],
        "plan":plan,"utterance_information_receipts":usage,"author_notes":plan.get("limitations",[]),
        **({'life_agenda':agenda_provenance,'agenda_use_validation':agenda_use_validation,
            'actual_event_truth_rule':'Use sidecar status==completed and actual_roles; compatibility participant_roles are intended_roles.'} if agenda is not None else {})}
    target=out/"revisions"/args.revision if args.revision else out
    if args.revision:
        assert args.revision.replace("_","").isalnum() and args.rows,"Named revisions require explicit alternate rows"
    for name,value in [("public.json",public),("private.json",private)]:new(target/name,value)
    result={"world_id":args.world,"actors":len(public_actors),"posts":len(posts),"comments":len(comments),
        "public_sha256":sha(target/"public.json"),"private_sha256":sha(target/"private.json"),"rows_sha256":sha(rp),
        "compiled_at_utc":datetime.now(timezone.utc).isoformat(),"revision":args.revision,
        "life_agenda":agenda_provenance,
        "validation":"Complete opportunity preservation, fixed speakers/replies, typed access receipts and chronology; independent semantic audit still required"}
    new(target/"compile.receipt.json",result)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
