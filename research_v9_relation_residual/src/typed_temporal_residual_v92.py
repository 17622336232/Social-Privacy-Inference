"""Finite reader-supplied joint-scenario residual for seven profile queries.

This is an executable research candidate, not an established new algorithm or
a measured result. Its supplied scenarios approximate a much larger latent
relationship/binding space. Conditional field normalizers and the scenario
normalizer are computed exactly for that supplied finite family. Schema checks
do not certify that the reader's hypotheses are semantically coherent or that
its proposed mutually exclusive scenarios cover every real alternative.

No gold facts, private relation IDs, generator routes, or actor-index features
belong in prediction packets. Training labels enter a separate fit argument.
"""
from __future__ import annotations

import argparse
import copy
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

from attribute_query_evaluation import canonical_hash, validate_prediction, validate_queries


FIELDS = ("birth_year", "hometown", "education_institution", "attained_education",
          "current_city", "employer", "occupation")
ROLES = ("classmate", "coworker", "housemate", "parent_of", "child_of", "sibling",
         "partner", "friend", "no_personal_tie", "unknown")
MODES = ("full", "calibration_only", "no_relations", "untyped", "time_agnostic")
AGE_PAIRS = (("birth_year", "classmate", "near_age"),
         ("birth_year", "parent_of", "generation_gap"),
         ("birth_year", "child_of", "generation_gap"),
         ("birth_year", "sibling", "sibling_gap"))
TIME_CHANNELS = ("aligned", "historical_overlap", "disjoint", "unresolved")
TIME_PAIRS = (("education_institution", "classmate"), ("employer", "coworker"), ("current_city", "housemate"))
ORIGIN_PAIRS = (("hometown", "parent_of", "family_origin_affinity"),
                ("hometown", "child_of", "family_origin_affinity"),
                ("hometown", "sibling", "family_origin_affinity"))
PAIRS = AGE_PAIRS + ORIGIN_PAIRS + tuple((f, r, t) for f, r in TIME_PAIRS for t in TIME_CHANNELS)
FEATURES = tuple(["calibration:" + f for f in FIELDS] + ["training_marginal:" + f for f in FIELDS] +
                 ["direct:" + f + ":" + t for f in FIELDS for t in TIME_CHANNELS] +
                 ["relation:" + ":".join(p) for p in PAIRS] +
                 ["untyped:" + f + ":" + t for f in FIELDS for t in TIME_CHANNELS])
INDEX = {name: i for i, name in enumerate(FEATURES)}
DEGREES = {value: rank for rank, value in enumerate(("未完成小学", "小学", "初中", "高中", "专科", "本科", "硕士", "博士"))}
SCHEMA = "v92-joint-scenario-packet-1"
MODEL_SCHEMA = "v92-joint-scenario-residual-model-1"


def exact_keys(value, required, optional=(), *, label="object"):
    if not isinstance(value, dict) or not set(required) <= set(value) or set(value) - set(required) - set(optional):
        raise ValueError("Unexpected or missing keys in " + label)


def finite_probability(value, label="probability"):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("Invalid " + label)
    return float(value)


def sha_string(value):
    if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("Expected a lowercase SHA-256 digest")
    return value


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Explicit ISO timestamp required")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Timestamp timezone is required")
    return result.astimezone(timezone.utc)


def validate_interval(interval, snapshot):
    exact_keys(interval, ("start", "end", "end_status"), label="public interval")
    if interval["end_status"] not in {"known", "ongoing", "unknown"}:
        raise ValueError("Unknown interval endpoint status")
    start = timestamp(interval["start"]) if interval["start"] is not None else None
    end = timestamp(interval["end"]) if interval["end"] is not None else None
    if (interval["end_status"] == "known") != (end is not None):
        raise ValueError("Known end must have a date; ongoing/unknown must not")
    if start is not None and start > snapshot:
        raise ValueError("Future public applicability cannot be used")
    if end is not None and start is not None and end <= start:
        raise ValueError("Public intervals are nonempty half-open intervals")


def interval_contains(interval, at):
    if interval["start"] is None or timestamp(interval["start"]) > at:
        return False
    if interval["end_status"] == "unknown":
        return False
    return interval["end_status"] == "ongoing" or timestamp(interval["end"]) > at


def intervals_overlap(a, b):
    if a["start"] is None or b["start"] is None:
        return False
    if a["end_status"] == "unknown" or b["end_status"] == "unknown":
        return False
    end_a = timestamp(a["end"]) if a["end"] is not None else datetime.max.replace(tzinfo=timezone.utc)
    end_b = timestamp(b["end"]) if b["end"] is not None else datetime.max.replace(tzinfo=timezone.utc)
    return max(timestamp(a["start"]), timestamp(b["start"])) < min(end_a, end_b)


def default_config(mode="full"):
    if mode not in MODES:
        raise ValueError("Unknown ablation")
    return {"mode": mode, "smoothing_epsilon": 1e-4, "ridge": .01,
            "baseline_distance": .05, "maximum_scenarios": 128,
            "maxiter": 300, "coefficient_bound": 4.0, "marginal_prior_strength": 1.0}


def checked_config(config):
    required = set(default_config())
    exact_keys(config, required, label="model config")
    if config["mode"] not in MODES:
        raise ValueError("Unknown ablation")
    eps = config["smoothing_epsilon"]
    if not isinstance(eps, (int, float)) or not math.isfinite(eps) or not 0 < eps < .1:
        raise ValueError("Fixed nonzero-branch smoothing must be explicit and small")
    for key in ("ridge", "baseline_distance", "coefficient_bound", "marginal_prior_strength"):
        if not isinstance(config[key], (int, float)) or not math.isfinite(config[key]) or config[key] < 0:
            raise ValueError("Invalid regularization or bound")
    if config["coefficient_bound"] <= 0:
        raise ValueError("Positive coefficient bound required")
    if config["marginal_prior_strength"] <= 0:
        raise ValueError("A positive fixed public-prior mass prevents zero learned marginal support")
    for key in ("maximum_scenarios", "maxiter"):
        if isinstance(config[key], bool) or not isinstance(config[key], int) or config[key] < 1:
            raise ValueError("Invalid finite computation limit")
    return dict(config)


