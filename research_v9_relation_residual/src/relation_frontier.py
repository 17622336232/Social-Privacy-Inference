"""Public-only relationship frontier features and transparent acquisition priority.

No unopened account text, latent role, true exposure or future profile gain is accepted.
Observed-activity nulls are descriptive and already present in V8; not causal exposure.
Optional fitted ranking targets *personal-tie labels* on declared development worlds.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from corpus_materialize import PUBLIC_RECORD_KEYS
from relation_residual import checked_score, predict_relation_residual

FEATURE_NAMES = ("host_threads", "addressed_reply_threads", "reverse_reply_threads",
                 "reciprocity", "persistence_months", "host_excess", "reply_excess",
                 "visible_target_references", "visible_copresence_cues", "visible_role_cues",
                 "independent_visible_threads")
COPRESENCE = re.compile(r"一起|咱们|我们|碰面|见面|见到|上次|那天|we\b|together\b|met\b", re.I)
ROLE_CUE = re.compile(r"同事|同学|室友|老师|同桌|堂[兄姐弟妹]|表[兄姐弟妹]|哥哥|姐姐|弟弟|妹妹|爸|妈|colleague|coworker|classmate|roommate|sibling|cousin", re.I)


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_acquired_packet(packet):
    if packet.get("truncated") is not False:
        raise ValueError("Acquired packet must declare full untruncated coverage")
    required = {"world_id", "acquired_accounts", "visible_identities", "records", "truncated", "acquisition_ledger"}
    if set(packet) != required:
        raise ValueError("Only the public acquisition-session packet is accepted")
    actors = {a["actor_id"]: a for a in packet["visible_identities"]}
    if len(actors) != len(packet["visible_identities"]):
        raise ValueError("Duplicate visible actor")
    if any(set(a) != {"actor_id", "display_name", "handle"} for a in actors.values()):
        raise ValueError("Nonpublic actor metadata in packet")
    records = {}
    for row in packet["records"]:
        if set(row) != PUBLIC_RECORD_KEYS or row["record_id"] in records:
            raise ValueError("Nonpublic metadata or duplicate public record")
        if row["author_id"] not in actors or row["host_actor_id"] not in actors:
            raise ValueError("Unknown public record actor")
        if row["host_actor_id"] not in packet["acquired_accounts"]:
            raise ValueError("Unvisited account text cannot enter the acquired packet")
        if not isinstance(row["text"], str) or not row["text"].strip():
            raise ValueError("Missing public text")
        records[row["record_id"]] = row
    ledger_accounts = [row["actor_id"] for row in packet["acquisition_ledger"]]
    if set(ledger_accounts) != set(packet["acquired_accounts"]):
        raise ValueError("Acquisition ledger/account mismatch")
    return actors, records


def _residual(observed, expected):
    expected = max(expected, 1e-9)
    if not observed:
        return -math.sqrt(2 * expected)
    return math.copysign(math.sqrt(max(0, 2 * (observed * math.log(observed / expected) - observed + expected))), observed - expected)


def _pair_counts(records):
    host, reply = defaultdict(set), defaultdict(set)
    for row in records.values():
        if row["record_type"] != "comment":
            continue
        author, account = row["author_id"], row["host_actor_id"]
        thread = row["post_id"]
        if author != account:
            host[(author, account)].add(thread)
        parent = records.get(row["parent_record_id"])
        if parent and parent["author_id"] != author:
            reply[(author, parent["author_id"])].add(thread)
    return host, reply


def _expected(pair_sets, source, target):
    outgoing, incoming = Counter(), Counter()
    for (a, b), threads in pair_sets.items():
        outgoing[a] += len(threads)
        incoming[b] += len(threads)
    return outgoing[source] * incoming[target] / max(1, sum(outgoing.values()))


def reader_pair_scores(reader, actor_ids, target_ids):
    """Retain actual scores; missing pairs never receive invented defaults.

    Compact matrices and lossless normalized relation rows are supported. Each
    supplied score representation must cover the current visible pairs. This is
    a representation check, not an attestation of model execution provenance.
    """
    reader = reader or {}
    expected = {(a, t) for a in actor_ids for t in target_ids if a != t}
    scores = {}
    matrix = reader.get("acquaintance")
    if matrix is not None:
        sources, targets, values = (matrix.get(k) for k in ("source_order", "target_order", "scores"))
        if (not isinstance(sources, list) or not isinstance(targets, list)
                or len(sources) != len(set(sources)) or len(targets) != len(set(targets))
                or set(sources) != set(actor_ids) or targets != list(target_ids)
                or not isinstance(values, list) or len(values) != len(sources)):
            raise ValueError("Actual reader matrix must cover current visible actors and ordered targets")
        for source, row in zip(sources, values):
            if not isinstance(row, list) or len(row) != len(targets):
                raise ValueError("Incomplete actual reader matrix")
            for target, value in zip(targets, row):
                if source == target:
                    if value is not None:
                        raise ValueError("Self scores must be null")
                else:
                    if value is None or isinstance(value, bool):
                        raise ValueError("Every nonself pair needs its actual reader score")
                    scores[(source, target)] = checked_score(value)
    normalized = {}
    for row in reader.get("relations", []):
        if "acquaintance_score" not in row:
            continue
        key = row["source_id"], row["target_id"]
        if key not in expected or key in normalized:
            raise ValueError("Unexpected or duplicate normalized reader score")
        if row["acquaintance_score"] is None or isinstance(row["acquaintance_score"], bool):
            raise ValueError("Missing actual normalized reader score")
        normalized[key] = checked_score(row["acquaintance_score"])
    if normalized:
        if set(normalized) != expected:
            raise ValueError("Normalized scores must cover every current visible pair")
        if scores and scores != normalized:
            raise ValueError("Compact and normalized actual reader scores disagree")
        scores = normalized
    if matrix is not None and set(scores) != expected:
        raise ValueError("Actual reader scores are incomplete")
    return scores


def extract_frontier(packet, target_ids, role_reader=None, *, include_visited=False):
    """Return every visible unvisited identity × target, with evidence provenance.

    Features use all records in the acquired packet. Reader distributions are retained
    verbatim and may be used by an external profile reader; they do not create links.
    """
    actors, records = validate_acquired_packet(packet)
    targets = list(dict.fromkeys(target_ids))
    if not targets or not set(targets) <= set(actors):
        raise ValueError("Targets must be visible identities")
    if not set(targets) <= set(packet["acquired_accounts"]):
        raise ValueError("Target seed archives must be acquired before discovery")
    host, reply = _pair_counts(records)
    candidates = sorted(set(actors) if include_visited else set(actors) - set(packet["acquired_accounts"]))
    gpt_scores = reader_pair_scores(role_reader, actors, targets)
    reader_relations = {}
    for relation in (role_reader or {}).get("relations", []):
        key = relation["source_id"], relation["target_id"]
        if key[0] not in actors or key[1] not in targets:
            raise ValueError("Reader role distribution refers to an unobserved candidate/target")
        if key in reader_relations:
            raise ValueError("Duplicate reader relation pair")
        reader_relations[key] = copy.deepcopy(relation)
    rows = []
    for candidate in candidates:
        own = [r for r in records.values() if r["author_id"] == candidate]
        for target in targets:
            if candidate == target:
                continue
            pair_records = []
            for row in records.values():
                parent = records.get(row["parent_record_id"])
                endpoints = {row["author_id"], row["host_actor_id"]}
                if parent:
                    endpoints.add(parent["author_id"])
                if candidate in endpoints and target in endpoints:
                    pair_records.append(row)
            target_names = [actors[target]["handle"], actors[target]["display_name"], target]
            target_names = [name for name in target_names if isinstance(name, str) and len(name) >= 2]
            refs = [r for r in own if any(name in r["text"] for name in target_names)]
            cue_rows = [r for r in pair_records if COPRESENCE.search(r["text"])]
            role_rows = [r for r in pair_records if ROLE_CUE.search(r["text"])]
            forward, reverse = len(reply.get((candidate, target), [])), len(reply.get((target, candidate), []))
            host_count = len(host.get((candidate, target), []))
            features = {"host_threads": float(host_count), "addressed_reply_threads": float(forward),
                        "reverse_reply_threads": float(reverse), "reciprocity": float(min(forward, reverse)),
                        "persistence_months": float(len({r["at"][:7] for r in pair_records})),
                        "host_excess": _residual(host_count, _expected(host, candidate, target)),
                        "reply_excess": _residual(forward, _expected(reply, candidate, target)),
                        "visible_target_references": float(len(refs)),
                        "visible_copresence_cues": float(len(cue_rows)), "visible_role_cues": float(len(role_rows)),
                        "independent_visible_threads": float(len({r["post_id"] for r in pair_records}))}
            rows.append({"world_id": packet["world_id"], "source_id": candidate, "target_id": target,
                         "features": features, "public_evidence_ids": sorted({r["record_id"] for r in pair_records + refs}),
                         "visible_reference_ids": sorted(r["record_id"] for r in refs),
                         "visible_copresence_cue_ids": sorted(r["record_id"] for r in cue_rows),
                         "visible_role_cue_ids": sorted(r["record_id"] for r in role_rows),
                         "gpt_acquaintance_score": gpt_scores.get((candidate, target)),
                         "reader_relation": reader_relations.get((candidate, target))})
    return {"schema_version": "v9-public-relation-frontier-v1", "world_id": packet["world_id"],
            "acquired_scope_sha256": _digest(packet), "target_ids": targets,
            "acquired_accounts": list(packet["acquired_accounts"]), "rows": rows,
            "limits": ["Public activity proxies are not feed impressions or causal exposure estimates.",
                       "Lexical co-presence and role cues are candidates, not semantic relationship proof.",
                       "No unvisited account text, hidden role or unseen profile gain is available."]}


def _vector(features):
    if set(features) != set(FEATURE_NAMES):
        raise ValueError("Frontier learner accepts the exact public feature schema only")
    values = [float(features[key]) for key in FEATURE_NAMES]
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Nonfinite public feature")
    return values


def fit_frontier_ranker(rows, declared_world_ids, *, purpose="development", ridge=1., steps=1000):
    """Optional CPU logistic personal-tie ranking; never trains on profile gain.

    Rows must contain exactly world_id/source_id/target_id/features/personal_tie_label.
    Declare development IDs explicitly. Historical fits remain diagnostic.
    """
    if purpose not in {"development", "historical_diagnostic"} or not rows:
        raise ValueError("Declare development or historical diagnostic purpose")
    declared = {str(w) for w in declared_world_ids}
    required = {"world_id", "source_id", "target_id", "features", "personal_tie_label"}
    if any(set(row) != required or str(row["world_id"]) not in declared for row in rows):
        raise ValueError("Unexpected training fields or undeclared development world")
    if any(row["personal_tie_label"] not in (0, 1) for row in rows):
        raise ValueError("Only binary personal-tie labels are accepted")
    if len({(r["world_id"], r["source_id"], r["target_id"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate development pair")
    if set(row["personal_tie_label"] for row in rows) != {0, 1}:
        raise ValueError("Both personal-tie classes are required")
    if not math.isfinite(ridge) or ridge <= 0 or not isinstance(steps, int) or steps <= 0:
        raise ValueError("Invalid fitting parameters")
    x = np.asarray([_vector(row["features"]) for row in rows])
    counts = Counter(str(row["world_id"]) for row in rows)
    weights = np.asarray([1. / counts[str(row["world_id"])] for row in rows])
    weights /= weights.sum()
    mean = (x * weights[:, None]).sum(0)
    scale = np.sqrt(((x - mean) ** 2 * weights[:, None]).sum(0))
    scale = np.where(scale > 1e-9, scale, 1.)
    x = np.column_stack([np.ones(len(rows)), (x - mean) / scale])
    y = np.asarray([row["personal_tie_label"] for row in rows])
    beta = np.zeros(x.shape[1])
    for _ in range(steps):
        prediction = 1 / (1 + np.exp(-np.clip(x @ beta, -35, 35)))
        penalty = beta.copy(); penalty[0] = 0
        gradient = x.T @ ((prediction - y) * weights) + ridge * penalty / len(rows)
        beta -= .1 * gradient
    return {"schema_version": "v9-public-tie-logistic-v1", "purpose": purpose,
            "feature_names": list(FEATURE_NAMES), "means": mean.tolist(), "scales": scale.tolist(),
            "coefficients": beta.tolist(), "training_world_ids": sorted(counts), "declared_world_ids": sorted(declared),
            "training_target": "personal_tie_label", "profile_gain_labels_used": False,
            "calibrated_probability_verified": False, "validated": False,
            "ridge": ridge, "steps": steps, "rows": len(rows)}


def rank_frontier(frontier, model=None, *, correction_strength=1.):
    """Rank *accounts* using visible relation evidence, no hidden disclosure gain.

    Actual reader scores are the default when supplied. A residual model keeps
    those scores as its offset; zero correction is the exact score baseline.
    Without a reader, the declared engineering heuristic remains available.
    All rows remain available. Max across targets avoids duplicate account visits.
    """
    ranked = []
    for row in frontier["rows"]:
        if row["source_id"] in frontier["acquired_accounts"]:
            continue
        f = row["features"]
        _vector(f)
        gpt_score = row.get("gpt_acquaintance_score")
        if model is None:
            score = checked_score(gpt_score) if gpt_score is not None else (math.log1p(f["addressed_reply_threads"]) + math.log1p(f["reverse_reply_threads"])
                     + .5 * math.log1p(f["reciprocity"]) + .25 * math.log1p(f["persistence_months"])
                     + .25 * max(0, f["reply_excess"]) + .1 * max(0, f["host_excess"]))
            score_policy = "actual GPT acquaintance score" if gpt_score is not None else "declared observed-relation heuristic"
        elif model.get("schema_version") == "v9-gpt-residual-logit-v1":
            if model.get("purpose") != "development":
                raise ValueError("Historical diagnostic model cannot select V9 acquisitions")
            if gpt_score is None:
                raise ValueError("GPT-residual acquisition requires an actual reader score for every candidate pair")
            score = predict_relation_residual(model, gpt_score, f, strength=correction_strength)
            score_policy = "development-supervised public correction to actual GPT score"
        else:
            if model.get("schema_version") != "v9-public-tie-logistic-v1":
                raise ValueError("Unknown frontier model")
            if model.get("feature_names") != list(FEATURE_NAMES):
                raise ValueError("Frontier model schema mismatch")
            if model.get("purpose") != "development":
                raise ValueError("Historical diagnostic model cannot select V9 acquisitions")
            vector = (np.asarray(_vector(f)) - np.asarray(model["means"])) / np.asarray(model["scales"])
            logit = float(model["coefficients"][0] + np.asarray(model["coefficients"][1:]) @ vector)
            score = 1. / (1. + math.exp(-max(-35, min(35, logit))))
            score_policy = "development-supervised standalone public personal-tie ranking"
        ranked.append({**copy.deepcopy(row), "relationship_priority": score,
                       "score_policy": score_policy,
                       "baseline_relative_score_change": score - gpt_score if gpt_score is not None else None,
                       "observed_disclosure_tiebreak": f["visible_target_references"],
                       "visible_source_diversity_tiebreak": f["independent_visible_threads"]})
    best = {}
    for row in ranked:
        key = (row["relationship_priority"], row["observed_disclosure_tiebreak"], row["visible_source_diversity_tiebreak"])
        previous = best.get(row["source_id"])
        if previous is None or key > previous[0]:
            best[row["source_id"]] = key, row
    accounts = [row for _, row in sorted(best.values(), key=lambda value: tuple(-v for v in value[0]) + (value[1]["source_id"],))]
    return {"schema_version": "v9-frontier-priority-v1", "world_id": frontier["world_id"],
            "acquired_scope_sha256": frontier["acquired_scope_sha256"], "ranked_accounts": accounts,
            "all_target_rows": ranked,
            "policy": "; ".join(sorted({r["score_policy"] for r in ranked})) or "no visible unvisited accounts",
            "model_sha256": _digest(model) if model else None, "unseen_profile_gain_predicted": False,
            "correction_strength": correction_strength if model and model.get("schema_version") == "v9-gpt-residual-logit-v1" else None,
            "calibrated_probability_claimed": False, "optimality_claimed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--targets", nargs="+", required=True)
    parser.add_argument("--reader", type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    read = lambda path: json.loads(path.read_text())
    frontier = extract_frontier(read(args.packet), args.targets, read(args.reader) if args.reader else None)
    result = rank_frontier(frontier, read(args.model) if args.model else None)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
