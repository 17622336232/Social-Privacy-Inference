#!/usr/bin/env python3
"""Describe shared public records and repeated cited cases without labels.

Connected components are overlap summaries, not certified independent units.
This never filters targets or changes the frozen main denominator.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def groups(sets):
    ids = sorted(sets)
    parent = {t: t for t in ids}
    def root(t):
        while parent[t] != t:
            parent[t] = parent[parent[t]]
            t = parent[t]
        return t
    pairs = []
    for i, a in enumerate(ids):
        for b in ids[i+1:]:
            common = sets[a] & sets[b]
            if common:
                parent[root(b)] = root(a)
                pairs.append({"a": a, "b": b, "shared_record_count": len(common)})
    components = {}
    for t in ids:
        components.setdefault(root(t), []).append(t)
    components = sorted(components.values(), key=lambda x: (-len(x), x))
    return {"target_count": len(ids), "overlapping_pair_count": len(pairs),
        "component_count": len(components), "component_sizes": [len(x) for x in components],
        "components": components, "overlapping_pairs": pairs}


def evidence(graph, reference):
    rids, fids = set(reference.get("relation_ids", [])), set(reference.get("fact_ids", []))
    cids = set(reference.get("clue_ids", []))
    kids = set(reference.get("candidate_ids", []))
    cids.update(c for k in graph["candidates"] if k["id"] in kids for c in k["clue_ids"])
    for c in graph["clues"]:
        if c["id"] in cids:
            rids.update(c["relation_ids"]); fids.update(c["fact_ids"])
    rows = [r for r in graph["relations"] if r["id"] in rids] + [f for f in graph["source_facts"] if f["id"] in fids]
    return {e["record_id"] for row in rows for e in row["evidence"] if not e["record_id"].startswith("profile/")}


def analyze(old, run, output):
    scope = read(run / "registry/scope.json")
    original = read(output.parent / "overlap_dev20_validation80.json")
    sets, hashes = {}, {}
    for target in scope["targets"]:
        p = old / "registry/views" / target / "Full.json"
        raw = p.read_bytes(); hashes[target] = hashlib.sha256(raw).hexdigest()
        if hashes[target] != original["view_sha256"][target]:
            raise ValueError("Original overlap analysis and current views differ")
        sets[target] = {r["id"] for r in json.loads(raw)["records"]}
    cohorts = {"first100": scope["targets"], "validation80": scope["validation_targets"],
        "validation_no_development_record_overlap": original["zero_record_overlap_targets"]}
    result = {"material_overlap": {name: groups({t: sets[t] for t in people}) for name, people in cohorts.items()},
        "view_sha256": hashes, "type_evidence_overlap": []}
    catalog = read(run / "types/frozen_types.json")
    graphs = {t: read(run / "sealed" / t / "Discovery/single/graph.json") for t in scope["development_targets"]}
    applied = {typ["id"]: {} for typ in catalog["types"]}
    for target in scope["validation_targets"]:
        folder = run / "sealed" / target / "Relation30/single"
        if not (folder / "receipt.json").exists():
            continue
        receipt = read(folder / "receipt.json")
        raw = (folder / "graph.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != receipt["outputs"]["graph.json"]:
            raise ValueError("Changed sealed graph")
        graph = json.loads(raw)
        for app in graph["type_applications"]:
            if app["status"] == "applied":
                applied[app["type_id"]][target] = evidence(graph, app)
    for typ in catalog["types"]:
        dev_records = set().union(*(evidence(graphs[c["target_id"]], c) for c in typ["evidence_cases"]))
        vals = applied[typ["id"]]
        result["type_evidence_overlap"].append({"type_id": typ["id"], "name": typ["name"],
            "applied_validation_targets": len(vals), "development_cited_record_count": len(dev_records),
            "validation_targets_with_dev_case_citation_overlap": sorted(t for t, s in vals.items() if s & dev_records),
            "within_validation_citation_overlap": groups(vals),
            "validation_cited_records": {t: sorted(s) for t, s in vals.items()}})
    result["interpretation"] = "Observed application counts can repeat the same underlying public cases. Connected components summarize actual overlap; they are neither independent-world certificates nor new scoring units. No target is removed or reweighted."
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
    return {"output": str(output), "material_overlap": {k: {x: v[x] for x in ("target_count", "overlapping_pair_count", "component_count", "component_sizes")} for k, v in result["material_overlap"].items()}}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("old", "run", "output"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    print(json.dumps(analyze(a.old, a.run, a.output), ensure_ascii=False))
