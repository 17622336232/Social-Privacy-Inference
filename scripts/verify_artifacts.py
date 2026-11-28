"""Independently rebuild the released development data and exercise the denial of formal testing."""
import hashlib
import json
import subprocess
import sys
import tempfile
from zipfile import ZipFile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load,save,rows

def main():
    meta=load(ROOT/"deliverables/manifest.json")["archives"]
    checks={}
    for m in meta:
        path=ROOT/m["file"]
        checks[m["file"]+"_sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()==m["sha256"]
        with ZipFile(path) as z:
            checks[m["file"]+"_crc"]=z.testzip() is None
            checks[m["file"]+"_safe_paths"]=all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
    with ZipFile(ROOT/"deliverables/development_data.zip") as data:
        checks["public_data_exact_allowlist"]=all(n=="manifest.json" or
            (len(Path(n).parts)==4 and Path(n).parts[2]=="snapshot" and Path(n).name in
             {"entry.json","accounts.jsonl","pages.jsonl","posts.jsonl","comments.jsonl"}) for n in data.namelist())
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        with ZipFile(ROOT/"deliverables/reproduction.zip") as z:z.extractall(base)
        p=subprocess.run(["bash","artifacts/reproduce.sh"],cwd=base,capture_output=True,text=True,timeout=90)
        if p.returncode:raise RuntimeError("clean rebuild failed: "+p.stderr[-700:])
        checks["clean_rebuild_all_commands"]=True
        def snapshots(root):
            groups=[]
            for path in ("artifacts/worlds/split_manifest.json","artifacts/pilot/pilot4_manifest.json"):
                groups.extend(load(root/path)["groups"])
            return [(r["group"],r["snapshot_sha"]) for r in groups]
        checks["12_public_snapshots_identical"]=len(snapshots(ROOT))==12 and snapshots(ROOT)==snapshots(base)
        checks["data_zip_byte_identical_from_clean_source"]=(base/"deliverables/development_data.zip").read_bytes()==(ROOT/"deliverables/development_data.zip").read_bytes()
        # Deliberately forge a stale launch flag. The entry point must recompute from evidence on resume.
        save(base/"artifacts/gates/formal_launch_review.json",{"launch_allowed":True})
        p=subprocess.run([sys.executable,"scripts/run_pipeline.py","--phase","test","--resume"],cwd=base,capture_output=True,timeout=30)
        checks["stale_launch_flag_refused_on_resume"]=p.returncode==3 and not load(base/"artifacts/gates/formal_launch_review.json")["launch_allowed"]
        checks["no_test_results_created"]=not (base/"artifacts/test/trajectories.jsonl").exists()
    report={"pass":all(checks.values()),"checks":checks,
            "scope":"software, package reproducibility, protected launch. No experimental method performance."}
    save(ROOT/"artifacts/verification.json",report)
    print(json.dumps(report,ensure_ascii=False))

if __name__=="__main__": main()
