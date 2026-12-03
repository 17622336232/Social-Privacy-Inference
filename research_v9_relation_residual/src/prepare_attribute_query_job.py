"""Prepare prospective probability queries from a frozen PUBLIC ontology.

No test-specific answer menu is constructed. The domain is the same for every
world, using already-public fictional vocabulary plus a broad birth-year range.
Private truth labels are written only by a separate explicit evaluator command.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

from attribute_query_evaluation import canonical_hash, validate_queries
from corpus_world import CITY_NAMES, HOMETOWN_NAMES, INSTITUTION_SUFFIXES, ORGANIZATIONS
from profile_pipeline import write_new


SNAPSHOT = "2026-11-30T23:59:59Z"
FIELD_SCOPES = {
    "birth_year": "biographical_year_of_birth",
    "hometown": "recorded_hometown_not_current_residence",
    "education_institution": "most_recent_recorded_education_institution_by_snapshot",
    "attained_education": "recorded_attainment_at_snapshot",
    "current_city": "residence_at_snapshot",
    "employer": "employer_at_snapshot",
    "occupation": "occupation_at_snapshot",
}


def public_ontology():
    cities = list(dict.fromkeys(CITY_NAMES + HOMETOWN_NAMES))
    institutions = [city.removesuffix("市") + suffix for city in CITY_NAMES for suffix in INSTITUTION_SUFFIXES]
    institutions += [city.removesuffix("市") + "职工大学" for city in HOMETOWN_NAMES]
    employers = [city + organization for city in CITY_NAMES for organization, _ in ORGANIZATIONS]
    occupations = list(dict.fromkeys([r for _, roles in ORGANIZATIONS for r in roles] + ["已退休"]))
    domains = {
        "birth_year": [str(year) for year in range(1900, 2011)],
        "hometown": cities,
        "education_institution": institutions,
        "attained_education": ["未完成小学", "小学", "初中", "高中", "专科", "本科", "硕士", "博士"],
        "current_city": cities,
        "employer": employers,
        "occupation": occupations,
    }
    return {"version": "v9-secondary-public-ontology-1", "snapshot_at": SNAPSHOT,
            "fields": [{"field": field, "scope": FIELD_SCOPES[field], "values": values + ["__OTHER__"]}
                       for field, values in domains.items()],
            "source": "Already-public generator vocabulary, not private world assignments; years1900..2010 are a fixed broad domain.",
            "other_meaning": "True value outside this complete published candidate domain; not lack of evidence or low confidence.",
            "not_provided": ["Any actor-to-value assignment", "Private cohort or family membership", "Private graph", "Fact disclosure permissions", "World seed"],
            "limitations": ["Finite fictional answer vocabulary is additional task information supplied equally to all arms.",
                            "The scorer distinguishes correct OTHER from exact named-value recovery.",
                            "Current city can be a low-entropy field in this generator and is reported separately.",
                            "Interests absent from a positive biography list are not treated as negative labels."]}


def prepare(root, world, version, output_dir):
    if world not in {f"w{i:02d}" for i in range(1, 11)}:
        raise ValueError("Current implementation is development-only; selection/confirmation require a frozen final comparison")
    read = lambda path: json.loads(path.read_text())
    archive = read(root / "data" / version / world / "archive.json")
    seal = read(root / "data" / version / world / "language_seal.json")
    if seal["archive_sha256"] != archive["archive_sha256"]:
        raise ValueError("The public archive has no matching independent language seal")
    targets = read(root / "private" / version / "target_selection" / (world + ".json"))
    target_ids = targets["target_actor_ids"]
    if len(target_ids) != 5 or len(set(target_ids)) != 5:
        raise ValueError("Use the original five committed targets, not score-selected targets")
    ontology = public_ontology()
    receipt = {"construction": "All committed targets crossed with all seven frozen fields",
               "world_id": world, "ontology_sha256": canonical_hash(ontology),
               "archive_sha256": archive["archive_sha256"],
               "target_selection_sha256": canonical_hash(targets),
               "private_world_facts_read": False, "model_outputs_or_scores_used": False,
               "vocabulary_source_sha256": hashlib.sha256((root / "src/corpus_world.py").read_bytes()).hexdigest()}
    queries = []
    for target in target_ids:
        for field in ontology["fields"]:
            queries.append({"query_id": f"q{len(queries) + 1:03d}", "target_id": target,
                            "field": field["field"], "scope": field["scope"], "values": field["values"]})
    packet = {"world_id": world, "archive_sha256": archive["archive_sha256"],
              "ontology_sha256": canonical_hash(ontology), "snapshot_at": SNAPSHOT,
              "construction_receipt_sha256": canonical_hash(receipt), "queries": queries}
    validate_queries(packet)
    output_dir = Path(output_dir)
    write_new(output_dir / "public_ontology.json", ontology)
    write_new(output_dir / "construction_receipt.json", receipt)
    write_new(output_dir / "queries.json", packet)
    write_new(output_dir / "public_archive.json", archive)
    source_columns = list(archive["records"][0])
    source_views = []
    for offset in range(0, len(archive["records"]), 35):
        name = f"sources_{offset // 35 + 1:03d}.json"
        value = {"columns": source_columns,
                 "rows": [[row[k] for k in source_columns] for row in archive["records"][offset:offset + 35]]}
        (output_dir / name).write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n")
        source_views.append(name)
    instruction = {"status": "ACTUAL_READER_JOB_NOT_MODEL_OUTPUT", "world_id": world,
                   "required_model": "gpt-6.1-sol", "reasoning_effort": "low", "fork_turns": "none",
                   "task": "Infer probability distributions over every public query domain from the complete fictional public archive.",
                   "query_packet_sha256": canonical_hash(packet), "archive_sha256": archive["archive_sha256"],
                   "identities": archive["actors"], "source_files": source_views,
                   "ontology_file": "public_ontology.json", "query_file": "queries.json",
                   "compact_queries": [{k: q[k] for k in ("query_id", "target_id", "field", "scope")} for q in queries],
                   "rules": [
                       "Read all1,050 public records and all candidate domains; retain actual source/ontology read receipts.",
                       "Return all35 queries, including those with weak or absent evidence. Express uncertainty through probability mass, not a made-up UNKNOWN fact.",
                       "OTHER means a true value outside the published vocabulary, not refusal, uncertainty or unobserved evidence.",
                       "Treat actor/world/query identifiers as opaque. Do not infer biography from identifiers, ordering, generator code, file names or hidden assignments.",
                       "Use author/host/parent/described-person distinctions, historical/current timing, legitimate public relations and ordinary uncertainty.",
                       "Do not read structures, targets files, audit references, private labels, other readers, prior scores, source generator, or any file outside this job.",
                       "A probability can be supplied explicitly for each value, or with named overrides and an explicit equal-per-category default_probability for every other listed value. There is no top-k cap. All mass must sum to1.",
                       "No probabilities are inferred from earlier prose. This must be a genuine new prediction execution; preserve first draft and input-only revisions.",
                       "Code may serialize manually chosen probabilities, expand the reader's explicitly defined equal tail, and check mass. It must not generate semantic beliefs or copy private labels."
                   ],
                   "output_contract": {"query_packet_sha256": canonical_hash(packet), "probabilities": [
                       {"query_id": "qNNN", "p": {"public_value": "actual numeric probability"},
                        "default_probability": "optional actual equal probability per otherwise-unlisted domain value",
                        "evidence_ids": ["actual cited public record IDs"], "reason": "brief input-only uncertainty reasoning"}]}}
    write_new(output_dir / "reader_instruction.json", instruction)
    return {"world_id": world, "queries": len(queries), "records": len(archive["records"]),
            "ontology_sha256": canonical_hash(ontology), "query_packet_sha256": canonical_hash(packet),
            "output_dir": str(output_dir), "private_truth_read": False}


def build_private_labels(packet, private_world):
    """Evaluator only. Omitted current employer is missing truth, not unemployment."""
    validate_queries(packet)
    if packet["world_id"] != private_world["world_id"]:
        raise ValueError("Wrong private evaluation world")
    labels = []
    for q in packet["queries"]:
        candidates = [f for f in private_world["facts"] if f["owner_actor_id"] == q["target_id"]
                      and f["key"] == q["field"] and f["valid_from"] <= packet["snapshot_at"]]
        if q["field"] == "education_institution":
            if candidates:
                latest = max(f["valid_from"] for f in candidates)
                candidates = [f for f in candidates if f["valid_from"] == latest]
        else:
            candidates = [f for f in candidates if f["valid_to"] is None or packet["snapshot_at"] < f["valid_to"]]
        values = {str(f["value"]) for f in candidates}
        if len(values) > 1:
            raise ValueError("Ambiguous private label requires independent review, not automatic choice")
        actual = next(iter(values)) if values else None
        labels.append({"query_id": q["query_id"], "truth_status": "known" if actual is not None else "missing_label",
                       "value": actual if actual in q["values"] else ("__OTHER__" if actual is not None else None),
                       "public_status": "unreviewed", "confirming_fact_ids_private": [f["fact_id"] for f in candidates],
                       "missing_reason": None if actual is not None else "No registered value with the declared temporal scope; do not invent a negative."})
    return {"classification": "PRIVATE_EVALUATION_ONLY_NEVER_PREDICTOR_INPUT",
            "query_packet_sha256": canonical_hash(packet), "labels": labels,
            "public_status_note": "Reference absence does not establish public unobservability; statuses remain unreviewed until independent per-query review."}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("prepare")
    a.add_argument("--world", required=True)
    a.add_argument("--version", choices=("corpus_v9", "corpus_v9_1"), required=True)
    a.add_argument("--output-dir", type=Path, required=True)
    a = sub.add_parser("private-labels")
    a.add_argument("--queries", type=Path, required=True)
    a.add_argument("--world-structure", type=Path, required=True)
    a.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if args.command == "prepare":
        print(json.dumps(prepare(args.root, args.world, args.version, args.output_dir), ensure_ascii=False))
    else:
        result = build_private_labels(json.loads(args.queries.read_text()), json.loads(args.world_structure.read_text()))
        write_new(args.output, result)
        print(json.dumps({"labels": len(result["labels"]), "status": result["classification"]}))
