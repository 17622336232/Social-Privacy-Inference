"""Build separate visible and author truth from ordinary fictional navigation drafts."""

from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_study import LOCAL, RESEARCH
from src.study_io import load, save
from src.v10_episodes import reference_for_pages, visible_ids
from src.v10_navigation import Navigation


CORPUS = RESEARCH / "prefix_transfer_worlds.json"
REFERENCE = RESEARCH / "prefix_transfer_independent_reference.json"
SOURCES = [RESEARCH / f"prefix_transfer_seeds_{language}.json" for language in ("zh", "en")]
BLIND = LOCAL / "prefix_transfer_reference_blind.json"


def build(seed):
    def ident(key):
        return sha256(f"V10/prefix-transfer/{seed['id']}/{key}".encode()).hexdigest()[:10]

    originals = {page["id"]: page for page in seed["pages"]}
    visible = {k: seed[k] for k in ("target", "budget")}
    pages = []
    for key, page in originals.items():
        rows = []
        for line in page["lines"]:
            row = {k: v for k, v in line.items() if k in {"speaker", "date", "text"}}
            if "reply_to" in line and line["reply_to"] is not None:
                row["reply_to"] = ident(line["reply_to"])
            rows.append(row | {"id": ident(line["id"])})
        links = [{"label": link["label"], "to": ident(link["to"]), "kind": originals[link["to"]]["kind"],
                  "author": originals[link["to"]]["author"]} for link in page["links"]]
        pages.append({"id": ident(key), "kind": page["kind"], "author": page["author"], "lines": rows, "links": links})
    visible |= {"id": ident("world"), "roots": [ident(root) for root in seed["roots"]], "pages": pages}
    private = []
    for event in seed["events"]:
        fields = {name: {"value": row["value"], "aliases": row.get("aliases", []),
                         "supports": [[ident(line) for line in group] for group in row["supports"]]}
                  for name, row in event["fields"].items()}
        private.append({"id": ident(f"event/{event['id']}"), "member_lines": [ident(line) for line in event["member_lines"]],
                        "fields": fields})
    available = visible_ids(pages)
    if len(private) != len(reference_for_pages(private, available)) or any(
        not (set(event["member_lines"]) | {x for field in event["fields"].values()
                                          for evidence in field["supports"] for x in evidence}) <= available
        for event in private
    ):
        raise ValueError(f"An authored event points outside the visible fictional graph: {seed['id']}")
    env = Navigation(visible)
    initial = env.observation(env.roots)
    spoke = {row.get("speaker") for page in initial["pages"] for row in page["lines"]}
    authors = {choice["author"] for choice in initial["choices"]}
    if len(initial["pages"]) != 3 or env.budget != 6 or not 3 <= len(authors) <= 4 or not authors <= spoke:
        raise ValueError(f"Invalid normal opening or budget for {seed['id']}")
    relations = [row | {"root_cites": [ident(line) for line in row["root_cites"]]} for row in seed["relations"]]
    if {row["name"] for row in relations} != authors or any(
        not set(row["root_cites"]) <= env.lines(env.roots) for row in relations
    ):
        raise ValueError(f"Invalid independent relationship baseline layout in {seed['id']}")
    return visible | {"language": seed["language"], "stratum": seed["stratum"], "events": private, "relations": relations}, visible


def main():
    worlds = [build(seed) for path in SOURCES for seed in load(path)["worlds"]]
    if len(worlds) != 4 or len({visible["id"] for _, visible in worlds}) != len(worlds):
        raise ValueError("Expected four independent and uniquely identified pilot worlds")
    save(CORPUS, {"worlds": [world for world, _ in worlds]})
    save(BLIND, {"worlds": [visible for _, visible in worlds]})
    print([w["id"] for _, w in worlds])


if __name__ == "__main__":
    main()
