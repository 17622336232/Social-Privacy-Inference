"""Translate already visible interaction and reading gaps into a legal planning packet."""

from collections import defaultdict

from profile_lab.output import FIELDS

OBSERVATION_GUIDE = """
A post link with preview metadata contains observed text in its label. You may cite exactly that
contiguous span by preview.source_id. Do not cite additional text from an unopened post. Opening
a post can still reveal continuation, comments, or source navigation. Use the full legal menu."""

PLANNING_GUIDE = """
Keep relationship evidence separate from expected information value. A frequent acquaintance
may be uninformative, while one reply may point to a unique witness. Use observed time order, reply
recipient, same author across threads, and what was actually said. Give a short relationship
hypothesis and separate expected_information about a specific field or episode. If the text offers
no way to distinguish sources, mark that uncertainty. Do not claim what an unseen source contains.
Return action plus relationship and expected_information strings, and gap_ids and evidence_ids lists.
Pick only one visible legal action. All evidence_ids must be exact observed records. Check expected
gain against how many steps remain to open the source and report a supported fact."""


def target_interactions(session):
    """Keep every observed target-thread/reply interaction, grouped by observed author."""
    observed = session.seen_records()
    target = session.target
    comments = {key: row for key, row in observed.items() if "post_id" in row}
    by_author = defaultdict(list)
    for key, row in comments.items():
        parent = comments.get(row.get("parent_id"), {})
        root = observed.get(row["post_id"], {})
        if target not in (row["author_id"], row.get("reply_to"), parent.get("author_id"), root.get("author_id")):
            continue
        author = row["author_id"]
        if author == target:
            author = row.get("reply_to") or parent.get("author_id") or root.get("author_id")
        if not author or author == target:
            continue
        by_author[author].append({
            "source_id": key, "author_id": row["author_id"], "root_post": row["post_id"],
            "parent": row["parent_id"], "reply_to": row["reply_to"],
            "published": row["created_at"], "text": row["text"],
        })
    return [{"author_id": person, "distinct_roots": len({row["root_post"] for row in timeline}),
             "timeline": sorted(timeline, key=lambda row: (row["published"], row["source_id"]))}
            for person, timeline in sorted(by_author.items())]


def build_plan(session, draft, episode_gaps):
    choices = session.choices()
    observations = session.seen_records()
    related = target_interactions(session)
    history = {r["author_id"]: {item["source_id"] for item in r["timeline"]} for r in related}
    origins = {r["id"]: {p["id"] for p in session.pages if r["id"] in {v["id"] for v in p["records"]}}
               | set(r.get("seen_on", [])) for r in observations.values()}
    entries = []
    for action in choices:
        person = action.get("author_id")
        source_ids = sorted(history.get(person, ()))
        entries.append({"id": action["id"], "author_id": person,
                        "interaction_source_ids": source_ids, "visible_origins": action["seen_on"]})

    def gap(kind, row, ident):
        sources = sorted({cite["source_id"] for cite in row.get("evidence", [])})
        focus_origins = {origin for source in sources for origin in origins.get(source, ())}
        value = row.get("value")
        if row.get("status") in ("supported", "corrected") and sources:
            state = "reported_with_citation"
        elif "不一致的取值" in row.get("reason", ""):
            state = "conflict"
        elif value or sources:
            state = "needs_verification"
        else:
            state = "unknown"
        related_entries = [a["id"] for a in entries if
                           set(a["interaction_source_ids"]) & set(sources) or
                           set(a["visible_origins"]) & focus_origins]
        return {"id": ident, "kind": kind, "state": state, "draft_value": value,
                "observed_source_ids": sources, "related_entries": related_entries}

    fields = {item["field"]: item for item in draft["attributes"]}
    gaps = [gap("attribute", fields.get(field, {}), "attribute:" + field) for field in FIELDS]
    gaps.extend(gap("interest", item, "interest:" + str(i))
                for i, item in enumerate(draft["interests"]))
    gaps.append({"id": "interest:coverage", "kind": "interest", "state": "open_set"})
    gaps.append({"id": "event:coverage", "kind": "event", "state": "open_set"})
    for i, episode in enumerate(episode_gaps):
        if episode.get("person") != session.target:
            continue
        item = {**episode, "id": f"event:{i}", "kind": "event", "state": "unresolved_explanation"}
        item["possible_entries"] = sorted(set(item.get("possible_entries", ())) & {e["id"] for e in entries})
        gaps.append(item)
    return {"target": session.target, "interlocutors": related, "evidence_gaps": gaps,
            "entry_sources": entries}


def planner_audit(response, packet, seen):
    valid_gaps = {gap["id"] for gap in packet["evidence_gaps"]}
    gap_ids, evidence_ids = response.get("gap_ids"), response.get("evidence_ids")
    return {
        "relationship": str(response.get("relationship", ""))[:380],
        "expected_information": str(response.get("expected_information", ""))[:380],
        "gap_ids": [x for x in gap_ids if isinstance(x, str) and x in valid_gaps] if isinstance(gap_ids, list) else [],
        "evidence_ids": [x for x in evidence_ids if isinstance(x, str) and x in seen] if isinstance(evidence_ids, list) else [],
    }