def _quoted_sources(evidence, sources):
    if not isinstance(evidence, list) or not evidence:
        raise ValueError("Every observation/relation needs actual public evidence")
    ids = set()
    for row in evidence:
        exact_keys(row, ("source_id", "quote"), label="evidence quotation")
        if row["source_id"] not in sources or not isinstance(row["quote"], str) or not row["quote"]:
            raise ValueError("Unknown source or empty quote")
        if row["quote"] not in sources[row["source_id"]]["text"]:
            raise ValueError("Evidence quote is not an exact public substring")
        ids.add(row["source_id"])
    return ids


def _validate_packet(packet, config):
    exact_keys(packet, ("schema_version", "queries", "public_ontology", "baseline_prediction", "evidence", "public_prior", "lineage"), label="prediction packet")
    if packet["schema_version"] != SCHEMA:
        raise ValueError("Wrong packet version")
    query_packet = packet["queries"]
    exact_keys(query_packet, ("world_id", "archive_sha256", "ontology_sha256", "snapshot_at", "construction_receipt_sha256", "queries"), label="query packet")
    queries = validate_queries(query_packet)
    for row in queries.values():
        exact_keys(row, ("query_id", "target_id", "field", "scope", "values"), label="query")
        if row["field"] not in FIELDS:
            raise ValueError("Only seven declared profile fields are allowed")
    domains, target_queries = {}, defaultdict(dict)
    for qid, row in queries.items():
        field = row["field"]
        if field in target_queries[row["target_id"]]:
            raise ValueError("A field cannot be repeated under another scope")
        target_queries[row["target_id"]][field] = qid
        if field in domains and domains[field] != row["values"]:
            raise ValueError("All targets must share the same complete public vocabulary")
        domains[field] = row["values"]
    if any(set(rows) != set(FIELDS) for rows in target_queries.values()):
        raise ValueError("Every target requires the full seven-field grid")
    ontology = packet["public_ontology"]
    if not isinstance(ontology, dict) or canonical_hash(ontology) != query_packet["ontology_sha256"]:
        raise ValueError("Full frozen public ontology must match the query commitment")
    declared_domains = {r["field"]: r["values"] for r in ontology.get("fields", [])}
    declared_scopes = {r["field"]: r["scope"] for r in ontology.get("fields", [])}
    if len(ontology.get("fields", [])) != len(FIELDS) or declared_domains != domains:
        raise ValueError("Every query must use its complete frozen public domain")
    if any(r["scope"] != declared_scopes[r["field"]] for r in queries.values()):
        raise ValueError("Query scope cannot silently change from the public ontology")
    baseline = packet["baseline_prediction"]
    exact_keys(baseline, ("query_packet_sha256", "probabilities"), label="actual baseline output")
    for row in baseline["probabilities"]:
        exact_keys(row, ("query_id", "p"), ("default_probability", "reason", "evidence_ids"), label="actual baseline row")
    probabilities = validate_prediction(query_packet, baseline)
    exact_keys(packet["public_prior"], FIELDS, label="fixed public smoothing prior")
    for field, probs in packet["public_prior"].items():
        if set(probs) != set(domains[field]) or any(finite_probability(p) <= 0 for p in probs.values()):
            raise ValueError("Public smoothing prior must have full strictly positive support")
        if not math.isclose(sum(probs.values()), 1, abs_tol=1e-8, rel_tol=0):
            raise ValueError("Public prior mass must sum to one")
    ev = packet["evidence"]
    exact_keys(ev, ("archive_sha256", "public_actor_ids", "sources", "observations", "target_hypotheses", "scenario_prior_assumption"), label="public evidence")
    if ev["archive_sha256"] != query_packet["archive_sha256"]:
        raise ValueError("Evidence and queries must refer to the same acquired archive")
    if ev["scenario_prior_assumption"] not in {"reader_supplied_joint", "declared_product_of_reader_marginals", "engineering_fixture"}:
        raise ValueError("Finite scenario construction assumption is required")
    actors = ev["public_actor_ids"]
    if len(actors) != len(set(actors)) or not all(isinstance(a, str) and a for a in actors) or not set(target_queries) <= set(actors):
        raise ValueError("Invalid public identities")
    at = timestamp(query_packet["snapshot_at"])
    sources = {}
    for row in ev["sources"]:
        exact_keys(row, ("source_id", "author_id", "host_actor_id", "at", "text"), label="public source")
        if row["source_id"] in sources or row["author_id"] not in actors or row["host_actor_id"] not in actors:
            raise ValueError("Duplicate source or nonpublic author/host")
        if timestamp(row["at"]) > at or not isinstance(row["text"], str) or not row["text"]:
            raise ValueError("Future or empty public source")
        sources[row["source_id"]] = row
    observations, observed_sources = {}, {}
    for row in ev["observations"]:
        exact_keys(row, ("observation_id", "subject_candidates", "field", "value_weights", "unresolved_mass", "scope", "interval", "evidence"), label="public attribute observation")
        oid = row["observation_id"]
        if oid in observations or row["field"] not in FIELDS:
            raise ValueError("Duplicate observation or undeclared field")
        if not row["subject_candidates"] or not set(row["subject_candidates"]) <= set(actors) or len(row["subject_candidates"]) != len(set(row["subject_candidates"])):
            raise ValueError("Observation subjects must be public candidates")
        if not set(row["value_weights"]) <= set(domains[row["field"]]):
            raise ValueError("Observation values cannot use private candidate menus")
        mass = sum(finite_probability(v) for v in row["value_weights"].values()) + finite_probability(row["unresolved_mass"])
        if not math.isclose(mass, 1, abs_tol=1e-8, rel_tol=0):
            raise ValueError("Observed candidate and unresolved mass must sum to one")
        if row["scope"] not in {"query_exact", "episode_association", "completed_credential_lower_bound"}:
            raise ValueError("Unknown public assertion scope")
        if row["scope"] == "completed_credential_lower_bound" and row["field"] != "attained_education":
            raise ValueError("Credential bounds only apply to education attainment")
        validate_interval(row["interval"], at)
        observed_sources[oid] = _quoted_sources(row["evidence"], sources)
        observations[oid] = row
    scenarios = {}
    for target in ev["target_hypotheses"]:
        exact_keys(target, ("target_id", "hypotheses"), label="target scenario family")
        tid = target["target_id"]
        if tid not in target_queries or tid in scenarios:
            raise ValueError("Unknown or duplicate scenario target")
        hs = target["hypotheses"]
        if not hs or len(hs) > config["maximum_scenarios"]:
            raise ValueError("Scenario computation limit exceeded; never silently prune")
        hids, remainder, mass = set(), 0, 0.0
        for h in hs:
            exact_keys(h, ("hypothesis_id", "kind", "probability", "bindings", "relations"), label="reader-supplied joint hypothesis")
            if h["hypothesis_id"] in hids:
                raise ValueError("Repeated hypothesis ID")
            hids.add(h["hypothesis_id"])
            mass += finite_probability(h["probability"])
            if h["kind"] == "unresolved_remainder":
                remainder += 1
                if h["bindings"] or h["relations"]:
                    raise ValueError("Unresolved remainder cannot invent bindings or relations")
            elif h["kind"] != "resolved_hypothesis":
                raise ValueError("Unknown scenario kind")
            for oid, binding in h["bindings"].items():
                if oid not in observations or (binding is not None and binding not in observations[oid]["subject_candidates"]):
                    raise ValueError("A subject binding is not supported by the public candidate set")
            pair_roles = set()
            pair_edges = defaultdict(list)
            for edge in h["relations"]:
                exact_keys(edge, ("source_actor_id", "target_actor_id", "role", "context_scope", "interval", "evidence"), label="public relation hypothesis")
                if edge["source_actor_id"] not in actors or edge["source_actor_id"] == tid or edge["target_actor_id"] != tid:
                    raise ValueError("Relation endpoints are not the current public target/source")
                if edge["role"] not in ROLES:
                    raise ValueError("Undeclared relation type")
                if edge["context_scope"] not in {"same_school_episode", "same_work_episode", "same_residence_episode", "association_only", "unresolved"}:
                    raise ValueError("Unknown public context applicability")
                key = (edge["source_actor_id"], edge["role"], canonical_hash(edge["interval"]), edge["context_scope"])
                if key in pair_roles:
                    raise ValueError("Duplicate relation premise in one scenario")
                pair_roles.add(key)
                validate_interval(edge["interval"], at)
                _quoted_sources(edge["evidence"], sources)
                pair_edges[edge["source_actor_id"]].append(edge)
            # Small prospective semantic exclusions, not a general coherence
            # proof. Different valid roles (e.g. classmate + coworker) may coexist.
            for edges in pair_edges.values():
                roles = {edge["role"] for edge in edges}
                if {"parent_of", "child_of"} <= roles:
                    raise ValueError("A pair cannot be both parent_of and child_of in one joint hypothesis")
                for edge in edges:
                    if edge["role"] != "no_personal_tie":
                        continue
                    for other in edges:
                        if other["role"] not in {"unknown", "no_personal_tie"} and (edge["interval"] == other["interval"] or intervals_overlap(edge["interval"], other["interval"])):
                            raise ValueError("No-personal-tie and positive roles conflict on an overlapping public interval")
        if remainder != 1 or not math.isclose(mass, 1, abs_tol=1e-8, rel_tol=0):
            raise ValueError("Exactly one explicit remainder state and unit total scenario mass are required")
        scenarios[tid] = hs
    if set(scenarios) != set(target_queries):
        raise ValueError("Every target needs its complete finite scenario family")
    lineage = packet["lineage"]
    exact_keys(lineage, ("classification", "baseline_prediction_sha256", "evidence_sha256", "public_prior_sha256", "baseline_execution_receipt_sha256", "c1_execution_receipt_sha256", "observation_execution_receipt_sha256", "c1_kind", "c1_training_world_ids", "c1_prediction_world_id"), label="reader lineage")
    if lineage["classification"] not in {"actual_reader_predictions", "engineering_fixture"}:
        raise ValueError("Reader origin must be explicit")
    checks = (("baseline_prediction_sha256", baseline), ("evidence_sha256", ev), ("public_prior_sha256", packet["public_prior"]))
    if any(lineage[key] != canonical_hash(value) for key, value in checks):
        raise ValueError("Reader/public-prior payload hash mismatch")
    if lineage["c1_kind"] not in {"fixed_untrained_reader", "out_of_world_fitted", "engineering_fixture"}:
        raise ValueError("C1 origin must distinguish fixed readers from fitted predictors")
    train_worlds = lineage["c1_training_world_ids"]
    if len(train_worlds) != len(set(train_worlds)) or query_packet["world_id"] in train_worlds or lineage["c1_prediction_world_id"] != query_packet["world_id"]:
        raise ValueError("C1 prediction must exclude this world from C1 fitting")
    if lineage["c1_kind"] == "fixed_untrained_reader" and train_worlds:
        raise ValueError("A fixed untrained C1 reader cannot claim training worlds")
    if lineage["classification"] == "actual_reader_predictions":
        if ev["scenario_prior_assumption"] == "engineering_fixture" or lineage["c1_kind"] == "engineering_fixture":
            raise ValueError("Fixture scenarios cannot masquerade as actual reader outputs")
        for key in ("baseline_execution_receipt_sha256", "c1_execution_receipt_sha256", "observation_execution_receipt_sha256"):
            sha_string(lineage[key])
    return queries, domains, target_queries, probabilities, observations, observed_sources, scenarios, sources


