"""Audit format and relationship cues against independent fictional references."""

from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_data_audit import auc, same_kind_auc
from scripts.v10_interaction_channels import cases_and_refs
from scripts.v10_reading_length import target_fields
from scripts.v10_study import RESULTS
from src.study_io import save
from src.v10_navigation import Navigation, available_facts


def main():
    cases, refs = cases_and_refs()
    by_page, by_page_kind = {}, defaultdict(list)
    group_rows, relationship_labels = {}, defaultdict(Counter)
    for key, case in cases.items():
        env = Navigation(case["world"])
        reference = refs[key]
        targets = target_fields(reference["events"])
        witnesses = {line for event in targets for field in event["fields"].values()
                     for group in field["supports"] for line in group}
        initial = available_facts(targets, env.lines(env.roots))
        for page, entry in env.public.items():
            if page in env.roots:
                continue
            lengths = [(len(line["text"]), line["id"] in witnesses) for line in entry["lines"]]
            by_page[key, page] = lengths
            by_page_kind[key, entry["kind"]].extend(lengths)
        author_values = {}
        for row in reference["relations"]:
            author = row["name"]
            new = max(len(available_facts(targets, env.lines(path)) - initial) for path in env.search({author}))
            author_values[author] = {"relationship": row["strength"], "max_new_target_facts_alone": new}
            relationship_labels[row["strength"]].update({"count": 1, "any_new_target_fact_alone": int(new > 0)})
        group_rows[key] = {"pages": len(env.public), "roles_and_participation_already_supported": len(initial),
                           "blind_annotated_events": len(reference["events"]), "author_values": author_values}
    report = {
        "worlds": group_rows,
        "pooled_visited_line_length_auc": auc([row for rows in by_page.values() for row in rows]),
        "same_world_and_page_kind": same_kind_auc(by_page_kind),
        "same_page": same_kind_auc(by_page),
        "relationship_sufficiency": relationship_labels,
        "scope": "Private fictional development audit. Length uses already opened text. Relationship labels use roots; later evidence is evaluated separately.",
        "formal_unlocked": False,
        "new_reader_calls": 0,
    }
    save(RESULTS / "core_transfer_quality.json", report)
    print(f"Audited {len(group_rows)} worlds with independent references.")


if __name__ == "__main__":
    main()
