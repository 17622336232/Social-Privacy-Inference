"""Capture an owner-only R1 checkpoint; never publish it to GitHub.

Live files that change during their read are omitted and explicitly listed.
Each included byte stream is hashed and the resulting ZIP is verified before
use. A snapshot does not certify model completion or semantic coverage.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import stat
import zipfile
from datetime import datetime, timezone


def checkpoint(root, destination):
    root, destination = Path(root).resolve(), Path(destination).resolve()
    base = root / "private/corpus_recovery_r1"
    if not base.is_dir() or destination.exists() or destination.is_relative_to(base):
        raise ValueError("Need existing private R1 state and a new external ZIP path")
    candidates = sorted(p for p in base.rglob("*") if p.is_file())
    candidates += [root / "design/recovery_r1" / name for name in
                   ("STUDY_REGISTRATION.json", "SOURCE_CLOSURE.json", "ROOT_SOURCE_CONFIG_FREEZE.json", "SEED_COMMITMENTS.json")]
    manifest, omitted = {}, []
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream, zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in candidates:
            relative = str(path.relative_to(root))
            if path.is_symlink():
                omitted.append({"path": relative, "reason": "symlink_not_followed"})
                continue
            before = path.stat()
            data = path.read_bytes()
            after = path.stat()
            if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino) or len(data) != before.st_size:
                omitted.append({"path": relative, "reason": "file_changed_during_snapshot"})
                continue
            archive.writestr(relative, data)
            manifest[relative] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        receipt = {"study_id": "relation_residual_recovery_r1", "captured_at": datetime.now(timezone.utc).isoformat(),
                   "classification": "PRIVATE_OWNER_ONLY_IRREPLACEABLE_RESEARCH_CHECKPOINT",
                   "includes_private_seed_material": True, "included_files": len(manifest), "omitted": omitted,
                   "completion_certified": False, "semantic_coverage_certified": False,
                   "public_metadata_copies": "Only commitments/registration bind the private state; public repository source remains in Git"}
        archive.writestr("MANIFEST_SHA256.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        archive.writestr("CHECKPOINT_STATUS.json", json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
        archive.writestr("README_PRIVATE.txt", "Private owner-only research state, including unreleased fictional study seeds, truth and actual partial model outputs. Never upload this checkpoint to public GitHub or give it to predictors. Incomplete attempts and failures remain incomplete. Consult original execution/read receipts; this ZIP is a byte-preserving snapshot, not certification of dataset or experimental completion.\n")
    with zipfile.ZipFile(destination) as archive:
        if archive.testzip() is not None:
            raise ValueError("Checkpoint ZIP CRC failed")
        for relative, item in manifest.items():
            data = archive.read(relative)
            if len(data) != item["bytes"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
                raise ValueError("Checkpoint exact byte verification failed")
    return {**receipt, "checkpoint": str(destination), "bytes": destination.stat().st_size,
            "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(), "zip_and_all_hashes_verified": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(checkpoint(args.root, args.destination), ensure_ascii=False))
