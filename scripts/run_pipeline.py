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


def publish_split(manifest,config):
    save(ART/"worlds/split_manifest.json",{"base":manifest["base"],"split":"fixture","groups":manifest["specs"],
          "formal_test_groups":[],"pilot_group_ids":[design("pilot",i,config["seed"])["group"] for i in range(4)],
          "counterfactual_split":"same as parent, never separate test group"})


def fixture_stage(resume):
    config=load(PROTOCOL)
    files=[*list((ROOT/"src").glob("*.py")),Path(__file__),ROOT/"scripts/solver_checks.py",PROTOCOL]
    key=cache_key(files)
    base=ART/"generated"/key[:16]
    summary=base/"fixture_manifest.json"
    if resume and summary.exists():
        manifest=load(summary)
        inputs={str(p.relative_to(base)):file_sha(p) for p in base.rglob("*") if p.is_file() and p.name!="fixture_manifest.json"}
        if manifest.get("source_fingerprint")==key and inputs==manifest["inventory"]:
            for name in ["new_protocol_smoke_report.json","opportunity_audit.jsonl","solver_fixed_cases.json"]:
                target=ART/name if name.startswith("new_") else ART/"gates"/name
                put(target,(base/name).read_text())
            publish_split(manifest,config)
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
    publish_split(manifest,config)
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
    from src.launch_review import review as evidence_review
    return evidence_review(ART)



def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--study",choices=["v6","v5","v4","v3"],default="v5",help="full-report research or historical bounded v3 development")
    p.add_argument("--config",type=Path,default=ROOT/"example_config.yaml")
    p.add_argument("--phase",choices=["all","prepare","pilot","verify","reader","test","develop","replay"],default="all")
    p.add_argument("--resume",action="store_true")
    p.add_argument("--offline",action="store_true",help="run local diagnostics only, even with an included subscription")
    p.add_argument("--once",action="store_true",help="advance all locally runnable V5 work, then print the current native research queue and return")
    args=p.parse_args()
    if args.study in ("v5", "v6") and args.phase in ("all", "develop", "test", "prepare"):
        pause = ART / "local" / args.study / "user_pause.json"
        if pause.is_file() and load(pause).get("status") == "USER_PAUSED":
            print(json.dumps({"status": "USER_PAUSED", "study": args.study, "project_complete": False}))
            return 0
    if args.study=="v6" and args.phase in ("develop","prepare","all","test"):
        if args.phase=="test":
            print(json.dumps({"status":"FORMAL_NOT_READY","reason":"V6 candidates require independent development and a frozen test roster."}))
            return 75
        from scripts.v6_queue import stage, watch
        if args.once or args.offline or args.phase=="prepare":
            print(json.dumps(stage(),ensure_ascii=False))
            return 0
        return watch()
    if args.study=="v5" and args.phase in ("develop","all","test"):
        if not args.offline and not args.once:
            from scripts.v5_watch import supervise
            return supervise(args.phase,args.resume)
        from scripts.v5_queue import lifecycle
        code,state=lifecycle(args.phase,args.offline,args.resume)
        print(json.dumps(state,ensure_ascii=False))
        return code
    if args.study=="v4" and args.phase in ("develop","all","test"):
        from scripts.v4_queue import lifecycle
        code,state=lifecycle(args.phase,args.offline,args.resume)
        print(json.dumps(state,ensure_ascii=False))
        return code
    config=load(args.config)
    if config["data"]["fixture_groups"]!=load(PROTOCOL)["splits"]["fixture"]:
        p.error("config and development registration disagree")
    if args.phase in ("test","verify","all","develop","replay"):
        from scripts.diagnosis_pipeline import execute,replay,formal,verify_public
        if args.phase=="verify":code,result=0,verify_public()
        elif args.phase=="test":code,result=formal(args.offline)
        elif args.phase=="replay":
            from scripts.diagnosis_pipeline import isolated_replay
            code,result=isolated_replay()
        else:
            code,result=execute(args.offline,resume=args.resume)
            if args.phase=="all" and code==0:
                decision=review()
                result["formal_allowed"]=decision["launch_allowed"]
                if decision["launch_allowed"]:
                    code,result["formal"]=formal(args.offline)
        print(json.dumps(result,ensure_ascii=False))
        return code
    manifest=fixture_stage(args.resume)
    pilot_inputs()
    if args.phase in ("all","pilot","verify","reader"):
        from scripts.coverage_probe import run as coverage_probe
        from scripts.prepare_pilot4 import prepare as prepare_pilot4
        from scripts.title_audit import audit as title_audit
        from scripts.reader_cases import prepare as reader_packets
        public_manifest=load(ART/"worlds/split_manifest.json")
        base=ROOT/public_manifest["base"]
        coverage_probe(public_manifest["groups"],base)
        save(ART/"gates/title_audit.json",title_audit(public_manifest))
        reader_packets(public_manifest["groups"],base,"fixture_probe")
        prepare_pilot4()
    reader_status=None
    if not args.offline and args.phase in ("all","reader"):
        from scripts.subscription_reader import run as run_reader
        reader_status=run_reader()["status"]
    print(json.dumps({"fixture_groups":len(manifest["specs"]),"input_hash":manifest["source_fingerprint"],
                      "formal_launch":review()["launch_allowed"],"included_subscription_probe":reader_status,
                      "scope":"four development groups only"},ensure_ascii=False))
    return 2 if reader_status in ("RESOURCE_BLOCKED","PARTIAL") else 0


if __name__=="__main__":
    raise SystemExit(main())
