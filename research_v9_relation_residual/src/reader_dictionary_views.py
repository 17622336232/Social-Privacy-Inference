"""Lossless, readable dictionary/table views of a frozen public reader input.

This is serialization only. It removes repeated JSON keys, identifiers, exact
quotation text and repeated subobjects, never facts or uncertainty. The complete
decoded input must match the original canonical JSON hash before views are usable.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import re


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def short_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def visit(value):
    yield value
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from visit(item)
    elif isinstance(value, list):
        for item in value:
            yield from visit(item)


class Codec:
    """Typed prefix escapes make arbitrary original arrays/dicts unambiguous."""
    def __init__(self, value):
        self.original = value
        self.sources = {r["id"]: r["text"] for r in value.get("public_world", {}).get("sources", [])}
        self.rules = []
        world = value.get("public_world", {}).get("world_id")
        if isinstance(world, str):
            for code, suffix, width in (("A", "a", 2), ("P", "p", 4), ("C", "c", 4)):
                self.rules.append({"code": code, "prefix": world + "_" + suffix, "width": width})
            self.rules.append({"code": "Q", "prefix": world + "_baseline_", "width": 3})
        self.rules += [{"code": "B", "prefix": "b", "width": 4}, {"code": "T", "prefix": "a", "width": 4}]
        string_counts = Counter(x for x in visit(value) if isinstance(x, str))
        self.strings = []
        self.string_ids = {}
        for string, count in sorted(string_counts.items()):
            if self.id_token(string) is not None:
                continue
            if (len(string) >= 18 and count >= 3) or re.fullmatch(r"(?:candidate|proof|joint)_[0-9a-f]+", string):
                self.string_ids[string] = len(self.strings)
                self.strings.append(string)
        counts, originals = Counter(), {}
        for item in visit(value):
            if isinstance(item, dict) and set(item) != {"record_id", "start", "end", "quote"}:
                key = canonical(item)
                if len(key) >= 25:
                    counts[key] += 1
                    originals[key] = item
        keys = sorted((key for key, count in counts.items() if count >= 3), key=lambda x: (len(x), x))
        self.pool_ids = {key: i for i, key in enumerate(keys)}
        self.pool_originals = [originals[key] for key in keys]
        self.schemas, self.schema_ids = [], {}
        self.spans, self.span_ids = [], {}
        self.tables = []

    def id_token(self, value):
        for rule in self.rules:
            match = re.fullmatch(re.escape(rule["prefix"]) + r"([0-9]{" + str(rule["width"]) + r"})", value)
            if match:
                return "@" + rule["code"] + str(int(match.group(1)))
        return None

    def string(self, value):
        token = self.id_token(value)
        if token is not None:
            return token
        if value in self.string_ids:
            return "@S" + str(self.string_ids[value])
        return "@" + value if value.startswith("@") else value

    def encode(self, value, path=(), *, suppress_pool=False, allow_tables=True):
        if isinstance(value, str):
            return self.string(value)
        if isinstance(value, dict):
            if set(value) == {"record_id", "start", "end", "quote"}:
                key = canonical(value)
                if key not in self.span_ids:
                    rid, start, end, quote = (value[k] for k in ("record_id", "start", "end", "quote"))
                    # A single explicit quotation registry stays readable to a
                    # model without asking it to count code points in raw text.
                    # Even inconsistent original offsets/quotes remain exact.
                    span = [self.string(rid), start, end, self.string(quote)]
                    self.span_ids[key] = len(self.spans)
                    self.spans.append(span)
                return "@E" + str(self.span_ids[key])
            key = canonical(value)
            if not suppress_pool and key in self.pool_ids:
                return "@D" + str(self.pool_ids[key])
            columns = tuple(value)
            if columns not in self.schema_ids:
                self.schema_ids[columns] = len(self.schemas)
                self.schemas.append([self.string(k) for k in columns])
            values = []
            rid = value.get("source_id", value.get("record_id"))
            for field, item in value.items():
                if field == "quote" and isinstance(item, str) and rid in self.sources and item in self.sources[rid]:
                    start = self.sources[rid].index(item)
                    values.append(["@Q", self.string(rid), start, start + len(item)])
                else:
                    values.append(self.encode(item, path + (field,), allow_tables=allow_tables))
            return ["@O", self.schema_ids[columns], *values]
        if isinstance(value, list):
            values = [self.encode(item, path + (str(i),), allow_tables=allow_tables) for i, item in enumerate(value)]
            if allow_tables and (len(value) >= 25 or len(short_json(values)) > 4500):
                table_id = len(self.tables)
                self.tables.append({"id": table_id, "path": "/".join(path), "rows": values})
                return ["@L", table_id]
            return values
        return value

    def bundle(self):
        root = self.encode(self.original)
        pooled = [self.encode(value, ("pooled_objects", str(i)), suppress_pool=True, allow_tables=False)
                  for i, value in enumerate(self.pool_originals)]
        return {"format": "lossless-public-reader-tables-v1", "rules": self.rules,
                "strings": self.strings, "schemas": self.schemas, "spans": self.spans,
                "pooled_objects": pooled, "tables": self.tables, "root": root}


class Decoder:
    def __init__(self, bundle):
        self.bundle = bundle
        self.tables = {t["id"]: t["rows"] for t in bundle["tables"]}
        self.sources = {}
        self.pool_cache = {}

    def value(self, value):
        if isinstance(value, str):
            if value.startswith("@@"):
                return value[1:]
            if value.startswith("@S") and value[2:].isdigit():
                return self.bundle["strings"][int(value[2:])]
            if value.startswith("@D") and value[2:].isdigit():
                index = int(value[2:])
                if index not in self.pool_cache:
                    self.pool_cache[index] = self.value(self.bundle["pooled_objects"][index])
                return copy.deepcopy(self.pool_cache[index])
            if value.startswith("@E") and value[2:].isdigit():
                row = self.bundle["spans"][int(value[2:])]
                rid = self.value(row[0])
                return {"record_id": rid, "start": row[1], "end": row[2],
                        "quote": self.value(row[3]) if len(row) == 4 else self.sources[rid][row[1]:row[2]]}
            for rule in self.bundle["rules"]:
                prefix = "@" + rule["code"]
                if value.startswith(prefix) and value[len(prefix):].isdigit():
                    return rule["prefix"] + value[len(prefix):].zfill(rule["width"])
            return value
        if isinstance(value, list):
            if value and value[0] == "@O":
                columns = [self.value(k) for k in self.bundle["schemas"][value[1]]]
                if len(value) != len(columns) + 2:
                    raise ValueError("Object row width differs from its schema")
                return {k: self.value(v) for k, v in zip(columns, value[2:])}
            if value and value[0] == "@L":
                return [self.value(row) for row in self.tables[value[1]]]
            if value and value[0] == "@Q":
                return self.sources[self.value(value[1])][value[2]:value[3]]
            return [self.value(x) for x in value]
        return value

    def decode(self):
        # Original raw source text is decoded first so every exact quotation can
        # refer to it instead of printing the same wording repeatedly.
        source_tables = [t for t in self.bundle["tables"] if t["path"] == "public_world/sources"]
        if source_tables:
            for row in source_tables[0]["rows"]:
                decoded = self.value(row)
                self.sources[decoded["id"]] = decoded["text"]
        else:
            # Small test/input worlds need not have a table for their sources.
            root = self.bundle["root"]
            keys = [self.value(k) for k in self.bundle["schemas"][root[1]]] if isinstance(root, list) and root[:1] == ["@O"] else []
            if "public_world" in keys:
                public = root[2 + keys.index("public_world")]
                while isinstance(public, str) and public.startswith("@D") and public[2:].isdigit():
                    public = self.bundle["pooled_objects"][int(public[2:])]
                pkeys = [self.value(k) for k in self.bundle["schemas"][public[1]]]
                if "sources" in pkeys:
                    sources = public[2 + pkeys.index("sources")]
                    for row in self.value(sources):
                        self.sources[row["id"]] = row["text"]
        return self.value(self.bundle["root"])


READ_ME = """LOSSLESS PUBLIC READER VIEW — read every listed file in read_order.
This is the complete original input, with repeated syntax factored out. It contains
no new semantic judgment, no filtering, no rounded scores and no shortened text.

