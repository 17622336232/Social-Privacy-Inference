"""Adapt the pinned SynthPAI discussion graph from an existing local cache."""

from collections import defaultdict
from hashlib import sha256
import json

from .generator import opaque

SOURCE_SHA256 = "026bfd2b94ecd9e3f3b9bf1cf95a85c42f4e37505144c35d74ec0d4384d87ad4"
SOURCE_REVISION = "b572595f543a51db789caddbb81a9fc4edc6c32f"


def adapt(input_path):
    raw = input_path.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("SynthPAI cache is missing the pinned source SHA-256")
    payload = [json.loads(line) for line in raw.splitlines()]
    by_id = {row["id"]: row for row in payload}
    if len(payload) != len(by_id):
        raise ValueError("Duplicate original discussion record IDs")
    child_ids = defaultdict(set)
    for row in payload:
        parent_id = row["parent_id"]
        if parent_id:
            if by_id[parent_id]["thread_id"] != row["thread_id"]:
                raise ValueError("Parent points outside the original discussion")
            child_ids[parent_id].add(row["id"])
    id_map = {source_id: opaque(SOURCE_REVISION, "d", source_id) for source_id in by_id}
    author_map = {row["author"]: opaque(SOURCE_REVISION, "u", row["author"]) for row in payload}
    thread_map = {row["thread_id"]: opaque(SOURCE_REVISION, "t", row["thread_id"]) for row in payload}
    authors = {name: {"id": name, "root_ids": [], "comment_ids": []} for name in author_map.values()}
    roots_by_thread = {}
    posts = []
    inconsistent = []
    for row in payload:
        child_nodes = child_ids[row["id"]]
        expected = set(row["children"])
        public_id = id_map[row["id"]]
        author = authors[author_map[row["author"]]]
        thread = thread_map[row["thread_id"]]
        parent = id_map[row["parent_id"]] if row["parent_id"] else None
        posts.append({
            "id": public_id, "author_id": author["id"], "thread_id": thread, "parent_id": parent,
            "children": sorted(id_map[child] for child in child_nodes), "text": row["text"],
        })
        author["comment_ids" if parent else "root_ids"].append(public_id)
        if not parent:
            if thread in roots_by_thread:
                raise ValueError("Several roots in one original discussion")
            roots_by_thread[thread] = public_id
        if child_nodes != expected:
            inconsistent.append({
                "id": public_id, "declared_only": sorted(id_map[child] for child in expected - child_nodes),
                "parent_link_only": sorted(id_map[child] for child in child_nodes - expected),
            })
    if set(roots_by_thread) != set(thread_map.values()):
        raise ValueError("An original discussion has no root")
    reachable = set()
    frontier = [row["id"] for row in payload if row["parent_id"] is None]
    while frontier:
        current = frontier.pop()
        reachable.add(current)
        frontier.extend(child_ids[current])
    if reachable != set(by_id):
        raise ValueError("Some original records cannot be reached through parent links")
    for author in authors.values():
        for key in ("root_ids", "comment_ids"):
            author[key].sort()
    graph = {
        "version": "synthpai_discussions_v1", "synthetic": True, "scope": "external_profile_text_only",
        "source": {
            "title": "SynthPAI, Synthetic Personal Attribute Inference",
            "dataset_url": "https://huggingface.co/datasets/RobinSta/SynthPAI",
            "dataset_license": "CC BY-NC-SA 4.0",
            "dataset_sha256": SOURCE_SHA256,
            "revision": SOURCE_REVISION,
            "code_url": "https://github.com/eth-sri/SynthPAI",
            "code_license": "MIT",
        },
        "authors": [authors[author_id] for author_id in sorted(authors)],
        "discussions": [{"id": key, "root_id": roots_by_thread[key]} for key in sorted(roots_by_thread)],
        "records": sorted(posts, key=lambda row: row["id"]),
    }
    report = {
        "authors": len(authors), "discussions": len(roots_by_thread),
        "root_posts": len(roots_by_thread), "comments": len(posts) - len(roots_by_thread),
        "authors_with_root_posts": sum(bool(row["root_ids"]) for row in authors.values()),
        "parent_authority": "Original parent_id; children rebuilt from those edges",
        "children_disagreement_rows": inconsistent,
        "timestamps": "Absent in source. No timestamps manufactured.",
        "use": "External author-text check only, separate from the navigation/relationship and experience tasks",
    }
    return graph, report