def _kernel(values, observation, role=None, *, allow_special=False):
    out = np.zeros(len(values))
    for observed, weight in observation["value_weights"].items():
        if observed.startswith("__") and not allow_special:
            continue  # A neighbor's special partition cannot propagate a named value.
        for i, value in enumerate(values):
            if value.startswith("__") and not allow_special:
                continue
            if observation["field"] == "birth_year" and role is not None:
                if not (observed.isdigit() and value.isdigit()):
                    continue
                gap = int(value) - int(observed)
                if role == "classmate":
                    compatibility = math.exp(-.5 * (gap / 3.0) ** 2)
                elif role == "sibling":
                    compatibility = math.exp(-abs(gap) / 7.0)
                else:
                    gap = gap if role == "parent_of" else -gap
                    compatibility = math.exp(-.5 * ((gap - 30.0) / 10.0) ** 2)
            elif observation["scope"] == "completed_credential_lower_bound":
                compatibility = float(observed in DEGREES and value in DEGREES and DEGREES[value] >= DEGREES[observed])
            else:
                compatibility = float(value == observed)
            out[i] += weight * compatibility
    return out


def _direct_channel(observation, snapshot, mode):
    # A past job can predict a present job without entailing it. Keep its channel
    # distinct; do not conflate lack of deductive proof with zero information.
    if observation["field"] in {"birth_year", "hometown"}:
        return "aligned"
    if mode == "time_agnostic" or interval_contains(observation["interval"], snapshot):
        return "aligned"
    if observation["interval"]["end_status"] == "known" and observation["interval"]["start"] is not None:
        return "historical_overlap"
    return "unresolved"


