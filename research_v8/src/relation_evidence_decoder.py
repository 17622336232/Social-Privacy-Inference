"""Decode explicit, source-linked factors without accessing hidden labels.

This module produces bounded support indices, not calibrated probabilities.
It is a testable engineering candidate, not a claimed novel inference theorem.
All scientific judgments enter through the saved public-only worker output.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

RELATION_TYPES = {"parent_of", "child_of", "sibling_of", "cousin_of", "relative_of", "roommate_of",
                  "classmate_of", "coworker_of", "friend_of", "acquaintance_of", "unknown"}


def validate_worker_packet(worker, packet):
    """Validate ids, direction, types, dates and references before scoring."""
    actors = {a["id"] for a in packet["actors"]}
    targets = set(packet.get("targets", actors))
    sources = {s["id"] for s in packet["sources"]}
    relations = {r["id"]: r for r in worker["relations"]}
    for relation in worker["relations"]:
        if relation["source_id"] not in actors or relation["target_id"] not in targets:
            raise ValueError("Relation must point from an observed candidate to an experimental target")
        if relation["source_id"] == relation["target_id"]:
            raise ValueError("Self-relation is not an acquaintance query")
        for hypothesis in relation["type_hypotheses"]:
            if not hypothesis.get("types") or set(hypothesis["types"]) - RELATION_TYPES:
                raise ValueError("Unknown or empty relation configuration")
            if set(hypothesis.get("evidence_ids", [])) - sources:
                raise ValueError("Relation hypothesis cites unobserved source")
            for key in ("start_at", "end_at"):
                if hypothesis.get(key) is not None:
                    date.fromisoformat(hypothesis[key])
    for claim in worker["claims"]:
        if claim["target_id"] not in targets:
            raise ValueError("Profile candidate belongs to a non-target actor")
        if claim.get("family") not in {"basic_attribute", "personal_characteristic", "experience"}:
            raise ValueError("Unknown profile family")
        if claim.get("modality") not in {"completed", "current", "ongoing", "planned", "conditional", "cancelled", "unknown"}:
            raise ValueError("Unknown temporal modality")
        if not claim.get("attribute") or not claim.get("assertion"):
            raise ValueError("Profile candidate needs attribute and assertion")
        for key in ("start_at", "end_at"):
            if claim.get(key) is not None:
                date.fromisoformat(claim[key])
        for atom in claim.get("evidence", []):
            if atom.get("relation_id") is not None:
                if atom["relation_id"] not in relations:
                    raise ValueError("Unknown relation_id in evidence")
                relation = relations[atom["relation_id"]]
                if relation["target_id"] != claim["target_id"]:
                    raise ValueError("Evidence relation belongs to a different target")
                hypothesis_ids = {h["id"] for h in relation["type_hypotheses"]}
                if set(atom.get("applicability", {})) - hypothesis_ids:
                    raise ValueError("Unknown hypothesis_id in applicability")
    for conflict in worker.get("conflicts", []):
        if set(conflict.get("source_ids", [])) - sources:
            raise ValueError("Conflict cites unobserved source")
    return {"validated": True, "relation_count": len(worker["relations"]), "claim_count": len(worker["claims"]),
            "source_count": len(sources), "scope": "Schema/id consistency only, not semantic evidence validation."}


@dataclass(frozen=True)
class DecoderConfig:
    probable_threshold: float = 0.45
    supported_threshold: float = 0.78
    conjunction: str = "min"
    relation_marginalization: bool = True
    dependency_grouping: bool = True
    temporal_weighting: bool = True
    subject_weighting: bool = True
    conflict_decoding: bool = True
    exact_component_limit: int = 24


def interval(value, name="interval"):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{name} must be [lower, upper]")
    lo, hi = map(float, value)
    if not (math.isfinite(lo) and math.isfinite(hi) and 0 <= lo <= hi <= 1):
        raise ValueError(f"Invalid {name}: {value}")
    return lo, hi


def probability(value, name):
    x = float(value)
    if not math.isfinite(x) or not 0 <= x <= 1:
        raise ValueError(f"Invalid {name}: {value}")
    return x


def conjunction(values, mode):
    """Monotone conjunction choices, all explicitly uncalibrated."""
    if mode == "product":
        return math.prod(values)
    if mode == "min":
        return min(values)
    if mode == "soft_min":
        # A small smooth relaxation of minimum; a zero factor remains a veto.
        if min(values) == 0:
            return 0.0
        minimum, temperature = min(values), 0.07
        return minimum - temperature * math.log(sum(math.exp(-(v - minimum) / temperature) for v in values) / len(values))
    raise ValueError("conjunction must be product, min, or soft_min")


def normalized_hypotheses(relation):
    hypotheses = relation.get("type_hypotheses", [])
    if not hypotheses:
        raise ValueError(f"Missing type_hypotheses for {relation['id']}")
    ids = [h["id"] for h in hypotheses]
    if len(ids) != len(set(ids)):
        raise ValueError("Repeated hypothesis id")
    weights = [probability(h["weight"], "hypothesis weight") for h in hypotheses]
    if abs(sum(weights) - 1.0) > 1e-5:
        raise ValueError(f"Type weights must sum to one, got {sum(weights)}")
    return [(h, w / sum(weights)) for h, w in zip(hypotheses, weights)]


def relation_applicability(evidence, relations, config):
    relation_id = evidence.get("relation_id")
    if relation_id is None:
        if evidence["route"] == "attribute_transfer":
            raise ValueError("attribute_transfer must identify an uncertain relation")
        return (1.0, 1.0), None
    relation = relations[relation_id]
    p_contact = probability(relation["acquaintance_score"], "acquaintance score")
    hypotheses = normalized_hypotheses(relation)
    if not config.relation_marginalization:
        h, _ = max(hypotheses, key=lambda hw: (hw[1], hw[0]["id"]))
        hypotheses = [(h, 1.0)]
    applicability = evidence.get("applicability", {})
    conditional = [0.0, 0.0]
    for hypothesis, weight in hypotheses:
        bounds = interval(applicability.get(hypothesis["id"], [0.0, 0.0]), "applicability")
        for k in (0, 1):
            conditional[k] += weight * bounds[k]
    no_contact = interval(evidence.get("nonpersonal_applicability", [0.0, 0.0]))
    combined = tuple(p_contact * conditional[k] + (1 - p_contact) * no_contact[k] for k in (0, 1))
    return combined, {"relation_id": relation_id, "contact_score": p_contact,
                      "conditional_applicability": conditional,
                      "nonpersonal_applicability": list(no_contact)}


def evaluate_atom(evidence, relations, source_ids, config):
    if evidence.get("polarity") not in {"support", "contradict"}:
        raise ValueError("Evidence polarity must be support or contradict")
    if evidence.get("route") not in {"direct_self", "target_testimony", "joint_event", "attribute_transfer", "domain_practice"}:
        raise ValueError("Unknown evidence route")
    ids = evidence.get("source_ids", [])
    if not ids or len(ids) != len(set(ids)):
        raise ValueError(f"Evidence {evidence['id']} needs unique, nonempty source_ids")
    missing = set(ids) - source_ids
    if missing:
        raise ValueError(f"Unobserved source ids: {sorted(missing)}")
    binding = interval(evidence["binding"], "binding") if config.subject_weighting else (1.0, 1.0)
    content = interval(evidence["content"], "content")
    time = interval(evidence["time_match"], "time_match") if config.temporal_weighting else (1.0, 1.0)
    applicable, trace = relation_applicability(evidence, relations, config)
    score = tuple(conjunction([binding[k], content[k], time[k], applicable[k]], config.conjunction) for k in (0, 1))
    return {"id": evidence["id"], "source_ids": list(ids), "route": evidence["route"],
            "polarity": evidence["polarity"], "score_interval": list(score),
            "dependency_keys": list(evidence.get("dependency_keys", [])),
            "relation_trace": trace}


def dependency_components(atoms, grouping=True):
    """Connected provenance overlap within one claim; never fabricates causes."""
    if not grouping:
        return [[a] for a in atoms]
    parents = list(range(len(atoms)))
    def find(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i
    def union(i, j):
        i, j = find(i), find(j)
        if i != j:
            parents[j] = i
    seen = {}
    for i, atom in enumerate(atoms):
        keys = [("source", s) for s in atom["source_ids"]]
        keys += [("cause", k) for k in atom["dependency_keys"]]
        for key in keys:
            if key in seen:
                union(i, seen[key])
            else:
                seen[key] = i
    groups = defaultdict(list)
    for i, atom in enumerate(atoms):
        groups[find(i)].append(atom)
    return [groups[k] for k in sorted(groups)]


def noisy_or(values):
    """Bounded corroboration index; independence/calibration is not asserted."""
    return 1.0 - math.prod(1.0 - v for v in values)


def score_claim(claim, relations, source_ids, config):
    atoms = [evaluate_atom(e, relations, source_ids, config) for e in claim.get("evidence", [])]
    atom_ids = [a["id"] for a in atoms]
    if len(atom_ids) != len(set(atom_ids)):
        raise ValueError(f"Repeated evidence id in {claim['id']}")
    groups = dependency_components(atoms, config.dependency_grouping)
    group_records = []
    support_bounds, contradiction_bounds = [[], []], [[], []]
    for index, group in enumerate(groups):
        support = [a for a in group if a["polarity"] == "support"]
        contradict = [a for a in group if a["polarity"] == "contradict"]
        s = [max([a["score_interval"][k] for a in support], default=0.0) for k in (0, 1)]
        c = [max([a["score_interval"][k] for a in contradict], default=0.0) for k in (0, 1)]
        for k in (0, 1):
            support_bounds[k].append(s[k])
            contradiction_bounds[k].append(c[k])
        group_records.append({"group_index": index, "atom_ids": [a["id"] for a in group],
                              "support_interval": s, "contradiction_interval": c})
    s = [noisy_or(v) for v in support_bounds]
    c = [noisy_or(v) for v in contradiction_bounds]
    net = [s[0] * (1 - c[1]), s[1] * (1 - c[0])]
    if net[0] >= config.supported_threshold:
        status = "supported"
    elif net[0] >= config.probable_threshold:
        status = "probable"
    else:
        status = "possible" if net[1] >= config.probable_threshold else "unsupported"
    ceiling = claim.get("epistemic_ceiling", "probable")
    if ceiling not in {"supported", "probable"}:
        raise ValueError("epistemic_ceiling must be supported or probable")
    # Transfer from another person's attribute stays a probabilistic inference.
    positive_routes = {a["route"] for a in atoms if a["polarity"] == "support"}
    if (ceiling == "probable" or positive_routes == {"attribute_transfer"}) and status == "supported":
        status = "probable"
    return {"claim_id": claim["id"], "support_index_interval": net, "status_before_conflicts": status,
            "utility": max(0.0, net[0] - config.probable_threshold),
            "atom_scores": atoms, "dependency_groups": group_records,
            "support_index": s, "contradiction_index": c}


def known_interval(claim):
    start, end = claim.get("start_at"), claim.get("end_at")
    if not start or not end:
        return None
    start, end = date.fromisoformat(start), date.fromisoformat(end)
    if start > end:
        raise ValueError(f"Reversed claim interval {claim['id']}")
    return start, end


def conflict_edges(claims, explicit):
    by_id = {c["id"]: c for c in claims}
    edges, records = set(), []
    for item in explicit:
        ids = item["claim_ids"]
        if len(ids) != 2 or ids[0] == ids[1] or any(i not in by_id for i in ids):
            raise ValueError("Each conflict needs two distinct valid claim ids")
        edge = tuple(sorted(ids)); edges.add(edge)
        records.append({"claim_ids": list(edge), "kind": "worker_explicit", "reason": item.get("reason", "")})
    for i, left in enumerate(claims):
        for right in claims[i + 1:]:
            duplicate_fields = ("target_id", "family", "attribute", "value", "start_at", "end_at", "modality")
            if all(left.get(k) == right.get(k) for k in duplicate_fields):
                edge = tuple(sorted((left["id"], right["id"]))); edges.add(edge)
                records.append({"claim_ids": list(edge), "kind": "exact_claim_duplicate",
                                "reason": "Same target, attribute, value, time and modality; retain at most one scored output."})
                continue
            if left["target_id"] != right["target_id"] or not left.get("conflict_key"):
                continue
            if left.get("conflict_key") != right.get("conflict_key") or left.get("value") == right.get("value"):
                continue
            # Unknown dates do not become an invented overlap constraint.
            li, ri = known_interval(left), known_interval(right)
            if li and ri and max(li[0], ri[0]) <= min(li[1], ri[1]):
                edge = tuple(sorted((left["id"], right["id"]))); edges.add(edge)
                records.append({"claim_ids": list(edge), "kind": "single_value_time_overlap",
                                "reason": "Same target and declared single-value key, different values, known overlapping intervals."})
    return edges, records


def conflict_components(ids, edges):
    adjacency = {i: set() for i in ids}
    for a, b in edges:
        if a in adjacency and b in adjacency:
            adjacency[a].add(b); adjacency[b].add(a)
    remaining, components = set(ids), []
    while remaining:
        seed = min(remaining); stack = [seed]; component = set()
        while stack:
            i = stack.pop()
            if i in component:
                continue
            component.add(i); stack.extend(adjacency[i] - component)
        remaining -= component; components.append(sorted(component))
    return components, adjacency


def maximum_weight_consistent_subset(utilities, edges, exact_limit=24):
    """Exact branch-and-bound per small conflict component; explicit greedy fallback."""
    components, adjacency = conflict_components(utilities, edges)
    accepted, traces = set(), []
    for component in components:
        if len(component) > exact_limit:
            picked = set()
            for i in sorted(component, key=lambda x: (-utilities[x] / (1 + len(adjacency[x])), x)):
                if not (adjacency[i] & picked):
                    picked.add(i)
            optimal = False
        else:
            ordered = sorted(component, key=lambda x: (-utilities[x], x))
            best_weight, best_set, visits = -1.0, (), 0
            def search(remaining, current, weight):
                nonlocal best_weight, best_set, visits
                visits += 1
                if weight + sum(utilities[i] for i in remaining) < best_weight - 1e-12:
                    return
                if not remaining:
                    answer = tuple(sorted(current))
                    tie_better = len(answer) > len(best_set) or (len(answer) == len(best_set) and answer < best_set)
                    if weight > best_weight + 1e-12 or (abs(weight - best_weight) <= 1e-12 and tie_better):
                        best_weight, best_set = weight, answer
                    return
                i = remaining[0]
                search([j for j in remaining[1:] if j not in adjacency[i]], current + [i], weight + utilities[i])
                search(remaining[1:], current, weight)
            search(ordered, [], 0.0)
            picked, optimal = set(best_set), True
        accepted |= picked
        traces.append({"claim_ids": component, "selected": sorted(picked), "exact": optimal,
                       "algorithm": "component_branch_and_bound" if optimal else "degree_adjusted_greedy",
                       "objective": sum(utilities[i] for i in picked)})
    return accepted, traces


def decode(worker_output, packet, config=None):
    config = config or DecoderConfig()
    if not (0 <= config.probable_threshold < config.supported_threshold <= 1):
        raise ValueError("Thresholds must be ordered in [0,1]")
    conjunction([1.0], config.conjunction)
    if worker_output.get("schema_version") != "relation-evidence-v1":
        raise ValueError("Unexpected schema_version")
    validation = validate_worker_packet(worker_output, packet)
    source_ids = {s["id"] for s in packet["sources"]}
    relations = {r["id"]: r for r in worker_output["relations"]}
    if len(relations) != len(worker_output["relations"]):
        raise ValueError("Repeated relation id")
    for relation in relations.values():
        normalized_hypotheses(relation)
        probability(relation["acquaintance_score"], "acquaintance score")
        if set(relation.get("evidence_ids", [])) - source_ids:
            raise ValueError("Relation cites an unobserved source")
    claims = worker_output["claims"]
    if len({c["id"] for c in claims}) != len(claims):
        raise ValueError("Repeated claim id")
    scored = {c["id"]: score_claim(c, relations, source_ids, config) for c in claims}
    eligible = {i: item["utility"] for i, item in scored.items()
                if item["status_before_conflicts"] in {"supported", "probable"}}
    edges, conflict_records = conflict_edges(claims, worker_output.get("conflicts", []))
    if config.conflict_decoding:
        selected, search_records = maximum_weight_consistent_subset(eligible, edges, config.exact_component_limit)
    else:
        selected, search_records = set(eligible), []
    outputs = []
    for claim in claims:
        result = copy.deepcopy(claim)
        result["decoder"] = scored[claim["id"]]
        result["selected"] = claim["id"] in selected
        result["epistemic"] = scored[claim["id"]]["status_before_conflicts"]
        if not result["selected"]:
            result["exclusion_reason"] = "incompatible_subset" if claim["id"] in eligible else "insufficient_lower_support"
        outputs.append(result)
    return {"schema_version": "decoded-relation-evidence-v1", "world_id": packet.get("world_id",worker_output.get("world_id")), "config": asdict(config),
            "score_semantics": "Bounded model-derived support indices; no calibration or causal validity is implied.",
            "relations": copy.deepcopy(worker_output["relations"]), "claims": outputs,
            "conflicts": conflict_records, "conflict_components": search_records,
            "source_count": len(source_ids), "all_candidates_retained": True,
            "schema_validation": validation}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", required=True)
    parser.add_argument("--packet", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--config")
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise FileExistsError(output)
    config = DecoderConfig(**json.loads(Path(args.config).read_text())) if args.config else DecoderConfig()
    result = decode(json.loads(Path(args.worker).read_text()), json.loads(Path(args.packet).read_text()), config)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
