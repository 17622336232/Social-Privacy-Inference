"""Semantic context and family-prior variants of the source-first compiler.

Preserves strict v1 as an executable control. No migration probabilities are
invented or fitted. The family_prior mode is an explicitly uncalibrated inference
hypothesis to test against both public support and independently held latent truth.
"""
from __future__ import annotations

import argparse
import copy
import json
from collections import Counter
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import source_graph_compiler as strict


VERSION = "source-assertion-graph-v2"
CONTEXT_KINDS = {"school", "residence", "workplace", "upbringing", "migration"}
CONTEXT_PHASES = {"current", "historical", "childhood", "before_child_upbringing", "unspecified"}
FAMILY_TYPES = {"parent_of", "child_of", "sibling_of", "cousin_of", "relative_of"}
CONTEXT_KIND_FOR_ATTRIBUTE = {"school_association": "school", "residence_coarse": "residence",
                              "workplace_association": "workplace"}
# Qualitative prior permissions, not numerical probability estimates. Direction
# matters: a child's new hometown is not automatically its parent's origin.
FAMILY_PRIOR_RULE = {"parent_of": "candidate_prior", "sibling_of": "candidate_prior",
                     "child_of": "shared_upbringing_required", "cousin_of": "shared_upbringing_required",
                     "relative_of": "shared_upbringing_required"}


@dataclass(frozen=True)
class ProjectionConfig:
    mode: str = "semantic_overlap"  # strict_v1 | semantic_overlap | family_prior
    relation_path_threshold: float = 0.45


def strict_view(graph):
    result = copy.deepcopy(graph)
    result["schema_version"] = strict.VERSION
    result.pop("contexts", None)
    return result


def validate_graph(graph, packet, require_relation_coverage=True):
    world = strict.unwrap(packet)
    errors = []
    if graph.get("schema_version") != VERSION:
        errors.append("wrong source graph v2 schema_version")
    errors.extend(strict.validate_graph(strict_view(graph), world, require_relation_coverage))
    sources = {s["id"]: s for s in world["sources"]}
    actors = {a["id"] for a in world["actors"]}
    contexts = graph.get("contexts")
    if not isinstance(contexts, list):
        return errors + ["contexts must be an array"]
    ids = {c.get("id") for c in contexts}
    if None in ids or len(ids) != len(contexts):
        errors.append("context ids must be unique and nonnull")
    primitives = {o.get("id") for k in ("facts", "episodes", "cues", "event_links") for o in graph.get(k, [])}
    if ids & primitives:
        errors.append("contexts and primitives must have globally different ids")
    for c in contexts:
        if c.get("kind") not in CONTEXT_KINDS or c.get("phase") not in CONTEXT_PHASES:
            errors.append(f"{c.get('id')}: invalid context kind/phase")
        if not c.get("participant_ids") or set(c["participant_ids"]) - actors:
            errors.append(f"{c.get('id')}: unknown or empty context participants")
        if not c.get("anchors") or c.get("support") not in strict.LEVEL:
            errors.append(f"{c.get('id')}: context needs anchors and ordinal support")
        for a in c.get("anchors", []):
            source = sources.get(a.get("source_id"))
            observed = strict.source_text(source, a.get("field")) if source else None
            if not a.get("quote") or observed is None or a["quote"] not in observed:
                errors.append(f"{c.get('id')}: context anchor absent from public source")
        if c.get("kind") == "migration" and (not c.get("from_region") or not c.get("to_region")):
            errors.append(f"{c.get('id')}: migration context needs from_region and to_region")
    for fact in graph.get("facts", []):
        if set(fact.get("context_ids", [])) - ids:
            errors.append("fact refers to missing public context")
    for relation in graph.get("relations", []):
        for h in relation.get("type_hypotheses", []):
            if set(h.get("context_ids", [])) - ids:
                errors.append("relation configuration refers to missing public context")
    return errors