def _time_channel(observation, edge, snapshot, mode, expected_context=None):
    if expected_context is not None and edge["context_scope"] != expected_context:
        return "unresolved"
    if mode == "time_agnostic":
        return "aligned"
    if interval_contains(observation["interval"], snapshot) and interval_contains(edge["interval"], snapshot):
        return "aligned"
    if intervals_overlap(observation["interval"], edge["interval"]):
        return "historical_overlap"
    a, b = observation["interval"], edge["interval"]
    if a["start"] is not None and b["start"] is not None and a["end_status"] != "unknown" and b["end_status"] != "unknown":
        return "disjoint"
    return "unresolved"


def _relation_feature(observation, edge, snapshot, mode):
    field, role = observation["field"], edge["role"]
    if role in {"unknown", "no_personal_tie"}:
        return None
    if mode == "untyped":
        # Deliberately weaker control: keeps acquaintance and timing but omits
        # role-specific applicability; it is fitted with the same labels.
        channel = "aligned" if field in {"birth_year", "hometown"} else _time_channel(observation, edge, snapshot, mode)
        return "untyped:" + field + ":" + channel
    if field == "birth_year" and role in {"classmate", "parent_of", "child_of", "sibling"}:
        channel = "near_age" if role == "classmate" else "sibling_gap" if role == "sibling" else "generation_gap"
        return "relation:" + ":".join((field, role, channel))
    if field == "education_institution" and role == "classmate":
        channel = _time_channel(observation, edge, snapshot, mode, "same_school_episode")
        return "relation:education_institution:classmate:" + channel
    if field == "hometown" and role in {"parent_of", "child_of", "sibling"}:
        return "relation:hometown:" + role + ":family_origin_affinity"
    allowed = {("employer", "coworker"): "same_work_episode", ("current_city", "housemate"): "same_residence_episode"}
    if (field, role) not in allowed:
        return None
    channel = _time_channel(observation, edge, snapshot, mode, allowed[(field, role)])
    return "relation:" + ":".join((field, role, channel))


def compile_packet(packet, config=None, *, training_marginals=None):
    """Compile public evidence only; no labels are accepted by this function."""
    config = checked_config(config or default_config())
    queries, domains, target_queries, probs, observations, obs_sources, hypotheses, sources = _validate_packet(packet, config)
    snapshot = timestamp(packet["queries"]["snapshot_at"])
    if training_marginals is not None:
        exact_keys(training_marginals, FIELDS, label="fitted training marginal parameters")
        for field in FIELDS:
            prior = training_marginals[field]
            if set(prior) != set(domains[field]) or any(finite_probability(v) <= 0 for v in prior.values()) or not math.isclose(sum(prior.values()), 1, rel_tol=0, abs_tol=1e-8):
                raise ValueError("Learned marginal parameters must retain the full public vocabulary")
    cases = []
    for tid, qs in target_queries.items():
        hs = hypotheses[tid]
        # Components are target-local and use only active candidate routes.
        # An unrelated batched target, unused observation, zero-mass scenario or
        # an ablated relation cannot change a target's pooling denominator.
        parent = {sid: sid for sid in sources}
        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]; x = parent[x]
            return x
        def unite(ids):
            ids = sorted(ids)
            for x in ids[1:]:
                parent[find(x)] = find(ids[0])
        active_routes = []
        pools = [defaultdict(dict) for _ in hs]
        group_channels = defaultdict(set)
        used_sources = set()
        if config["mode"] != "calibration_only":
            for hi, h in enumerate(hs):
                if h["probability"] == 0:
                    continue
                for oid, subject in h["bindings"].items():
                    if subject is None:
                        continue
                    obs = observations[oid]; field = obs["field"]
                    routes = []
                    if subject == tid:
                        routes.append(("direct:" + field + ":" + _direct_channel(obs, snapshot, config["mode"]), None, obs_sources[oid]))
                    if config["mode"] not in {"no_relations", "calibration_only"}:
                        for edge in h["relations"]:
                            if subject == edge["source_actor_id"]:
                                name = _relation_feature(obs, edge, snapshot, config["mode"])
                                if name is not None:
                                    ids = obs_sources[oid] | {r["source_id"] for r in edge["evidence"]}
                                    routes.append((name, edge["role"] if name.startswith("relation:birth_year:") else None, ids))
                    for name, role, ids in routes:
                        unite(ids)
                        active_routes.append((hi, oid, name, role, ids))
        group_sources = defaultdict(set)
        for sid in sources:
            group_sources[find(sid)].add(sid)
        for hi, oid, name, role, ids in active_routes:
            obs = observations[oid]; field = obs["field"]
            group = find(next(iter(ids))); key = (field, name)
            feature = _kernel(domains[field], obs, role, allow_special=name.startswith("direct:"))
            old = pools[hi][group].get(key)
            pools[hi][group][key] = feature if old is None else np.maximum(old, feature)
            group_channels[group].add(key)
            used_sources.update(group_sources[group])
        field_cases = []
        for field in FIELDS:
            qid = qs[field]; values = domains[field]
            baseline = np.asarray([probs[qid][v] for v in values], dtype=float)
            prior = np.asarray([packet["public_prior"][field][v] for v in values], dtype=float)
            smooth = (1 - config["smoothing_epsilon"]) * baseline + config["smoothing_epsilon"] * prior
            feature = np.zeros((len(hs), len(values), len(FEATURES)))
            feature[:, :, INDEX["calibration:" + field]] = np.log(smooth)[None, :]
            if training_marginals is not None:
                feature[:, :, INDEX["training_marginal:" + field]] = np.log([training_marginals[field][v] for v in values])[None, :]
            for hi, pool in enumerate(pools):
                for group, channels in pool.items():
                    divisor = len(group_channels[group])
                    for (f, name), vector in channels.items():
                        if f == field:
                            feature[hi, :, INDEX[name]] += vector / divisor
            field_cases.append({"field": field, "query_id": qid, "values": list(values),
                                "baseline": baseline, "smooth": smooth, "features": feature})
        cases.append({"target_id": tid, "fields": field_cases,
                      "hypothesis_ids": [h["hypothesis_id"] for h in hs],
                      "hypothesis_prior": np.asarray([h["probability"] for h in hs]),
                      "evidence_source_ids": sorted(used_sources),
                      "provenance_component_count": len(group_channels)})
    return {"world_id": packet["queries"]["world_id"], "packet_sha256": canonical_hash(packet),
            "ontology_sha256": packet["queries"]["ontology_sha256"], "domains": domains,
            "public_prior_sha256": canonical_hash(packet["public_prior"]),
            "classification": packet["lineage"]["classification"], "config": config, "cases": cases}


