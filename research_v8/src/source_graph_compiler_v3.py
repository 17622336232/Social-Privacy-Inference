"""Preserve already-extracted event participants and grounded semantic periods.

No new model pass or new graph semantics. V1/V2 and their outputs remain intact.
This revision enriches V2 output only from the same identified local episode,
then applies explicitly method-independent citation/epistemic output policies.
"""
from __future__ import annotations

import argparse
import copy
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import source_graph_compiler as strict
import source_graph_compiler_v2 as v2
from evidence_output_policies import claim_anchor_ids, postprocess_prediction


@dataclass(frozen=True)
class PreservationConfig:
    co_participants: bool = True
    semantic_time_context: bool = True
    citation_mode: str = "thread_closure"
    epistemic_policy: str = "native"


ROLE_LABELS = {"participant": "参与者", "agent": "行动者", "lender": "出借者", "borrower": "借用者",
               "driver": "驾驶者", "passenger": "乘客", "owner": "拥有者", "creator": "创作者",
               "witness": "见证者", "recipient": "接收者", "experiencer": "经历者", "host": "组织或接待者"}
ORDINAL = {"possible": 0, "probable": 1, "supported": 2}


def valid_local_anchors(anchors, episode, sources):
    """A literal, observed anchor in this episode's originating thread."""
    origin = sources.get(episode.get("source_id"))
    if not origin or not anchors:
        return False
    thread = strict.thread_id(origin)
    for a in anchors:
        source = sources.get(a.get("source_id"))
        observed = strict.source_text(source, a.get("field")) if source else None
        if (source is None or strict.thread_id(source) != thread or observed is None
                or not a.get("quote") or str(a["quote"]) not in observed):
            return False
    return True


def bound_actual_roles(episode, sources):
    """Do not convert intended/unresolved participants into actual participants."""
    records = []
    for role in episode.get("roles", []):
        if role.get("actor_id") is None or role.get("participation") != "actual":
            continue
        if not valid_local_anchors(role.get("anchors", []), episode, sources):
            continue
        level = min(strict.binding_level(role.get("basis"), strict.CompilerConfig()), strict.LEVEL[episode["support"]])
        if level < 1:
            continue
        records.append({"actor_id": role["actor_id"], "role": role["role"], "action": role["action"],
                        "basis": role["basis"], "participation": "actual", "ordinal_support": strict.STATUS[level],
                        "anchors": copy.deepcopy(role["anchors"]),
                        "source_ids": sorted(strict.anchor_sources(role["anchors"]))})
    return records


def semantic_time_context(episode, sources):
    """Retain a quoted local semantic label even when calendar dates are unknown.

    This does not infer a date, translate a paraphrase, or move the label to a
    different episode. A label must occur inside an actual cited quote.
    """
    t = episode.get("time", {})
    label = t.get("label")
    if not isinstance(label, str) or not label.strip() or t.get("basis") == "posting_only":
        return None
    if t.get("scope_episode_id") != episode["id"]:
        return None
    anchors = t.get("anchors", [])
    if not valid_local_anchors(anchors, episode, sources):
        return None
    if not any(label in str(a["quote"]) for a in anchors):
        return None
    return {"label": label, "scope_episode_id": episode["id"], "raw_time_basis": t.get("basis"),
            "phase": t.get("phase", "unspecified"), "anchors": copy.deepcopy(anchors),
            "anchor_source_ids": sorted(strict.anchor_sources(anchors)),
            "scope": "Verbatim semantic period/life-stage context. Does not establish any previously unknown calendar date."}


def _append_anchor_sources(claim, proofs, anchors):
    ids = strict.anchor_sources(anchors)
    base_anchors = set(claim_anchor_ids(claim))
    claim["anchor_source_ids"] = sorted(base_anchors | ids)
    claim["source_ids"] = sorted(set(claim.get("source_ids", [])) | ids)
    for proof in proofs:
        proof["source_ids"] = sorted(set(proof.get("source_ids", [])) | ids)


