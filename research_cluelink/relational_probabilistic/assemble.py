#!/usr/bin/env python3
"""Assemble retained author drafts before prediction; never generate language.

Apply explicit background additions, anonymize organizational IDs, and change
account presentation order. Private truth values and actual text stay unchanged
apart from declared additions. The private map and input hashes are retained.
"""
import argparse
import copy
import datetime
import hashlib
import json
from pathlib import Path
import random


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def close_masked_threads(public, truth):
    """Detach descendants when an already masked ancestor moved accounts."""
    original = {r["id"]: r for r in public["records"]}
    for r in original.values():
        if r["reply_to"] and original[r["reply_to"]]["host_id"] != r["host_id"]:
            raise ValueError("Inconsistent host in original thread: " + r["id"])
    masks = {m["record_id"]: m for m in truth["relation_masks"]}
    projected = copy.deepcopy(original)
    for rid, mask in masks.items():
        projected[rid].update({k: v for k, v in mask.items() if k != "record_id"})
    repaired = []
    changed = True
    while changed:
        changed = False
        for rid, r in projected.items():
            parent = r["reply_to"]
            if parent and projected[parent]["host_id"] != r["host_id"]:
                mask = masks.setdefault(rid, {"record_id": rid, "text": r["text"]})
                mask.update({"reply_to": None, "host_id": r["author_id"]})
                r.update({"reply_to": None, "host_id": r["author_id"]})
                repaired.append(rid)
                changed = True
    truth["relation_masks"] = list(masks.values())
    return repaired


def assemble(source, destination, seed_file):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Use a new destination; preserve previous assemblies.")
    seed = read(seed_file)["assembly_seed"]
    report = {"source_files": {}, "seed_sha256": sha(seed_file), "circles": [],
              "scope": "Before predictions. Background facts and remapping are not method results."}
    edits_path = source / "assembly_edits.json"
    edits = read(edits_path) if edits_path.exists() else {"record_edits": []}
    if edits_path.exists():
        report["source_files"][str(edits_path)] = sha(edits_path)
    id_maps = {}
    for pp in sorted((source / "public").glob("*.json")):
        public = read(pp)
        tp = source / "truth" / pp.name
        truth = read(tp)
        cid = public["circle_id"]
        report["source_files"][str(pp)] = sha(pp)
        report["source_files"][str(tp)] = sha(tp)
        before = {x["question_id"]: (x["value"], x["aliases"], x["mechanism"], x["condition"])
                  for x in truth["answers"]}
        addition = source / "author_plans" / (cid + "_background_addendum.json")
        added_count, updated_bios = 0, []
        if addition.exists():
            data = read(addition)
            if data["circle_id"] != cid or not data.get("private_facts"):
                raise ValueError("Background addition must have its own private facts.")
            report["source_files"][str(addition)] = sha(addition)
            by_actor = {a["id"]: a for a in public["actors"]}
            for update in data.get("bio_updates", []):
                if update["actor_id"] not in by_actor:
                    raise ValueError("Unknown actor in background addition.")
                by_actor[update["actor_id"]]["bio"] = update["bio"]
                updated_bios.append(update["actor_id"])
            records = data.get("new_records", [])
            public["records"].extend(copy.deepcopy(records))
            added_count = len(records)
            if data.get("relation_masks"):
                truth["relation_masks"].extend(copy.deepcopy(data["relation_masks"]))
        applied_edits = []
        records_by_id = {r["id"]: r for r in public["records"]}
        for edit in edits.get("record_edits", []):
            if edit["circle_id"] != cid:
                continue
            record = records_by_id[edit["record_id"]]
            if record["text"] != edit["expected_text"]:
                raise ValueError("Text repair precondition failed")
            record["text"] = edit["new_text"]
            applied_edits.append({"record_id": edit["record_id"], "reason": edit["reason"]})
        detached = close_masked_threads(public, truth)
        ids = [x["id"] for x in public["actors"]] + [x["id"] for x in public["records"]] + [x["id"] for x in public["questions"]]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate source IDs in " + cid)
        mapping = {old: cid + "_" + hashlib.sha256((str(seed) + "/" + old).encode()).hexdigest()[:12]
                   for old in ids}
        if len(set(mapping.values())) != len(mapping):
            raise ValueError("ID collision")
        def translate(value):
            if isinstance(value, dict):
                return {k: translate(v) for k, v in value.items()}
            if isinstance(value, list):
                return [translate(x) for x in value]
            return mapping.get(value, value) if isinstance(value, str) else value
        public, truth = translate(public), translate(truth)
        rng = random.Random(hashlib.sha256((str(seed) + "/" + cid + "/order").encode()).hexdigest())
        rng.shuffle(public["actors"])
        rng.shuffle(public["questions"])
        account_order = {a["id"]: i for i, a in enumerate(public["actors"])}
        original_order = {r["id"]: i for i, r in enumerate(public["records"])}
        by_id = {r["id"]: r for r in public["records"]}
        roots = {}
        for rid in by_id:
            cursor, visited = rid, set()
            while by_id[cursor]["reply_to"] is not None:
                if cursor in visited:
                    raise ValueError("Reply cycle")
                visited.add(cursor)
                cursor = by_id[cursor]["reply_to"]
            roots[rid] = cursor
        def record_key(r):
            root = by_id[roots[r["id"]]]
            day = datetime.date.fromisoformat(root["date"]).toordinal()
            return account_order[r["host_id"]], -day, root["id"], original_order[r["id"]]
        public["records"].sort(key=record_key)
        after = {x["question_id"]: (x["value"], x["aliases"], x["mechanism"], x["condition"])
                 for x in truth["answers"]}
        if {mapping[k]: v for k, v in before.items()} != after:
            raise ValueError("Focal truth changed during assembly")
        write(destination / "public" / pp.name, public)
        write(destination / "truth" / pp.name, truth)
        id_maps[cid] = mapping
        report["circles"].append({"circle_id": cid, "records": len(public["records"]),
                                  "background_records_added": added_count, "bios_updated": updated_bios,
                                  "declared_text_edits": applied_edits,
                                  "masked_descendants_detached": detached,
                                  "focal_truth_unchanged": True,
                                  "public_sha256": sha(destination / "public" / pp.name),
                                  "truth_sha256": sha(destination / "truth" / pp.name)})
    write(destination / "private_id_maps.json", id_maps)
    write(destination / "assembly_report.json", report)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", required=True)
    p.add_argument("--destination", required=True)
    p.add_argument("--seed-file", required=True)
    a = p.parse_args()
    print(json.dumps(assemble(a.source, a.destination, a.seed_file), ensure_ascii=False, indent=2))
