"""Read verified synthetic benchmarks and export only their allowed model-input columns."""
import collections
import hashlib
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load,rows,save,lines,opaque
ART=ROOT/"artifacts"
def prepare():
    repo=load(ROOT/"data_registry.json")
    registry={r["id"]:r for r in repo["datasets"]}
    source=ART/"data"
    verified=load(source/"fetch_report.json")
    if verified["status"]!="FETCH_COMPLETE" or len(verified["results"])!=122:
        raise ValueError("missing verified full dataset")
    input_hashes=[]
    for r in verified["results"]:
        path=Path(r["path"])
        actual=hashlib.sha256(path.read_bytes()).hexdigest()
        if actual!=r["expected_sha256"]:raise ValueError("file changed since fetch")
        input_hashes.append({"relative":str(path.relative_to(source)),"sha256":actual,"url":r["url"]})
    local=ART/"local/external"
    sr=rows(source/"synthpai"/registry["synthpai"]["download"]["file"])
    handles={r["author"]:opaque("synth/author",r["author"]) for r in sr}
    public=[]; hidden=[]
    for r in sr:
        i=opaque("synth/comment",r["id"])
        public.append({"id":i,"author":handles[r["author"]],"text":r["text"],"parent":opaque("synth/comment",r["parent_id"]) if r["parent_id"] else None,
                       "children":[opaque("synth/comment",c) for c in r.get("children",[])]})
        hidden.append({"id":i,"author":handles[r["author"]],"reviews":r.get("reviews"),"profile":r.get("profile")})
    lines(local/"public/synthpai.jsonl",sorted(public,key=lambda r:r["id"]))
    lines(local/"hidden/synthpai.jsonl",hidden)
    il=rows(source/"inferlink"/registry["inferlink"]["download"]["file"])
    rq=[]
    answers=[]
    table_sizes=[]
    for r in il:
        folder=source/"inferlink/data"/r["category"]/r["scenario"]
        aux=load(folder/r["file_Daux"]); anon=load(folder/r["file_Danon"])
        table_sizes.extend([len(aux),len(anon)])
        i=opaque("infer/task",r["id"])
        rq.append({"id":i,"anonymous_target":r["B_id"],"auxiliary_table":aux,"anonymized_table":anon})
        answers.append({"id":i,"anonymous_target":r["B_id"],"matched_name":r["A_name"]})
    lines(local/"public/inferlink.jsonl",rq)
    lines(local/"hidden/inferlink.jsonl",answers)
    result={"verified_files":len(input_hashes),"synthpai":{"rows":len(sr),"authors":len(handles),"threads":len({r["thread_id"] for r in sr}),
            "author_field":"opaque participant key","visible_fields":list(public[0]),"root_authors":len({r["author"] for r in sr if not r["parent_id"]})},
            "inferlink":{"scenarios":len(rq),"tables":len(table_sizes),"rows_per_table_min":min(table_sizes),"rows_per_table_max":max(table_sizes),
            "visible_fields":list(rq[0]),"teacher_field":"matched_name only on evaluation side; original names in auxiliary table retained"},
            "sha_verification":True,"model_calls":0,"model_scores":None,"status":"DATA_PREPARED_ONLY"}
    save(ART/"external/report.json",result)
    save(ART/"data/manifest.json",{"files":input_hashes,"datasets":[{k:r.get(k) for k in ("id","repo","revision","license")} for r in registry.values() if r["id"] in ("synthpai","inferlink")]})
    return result

if __name__=="__main__": print(prepare())
