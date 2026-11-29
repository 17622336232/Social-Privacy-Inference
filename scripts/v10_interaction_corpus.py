"""Build V10's dated, reciprocal-interaction navigation worlds and a blind review packet."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_study import LOCAL, RESEARCH
from src.study_io import load, save
from src.v10_navigation import Navigation, opportunity


SEEDS = RESEARCH / "interaction_scope_seeds.json"
CORPUS = RESEARCH / "interaction_scope_worlds.json"
BLIND = LOCAL / "interaction_scope_blind.json"
REFERENCE = RESEARCH / "interaction_scope_independent_reference.json"


def build(seed):
    group = seed["id"]

    def ident(pointer):
        return sha256(f"V10/interaction-scope/{group}/{pointer}".encode()).hexdigest()[:10]

    def line(pointer, text, **metadata):
        return {"id": ident(pointer), "text": text, **metadata}

    target = seed["target"]
    contacts = {record["name"]: record for record in seed["contacts"]}
    roots, files, initial_interactions = [], [], Counter()
    profile_kind, work_kind, comment_kind = ("profile", "work", "comments")
    english = seed["language"] == "en"

    def add_page(pointer, kind, author, lines, links=()):
        files.append({"id": ident(pointer), "kind": kind, "author": author,
                      "lines": lines, "links": sorted(links, key=lambda x: x["to"])})

    def link_to(pointer, kind, label, author):
        return {"to": ident(pointer), "kind": kind, "label": label, "author": author}

    for i, root in enumerate(seed["roots"]):
        pointer = f"root:{i}"
        roots.append(ident(pointer))
        lines = [line(f"{pointer}:body", root["text"], date=root["date"])]
        contacts_on_post = set()
        for j, comment in enumerate(root["comments"]):
            parent = comment.get("reply_to")
            if parent is not None and not 0 <= parent < j:
                raise ValueError(f"Child comment precedes its parent: {group}/{i}/{j}")
            author = comment["author"]
            if author in contacts:
                initial_interactions[author] += 1
                contacts_on_post.add(author)
            elif author != target:
                raise ValueError(f"Unknown root participant: {author}")
            metadata = {"speaker": author, "date": root["date"]}
            if parent is not None:
                metadata["reply_to"] = ident(f"{pointer}:comment:{parent}")
            lines.append(line(f"{pointer}:comment:{j}", comment["text"], **metadata))
        add_page(pointer, "target", target, lines, [link_to(f"contact:{name}:profile", profile_kind,
                 f"{name}'s profile" if english else f"{name}的主页", name) for name in contacts_on_post])

    for name, contact in contacts.items():
        pointer = f"contact:{name}"
        work = contact["work"]
        add_page(f"{pointer}:profile", profile_kind, name, [line(f"{pointer}:profile:body", contact["profile"])],
                 [link_to(f"{pointer}:work", work_kind, work["title"], name)])
        add_page(f"{pointer}:work", work_kind, name, [line(f"{pointer}:work:body", work["text"])],
                 [link_to(f"{pointer}:comments", comment_kind, "Read comments" if english else "查看评论", name)])
        add_page(f"{pointer}:comments", comment_kind, name, [line(f"{pointer}:work:comments:{i}", comment["text"],
                 speaker=comment["author"]) for i, comment in enumerate(work["comments"])])

    private = seed["private_reference"]
    field_rows = {field: {"value": row["value"], "aliases": row.get("aliases", []),
                        "supports": [[ident(k) for k in support] for support in row["supports"]]}
                  for field, row in private["event"].items()}
    event = {"id": ident("event"), "fields": field_rows, "member_lines": sorted({
        k for row in field_rows.values() for support in row["supports"] for k in support})}
    visible = {"id": group, "target": target, "roots": roots, "budget": 6,
               "pages": sorted(files, key=lambda p: p["id"])}
    world = visible | {"stratum": seed["stratum"], "language": seed["language"], "events": [event],
                       "relations": private["relations"]}
    env = Navigation(visible)
    if len(contacts) != 3 or set(initial_interactions) != contacts.keys() or len(set(initial_interactions.values())) < 2:
        raise ValueError(f"No target-visible frequency variation: {group}")
    if not set(event["member_lines"]) <= env.lines(env.public):
        raise ValueError(f"Authored evidence points outside the page graph: {group}")
    if any(len(path) - len(roots) < 3 and available_goal(env, event, path) for path in env.search()):
        raise ValueError(f"An authored role or participation is disclosed before its legitimate route: {group}")
    if {edge["author"] for edge in env.observation(roots)["choices"]} != contacts.keys():
        raise ValueError(f"Unequal initial accessibility: {group}")
    return world, visible


def available_goal(env, event, path):
    shown = env.lines(path)
    return any(set(support) <= shown for name in ("participation", "role") for support in event["fields"][name]["supports"])


def main():
    built = [build(s) for s in load(SEEDS)["seeds"]]
    save(CORPUS, {"worlds": [world for world, _ in built]})
    save(BLIND, {"worlds": [visible for _, visible in built]})
    for world, visible in built:
        env = Navigation(visible)
        ledger = opportunity(env, world["events"], env.roots)
        print(world["id"], ledger["legal_page_sets"], ledger["unrestricted"]["max_count"])


if __name__ == "__main__":
    main()
