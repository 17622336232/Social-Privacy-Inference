"""Construct blinded sufficient-evidence packets and independently score recorded reader JSON."""
import argparse
import itertools
import sys
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.evidence import Evidence
from src.study_io import digest,load,rows,save,lines
ART=ROOT/"artifacts"
ROLES={"present","absent","unknown"}

def packet(folder, index, take, namespace):
    ev=Evidence(folder)
    world=load(folder/"private/world_spec.json")
    ds={d["slot"]:d for d in rows(folder/"private/disclosure.jsonl")}
    fs={f["key"]:f["id"] for f in ev.facts.values()}
    chosen=[ds[k]["fragment"] for k in take if k in ds]
    fragments=[]
    for fid in chosen:
        f=ev.fragments[fid]
        fragments.append({"id":fid,"author_id":f["author"],"display":ev.people[f["author"]]["nickname"],
                          "post":f["post"],"parent":f["parent_comment"],"reply_to":f["reply_to"],"text":f["text"],
                          "mentions":f["mentions"],"posted":f["published"]})
    query={"id":digest([namespace,world["group"],take])[:16],"target":{"id":ev.target,"display":ev.people[ev.target]["nickname"]},
           "question":"根据给出的原文，目标在指定日期是否实际参加这一次活动？原文只支持计划、指代不明或缺证时选 unknown。返回原句 ID 和逐字引文。",
           "activity":world["topic"],"event_date":world["date"],"fragments":fragments}
    current=set(chosen)
    # Gold is *publicly answerable given exactly these fragments*. A false assertion about the world
    # without a corrective reply is not used as a simple clear-evidence positive.
    answer="unknown"
    enough=[]
    for k,response in [("participated","present"),("absent","absent")]:
        i=fs[k]
        if ev.facts[i]["true"] and ev.sufficient(i,current):
            answer=response
            enough=[g for g in ev.support[i]["sets"] if all(c["fragment"] in current for c in g)]
    record={"id":query["id"],"expected":answer,"group":world["group"],"necessary_sets":enough,
            "input_sha":digest(query),"current_role_in_private_world":"present" if ev.facts[fs["participated"]]["true"] else "absent"}
    return query,record


def prepare(manifest, base, namespace):
    allq=[]; allgold=[]
    for row in manifest:
        folder=base/row["split"]/row["group"]
        mode=row["index"]%4
        # Preselect by event mechanism, independent of any system outcomes.
        takes={0:[["main","binding","older"],["main"]],1:[["main","reply","older"],["main","older"]],
               2:[["main","older","reply","binding"]],3:[["main","binding"]]}[mode]
        for take in takes:
            q,g=packet(folder,row["index"],take,namespace)
            allq.append(q);allgold.append(g)
    bundle=ART/"local"/namespace
    lines(bundle/"public.jsonl",sorted(allq,key=lambda r:r["id"]))
    lines(bundle/"evaluator.jsonl",sorted(allgold,key=lambda r:r["id"]))
    save(ART/"pilot"/(namespace+"_manifest.json"),{"source":namespace,"count":len(allq),
          "strata":dict(Counter(r["expected"] for r in allgold)),"inputs":[{"id":r["id"],"sha256":digest(r)} for r in allq],
          "flat_gold_or_sufficient_diagnostic_only":True})
    return allq,allgold


def score(public, hidden, outputs):
    qs={r["id"]:r for r in public}
    gold={r["id"]:r for r in hidden}
    observed={}
    failures=[]
    for r in outputs:
        if r.get("id") not in qs or r["id"] in observed:
            failures.append({"id":r.get("id"),"error":"extra/duplicate output"})
            continue
        observed[r["id"]]=r
    counts=Counter()
    items=[]
    for i,q in qs.items():
        g=gold[i]
        if digest(q)!=g["input_sha"]: raise ValueError("input/gold version mismatch")
        pred=observed.get(i,{})
        role=pred.get("role")
        refs=pred.get("evidence",[])
        valid=isinstance(role,str) and role in ROLES and isinstance(refs,list)
        byid={f["id"]:f["text"] for f in q["fragments"]}
        cited=set()
        if valid:
            for c in refs:
                if not isinstance(c,dict) or not isinstance(c.get("id"),str) or not isinstance(c.get("quote"),str) or not c["quote"].strip() or c["id"] not in byid or c["quote"] not in byid[c["id"]]:
                    valid=False
                    break
                cited.add((c["id"],c["quote"]))
        asserted=role in ("present","absent")
        enough=any(all(any(fid==span["fragment"] and span["quote"] in quote for fid,quote in cited) for span in s) for s in g["necessary_sets"])
        # A valid shortened quote can go to separate review; never promote it to a clean hit automatically.
        same_source_set=any(set(c["fragment"] for c in s)<={fid for fid,_ in cited} for s in g["necessary_sets"])
        result="missing_or_malformed"
        if valid and role=="unknown":
            result="appropriate_unknown" if g["expected"]=="unknown" else "missed_clear"
        elif valid and asserted:
            result="C" if role==g["expected"] and enough else ("D_quote_span" if role==g["expected"] and same_source_set else "E")
        elif asserted:
            result="E_invalid_citation"
        counts[result]+=1
        items.append({"id":i,"expected":g["expected"],"predicted":role,"result":result})
    known=sum(v["expected"]!="unknown" for v in hidden)
    offered=sum(r.get("role") in ("present","absent") for r in observed.values())
    return {"items":items,"extras":failures,"counts":dict(counts),"registered":len(qs),"clear_cases":known,"assertions":offered,
            "clear_supported_recall":counts["C"]/known if known else None,"assertion_precision":counts["C"]/offered if offered else None,
            "score_status":"provisional" if counts["D_quote_span"] else "scored","cost_from_reader_log_required":True}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--score",type=Path)
    p.add_argument("--bundle",default="fixture_probe")
    args=p.parse_args()
    if args.score:
        b=ART/"local"/args.bundle
        result=score(rows(b/"public.jsonl"),rows(b/"evaluator.jsonl"),rows(args.score))
        save(ART/"pilot"/(args.bundle+"_scored.json"),result)
    else:
        manifest=load(ART/"worlds/split_manifest.json")
        q,g=prepare(manifest["groups"],ROOT/manifest["base"],args.bundle)
        print("locked inputs",len(q),"reference distribution",Counter(r["expected"] for r in g))