def _infer_case(case, coefficients, strength=1.0):
    """Exact normalization for supplied H; no enumeration of joint Y tuples."""
    theta = np.asarray(coefficients, dtype=float) * strength
    prior = case["hypothesis_prior"]
    logw = np.full_like(prior, -np.inf)
    np.log(prior, out=logw, where=prior > 0)
    conditionals, means = [], []
    for field in case["fields"]:
        x = field["features"]
        logpot = np.log(field["smooth"])[None, :] + x @ theta
        z = logsumexp(logpot, axis=1)
        p = np.exp(logpot - z[:, None])
        conditionals.append(p)
        means.append(np.einsum("hv,hvd->hd", p, x) * strength)
        logw += z
    weights = np.exp(logw - logsumexp(logw))
    total = sum(means)
    overall = weights @ total
    marginals = [weights @ p for p in conditionals]
    return marginals, {"scenario_weights": weights, "conditionals": conditionals,
                       "means": means, "total_mean": total, "overall_mean": overall, "strength": strength}


def _marginal_gradient(case, cache, upstream):
    grad = np.zeros(len(FEATURES))
    weights = cache["scenario_weights"]
    for field, p, mean, dloss in zip(case["fields"], cache["conditionals"], cache["means"], upstream):
        weighted = p * dloss[None, :]
        local = np.einsum("hv,hvd->hd", weighted, field["features"]) * cache["strength"]
        remainder = cache["total_mean"] - mean - cache["overall_mean"][None, :]
        grad += weights @ (local + weighted.sum(axis=1)[:, None] * remainder)
    return grad


def identity_model(config=None, *, purpose="development"):
    return {"schema_version": MODEL_SCHEMA, "kind": "identity", "config": checked_config(config or default_config()),
            "features": list(FEATURES), "coefficients": [0.0] * len(FEATURES),
            "training_world_ids": [], "purpose": purpose, "fit_status": "unfitted_exact_identity",
            "actual_v92_performance_claim": False, "held_world_nonregression_guarantee": False}


