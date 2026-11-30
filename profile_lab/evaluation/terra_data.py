"""Check fictional graph integrity and run group-held-out local screening diagnostics."""

from argparse import ArgumentParser
from collections import Counter
from datetime import datetime
from itertools import combinations
from pathlib import Path
import re
from time import perf_counter

import numpy as np
from scipy.optimize import minimize
from scipy.sparse import csr_matrix
from scipy.special import expit
from scipy.stats import rankdata

from profile_lab.evaluation.terra_events import exact_spans
from profile_lab.evaluation.terra_sources import make_cases, panel_data
from profile_lab.navigation import PublicGraph, digest
from profile_lab.research import frozen_json
from src.study_io import load


def body(text):
    return re.sub(r"[^\w]", "", text.casefold())


def ngrams(text, sizes):
    return Counter(text[i:i+n] for n in sizes for i in range(len(text) - n + 1))


def included_panels(root, extended=False):
    tracks = ["source_transfer"]
    if extended:
        tracks.extend(("source_format_control", "source_format_control_v2"))
    return [root, *(root / track for track in tracks if (root / track / "source_study_plan.json").is_file())]


def audit(root, *, extended=False):
    variants = included_panels(root, extended)
    if extended and (len(variants) != 4 or any(not (folder / "source_independent_reference.json").is_file() for folder in variants)):
        raise ValueError("The extended browsing projection requires the four complete, independently reviewed tracks")
    version = 3 if extended else len(variants)
    graph = {"version": f"profile-terra-development-v{version}",
             "synthetic": True, "users": [], "posts": [], "comments": []}
    text_sets, identifiers, facts, summary = [], set(), set(), {}
    for variant in variants:
        reference_path = variant / "source_independent_reference.json"
        reference = load(reference_path)["cases"] if reference_path.exists() else {}
        for case in make_cases(variant):
            name = case["id"]
            world = PublicGraph(load(panel_data(variant) / name / "public.json"))
            for kind in ("users", "posts", "comments"):
                rows = world.graph[kind]
                keys = {r["id"] for r in rows}
                if keys & identifiers:
                    raise ValueError("World groups share public identities or lines")
                identifiers.update(keys)
                graph[kind].extend(rows)
            texts = [body(r["text"]) for r in (*world.posts.values(), *world.comments.values())]
            text_sets.append((name, {text for text in texts if len(text) >= 30}))
            for comment in world.comments.values():
                parent_id = comment.get("parent_id")
                parent = world.comments[parent_id] if parent_id else world.posts[comment["post_id"]]
                if (datetime.fromisoformat(comment["created_at"]) < datetime.fromisoformat(parent["created_at"])
                        or comment.get("reply_to") and comment["reply_to"] not in world.users):
                    raise ValueError(f"Misordered or invalid reply in {name}")
            review = reference.get(name)
            excerpts, positive = 0, None
            if review:
                packets = case["packet"]
                trusted = {r["id"]: r["text"] for page in packets["prefix"] for r in page["records"]}
                trusted.update({page["id"]: "\n".join(page["user"].get(field, "") for field in ("nickname", "bio"))
                                for page in packets["prefix"] if "user" in page})
                for page in packets["prefix"]:
                    for entry in page["links"]:
                        if entry.get("preview"):
                            trusted.setdefault(entry["preview"]["source_id"], entry["label"])
                references = [(fact, trusted) for fact in review["prefix_facts"]]
                for page in packets["candidates"]:
                    candidate = review["candidates"][page["id"]]
                    visible = {**trusted, **{record["id"]: record["text"] for record in page["records"]}}
                    references.extend((fact, visible) for fact in candidate["added_facts"])
                for fact, texts_by_id in references:
                    if not exact_spans(fact["evidence"], texts_by_id) or fact["id"] in facts:
                        raise ValueError(f"Unobserved, inexact or repeated independent reference in {name}")
                    facts.add(fact["id"])
                    excerpts += len(fact["evidence"])
                positive = sum(row["value"] == "distinct" for row in review["candidates"].values())
            summary[name] = {"users": len(world.users), "posts": len(world.posts), "comments": len(world.comments),
                             "replies": sum(bool(row.get("parent_id")) for row in world.comments.values()),
                             "candidate_pages": len(case["candidates"]), "positive_pages": positive,
                             "independent_exact_quotes": excerpts, "independently_reviewed": review is not None}
    exact = sum(len(a & b) for (_, a), (_, b) in combinations(text_sets, 2))
    grams = [(name, [(text, set(ngrams(text, (3,)))) for text in texts]) for name, texts in text_sets]
    near = sum(len(a & b) / len(a | b) >= .82 and text_a != text_b for (_, left), (_, right) in combinations(grams, 2)
               for text_a, a in left for text_b, b in right)
    audit = {"worlds": summary, "graph_sha": digest(graph), "exact_cross_world_bodies_len30": exact,
             "near_cross_world_body_pairs": near, "near_rule": "Jaccard >= .82 on normalized character trigrams",
             "model_blind_semantic_review": sum(x["independently_reviewed"] for x in summary.values()),
             "human_review": "not conducted", "formal_confirmation": "locked"}
    path = root / "extended_browsable_public_graph.json" if extended else variants[-1] / "browsable_public_graph.json"
    frozen_json(path, graph)
    # Independent label completion may refine the audit, while the public graph stays frozen.
    return audit


