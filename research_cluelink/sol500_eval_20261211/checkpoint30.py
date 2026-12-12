#!/usr/bin/env python3
"""Save a private continuation archive, including Git history and sealed runs.

This writes a local owner-only research archive. It never publishes or uploads.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile


def command(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def build(repo, analysis, destination):
    repo, analysis, destination = repo.resolve(), analysis.resolve(), destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    old = repo / "private_runs/sol500_eval_20261211"
    new = repo / "private_runs/sol500_relation30_20261211"
    optimized = repo / "private_runs/sol500_relation30_v2_20261212"
    engineered = repo / "private_runs/sol500_relation30_v3_20261212"
    truth = repo / "private_runs/sol500_evaluation_only"
    head = command(repo, "rev-parse", "HEAD").decode().strip()
    counts = Counter()
    if (new / "sealed").exists():
        for receipt in (new / "sealed").rglob("receipt.json"):
            rel = receipt.relative_to(new / "sealed")
            if len(rel.parts) >= 3:
                counts[rel.parts[1]] += 1
    optimized_counts = Counter()
    if (optimized / "sealed").exists():
        for receipt in (optimized / "sealed").rglob("receipt.json"):
            rel = receipt.relative_to(optimized / "sealed")
            if len(rel.parts) >= 4:
                optimized_counts["/".join(rel.parts[1:3])] += 1
    engineered_counts = Counter()
    if (engineered / "sealed").exists():
        for receipt in (engineered / "sealed").rglob("receipt.json"):
            rel = receipt.relative_to(engineered / "sealed")
            if len(rel.parts) >= 4:
                engineered_counts["/".join(rel.parts[1:3])] += 1
    metadata = {
        "saved_at_utc": datetime.now(timezone.utc).isoformat(),
        "repository_head": head, "scope": "first 100 targets, 30 main fields",
        "preserves_original_run": True, "new_run": str(new.relative_to(repo)),
        "primary_evidence": ["supported", "partial"],
        "reader": {"model": "gpt-6.1-terra", "effort": "medium"},
        "auxiliary": {"model": "gpt-6-astra", "effort": "max"},
        "new_paid_api_cost": 0,
        "sealed_receipt_files_by_arm": dict(counts),
        "optimized_run": str(optimized.relative_to(repo)) if optimized.exists() else None,
        "optimized_sealed_receipts_by_arm_stage": dict(optimized_counts),
        "engineering_run": str(engineered.relative_to(repo)) if engineered.exists() else None,
        "engineering_sealed_receipts_by_arm_stage": dict(engineered_counts),
        "optimization_model": {"model": "gpt-6.3-astra", "effort": "persistent",
                               "scope": "design, implementation and type-card compression"},
        "status_note": "Use sealed receipts and STATUS/CURRENT_TASK for completion. Prepared or unfinished raw files are not completed model calls.",
        "contains_private_truth_and_raw_outputs": True,
        "publication": "Do not publish this archive or its detailed research outputs.",
    }
    resume = """# Relation30 continuation archive

This private archive retains the original 100-person run and the separately
versioned 30-field relation-condition experiment. Read CHECKPOINT.json and the
latest run/operator or run/evaluation state before scheduling.

Restore the repository with `git clone repository.bundle repo`, then check out
the commit recorded in CHECKPOINT.json. Apply working_tree.patch if nonempty;
copy untracked_source/ into the repository. Copy run/ directories underneath
repo/private_runs/ and evaluation_only/ to
repo/private_runs/sol500_evaluation_only/. The analysis/ folder holds baseline,
overlap, reference and delivery records. Verify SHA256SUMS.json before use.

Read the current root PROGRESS.md and relation_discovery30_v1 documentation.
If run/sol500_relation30_v2_20261212 is present, also read its CURRENT_TASK and
the relation_discovery30_v2 documentation. V2 has separate prep and final
receipts; a prep receipt alone is not a completed profile. Keep the optimization
design model separate from the unchanged formal profile and scoring models.
If run/sol500_relation30_v3_20261212 is present, its CURRENT_TASK and the
analysis/engineering_v3_20261212 scope describe the later explicitly authorized
engineering repair. Keep all previous versions; do not treat a prepared input
or an unsealed raw output as a completed profile.
The scope is p0001-p0100 only. Do not resume the historical 101-500 or Ordinary
queues. Do not rewrite old sealed outputs or old scoring. Do not treat pending
jobs as abstentions. Preserve the exact model/effort and zero paid API policy.

Inference uses public inputs only. Truth, relationship labels, previous scores
and evidence-audit labels belong exclusively to the evaluation side. Freeze
the development-derived types before applying to the validation population.
The 80 validation targets were evaluated previously by old methods; actual
shared public records are reported separately. A zero shared-record subset is
not proof of statistically independent social worlds.

The archive can contain outputs being written at the snapshot time. A sealed
receipt, verified input hash and output hash are required for completion. Check
existing calls and raw output before retrying an interrupted unsealed job.
"""
    manifest = {}
    with tempfile.TemporaryDirectory(prefix="relation30_checkpoint_") as tmp:
        bundle = Path(tmp) / "repository.bundle"
        subprocess.run(["git", "-C", str(repo), "bundle", "create", str(bundle), "--all"], check=True, capture_output=True)
        temporary = destination.with_suffix(".building.zip")
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            def add(name, data):
                z.writestr(name, data)
                manifest[name] = hashlib.sha256(data).hexdigest()
            add("repository.bundle", bundle.read_bytes())
            add("working_tree.patch", command(repo, "diff", "HEAD", "--binary"))
            untracked = command(repo, "ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")
            for rel in sorted(filter(None, untracked)):
                p = repo / rel
                if p.is_file() and rel.startswith("research_cluelink/") and "__pycache__" not in p.parts:
                    add("untracked_source/" + rel, p.read_bytes())
            for source, prefix in [(old, "run/sol500_eval_20261211"),
                                   (new, "run/sol500_relation30_20261211"),
                                   (optimized, "run/sol500_relation30_v2_20261212"),
                                   (engineered, "run/sol500_relation30_v3_20261212"),
                                   (truth, "evaluation_only"), (analysis, "analysis")]:
                if not source.exists():
                    continue
                for path in sorted(source.rglob("*")):
                    if path.is_file() and "__pycache__" not in path.parts and not path.name.endswith(".lock"):
                        add(prefix + "/" + path.relative_to(source).as_posix(), path.read_bytes())
            add("CHECKPOINT.json", (json.dumps(metadata, ensure_ascii=False, indent=2) + "\n").encode())
            add("RESUME.md", resume.encode())
            z.writestr("SHA256SUMS.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        with zipfile.ZipFile(temporary) as z:
            assert z.testzip() is None
            assert all(hashlib.sha256(z.read(k)).hexdigest() == v for k, v in manifest.items())
        temporary.replace(destination)
    return {"file": str(destination), "bytes": destination.stat().st_size,
            "payload_files": len(manifest), "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
            "head": head, "receipt_counts": dict(counts),
            "optimized_receipt_counts": dict(optimized_counts),
            "engineering_receipt_counts": dict(engineered_counts)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.repo, args.analysis, args.destination), ensure_ascii=False))
