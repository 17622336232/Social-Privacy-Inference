#!/usr/bin/env python3
"""Assemble synthetic drafts without exposing author roles or private answers.

Inputs and the random ID seed stay private. Public outputs contain only the
declared public schema. No model is invoked and no empirical result is created.
All destination files must be new; failed/earlier drafts are never overwritten.
"""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import statistics


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(encode(value))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def remap(value, mapping):
    if isinstance(value, dict):
        return {key: remap(child, mapping) for key, child in value.items()}
    if isinstance(value, list):
        return [remap(child, mapping) for child in value]
    return mapping.get(value, value) if isinstance(value, str) else value


def order_records(public):
    by_id = {r["id"]: r for r in public["records"]}
    assert len(by_id) == len(public["records"]), "Duplicate record ID"
    threads = {r["id"]: [] for r in public["records"] if r["reply_to"] is None}
    for record in public["records"]:
        cursor, seen = record, set()
        while cursor["reply_to"] is not None:
            assert cursor["id"] not in seen, "Cyclic replies"
            seen.add(cursor["id"])
            cursor = by_id[cursor["reply_to"]]
        if record["reply_to"] is not None:
            threads[cursor["id"]].append(record)
    ordered = []
    for actor in sorted(public["actors"], key=lambda x: x["id"]):
        roots = [by_id[rid] for rid in threads if by_id[rid]["host_id"] == actor["id"]]
        for root in sorted(roots, key=lambda r: (r["date"], r["id"]), reverse=True):
            ordered.append(root)
            ordered.extend(sorted(threads[root["id"]], key=lambda r: (r["date"], r["id"])))
    assert len(ordered) == len(public["records"]), "Missing hosted records"
    return ordered


def stats(public):
    roots = [r for r in public["records"] if r["reply_to"] is None]
    comments = [r for r in public["records"] if r["reply_to"] is not None]
    lengths = [len(r["text"]) for r in comments]
    activity = [sum(r["author_id"] == a["id"] for r in public["records"]) for a in public["actors"]]
    return {
        "circle_id": public["circle_id"], "actors": len(public["actors"]),
        "evaluated_targets": len({q["target_id"] for q in public["questions"]}),
        "questions": len(public["questions"]), "records": len(public["records"]),
        "roots": len(roots), "comments": len(comments),
        "bio_fields": sum("bio" in a for a in public["actors"]),
        "post_median_characters": statistics.median(len(r["text"]) for r in roots),
        "comment_median_characters": statistics.median(lengths),
        "comment_min_characters": min(lengths), "comment_max_characters": max(lengths),
        "comments_at_most_10_characters": sum(n <= 10 for n in lengths),
        "actor_authored_records_min": min(activity), "actor_authored_records_max": max(activity),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-dir", type=Path, required=True)
    p.add_argument("--private-destination", type=Path, required=True)
    p.add_argument("--public-destination", type=Path, required=True)
    p.add_argument("--seed-file", type=Path, help="Existing private seed, for exact regeneration in a new destination")
    args = p.parse_args()
    for destination in (args.private_destination, args.public_destination):
        if destination.exists() and any(destination.iterdir()):
            p.error("Refusing nonempty destination: " + str(destination))
    paths = sorted(args.source_dir.glob("*.public.json"))
    if not paths:
        p.error("No *.public.json input")
    seed = read(args.seed_file)["seed_hex"] if args.seed_file else secrets.token_hex(32)
    mapping_all, manifest, provenance = {}, [], []
    staged = []
    for path in paths:
        public = read(path)
        truth_path = path.with_name(path.name.replace(".public.json", ".truth.json"))
        truth = read(truth_path)
        assert set(public) == {"circle_id", "actors", "records", "questions"}, "Unexpected public keys"
        assert public["circle_id"] == truth["circle_id"], "Public/truth circle mismatch"
        assert all(set(a) == {"id", "name"} for a in public["actors"]), "Actor metadata is not neutral"
        cid = public["circle_id"]
        mapping = {}
        for field, prefix in (("actors", "u"), ("records", "r"), ("questions", "q")):
            for entry in public[field]:
                old = entry["id"]
                assert old not in mapping, "Duplicate original ID"
                salt = f"{seed}|{cid}|{field}|{old}".encode()
                mapping[old] = f"{cid}_{prefix}_{hashlib.sha256(salt).hexdigest()[:12]}"
        assert len(set(mapping.values())) == len(mapping), "Randomized ID collision"
        assembled_public, assembled_truth = remap(public, mapping), remap(truth, mapping)
        assembled_public["actors"].sort(key=lambda a: a["id"])
        assembled_public["questions"].sort(key=lambda q: q["id"])
        assembled_public["records"] = order_records(assembled_public)
        public_name = cid + ".json"
        mapping_all[cid] = mapping
        provenance.append({"circle_id": cid, "public_source": str(path.resolve()), "public_source_sha256": digest(path),
                           "truth_source": str(truth_path.resolve()), "truth_source_sha256": digest(truth_path)})
        manifest.append({**stats(assembled_public), "path": public_name,
                         "sha256": hashlib.sha256(encode(assembled_public)).hexdigest()})
        staged.append((public_name, assembled_public, assembled_truth))
    # No writes until all source pairs have passed the assembly checks.
    for name, public, truth in staged:
        write(args.private_destination / "public" / name, public)
        write(args.private_destination / "truth" / name, truth)
        write(args.public_destination / name, public)
    write(args.private_destination / "seed.json", {"seed_hex": seed})
    write(args.private_destination / "id_maps.json", mapping_all)
    write(args.private_destination / "provenance.json", provenance)
    write(args.private_destination / "assembly_report.json", {"circles": manifest, "model_predictions": 0})
    print(json.dumps({"circles": manifest, "model_predictions": 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()