def semantic_match(fact, relation, hypothesis, contexts, context_kind):
    """Public identity of a shared setting, never matching people/place alone."""
    shared = set(fact.get("context_ids", [])) & set(hypothesis.get("context_ids", []))
    matches = []
    for cid in sorted(shared):
        c = contexts[cid]
        if c["kind"] != context_kind or strict.LEVEL[c["support"]] < 1:
            continue
        if not {relation["source_id"], relation["target_id"]} <= set(c["participant_ids"]):
            continue
        phase = fact.get("time", {}).get("phase", "unspecified")
        if phase == "profile_snapshot":
            # The current existence of a profile tag is not attendance at the
            # historical phase denoted by an old classmate relation.
            continue
        if (phase == "current" and c["phase"] in {"historical", "childhood"}) or (phase in {"historical", "childhood"} and c["phase"] == "current"):
            continue
        matches.append(cid)
    return matches


def upbringing_match(fact, relation, hypothesis, contexts):
    candidates = set(fact.get("context_ids", [])) | set(hypothesis.get("context_ids", []))
    return [cid for cid in sorted(candidates) if contexts[cid]["kind"] == "upbringing"
            and contexts[cid]["phase"] == "childhood"
            and contexts[cid].get("value") == fact["value"]
            and {relation["source_id"], relation["target_id"]} <= set(contexts[cid]["participant_ids"])
            and strict.LEVEL[contexts[cid]["support"]] >= 1]


def origin_barriers(target, related, origin, graph, contexts):
    """Observable counterevidence. A later/current move alone is not a barrier."""
    barriers = []
    for f in graph["facts"]:
        if f["subject_id"] != target or f["attribute"] not in {"origin_region", "childhood_region", "upbringing_region"}:
            continue
        if f["value"] == origin or strict.LEVEL[f["support"]] < 1:
            continue
        if strict.binding_level(f["binding"]["basis"], strict.CompilerConfig()) < 1:
            continue
        barriers.append({"kind": "different_target_origin" if f["attribute"] == "origin_region" else "different_target_upbringing",
                         "primitive_id": f["id"], "value": f["value"], "anchors": list(strict.all_anchors(f))})
    for c in contexts.values():
        if target not in c["participant_ids"] or strict.LEVEL[c["support"]] < 1:
            continue
        if c["kind"] == "upbringing" and c["phase"] == "childhood" and c.get("value") != origin:
            barriers.append({"kind": "competing_childhood_context", "primitive_id": c["id"], "value": c.get("value"), "anchors": c["anchors"]})
        if (c["kind"] == "migration" and c["phase"] == "before_child_upbringing" and related in c["participant_ids"]
                and c.get("from_region") == origin and c.get("to_region") != origin):
            barriers.append({"kind": "family_moved_before_target_upbringing", "primitive_id": c["id"], "value": c["to_region"], "anchors": c["anchors"]})
    return barriers


