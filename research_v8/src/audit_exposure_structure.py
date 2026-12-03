"""Validate V8 opportunity generation without reading text, gold, or predictions."""
from __future__ import annotations
import argparse
import hashlib
import itertools
import json
from collections import Counter, defaultdict
from datetime import date,datetime
from pathlib import Path

from exposure_generator import ROOT, PROJECT, SPLITS, make_schedule, stable_rng, relation_pair, write_new


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def known(world: dict, a: str, b: str, when: str) -> bool:
    return any(r["source_id"] == a and r["target_id"] == b and r["start_at"] <= when for r in world["typed_relations"])


def degree_at_snapshot(world: dict) -> dict[str, int]:
    neighbors = defaultdict(set)
    for r in world["typed_relations"]:
        if r["start_at"] <= world["reference_date"]:
            neighbors[r["source_id"]].add(r["target_id"])
    return {p["actor_id"]: len(neighbors[p["actor_id"]]) for p in world["actors_private_seed"]}


def summarize(world: dict, schedule: dict, exposures: list[dict], uniform: bool = False, *, seed: str) -> dict:
    actors = sorted(world["actor_activity"])
    counts = Counter()
    directed_reply = Counter()
    friend_guest_replies = 0
    for p in schedule["post_slots"]:
        ur = stable_rng(world["world_id"], p["id"], "uniform-count-matched-diagnostic",seed=seed)
        previous = {}
        for c in p["comment_slots"]:
            author = c["suggested_author"]
            if uniform and author != p["author_id"]:
                author = ur.choice([a for a in actors if a != p["author_id"]])
            counts[(author, p["author_id"])] += author != p["author_id"]
            parent = c["reply_to_slot"]
            if parent is not None and not uniform:
                recipient = previous[parent]
                if recipient != author:
                    directed_reply[(author, recipient)] += 1
                    if author != p["author_id"] and recipient != p["author_id"] and known(world, author, recipient, c["date"]):
                        friend_guest_replies += 1
            previous[c["slot"]] = author
    nposts = schedule["posting_activity"]
    degree = degree_at_snapshot(world)
    activity_rank = {a: min(3, rank*4//len(actors)) for rank,a in enumerate(sorted(actors,key=lambda a:world["actor_activity"][a]["comment_activity"]))}
    rows = []
    for a, b in itertools.permutations(actors, 2):
        rows.append({"sender": a, "host": b, "personal": known(world,a,b,world["reference_date"]),
            "sender_comment_activity_quartile": activity_rank[a]+1,
            "host_degree_bin": "0" if degree[b] == 0 else "1-2" if degree[b] <= 2 else "3+",
            "host_post_opportunities": nposts[b], "hosted_comments": counts[(a,b)], "direct_replies": directed_reply[(a,b)]})

    def agg(selected: list[dict]) -> dict:
        n = len(selected)
        denom = sum(r["host_post_opportunities"] for r in selected)
        comments = sum(r["hosted_comments"] for r in selected)
        return {"directional_pairs": n, "post_opportunities": denom, "comments": comments,
            "comments_per_post_opportunity": comments/denom if denom else None,
            "pairs_with_any_comment": sum(r["hosted_comments"]>0 for r in selected),
            "pairs_with_at_least_three_comments": sum(r["hosted_comments"]>=3 for r in selected)}

    grouped = {str(label): agg([r for r in rows if r["personal"]==label]) for label in [True,False]}
    strata = []
    for aq, db in itertools.product(range(1,5), ["0","1-2","3+"]):
        cell = [r for r in rows if r["sender_comment_activity_quartile"]==aq and r["host_degree_bin"]==db]
        if cell:
            strata.append({"sender_activity_quartile":aq,"host_degree_bin":db,
                "personal":agg([r for r in cell if r["personal"]]),
                "nonpersonal":agg([r for r in cell if not r["personal"]])})
    ev = {}
    for label in [True,False]:
        selected = [e for e in exposures if known(world,e["viewer_id"],e["host_id"],e["date"])==label]
        ev[str(label)] = {"post_viewer_opportunities":len(selected),
            "mean_view_probability":sum(e["p_view"] for e in selected)/len(selected) if selected else None,
            "observed_views":sum(e["viewed"] and e["observed_before_snapshot"] for e in selected),
            "observed_primary_comments":sum(e["comment_attempt"] and e["observed_before_snapshot"] for e in selected)}
    return {"grouped":grouped,"activity_degree_strata":strata,"exposure_at_time":ev,
        "third_party_page_personal_replies":friend_guest_replies,"directed_pair_rows":rows,
        "all_posts":len(schedule["post_slots"]),"all_comments":sum(p["comment_count"] for p in schedule["post_slots"]),
        "empty_threads":sum(p["comment_count"]==0 for p in schedule["post_slots"]),
        "max_thread_comments":max((p["comment_count"] for p in schedule["post_slots"]),default=0)}


def validate(world: dict, schedule: dict, exposures: list[dict]) -> dict:
    profiles = {p["actor_id"]:p for p in world["actors_private_seed"]}
    ids = set(profiles)
    er = {e["receipt_id"]:e for e in exposures}
    assert len(er)==len(exposures)
    post_counts = Counter()
    total_comments=0
    for p in schedule["post_slots"]:
        assert p["author_id"] in ids
        assert p["date"] <= schedule["reference_date"]
        post_counts[p["author_id"]]+=1
        assert p["comment_count"]==len(p["comment_slots"])
        observed_authors=[]
        for i,c in enumerate(p["comment_slots"],1):
            assert c["slot"]==i and c["suggested_author"] in ids
            assert c["date"] <= schedule["reference_date"] and c["date"] >= p["date"]
            if c["reply_to_slot"] is not None:
                parent=p["comment_slots"][c["reply_to_slot"]-1]
                assert c["reply_to_slot"]<i
                assert datetime.fromisoformat(parent["timestamp"])<datetime.fromisoformat(c["timestamp"])
                assert parent["suggested_author"]!=c["suggested_author"]
            if c["suggested_author"] != p["author_id"]:
                e=er[c["view_receipt_id"]]
                assert e["post_id"]==p["id"] and e["viewer_id"]==c["suggested_author"]
                assert e["viewed"] and e["observed_before_snapshot"]
                assert datetime.fromisoformat(e["observed_at"]) <= datetime.fromisoformat(c["timestamp"])
            observed_authors.append(c["suggested_author"])
            total_comments+=1
        assert p["host_participates"] == (p["author_id"] in observed_authors)
    assert {a:post_counts[a] for a in ids}==schedule["posting_activity"]
    for p in profiles.values():
        birthday=date.fromisoformat(p["birth_date"])
        eighteen=date(birthday.year+18,birthday.month,birthday.day)
        assert eighteen<=date(2024,1,1)
        for h in p["school_history"]:
            started=date.fromisoformat(h["start_at"])
            seventeen=date(birthday.year+17,birthday.month,birthday.day)
            assert started>=seventeen
        for h in p["work_history"]:
            assert date.fromisoformat(h["start_at"])>=eighteen
            overlap=[s for s in p["school_history"] if h["start_at"]<=(s.get("end_at") or world["reference_date"]) and s["start_at"]<=(h.get("end_at") or world["reference_date"])]
            if overlap:assert h["employment_mode"]=="part_time_or_internship"
        if p["education_attained"]=="硕士":
            exception=p.get("education_timing_exception")
            justified_exception=bool(exception and exception.get("basis") and exception.get("master_completed_at","9999")<=world["reference_date"])
            if not justified_exception:
                assert p["age_at_snapshot"]>=23
                for h in p["school_history"]:
                    if h.get("end_at") and h.get("degree_level","本科")=="本科":
                        e=date.fromisoformat(h["end_at"])
                        assert date(e.year+2,e.month,e.day)<=date.fromisoformat(world["reference_date"])
    rel_keys={(r["source_id"],r["target_id"],r["relation_type"],r["context_id"]) for r in world["typed_relations"]}
    for r in world["typed_relations"]:
        assert r["source_id"] in ids and r["target_id"] in ids and r["source_id"]!=r["target_id"]
        reverse="child_of" if r["relation_type"]=="parent_of" else "parent_of" if r["relation_type"]=="child_of" else r["relation_type"]
        assert (r["target_id"],r["source_id"],reverse,r["context_id"]) in rel_keys
        assert r["end_at"] is None or r["start_at"]<=r["end_at"]
        assert r["start_at"]>=profiles[r["source_id"]]["birth_date"] and r["start_at"]>=profiles[r["target_id"]]["birth_date"]
        if r["relation_type"]=="parent_of":
            assert profiles[r["source_id"]]["age_at_snapshot"]-profiles[r["target_id"]]["age_at_snapshot"]>=20
    for c in world["private_contexts"]:
        if c["kind"]=="co_residence" and c["start_at"]<=world["reference_date"] and (c["end_at"] is None or c["end_at"]>=world["reference_date"]):
            assert all(profiles[a]["residence_coarse"]==c["region"] for a in c["member_ids"])
        if c["kind"]=="work":
            for a in c["member_ids"]:
                away=[r for r in world["private_contexts"] if r["kind"]=="co_residence"
                      and a in r["member_ids"] and r["region"]!=c["region"]
                      and c["start_at"]<=(r.get("end_at") or world["reference_date"])
                      and r["start_at"]<=(c.get("end_at") or world["reference_date"])]
                if away: assert c["member_work_modes"][a]["location_mode"]=="remote_or_hybrid"
    for e in exposures:
        assert 0<=e["p_view"]<=1 and 0<=e["p_comment_given_view"]<=1
        assert e["viewed"]==(e["u_view"]<e["p_view"])
        assert e["comment_attempt"]==(e["viewed"] and e["u_comment"]<e["p_comment_given_view"])
        if not known(world,e["viewer_id"],e["host_id"],e["date"]):
            assert e["network_hazard"]==0
        assert e["discovery_hazard"]>0  # No stranger excluded by relation status.
    return {"status":"passed","actors":len(ids),"posts":len(schedule["post_slots"]),"comments":total_comments,
        "checks":["full generated post count preserved","commenter exposure exists","replies occur after exposure and parent","role direction and time bounds","adult participants throughout observed window","positive public-discovery hazard for every nonself actor-post opportunity"]}


def main() -> None:
    p=argparse.ArgumentParser();p.add_argument("--worlds",nargs="+",default=SPLITS["development"])
    p.add_argument("--output",type=Path,default=ROOT/"reports/EXPOSURE_STRUCTURE_AUDIT.json")
    p.add_argument("--seed-registry",type=Path,required=True,help="Private per-world seeds; never publish hidden labels' seeds")
    args=p.parse_args()
    seeds=json.loads(args.seed_registry.read_text())
    records=[]
    for wid in args.worlds:
        base=ROOT/"data/private_base"/wid
        world=json.loads((base/"latent_world.json").read_text())
        schedule=json.loads((base/"schedule.json").read_text())
        exposures=json.loads((base/"exposure_log.json").read_text())
        valid=validate(world,schedule,exposures)
        rebuilt,log=make_schedule(world,seed=seeds[wid])
        assert rebuilt==schedule and log==exposures,"Deterministic reconstruction mismatch"
        network_off,off_log=make_schedule(world,network_multiplier=0.0,seed=seeds[wid])
        validate(world,network_off,off_log)
        pairtypes=defaultdict(set)
        for r in world["typed_relations"]:pairtypes[relation_pair(r["source_id"],r["target_id"])].add(r["relation_type"])
        records.append({"world_id":wid,"validation":valid,"deterministic_reconstruction":"passed",
            "original":summarize(world,schedule,exposures,seed=seeds[wid]),
            "uniform_count_matched_author_diagnostic":summarize(world,schedule,exposures,uniform=True,seed=seeds[wid]),
            "network_channel_off_same_latent_world":summarize(world,network_off,off_log,seed=seeds[wid]),
            "relation_types":dict(Counter(r["relation_type"] for r in world["typed_relations"])),
            "multi_role_dyads":sum(len(v)>1 and not v<={"parent_of","child_of"} for v in pairtypes.values()),
            "input_sha256":{n:sha(base/n) for n in ["latent_world.json","schedule.json","exposure_log.json"]}})
    legacy=PROJECT/"research_v7/reports/EXPOSURE_CAUSAL_VALIDITY_AUDIT.json"
    prior=json.loads(legacy.read_text())
    out={"scope":"Development structural mechanism audit, no language authoring, public gold, predictor output or comparative model score read.",
        "model_run":False,"human_realism_validation":False,
        "legacy_v7":{"source_sha256":sha(legacy),"verdict":prior["verdict"],"mechanism":prior["mechanism"]},
        "worlds":records,
        "interpretation":["Activity/degree strata condition on sender comment-activity quartiles and receiver latent degree; they are descriptive simulation checks, not calibrated platform causal effects.",
            "Uniform diagnostic retains each generated thread's comment count and reassigns nonhost speakers uniformly. It is a counterfactual structural control, not an authored alternative dataset.",
            "Network-off control uses identical private facts, post opportunities, topic/public-discovery parameters and keyed random draws. Label/history files are not changed.",
            "At-time exposure labels honor relationship start dates; hosted-comment rates group by snapshot familiarity. Neither assumes role end means acquaintance disappears.",
            "Structure validation does not establish realistic language, public recoverability, calibrated relation priors, superiority or novelty."]}
    write_new(args.output,out)
    for r in records:
        row={"world_id":r["world_id"],"status":r["validation"]["status"]}
        for condition in ["original","uniform_count_matched_author_diagnostic","network_channel_off_same_latent_world"]:
            g=r[condition]["grouped"]
            row[condition]={"personal_rate":g["True"]["comments_per_post_opportunity"],"nonpersonal_rate":g["False"]["comments_per_post_opportunity"]}
        print(json.dumps(row,ensure_ascii=False))


if __name__=="__main__":main()
