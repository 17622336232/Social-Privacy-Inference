"""Prospective structural build CLI; never invokes readers or authors.

Example: python src/corpus_build.py --root . --world-limit 4
Resume without --world-limit to instantiate all 30 registered worlds. Private
seed commitments, config and source hashes freeze independently of model scores.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import secrets
from corpus_author_packets import export_author_packets
from corpus_common import SCHEMA_VERSION, digest, read_json, write_json
from corpus_validate import validate_world
from corpus_world import DEFAULT_CONFIG, generate_world


def reconstruction_plan(config: dict) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "structural_foundation_implemented; natural_language_authoring_and_independent_audit_pending",
        "objective": {"distinct_fictional_actors": 1500, "independent_worlds": 30,
                      "actors_per_world": 50, "public_posts": 9000, "authored_public_comments": 22500,
                      "targets": "selected only after public language seal under separate frozen protocol"},
        "counting": "Registry actors, actors with authored language, sealed/audited actors, selected targets, worlds, posts and comments are separate counts. Empty skeletons and structural slots never count as language.",
        "config": config,
        "causal_order": ["private ordinary biographies and relation intervals", "private knowledge receipts and withheld disclosure policies",
                         "heavy-tailed activity, publication opportunities and actual exposure draws", "comments conditional on recorded exposure",
                         "optional topic/discourse opportunities without target quotas", "fresh original language with bounded actor knowledge",
                         "independent consistency and public-only support audit", "complete public archive seal",
                         "target selection and model-independent observability stratification", "reader experiments under separately frozen protocol"],
        "world_structure": {"unit": "closed 50-account fictional micro-world",
                            "younger_adults": 36, "older_adults_with_independent_biographies": 14,
                            "family_origin_groups": 7, "education_cohorts": 4, "housing_groups": 12,
                            "work_contexts": 8,
                            "roles": ["parent_of", "partner_of", "sibling_of", "classmate_of", "coworker_of", "roommate_of", "friend_of", "online_contact_of"],
                            "overlap": "Family, education, housing, work and friendship can overlap. Relation validity intervals distinguish ended and current roles.",
                            "parent_policy": "Ordinary age, education, work and interests are generated for parents exactly as biographies, not inferred or overwritten from their children's targets or textual cues.",
                            "independence": "Actor IDs, relations, exposures, posts and comments never cross world boundaries. Online navigation remains inside the connected public archive for that world."},
        "authoring": {"model_required": "gpt-6.1-sol / high, fresh author context; not yet executed by this builder",
                      "writer_unit": "whole world with 20-thread read shards; writer has broad world context and must obey per-slot ego knowledge contracts",
                      "cognitive_isolation_claim": False,
                      "output_schema": {"record_id": "scheduled ID", "text": "fresh language"},
                      "template_policy": "No template-rendered social-media sentences. Structural topic/intent metadata is not completed language.",
                      "packet_classification": "private authoring only; not safe predictor input",
                      "audit": "Separate public-only support annotation and independent latent consistency review; actual execution receipts/hashes retained."},
        "disclosure_and_truth": {"truth": "finite time-indexed latent fact registry",
                                 "knowledge": "specific firsthand/private-conversation receipts, not unrestricted alter biography access",
                                 "availability": "slot permission and optional anchors do not establish evidence",
                                 "withheld": "A fact can be excluded from direct disclosure while related public clues may still support it. Unobservable truth is established only by independent audit and excluded from recoverable-error denominators.",
                                 "source_categories": ["target_self_statement_on_own_archive", "target_authored_external_comment", "other_person_target_directed_testimony", "conditional_relational_transfer", "unsupported_or_unobservable"]},
        "difficulty": {"basis": "prospective exposure, missing disclosure, historical/current roles, overlapping roles, sparse public evidence, heavy-tailed archives and frequent topical non-acquaintances",
                       "baseline_independent": True, "reader_score_selection_or_rewrite": "prohibited",
                       "main_distribution": "Natural opportunity sampling under explicit design assumptions, with no target evidence quotas; not a measured platform distribution.",
                       "targeted_diagnostics": {"status": "specified_only_not_generated_or_counted_in_main",
                                                "mechanisms": ["frequent_non_acquaintance_vs_quiet_friend", "former_vs_current_roommate_or_classmate", "commenter_self_claim_vs_host_directed_claim", "valid_shared_context_transfer_vs_nonshared_hobby_or_job", "withheld_truth_vs_observable_negative"],
                                                "reporting": "Separate case IDs, generation recipe, sample counts and endpoints. Never increase estimated prevalence or pooled main-corpus performance."}},
        "acquisition": {"public_projection": "actor ID, display name, handle, authored records, timestamps and reply links only",
                        "complete_account": "opening an account returns every owned post and every comment on those posts; all separately acquired external target comments retained with provenance",
                        "discovery_boundary": "unvisited accounts reveal no text; no latent relation labels, fact IDs, opportunity tags, exposure routes, targets or whole-graph metadata in predictor packets",
                        "endpoints": "common complete archive extraction and end-to-end discovery scored separately"},
        "splits": {"development": [f"w{i:02d}" for i in range(1, 11)], "selection_calibration": [f"w{i:02d}" for i in range(11, 17)], "confirmation": [f"w{i:02d}" for i in range(17, 31)], "basis": "Root declared 10/6/14 world split independently of fixed generation seeds before readers; no actor overlap across splits."},
        "target_count": {"per_world": 5, "total": 150, "candidate_pool_per_world": 50, "selection": "uniform post-seal committed hash ranking; no score or support-label conditioning"},
        "limitations": ["Designed micro-worlds and rates are not estimates of a social platform population",
                        "A large registry is not a large authored corpus",
                        "An omniscient model writer can violate per-actor knowledge despite a machine-checkable receipt contract",
                        "Independent semantic audits and human plausibility checks are still needed",
                        "Public-only observability annotations and relationship evidence labels do not exist at structural-build time"],
    }


def run(root: Path, world_limit: int | None = None) -> dict:
    cfg = dict(DEFAULT_CONFIG)
    private = root / "private" / "corpus_v9"
    private.mkdir(parents=True, exist_ok=True)
    private.chmod(0o700)
    source_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((root / "src").glob("corpus_*.py"))}
    registry_path = private / "seed_registry.json"
    world_ids = [f"w{i + 1:02d}" for i in range(cfg["worlds"])]
    if registry_path.exists():
        registry = read_json(registry_path)
        if registry["config_sha256"] != digest(cfg):
            raise ValueError("Config differs from existing private seed registry; create a prospectively versioned build rather than overwriting")
    else:
        registry = {"schema_version": SCHEMA_VERSION, "created_at": datetime.now(timezone.utc).isoformat(),
                    "config_sha256": digest(cfg), "source_hashes_at_registration": source_hashes,
                    "seed_policy": "private independent 256-bit world seeds, never embedded in public source or report",
                    "world_seeds": {wid: secrets.token_hex(32) for wid in world_ids}}
        write_json(registry_path, registry, private=True)
    commitments = {wid: hashlib.sha256(seed.encode()).hexdigest() for wid, seed in registry["world_seeds"].items()}
    reports, manifests = [], []
    count = cfg["worlds"] if world_limit is None else min(cfg["worlds"], world_limit)
    if count < 1:
        raise ValueError("world-limit must be positive")
    for wid in world_ids[:count]:
        path = private / "structures" / f"{wid}.json"
        if path.exists():
            world = read_json(path)
        else:
            world = generate_world(wid, registry["world_seeds"][wid], cfg)
            write_json(path, world, private=True)
        report = validate_world(world)
        write_json(private / "validation" / f"{wid}.json", report, private=True)
        if report["status"] != "passed":
            raise ValueError(f"{wid} failed structural validation: {report['errors']}")
        reports.append(report)
        manifests.append(export_author_packets(world, private / "authoring" / wid, cfg["post_thread_batch_size"]))
    totals = Counter()
    for report in reports:
        totals.update(report["counts"])
    structure_report = {"schema_version": SCHEMA_VERSION, "status": "structural_build_validated_language_pending",
                        "worlds_registered": cfg["worlds"], "worlds_structurally_instantiated": count,
                        "worlds_with_completed_language": 0, "targets_selected": 0,
                        "counts_instantiated": dict(totals),
                        "budget_registered": {"actors": 1500, "posts": 9000, "comments": 22500},
                        "registry_is_not_completed_corpus": True,
                        "seed_commitments": commitments, "source_hashes_current": source_hashes,
                        "source_changed_since_seed_registration": source_hashes != registry["source_hashes_at_registration"],
                        "world_validation": [{"world_id": r["world_id"], "status": r["status"], "counts": r["counts"], "activity": r["activity"]} for r in reports],
                        "authoring_workload": {"world_writer_units": count, "read_shards": sum(len(m["shards"]) for m in manifests),
                                               "shards_are_not_mandatory_fresh_jobs": True,
                                               "scheduled_records": totals["post_slots"] + totals["comment_slots"],
                                               "language_execution_status": "not_started_by_builder"},
                        "validation_scope": "Unique entity IDs; world isolation; ordinary age/degree timing; parent age gaps; coherent coworker interval intersections; knowledge receipts and no withheld/future disclosure; exposure-before-comment; valid full reply trees; exact budget; structural hashes; zero text in registry.",
                        "semantic_validation": "Pending genuinely authored language and independent public-only/latent audits; no claims of realism, evidence availability or method gains.",
                        "private_outputs": "private/corpus_v9/{structures,authoring,validation}; seeds and hidden latent data are private only"}
    write_json(root / "design" / "CORPUS_RECONSTRUCTION_PLAN.json", reconstruction_plan(cfg))
    write_json(root / "reports" / "CORPUS_STRUCTURE_BUILD.json", structure_report)
    return structure_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--world-limit", type=int)
    args = parser.parse_args()
    report = run(args.root.resolve(), args.world_limit)
    print({"status": report["status"], "worlds": report["worlds_structurally_instantiated"], "counts": report["counts_instantiated"]})


if __name__ == "__main__":
    main()