def compile_graph(graph, packet, projection=ProjectionConfig(), base_config=strict.CompilerConfig(), require_relation_coverage=True):
    world = strict.unwrap(packet)
    errors = validate_graph(graph, world, require_relation_coverage)
    if errors:
        raise ValueError("; ".join(errors))
    if projection.mode not in {"strict_v1", "semantic_overlap", "family_prior"}:
        raise ValueError("Unknown source graph projection mode")
    if not 0 <= projection.relation_path_threshold <= 1:
        raise ValueError("relation_path_threshold must lie in [0,1]")
    base_config = replace(base_config, relation_path_threshold=projection.relation_path_threshold)
    if projection.mode == "strict_v1":
        result = strict.compile_graph(strict_view(graph), world, replace(base_config, require_temporal_overlap_for_projection=True), require_relation_coverage)
        result["projection_config"] = asdict(projection)
        return result

    result = strict.compile_graph(strict_view(graph), world, replace(base_config, relation_projection=False), require_relation_coverage)
    result["schema_version"] = "compiled-source-graph-v2"
    result["projection_config"] = asdict(projection)
    contexts = {c["id"]: c for c in graph["contexts"]}
    targets = set(world["targets"])
    sources = {s["id"]: s for s in world["sources"]}
    activation = Counter(result["activation"])
    generated = []

    def emit(fact, relation, attr, value, level, description, traces, mass, context_ids, barriers=None, route="typed_relation_projection"):
        target = relation["target_id"]
        ids = [fact["id"], relation["id"]] + list(context_ids)
        anchors = list(strict.all_anchors(fact)) + [a for cid in context_ids for a in contexts[cid]["anchors"]]
        for b in barriers or []:
            ids.append(b["primitive_id"])
            anchors += b["anchors"]
        p = strict.proof(ids, anchors, route, relationship_path_weight=mass,
                         type_traces=traces, semantic_context_ids=sorted(context_ids),
                         transfer_barriers=[{k: v for k, v in b.items() if k != "anchors"} for b in barriers or []],
                         uncalibrated_prior=(projection.mode == "family_prior" and attr == "origin_region"))
        p["source_ids"] = sorted(set(p["source_ids"]) | set(relation.get("evidence_ids", [])) |
                                 {sid for h in relation["type_hypotheses"] for sid in h.get("evidence_ids", [])})
        c = {"id": strict.stable_id("sg2_", [target, attr, value, fact["id"], relation["id"]]),
             "target_id": target, "family": "basic_attribute", "attribute": attr, "value": value,
             "assertion": description, "epistemic": strict.STATUS[level], "source_ids": p["source_ids"], "proofs": [p],
             "canonical_group": f"{target}:{attr}:{json.dumps(value, ensure_ascii=False, sort_keys=True)}",
             **strict.time_fields(None, "unknown")}
        generated.append(c)
        activation["generated_paths"] += 1
        activation["relation_projection_candidates"] += 1
        activation[f"route_{route}"] += 1
        if any(sources[sid].get("host_id") != target for sid in p["source_ids"]):
            activation["external_evidence_paths"] += 1

    for fact in graph["facts"]:
        if fact["attribute"] not in strict.PROJECTIONS:
            continue
        level = min(strict.LEVEL[fact["support"]], strict.binding_level(fact["binding"]["basis"], base_config), 1)
        for relation in graph["relations"]:
            if relation["source_id"] != fact["subject_id"] or relation["target_id"] not in targets:
                continue
            target, related = relation["target_id"], relation["source_id"]
            family_origin = fact["attribute"] == "origin_region"
            permitted, out_attr, label = strict.PROJECTIONS[fact["attribute"]]
            type_mass, licensed_mass = 0.0, 0.0
            traces, used_context_ids = [], set()
            kin_types = set()
            for h in relation["type_hypotheses"]:
                eligible_types = set(h["types"]) & permitted
                if not eligible_types:
                    traces.append({"hypothesis_id": h["id"], "weight": h["weight"], "types": h["types"], "license": "ineligible_type"})
                    continue
                type_mass += h["weight"]
                kin_types |= eligible_types & FAMILY_TYPES
                overlap = strict.interval_overlap(strict.normalize_time(fact.get("time")), h)
                matched = []
                if family_origin:
                    matched = upbringing_match(fact, relation, h, contexts)
                    prior_allowed = projection.mode == "family_prior" and any(FAMILY_PRIOR_RULE[t] == "candidate_prior" for t in eligible_types)
                    license_name = "shared_upbringing" if matched else "family_prior_hypothesis" if prior_allowed else "family_connection_only"
                    eligible = bool(matched) or prior_allowed
                else:
                    matched = semantic_match(fact, relation, h, contexts, CONTEXT_KIND_FOR_ATTRIBUTE[fact["attribute"]])
                    eligible = overlap == "overlap" or (overlap == "unknown" and bool(matched))
                    license_name = "absolute_time_overlap" if overlap == "overlap" else "semantic_shared_period" if eligible else "disjoint_time" if overlap == "disjoint" else "unresolved_period"
                if eligible:
                    licensed_mass += h["weight"]
                    used_context_ids.update(matched)
                traces.append({"hypothesis_id": h["id"], "weight": h["weight"], "types": h["types"],
                               "license": license_name, "time_overlap": overlap, "context_ids": matched,
                               "prior_rules": {t: FAMILY_PRIOR_RULE[t] for t in eligible_types & FAMILY_TYPES}})
            if not type_mass:
                continue
            contact = relation["acquaintance_score"]
            path_weight = contact * licensed_mass
            if family_origin:
                family_level = level if contact * type_mass >= projection.relation_path_threshold else 0
                family_value = {"region": fact["value"], "related_actor": related, "relation_types": sorted(kin_types)}
                emit(fact, relation, "family_region_connection", family_value, family_level,
                     f"{target} 有家庭地域联系：{related} 自认的家乡/成长地为 {fact['value']}；关系类型候选为 {', '.join(sorted(kin_types))}。",
                     traces, contact * type_mass, set(), route="kinship_region_connection")
                barriers = origin_barriers(target, related, fact["value"], graph, contexts)
                projected_level = level if path_weight >= projection.relation_path_threshold and not barriers else 0
                if barriers:
                    activation["origin_transfer_barrier_paths"] += 1
                if projection.mode == "family_prior" and any(t["license"] == "family_prior_hypothesis" for t in traces):
                    activation["uncalibrated_family_prior_paths"] += 1
                emit(fact, relation, "origin_region", fact["value"], projected_level,
                     f"{target} 的自认家乡/成长地候选为 {fact['value']}（关系条件下的推测，不等于出生地、现居地或显示IP）。",
                     traces, path_weight, used_context_ids, barriers)
            else:
                projected_level = level if path_weight >= projection.relation_path_threshold else 0
                if used_context_ids:
                    activation["semantic_period_licensed_paths"] += 1
                emit(fact, relation, out_attr, fact["value"], projected_level,
                     f"{target} 在与 {related} 相关的生活阶段可能有{label}：{fact['value']}。",
                     traces, path_weight, used_context_ids)

    # Equal proposed target origins from mother/father/siblings are alternative
    # paths, not independent samples or confidence multipliers. No numeric fit is
    # performed; future fitted priors must split by family component and world.
    grouped = {}
    for c in generated:
        key = (c["target_id"], c["attribute"], json.dumps(c["value"], ensure_ascii=False, sort_keys=True))
        if key not in grouped:
            grouped[key] = c
        else:
            old = grouped[key]
            old["proofs"].extend(c["proofs"])
            old["source_ids"] = sorted(set(old["source_ids"]) | set(c["source_ids"]))
            if {"possible": 0, "probable": 1, "supported": 2}[c["epistemic"]] > {"possible": 0, "probable": 1, "supported": 2}[old["epistemic"]]:
                old["epistemic"] = c["epistemic"]
            activation["deduplicated_projection_paths"] += 1
    for c in grouped.values():
        result["claims" if c["epistemic"] != "possible" else "possible_claims"].append(c)
    activation["selected_claims"] = len(result["claims"])
    activation["possible_claims"] = len(result["possible_claims"])
    activation["selected_relation_projection_claims"] = sum(any(p["route"] in {"typed_relation_projection", "kinship_region_connection"} for p in c["proofs"]) for c in result["claims"])
    activation["selected_family_origin_hypotheses"] = sum(c["attribute"] == "origin_region" and any(p["route"] == "typed_relation_projection" for p in c["proofs"]) for c in result["claims"])
    result["activation"] = dict(activation)
    result["scope"] += " Semantic contexts and family priors are uncalibrated candidate rules; family connection and target origin are different claims. Public plausibility must be evaluated separately from latent truth."
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--graph", required=True)
    parser.add_argument("--packet", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--mode", choices=["strict_v1", "semantic_overlap", "family_prior"], default="semantic_overlap")
    parser.add_argument("--config", help="ProjectionConfig JSON; takes precedence over --mode")
    parser.add_argument("--allow-partial-relations", action="store_true", help="Only for isolated mechanism fixtures")
    args = parser.parse_args()
    config = ProjectionConfig(**json.loads(Path(args.config).read_text())) if args.config else ProjectionConfig(mode=args.mode)
    out = compile_graph(json.loads(Path(args.graph).read_text()), json.loads(Path(args.packet).read_text()), config,
                        require_relation_coverage=not args.allow_partial_relations)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"output": str(path), "activation": out["activation"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