def enrich_compiled_result(compiled, graph, packet, preservation=PreservationConfig()):
    """Pure preservation pass over an existing V2 result and its saved extraction."""
    world = strict.unwrap(packet)
    out = copy.deepcopy(compiled)
    sources = {s["id"]: s for s in world["sources"]}
    episodes = {e["id"]: e for e in graph["episodes"]}
    counts = Counter()
    changes, limitations = [], []
    for container in ("claims", "possible_claims"):
        for claim in out.get(container, []):
            original_assertion = claim["assertion"]
            original_level = claim.get("epistemic")
            added_ids = set()
            change_kinds = []
            event_proofs = [p for p in claim.get("proofs", []) if p.get("route") == "episode_role"]
            local_ids = {p.get("role_episode_id") for p in event_proofs}
            if len(local_ids) == 1 and next(iter(local_ids)) in episodes:
                eid = next(iter(local_ids))
                episode = episodes[eid]
                local_proofs = [p for p in event_proofs if p.get("role_episode_id") == eid]
                claim["local_event_context"] = {"episode_id": eid, "label": episode["label"],
                                                "source_id": episode["source_id"],
                                                "anchors": copy.deepcopy(episode["anchors"]),
                                                "label_asserted_as_new_fact": False}
                counts["raw_event_labels_retained_as_metadata"] += 1
                roles = bound_actual_roles(episode, sources)
                value = claim.get("value", {})
                own = [r for r in roles if r["actor_id"] == claim["target_id"] and isinstance(value, dict)
                       and r["role"] == value.get("role") and r["action"] == value.get("action")]
                if preservation.co_participants and own:
                    seen, others = set(), []
                    for r in roles:
                        key = (r["actor_id"], r["role"], r["action"])
                        if r["actor_id"] == claim["target_id"] or key in seen:
                            continue
                        seen.add(key)
                        others.append(r)
                    if others:
                        claim["value"]["co_participants"] = [{k: r[k] for k in ("actor_id", "role", "action")} for r in others]
                        claim["co_participant_evidence"] = copy.deepcopy(others)
                        anchors = [a for r in others for a in r["anchors"]]
                        _append_anchor_sources(claim, local_proofs, anchors)
                        added_ids |= strict.anchor_sources(anchors)
                        for p in local_proofs:
                            p["co_participant_bindings"] = copy.deepcopy(others)
                        # A composite claim cannot be stronger than any added
                        # participant binding. It is never upgraded by this pass.
                        if original_level in ORDINAL:
                            level = min([ORDINAL[original_level], *[ORDINAL[r["ordinal_support"]] for r in others]])
                            claim["epistemic"] = strict.STATUS[level]
                        fragment = "；同一事件中，" + "，".join(f"{r['actor_id']}（{ROLE_LABELS.get(r['role'], r['role'])}）{r['action']}" for r in others)
                        claim["assertion"] = claim["assertion"].rstrip("。") + fragment + "。"
                        change_kinds.append("local_actual_co_participants_preserved")
                        counts["claims_with_co_participants_restored"] += 1
                        counts["co_participant_role_records_restored"] += len(others)
                if preservation.semantic_time_context:
                    context = semantic_time_context(episode, sources)
                    if context is not None:
                        claim["semantic_time_context"] = context
                        if claim.get("time_label") is None:
                            claim["time_label"] = context["label"]
                            counts["semantic_time_labels_restored"] += 1
                            change_kinds.append("anchored_semantic_time_label_restored")
                        if context["label"] not in claim["assertion"]:
                            claim["assertion"] = claim["assertion"].rstrip("。") + f"（原文语境：“{context['label']}”）。"
                        _append_anchor_sources(claim, local_proofs, context["anchors"])
                        added_ids |= set(context["anchor_source_ids"])
                        for p in local_proofs:
                            p["semantic_time_episode_id"] = eid
                            p["semantic_time_anchor_source_ids"] = context["anchor_source_ids"]
                    elif episode.get("time", {}).get("label"):
                        limitations.append({"claim_id": claim.get("id"), "episode_id": eid,
                                            "kind": "semantic_time_label_not_mechanically_bound",
                                            "reason": "Need non-posting-only label, exact local scope, local literal anchors and label inside an anchor quote."})
            elif len(local_ids) > 1:
                limitations.append({"claim_id": claim.get("id"), "kind": "multiple_local_episode_scopes",
                                    "episode_ids": sorted(local_ids),
                                    "reason": "No union of participants or semantic periods across distinct local episode records."})

            literal_proofs = [p for p in claim.get("proofs", []) if p.get("route") == "literal_profile"]
            if literal_proofs:
                literal_ids = {sid for p in literal_proofs for sid in p.get("source_ids", [])}
                if len(literal_ids) == 1:
                    source = sources.get(next(iter(literal_ids)))
                    if source and source.get("kind") == "profile_field":
                        source_type = source.get("source_type")
                        if source_type not in {"self_declared", "platform_displayed"}:
                            claim["literal_profile_provenance"] = {"raw_source_type": source_type, "description": "公开主页显示，字段来源类型未确认"}
                            claim["attribute"] = f"public_profile_display:{source['field']}"
                            claim["assertion"] = f"{claim['target_id']} 的公开主页显示 {source['field']} 字段为 {source['value']}。"
                            claim["canonical_group"] = f"{claim['target_id']}:{claim['attribute']}:{json.dumps(claim['value'], ensure_ascii=False, sort_keys=True)}"
                            change_kinds.append("unknown_profile_origin_wording_corrected")
                            counts["unknown_profile_origin_wording_corrected"] += 1
            if change_kinds or original_assertion != claim["assertion"] or original_level != claim.get("epistemic"):
                claim["compiler_v3_preservation"] = {"upstream_assertion": original_assertion,
                                                     "upstream_epistemic": original_level,
                                                     "changes": change_kinds,
                                                     "new_anchor_source_ids": sorted(added_ids)}
                changes.append({"claim_id": claim.get("id"), "container": container, "changes": change_kinds,
                                "before_assertion": original_assertion, "after_assertion": claim["assertion"],
                                "before_epistemic": original_level, "after_epistemic": claim.get("epistemic")})
    out["upstream_schema_version"] = out.get("schema_version")
    out["schema_version"] = "compiled-source-graph-v3"
    out["compiler_v3_config"] = asdict(preservation)
    out["preservation_report"] = {"counts": dict(counts), "changes": changes, "limitations": limitations,
                                  "scope": "Only already-extracted, same-local-episode content is added. No new semantic inference, gold label or new model call."}
    out.setdefault("activation", {}).update({f"v3_{k}": v for k, v in counts.items()})
    out = postprocess_prediction(out, world, preservation.citation_mode, preservation.epistemic_policy)
    return out


