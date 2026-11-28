"""Small, deterministic I/O primitives for the synthetic study."""
import hashlib
import json
import os
import tempfile
from pathlib import Path


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def opaque(seed, *parts):
    return digest([seed, *parts])[:20]


def put(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf8", dir=path.parent, delete=False) as f:
        f.write(content)
        tmp = f.name
    os.replace(tmp, path)


def save(path, value):
    put(path, json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def lines(path, values):
    put(path, "".join(canonical(row) + "\n" for row in values))


def load(path):
    return json.loads(Path(path).read_text())


def rows(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line]
