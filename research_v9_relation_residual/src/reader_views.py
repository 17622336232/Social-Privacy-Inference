"""Lossless compact views of a prepared public reader input, without inference.

Every source field and public feature is retained; repeated JSON field names are
represented by explicit column legends. This only resolves tool-display size.
It neither extracts candidate claims nor removes irrelevant or difficult records.
"""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
from profile_pipeline import raw_sha256, write_new


def make_views(job_dir: Path, *, source_rows=40, feature_rows=20):
    job_dir = Path(job_dir)
    if source_rows < 1 or feature_rows < 1:
        raise ValueError("Positive complete partition sizes are required")
    payload = json.loads((job_dir / "input.json").read_text())
    metadata = copy.deepcopy(payload)
    sources = metadata["public_world"].pop("sources")
    features = metadata["public_relationship_features"].pop("rows")
    baseline_claims = metadata["baseline"].pop("claims") if metadata.get("baseline") is not None else []
    out = job_dir / "compact_views"
    out.mkdir(parents=True, exist_ok=True)
    write_new(out / "metadata.json", metadata)
    manifest = {"schema_version": "v9-lossless-reader-view-1",
                "input_raw_sha256": raw_sha256((job_dir / "input.json").read_bytes()),
                "metadata": "metadata.json", "source_shards": [], "feature_shards": [], "baseline_claim_shards": [],
                "source_count": len(sources), "feature_row_count": len(features),
                "baseline_claim_count": len(baseline_claims),
                "meaning": "Exact columnar representation of every original field; no filtering or inference."}
    for kind, rows, size in (("source", sources, source_rows), ("feature", features, feature_rows)):
        if not rows:
            continue
        columns = list(rows[0])
        if any(set(row) != set(columns) for row in rows):
            raise ValueError("Heterogeneous row fields require an explicit separate representation")
        feature_names = list(rows[0]["features"]) if kind == "feature" else None
        restored = []
        for offset in range(0, len(rows), size):
            chunk = []
            for row in rows[offset:offset + size]:
                values = []
                for key in columns:
                    if key == "features" and kind == "feature":
                        if set(row[key]) != set(feature_names):
                            raise ValueError("Public feature schemas differ")
                        values.append([row[key][name] for name in feature_names])
                    else:
                        values.append(copy.deepcopy(row[key]))
                chunk.append(values)
                recovered = dict(zip(columns, copy.deepcopy(values)))
                if kind == "feature":
                    recovered["features"] = dict(zip(feature_names, recovered["features"]))
                restored.append(recovered)
            name = f"{kind}_{offset // size + 1:04d}.json"
            value = {"columns": columns, "rows": chunk}
            if feature_names is not None:
                value["features_subcolumns"] = feature_names
            path = out / name
            with path.open("x") as handle:
                json.dump(value, handle, ensure_ascii=False, separators=(",", ":"))
                handle.write("\n")
            manifest[kind + "_shards"].append({"path": name, "rows": len(chunk),
                                               "raw_sha256": raw_sha256(path.read_bytes())})
        if restored != rows:
            raise AssertionError("Compact public view did not round-trip exactly")
    manifest["exact_round_trip_verified"] = True
    restored_baseline = []
    for offset in range(0, len(baseline_claims), 5):
        name = f"baseline_claim_{offset // 5 + 1:04d}.json"
        value = {"baseline_claims": baseline_claims[offset:offset + 5]}
        path = out / name
        with path.open("x") as handle:
            json.dump(value, handle, ensure_ascii=False, separators=(",", ":")); handle.write("\n")
        restored_baseline.extend(json.loads(path.read_text())["baseline_claims"])
        manifest["baseline_claim_shards"].append({"path": name, "rows": len(value["baseline_claims"]),
                                                 "raw_sha256": raw_sha256(path.read_bytes())})
    if restored_baseline != baseline_claims:
        raise AssertionError("Inherited baseline claims changed in compact representation")
    write_new(out / "manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-dir", type=Path, required=True)
    args = parser.parse_args()
    result = make_views(args.job_dir)
    print(json.dumps({key: result[key] for key in ("source_count", "feature_row_count", "exact_round_trip_verified")}))