def compile_graph(graph, packet, projection=v2.ProjectionConfig(), preservation=PreservationConfig(),
                  base_config=strict.CompilerConfig(), require_relation_coverage=True):
    compiled = v2.compile_graph(graph, packet, projection, base_config, require_relation_coverage)
    return enrich_compiled_result(compiled, graph, packet, preservation)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--graph", required=True)
    parser.add_argument("--packet", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--mode", choices=["strict_v1", "semantic_overlap", "family_prior"], default="semantic_overlap")
    parser.add_argument("--citation-mode", choices=["native", "thread_closure"], default="thread_closure")
    parser.add_argument("--epistemic-policy", choices=["native", "supported_to_probable"], default="native")
    parser.add_argument("--no-co-participants", action="store_true")
    parser.add_argument("--no-semantic-time-context", action="store_true")
    parser.add_argument("--allow-partial-relations", action="store_true", help="Only for isolated mechanism fixtures")
    args = parser.parse_args()
    graph, packet = json.loads(Path(args.graph).read_text()), json.loads(Path(args.packet).read_text())
    config = PreservationConfig(not args.no_co_participants, not args.no_semantic_time_context, args.citation_mode, args.epistemic_policy)
    result = compile_graph(graph, packet, v2.ProjectionConfig(mode=args.mode), config,
                           require_relation_coverage=not args.allow_partial_relations)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"output": str(path), "preservation": result["preservation_report"]["counts"],
                      "citation_policy": result["citation_context_policy"],
                      "epistemic_changes": len(result["epistemic_output_policy"]["changes_in_this_application"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
