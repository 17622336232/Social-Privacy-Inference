"""Apply a reference-free check to unsupported erasures during episode review."""

from collections import defaultdict
from copy import deepcopy

from src.v10_episodes import ENUMS, field_value, visible_ids


WITHDRAWAL_KINDS = ("insufficient", "scope", "contradiction")
NOTE_FIELDS = {"draft_index", "revision_index", "field", "kind", "reason", "evidence"}


def _members(answer, visible):
    rows = answer.get("events") if isinstance(answer, dict) else None
    if not isinstance(rows, list):
        return [], []
    members = []
    for row in rows:
        lines = row.get("member_lines") if isinstance(row, dict) else None
        if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
            members.append(set())
            continue
        members.append(set(lines) if set(lines) <= visible else set())
    return rows, members


def _cited_assertion(field, value, visible):
    if not isinstance(value, dict) or set(value) != {"value", "citations"}:
        return False
    text, citations = value["value"], value["citations"]
    if not isinstance(text, str) or not field_value(field, text):
        return False
    if field in ENUMS and field_value(field, text) not in ENUMS[field]:
        return False
    return (isinstance(citations, list) and bool(citations)
            and all(isinstance(cite, str) and cite in visible for cite in citations))


def protect_unexplained_erasures(draft, revision, pages):
    """Keep cited draft fields when a uniquely matched review erases them without a reason."""
    visible = visible_ids(pages)
    before, old_members = _members(draft, visible)
    after, new_members = _members(revision, visible)
    old_to_new = [[j for j, lines in enumerate(new_members) if original & lines] for original in old_members]
    result = deepcopy(revision)
    preserved = []
    for i, possible in enumerate(old_to_new):
        if len(possible) != 1:
            continue
        j, = possible
        if sum(j in matches for matches in old_to_new) != 1:
            continue
        old_fields, new_fields = before[i].get("fields"), after[j].get("fields")
        if not isinstance(old_fields, dict) or not isinstance(new_fields, dict):
            continue
        for name in ("participation", "role"):
            prior = old_fields.get(name)
            if new_fields.get(name) == {"value": None, "citations": []} and _cited_assertion(name, prior, visible):
                result["events"][j]["fields"][name] = deepcopy(prior)
                preserved.append({"draft_index": i, "revision_index": j, "field": name})
    return result, preserved


def _valid_note(note, prior, text_by_id):
    if set(note) != NOTE_FIELDS or note["kind"] not in WITHDRAWAL_KINDS:
        return False
    reason, evidence = note["reason"], note["evidence"]
    if not isinstance(reason, str) or not reason.strip() or not isinstance(evidence, list) or not evidence:
        return False
    cited = set()
    for item in evidence:
        if not isinstance(item, dict) or set(item) != {"line", "quote"}:
            return False
        line_id, quote = item["line"], item["quote"]
        if (not isinstance(line_id, str) or line_id not in text_by_id or line_id in cited
                or not isinstance(quote, str) or not quote.strip() or quote.strip() not in text_by_id[line_id]):
            return False
        cited.add(line_id)
    return note["kind"] != "insufficient" or bool(cited.intersection(prior["citations"]))


def review_with_withdrawals(draft, answer, pages):
    """Return the proposal, the checked report, and diagnostics for each eligible erasure."""
    if not isinstance(answer, dict) or "events" not in answer:
        return answer, answer, {"usable_envelope": False, "unmatched_notes": 0, "erasures": []}
    proposal = {"events": answer["events"]}
    final, erasures = protect_unexplained_erasures(draft, proposal, pages)
    has_notes = set(answer) == {"events", "withdrawals"} and isinstance(answer["withdrawals"], list)
    usable = has_notes and isinstance(answer["events"], list)
    notes = defaultdict(list)
    evidence = answer["withdrawals"] if has_notes else []
    for note in evidence:
        if (isinstance(note, dict) and type(note.get("draft_index")) is int
                and type(note.get("revision_index")) is int and isinstance(note.get("field"), str)):
            notes[note["draft_index"], note["revision_index"], note["field"]].append(note)
    text_by_id = {line["id"]: line["text"] for page in pages for line in page["lines"]}
    linked = 0
    for row in erasures:
        i, j, field = row["draft_index"], row["revision_index"], row["field"]
        found = notes.get((i, j, field), [])
        linked += len(found)
        prior = draft["events"][i]["fields"][field]
        accepted = len(found) == 1 and _valid_note(found[0], prior, text_by_id)
        row["applied_withdrawal"] = accepted
        row["reason_status"] = "verified_excerpt" if accepted else "missing_note" if not found else "invalid_note"
        if accepted:
            final["events"][j]["fields"][field] = deepcopy(proposal["events"][j]["fields"][field])
    return proposal, final, {"usable_envelope": usable, "unmatched_notes": len(evidence) - linked,
                             "erasures": erasures}
