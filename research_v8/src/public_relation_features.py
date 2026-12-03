"""Relationship statistics from acquired public records only.

The null preserves observed author activity and thread size within public time
strata. It is not a model of actual feed impressions, nor a causal effect of ties.
No latent relationship, generator exposure log, or unseen account is consumed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path


FEATURE_NAMES = ["host_excess", "reply_excess", "host_reciprocity", "reply_reciprocity", "time_persistence"]


def logit(p):
    p = min(1 - 1e-6, max(1e-6, float(p)))
    return math.log(p / (1 - p))


def sigmoid(x):
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    z = math.exp(x)
    return z / (1 + z)


def quarter(value):
    if not value or len(str(value)) < 7:
        return "unknown"
    value = str(value)
    try:
        return f"{value[:4]}Q{(int(value[5:7]) - 1) // 3 + 1}"
    except ValueError:
        return "unknown"


def records(packet):
    sources = packet["sources"]
    by_id = {s["id"]: s for s in sources}
    if len(by_id) != len(sources):
        raise ValueError("Repeated public source id")
    rows, exclusions = [], Counter()
    for source in sources:
        if source.get("kind") != "comment":
            continue
        author, host = source.get("author_id"), source.get("host_id")
        post = by_id.get(source.get("post_id"), {})
        if not host:
            host = post.get("author_id") or post.get("host_id")
        if not author or not host:
            exclusions["missing_author_or_host"] += 1
            continue
        # Author's own comments do not create author→host interpersonal engagement.
        if author == host:
            exclusions["host_self_comments"] += 1
            # Keep explicit responses by hosts, which are genuine addressed edges.
        parent = by_id.get(source.get("reply_to_comment_id"), {})
        parent_author = parent.get("author_id")
        explicit = source.get("reply_to_author_id")
        reply = explicit or parent_author
        if explicit and parent_author and explicit != parent_author:
            exclusions["conflicting_reply_metadata"] += 1
            reply = None
        if reply == author:
            reply = None
        dt = source.get("date") or post.get("date")
        rows.append({"source_id": source["id"], "author": author, "host": host,
                     "thread": source.get("post_id"), "reply": reply,
                     "quarter": quarter(dt), "date": dt,
                     "host_edge_eligible": author != host})
    return rows, dict(exclusions)


def thread_counts(rows, authors=None, channel="host"):
    pairs = defaultdict(set)
    for i, row in enumerate(rows):
        author = authors[i] if authors is not None else row["author"]
        recipient = row["host"] if channel == "host" else row["reply"]
        if recipient is not None and author != recipient:
            pairs[(author, recipient)].add(row["thread"])
    return {pair: len(threads) for pair, threads in pairs.items()}


def deviance_residual(observed, expected):
    expected = max(float(expected), 1e-9)
    if observed == 0:
        return -math.sqrt(2 * expected)
    value = 2 * (observed * math.log(observed / expected) - observed + expected)
    return (1 if observed >= expected else -1) * math.sqrt(max(0.0, value))


def analytical_null(counts):
    outgoing, incoming = Counter(), Counter()
    for (a, b), count in counts.items():
        outgoing[a] += count; incoming[b] += count
    total = sum(counts.values())
    def expectation(a, b):
        return outgoing[a] * incoming[b] / max(total, 1)
    return expectation, {"outgoing_thread_degree": dict(outgoing), "incoming_thread_degree": dict(incoming),
                         "edge_mass": total}


def permutation_null(rows, pairs, draws=64, seed=0):
    """Swap observed authors within quarter, retaining non-host constraints.

    This is a finite permutation diagnostic. Tail fractions are descriptive,
    not independent Monte Carlo p-values, and no unseen visibility is assumed.
    """
    eligible = [r for r in rows if r["host_edge_eligible"]]
    by_stratum = defaultdict(list)
    for i, row in enumerate(eligible):
        by_stratum[row["quarter"]].append(i)
    strata = [indices for indices in by_stratum.values() if len(indices) >= 2]
    authors = [r["author"] for r in eligible]
    original_counts = thread_counts(eligible)
    original_author_hist = Counter(authors)
    rng = random.Random(seed)
    samples = {pair: [] for pair in pairs}
    accepted, attempted = 0, 0
    def mix(steps):
        nonlocal accepted, attempted
        if not strata:
            return
        for _ in range(steps):
            group = rng.choice(strata)
            i, j = rng.sample(group, 2); attempted += 1
            if authors[i] == authors[j]:
                continue
            if authors[j] == eligible[i]["host"] or authors[i] == eligible[j]["host"]:
                continue
            authors[i], authors[j] = authors[j], authors[i]; accepted += 1
    mix(max(len(eligible) * 10, 1))
    for _ in range(draws):
        mix(max(len(eligible), 1))
        counts = thread_counts(eligible, authors)
        for pair in pairs:
            samples[pair].append(counts.get(pair, 0))
    if Counter(authors) != original_author_hist:
        raise AssertionError("Author activity changed under permutation")
    output = {}
    for pair, values in samples.items():
        mean = sum(values) / max(len(values), 1)
        variance = sum((x - mean) ** 2 for x in values) / max(len(values), 1)
        observed = original_counts.get(pair, 0)
        output[pair] = {"observed_host_threads": observed, "null_mean": mean,
                        "null_sd": math.sqrt(variance),
                        "standardized_excess": (observed - mean) / max(math.sqrt(variance), 0.5),
                        "upper_tail_fraction": (1 + sum(x >= observed for x in values)) / (len(values) + 1)}
    return output, {"draws": draws, "seed": seed, "accepted_swaps": accepted,
                    "attempted_swaps": attempted, "strata": "public calendar quarter",
                    "author_count_preserved": True, "post_slot_count_preserved": True,
                    "nonhost_constraint_preserved": True,
                    "meaning": "Observed-activity null; no causal exposure or calibrated significance claim."}


def extract_features(packet, permutations=0, seed=0):
    rows, exclusions = records(packet)
    actor_ids = {a["id"] for a in packet["actors"]}
    targets = packet.get("targets", sorted(actor_ids))
    # Match relation factors: source_id is the candidate; target_id is the
    # profiled target. Directional count arrays always follow source→target,
    # then target→source, even though the bounded fusion features are symmetric.
    pairs = {(other, target) for target in targets for other in actor_ids if other != target}
    directed_pairs = pairs | {(b, a) for a, b in pairs}
    host_counts = thread_counts(rows, channel="host")
    reply_counts = thread_counts(rows, channel="reply")
    host_expectation, host_margins = analytical_null(host_counts)
    reply_expectation, reply_margins = analytical_null(reply_counts)
    host_permuted, permutation_record = ({}, None)
    if permutations:
        host_permuted, permutation_record = permutation_null(rows, directed_pairs, permutations, seed)
    active_quarters = defaultdict(set)
    evidence_sources = defaultdict(set)
    for row in rows:
        if row["host_edge_eligible"]:
            pair = (row["author"], row["host"])
            active_quarters[pair].add(row["quarter"])
            evidence_sources[pair].add(row["source_id"])
        if row["reply"] is not None:
            evidence_sources[(row["author"], row["reply"])].add(row["source_id"])
    def directed_score(a, b, channel):
        counts = host_counts if channel == "host" else reply_counts
        count = counts.get((a, b), 0)
        expected = (host_expectation if channel == "host" else reply_expectation)(a, b)
        if channel == "host" and permutations:
            residual = host_permuted[(a, b)]["standardized_excess"]
        else:
            residual = deviance_residual(count, expected)
        # One rare encounter cannot receive the full repeated-contact score.
        shrinkage = count / (count + 2.0)
        return max(0.0, min(5.0, residual)) * shrinkage
    entries = []
    for a, b in sorted(pairs):
        h = [directed_score(a, b, "host"), directed_score(b, a, "host")]
        r = [directed_score(a, b, "reply"), directed_score(b, a, "reply")]
        periods = (active_quarters[(a, b)] | active_quarters[(b, a)]) - {"unknown"}
        vector = {"host_excess": max(h), "reply_excess": max(r),
                  "host_reciprocity": min(h), "reply_reciprocity": min(r),
                  "time_persistence": math.log1p(len(periods))}
        entries.append({"source_id": a, "target_id": b, "features": vector,
                        "host_threads": [host_counts.get((a, b), 0), host_counts.get((b, a), 0)],
                        "reply_threads": [reply_counts.get((a, b), 0), reply_counts.get((b, a), 0)],
                        "host_null_expectation": [host_expectation(a, b), host_expectation(b, a)],
                        "reply_null_expectation": [reply_expectation(a, b), reply_expectation(b, a)],
                        "public_quarters": sorted(periods),
                        "evidence_ids": sorted(evidence_sources[(a, b)] | evidence_sources[(b, a)]),
                        "host_permutation": [host_permuted.get((a, b)), host_permuted.get((b, a))] if permutations else None})
    canonical = json.dumps(packet["sources"], sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return {"schema_version": "public-contact-features-v1", "source_sha256": hashlib.sha256(canonical).hexdigest(),
            "input_scope": "acquired public records only", "entries": entries,
            "exclusions": exclusions, "host_margins": host_margins, "reply_margins": reply_margins,
            "permutation_null": permutation_record,
            "limits": ["Host participation is not an inferred addressee.",
                       "Source inventory is an acquired snapshot, not full-platform activity.",
                       "Positive residuals are descriptive evidence, not proof of acquaintance.",
                       "Unobserved interactions do not create a negative evidence term."]}


def fit_contact_calibrator(rows, l2=1.0, use_model=True, steps=1500, learning_rate=0.1):
    """Small supervised logistic calibration. Caller must supply DEV labels only.

    Required rows: {world_id, label, model_score, features}. Group validation and
    hyperparameter selection belong to the preregistered outer experiment.
    No score or fit is represented as training-free when this function is used.
    """
    names = (["model_logit"] if use_model else []) + FEATURE_NAMES
    vectors, labels = [], []
    for row in rows:
        vector = ([logit(row["model_score"])] if use_model else [])
        vector.extend(float(row["features"][name]) for name in FEATURE_NAMES)
        vectors.append(vector); labels.append(float(row["label"]))
    if not vectors or any(y not in {0.0, 1.0} for y in labels):
        raise ValueError("Need nonempty binary development labels")
    means = [sum(x[k] for x in vectors) / len(vectors) for k in range(len(names))]
    scales = [max((sum((x[k] - means[k]) ** 2 for x in vectors) / len(vectors)) ** 0.5, 1e-6) for k in range(len(names))]
    standardized = [[1.0] + [(x[k] - means[k]) / scales[k] for k in range(len(names))] for x in vectors]
    weights = [0.0] * (len(names) + 1)
    for _ in range(steps):
        gradient = [0.0] * len(weights)
        for x, y in zip(standardized, labels):
            difference = sigmoid(sum(w * z for w, z in zip(weights, x))) - y
            for k in range(len(weights)):
                gradient[k] += difference * x[k] / len(labels)
        for k in range(1, len(weights)):
            gradient[k] += l2 * weights[k] / len(labels)
        for k in range(len(weights)):
            weights[k] -= learning_rate * gradient[k]
    return {"schema_version": "development-logistic-calibrator-v1", "feature_names": names,
            "means": means, "scales": scales, "weights": weights, "l2": l2,
            "steps": steps, "learning_rate": learning_rate, "training_rows": len(rows),
            "training_world_ids": sorted({row["world_id"] for row in rows}),
            "use_model_score": use_model, "fit_requires_development_labels": True,
            "probability_calibration_verified": False}


def calibrated_score(model_score, features, calibrator):
    vector = ([logit(model_score)] if calibrator["use_model_score"] else [])
    vector.extend(float(features[name]) for name in FEATURE_NAMES)
    standardized = [1.0] + [(x - mean) / scale for x, mean, scale in zip(vector, calibrator["means"], calibrator["scales"])]
    return sigmoid(sum(w * x for w, x in zip(calibrator["weights"], standardized)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--permutations", type=int, default=0)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise FileExistsError(output)
    packet = json.loads(Path(args.packet).read_text())
    result = extract_features(packet, args.permutations, args.seed)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