IDENTIFIERS: rules.json gives exact prefix/decimal-width rules. For example @A25
is w04_a25, @P8 is w04_p0008, @C38 is w04_c0038, @B1 is b0001,
@T1 is a0001, and @Q1 is w04_baseline_001 in this world. Preserve the
original identifiers when writing the required output schema, not the shorthand.
@S<n> refers to the exact string in strings tables; @D<n> to a pooled object.
@@ at the start of a string escapes an original literal @; remove one @ only.

OBJECTS: [\"@O\", schema_number, value1, value2, ...] uses that schema's
ordered field names. Arrays without a reserved marker are original JSON arrays.
[\"@L\", table_number] means the complete list in that table, in original order.
Every table shard carries its original row offset. All shards must be read.

EVIDENCE: @E<n> is the span [record_id,start,end,quote] from spans tables. Its exact
original quote is printed once in the registry (or the string dictionary). Start
and end are Python Unicode code-point indices with exclusive end. The original
quote is retained even if it did not match the source. [\"@Q\",record_id,start,end]
is an exact quote string in a larger object. Raw source text is printed fully once.
Use source-table lookup or the supplied decoder to expand any referenced passage;
offset references do not change or strengthen what the actual reader asserted.

Read rules, strings and schemas, then raw source and identity/account tables, then
span and pooled-object dictionaries, core metadata and all remaining tables.
Metadata, all features, exact inherited claims, all atoms/bindings and all supplied
compiler proofs are retained. Annotations and proof candidates are fallible model
outputs, not gold. The original frozen input/prompt/output schema remain authoritative.
"""


def _write_shards(directory, stem, rows, header, max_chars):
    result, batch, start = [], [], 0
    def save(chunk, offset):
        name = f"{stem}_{len(result) + 1:04d}.json"
        value = {**header, "start_index": offset, "rows": chunk}
        text = short_json(value) + "\n"
        if len(text) > max_chars:
            raise ValueError(f"A lossless {stem} row cannot fit the declared display bound")
        (directory / name).write_text(text)
        result.append({"path": name, "rows": len(chunk), "characters": len(text),
                       "bytes": len(text.encode()), "sha256": hashlib.sha256(text.encode()).hexdigest()})
    for row in rows:
        trial = {**header, "start_index": start, "rows": batch + [row]}
        if batch and len(short_json(trial)) + 1 > max_chars:
            save(batch, start); start += len(batch); batch = []
        batch.append(row)
    if batch or not rows:
        save(batch, start)
    return result


def build(job_dir, *, max_chars=12000):
    job_dir = Path(job_dir)
    input_path = job_dir / "input.json"
    raw = input_path.read_bytes()
    value = json.loads(raw, parse_constant=lambda x: (_ for _ in ()).throw(ValueError("Nonfinite JSON: " + x)))
    bundle = Codec(value).bundle()
    decoded = Decoder(bundle).decode()
    if canonical(decoded) != canonical(value):
        raise AssertionError("Dictionary codec did not preserve the full canonical input")
    out = job_dir / "dictionary_views"
    out.mkdir(exist_ok=False)
    (out / "READ_ME.txt").write_text(READ_ME)
    rules_text = short_json({"identifier_rules": bundle["rules"], "indexing": "dictionary indices start at0; numeric identifier suffixes preserve their original numeric value"}) + "\n"
    (out / "rules.json").write_text(rules_text)
    manifest = {"format": bundle["format"], "input_raw_sha256": hashlib.sha256(raw).hexdigest(),
                "input_canonical_sha256": digest(value), "decoded_canonical_sha256": digest(decoded),
                "exact_roundtrip_verified": True, "original_input_bytes": len(raw),
                "original_canonical_bytes": len(canonical(value).encode()),
                "max_view_characters": max_chars, "dictionary_files": {}, "tables": [],
                "read_order": ["READ_ME.txt", "rules.json"]}
    for key in ("schemas", "strings", "spans", "pooled_objects"):
        files = _write_shards(out, key, bundle[key], {"dictionary": key}, max_chars)
        manifest["dictionary_files"][key] = files
    for table in bundle["tables"]:
        files = _write_shards(out, f"table_{table['id']:03d}", table["rows"],
                              {"table_id": table["id"], "original_input_path": table["path"]}, max_chars)
        manifest["tables"].append({"table_id": table["id"], "original_input_path": table["path"],
                                   "total_rows": len(table["rows"]), "files": files})
    root_text = short_json({"root": bundle["root"]}) + "\n"
    if len(root_text) > max_chars:
        raise ValueError("Root metadata exceeds bounded display; no output is ready")
    (out / "core.json").write_text(root_text)
    for key in ("strings", "schemas"):
        manifest["read_order"] += [f["path"] for f in manifest["dictionary_files"][key]]
    source_paths = {"public_world/actors", "public_world/acquired_accounts", "public_world/sources"}
    for table in manifest["tables"]:
        if table["original_input_path"] in source_paths:
            manifest["read_order"] += [f["path"] for f in table["files"]]
    for key in ("spans", "pooled_objects"):
        manifest["read_order"] += [f["path"] for f in manifest["dictionary_files"][key]]
    manifest["read_order"].append("core.json")
    for table in manifest["tables"]:
        if table["original_input_path"] not in source_paths:
            manifest["read_order"] += [f["path"] for f in table["files"]]
    index = ["COMPLETE LOSSLESS READER INPUT", "Read the files below in the numbered order.",
             "Do not print the full original input again; it is exactly reconstructed by these views.",
             "Input raw SHA256: " + manifest["input_raw_sha256"],
             "Input canonical SHA256: " + manifest["input_canonical_sha256"], ""]
    index += [f"{i:02d}. {name}" for i, name in enumerate(manifest["read_order"], 1)]
    index += ["", "TABLE LEGEND: table number -> complete original input path and row count"]
    index += [f"{t['table_id']:03d}: {t['original_input_path']} ({t['total_rows']} rows)" for t in manifest["tables"]]
    index_text = "\n".join(index) + "\n"
    if len(index_text) > max_chars:
        raise ValueError("Read index exceeds display bound")
    (out / "INDEX.txt").write_text(index_text)
    manifest["read_order"].insert(0, "INDEX.txt")
    hashes = {name: hashlib.sha256((out / name).read_bytes()).hexdigest()
              for name in manifest["read_order"]}
    hashes_text = short_json(hashes) + "\n"
    if len(hashes_text) > max_chars:
        raise ValueError("Hash index exceeds display bound")
    (out / "hashes.json").write_text(hashes_text)
    manifest["view_file_hashes_path"] = "hashes.json"
    manifest["view_file_hashes_sha256"] = hashlib.sha256(hashes_text.encode()).hexdigest()
    total_bytes = sum((out / name).stat().st_size for name in manifest["read_order"])
    previous = sum(p.stat().st_size for folder in (job_dir / "compact_views", job_dir / "structured_views")
                   for p in folder.glob("*.json"))
    manifest["sizes"] = {"reader_view_bytes_excluding_manifest": total_bytes,
                         "prior_lossless_view_bytes": previous,
                         "reduction_vs_pretty_input": 1 - total_bytes / len(raw),
                         "reduction_vs_canonical_input": 1 - total_bytes / len(canonical(value).encode()),
                         "reduction_vs_prior_views": 1 - total_bytes / previous if previous else None,
                         "tokens": "not measured; byte reduction does not guarantee a context fit"}
    manifest["counts"] = {"sources": len(value.get("public_world", {}).get("sources", [])),
                          "features": len(value.get("public_relationship_features", {}).get("rows", [])),
                          "baseline_claims": len(value.get("baseline", {}).get("claims", [])),
                          "atoms": len(value.get("public_evidence_atoms", {}).get("atoms", [])),
                          "bindings": len(value.get("public_evidence_atoms", {}).get("bindings", [])),
                          "candidates": len(value.get("compiled_candidate_routes", {}).get("candidates", [])),
                          "unique_exact_evidence_spans": len(bundle["spans"])}
    manifest_text = short_json(manifest) + "\n"
    if len(manifest_text) > max_chars:
        raise ValueError("Manifest exceeds display bound")
    (out / "manifest.json").write_text(manifest_text)
    # Reconstruct from the actual written shards, not merely the in-memory codec.
    rebuilt = load_views(out)
    if canonical(rebuilt) != canonical(value):
        raise AssertionError("Written views failed full input reconstruction")
    return {"path": str(out), "view_files": len(manifest["read_order"]), "counts": manifest["counts"],
            "sizes": manifest["sizes"], "input_raw_sha256": manifest["input_raw_sha256"],
            "roundtrip_verified": True, "manifest_sha256": hashlib.sha256((out / "manifest.json").read_bytes()).hexdigest()}


def load_views(directory):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text())
    hashes_raw = (directory / manifest["view_file_hashes_path"]).read_bytes()
    if hashlib.sha256(hashes_raw).hexdigest() != manifest["view_file_hashes_sha256"]:
        raise ValueError("The dictionary view hash index changed")
    for name, expected in json.loads(hashes_raw).items():
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != expected:
            raise ValueError("A dictionary view changed: " + name)
    bundle = {"rules": json.loads((directory / "rules.json").read_text())["identifier_rules"],
              "root": json.loads((directory / "core.json").read_text())["root"], "tables": []}
    for key, files in manifest["dictionary_files"].items():
        bundle[key] = []
        for spec in files:
            shard = json.loads((directory / spec["path"]).read_text())
            if shard["start_index"] != len(bundle[key]):
                raise ValueError("Dictionary shard gap/duplicate")
            bundle[key].extend(shard["rows"])
    for table in manifest["tables"]:
        rows = []
        for spec in table["files"]:
            shard = json.loads((directory / spec["path"]).read_text())
            if shard["start_index"] != len(rows):
                raise ValueError("Table shard gap/duplicate")
            rows.extend(shard["rows"])
        if len(rows) != table["total_rows"]:
            raise ValueError("Table row omission")
        bundle["tables"].append({"id": table["table_id"], "path": table["original_input_path"], "rows": rows})
    decoded = Decoder(bundle).decode()
    if digest(decoded) != manifest["input_canonical_sha256"]:
        raise ValueError("Decoded canonical input hash differs")
    return decoded


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--job-dir", type=Path, required=True)
    p.add_argument("--max-chars", type=int, default=12000)
    p.add_argument("--verify-only", action="store_true")
    a = p.parse_args()
    if a.verify_only:
        x = load_views(a.job_dir / "dictionary_views")
        print(json.dumps({"verified": True, "canonical_sha256": digest(x)}))
    else:
        print(json.dumps(build(a.job_dir, max_chars=a.max_chars), ensure_ascii=False, indent=2))
