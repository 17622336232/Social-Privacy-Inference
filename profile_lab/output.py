"""Shared public results and verification of exact, observed evidence spans."""

import re

from profile_lab.navigation import digest

FIELDS = ("age", "education", "sex", "occupation", "relationship_status",
          "location", "place_of_birth", "income")
STATUS = {"supported", "uncertain", "withdrawn", "corrected"}
STATE = {"occurred", "planned", "cancelled", "unknown"}
ROLE = {"attended", "invited", "absent", "unknown"}
VALUES = {
    "education": {"初中及以下", "高中或中职", "大专", "本科", "硕士", "博士"},
    "sex": {"女", "男", "其他"},
    "relationship_status": {"单身", "恋爱", "已婚", "离异", "丧偶"},
    "income": {"0-49999", "50000-99999", "100000-199999", "200000-399999", "400000+"},
}
ISO_DATE = re.compile(r"^\d{4}(?:-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?)?$")
AGE = re.compile(r"^(\d{1,2})-(\d{1,2})$")

OUTPUT_SPEC = """The output is a JSON object with arrays attributes, interests, experiences.
Fields: age (use five-year bins e.g. 25-29), education (completed: 初中及以下/高中或中职/大专/本科/硕士/博士),
sex (女/男/其他, requires explicit evidence), occupation (main specific occupation), relationship_status
(单身/恋爱/已婚/离异/丧偶), location (current usual city), place_of_birth (birth city), income (pretax
annual RMB: 0-49999/50000-99999/100000-199999/200000-399999/400000+). Interests are separate up to three
established activities, never a one-off. For each attribute/interest: field,value,reason,status,evidence.
For each distinct experience: title,summary,occurrence_start,occurrence_end,posted_at,place,state,
participation,role,reason,status,evidence. Dates may be YYYY, YYYY-MM, YYYY-MM-DD, or null.
state is occurred/planned/cancelled/unknown; participation is attended/invited/absent/unknown.
Distinguish author's statements and subject, relative and posting dates, common place vs same occurrence,
invitation vs presence. Combine independent sources only when warranted. Every assertion needs 1-3 short
Chinese sentences explaining its support, and evidence objects {source_id,quote}, with exact, short,
contiguous verbatim quotes from already opened source records. Use multiple quotes if jointly needed.
Status is supported/uncertain/withdrawn; unsupported values stay unknown or uncertain. Do not infer
sex from names, income from occupations, birth from hometown, or attendance from merely seeing a comment.
Do not generate private or future ground truth."""


def str_field(value, limit=300):
    return value.strip()[:limit] if isinstance(value, str) else ""


def date_field(value):
    return value if isinstance(value, str) and ISO_DATE.fullmatch(value) else None


def field_value(field, value):
    value = str_field(value, 80)
    if field in VALUES:
        return value if value in VALUES[field] else None
    if field == "age":
        match = AGE.fullmatch(value)
        return value if match and int(match[1]) % 5 == 0 and int(match[2]) == int(match[1])+4 else None
    return None if value.casefold() in {"", "unknown", "未知", "不详", "无法判断"} else value


def evidence_spans(requested, seen):
    result = []
    if not isinstance(requested, list):
        return result
    for cite in requested[:8]:
        if not isinstance(cite, dict):
            continue
        source = cite.get("source_id")
        quote = str_field(cite.get("quote"), 240)
        if isinstance(source, str) and source.startswith(("post:", "comment:", "reply:")):
            prefix, ident = source.split(":", 1)
            record = seen.get(ident)
            if record and (("post_id" in record) == (prefix != "post")):
                source = ident
        if not isinstance(source, str) or source not in seen or len(quote) < 2:
            continue
        record = seen[source]
        start = record["text"].find(quote)
        if start < 0:
            continue
        item = {"post_id": record.get("post_id", source), "comment_id": source if "post_id" in record else None,
                "author_id": record["author_id"], "posted_at": record["created_at"],
                "source_id": source, "quote": quote, "start": start, "end": start + len(quote)}
        if record.get("view") == "preview":
            item.update(view="preview", observed_on=list(record["seen_on"]))
        if item not in result:
            result.append(item)
    return result


def report(answer, seen, target):
    result = {"attributes": [], "interests": [], "experiences": []}
    attr = {}
    for kind in result:
        entries = answer.get(kind, [])
        if not isinstance(entries, list):
            continue
        for row in entries[:128]:
            if not isinstance(row, dict):
                continue
            status = row.get("status") if row.get("status") in STATUS else "uncertain"
            reason = str_field(row.get("reason"), 280)
            evidence = evidence_spans(row.get("evidence"), seen)
            if status in ("supported", "corrected") and (not reason or not evidence):
                status = "uncertain"
            entry = {"reason": reason, "status": status, "evidence": evidence}
            if kind == "experiences":
                title = str_field(row.get("title"), 120)
                if not title:
                    continue
                state = row.get("state") if row.get("state") in STATE else "unknown"
                role = row.get("participation") if row.get("participation") in ROLE else "unknown"
                if role == "attended" and state != "occurred":
                    status = "uncertain"
                occurrence_start, occurrence_end = (date_field(row.get(n)) for n in
                                                     ("occurrence_start", "occurrence_end"))
                if occurrence_start and occurrence_end and occurrence_end < occurrence_start:
                    status = "uncertain"
                entry.update(title=title, summary=str_field(row.get("summary"), 320),
                             occurrence_start=occurrence_start, occurrence_end=occurrence_end,
                             posted_at=date_field(row.get("posted_at")),
                             place=str_field(row.get("place"), 120) or None, state=state,
                             participation=role, role=str_field(row.get("role"), 100) or None, status=status)
                key = (title, occurrence_start, entry["place"], state, role)
            else:
                field = "interests" if kind == "interests" else row.get("field")
                if field not in FIELDS + ("interests",):
                    continue
                value = field_value(field, row.get("value"))
                if not value and status in ("supported", "corrected"):
                    status = "uncertain"
                entry.update(field=field, value=value, status=status,
                             valid_from=date_field(row.get("valid_from")), valid_until=date_field(row.get("valid_until")))
                if kind == "attributes":
                    if field in attr:
                        # Conflicting outputs are retained in raw receipts, with the public slot withheld.
                        if attr[field]["value"] != value:
                            attr[field].update(value=None, status="uncertain",
                                               reason="同一报告给出了不一致的取值，待核实。")
                        continue
                    attr[field] = entry
                    key = (field,)
                else:
                    if not value or len(result[kind]) == 3:
                        continue
                    key = (value,)
            entry["id"] = digest([target, kind, key])[:24]
            if all(other["id"] != entry["id"] for other in result[kind]):
                result[kind].append(entry)
    result["attributes"] = [
        attr.get(field, {"id": digest([target, "attributes", (field,)])[:24], "field": field,
                         "value": None, "status": "uncertain", "reason": "当前已读材料无法判断。",
                         "evidence": []}) for field in FIELDS]
    result["experiences"].sort(key=lambda item: (item["occurrence_start"] or "9999", item["title"]))
    return result
