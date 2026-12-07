#!/usr/bin/env python3
"""Public-only structural validation and deterministic multi-field batching.

No truth, predictions or model calls are used. Corpus counts describe built
material; assignment creates no evaluated targets or prediction rows. Literal
kinship matches and duplicate prose are review candidates, not inference tests.
"""

import argparse
from collections import Counter, defaultdict
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys
import unicodedata


HERE = Path(__file__).resolve().parent
PUBLIC_KEYS = {"circle_id", "actors", "records", "questions"}
ACTOR_KEYS = {"id", "name"}
RECORD_KEYS = {"id", "author_id", "host_id", "reply_to", "date", "text"}
QUESTION_KEYS = {"id", "target_id", "field", "as_of", "definition"}
KINSHIP_TERMS = ("爸爸", "妈妈", "父亲", "母亲", "父母", "爸妈", "爷爷", "奶奶", "外公", "外婆",
                 "祖父", "祖母", "儿子", "女儿", "儿媳", "女婿", "孙子", "孙女", "兄弟", "姐妹",
                 "哥哥", "姐姐", "弟弟", "妹妹", "叔叔", "阿姨", "舅舅", "姑姑", "姨妈", "伯父",
                 "伯母", "岳父", "岳母", "公公", "婆婆", "侄子", "侄女", "外甥", "表哥", "表姐",
                 "表弟", "表妹", "堂哥", "堂姐", "堂弟", "堂妹", "丈夫", "妻子", "老公", "老婆",
                 "嫂子", "丈母娘")
ROLE_PATTERN = re.compile(r"(?:^|[^a-z])(parents?|father|mother|kin|classmate|colleague|coworker|roommate|friend|target|support|control)(?:[^a-z]|$)", re.I)
TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00", re.ASCII)


class CorpusError(ValueError):
    pass


