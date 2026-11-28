"""Hold out one whole fixture group to test whether identical card titles reveal useful works."""
import sys
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.evidence import Evidence
from src.study_io import load,save


def audit(manifest, topical=False):
    groups=[]
    for item in manifest["groups"]:
        e=Evidence(ROOT/manifest["base"]/item["split"]/item["group"])
        relevant=set()
        for k in e.supported(e.views()[-1]):
            for g in e.support[k]["sets"]:
                for ref in g:
                    f=e.fragments[ref["fragment"]]
                    if f["post"] and e.pages[f["post"]]["owner"]!=e.target: relevant.add(f["post"])
        site=load(e.folder/"private/world_spec.json")["events"]["now"]["site"]
        groups.append([(p["title"],p["id"] in relevant) for p in e.pages.values()
                       if p["kind"]=="open_post" and p["owner"]!=e.target and
                       (not topical or site in e.fragments[p["id"]]["text"])])
    scores=[]
    for i,items in enumerate(groups):
        total=Counter(t for j,g in enumerate(groups) if i!=j for t,y in g)
        pos=Counter(t for j,g in enumerate(groups) if i!=j for t,y in g if y)
        labels=[(y,(pos[t]+1)/(total[t]+2)) for t,y in items]
        positives=[s for y,s in labels if y];negatives=[s for y,s in labels if not y]
        pairs=len(positives)*len(negatives)
        concordant=sum((a>b)+0.5*(a==b) for a in positives for b in negatives)
        scores.append({"group":manifest["groups"][i]["group"],"positive":len(positives),"negative":len(negatives),
                       "pairs":pairs,"concordant":concordant,"auroc":concordant/pairs if pairs else None})
    valid=[s["auroc"] for s in scores if s["auroc"] is not None]
    result={"source":"card title only; leave-one-group-out; smoothed empirical title rate; synthetic fixture only",
            "macro_auroc":sum(valid)/len(valid) if valid else None,"valid_group_count":len(valid),"groups":scores}
    if not topical:
        result["within_same_site_posts"]=audit(manifest,True)
    return result


if __name__=="__main__":
    data=audit(load(ROOT/"artifacts/worlds/split_manifest.json"))
    save(ROOT/"artifacts/gates/title_audit.json",data)
    print(data["macro_auroc"],data["valid_group_count"])
