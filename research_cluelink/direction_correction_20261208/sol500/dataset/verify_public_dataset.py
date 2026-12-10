#!/usr/bin/env python3
"""Read-only integrity and public-input projection checks for Sol500.

This script reads a dataset directory and writes only an aggregate JSON report.
It never outputs person identities, private truth, relationship labels, model
responses, or author task identifiers. It works on the original dataset bundle
or a public release containing its own SHA256SUMS.json and unchanged public/.
"""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re


EXPECTED_TOP_KEYS = {"as_of", "profiles", "records", "world_id"}
EXPECTED_PROFILE_KEYS = {"display_name", "person_id", "public_labels"}
EXPECTED_RECORD_KEYS = {"author_id", "date", "host_id", "id", "reply_to", "text"}

# These are diagnostic patterns, not a claim of comprehensive secret detection.
CREDENTIAL_PATTERN = re.compile(
    r"sk-[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY|Bearer [A-Za-z0-9._-]{20,}"
)
PRIVATE_METADATA_PATTERN = re.compile(
    r"/root/|/workspace/|writer_id|input_sha256|truth\.json|"
    r"relationships\.json|角色私有|私有设定|ground_truth"
)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify(dataset):
    dataset = dataset.resolve()
    checksums = read_json(dataset / "SHA256SUMS.json")
    checksum_failures = 0
    for name, expected_digest in checksums.items():
        item = (dataset / name).resolve()
        if not item.is_relative_to(dataset) or not item.is_file():
            checksum_failures += 1
            continue
        if sha256(item.read_bytes()).hexdigest() != expected_digest:
            checksum_failures += 1

    public = read_json(dataset / "public" / "public.json")
    records = public["records"]
    profiles = public["profiles"]
    records_by_id = {record["id"]: record for record in records}
    profiles_by_id = {profile["person_id"]: profile for profile in profiles}
    records_by_host = defaultdict(list)
    for record in records:
        records_by_host[record["host_id"]].append(record)

    schema_failures = int(set(public) != EXPECTED_TOP_KEYS)
    schema_failures += sum(set(row) != EXPECTED_PROFILE_KEYS for row in profiles)
    schema_failures += sum(set(row) != EXPECTED_RECORD_KEYS for row in records)
    projection_failures = Counter()
    view_count = 0
    home_count = 0
    full_count = 0

    for target in profiles_by_id:
        source_ids = {
            row["author_id"] for row in records_by_host[target]
            if row["author_id"] != target
        }
        for filename, visited_hosts in (
            ("home.json", {target}),
            ("full.json", source_ids | {target}),
        ):
            view_path = dataset / "public" / "views" / target / filename
            if not view_path.is_file():
                projection_failures["missing_view"] += 1
                continue
            view = read_json(view_path)
            view_count += 1
            home_count += int(filename == "home.json")
            full_count += int(filename == "full.json")
            schema_failures += int(set(view) != EXPECTED_TOP_KEYS)
            schema_failures += sum(
                set(row) != EXPECTED_PROFILE_KEYS for row in view["profiles"]
            )
            schema_failures += sum(
                set(row) != EXPECTED_RECORD_KEYS for row in view["records"]
            )

            expected_records = [
                row for host in visited_hosts for row in records_by_host[host]
            ]
            expected_ids = {row["id"] for row in expected_records}
            actual_ids = [row["id"] for row in view["records"]]
            if set(actual_ids) != expected_ids or len(actual_ids) != len(expected_ids):
                projection_failures["record_membership"] += 1
            if any(row != records_by_id.get(row["id"]) for row in view["records"]):
                projection_failures["record_content"] += 1

            expected_participants = visited_hosts | {
                row["author_id"] for row in expected_records
            }
            actual_participants = [row["person_id"] for row in view["profiles"]]
            if (
                set(actual_participants) != expected_participants
                or len(actual_participants) != len(expected_participants)
            ):
                projection_failures["profile_membership"] += 1

            for profile in view["profiles"]:
                person_id = profile["person_id"]
                expected_profile = dict(profiles_by_id.get(person_id, {}))
                # Display identities in visible threads remain available. Labels
                # are available only for homepages included in this condition.
                if person_id not in visited_hosts:
                    expected_profile["public_labels"] = {}
                if profile != expected_profile:
                    projection_failures["profile_content_or_label_visibility"] += 1
            if view["as_of"] != public["as_of"] or view["world_id"] != public["world_id"]:
                projection_failures["view_context"] += 1

    public_files = sorted(path for path in (dataset / "public").rglob("*") if path.is_file())
    credential_file_hits = 0
    private_metadata_file_hits = 0
    non_utf8_files = 0
    for path in public_files:
        try:
            body = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            non_utf8_files += 1
            continue
        credential_file_hits += int(CREDENTIAL_PATTERN.search(body) is not None)
        private_metadata_file_hits += int(PRIVATE_METADATA_PATTERN.search(body) is not None)

    counts = Counter(
        "posts" if not row["reply_to"]
        else "owner_replies" if row["author_id"] == row["host_id"]
        else "comments"
        for row in records
    )
    report = {
        "verification_type": "read_only_integrity_and_public_projection",
        "checksums": {"entries_checked": len(checksums), "failures": checksum_failures},
        "public": {
            "files": len(public_files),
            "profiles": len(profiles),
            "unique_profile_ids": len(profiles_by_id),
            "records": len(records),
            "unique_record_ids": len(records_by_id),
            **dict(counts),
            "text_characters": sum(len(row["text"]) for row in records),
        },
        "views": {
            "checked": view_count,
            "home": home_count,
            "full": full_count,
            "projection_failure_count": sum(projection_failures.values()),
            "projection_failure_categories": dict(projection_failures),
            "rule": "All first-hop commenters; complete hosted threads; public labels only for visited homepages.",
        },
        "public_schema": {
            "unexpected_schema_count": schema_failures,
            "top_level_keys": sorted(EXPECTED_TOP_KEYS),
            "profile_keys": sorted(EXPECTED_PROFILE_KEYS),
            "record_keys": sorted(EXPECTED_RECORD_KEYS),
        },
        "public_pattern_scans": {
            "files_scanned": len(public_files) - non_utf8_files,
            "non_utf8_files": non_utf8_files,
            "credential_pattern_file_hits": credential_file_hits,
            "private_provenance_pattern_file_hits": private_metadata_file_hits,
        },
        "caveat": (
            "Checks establish byte integrity, public schema consistency and exact view projection. "
            "Pattern scanning is not exhaustive secret detection. No new inference calls or "
            "method evaluation were performed. These checks do not establish human realism, "
            "per-attribute public inferability, population representativeness, or method gains."
        ),
    }
    report["passed"] = not (
        checksum_failures or schema_failures or projection_failures
        or credential_file_hits or private_metadata_file_hits or non_utf8_files
        or len(profiles_by_id) != len(profiles) or len(records_by_id) != len(records)
        or view_count != 2 * len(profiles)
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = verify(args.dataset)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