def browse_projection(root, destination, *, extended=False):
    """Publish public posts and their group membership only."""
    source = (root / "extended_browsable_public_graph.json" if extended
              else root / "source_transfer" / "browsable_public_graph.json")
    frozen = load(source)
    memberships = {}
    for folder in included_panels(root, extended):
        for world in sorted(panel_data(folder).glob("world_*")):
            for user in load(world / "public.json")["users"]:
                if user["id"] in memberships:
                    raise ValueError("Public identity occurs in multiple worlds")
                memberships[user["id"]] = world.name
    packaged = {**frozen, "users": [{**row, "group_id": memberships[row["id"]]} for row in frozen["users"]]}
    PublicGraph(packaged)
    frozen_json(destination, packaged)
    return digest(packaged)


def feature_rows(case):
    packet = case["packet"]
    known_names = sorted({page["user"].get("nickname", "") for page in packet["prefix"] if "user" in page},
                         key=lambda item: (-len(item), item))
    for page in packet["candidates"]:
        texts = [record["text"] for record in page["records"]]
        formatted = "\n".join(texts)
        observables = [len(texts), len(formatted), formatted.count("\n"), len(page["links"]),
                       sum(c in "!！？?。，,." for c in formatted), sum(c.isdigit() for c in formatted)]
        for name in known_names:
            if name:
                formatted = re.sub(re.escape(name), " ▧ ", formatted, flags=re.IGNORECASE)
        token_counts = ngrams(body(formatted), (2, 3))
        yield page["id"], np.log1p(observables), case["frequency"][page["id"]], token_counts


def local_score(rows, scores):
    positives = np.array([r["expected"] for r in rows], dtype=bool)
    n = int(positives.sum())
    auc = (rankdata(scores)[positives].sum() - n * (n + 1) / 2) / (n * (len(rows) - n)) if 0 < n < len(rows) else None
    top = [max((i for i, r in enumerate(rows) if r["world"] == world), key=lambda i: scores[i])
           for world in sorted({r["world"] for r in rows})]
    return {"auc": auc, "hits": int(positives[top].sum()), "worlds": len(top), "positive_pages": n,
            "predictions": [{"world": row["world"], "page": row["page"], "score": score, "label": row["expected"]}
                            for row, score in zip(rows, scores)]}


def numeric_features(arm, row):
    if arm == "format_only":
        return row["format"]
    if arm == "text_and_interaction":
        return np.log1p(row["frequency"])
    return []


def judged_features(folder):
    refs = load(folder / "source_independent_reference.json")["cases"]
    for case in make_cases(folder):
        world = case["id"]
        for page, format_, freq, text in feature_rows(case):
            value = refs[world]["candidates"][page]["value"]
            yield {"world": world, "page": page, "expected": int(value == "distinct"),
                   "format": format_, "frequency": freq, "text": text}


def register_local(root):
    protocol = {"training": ["world_01", "world_02", "world_03", "world_04", "world_07", "world_08", "world_09", "world_10"],
                "held_out_development": ["world_11", "world_12"], "seen_only": ["world_05", "world_06"],
                "threshold": "at least four training worlds with independently distinct pages and both classes",
                "fit": "L2-logistic, penalty 1; training-only vocabulary and numeric scaling; no tuning",
                "arms": ["format_only", "text", "text_and_interaction"], "formal_confirmation": "locked"}
    frozen_json(root / "local_diagnostic_plan.json", protocol)
    return protocol


