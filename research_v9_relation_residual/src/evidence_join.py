"""Fixed public-atom joins with explicit proofs and shared binding alternatives.

This is an unlearned candidate generator, not a truth verifier. Exact source spans
are mechanically checked; semantic annotations are actual-reader judgments. No
private truth, reference inventory, model fitting or graph-propagated facts enter.
"""
from __future__ import annotations

import hashlib
import itertools
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

from jsonschema import Draft7Validator

try:
    from .relation_frontier import validate_acquired_packet
except ImportError:
    from relation_frontier import validate_acquired_packet

SCHEMA = Path(__file__).resolve().parents[1] / "schemas" / "evidence_atoms.schema.json"
BRIDGES = {
    "same_employment_episode": ("employer", {"coworker", "coworker_of", "colleague", "colleague_of"}),
    "same_education_institution_episode": ("education_institution", {"classmate", "classmate_of", "schoolmate", "schoolmate_of"}),
}
COMMON = {"atom_id", "kind", "evidence", "grounding", "assertion_mode", "provenance_group", "time", "context_id"}
KIND_FIELDS = {
    "attribute": {"subject_binding", "attribute_key", "attribute_value", "testimony_kind"},
    "relation": {"left_binding", "right_binding", "relation_type"},
    "shared_context": {"left_binding", "right_binding", "context_kind"},
}


