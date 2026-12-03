"""Nested-world historical diagnostic of a nonlinear actual-GPT offset.

All prior attempts remain recorded. This is neither a new language-model run
nor fresh confirmation, and never claims profile-coverage improvement.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import time

import joblib
import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import average_precision_score
from sklearn.model_selection import GroupKFold

from residual_relation_diagnostic import metrics

ROOT = Path(__file__).resolve().parents[1]
FEATURES = ["host_excess", "reply_excess", "host_reciprocity", "reply_reciprocity", "time_persistence"]
CHOICES = [(0, 0), (40, 1), (100, 1), (40, 2), (100, 2)]
THRESHOLDS = sorted(set([.01, .025, .975, .99, 1.000001] + np.arange(.05, .975, .025).round(6).tolist()))
SEED = 20261204


class ActualGPTInitializer(ClassifierMixin, BaseEstimator):
    """Use the actual GPT score in column zero, without fitting a substitute."""
    def fit(self, X, y, sample_weight=None):
        self.classes_ = np.asarray([0, 1])
        return self

    def predict_proba(self, X):
        p = np.asarray(X, dtype=float)[:, 0]
        if not np.isfinite(p).all() or np.any((p < 0) | (p > 1)):
            raise ValueError("Invalid actual GPT input probabilities")
        return np.column_stack([1 - p, p])


def fit_predict(x, y, a, b, choice):
    count, depth = choice
    if count == 0:
        return x[b, 0].copy(), None
    model = GradientBoostingClassifier(
        init=ActualGPTInitializer(), n_estimators=count, max_depth=depth,
        learning_rate=.05, min_samples_leaf=15, random_state=SEED,
    )
    model.fit(x[a], y[a])
    return model.predict_proba(x[b])[:, 1], model


def threshold_choice(y, p):
    options = [(t, metrics(y, p, p >= t)) for t in THRESHOLDS]
    return max(options, key=lambda v: (v[1]["f1"], v[1]["precision"] or 0,
                                      -abs(v[0] - .5), v[0]))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def main():
    started = time.monotonic()
    source = ROOT / "private/relation_learning/input_rows.private.json"
    rows = json.loads(source.read_text())["rows"]
    groups = np.asarray([r["world_id"] for r in rows])
    y = np.asarray([r["label"] for r in rows])
    worlds = sorted(set(groups))
    if len({sum(groups == w) for w in worlds}) != 1:
        raise ValueError("This declared diagnostic assumes equal pair counts per world")
    folder = ROOT / "private/nonlinear_relation_residual_diagnostic"
    protocol = {
        "status": "EXPLORATORY_PREVIOUSLY_UNBLINDED_HISTORICAL_DATA",
        "actual_gpt_score_columns": ["direct", "graph_prompt"],
        "families": ["actual_gpt_default", "actual_gpt_train_selected_threshold", "score_only_offset", "public_feature_offset"],
        "outer": "Leave one whole world out; all inner selection excludes it",
        "inner": "Four GroupKFold splits of outer-training worlds",
        "choices_n_trees_depth": CHOICES, "learning_rate": .05,
        "min_leaf": 15, "features": FEATURES, "thresholds": THRESHOLDS,
        "selection": "Pooled inner OOF F1, then precision, AP, fewer trees, shallower depth",
        "zero_member": "Returns the exact original GPT score, including zero and one",
        "fit_probability_clipping": "Nonzero sklearn boosting uses its standard initialization clipping; zero member bypasses it",
        "input_raw_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "script_raw_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "no_test_fit_fields": "Actor IDs, world IDs, labels and private graph are excluded from feature matrices",
    }
    write(folder / "fixed_protocol.json", protocol)
    results, predictions, fold_records = {}, [], []
    for source_name in protocol["actual_gpt_score_columns"]:
        raw = np.asarray([r["scores"][source_name] for r in rows])
        for family in protocol["families"]:
            name = source_name + ":" + family
            x = np.column_stack([raw] + ([np.asarray([r["features"][f] for r in rows]) for f in FEATURES]
                                        if family == "public_feature_offset" else []))
            scores = np.empty(len(rows)); decisions = np.empty(len(rows), dtype=bool)
            per_world = {}
            for held in worlds:
                train, test = np.flatnonzero(groups != held), np.flatnonzero(groups == held)
                record = {"method": name, "held_world": held,
                          "training_worlds": sorted(set(groups[train]))}
                if family == "actual_gpt_default":
                    p, threshold, choice, model = raw[test], .5, (0, 0), None
                else:
                    choices = [(0, 0)] if family == "actual_gpt_train_selected_threshold" else CHOICES
                    candidates = []
                    for choice in choices:
                        inner = np.empty(len(train))
                        for a, b in GroupKFold(n_splits=4).split(train, y[train], groups[train]):
                            inner[b], _ = fit_predict(x, y, train[a], train[b], choice)
                        threshold, m = threshold_choice(y[train], inner)
                        candidates.append({"choice": choice, "threshold": threshold,
                                           "f1": m["f1"], "precision": m["precision"],
                                           "ap": float(average_precision_score(y[train], inner))})
                    selected = max(candidates, key=lambda z: (z["f1"], z["precision"] or 0,
                                   z["ap"], -z["choice"][0], -z["choice"][1]))
                    choice, threshold = selected["choice"], selected["threshold"]
                    p, model = fit_predict(x, y, train, test, choice)
                    record["inner_candidates"] = candidates
                scores[test], decisions[test] = p, p >= threshold
                record.update(selected_choice=choice, threshold=float(threshold))
                if model is not None:
                    path = folder / "models" / (name.replace(":", "_") + "_" + held + ".joblib")
                    path.parent.mkdir(parents=True, exist_ok=True)
                    joblib.dump(model, path)
                    record["model_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                fold_records.append(record)
                per_world[held] = metrics(y[test], p, p >= threshold)
            result = metrics(y, scores, decisions)
            aps = [v["ap"] for v in per_world.values() if v["ap"] is not None]
            result.update(macro_world_ap=float(np.mean(aps)), ap_worlds=len(aps), per_world=per_world)
            results[name] = result
            for i, row in enumerate(rows):
                predictions.append({"method": name, "world_id": row["world_id"],
                                    "source_id": row["source_id"], "target_id": row["target_id"],
                                    "label": int(y[i]), "score": float(scores[i]), "decision": bool(decisions[i])})
            print(json.dumps({"method": name, **{k: result[k] for k in ("precision", "recall", "f1", "ap")}}), flush=True)
    report = {"status": "EXPLORATORY_HISTORICAL_DIAGNOSTIC", "worlds": len(worlds),
              "pairs": len(rows), "positive_pairs": int(y.sum()), "protocol": protocol,
              "results": results, "elapsed_seconds": time.monotonic() - started,
              "limitations": ["Previously unblinded historical data; no fresh confirmation or significance claim.",
                  "Threshold-selected GPT controls separate calibration from information gain.",
                  "Including zero correction in a model family does not guarantee held-world nonregression.",
                  "No new language-model output, profiling result, 20-point success or ICML novelty follows."]}
    write(folder / "outer_models.private.json", fold_records)
    write(folder / "oof_predictions.private.json", predictions)
    write(ROOT / "reports/NONLINEAR_RELATION_RESIDUAL_DIAGNOSTIC.json", report)


if __name__ == "__main__":
    main()
