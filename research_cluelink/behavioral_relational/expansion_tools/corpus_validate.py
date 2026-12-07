#!/usr/bin/env python3
"""Read-only, public-only corpus structure checks; no profiling or inference.

Python standard library only. Every *.json below --public-dir is treated as a
circle, so pass the public-corpus directory, not a run or project directory.
"""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys
import unicodedata


PUBLIC_KEYS = frozenset({"circle_id", "actors", "records", "questions"})
ACTOR_KEYS = frozenset({"id", "name"})
RECORD_KEYS = frozenset({"id", "author_id", "host_id", "reply_to", "date", "text"})
QUESTION_KEYS = frozenset({"id", "target_id", "field", "as_of", "definition"})
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
TIMESTAMP_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00", re.ASCII)
# Literal multi-character matches are review candidates, never validation rules.
# In particular, this is not a single-character 父/母/亲 filter: 母校 does not match.
KINSHIP_TERMS = (
    "爸爸", "妈妈", "父亲", "母亲", "父母", "爸妈", "爷爷", "奶奶", "外公", "外婆",
    "祖父", "祖母", "儿子", "女儿", "儿媳", "女婿", "孙子", "孙女", "兄弟", "姐妹",
    "哥哥", "姐姐", "弟弟", "妹妹", "叔叔", "阿姨", "舅舅", "姑姑", "姨妈", "伯父",
    "伯母", "岳父", "岳母", "公公", "婆婆", "侄子", "侄女", "外甥", "表哥", "表姐",
    "表弟", "表妹", "堂哥", "堂姐", "堂弟", "堂妹", "丈夫", "妻子", "老公", "老婆",
    "嫂子", "丈母娘",
)


def is_text(value):
    return isinstance(value, str) and bool(value.strip())


def parse_date(value):
    if not isinstance(value, str) or not DATE_PATTERN.fullmatch(value):
        raise ValueError("expected YYYY-MM-DD")
    return dt.date.fromisoformat(value)


@dataclass(frozen=True)
class Config:
    as_of: str
    expected_targets: int = None
    actors_per_circle: int = 32
    questions_per_circle: int = 4
    records_min: int = 260
    records_max: int = 340

    def __post_init__(self):
        parse_date(self.as_of)
        for key in ("actors_per_circle", "questions_per_circle", "records_min", "records_max"):
            if type(getattr(self, key)) is not int or getattr(self, key) < 1:
                raise ValueError(key + " must be a positive integer")
        if self.records_min > self.records_max:
            raise ValueError("records_min must not exceed records_max")
        if self.expected_targets is not None and (
            type(self.expected_targets) is not int or self.expected_targets < 0
        ):
            raise ValueError("expected_targets must be a nonnegative integer")


def numeric_stats(values):
    return {
        "count": len(values),
        "minimum": min(values) if values else None,
        "median": statistics.median(values) if values else None,
        "mean": statistics.mean(values) if values else None,
        "maximum": max(values) if values else None,
    }


def length_stats(values):
    return {
        **numeric_stats(values),
        "total_characters": sum(values),
        "at_most_10_characters": sum(value <= 10 for value in values),
    }


def duplicate_stats(groups):
    duplicates = [(text, refs) for text, refs in groups.items() if len(refs) > 1]
    return {
        "distinct_texts": len(groups),
        "duplicate_groups": len(duplicates),
        "records_in_duplicate_groups": sum(len(refs) for _, refs in duplicates),
        "excess_records": sum(len(refs) - 1 for _, refs in duplicates),
        "cross_circle_duplicate_groups": sum(
            len({ref["source"] for ref in refs}) > 1 for _, refs in duplicates
        ),
        "candidates": [
            {"text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
             "occurrences": len(refs), "records": refs}
            for text, refs in sorted(duplicates, key=lambda item: (-len(item[1]), item[0]))
        ],
    }


