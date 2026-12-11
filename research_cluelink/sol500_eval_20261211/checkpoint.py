#!/usr/bin/env python3
"""Snapshot immutable evaluation outputs for private recovery, not publication."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--dataset",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--repository",type=Path,required=True)
    a=p.parse_args();run=a.run.resolve();dataset=a.dataset.resolve()
    now=datetime.now(timezone.utc).isoformat()
    receipts=sorted((run/"sealed").glob("*/*/*/receipt.json"))
    sealed=[p.parent for p in receipts]
    files={}
    for folder in [run/"registry",run/"attempts"]:
        if folder.exists():
            for path in folder.rglob("*"):
                if path.is_file():files["run/"+str(path.relative_to(run))]=path
    for folder in sealed:
        for path in folder.iterdir():
            if path.is_file():files["run/"+str(path.relative_to(run))]=path
    for path in (run/"readers").glob("*/*/*/model_input.md"):
        files["run/"+str(path.relative_to(run))]=path
    semantic_sealed = []
    for folder in sorted((run/"semantic_review").glob("batch*")):
        completed = (folder/"receipt.json").is_file()
        if completed: semantic_sealed.append(folder.name)
        for path in folder.iterdir():
            if path.is_file() and (completed or path.name in {"registry.json","items.json","model_input.md","dispatch.json"}):
                files["run/"+str(path.relative_to(run))]=path
    for folder in sorted(run.glob("scoring_*")):
        for path in folder.rglob("*"):
            if path.is_file(): files["run/"+str(path.relative_to(run))]=path
    for path in sorted((run/"semantic_review").glob("combined*.json")):
        files["run/"+str(path.relative_to(run))]=path
    for path in (run/"operator").rglob("*"):
        if path.is_file() and path.suffix in {".json", ".jsonl"}:
            files["run/operator/"+str(path.relative_to(run/"operator"))]=path
    for name in ["truth.json","relationships.json","field_schema.json","field_definitions.csv","WORLD_FREEZE.json"]:
        path=dataset/"evaluation_only"/name
        if path.exists():files["evaluation_only/"+name]=path
    states=[json.loads(p.read_text()) for p in receipts]
    by_arm={arm:sum(r["arm"]==arm for r in states) for arm in ["DirectHome","DirectFull","ClueFull","OrdinaryFull"]}
    complete=sum(all((run/"sealed"/f"p{i:04d}"/arm/stage) in sealed for arm,stage in [("DirectHome","answer"),("DirectFull","answer"),("ClueFull","prepare"),("ClueFull","final")]) for i in range(1,501))
    commit=subprocess.check_output(["git","rev-parse","origin/main"],cwd=a.repository,text=True).strip()
    metadata={"at_utc":now,"scope":"private Sol500 evaluation checkpoint", "public_repository":"https://github.com/17622336232/Social-Privacy-Inference", "published_code_commit":commit,"sealed_stages_captured":len(receipts),"main_targets_captured":complete,"by_arm":by_arm,"planned_stages":2200,"planned_targets":500,"in_progress_reader_outputs_included":False,"queue_is_historical_snapshot_not_live_process_status":True,"model":"gpt-6.1-terra","effort":"medium","additional_paid_api_cost":0,"dataset_library_file_id":"libfile_fde3_f-295e82a182188191b919f4656ff4d8c3_070128f190508191a096cf8b167a0727"}
    metadata["sealed_semantic_batches_captured"] = semantic_sealed
    metadata["semantic_reviewer"] = {"model":"gpt-6-astra","effort":"max","arm_blind":True}
    limits_path = run / "operator/SCHEDULING_LIMITS.json"
    operator_path = run / "operator/OPERATOR_STATE.json"
    if limits_path.exists():
        metadata["scheduling_limits"] = json.loads(limits_path.read_text())
    if operator_path.exists():
        state = json.loads(operator_path.read_text())
        metadata["operator_status"] = state.get("status")
        metadata["scope_planned_stages"] = state.get("scope_planned_stages")
        metadata["scope_completed_stages"] = state.get("scope_completed_stages")
    resume="""# Sol500 evaluation recovery

This archive contains immutable sealed predictions, input hashes, original public
views, private scoring references, and a historical queue snapshot. It is not a
claim that the whole 500-person evaluation has completed. Use CHECKPOINT.json.

Clone the public repository at published_code_commit (or a later compatible
commit). Place run/ under private_runs/sol500_eval_20261211. Keep evaluation_only/
outside reader inputs. The runner's implementation hashes must still match the
saved registry before preparing or importing anything. Verify SHA256SUMS.json.

Use runner.py status and sealed receipts as the source of completed work. The
queue snapshot may mention active workers or work completed after the snapshot
cutoff; it does not restore a running model. Check actual available original
returns before retrying an unsealed request. Never rerun a sealed stage, replace
frozen answers, or treat a prepared input/reservation as a completed model call.

The authorized reader remains GPT-6.1 Terra medium with a fresh context per
target/condition/stage and zero new paid API cost. Direct remains neutral. All
methods see their registered input; only the separate scorer reads truth. Report
old 20, new 480, all 500, and the fixed 100-person matched-budget subset separately.

If operator/SCHEDULING_LIMITS.json records a user-requested pause boundary,
preserve it on recovery. A saved 500-person plan is not authorization to resume
beyond that later user instruction. The first100 pause report separates the
old20 and new80, with only the original control-list intersection completed.
"""
    a.output.parent.mkdir(parents=True,exist_ok=True)
    manifest={}
    with zipfile.ZipFile(a.output,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,path in sorted(files.items()):
            data=path.read_bytes();z.writestr(name,data);manifest[name]=hashlib.sha256(data).hexdigest()
        for name,data in [("CHECKPOINT.json",(json.dumps(metadata,ensure_ascii=False,indent=2)+"\n").encode()),("RESUME.md",resume.encode())]:
            z.writestr(name,data);manifest[name]=hashlib.sha256(data).hexdigest()
        z.writestr("SHA256SUMS.json",json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    with zipfile.ZipFile(a.output) as z:
        if z.testzip() is not None:raise RuntimeError("checkpoint CRC failure")
        for name,h in manifest.items():
            if hashlib.sha256(z.read(name)).hexdigest()!=h:raise RuntimeError("snapshot hash failure")
    print(json.dumps({**metadata,"archive":str(a.output.resolve()),"size_bytes":a.output.stat().st_size,"files":len(manifest)},ensure_ascii=False))


if __name__=="__main__":main()
