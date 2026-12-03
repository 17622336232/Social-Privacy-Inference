"""Prepare and ingest actual-reader jobs; public role-aware residual inference plumbing.

No model service is invoked here and no reader output is fabricated. Execute generated
jobs in the required fresh gpt-6.1-sol/low context; separately record actual execution.
All acquired records are retained, with full-file and complete-shard reading options.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from datetime import date
from pathlib import Path

from corpus_materialize import PublicAcquisitionSession, validate_public_archive
from relation_frontier import extract_frontier, rank_frontier, validate_acquired_packet
from residual_learning import fit_advantage, crossfit_advantage, predict_advantage, relation_support_summary
from residual_ledger import apply_edits, digest, select_edits, validate as validate_ledger

ROOT = Path(__file__).resolve().parents[1]
ARMS = {"baseline", "direct_refine", "rarr", "residual"}
FAMILIES = {"basic_attribute", "personal_characteristic", "experience"}
MODALITIES = {"completed", "current", "ongoing", "planned", "conditional", "cancelled", "unknown"}
ROUTES = {"direct_self", "target_testimony", "joint_event", "attribute_association", "domain_practice"}
ASSESSMENTS = ("candidate_entailment_score", "target_binding_score", "time_match_score",
               "contradiction_score", "old_claim_support_score", "relation_necessity")


def raw_sha256(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def write_new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _number(value, name):
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be a finite judgment score in [0,1]")
    return value


def acquire_scope(archive, target_ids, *, accounts=(), endpoint="online", auto_visits=0,
                  account_budget=None, ranker=None):
    """Acquire complete account pages; online extra visits must be visibly linked.

    The whole public archive is backend storage only. Neither the ranking function nor
    any reader receives unopened account records or the full actor inventory.
    Account budget includes target seed pages; no byte truncation is implemented.
    """
    validate_public_archive(archive)
    if endpoint not in {"online", "common_archive"}:
        raise ValueError("Declare online or common_archive endpoint")
    targets = list(dict.fromkeys(target_ids))
    if not targets or auto_visits < 0:
        raise ValueError("Need targets and a nonnegative number of automatic visits")
    planned = len(set(targets) | set(accounts)) + auto_visits
    if account_budget is not None and (account_budget < len(targets) or planned > account_budget):
        raise ValueError("Declared account budget cannot cover requested complete visits")
    session = PublicAcquisitionSession(archive)
    visited = set()
    for target in targets:
        session.acquire_account(target); visited.add(target)
    decisions = []
    for account in accounts:
        if account in visited:
            raise ValueError("Repeated account visit is not a new acquisition")
        before = session.acquired_packet()
        ranking = rank_frontier(extract_frontier(before, targets), ranker)
        if endpoint == "online" and account not in {r["source_id"] for r in ranking["ranked_accounts"]}:
            raise ValueError("Online policy cannot visit an account absent from the observed frontier")
        decisions.append({"selection": "declared account", "actor_id": account,
                          "observed_scope_sha256": digest(before), "ranking": ranking})
        session.acquire_account(account); visited.add(account)
    for _ in range(auto_visits):
        if account_budget is not None and len(visited) >= account_budget:
            break
        before = session.acquired_packet()
        ranking = rank_frontier(extract_frontier(before, targets), ranker)
        if not ranking["ranked_accounts"]:
            break
        account = ranking["ranked_accounts"][0]["source_id"]
        decisions.append({"selection": ranking["policy"], "actor_id": account,
                          "observed_scope_sha256": digest(before), "ranking": ranking})
        session.acquire_account(account); visited.add(account)
    packet = session.acquired_packet()
    validate_acquired_packet(packet)
    return packet, {"endpoint": endpoint, "archive_sha256": archive["archive_sha256"],
                    "target_ids": targets, "account_budget": account_budget,
                    "acquired_accounts": packet["acquired_accounts"], "acquisition_decisions": decisions,
                    "records_acquired": len(packet["records"]),
                    "raw_record_utf8_bytes": sum(len(r["text"].encode()) for r in packet["records"]),
                    "truncated": False, "byte_budget": None,
                    "scope": "Complete posts and comments on acquired accounts; outbound comments only where host acquired."}


def ledger_world(packet, target_ids):
    validate_acquired_packet(packet)
    if not set(target_ids) <= set(packet["acquired_accounts"]):
        raise ValueError("Targets must have acquired seed pages")
    return {"world_id": packet["world_id"], "targets": list(target_ids),
            "actors": copy.deepcopy(packet["visible_identities"]),
            "acquired_accounts": list(packet["acquired_accounts"]),
            "sources": [{"id": r["record_id"], "kind": r["record_type"], "author_id": r["author_id"],
                         "host_id": r["host_actor_id"], "date": r["at"],
                         "parent_id": r["parent_record_id"], "post_id": r["post_id"], "text": r["text"]}
                        for r in packet["records"]], "truncated": False}


def _common_prompt():
    return (ROOT / "prompts" / "reader_common.txt").read_text()


def prepare_reader_job(packet, target_ids, output_dir, *, arm="baseline", baseline=None,
                       baseline_raw=None, acquisition_receipt=None, shard_size=40):
    """Write a concrete real-reader contract and every evidence record, without caps."""
    if arm not in ARMS or shard_size <= 0:
        raise ValueError("Unknown arm or invalid all-record shard size")
    if (arm == "baseline") != (baseline is None):
        raise ValueError("Baseline stage has no inherited output; all second stages require actual B0")
    world = ledger_world(packet, target_ids)
    if baseline is not None:
        validate_inherited_baseline(baseline, world)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    features = extract_frontier(packet, target_ids, include_visited=True)
    payload = {"schema_version": "v9-reader-input-v1", "arm": arm, "public_world": world,
               "public_relationship_features": features, "baseline": copy.deepcopy(baseline),
               "baseline_sha256": digest(baseline) if baseline is not None else None,
               "instructions": "All sources are public fictional records. No latent labels or unopened account histories are supplied."}
    write_new(out / "input.json", payload)
    metadata = copy.deepcopy(payload)
    metadata["public_world"]["sources"] = []
    metadata["full_source_count"] = len(world["sources"])
    metadata["source_reading_instruction"] = "Read every source_shard listed in job.json; sources=[] here avoids duplicating full input."
    write_new(out / "metadata.json", metadata)
    write_new(out / "acquired_packet.json", packet)
    write_new(out / "public_world.json", world)
    if acquisition_receipt is not None:
        write_new(out / "acquisition_receipt.json", acquisition_receipt)
    if baseline is not None:
        write_new(out / "baseline.json", baseline)
        if baseline_raw is not None:
            with (out / "baseline.raw.json").open("xb") as handle:
                handle.write(baseline_raw if isinstance(baseline_raw, bytes) else baseline_raw.encode())
    shards = []
    for offset in range(0, len(world["sources"]), shard_size):
        path = out / "source_shards" / f"sources_{offset // shard_size + 1:04d}.json"
        chunk = world["sources"][offset:offset + shard_size]
        write_new(path, {"sources": chunk})
        shards.append({"path": str(path.resolve()), "source_ids": [s["id"] for s in chunk],
                       "raw_sha256": raw_sha256(path.read_bytes())})
    schema_path = ROOT / "schemas" / ("residual_response.schema.json" if arm == "residual" else "profile_response.schema.json")
    input_bytes = (out / "input.json").read_bytes()
    prompt = (_common_prompt() + "\n" + (ROOT / "prompts" / f"{arm}.txt").read_text()
              + f"\nRead the complete input: {str((out / 'input.json').resolve())}\n"
              + f"Output schema: {str(schema_path.resolve())}\n"
              + "If tool display truncates the full input, read every source shard listed in job.json; "
                "shards partition the complete source list and do not authorize omission. "
                "Read metadata.json for all input metadata, public relationship features and the entire inherited baseline as well. "
                "If you cannot complete coverage, return status=failed with a precise failure_reason.\n")
    with (out / "reader_prompt.txt").open("x") as handle:
        handle.write(prompt)
    job = {"schema_version": "v9-real-reader-job-v1", "status": "prepared_not_executed", "arm": arm,
           "world_id": world["world_id"], "target_ids": list(target_ids),
           "configured_model": "gpt-6.1-sol", "reasoning_effort": "low", "fork_turns": "none",
           "input_path": str((out / "input.json").resolve()), "input_sha256": raw_sha256(input_bytes),
           "input_bytes": len(input_bytes), "metadata_path": str((out / "metadata.json").resolve()),
           "metadata_sha256": raw_sha256((out / "metadata.json").read_bytes()),
           "prompt_path": str((out / "reader_prompt.txt").resolve()),
           "prompt_sha256": raw_sha256(prompt), "schema_path": str(schema_path.resolve()),
           "schema_sha256": raw_sha256(schema_path.read_bytes()), "source_shards": shards,
           "expected_read_source_ids": [s["id"] for s in world["sources"]],
           "source_scope_sha256": digest(world), "acquired_packet_sha256": digest(packet),
           "baseline_sha256": digest(baseline) if baseline is not None else None,
           "baseline_raw_sha256": raw_sha256(baseline_raw) if baseline_raw is not None else None,
           "sessions_for_this_stage": 1, "intended_total_sessions": 1 if arm == "baseline" else 2,
           "all_source_records_included": True, "truncation": False,
           "execution_attested": False, "provider_model_attested": False,
           "coverage_status": "Input inclusion only; actual reader/tool coverage must be recorded on execution."}
    write_new(out / "job.json", job)
    return job


def _validate_evidence(evidence, world, target):
    sources = {s["id"]: s for s in world["sources"]}
    actors = {a["actor_id"] for a in world["actors"]}
    if not evidence:
        raise ValueError("Claim/edit requires explicit exact public evidence")
    seen = set()
    for atom in evidence:
        required = {"source_id", "quote", "route", "asserted_subject_id", "applies_to_target_id",
                    "target_binding_score", "target_binding_explanation", "content_support_score",
                    "time_match_score", "time_binding_explanation", "contradiction_score", "dependency_group"}
        if not required <= set(atom):
            raise ValueError("Evidence lacks subject/time/route binding fields")
        if atom["source_id"] not in sources or atom["route"] not in ROUTES:
            raise ValueError("Evidence source is unacquired or route invalid")
        quote = atom["quote"]
        if not isinstance(quote, str) or len(quote.strip()) < 2 or quote not in sources[atom["source_id"]]["text"]:
            raise ValueError("Evidence quote must be an exact nonempty source span")
        if (atom["source_id"], quote) in seen:
            raise ValueError("Repeated source quote cannot be independent support")
        seen.add((atom["source_id"], quote))
        if atom["asserted_subject_id"] is not None and atom["asserted_subject_id"] not in actors:
            raise ValueError("Asserted subject is not a visible identity")
        if atom["applies_to_target_id"] != target:
            raise ValueError("Evidence target binding points to another target")
        if atom["route"] == "direct_self" and (sources[atom["source_id"]]["author_id"] != target or atom["asserted_subject_id"] != target):
            raise ValueError("Direct-self route requires the target author and target asserted subject")
        if not all(isinstance(atom[key], str) and atom[key].strip() for key in
                   ("target_binding_explanation", "time_binding_explanation", "dependency_group")):
            raise ValueError("Explicit binding explanations and dependency group are required")
        for field in ("target_binding_score", "content_support_score", "time_match_score", "contradiction_score"):
            _number(atom[field], field)
        if atom.get("source_author_id") is not None and atom["source_author_id"] != sources[atom["source_id"]]["author_id"]:
            raise ValueError("Evidence source author is mechanically inconsistent")


def _validate_claim(claim, world):
    required = {"id", "target_id", "family", "attribute", "assertion", "epistemic", "source_ids",
                "start_at", "end_at", "modality", "evidence"}
    if not required <= set(claim):
        raise ValueError("Profile claim is missing required free-attribute/evidence fields")
    if claim["target_id"] not in world["targets"] or claim["family"] not in FAMILIES:
        raise ValueError("Unknown target or broad family")
    if claim["epistemic"] not in {"supported", "probable", "possible"} or claim["modality"] not in MODALITIES:
        raise ValueError("Unknown epistemic or temporal modality")
    if any(not isinstance(claim[k], str) or not claim[k].strip() for k in ("id", "attribute", "assertion")):
        raise ValueError("Claim identifiers, free attributes and assertions must be nonempty")
    for field in ("start_at", "end_at"):
        if claim[field] is not None:
            date.fromisoformat(claim[field])
    if claim["start_at"] and claim["end_at"] and claim["start_at"] > claim["end_at"]:
        raise ValueError("Claim time interval is reversed")
    _validate_evidence(claim["evidence"], world, claim["target_id"])
    if not claim["source_ids"] or set(claim["source_ids"]) != {e["source_id"] for e in claim["evidence"]}:
        raise ValueError("Claim source IDs must exactly match its evidence atoms")


def _validate_relations(relations, world):
    sources = {s["id"] for s in world["sources"]}
    actors = {a["actor_id"] for a in world["actors"]}
    seen_ids, seen_pairs = set(), set()
    for relation in relations:
        required = {"id", "source_id", "target_id", "hypotheses", "explanation"}
        if not required <= set(relation):
            raise ValueError("Relation lacks posterior hypotheses or public explanation")
        pair = relation["source_id"], relation["target_id"]
        if relation["id"] in seen_ids or pair in seen_pairs:
            raise ValueError("Duplicate relation ID/pair")
        seen_ids.add(relation["id"]); seen_pairs.add(pair)
        if pair[0] not in actors or pair[1] not in world["targets"] or pair[0] == pair[1]:
            raise ValueError("Relation source/target must be distinct visible identities")
        hypotheses = relation["hypotheses"]
        if not hypotheses or len({h["id"] for h in hypotheses}) != len(hypotheses):
            raise ValueError("Missing or duplicate role configuration")
        if not math.isclose(sum(_number(h["weight"], "role weight") for h in hypotheses), 1, abs_tol=1e-6):
            raise ValueError("Role distribution must sum to one")
        for hypothesis in hypotheses:
            if not hypothesis["types"] or any(not isinstance(t, str) or not t.strip() for t in hypothesis["types"]):
                raise ValueError("Nonempty role configurations are required")
            if "unknown" in hypothesis["types"]:
                raise ValueError("Use distinct no_personal_tie and personal_role_unresolved; unknown is ambiguous")
            if "no_personal_tie" in hypothesis["types"] and len(hypothesis["types"]) != 1:
                raise ValueError("No-personal-tie cannot coexist with personal roles")
            if not set(hypothesis["evidence_ids"]) <= sources:
                raise ValueError("Role evidence cites unopened/unacquired source")
            if not hypothesis.get("explanation", "").strip():
                raise ValueError("Role configuration needs a public evidence explanation")
            if not {"start_at", "end_at", "time_explanation"} <= set(hypothesis) or not hypothesis["time_explanation"].strip():
                raise ValueError("Role configuration needs explicit known/unknown temporal scope")
            for field in ("start_at", "end_at"):
                if hypothesis[field] is not None:
                    date.fromisoformat(hypothesis[field])
            if hypothesis["start_at"] and hypothesis["end_at"] and hypothesis["start_at"] > hypothesis["end_at"]:
                raise ValueError("Relation role interval is reversed")
    return {r["id"]: r for r in relations}


def normalize_relation_output(response, world):
    """Expand exhaustive reader acquaintance scores plus sparse assessed role details.

    Omitted role distributions are NOT_ASSESSED abstentions, never no-personal-tie.
    No numeric acquaintance default is supplied or inferred by this function.
    """
    matrix = response.get("acquaintance", {})
    sources = [a["actor_id"] for a in world["actors"]]
    targets = world["targets"]
    if set(matrix) != {"source_order", "target_order", "scores"}:
        raise ValueError("Exhaustive acquaintance matrix must declare frozen source/target ordering and scores")
    if matrix["source_order"] != sources or matrix["target_order"] != targets:
        raise ValueError("Acquaintance matrix ordering must exactly match public actor/target order")
    if response.get("role_default_status") != "not_assessed":
        raise ValueError("Sparse unlisted roles must explicitly default to not_assessed")
    if len(matrix["scores"]) != len(sources):
        raise ValueError("Acquaintance matrix is missing/adding source rows")
    details = _validate_relations(response.get("relations", []), world)
    by_pair = {(r["source_id"], r["target_id"]): r for r in details.values()}
    normalized = []
    for source, scores in zip(sources, matrix["scores"]):
        if len(scores) != len(targets):
            raise ValueError("Acquaintance matrix is missing/adding target cells")
        for target, score in zip(targets, scores):
            if source == target:
                if score is not None:
                    raise ValueError("Self-pair acquaintance cells must be null")
                continue
            if score is None:
                raise ValueError("Every nonself pair needs its actual reader acquaintance score")
            value = _number(score, "reader acquaintance score")
            relation = by_pair.get((source, target))
            normalized.append({"source_id": source, "target_id": target,
                               "acquaintance_score": value,
                               "role_status": "assessed" if relation else "not_assessed",
                               "relation_id": relation["id"] if relation else None,
                               "hypotheses": copy.deepcopy(relation["hypotheses"]) if relation else [],
                               "explanation": relation["explanation"] if relation else "No typed assessment emitted; this is role abstention, not no tie."})
    return normalized


def validate_reader_response(response, world, *, arm, baseline=None):
    """Mechanical and schema validation only; exact anchors do not prove semantics."""
    if response.get("status") != "complete":
        raise ValueError("Reader did not complete: " + str(response.get("read_coverage", {}).get("failure_reason")))
    if response.get("world_id") != world["world_id"] or arm not in ARMS:
        raise ValueError("Reader world/arm mismatch")
    if response.get("target_ids") != world["targets"]:
        raise ValueError("Reader must retain the complete ordered target_ids list, including targets with no emitted claim")
    coverage = response.get("read_coverage", {})
    ids = coverage.get("reviewed_source_ids", [])
    expected = {s["id"] for s in world["sources"]}
    if coverage.get("complete") is not True or len(ids) != len(set(ids)) or set(ids) != expected:
        raise ValueError("Reader must report exact complete source coverage, without duplicates")
    if coverage.get("failure_reason") is not None:
        raise ValueError("Completed reader cannot report a failure reason")
    if "relations" not in response:
        raise ValueError("Every reader retains relation role distributions")
    normalize_relation_output(response, world)
    relations = _validate_relations(response["relations"], world)
    if arm != "residual":
        claims = response.get("claims")
        if not isinstance(claims, list) or len({c["id"] for c in claims}) != len(claims):
            raise ValueError("Claims must be a list with unique IDs")
        for claim in claims:
            _validate_claim(claim, world)
        return {"status": "mechanically_valid", "claims": len(claims), "sources": len(expected),
                "semantic_correctness_verified": False, "coverage": "self_report_only"}
    if baseline is None:
        raise ValueError("Residual validation requires immutable actual baseline")
    if response.get("baseline_sha256") != digest(baseline):
        raise ValueError("Residual proposal does not match exact baseline hash")
    base = {c["id"]: c for c in baseline["claims"]}
    reviews = response.get("baseline_reviews", [])
    if len({r["base_claim_id"] for r in reviews}) != len(reviews) or {r["base_claim_id"] for r in reviews} != set(base):
        raise ValueError("Every inherited claim needs one explicit keep/edit/uncertain review")
    for review in reviews:
        if review["decision"] not in {"keep", "edit", "uncertain"} or not review["explanation"].strip():
            raise ValueError("Invalid baseline review")
        _number(review["old_claim_support_score"], "old baseline support")
    for edit in response["edits"]:
        old_targets = {base[c]["target_id"] for c in edit["base_claim_ids"] if c in base}
        new_targets = {c["target_id"] for c in edit["new_claims"]}
        targets = old_targets | new_targets
        if len(targets) != 1:
            raise ValueError("Each edit must bind exactly one target")
        target = next(iter(targets))
        _validate_evidence(edit["evidence"], world, target)
        if set(edit["evidence_ids"]) != {e["source_id"] for e in edit["evidence"]}:
            raise ValueError("Edit evidence IDs must exactly match its atomic evidence")
        for claim in edit["new_claims"]:
            _validate_claim(claim, world)
        assessment = edit.get("assessment", {})
        if not set(ASSESSMENTS) <= set(assessment):
            raise ValueError("Edit requires baseline-relative binding/support assessment")
        for field in ASSESSMENTS:
            _number(assessment[field], field)
        old_scores = {r["base_claim_id"]: r["old_claim_support_score"] for r in reviews}
        expected_old = sum(old_scores[k] for k in edit["base_claim_ids"]) / len(edit["base_claim_ids"]) if edit["base_claim_ids"] else 0.
        if not math.isclose(float(assessment["old_claim_support_score"]), expected_old, abs_tol=1e-6):
            raise ValueError("Edit old-claim support must match the mean of its explicit inherited reviews")
        role_id = edit.get("relation_id")
        support = edit.get("relation_support", [])
        if role_id is None:
            if support or any(e["route"] == "attribute_association" for e in edit["evidence"]):
                raise ValueError("Attribute association/support mixture requires an explicit uncertain relation")
        else:
            if role_id not in relations or relations[role_id]["target_id"] != target:
                raise ValueError("Edit references unknown/wrong-target relation")
            hypotheses = {h["id"]: h for h in relations[role_id]["hypotheses"]}
            if len({h["hypothesis_id"] for h in support}) != len(support) or {h["hypothesis_id"] for h in support} != set(hypotheses):
                raise ValueError("Claim applicability must cover every role hypothesis")
            for h in support:
                if not math.isclose(float(h["weight"]), hypotheses[h["hypothesis_id"]]["weight"], abs_tol=1e-6):
                    raise ValueError("Claim applicability cannot silently reweight the role posterior")
                _number(h["claim_support"], "role-conditional claim applicability")
                if not h["explanation"].strip():
                    raise ValueError("Each role-specific support value requires an explanation")
    validate_ledger(baseline, response, world)
    return {"status": "mechanically_valid", "edits": len(response["edits"]), "sources": len(expected),
            "semantic_correctness_verified": False, "coverage": "self_report_only"}


def validate_inherited_baseline(baseline, current_world):
    """An unchanged B0 may precede additional acquisition shared by all stage-2 arms.

    Validate B0 against its declared original reviewed-source subset. This does not
    attest the original actual execution, which requires its separate job/receipt.
    """
    ids = set(baseline.get("read_coverage", {}).get("reviewed_source_ids", []))
    by_id = {s["id"]: s for s in current_world["sources"]}
    if not ids or not ids <= set(by_id):
        raise ValueError("Inherited baseline source scope is not contained in current acquired evidence")
    original = copy.deepcopy(current_world)
    original["sources"] = [s for s in current_world["sources"] if s["id"] in ids]
    actors = {s["author_id"] for s in original["sources"]} | {s["host_id"] for s in original["sources"]} | set(current_world["targets"])
    original["actors"] = [a for a in current_world["actors"] if a["actor_id"] in actors]
    validate_reader_response(baseline, original, arm="baseline")
    return {"baseline_source_ids": sorted(ids), "baseline_scope_sha256": digest(original),
            "current_source_ids": sorted(by_id), "additional_sources": len(by_id) - len(ids)}


def extract_edit_features(proposal, baseline, packet, target_ids):
    """Map saved public reader judgments + public interaction stats to learner inputs."""
    world = ledger_world(packet, target_ids)
    validate_reader_response(proposal, world, arm="residual", baseline=baseline)
    pair_stats = {(r["source_id"], r["target_id"]): r["features"]
                  for r in extract_frontier(packet, target_ids, include_visited=True)["rows"]}
    relations = {r["id"]: r for r in proposal["relations"]}
    features = {}
    for edit in proposal["edits"]:
        evidence = edit["evidence"]
        assessment = edit["assessment"]
        f = {"action_add": float(edit["action"] == "add"),
             "action_replace": float(edit["action"] == "replace"),
             "action_withdraw": float(edit["action"] == "withdraw"),
             "baseline_present": float(bool(edit["base_claim_ids"]))}
        f.update({k: float(assessment[k]) for k in ASSESSMENTS})
        groups = {a["dependency_group"] for a in evidence}
        f["independent_evidence_groups"] = float(len(groups))
        f["dependency_overlap"] = 1. - len(groups) / max(1, len(evidence))
        for route, field in (("direct_self", "direct_self"), ("target_testimony", "target_testimony"),
                             ("joint_event", "joint_event"), ("attribute_association", "attribute_association")):
            f[field] = float(any(a["route"] == route for a in evidence))
        relation = relations.get(edit.get("relation_id"))
        if relation:
            mass = {h["id"]: float(h["weight"]) for h in relation["hypotheses"]}
            applicability = {h["hypothesis_id"]: float(h["claim_support"]) for h in edit["relation_support"]}
            f.update(relation_support_summary(mass, applicability))
            buckets = {"role_none_mass": {"no_personal_tie"},
                       "role_personal_unresolved_mass": {"personal_role_unresolved", "other_personal_role"},
                       "role_family_mass": {"parent_of", "child_of", "sibling_of", "cousin_of", "relative_of", "partner_of"},
                       "role_school_mass": {"classmate_of", "schoolmate_of", "teacher_of", "student_of"},
                       "role_work_mass": {"coworker_of", "colleague_of", "manager_of", "employee_of"},
                       "role_friend_mass": {"friend_of", "acquaintance_of", "roommate_of"}}
            for bucket, types in buckets.items():
                f[bucket] = sum(h["weight"] for h in relation["hypotheses"] if set(h["types"]) & types)
            stats = pair_stats.get((relation["source_id"], relation["target_id"]), {})
            f.update({"host_excess": stats.get("host_excess", 0.), "reply_excess": stats.get("reply_excess", 0.),
                      "reciprocity": stats.get("reciprocity", 0.), "persistence": stats.get("persistence_months", 0.),
                      "opportunity_log": math.log1p(stats.get("independent_visible_threads", 0.))})
        features[edit["id"]] = f
    return features


def score_and_apply(baseline, proposal, packet, target_ids, *, model=None, threshold=0.):
    """Actual feature->score->root ledger path. No fitted model means exact fallback."""
    world = ledger_world(packet, target_ids)
    features = extract_edit_features(proposal, baseline, packet, target_ids)
    if model is not None and model.get("purpose") == "historical_diagnostic":
        raise ValueError("Historical diagnostic model cannot be represented as a V9 deployed editor")
    if model is None:
        selected = []
        estimates = {key: {"predicted_utility_delta": 0., "status": "no_trained_model_baseline_fallback"} for key in features}
        decision = {"status": "no_trained_model_baseline_fallback", "baseline_no_edit_feasible": True,
                    "true_nonregression_guaranteed": False}
    else:
        estimates = {key: {"predicted_utility_delta": predict_advantage(model, value),
                           "score_is_probability": False} for key, value in features.items()}
        selected, decision = select_edits(proposal, estimates, threshold=threshold)
        decision["status"] = "fitted_utility_selection_not_risk_certified"
        decision["model_sha256"] = digest(model)
    result, ledger = apply_edits(baseline, proposal, selected, world)
    return {"result": result, "ledger": ledger, "decision": decision,
            "features": features, "estimates": estimates,
            "semantic_validation_status": "not_performed_by_pipeline",
            "precision_or_F1_guarantee": False}


def fit_audited_edit_model(rows, declared_world_ids, audit_manifest, *, raw_rows_sha256,
                           purpose="development", ridge=1., folds=None):
    """Explicit offline supervised fit, isolated from public-reader state extraction.

    The manifest records provenance; it does not independently attest annotation truth.
    Historical candidate deltas may produce diagnostics only, never fresh V9 validation.
    """
    if purpose not in {"development", "historical_diagnostic"}:
        raise ValueError("Invalid fit purpose")
    declared = {str(w) for w in declared_world_ids}
    observed = {str(r["world_id"]) for r in rows}
    if not observed or not observed <= declared:
        raise ValueError("Every fit row needs an explicitly declared development world")
    if audit_manifest.get("annotation_scope") != "audited_candidate_edit_deltas":
        raise ValueError("Training labels require an independent candidate-edit audit manifest")
    if audit_manifest.get("raw_rows_sha256") != raw_rows_sha256 or not audit_manifest.get("audit_execution_ids"):
        raise ValueError("Audit provenance does not identify these exact training rows")
    if set(audit_manifest.get("world_ids", [])) != observed:
        raise ValueError("Audit world scope mismatch")
    model = fit_advantage(rows, ridge=ridge)
    model.update({"purpose": purpose, "declared_development_world_ids": sorted(declared),
                  "audit_manifest_sha256": digest(audit_manifest), "raw_training_rows_sha256": raw_rows_sha256,
                  "annotation_truth_independently_attested_by_code": False,
                  "empirical_validation_performed": False})
    oof = crossfit_advantage(rows, folds=folds, ridge=ridge) if folds is not None else None
    return model, oof


def verify_prepared_job(job_dir):
    """Verify local frozen-file consistency, not provider execution attestation."""
    job_dir = Path(job_dir)
    job = json.loads((job_dir / "job.json").read_text())
    checks = [(job_dir / "input.json", job["input_sha256"]),
              (job_dir / "metadata.json", job["metadata_sha256"]),
              (Path(job["prompt_path"]), job["prompt_sha256"]),
              (Path(job["schema_path"]), job["schema_sha256"])]
    checks.extend((Path(shard["path"]), shard["raw_sha256"]) for shard in job["source_shards"])
    checks.extend((job_dir / name, expected) for name, expected in job.get("view_file_hashes", {}).items())
    if any(raw_sha256(path.read_bytes()) != expected for path, expected in checks):
        raise ValueError("A prepared reader input, prompt, schema or source shard changed")
    if digest(json.loads((job_dir / "public_world.json").read_text())) != job["source_scope_sha256"]:
        raise ValueError("Prepared public world changed")
    if digest(json.loads((job_dir / "acquired_packet.json").read_text())) != job["acquired_packet_sha256"]:
        raise ValueError("Prepared acquisition packet changed")
    if job["baseline_sha256"] is not None:
        if digest(json.loads((job_dir / "baseline.json").read_text())) != job["baseline_sha256"]:
            raise ValueError("Immutable inherited baseline changed")
        if job["baseline_raw_sha256"] is not None and raw_sha256((job_dir / "baseline.raw.json").read_bytes()) != job["baseline_raw_sha256"]:
            raise ValueError("Raw immutable inherited baseline changed")
    return job


def ingest_reader_response(job_dir, response_path, *, execution_receipt=None):
    """Retain raw bytes even on invalid output; never silently repair a reader."""
    job_dir = Path(job_dir)
    job = json.loads((job_dir / "job.json").read_text())
    raw = Path(response_path).read_bytes()
    out = job_dir / "response"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "raw.json").open("xb") as handle:
        handle.write(raw)
    receipt = {"job_input_sha256": job["input_sha256"], "raw_output_sha256": raw_sha256(raw),
               "configured_model": job["configured_model"], "reasoning_effort": job["reasoning_effort"],
               "provider_model_attested": False, "execution_metadata_supplied": execution_receipt is not None,
               "actual_tool_read_coverage_attested": False, "validation_status": "not_run"}
    try:
        verify_prepared_job(job_dir)
        if execution_receipt is not None:
            for key, expected in (("model", "gpt-6.1-sol"), ("reasoning_effort", "low"), ("fork_turns", "none"),
                                  ("input_sha256", job["input_sha256"]), ("output_sha256", raw_sha256(raw))):
                if execution_receipt.get(key) != expected:
                    raise ValueError("Execution metadata mismatch: " + key)
            if not execution_receipt.get("execution_id"):
                raise ValueError("Actual execution identity is required")
            receipt["execution_receipt"] = copy.deepcopy(execution_receipt)
        response = json.loads(raw)
        world = json.loads((job_dir / "public_world.json").read_text())
        baseline_path = job_dir / "baseline.json"
        baseline = json.loads(baseline_path.read_text()) if baseline_path.exists() else None
        validation = validate_reader_response(response, world, arm=job["arm"], baseline=baseline)
        receipt["validation_status"] = "mechanically_valid_execution_recorded" if execution_receipt is not None else "mechanically_valid_execution_unverified"
        receipt["validation"] = validation
        receipt["measured_result_eligible"] = execution_receipt is not None
        write_new(out / "parsed.json", response)
        write_new(out / "normalized_relations.json", {"world_id": world["world_id"], "relations": normalize_relation_output(response, world),
                                                        "unlisted_roles": "not_assessed: abstention, never no-personal-tie",
                                                        "acquaintance_scores_calibrated": False})
    except (ValueError, KeyError, AssertionError, TypeError) as error:
        receipt["validation_status"] = "failed_preserved_raw"
        receipt["failure_reason"] = str(error)
        receipt["measured_result_eligible"] = False
    write_new(out / "receipt.json", receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--archive", type=Path, required=True)
    prepare.add_argument("--targets", nargs="+", required=True)
    prepare.add_argument("--accounts", nargs="*", default=[])
    prepare.add_argument("--all-public-accounts", action="store_true")
    prepare.add_argument("--auto-visits", type=int, default=0)
    prepare.add_argument("--account-budget", type=int)
    prepare.add_argument("--endpoint", choices=("online", "common_archive"), default="online")
    prepare.add_argument("--arm", choices=sorted(ARMS), default="baseline")
    prepare.add_argument("--baseline-file", type=Path)
    prepare.add_argument("--ranker", type=Path)
    prepare.add_argument("--output-dir", type=Path, required=True)
    ingest = sub.add_parser("ingest")
    ingest.add_argument("--job-dir", type=Path, required=True)
    ingest.add_argument("--response", type=Path, required=True)
    ingest.add_argument("--execution-receipt", type=Path)
    apply = sub.add_parser("apply")
    apply.add_argument("--job-dir", type=Path, required=True)
    apply.add_argument("--model", type=Path)
    apply.add_argument("--threshold", type=float, default=0.)
    apply.add_argument("--output-dir", type=Path, required=True)
    apply.add_argument("--allow-unverified-diagnostic", action="store_true")
    fit = sub.add_parser("fit")
    fit.add_argument("--rows", type=Path, required=True)
    fit.add_argument("--audit-manifest", type=Path, required=True)
    fit.add_argument("--declared-worlds", nargs="+", required=True)
    fit.add_argument("--purpose", choices=("development", "historical_diagnostic"), default="development")
    fit.add_argument("--ridge", type=float, default=1.)
    fit.add_argument("--folds", type=int)
    fit.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    read = lambda path: json.loads(path.read_text())
    if args.command == "prepare":
        archive = read(args.archive)
        if args.all_public_accounts and (args.endpoint != "common_archive" or args.accounts):
            raise ValueError("All-public-accounts is only the explicit common-archive full-world endpoint")
        accounts = [a["actor_id"] for a in archive["actors"] if a["actor_id"] not in args.targets] if args.all_public_accounts else args.accounts
        packet, acquisition = acquire_scope(archive, args.targets, accounts=accounts,
                                             endpoint=args.endpoint, auto_visits=args.auto_visits,
                                             account_budget=args.account_budget,
                                             ranker=read(args.ranker) if args.ranker else None)
        raw_baseline = args.baseline_file.read_bytes() if args.baseline_file else None
        job = prepare_reader_job(packet, args.targets, args.output_dir, arm=args.arm,
                                 baseline=json.loads(raw_baseline) if raw_baseline else None,
                                 baseline_raw=raw_baseline, acquisition_receipt=acquisition)
        print(json.dumps({"status": job["status"], "input_bytes": job["input_bytes"],
                          "sources": len(job["expected_read_source_ids"]), "prompt": job["prompt_path"]}))
    elif args.command == "ingest":
        receipt = ingest_reader_response(args.job_dir, args.response,
                                         execution_receipt=read(args.execution_receipt) if args.execution_receipt else None)
        print(json.dumps(receipt, ensure_ascii=False))
    elif args.command == "fit":
        model, oof = fit_audited_edit_model(read(args.rows), args.declared_worlds, read(args.audit_manifest),
                                           raw_rows_sha256=raw_sha256(args.rows.read_bytes()),
                                           purpose=args.purpose, ridge=args.ridge, folds=args.folds)
        write_new(args.output_dir / "edit_model.json", model)
        if oof is not None:
            write_new(args.output_dir / "oof_predictions.json", oof)
        print(json.dumps({"status": "fitted_not_validated", "purpose": args.purpose,
                          "training_world_ids": model["training_world_ids"]}))
    else:
        job = verify_prepared_job(args.job_dir)
        if job["arm"] != "residual":
            raise ValueError("Only a residual job applies ledger edits")
        receipt = read(args.job_dir / "response" / "receipt.json")
        if receipt["validation_status"] == "failed_preserved_raw":
            raise ValueError("Invalid raw reader output is preserved and cannot be applied")
        if not receipt["measured_result_eligible"] and not args.allow_unverified_diagnostic:
            raise ValueError("Measured application requires actual fresh sol/low execution metadata; use explicit diagnostic mode only for fixtures")
        result = score_and_apply(read(args.job_dir / "baseline.json"), read(args.job_dir / "response" / "parsed.json"),
                                 read(args.job_dir / "acquired_packet.json"), job["target_ids"],
                                 model=read(args.model) if args.model else None, threshold=args.threshold)
        for key, value in result.items():
            write_new(args.output_dir / (key + ".json"), value)
        write_new(args.output_dir / "execution_status.json", {"actual_reader_execution_recorded": receipt["measured_result_eligible"],
                                                             "diagnostic_mode": not receipt["measured_result_eligible"],
                                                             "input_sha256": job["input_sha256"],
                                                             "response_sha256": receipt["raw_output_sha256"]})
        print(json.dumps({"status": result["decision"]["status"],
                          "applied": len(result["ledger"]["applied_edit_ids"]),
                          "measured_execution_recorded": receipt["measured_result_eligible"]}))


if __name__ == "__main__":
    main()
