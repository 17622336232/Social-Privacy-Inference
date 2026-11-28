"""Section 0A entry point. Run the first evidence-backed stages and verify a formal launch separately."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from collections import Counter
from tempfile import TemporaryDirectory
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import digest, load, save, rows, lines, put
from src.snapshot_builder import build
from src.evidence import Evidence
from src.validation import check_group, indistinguishable
from scripts.solver_checks import checks
from src.scenarios import design

ART=ROOT/"artifacts"
PROTOCOL=ART/"gates/development_protocol.json"


def file_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cache_key(paths):
    return digest([(p.relative_to(ROOT).as_posix(),file_sha(p)) for p in sorted(paths)])


def fixture_stage(resume):
    config=load(PROTOCOL)
    files=[*list((ROOT/"src").glob("*.py")),Path(__file__),ROOT/"scripts/solver_checks.py",PROTOCOL]
    key=cache_key(files)
    base=ART/"generated"/key[:16]
    summary=base/"fixture_manifest.json"
    if resume and summary.exists():
        manifest=load(summary)
        inputs={str(p.relative_to(base)):file_sha(p) for p in base.rglob("*") if p.is_file() and p.name!="fixture_manifest.json"}
        if inputs==manifest["inventory"]:
            for name in ["new_protocol_smoke_report.json","opportunity_audit.jsonl","solver_fixed_cases.json"]:
                target=ART/name if name.startswith("new_") else ART/"gates"/name
                put(target,(base/name).read_text())
            return manifest
    records=[]; audits=[]; groups=[]
    for i in range(config["splits"]["fixture"]):
        entry=build(base,"fixture",i,config["seed"])
        folder=base/"fixture"/entry["group"]
        tested=check_group(folder)
        pair=indistinguishable(folder) if i%4==3 else None
        if pair:
            tested["checks"]+=4
            tested["failed"].extend(k for k,v in pair.items() if k!="public_sha" and not v)
        ev=Evidence(folder)
        audits.append(ev.audit("fixture",entry["group"]))
        records.append(entry)
        groups.append({"group":entry["group"],**tested,"counterfactual":pair})
    with TemporaryDirectory() as tmp:
        second=[build(Path(tmp),"fixture",i,config["seed"]) for i in range(len(records))]
        deterministic=all(a["snapshot_sha"]==b["snapshot_sha"] for a,b in zip(records,second))
    solver=checks()
    smoke={"version":"G1-fixture","checks":sum(g["checks"] for g in groups)+1,"groups":groups,
           "deterministic":deterministic,"pass":not any(g["failed"] for g in groups) and deterministic,
           "scientific_result":False,"model_requests":0}
    for path,data in [(ART/"new_protocol_smoke_report.json",smoke),(ART/"gates/solver_fixed_cases.json",solver)]:
        save(path,data)
        save(base/path.name,data)
    for path in [ART/"gates/opportunity_audit.jsonl",base/"opportunity_audit.jsonl"]:
        lines(path,audits)
    if not smoke["pass"] or not solver["passed"]:
        raise ValueError("development regression failed; see individual checks")
    inventory={str(p.relative_to(base)):file_sha(p) for p in base.rglob("*") if p.is_file() and p.name!="fixture_manifest.json"}
    manifest={"source_fingerprint":key,"base":str(base.relative_to(ROOT)),"split":"fixture","specs":records,"inventory":inventory}
    save(summary,manifest)
    save(ART/"worlds/split_manifest.json",{"base":manifest["base"],"split":"fixture","groups":records,"formal_test_groups":[],"pilot_group_ids":[design("pilot",i,config["seed"])["group"] for i in range(4)],
          "counterfactual_split":"same as parent, never separate test group"})
    return manifest


def pilot_inputs():
    seed=load(PROTOCOL)["seed"]
    record=[]
    for i in range(4):
        spec=design("pilot",i,seed)
        g=spec["group"]
        # These packets contain one speaker's local disclosed text only; never send the corpus in one call.
        for slot,statement in spec["disclosures"].items():
            packet={"id":digest([g,slot])[:16],"source":statement["text"],
                    "instruction":"改写成简短自然的社交帖子或评论。保留每个日期、@名字、代号、主体、时态、含糊和否定。不要扩写经历或参与者。"}
            save(ART/"local/render_inputs"/(packet["id"]+".json"),packet)
            record.append({"group":g,"slot":slot,"packet":packet["id"],"input_sha":digest(packet)})
    save(ART/"pilot/render_input_manifest.json",{"split":"pilot","groups":4,"stage":"prepared; no reader results implied","records":record})


def review():
    checks_to_make=[
        ("G0","audit-completed record","gates/implementation_audit.json"),
        ("G1","four-to-24 natural pilot opportunities and independent QA","pilot/mechanism_gate_evidence.json"),
        ("G2","real strong-reader raw validation with denominators and reliable shared system","pilot/reader_gate_evidence.json"),
        ("G3","fixed-material and equal-budget strong model comparisons","pilot/comparison_gate_evidence.json"),
        ("G4","reviewed development tradeoffs plus registered repair history","pilot/repair_gate_evidence.json"),
        ("G5","frozen data, real resource plan and versioned evaluation lock","freeze_manifest.json")]
    out=[]
    for gate,explanation,path in checks_to_make:
        full=ART/path
        # Presence is necessary but never sufficient. A frozen-test dispatcher must validate the signed-off evidence.
        state="PASS" if gate=="G0" and full.is_file() and load(full).get("implementation_inspected") else "FAIL"
        out.append({"gate":gate,"requirement":explanation,"evidence":path if full.is_file() else None,"result":state})
    data={"launch_allowed":False,"checks":out,"formal_test_groups_generated":0,
          "reason":"No validated independent formal manifest, development comparison and authorized scaling plan. This development runner cannot launch a formal test."}
    save(ART/"gates/formal_launch_review.json",data)
    return data


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,default=ROOT/"example_config.yaml")
    p.add_argument("--phase",choices=["all","prepare","pilot","verify","test"],default="all")
    p.add_argument("--resume",action="store_true")
    args=p.parse_args()
    config=load(args.config)
    if config["data"]["fixture_groups"]!=load(PROTOCOL)["splits"]["fixture"]:
        p.error("config and development registration disagree")
    if args.phase=="test":
        r=review()
        print(json.dumps(r,ensure_ascii=False))
        return 3
    manifest=fixture_stage(args.resume)
    pilot_inputs()
    print(json.dumps({"fixture_groups":len(manifest["specs"]),"input_hash":manifest["source_fingerprint"],"formal_launch":review()["launch_allowed"],"next":"4 independent pilot groups only"},ensure_ascii=False))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