def local_diagnostic(root):
    """A deliberately small model, never fit with a row from the held-out worlds."""
    transfer = root / "source_transfer"
    protocol = register_local(root)
    dataset = [row for folder in (root, transfer) for row in judged_features(folder)
               if row["world"] not in protocol["seen_only"]]
    train = [row for row in dataset if row["world"] in protocol["training"]]
    test = [row for row in dataset if row["world"] in protocol["held_out_development"]]
    if (len({row["world"] for row in train if row["expected"]}) < 4
            or {row["expected"] for row in train} != {0, 1} or not test):
        return {"state": "INSUFFICIENT_SUPERVISION", "train_pages": len(train), "held_out_pages": len(test)}

    def model(rows, evaluate, arm):
        started = perf_counter()
        count = Counter(term for row in rows for term in row["text"])
        vocabulary = {term: j for j, term in enumerate(sorted(k for k, v in count.items() if v >= 2))}
        if arm == "format_only":
            vocabulary = {}

        numbers = np.asarray([numeric_features(arm, row) for row in rows])
        center = numbers.mean(axis=0)
        scale = numbers.std(axis=0)
        scale[scale < 1e-8] = 1.

        def matrix(items):
            data, indexes, offsets = [], [], [0]
            for row in items:
                for term, value in row["text"].items():
                    if term in vocabulary:
                        indexes.append(vocabulary[term])
                        data.append(np.log1p(value) / np.sqrt(max(1, len(row["text"]))))
                indexes.extend(range(len(vocabulary), len(vocabulary) + len(center) + 1))
                data.extend([*((numeric_features(arm, row) - center) / scale), 1.])
                offsets.append(len(data))
            return csr_matrix((np.array(data), np.array(indexes), np.array(offsets)),
                              shape=(len(items), len(vocabulary) + len(center) + 1))

        features = matrix(rows)
        target = np.asarray([row["expected"] for row in rows])

        def objective(weights):
            z = features @ weights
            penalty = weights.copy()
            penalty[-1] = 0.
            return (np.logaddexp(0., z).sum() - target @ z + .5 * (penalty @ penalty),
                    features.T @ (expit(z) - target) + penalty)

        fit = minimize(objective, np.zeros(features.shape[1]), method="L-BFGS-B", jac=True)
        if not fit.success:
            raise ValueError("Local diagnostic did not converge")
        scores = (matrix(evaluate) @ fit.x).tolist()
        weights = {"dictionary": vocabulary, "numeric_center": center.tolist(), "numeric_scale": scale.tolist(),
                   "coefficients": fit.x.tolist(), "mean_train_seconds_with_prediction": round(perf_counter() - started, 6)}
        return scores, weights

    output = {}
    for arm in protocol["arms"]:
        test_scores, weights = model(train, test, arm)
        predictions = []
        for world in sorted({r["world"] for r in train}):
            fit = [r for r in train if r["world"] != world]
            held = [r for r in train if r["world"] == world]
            predictions.extend(zip(held, model(fit, held, arm)[0]))
        frozen_json(root / "local_weights" / f"{arm}.json", {k: v for k, v in weights.items() if not k.endswith("prediction")})
        output[arm] = {"held_out": local_score(test, test_scores),
                       "leave_one_world_out": local_score(*map(list, zip(*predictions))),
                       "compute_seconds": weights["mean_train_seconds_with_prediction"]}
    return {"state": "DEVELOPMENT_ONLY", "train_pages": len(train), "held_out_pages": len(test), "arms": output}


def frozen_format_controls(root, redesigned=False):
    folder = root / ("source_format_control_v2" if redesigned else "source_format_control")
    worlds = [f"world_{i:02d}" for i in (range(19, 25) if redesigned else range(13, 19))]
    protocol = register_local(root)
    weights = {arm: load(root / "local_weights" / f"{arm}.json") for arm in protocol["arms"]}
    frozen_json(folder / "local_control_plan.json", {"models": {arm: digest(v) for arm, v in weights.items()},
                "scope": "one-shot new format-control worlds; no retraining",
                "worlds": worlds, "formal_confirmation": "locked"})
    examples = list(judged_features(folder))
    if {row["world"] for row in examples} != set(worlds):
        raise ValueError("Unexpected worlds in the format-controlled reference")
    scores = {}
    for arm, learned in weights.items():
        info = learned["dictionary"]
        center, scale = np.asarray(learned["numeric_center"]), np.asarray(learned["numeric_scale"])
        coef = learned["coefficients"]
        values = []
        for row in examples:
            denom = np.sqrt(max(1, len(row["text"])))
            lexical = sum(coef[info[word]] * np.log1p(count) / denom for word, count in row["text"].items() if word in info)
            metadata = (numeric_features(arm, row) - center) / scale
            values.append(float(coef[-1] + lexical + metadata @ coef[len(info):-1]))
        scores[arm] = local_score(examples, values)
    return scores


def main():
    parser = ArgumentParser(description="Rebuild the public browsing projection from four reviewed development tracks")
    parser.add_argument("study", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    audit(args.study, extended=True)
    print(browse_projection(args.study, args.out, extended=True))


if __name__ == "__main__":
    main()