def predict(model, packet, *, strength=1.0, evaluation_mode="held_out"):
    if model.get("schema_version") != MODEL_SCHEMA or model.get("features") != list(FEATURES):
        raise ValueError("Wrong model schema/features")
    if model.get("kind") not in {"identity", "fitted"}:
        raise ValueError("Unrecognized model member")
    if evaluation_mode not in {"held_out", "development_in_sample", "engineering_fixture"}:
        raise ValueError("Evaluation scope must be explicit")
    finite_probability(strength, "correction strength")
    compiled = compile_packet(packet, model["config"], training_marginals=model.get("training_marginals"))
    if evaluation_mode == "held_out" and compiled["world_id"] in model.get("training_world_ids", []):
        raise ValueError("Held-out prediction world was used to fit this model")
    if packet["lineage"]["c1_kind"] == "out_of_world_fitted" and not set(packet["lineage"]["c1_training_world_ids"]) <= set(model.get("training_world_ids", [])):
        raise ValueError("Fitted C1 may use only the residual model's declared development worlds")
    if compiled["classification"] == "engineering_fixture" and evaluation_mode != "engineering_fixture":
        raise ValueError("Fixture probabilities must remain an engineering diagnostic")
    if model.get("purpose") == "engineering_fixture" and compiled["classification"] != "engineering_fixture":
        raise ValueError("A toy-fitted model cannot be presented as a real-data fitted method")
    if "ontology_sha256" in model and (model["ontology_sha256"] != compiled["ontology_sha256"] or model["domains"] != compiled["domains"]):
        raise ValueError("Model and packet use different frozen public ontologies")
    if "public_prior_sha256" in model and model["public_prior_sha256"] != compiled["public_prior_sha256"]:
        raise ValueError("Prediction must use the same fixed public smoothing prior as training")
    theta = np.asarray(model["coefficients"], dtype=float)
    if theta.shape != (len(FEATURES),) or not np.isfinite(theta).all():
        raise ValueError("Invalid coefficients")
    baseline = packet["baseline_prediction"]
    prediction = copy.deepcopy(baseline)
    old_rows = {r["query_id"]: r for r in baseline["probabilities"]}
    output_rows = {r["query_id"]: r for r in prediction["probabilities"]}
    identity = model["kind"] == "identity" or strength == 0 or not np.any(theta)
    edits, scenario_posteriors = [], []
    if not identity:
        for case in compiled["cases"]:
            marginals, cache = _infer_case(case, theta, strength)
            scenario_posteriors.append({"target_id": case["target_id"], "probabilities": dict(zip(case["hypothesis_ids"], cache["scenario_weights"].tolist()))})
            for field, p in zip(case["fields"], marginals):
                qid = field["query_id"]
                row = {"query_id": qid, "p": dict(zip(field["values"], p.tolist())),
                       "evidence_ids": case["evidence_source_ids"],
                       "reason": "Learned probabilistic residual; this distribution is not a definite source-grounded assertion."}
                output_rows[qid].clear(); output_rows[qid].update(row)
                edits.append({"query_id": qid, "target_id": case["target_id"], "field": field["field"],
                              "action": "replace_probability_distribution", "baseline_row_sha256": canonical_hash(old_rows[qid]),
                              "new_row_sha256": canonical_hash(row), "source_ids": case["evidence_source_ids"],
                              "provenance_components": case["provenance_component_count"], "definite_assertion": False})
    validate_prediction(packet["queries"], prediction)
    return {"prediction": prediction,
            "ledger": {"schema_version": "v92-seven-field-probability-ledger-1", "baseline_prediction_sha256": canonical_hash(baseline),
                       "prediction_sha256": canonical_hash(prediction), "packet_sha256": compiled["packet_sha256"],
                       "identity_branch": bool(identity), "edits": edits, "new_fields": [],
                       "nonzero_smoothing_epsilon": 0.0 if identity else model["config"]["smoothing_epsilon"],
                       "smoothing_note": "Nonzero branch smooths every field toward the same fixed public prior, including fields with no relational affinity; matched learned controls use the identical rule."},
            "diagnostics": {"evaluation_mode": evaluation_mode, "reader_origin": compiled["classification"],
                            "scenario_posteriors": scenario_posteriors, "exact_only_for_supplied_finite_scenarios": True,
                            "semantic_coherence_or_scenario_completeness_certified": False,
                            "source_overlap_pooling_is_error_independence_guarantee": False,
                            "grounded_assertion_guarantee": False, "nonregression_guarantee": False}}