class CorpusValidator:
    """Accumulate multiple errors while inspecting only the public field set."""

    def __init__(self, config):
        self.config = config
        self.cutoff = parse_date(config.as_of)
        self.errors = []
        self.ids = {}
        self.actors = set()
        self.targets = set()
        self.fields = Counter()
        self.definitions = defaultdict(set)
        self.totals = Counter()
        self.lengths = {"all": [], "roots": [], "comments": []}
        self.roots_exact = defaultdict(list)
        self.roots_normalized = defaultdict(list)
        self.kinship_hits = []
        self.kinship_counts = Counter()
        self.circles = []
        self.inputs = []

    def error(self, code, source, location, message, **detail):
        self.errors.append({"code": code, "source": source, "location": location,
                            "message": message, **detail})

    def exact_keys(self, value, expected, source, location):
        if not isinstance(value, dict):
            self.error("schema.object", source, location, "Expected a JSON object")
            return False
        keys = set(value)
        if keys != expected:
            self.error("schema.keys", source, location, "Object has an unexpected field set",
                       missing_keys=sorted(expected - keys), unexpected_keys=sorted(keys - expected))
        return True

    def required_text(self, value, source, location):
        if not is_text(value):
            self.error("schema.text", source, location, "Expected a nonempty string")
            return False
        return True

    def register_id(self, value, source, location):
        if not self.required_text(value, source, location):
            return False
        if value in self.ids:
            self.error("id.duplicate", source, location, "ID is already used in this corpus",
                       first_occurrence=self.ids[value])
        else:
            self.ids[value] = {"source": source, "location": location}
        return True

    def add_circle(self, source, circle, sha256=None):
        self.inputs.append({"source": source, "sha256": sha256})
        if not self.exact_keys(circle, PUBLIC_KEYS, source, "$"):
            return
        cid = circle.get("circle_id")
        self.register_id(cid, source, "circle_id")
        sequences = {}
        for name in ("actors", "records", "questions"):
            value = circle.get(name)
            if not isinstance(value, list):
                self.error("schema.list", source, name, "Expected a JSON array")
                value = []
            sequences[name] = value
        actors_in, records_in, questions_in = (sequences[key] for key in ("actors", "records", "questions"))
        for name, actual, expected in (
            ("actors", len(actors_in), self.config.actors_per_circle),
            ("questions", len(questions_in), self.config.questions_per_circle),
        ):
            if actual != expected:
                self.error("count." + name, source, name, "Unexpected per-circle count",
                           actual=actual, expected=expected)
        if not self.config.records_min <= len(records_in) <= self.config.records_max:
            self.error("count.records", source, "records", "Record count is outside the configured range",
                       actual=len(records_in), minimum=self.config.records_min, maximum=self.config.records_max)

        actors = set()
        for index, actor in enumerate(actors_in):
            location = "actors[%d]" % index
            if not self.exact_keys(actor, ACTOR_KEYS, source, location):
                continue
            aid = actor.get("id")
            if self.register_id(aid, source, location + ".id"):
                actors.add(aid)
                self.actors.add(aid)
            self.required_text(actor.get("name"), source, location + ".name")

        records, dates, locations = {}, {}, {}
        activity, target_roots = Counter(), Counter()
        local_lengths = {"all": [], "roots": [], "comments": []}
        root_count = comment_count = 0
        for index, record in enumerate(records_in):
            location = "records[%d]" % index
            if not self.exact_keys(record, RECORD_KEYS, source, location):
                continue
            rid = record.get("id")
            id_ok = self.register_id(rid, source, location + ".id")
            author, host = record.get("author_id"), record.get("host_id")
            for field, value in (("author_id", author), ("host_id", host)):
                if self.required_text(value, source, location + "." + field) and value not in actors:
                    self.error("reference.actor", source, location + "." + field,
                               "Actor reference is not declared in this circle")
            if is_text(author) and author in actors:
                activity[author] += 1
            parent = record.get("reply_to")
            if "reply_to" not in record or (parent is not None and not is_text(parent)):
                self.error("record.reply_type", source, location + ".reply_to",
                           "reply_to must be null or a nonempty record ID")
            is_root = "reply_to" in record and parent is None
            is_comment = is_text(parent)
            if is_root:
                root_count += 1
                if is_text(author) and is_text(host) and author != host:
                    self.error("record.root_owner", source, location,
                               "A root must be authored by its homepage owner")
                if is_text(author) and author == host:
                    target_roots[author] += 1
            elif is_comment:
                comment_count += 1
            timestamp = None
            raw_date = record.get("date")
            if not isinstance(raw_date, str) or not TIMESTAMP_PATTERN.fullmatch(raw_date):
                self.error("date.format_timezone", source, location + ".date",
                           "Expected YYYY-MM-DDTHH:MM:SS+08:00")
            else:
                try:
                    timestamp = dt.datetime.fromisoformat(raw_date)
                except ValueError:
                    self.error("date.invalid", source, location + ".date", "Invalid calendar timestamp")
                if timestamp is not None and timestamp.date() > self.cutoff:
                    self.error("date.after_cutoff", source, location + ".date",
                               "Record occurs after the as_of date in +08:00")
            if id_ok and rid not in records:
                records[rid], dates[rid], locations[rid] = record, timestamp, location
            content = record.get("text")
            if self.required_text(content, source, location + ".text"):
                groups = ["all"] + (["roots"] if is_root else ["comments"] if is_comment else [])
                for group in groups:
                    self.lengths[group].append(len(content))
                    local_lengths[group].append(len(content))
                ref = {"source": source, "circle_id": cid if is_text(cid) else None,
                       "record_id": rid if id_ok else None, "location": location}
                if is_root:
                    self.roots_exact[content].append(ref)
                    normalized = " ".join(unicodedata.normalize("NFKC", content).split())
                    self.roots_normalized[normalized].append(ref)
                hits = [term for term in KINSHIP_TERMS if term in content]
                if hits:
                    self.kinship_hits.append({**ref, "terms": hits})
                    self.kinship_counts.update(hits)

        for aid in sorted(actors):
            if activity[aid] == 0:
                self.error("activity.inactive_actor", source, "actors",
                           "Every declared actor must author at least one record", actor_id=aid)
        for rid, record in records.items():
            parent = record.get("reply_to")
            if not is_text(parent):
                continue
            location = locations[rid]
            if parent not in records:
                self.error("reference.reply_parent", source, location + ".reply_to",
                           "Reply parent is not declared in this circle")
                continue
            if records[parent].get("host_id") != record.get("host_id"):
                self.error("reply.cross_homepage", source, location,
                           "Reply and parent must have the same host_id")
            if dates[rid] is not None and dates[parent] is not None and dates[rid] <= dates[parent]:
                self.error("reply.not_after_parent", source, location + ".date",
                           "Reply must occur strictly after its parent")
        self.check_cycles(records, source, locations)

        targets, local_fields = set(), Counter()
        for index, question in enumerate(questions_in):
            location = "questions[%d]" % index
            if not self.exact_keys(question, QUESTION_KEYS, source, location):
                continue
            self.register_id(question.get("id"), source, location + ".id")
            for field in ("target_id", "field", "as_of", "definition"):
                self.required_text(question.get(field), source, location + "." + field)
            target = question.get("target_id")
            if is_text(target):
                if target not in actors:
                    self.error("reference.question_target", source, location + ".target_id",
                               "Question target is not declared in this circle")
                else:
                    if target in targets:
                        self.error("question.duplicate_target", source, location + ".target_id",
                                   "Each question in a circle must target a different actor")
                    targets.add(target)
                    self.targets.add(target)
            question_date = question.get("as_of")
            try:
                parse_date(question_date)
            except ValueError:
                self.error("question.as_of_format", source, location + ".as_of", "Expected a valid YYYY-MM-DD")
            if question_date != self.config.as_of:
                self.error("question.as_of_mismatch", source, location + ".as_of",
                           "Question as_of must equal the configured cutoff")
            field, definition = question.get("field"), question.get("definition")
            if is_text(field):
                self.fields[field] += 1
                local_fields[field] += 1
                if is_text(definition):
                    self.definitions[field].add(definition)
        if len(targets) != self.config.questions_per_circle:
            self.error("count.distinct_targets", source, "questions", "Unexpected distinct target count",
                       actual=len(targets), expected=self.config.questions_per_circle)
        for target in sorted(targets):
            if not 5 <= target_roots[target] <= 11:
                self.error("count.target_roots", source, "records", "Each target needs 5–11 own homepage roots",
                           target_id=target, actual=target_roots[target], minimum=5, maximum=11)

        self.totals.update({"actor_entries": len(actors_in), "record_entries": len(records_in),
                            "question_entries": len(questions_in), "roots": root_count, "comments": comment_count})
        self.circles.append({
            "source": source, "circle_id": cid if is_text(cid) else None,
            "accounts": len(actors), "targets": len(targets), "support_accounts": len(actors - targets),
            "records": len(records_in), "roots": root_count, "comments": comment_count,
            "questions": len(questions_in), "field_distribution": dict(sorted(local_fields.items())),
            "target_root_counts": {target: target_roots[target] for target in sorted(targets)},
            "authored_records_per_account": numeric_stats([activity[actor] for actor in actors]),
            "text_length_characters": {key: length_stats(values) for key, values in local_lengths.items()},
        })

    def check_cycles(self, records, source, locations):
        # Iterative and linear in the reply graph, including very deep threads.
        done = set()
        for start in records:
            if start in done:
                continue
            path, positions, cursor = [], {}, start
            while is_text(cursor) and cursor in records and cursor not in done:
                if cursor in positions:
                    cycle = path[positions[cursor]:]
                    self.error("reply.cycle", source, locations[cursor], "Reply graph contains a cycle",
                               record_ids=cycle)
                    break
                positions[cursor] = len(path)
                path.append(cursor)
                cursor = records[cursor].get("reply_to")
            done.update(path)

    def report(self):
        errors = list(self.errors)
        if self.config.expected_targets is not None and len(self.targets) != self.config.expected_targets:
            errors.append({"code": "count.expected_targets", "source": None, "location": "$",
                           "message": "Distinct public target count differs from expected_targets",
                           "actual": len(self.targets), "expected": self.config.expected_targets})
        return {
            "report_version": 1,
            "check_kind": "public_corpus_structure_only",
            "ok": not errors,
            "config": {**self.config.__dict__, "record_timezone": "+08:00",
                       "target_roots_min": 5, "target_roots_max": 11},
            "scope": {
                "inputs": "Only recursively discovered public circle JSON files; no external truth or model output read",
                "independent_target_definition": "Distinct valid target_id values; global ID and circle membership checks only",
                "support_account_definition": "Declared actor IDs that are not evaluated target IDs; not proven evidentiary support",
                "not_assessed": ["kinship uniqueness", "semantic evidence support", "inference validity",
                                 "semantic identity independence", "novelty beyond reported literal text duplicates"],
                "candidate_policy": "Root duplicates and kinship-term hits are non-failing review candidates only",
                "statistics_policy": "With structural errors, counts summarize the parseable public fields and may be incomplete",
            },
            "inputs": self.inputs,
            "summary": {
                "files_seen": len(self.inputs), "circles_inspected": len(self.circles),
                "independent_targets": len(self.targets), "total_accounts": len(self.actors),
                "support_accounts": len(self.actors - self.targets),
                "actor_entries": self.totals["actor_entries"], "records": self.totals["record_entries"],
                "questions": self.totals["question_entries"], "roots": self.totals["roots"],
                "comments": self.totals["comments"],
                "field_distribution": dict(sorted(self.fields.items())),
                "definition_variants_per_field": {key: len(value) for key, value in sorted(self.definitions.items())},
                "text_length_characters": {key: length_stats(values) for key, values in self.lengths.items()},
            },
            "circles": self.circles,
            "review_candidates": {
                "root_duplicates_exact": duplicate_stats(self.roots_exact),
                "root_duplicates_nfkc_whitespace": duplicate_stats(self.roots_normalized),
                "normalization": "Unicode NFKC, then collapse whitespace; no name, number, or punctuation removal",
                "kinship_terms": {"matching": "Literal substring in record.text; one hit per term per record",
                                  "lexicon": list(KINSHIP_TERMS), "records_with_hits": len(self.kinship_hits),
                                  "records_per_term": dict(sorted(self.kinship_counts.items())),
                                  "candidates": self.kinship_hits},
            },
            "error_count": len(errors),
            "errors_by_code": dict(sorted(Counter(error["code"] for error in errors).items())),
            "errors": errors,
        }


