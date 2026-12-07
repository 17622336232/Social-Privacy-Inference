#!/usr/bin/env python3
"""Losslessly paginate a frozen reader job without selecting or inferring clues.

The original job remains unchanged. Each view uses original IDs, source order,
all original fields and values. Uniform object lists become column/row arrays.
Roundtrip reconstruction is checked before any files are written.
"""
import argparse
import hashlib
import json
from pathlib import Path


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def build_view(job, limit=6500):
    parts = []
    base = {key: value for key, value in job.items() if key not in {"public_material", "interaction_index"}}
    parts.append({"section": "job_metadata", "value": base})
    reconstructed = dict(base)
    reconstructed["public_material"] = []

    def rows(section, values):
        if not values:
            parts.append({"section": section, "offset": 0, "columns": [], "rows": []})
            return []
        columns = list(values[0])
        assert all(set(value) == set(columns) for value in values)
        current, start, recovered = [], 0, []
        for value in values:
            row = [value[key] for key in columns]
            proposed = {"section": section, "offset": start, "columns": columns, "rows": current + [row]}
            if current and len(encode(proposed)) > limit:
                parts.append({"section": section, "offset": start, "columns": columns, "rows": current})
                start += len(current)
                current = []
            current.append(row)
            recovered.append(dict(zip(columns, row)))
        if current:
            parts.append({"section": section, "offset": start, "columns": columns, "rows": current})
        return recovered

    for i, circle in enumerate(job["public_material"]):
        meta = {key: value for key, value in circle.items() if key not in {"actors", "records"}}
        parts.append({"section": f"public_material.{i}.metadata", "value": meta})
        restored = dict(meta)
        restored["actors"] = rows(f"public_material.{i}.actors", circle["actors"])
        restored["records"] = rows(f"public_material.{i}.records", circle["records"])
        reconstructed["public_material"].append(restored)
    if "interaction_index" in job:
        index = job["interaction_index"]
        row_fields = ("commenter_to_host_edges", "reply_edges")
        restored = {key: value for key, value in index.items() if key not in row_fields}
        parts.append({"section": "interaction_index.metadata", "value": dict(restored)})
        for key in row_fields:
            restored[key] = rows("interaction_index." + key, index[key])
        reconstructed["interaction_index"] = restored
    assert reconstructed == job, "View would change the frozen job"
    assert all(len(encode(part)) <= max(limit, len(encode(parts[0]))) for part in parts), "Oversized individual row"
    return parts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--part-character-limit", type=int, default=6500)
    args = parser.parse_args()
    if args.destination.exists() and any(args.destination.iterdir()):
        parser.error("Refusing nonempty destination")
    source = args.job.read_bytes()
    job = json.loads(source)
    parts = build_view(job, args.part_character_limit)
    args.destination.mkdir(parents=True, exist_ok=True)
    manifest = {"job_sha256": hashlib.sha256(source).hexdigest(), "roundtrip_equal": True,
                "representation_only": True, "original_ids_and_order_preserved": True,
                "accounts": sum(len(c["actors"]) for c in job["public_material"]),
                "records": sum(len(c["records"]) for c in job["public_material"]), "parts": []}
    for i, part in enumerate(parts, 1):
        name = f"part_{i:03d}.json"
        data = (encode(part) + "\n").encode("utf-8")
        with (args.destination / name).open("xb") as f:
            f.write(data)
        manifest["parts"].append({"path": name, "section": part["section"],
                                  "rows": len(part.get("rows", [])), "characters": len(data.decode()),
                                  "sha256": hashlib.sha256(data).hexdigest()})
    with (args.destination / "manifest.json").open("x", encoding="utf-8") as f:
        f.write(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"parts": len(parts), "job_sha256": manifest["job_sha256"],
                      "max_characters": max(p["characters"] for p in manifest["parts"]),
                      "roundtrip_equal": True}))


if __name__ == "__main__":
    main()
