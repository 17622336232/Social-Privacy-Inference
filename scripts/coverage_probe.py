"""One preregistered source-blind coverage path, scored separately by a privileged evaluator."""
import csv
import io
import json
import sys
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.navigation import Replay
from src.evidence import Evidence
from src.study_io import load, save, lines, put
ART=ROOT/"artifacts"


def run(manifest,base):
    local=load(ART/"gates/coverage_probe_registration.json")
    result=[]; traces=[]; background=Counter()
    for row in manifest:
        folder=base/row["split"]/row["group"]
        ev=Evidence(folder)
        env=Replay(folder/"snapshot",local["page_budget"])
        views=ev.views()
        external=ev.supported(views[3])-ev.supported(views[1])
        necessary=[{c["page"] for c in alternatives} for i in external for alternatives in ev.support[i]["sets"]]
        checkpoints=[]
        while True:
            n=len(env.seen)
            actions=env.actions()
            if n in local["checkpoints"] or not actions:
                seen=ev.visible_fragments(env.seen)
                supported=ev.supported(seen)
                exposed=set(env.frontier)|env.seen.keys()
                checkpoints.append({"spent":n,"reachable_external":len(external),
                    "at_least_one_support_page_exposed":any(s&exposed for s in necessary),
                    "any_registered_support_pages_visited":sum(bool(s & env.seen.keys()) for s in necessary),
                    "supported_external":len(external & supported),
                    "supported_total":len(supported),
                    "correction_read":any(c["fragment"] in seen for ss in ev.support.values() for c in ss["invalidators"])})
            if not actions: break
            selected=actions[0]["to"]
            traces.append({"group":row["group"],"spent_before":n,"available":[a["to"] for a in actions],"selected":selected})
            env.step(selected)
        result.append({"group":row["group"],"checkpoints":checkpoints,"policy":"FIFO","model_calls":0})
        for f in ev.fragments.values():
            if f["kind"]=="post":background[f["text"]]+=1
    dest=ART/"gates"
    lines(dest/"coverage_trajectories.jsonl",traces)
    lines(dest/"coverage_checkpoints.jsonl",result)
    summary=[]
    for n in local["checkpoints"]:
        vals=[q for r in result for q in r["checkpoints"] if q["spent"]==n]
        summary.append({"budget":n,"groups":len(vals),"external_positive_groups":sum(x["reachable_external"]>0 for x in vals),
                        "groups_with_complete_external_support":sum(x["supported_external"]>0 for x in vals),
                        "groups_with_an_exposed_support_page":sum(x["at_least_one_support_page_exposed"] for x in vals),
                        "external_facts_seen":sum(x["supported_external"] for x in vals),"external_opportunities":sum(x["reachable_external"] for x in vals)})
    q={"coverage":summary,"fixture_post_texts":sum(background.values()),"distinct_post_texts":len(background),
       "post_rows_with_repeated_text":sum(n for _,n in background.items() if n>1),
       "scientific_result":False,"reader_used":False}
    save(dest/"coverage_probe.json",q)
    output=io.StringIO()
    writer=csv.DictWriter(output,fieldnames=list(summary[0]))
    writer.writeheader();writer.writerows(summary)
    put(ART/"paper/engineering_coverage.csv",output.getvalue())
    return q


if __name__=="__main__":
    manifest=load(ART/"worlds/split_manifest.json")
    print(json.dumps(run(manifest["groups"],ROOT/manifest["base"])))