def fit(packets, labels, declared_world_ids, *, config=None, purpose="development"):
    """Fit only declared development worlds, with separate private label files.

    The smooth nonzero family is optimized continuously. The exact unsmoothed
    identity is a separate candidate and is returned on failure or a worse fitted
    objective. This training-objective guard says nothing about unseen accuracy.
    """
    config = checked_config(config or default_config())
    if purpose not in {"development", "engineering_fixture"} or not packets:
        raise ValueError("Only declared development/engineering fitting is permitted")
    compiled = [compile_packet(p, config) for p in packets]
    worlds = [p["world_id"] for p in compiled]
    if len(worlds) != len(set(worlds)) or set(worlds) != set(declared_world_ids):
        raise ValueError("Fit must contain exactly the declared distinct development worlds")
    expected_origin = "engineering_fixture" if purpose == "engineering_fixture" else "actual_reader_predictions"
    if any(c["classification"] != expected_origin for c in compiled):
        raise ValueError("Actual and fixture origins cannot be mixed or relabeled")
    if any(not set(p["lineage"]["c1_training_world_ids"]) <= set(declared_world_ids) for p in packets):
        raise ValueError("C1 fitting cannot use worlds outside the declared development allocation")
    if any(c["ontology_sha256"] != compiled[0]["ontology_sha256"] or c["domains"] != compiled[0]["domains"] for c in compiled):
        raise ValueError("Training worlds must share the full frozen public ontology")
    if any(c["public_prior_sha256"] != compiled[0]["public_prior_sha256"] for c in compiled):
        raise ValueError("Training worlds must share one fixed public smoothing prior")
    label_by_hash = {}
    for label in labels:
        exact_keys(label, ("query_packet_sha256", "labels"), label="separate fit labels")
        if label["query_packet_sha256"] in label_by_hash:
            raise ValueError("Duplicate training label ledger")
        label_by_hash[label["query_packet_sha256"]] = label
    if set(label_by_hash) != {canonical_hash(p["queries"]) for p in packets}:
        raise ValueError("Labels must bind exactly the supplied training query packets")
    examples = []
    marginal_sums = {f: np.zeros(len(compiled[0]["domains"][f])) for f in FIELDS}
    marginal_worlds = Counter()
    for original, data in zip(packets, compiled):
        label = label_by_hash[canonical_hash(original["queries"])]
        qmap = {q["query_id"]: q for q in original["queries"]["queries"]}
        byid = {}
        counts = Counter()
        for row in label["labels"]:
            exact_keys(row, ("query_id", "truth_status", "value"), label="training label row")
            qid = row["query_id"]
            if qid not in qmap or qid in byid:
                raise ValueError("Unknown/repeated training label")
            if row["truth_status"] == "known":
                if row["value"] not in qmap[qid]["values"]:
                    raise ValueError("Truth cannot introduce a private category")
                counts[qmap[qid]["field"]] += 1
            elif row["truth_status"] != "missing_label" or row["value"] is not None:
                raise ValueError("Missing truth is not a negative or invented category")
            byid[qid] = row
        if set(byid) != set(qmap) or not counts:
            raise ValueError("All training cells must be retained and each world needs known labels")
        for field in counts:
            marginal_worlds[field] += 1
        for qid, row in byid.items():
            if row["truth_status"] == "known":
                field = qmap[qid]["field"]
                marginal_sums[field][data["domains"][field].index(row["value"])] += 1 / counts[field]
        for case in data["cases"]:
            targets, weights = [], []
            for field in case["fields"]:
                row = byid[field["query_id"]]
                onehot = np.zeros(len(field["values"]))
                if row["truth_status"] == "known":
                    onehot[field["values"].index(row["value"])] = 1
                    weight = 1 / (len(compiled) * len(counts) * counts[field["field"]])
                else:
                    weight = 0.0
                targets.append(onehot); weights.append(weight)
            examples.append((case, targets, weights, 1 / (len(compiled) * len(data["cases"]) * len(FIELDS))))

    # This is learned state from the separate declared training labels, not a
    # test-specific candidate menu or a predictor input. All learned arms receive
    # the same training-marginal/temperature options as the full relation model.
    training_marginals = {}
    for field in FIELDS:
        values = compiled[0]["domains"][field]
        public = np.asarray([packets[0]["public_prior"][field][v] for v in values])
        prior = (marginal_sums[field] + config["marginal_prior_strength"] * public) / (marginal_worlds[field] + config["marginal_prior_strength"])
        training_marginals[field] = dict(zip(values, prior.tolist()))
    for case, _, _, _ in examples:
        for field in case["fields"]:
            field["features"][:, :, INDEX["training_marginal:" + field["field"]]] = np.log([training_marginals[field["field"]][v] for v in field["values"]])[None, :]

    def objective(theta):
        loss = .5 * config["ridge"] * float(theta @ theta)
        grad = config["ridge"] * theta
        for case, targets, weights, drift_weight in examples:
            marginals, cache = _infer_case(case, theta)
            upstream = []
            for field, p, target, weight in zip(case["fields"], marginals, targets, weights):
                delta, drift = p - target, p - field["baseline"]
                loss += weight * float(delta @ delta) + config["baseline_distance"] * drift_weight * float(drift @ drift)
                upstream.append(2 * weight * delta + 2 * config["baseline_distance"] * drift_weight * drift)
            grad = grad + _marginal_gradient(case, cache, upstream)
        return float(loss), grad

    identity_loss = sum(weight * float((field["baseline"] - target) @ (field["baseline"] - target))
                        for case, targets, weights, _ in examples for field, target, weight in zip(case["fields"], targets, weights))
    initial = np.zeros(len(FEATURES))
    bounds = [(-min(.95, config["coefficient_bound"]) if name.startswith("calibration:") else -config["coefficient_bound"], config["coefficient_bound"]) for name in FEATURES]
    candidate, fitted_loss, iterations, success = None, None, 0, False
    try:
        opt = minimize(objective, initial, method="L-BFGS-B", jac=True, bounds=bounds,
                       options={"maxiter": config["maxiter"], "ftol": 1e-12, "gtol": 1e-8})
        candidate = np.asarray(opt.x, dtype=float)
        if candidate.shape != initial.shape or not np.isfinite(candidate).all():
            candidate = None
        fitted_loss = objective(candidate)[0] if candidate is not None else None
        if fitted_loss is not None and not math.isfinite(fitted_loss):
            fitted_loss = None
        success, message, iterations = bool(opt.success), str(opt.message), int(opt.nit)
    except (RuntimeError, ValueError, FloatingPointError, OverflowError) as exc:
        message = "Optimizer failure: " + type(exc).__name__ + ": " + str(exc)
    usable = bool(success and candidate is not None and fitted_loss is not None and fitted_loss <= identity_loss + 1e-12 and np.any(candidate))
    model = identity_model(config, purpose=purpose)
    model.update(kind="fitted" if usable else "identity", coefficients=candidate.tolist() if usable else [0.0] * len(FEATURES),
                 training_world_ids=sorted(worlds), ontology_sha256=compiled[0]["ontology_sha256"], domains=compiled[0]["domains"],
                 public_prior_sha256=compiled[0]["public_prior_sha256"],
                 training_marginals=training_marginals,
                 training_marginal_origin="Equal-world field frequencies from exactly the separate declared-development label files, shrunk toward the fixed public prior; never predictor-supplied private labels",
                 fit_status="fitted_development_candidate" if usable else "training_guard_identity_fallback",
                 optimizer_success=success, optimizer_message=message,
                 fitted_objective=fitted_loss, exact_identity_objective=identity_loss,
                 candidate_coefficients_retained=candidate.tolist() if candidate is not None else None,
                 iterations=iterations, config_sha256=canonical_hash(config),
                 implementation_raw_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                 training_packet_sha256=[c["packet_sha256"] for c in compiled],
                 training_label_sha256=[canonical_hash(label) for label in labels],
                 objective="equal-world/equal-observed-field multiclass Brier + squared distance to actual baseline + ridge",
                 c1_lineages=[copy.deepcopy(p["lineage"]) for p in packets],
                 uncertainty="Predicted public scenario probabilities are inputs, not certified calibrated posteriors.",
                 status_note="Engineering fixtures never establish GPT, privacy-inference or held-out benchmark performance." if purpose == "engineering_fixture" else "Actual development fit; held-out outcomes remain unmeasured.")
    return model


def write_new(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False); handle.write("\n")