def _hash(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def _date(value):
    return date.fromisoformat(value) if value is not None else None


def validate_public_atoms(bundle, packet):
    """Validate public-only packet, schema, references and exact Unicode spans.

    Does NOT establish that a quote semantically supports its annotation.
    """
    errors = sorted(Draft7Validator(json.loads(SCHEMA.read_text())).iter_errors(bundle), key=lambda e: str(e.path))
    if errors:
        raise ValueError("Atom schema: " + errors[0].message)
    actors, records = validate_acquired_packet(packet)
    if bundle["world_id"] != packet["world_id"]:
        raise ValueError("World mismatch")
    bindings = {}
    atoms = {}

    def spans(items):
        for item in items:
            if item["record_id"] not in records:
                raise ValueError("Evidence is not in the acquired public packet")
            text = records[item["record_id"]]["text"]
            start, end = item["start"], item["end"]
            if not 0 <= start < end <= len(text) or text[start:end] != item["quote"]:
                raise ValueError("Evidence quote/offset mismatch")

    for binding in bundle["bindings"]:
        bid = binding["binding_id"]
        if bid in bindings:
            raise ValueError("Duplicate binding ID")
        named = [c for c in binding["candidates"] if c is not None]
        if any(c not in actors for c in named):
            raise ValueError("Binding names an actor outside the public identities")
        if binding["state"] == "resolved" and len(named) != 1:
            raise ValueError("Resolved binding needs exactly one named candidate plus unknown")
        if binding["state"] == "unresolved" and named:
            raise ValueError("Unresolved binding must retain only unknown")
        if binding["state"] == "ambiguous" and not named:
            raise ValueError("Ambiguous binding needs at least one named possibility")
        spans(binding["evidence"])
        bindings[bid] = binding
    for atom in bundle["atoms"]:
        aid = atom["atom_id"]
        if aid in atoms:
            raise ValueError("Duplicate atom ID; inferred conclusions cannot be original premises")
        if set(atom) != COMMON | KIND_FIELDS[atom["kind"]]:
            raise ValueError("Kind-specific atom fields mismatch")
        refs = [atom[k] for k in ("subject_binding", "left_binding", "right_binding") if k in atom]
        if any(b not in bindings for b in refs):
            raise ValueError("Unknown binding ID")
        if atom["kind"] != "attribute" and atom["left_binding"] == atom["right_binding"]:
            raise ValueError("A shared relation/context must connect different binding variables")
        spans(atom["evidence"])
        if atom["kind"] == "attribute" and atom["testimony_kind"] == "self_report":
            subject = bindings[atom["subject_binding"]]
            named = {c for c in subject["candidates"] if c is not None}
            authors = {records[e["record_id"]]["author_id"] for e in atom["evidence"]}
            if subject["state"] != "resolved" or named != authors:
                raise ValueError("Self-report must bind to the actual public record author, not its host")
        start, end = _date(atom["time"]["start"]), _date(atom["time"]["end"])
        if start is not None and end is not None and start > end:
            raise ValueError("Reversed valid-time interval")
        atoms[aid] = atom
    return {"bindings": bindings, "atoms": atoms, "records": records, "actors": actors}


def enumerate_binding_alternatives(bindings, binding_ids, *, distinct_pairs=(), equal_pairs=(), max_assignments=4096):
    """Enumerate shared-variable assignments, retaining unknown explicitly.

    Known-domain alternatives are visited before unknown for deterministic output.
    Equality/distinctness only reject contradictory known assignments. No score or
    probability is invented. A truncated search is always explicitly reported.
    """
    if max_assignments < 1:
        raise ValueError("max_assignments must be positive")
    ids = sorted(set(binding_ids))
    if any(b not in bindings for b in ids):
        raise ValueError("Unknown binding variable")
    if any(a not in ids or b not in ids for a, b in (*distinct_pairs, *equal_pairs)):
        raise ValueError("Constraint variable absent from enumeration")
    domains = [sorted(c for c in bindings[b]["candidates"] if c is not None) + [None] for b in ids]
    states = []
    examined = 0
    truncated = False
    # Bound examined products as well as returned states to avoid an exponential
    # rejected-state scan. This is an algorithmic search bound, not an input cap.
    for values in itertools.product(*domains):
        if examined >= max_assignments:
            truncated = True
            break
        examined += 1
        assignment = dict(zip(ids, values))
        if any(assignment[a] is not None and assignment[b] is not None and assignment[a] == assignment[b] for a, b in distinct_pairs):
            continue
        if any(assignment[a] is not None and assignment[b] is not None and assignment[a] != assignment[b] for a, b in equal_pairs):
            continue
        states.append(assignment)
    return {"assignments": states, "complete": not truncated, "examined_products": examined,
            "max_examined_products": max_assignments, "unknown_preserved_in_domains": True,
            "unknown_branches_may_be_unvisited_if_truncated": truncated}


def _intersection(atoms):
    starts = [_date(a["time"]["start"]) for a in atoms]
    ends = [_date(a["time"]["end"]) for a in atoms]
    lo = max((x for x in starts if x is not None), default=None)
    hi = min((x for x in ends if x is not None), default=None)
    if lo is not None and hi is not None and lo > hi:
        return None
    bounded_throughout = all(s is not None and e is not None and a["time"]["semantics"] == "holds_throughout" for a, s, e in zip(atoms, starts, ends))
    return {"start": lo.isoformat() if lo else None, "end": hi.isoformat() if hi else None,
            "semantics": "holds_throughout" if bounded_throughout else "unknown"}


def _strength(atoms, assignment, bindings, *, bridge, time):
    annotations = {a["grounding"] for a in atoms}
    if "association" in annotations:
        return "association"
    if (annotations & {"conditional", "unresolved"}
            or any(a["assertion_mode"] != "asserted" for a in atoms)
            or any(bindings[b]["state"] != "resolved" for b in assignment)
            or bridge and time["semantics"] != "holds_throughout"):
        return "conditional"
    return "entailed" if bridge or "entailed" in annotations else "explicit"


def compile_routes(bundle, packet, *, max_path_depth=3, max_binding_products=4096, join_mode="strict_v1"):
    """Compile direct testimony and strictly anchored context transfers.

    Supported proof depth is 1 (testimony) or 3 (attribute + typed relation +
    explicit shared episode). Bare coworker/classmate never transfers attributes.
    conditional_v2 permits a null relation context as an explicitly unresolved
    episode-link assumption; it can never create a grounded bridge by that rule.
    Former-role aliases in that mode retain historical qualification.
    All outputs remain reader-annotated candidates awaiting independent evaluation.
    """
    if max_path_depth not in {1, 2, 3}:
        raise ValueError("Implemented path depth is explicitly limited to 1..3 original atoms")
    if join_mode not in {"strict_v1", "conditional_v2"}:
        raise ValueError("Unknown join mode")
    checked = validate_public_atoms(bundle, packet)
    bindings, atoms = checked["bindings"], checked["atoms"]
    attributes = [a for a in atoms.values() if a["kind"] == "attribute"]
    relations = [a for a in atoms.values() if a["kind"] == "relation"]
    contexts = [a for a in atoms.values() if a["kind"] == "shared_context"]
    candidates = {}
    search_receipts = []
    counters = defaultdict(int)

    def emit(conclusion, premises, assignment, route_kind, *, missing_episode=False,
             historical_role=False, historical_time_unresolved=False, canonical_role=None):
        if any(a["assertion_mode"] in {"negated", "hypothetical"} for a in premises):
            counters["nonassertive_routes_rejected"] += 1
            return
        strength = _strength(premises, assignment, bindings, bridge=route_kind == "relation_bridge", time=conclusion["time"])
        if (missing_episode or historical_time_unresolved) and strength in {"explicit", "entailed"}:
            strength = "conditional"
        evidence = {}
        for item in [e for a in premises for e in a["evidence"]] + [e for bid in assignment for e in bindings[bid]["evidence"]]:
            evidence[_hash(item)] = item
        ambiguous = sorted(b for b in assignment if bindings[b]["state"] != "resolved")
        dependencies = sorted({"source_group:" + a["provenance_group"] for a in premises}
                              | {"binding:" + b for b in ambiguous}
                              | {"premise:" + a["atom_id"] for a in premises if a["kind"] != "attribute"})
        proof = {"route_kind": route_kind, "premise_atom_ids": sorted(a["atom_id"] for a in premises),
                 "binding_assignments": dict(sorted(assignment.items())), "conditional_binding_ids": ambiguous,
                 "context_ids": sorted({a["context_id"] for a in premises if a["context_id"] is not None}),
                 "evidence": [evidence[k] for k in sorted(evidence)], "grounding_strength": strength,
                 "dependency_keys": dependencies, "path_depth": len(premises),
                 "semantic_status": "reader_annotated_not_independently_adjudicated"}
        if route_kind == "relation_bridge" and join_mode == "conditional_v2":
            proof.update({"missing_relation_episode_binding": missing_episode,
                          "historical_role_qualification": historical_role,
                          "historical_time_unresolved": historical_time_unresolved,
                          "canonical_relation_type": canonical_role,
                          "unresolved_assumptions": (["typed_relation_belongs_to_this_public_shared_episode"] if missing_episode else [])
                          + (["historical_episode_time_not_established"] if historical_time_unresolved else [])})
        proof["proof_id"] = "proof_" + _hash(proof)[:20]
        cid = "candidate_" + _hash(conclusion)[:20]
        item = candidates.setdefault(cid, {"candidate_id": cid, "conclusion": conclusion, "proofs": {}})
        item["proofs"][proof["proof_id"]] = proof

    for attribute in attributes:
        bid = attribute["subject_binding"]
        for actor in bindings[bid]["candidates"]:
            if actor is None:
                continue
            emit({"target_id": actor, "attribute_key": attribute["attribute_key"], "attribute_value": attribute["attribute_value"],
                  "time": dict(attribute["time"])}, [attribute], {bid: actor}, "direct_testimony")

    if max_path_depth >= 3:
        for context in contexts:
            key, role_types = BRIDGES[context["context_kind"]]
            # Equality of a reader-local context ID is only a proposed public
            # episode resolution; exact spans do not certify its semantics.
            attrs = [a for a in attributes if a["attribute_key"] == key and a["context_id"] == context["context_id"]]
            rels = []
            for relation in relations:
                canonical_role = relation["relation_type"]
                historical_role = False
                if join_mode == "conditional_v2":
                    canonical_role = canonical_role.strip().lower()
                    historical_role = canonical_role.startswith("former_")
                    if historical_role:
                        canonical_role = canonical_role[len("former_"):]
                if canonical_role not in role_types:
                    continue
                missing_episode = relation["context_id"] is None
                if missing_episode and join_mode == "strict_v1":
                    counters["null_relation_context_rejected_in_strict_mode"] += 1
                    continue
                if not missing_episode and relation["context_id"] != context["context_id"]:
                    counters["conflicting_nonnull_relation_context_rejected"] += 1
                    continue
                rels.append((relation, canonical_role, historical_role, missing_episode))
            for attribute, relation_info in itertools.product(attrs, rels):
                relation, canonical_role, historical_role, missing_episode = relation_info
                premises = [attribute, relation, context]
                intersection = _intersection(premises)
                if intersection is None:
                    counters["disjoint_time_routes_rejected"] += 1
                    continue
                historical_before = None
                historical_time_unresolved = False
                if historical_role:
                    historical_before = min(checked["records"][e["record_id"]]["at"][:10]
                                            for e in relation["evidence"])
                    if intersection["start"] is not None and intersection["start"] >= historical_before:
                        counters["historical_role_current_interval_rejected"] += 1
                        continue
                    if intersection["end"] is None or intersection["end"] >= historical_before:
                        # Do not manufacture a last employment day or let an
                        # unbounded interval silently become a current fact.
                        intersection = {"start": None, "end": None, "semantics": "unknown"}
                        historical_time_unresolved = True
                cb = context["left_binding"], context["right_binding"]
                rb = relation["left_binding"], relation["right_binding"]
                subject = attribute["subject_binding"]
                ids = set(cb + rb + (subject,))
                states = enumerate_binding_alternatives(bindings, ids, distinct_pairs=[cb, rb], max_assignments=max_binding_products)
                search_receipts.append({"premise_atom_ids": sorted(a["atom_id"] for a in premises),
                                        "complete": states["complete"], "examined_products": states["examined_products"],
                                        "max_examined_products": max_binding_products})
                for assignment in states["assignments"]:
                    if any(assignment[b] is None for b in ids):
                        continue  # Kept in enumeration; cannot assert an unidentified target.
                    members = {assignment[b] for b in cb}
                    if members != {assignment[b] for b in rb} or assignment[subject] not in members:
                        continue
                    target = next(iter(members - {assignment[subject]}))
                    conclusion = {"target_id": target, "attribute_key": key,
                                  "attribute_value": attribute["attribute_value"], "time": intersection}
                    if historical_role:
                        conclusion.update(temporal_qualification="historical", historical_before=historical_before)
                    emit(conclusion, premises, assignment, "relation_bridge", missing_episode=missing_episode,
                         historical_role=historical_role, historical_time_unresolved=historical_time_unresolved,
                         canonical_role=canonical_role)

    # Shared ambiguity/premises/provenance create dependency components. We do not
    # count proofs as independent votes or invent probability from their number.
    parent = {cid: cid for cid in candidates}

    def find(cid):
        while parent[cid] != cid:
            parent[cid] = parent[parent[cid]]
            cid = parent[cid]
        return cid

    owners = {}
    for cid, item in candidates.items():
        for dependency in {k for p in item["proofs"].values() for k in p["dependency_keys"]}:
            if dependency in owners:
                x, y = find(cid), find(owners[dependency])
                parent[max(x, y)] = min(x, y)
            else:
                owners[dependency] = cid
    components = defaultdict(list)
    for cid in candidates:
        components[find(cid)].append(cid)
    component_ids = {root: "joint_" + _hash(sorted(ids))[:20] for root, ids in components.items()}
    result = []
    for cid in sorted(candidates):
        item = candidates[cid]
        item["proofs"] = [item["proofs"][key] for key in sorted(item["proofs"])]
        item["joint_dependency_id"] = component_ids[find(cid)]
        item["grounding_strengths"] = sorted({p["grounding_strength"] for p in item["proofs"]})
        item["has_reader_grounded_path"] = any(p["grounding_strength"] in {"explicit", "entailed"} for p in item["proofs"])
        item["independent_evidence_count"] = None
        result.append(item)
    return {"schema_version": "public_evidence_join_v1" if join_mode == "strict_v1" else "public_evidence_join_v2", "world_id": bundle["world_id"],
            "status": "fixed_unlearned_candidates_not_validated_truth_or_performance",
            "join_mode": join_mode,
            "atom_bundle_sha256": _hash(bundle), "acquired_packet_sha256": _hash(packet),
            "max_path_depth": max_path_depth, "max_binding_products": max_binding_products,
            "candidates": result, "binding_searches": search_receipts,
            "binding_enumeration_complete": all(x["complete"] for x in search_receipts),
            "rejection_counts": dict(counters),
            "limitations": ["Exact spans validate text provenance, not semantic entailment or correct context/identity annotation.",
                           "Bare classmate/coworker does not license institution/employer transfer.",
                           "conditional_v2 null-context fallback never resolves the missing episode binding or upgrades it to grounded.",
                           "Ambiguous binding or non-throughout temporal alignment remains conditional.",
                           "Repeated proofs are alternatives, not independent confidence votes.",
                           "No learned model, causal guarantee, baseline edit or reference-core evaluation is performed."]}


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atoms", type=Path, required=True)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-path-depth", type=int, default=3)
    parser.add_argument("--max-binding-products", type=int, default=4096)
    parser.add_argument("--join-mode", choices=["strict_v1", "conditional_v2"], default="strict_v1")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("Refusing to overwrite a prior result")
    result = compile_routes(json.loads(args.atoms.read_text()), json.loads(args.packet.read_text()),
                            max_path_depth=args.max_path_depth, max_binding_products=args.max_binding_products,
                            join_mode=args.join_mode)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"candidates": len(result["candidates"]), "binding_enumeration_complete": result["binding_enumeration_complete"]}))


if __name__ == "__main__":
    main()