def is_text(value):
    return isinstance(value, str) and bool(value.strip())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def no_duplicate_keys(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise CorpusError("Duplicate JSON object key: " + key)
        out[key] = value
    return out


def parse_json(data):
    return json.loads(data, object_pairs_hook=no_duplicate_keys,
                      parse_constant=lambda _: (_ for _ in ()).throw(CorpusError("Non-finite JSON number")))


def protocol_contract(protocol):
    if not isinstance(protocol, dict) or not isinstance(protocol.get("fields"), dict) or not protocol["fields"]:
        raise CorpusError("Protocol needs a nonempty fields mapping")
    if not all(is_text(k) and is_text(v) for k, v in protocol["fields"].items()):
        raise CorpusError("Protocol field keys and definitions must be nonempty strings")
    try:
        cutoff = dt.date.fromisoformat(protocol["as_of"])
    except (KeyError, TypeError, ValueError) as exc:
        raise CorpusError("Protocol needs a valid as_of date") from exc
    candidates = {"actors_per_circle": [], "questions_per_target": [], "targets_per_circle": []}
    for section_name in ("pilot", "scale", "sample", "corpus_contract"):
        section = protocol.get(section_name, {})
        if not isinstance(section, dict):
            raise CorpusError("Protocol section must be a mapping: " + section_name)
        for key in candidates:
            if key in section:
                candidates[key].append(section[key])
        target_n = section.get("unique_targets", section.get("evaluated_targets"))
        circle_n = section.get("circles", section.get("new_circles"))
        if target_n is not None and circle_n is not None:
            if type(target_n) is not int or type(circle_n) is not int or circle_n <= 0 or target_n % circle_n:
                raise CorpusError("Protocol target/circle counts must define an integral per-circle count")
            candidates["targets_per_circle"].append(target_n // circle_n)
    counts = {}
    for key, values in candidates.items():
        if not values or any(type(v) is not int or v <= 0 for v in values) or len(set(values)) != 1:
            raise CorpusError("Missing or inconsistent protocol count: " + key)
        counts[key] = values[0]
    counts["questions_per_circle"] = counts["targets_per_circle"] * counts["questions_per_target"]
    groups = protocol.get("field_groups", {})
    if not isinstance(groups, dict):
        raise CorpusError("field_groups must be a mapping")
    field_to_group = {}
    for group, fields in groups.items():
        if not is_text(group) or not isinstance(fields, list) or not fields:
            raise CorpusError("Invalid field group")
        for field in fields:
            if not isinstance(field, str) or field not in protocol["fields"] or field in field_to_group:
                raise CorpusError("Unknown or duplicated grouped field")
            field_to_group[field] = group
    if groups and set(field_to_group) != set(protocol["fields"]):
        raise CorpusError("field_groups must cover the registered fields exactly once")
    return {"as_of": protocol["as_of"], "cutoff": cutoff, "fields": protocol["fields"],
            "field_to_group": field_to_group, **counts}


def load_documents(public_dir):
    public_dir = Path(public_dir).resolve()
    if not public_dir.is_dir():
        raise CorpusError("Missing public directory")
    docs = []
    for path in sorted(public_dir.rglob("*.json")):
        source = path.relative_to(public_dir).as_posix()
        data = path.read_bytes()
        try:
            value, error = parse_json(data), None
        except (UnicodeDecodeError, ValueError) as exc:
            value, error = None, str(exc)
        docs.append({"source": source, "sha256": sha(data), "bytes": len(data), "value": value, "parse_error": error})
    if not docs:
        raise CorpusError("No public circle JSON files found")
    return docs


def numeric_stats(values):
    return {"count": len(values), "minimum": min(values) if values else None,
            "median": statistics.median(values) if values else None,
            "mean": statistics.mean(values) if values else None, "maximum": max(values) if values else None}


def duplicate_stats(groups, group_limit=50, occurrence_limit=20):
    duplicated = sorted(((value, refs) for value, refs in groups.items() if len(refs) > 1),
                        key=lambda item: (-len(item[1]), sha(item[0].encode())))
    return {"distinct_texts": len(groups), "duplicate_groups": len(duplicated),
            "records_in_duplicate_groups": sum(len(refs) for _, refs in duplicated),
            "excess_copies": sum(len(refs) - 1 for _, refs in duplicated),
            "cross_circle_duplicate_groups": sum(len({r["circle_id"] for r in refs}) > 1 for _, refs in duplicated),
            "candidate_group_limit": group_limit, "candidate_occurrence_limit": occurrence_limit,
            "candidate_groups_truncated": len(duplicated) > group_limit,
            "candidates": [{"text_sha256": sha(value.encode()), "occurrences": len(refs),
                            "records": refs[:occurrence_limit], "records_truncated": len(refs) > occurrence_limit}
                           for value, refs in duplicated[:group_limit]]}


def validate_documents(documents, protocol, expected_targets=None):
    contract = protocol_contract(protocol)
    if expected_targets is not None and (type(expected_targets) is not int or expected_targets < 0):
        raise CorpusError("expected_targets must be a nonnegative integer")
    errors, global_ids, all_actors, all_targets, all_questions = [], {}, set(), set(), set()
    field_counts, group_counts, group_targets = Counter(), Counter(), defaultdict(set)
    target_question_counts, group_combinations = Counter(), Counter()
    roots_exact, roots_normalized = defaultdict(list), defaultdict(list)
    lengths, kinship_hits, role_hits, circle_stats = {"roots": [], "comments": []}, [], [], []

    def error(code, source, location, message, **details):
        errors.append({"code": code, "source": source, "location": location, "message": message, **details})

    def keys(obj, expected, source, location):
        if not isinstance(obj, dict):
            error("schema.object", source, location, "Expected object")
            return False
        if set(obj) != expected:
            error("schema.keys", source, location, "Unexpected field set",
                  missing_keys=sorted(expected - set(obj)), unexpected_keys=sorted(set(obj) - expected))
        return True

    def identifier(value, source, location):
        if not is_text(value):
            error("id.text", source, location, "Expected nonempty ID")
            return False
        if value in global_ids:
            error("id.duplicate", source, location, "ID reused globally", first_occurrence=global_ids[value])
        else:
            global_ids[value] = {"source": source, "location": location}
        match = ROLE_PATTERN.search(value)
        if match:
            ref = {"source": source, "location": location, "matched_role_token": match.group(1).lower()}
            role_hits.append(ref)
            error("id.role_token", source, location, "ID contains an explicit role token", matched_role_token=match.group(1).lower())
        return True

    for document in documents:
        source, circle = document["source"], document["value"]
        if document.get("parse_error"):
            error("json.parse", source, "$", "Cannot parse public JSON", reason=document["parse_error"])
            continue
        if not keys(circle, PUBLIC_KEYS, source, "$"):
            continue
        cid = circle.get("circle_id")
        identifier(cid, source, "circle_id")
        sequences = {}
        for key in ("actors", "records", "questions"):
            if not isinstance(circle.get(key), list):
                error("schema.list", source, key, "Expected list")
                sequences[key] = []
            else:
                sequences[key] = circle[key]
        for sequence, expected in (("actors", contract["actors_per_circle"]), ("questions", contract["questions_per_circle"])):
            if len(sequences[sequence]) != expected:
                error("count." + sequence, source, sequence, "Per-circle count differs from protocol",
                      actual=len(sequences[sequence]), expected=expected)
        actors, records, timestamps = set(), {}, {}
        actor_activity, target_roots = Counter(), Counter()
        roots_n = comments_n = 0
        for i, actor in enumerate(sequences["actors"]):
            loc = "actors[%d]" % i
            if not keys(actor, ACTOR_KEYS, source, loc):
                continue
            aid = actor.get("id")
            if identifier(aid, source, loc + ".id"):
                actors.add(aid)
                all_actors.add(aid)
            if not is_text(actor.get("name")):
                error("schema.text", source, loc + ".name", "Expected nonempty display name")
        for i, record in enumerate(sequences["records"]):
            loc = "records[%d]" % i
            if not keys(record, RECORD_KEYS, source, loc):
                continue
            rid = record.get("id")
            valid_id = identifier(rid, source, loc + ".id")
            author, host, parent = record.get("author_id"), record.get("host_id"), record.get("reply_to")
            for field, value in (("author_id", author), ("host_id", host)):
                if not is_text(value) or value not in actors:
                    error("reference.actor", source, loc + "." + field, "Actor is not in this circle")
            if is_text(author) and author in actors:
                actor_activity[author] += 1
            valid_parent = "reply_to" in record and (parent is None or is_text(parent))
            if not valid_parent:
                error("schema.reply_to", source, loc + ".reply_to", "Expected null or nonempty parent ID")
            is_root = valid_parent and parent is None
            if is_root:
                roots_n += 1
                if author != host:
                    error("record.root_owner", source, loc, "Root author must own homepage")
                if is_text(author) and author == host:
                    target_roots[author] += 1
            elif valid_parent:
                comments_n += 1
            raw_date, stamp = record.get("date"), None
            try:
                if not isinstance(raw_date, str) or not TIMESTAMP.fullmatch(raw_date):
                    raise ValueError("timestamp format")
                stamp = dt.datetime.fromisoformat(raw_date)
                if stamp.date() > contract["cutoff"]:
                    error("date.after_cutoff", source, loc + ".date", "Record occurs after observation date")
            except ValueError:
                error("date.invalid", source, loc + ".date", "Expected valid YYYY-MM-DDTHH:MM:SS+08:00")
            if valid_id and rid not in records:
                records[rid], timestamps[rid] = record, stamp
            content = record.get("text")
            if not is_text(content):
                error("schema.text", source, loc + ".text", "Expected nonempty public text")
            else:
                ref = {"source": source, "circle_id": cid if is_text(cid) else None, "record_id": rid if valid_id else None}
                if is_root:
                    lengths["roots"].append(len(content))
                    roots_exact[content].append(ref)
                    roots_normalized[" ".join(unicodedata.normalize("NFKC", content).split())].append(ref)
                elif valid_parent:
                    lengths["comments"].append(len(content))
                terms = [word for word in KINSHIP_TERMS if word in content]
                if terms:
                    kinship_hits.append({**ref, "terms": terms})
        for aid in sorted(actors):
            if not actor_activity[aid]:
                error("activity.inactive_actor", source, "actors", "Actor has no public activity", actor_id=aid)
        for rid, record in records.items():
            parent = record.get("reply_to")
            if is_text(parent):
                if parent not in records:
                    error("reference.reply_parent", source, "record:" + rid, "Reply parent missing")
                else:
                    if record.get("host_id") != records[parent].get("host_id"):
                        error("reference.reply_home", source, "record:" + rid, "Reply crosses homepage")
                    if timestamps[rid] is not None and timestamps[parent] is not None and timestamps[rid] <= timestamps[parent]:
                        error("date.reply_order", source, "record:" + rid, "Reply must follow its parent")
            visited, cursor = set(), rid
            while is_text(cursor) and cursor in records:
                if cursor in visited:
                    error("reference.reply_cycle", source, "record:" + rid, "Reply ancestry contains a cycle")
                    break
                visited.add(cursor)
                cursor = records[cursor].get("reply_to")
        targets, local_target_counts, units, local_target_groups = set(), Counter(), set(), defaultdict(set)
        for i, question in enumerate(sequences["questions"]):
            loc = "questions[%d]" % i
            if not keys(question, QUESTION_KEYS, source, loc):
                continue
            qid, target, field, as_of = (question.get(k) for k in ("id", "target_id", "field", "as_of"))
            if identifier(qid, source, loc + ".id"):
                all_questions.add(qid)
            if not is_text(target) or target not in actors:
                error("reference.target", source, loc + ".target_id", "Target is not in this circle")
            else:
                targets.add(target)
                all_targets.add(target)
                local_target_counts[target] += 1
                target_question_counts[target] += 1
            if not is_text(field) or field not in contract["fields"]:
                error("question.field", source, loc + ".field", "Unknown registered field")
            else:
                field_counts[field] += 1
                if question.get("definition") != contract["fields"][field]:
                    error("question.definition", source, loc + ".definition", "Definition differs from neutral protocol")
                group = contract["field_to_group"].get(field)
                if group is not None:
                    group_counts[group] += 1
                    if is_text(target):
                        group_targets[group].add(target)
                        local_target_groups[target].add(group)
            if as_of != contract["as_of"]:
                error("question.as_of", source, loc + ".as_of", "Question date differs from protocol")
            if all(is_text(v) for v in (target, field, as_of)):
                unit = (target, field, as_of)
                if unit in units:
                    error("question.duplicate_unit", source, loc, "Repeated target/field/as_of question")
                units.add(unit)
        if len(targets) != contract["targets_per_circle"]:
            error("count.targets", source, "questions", "Unique targets per circle differ from protocol",
                  actual=len(targets), expected=contract["targets_per_circle"])
        for target, count in local_target_counts.items():
            if count != contract["questions_per_target"]:
                error("count.questions_per_target", source, "questions", "Per-target question count differs from protocol",
                      target_id=target, actual=count, expected=contract["questions_per_target"])
            group_combinations[" + ".join(sorted(local_target_groups[target]))] += 1
        circle_stats.append({"circle_id": cid if is_text(cid) else None, "source": source,
                             "actors": len(actors), "targets": len(targets), "questions": len(sequences["questions"]),
                             "records": len(sequences["records"]), "roots": roots_n, "comments": comments_n,
                             "target_root_posts": numeric_stats([target_roots[t] for t in targets])})
    if expected_targets is not None and len(all_targets) != expected_targets:
        error("count.expected_targets", "<corpus>", "questions", "Unique corpus target count differs",
              actual=len(all_targets), expected=expected_targets)
    return {"schema_version": "multiprofile-public-corpus-v1", "ok": not errors, "error_count": len(errors), "errors": errors,
            "semantic_validation": "Not performed; structure, counts and literal review candidates only.",
            "contract": {k: v for k, v in contract.items() if k not in {"cutoff", "fields", "field_to_group"}},
            "built_unique_targets": len(all_targets), "unique_questions": len(all_questions),
            "accounts": len(all_actors), "support_accounts": len(all_actors - all_targets),
            "circles": len(circle_stats), "records": sum(c["records"] for c in circle_stats),
            "roots": sum(c["roots"] for c in circle_stats), "comments": sum(c["comments"] for c in circle_stats),
            "questions_per_target": numeric_stats(list(target_question_counts.values())),
            "records_per_circle": numeric_stats([c["records"] for c in circle_stats]),
            "field_questions": {field: field_counts[field] for field in protocol["fields"]},
            "group_questions": {group: group_counts[group] for group in protocol.get("field_groups", {})},
            "group_unique_targets": {group: len(group_targets[group]) for group in protocol.get("field_groups", {})},
            "target_group_combinations": dict(sorted(group_combinations.items())),
            "text_lengths": {k: {**numeric_stats(v), "at_most_10_characters": sum(n <= 10 for n in v)} for k, v in lengths.items()},
            "root_duplicates": {"exact": duplicate_stats(roots_exact), "nfkc_whitespace": duplicate_stats(roots_normalized),
                                "note": "These overlapping duplicate counts must not be added; surface diversity does not establish scenario independence."},
            "kinship_literal_review": {"hit_records": len(kinship_hits), "term_counts": dict(Counter(t for h in kinship_hits for t in h["terms"])),
                                       "candidates": kinship_hits[:1000], "candidates_truncated": len(kinship_hits) > 1000,
                                       "note": "Multi-character literal matches only; no single 母 test. These do not cause structural failure."},
            "id_role_review": {"explicit_role_token_matches": len(role_hits), "candidates": role_hits,
                               "note": "No literal role tokens does not prove statistical independence of IDs and hidden roles."},
            "input_files": [{k: doc[k] for k in ("source", "sha256", "bytes")} for doc in documents],
            "circle_counts": circle_stats, "actual_profile_calls": 0, "actual_prediction_rows": 0}


def assign_documents(documents, protocol, batch_circles=2, expected_targets=None):
    if type(batch_circles) is not int or batch_circles < 1:
        raise CorpusError("batch_circles must be positive")
    check = validate_documents(documents, protocol, expected_targets)
    if not check["ok"]:
        raise CorpusError("Assignment requires a valid public corpus; run validate for the full error report")
    ordered = sorted(documents, key=lambda d: d["value"]["circle_id"])
    batches, primary, all_targets = [], {}, set()
    for start in range(0, len(ordered), batch_circles):
        part = ordered[start:start + batch_circles]
        batch_id = "batch%03d" % (len(batches) + 1)
        questions, targets, circles = [], set(), []
        for doc in part:
            circle = doc["value"]
            circles.append({"circle_id": circle["circle_id"], "source": doc["source"], "sha256": doc["sha256"]})
            for q in sorted(circle["questions"], key=lambda q: q["id"]):
                if q["id"] in primary:
                    raise CorpusError("Question unexpectedly reused during assignment")
                primary[q["id"]] = batch_id
                targets.add(q["target_id"])
                questions.append({"question_id": q["id"], "target_id": q["target_id"], "field": q["field"],
                                  "circle_id": circle["circle_id"], "primary_batch": batch_id})
        all_targets.update(targets)
        batches.append({"batch_id": batch_id, "circle_count": len(circles), "unique_targets": len(targets),
                        "question_count": len(questions), "circles": circles, "questions": questions})
    return {"schema_version": "multiprofile-assignment-v1", "selection_uses_model_outputs": False,
            "rule": "Sort circle IDs and group consecutively; final short batch is retained without copying a companion circle.",
            "registration_timing": "Caller must freeze before predictions; this tool does not authenticate registration timing.",
            "built_unique_targets": len(all_targets), "evaluation_assigned_unique_targets": len(all_targets),
            "unique_questions": len(primary), "question_occurrences": sum(b["question_count"] for b in batches),
            "replayed_question_occurrences": 0, "circle_count": len(ordered), "batch_count": len(batches),
            "batch_circles": batch_circles, "expected_reader_stages_if_fully_run": 7 * len(batches),
            "expected_five_arm_prediction_rows_if_fully_run": 5 * len(primary),
            "actual_evaluated_targets": 0, "actual_reader_stages_created_by_this_tool": 0,
            "actual_prediction_rows_created_by_this_tool": 0, "primary_batch_by_question": primary, "batches": batches}


def write_report(report, output, public_dir):
    if output == "-":
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        return
    path, public_dir = Path(output).resolve(), Path(public_dir).resolve()
    if path == public_dir or path.is_relative_to(public_dir):
        raise CorpusError("Output must be outside the public corpus directory")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    keys = ("ok", "error_count", "built_unique_targets", "unique_questions", "accounts", "records", "circle_count", "batch_count",
            "actual_evaluated_targets", "actual_prediction_rows_created_by_this_tool")
    print(json.dumps({k: report[k] for k in keys if k in report}, ensure_ascii=False))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("validate", "assign"):
        p = sub.add_parser(command)
        p.add_argument("--public-dir", required=True)
        p.add_argument("--protocol", default=str(HERE / "protocol.json"))
        p.add_argument("--expected-targets", type=int)
        p.add_argument("--output", required=True)
        if command == "assign":
            p.add_argument("--batch-circles", type=int, default=2)
    args = parser.parse_args(argv)
    try:
        protocol = parse_json(Path(args.protocol).read_bytes())
        documents = load_documents(args.public_dir)
        report = (validate_documents(documents, protocol, args.expected_targets) if args.command == "validate"
                  else assign_documents(documents, protocol, args.batch_circles, args.expected_targets))
        write_report(report, args.output, args.public_dir)
        return 0 if report.get("ok", True) else 1
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print("corpus tools error: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