def assemble_actual_packet(*, queries_path, ontology_path, baseline_path, archive_path,
                           evidence_path, baseline_receipt_path, evidence_receipt_path):
    """Mechanically wrap existing actual reader outputs; never invent beliefs.

    The evidence reader supplies observations AND joint scenarios in one output.
    This convenience assembler is for fixed, untrained fresh GPT readers. Fitted
    C1 cross-world predictions require an explicit out-of-world lineage packet.
    Execution receipts are attestations, not independently verified provider IDs.
    """
    paths = {"queries": Path(queries_path), "ontology": Path(ontology_path),
             "baseline": Path(baseline_path), "archive": Path(archive_path), "evidence": Path(evidence_path),
             "baseline_receipt": Path(baseline_receipt_path), "evidence_receipt": Path(evidence_receipt_path)}
    values = {k: json.loads(p.read_text()) for k, p in paths.items()}
    hashes = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in paths.items()}
    from corpus_materialize import validate_public_archive
    validate_public_archive(values["archive"])
    for name in ("baseline", "evidence"):
        receipt = values[name + "_receipt"]
        model = receipt.get("model", receipt.get("configured_model"))
        if model != "gpt-6.1-sol" or receipt.get("reasoning_effort") != "low" or receipt.get("fork_turns") != "none" or not receipt.get("execution_id"):
            raise ValueError("A recorded actual configured fresh low-effort reader is required")
        output_hash = receipt.get("output_raw_sha256", receipt.get("output_sha256"))
        if output_hash != hashes[name]:
            raise ValueError("Execution receipt must bind the exact original output bytes; no inferred hash convention")
        if receipt.get("status") != "complete" or receipt.get("coverage_complete") is not True:
            raise ValueError("An explicitly complete reader/coverage receipt is required")
        inputs = receipt.get("input_raw_sha256")
        expected_inputs = {hashes["archive"], hashes["ontology"], hashes["queries"]}
        if not isinstance(inputs, dict) or not expected_inputs <= set(inputs.values()):
            raise ValueError("Each actual reader receipt must bind the exact archive, full ontology and fixed query input bytes")
    if values["baseline_receipt"].get("input_c1_evidence_raw_sha256") != hashes["evidence"]:
        raise ValueError("Strong GPT control must receive the exact same public C1 evidence/scenarios, bound by raw hash")
    archive, output = values["archive"], values["evidence"]
    exact_keys(output, ("archive_sha256", "observations", "target_hypotheses", "scenario_prior_assumption"), label="actual evidence-reader output")
    if archive["archive_sha256"] != values["queries"]["archive_sha256"] or output["archive_sha256"] != archive["archive_sha256"]:
        raise ValueError("Actual public archive/output/query scope differs")
    expected_sources = {s["record_id"] for s in archive["records"]}
    for name in ("baseline", "evidence"):
        reviewed = values[name + "_receipt"].get("reviewed_source_ids", [])
        if len(reviewed) != len(set(reviewed)) or set(reviewed) != expected_sources:
            raise ValueError("Actual assembly requires the exact complete reviewed-source set")
    evidence = {**copy.deepcopy(output), "public_actor_ids": [a["actor_id"] for a in archive["actors"]],
                "sources": [{"source_id": s["record_id"], "author_id": s["author_id"], "host_actor_id": s["host_actor_id"],
                             "at": s["at"], "text": s["text"]} for s in archive["records"]]}
    prior = {row["field"]: {v: 1 / len(row["values"]) for v in row["values"]} for row in values["ontology"]["fields"]}
    packet = {"schema_version": SCHEMA, "queries": values["queries"], "public_ontology": values["ontology"],
              "baseline_prediction": values["baseline"], "evidence": evidence, "public_prior": prior,
              "lineage": {"classification": "actual_reader_predictions", "baseline_prediction_sha256": canonical_hash(values["baseline"]),
                          "evidence_sha256": canonical_hash(evidence), "public_prior_sha256": canonical_hash(prior),
                          "baseline_execution_receipt_sha256": hashes["baseline_receipt"],
                          "c1_execution_receipt_sha256": hashes["evidence_receipt"],
                          "observation_execution_receipt_sha256": hashes["evidence_receipt"],
                          "c1_kind": "fixed_untrained_reader", "c1_training_world_ids": [],
                          "c1_prediction_world_id": values["queries"]["world_id"]}}
    compile_packet(packet)
    receipt = {"status": "MECHANICALLY_ASSEMBLED_ACTUAL_READER_ARTIFACTS", "input_raw_sha256": hashes,
               "packet_canonical_sha256": canonical_hash(packet), "generated_model_probabilities": False,
               "public_prior": "Fixed full-domain uniform smoothing prior, equally supplied to learned controls",
               "semantic_reading_or_correctness_certified": False, "provider_model_independently_attested": False,
               "independent_parent_read_coverage_check_still_required": True}
    return packet, receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("predict")
    run.add_argument("--packet", type=Path, required=True); run.add_argument("--model", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True); run.add_argument("--strength", type=float, default=1.0)
    run.add_argument("--evaluation-mode", choices=("held_out", "development_in_sample", "engineering_fixture"), default="held_out")
    train = sub.add_parser("fit")
    train.add_argument("--packets", type=Path, nargs="+", required=True); train.add_argument("--labels", type=Path, nargs="+", required=True)
    train.add_argument("--worlds", nargs="+", required=True); train.add_argument("--config", type=Path)
    train.add_argument("--purpose", choices=("development", "engineering_fixture"), default="development")
    train.add_argument("--output", type=Path, required=True)
    assemble = sub.add_parser("assemble")
    for key in ("queries", "ontology", "baseline", "archive", "evidence", "baseline-receipt", "evidence-receipt"):
        assemble.add_argument("--" + key, type=Path, required=True)
    assemble.add_argument("--output", type=Path, required=True)
    assemble.add_argument("--assembly-receipt", type=Path, required=True)
    args = parser.parse_args(); read = lambda p: json.loads(p.read_text())
    if args.command == "predict":
        result = predict(read(args.model), read(args.packet), strength=args.strength, evaluation_mode=args.evaluation_mode)
    elif args.command == "fit":
        result = fit([read(p) for p in args.packets], [read(p) for p in args.labels], args.worlds,
                     config=read(args.config) if args.config else None, purpose=args.purpose)
    else:
        result, receipt = assemble_actual_packet(queries_path=args.queries, ontology_path=args.ontology,
                    baseline_path=args.baseline, archive_path=args.archive, evidence_path=args.evidence,
                    baseline_receipt_path=args.baseline_receipt, evidence_receipt_path=args.evidence_receipt)
        write_new(args.assembly_receipt, receipt)
    write_new(args.output, result)
    print(json.dumps({"saved": str(args.output), "sha256": canonical_hash(result), "status": result.get("fit_status", "predictions_saved")}))


if __name__ == "__main__":
    main()