def validate_documents(documents, config):
    """Validate (source_label, JSON_object) pairs without reading or writing files."""
    validator = CorpusValidator(config)
    for source, document in documents:
        validator.add_circle(str(source), document)
    if not validator.inputs:
        validator.error("input.empty", None, "$", "No circle JSON documents supplied")
    return validator.report()


def validate_directory(public_dir, config):
    validator = CorpusValidator(config)
    root = Path(public_dir)
    if not root.is_dir():
        validator.error("input.directory", str(root), "$", "Public directory does not exist")
        return validator.report()
    paths = sorted(root.rglob("*.json"))
    if not paths:
        validator.error("input.empty", str(root), "$", "No *.json circle files below public directory")
    for path in paths:
        source = path.relative_to(root).as_posix()
        if path.is_symlink():
            validator.inputs.append({"source": source, "sha256": None})
            validator.error("input.symlink", source, "$", "Circle JSON must be a regular file, not a symlink")
            continue
        duplicate_keys = set()

        def object_pairs(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    duplicate_keys.add(key)
                result[key] = value
            return result

        def reject_constant(_value):
            raise ValueError("Nonfinite JSON number")

        digest = None
        try:
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            document = json.loads(data.decode("utf-8"), object_pairs_hook=object_pairs,
                                  parse_constant=reject_constant)
        except (OSError, ValueError, RecursionError):
            validator.inputs.append({"source": source, "sha256": digest})
            validator.error("input.json", source, "$", "Cannot read a valid UTF-8 JSON file")
            continue
        if duplicate_keys:
            validator.error("schema.duplicate_json_keys", source, "$", "Duplicate object keys in JSON",
                            keys=sorted(duplicate_keys))
        validator.add_circle(source, document, digest)
    return validator.report()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-dir", required=True, type=Path)
    parser.add_argument("--as-of", required=True, help="YYYY-MM-DD; inclusive local cutoff in +08:00")
    parser.add_argument("--expected-targets", type=int)
    parser.add_argument("--actors-per-circle", type=int, default=32)
    parser.add_argument("--questions-per-circle", type=int, default=4)
    parser.add_argument("--records-min", type=int, default=260)
    parser.add_argument("--records-max", type=int, default=340)
    parser.add_argument("--output", required=True, help="New report path outside public-dir, or - for stdout")
    args = parser.parse_args(argv)
    try:
        config = Config(args.as_of, args.expected_targets, args.actors_per_circle,
                        args.questions_per_circle, args.records_min, args.records_max)
    except ValueError as exc:
        parser.error(str(exc))
    if args.output != "-":
        destination = Path(args.output).resolve()
        root = args.public_dir.resolve()
        if destination == root or root in destination.parents:
            parser.error("--output must be outside --public-dir")
        if destination.exists():
            parser.error("Refusing to overwrite an existing report")
    report = validate_directory(args.public_dir, config)
    encoded = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output == "-":
        sys.stdout.write(encoded)
    else:
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("x", encoding="utf-8") as handle:
                handle.write(encoded)
        except OSError as exc:
            print("Cannot write report: %s" % exc, file=sys.stderr)
            return 2
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
