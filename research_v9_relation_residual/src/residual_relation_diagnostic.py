"""Historical diagnostic of GPT-offset corrections and a matched nonlinear control.

Uses the previously frozen V8 input rows. No new reader, confirmation claim, or
profile metric is produced. Each held world is absent from all fitting/selection.
The finite choices below are written before this execution and retained in output.
"""
from pathlib import Path
import hashlib
import json
import time
from collections import Counter
import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.model_selection import GroupKFold
from sklearn.metrics import average_precision_score
from relation_residual import fit_relation_residual, predict_relation_residual, logit

ROOT = Path(__file__).resolve().parents[1]
THRESHOLDS = np.arange(.05, 1., .05).round(4)
FEATURES = ["host_excess", "reply_excess", "host_reciprocity", "reply_reciprocity", "time_persistence"]
SEED = 20261204


def metrics(labels, scores, decisions):
    labels, scores, decisions = np.asarray(labels), np.asarray(scores), np.asarray(decisions, dtype=bool)
    tp, fp, fn, tn = [int(x.sum()) for x in (decisions & (labels == 1), decisions & (labels == 0),
                                             ~decisions & (labels == 1), ~decisions & (labels == 0))]
    return {"pairs": len(labels), "positive": int(labels.sum()), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.,
            "ap": float(average_precision_score(labels, scores)) if labels.sum() else None}


def pick_threshold(y, p):
    candidates = [(float(t), metrics(y, p, p >= t)) for t in THRESHOLDS]
    return max(candidates, key=lambda x: (x[1]["f1"], x[1]["precision"] or 0, -abs(x[0] - .5), x[0]))[0]


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False); handle.write("\n")


def main():
    start = time.monotonic()
    source = ROOT / "private/relation_learning/input_rows.private.json"
    old = json.loads(source.read_text())["rows"]
    rows = [{"world_id": "v8:" + r["world_id"], "source_id": r["source_id"], "target_id": r["target_id"],
             "features": r["features"], "gpt_score": r["scores"]["direct"], "personal_tie_label": r["label"]} for r in old]
    worlds = sorted({r["world_id"] for r in rows})
    groups = np.asarray([r["world_id"] for r in rows]); y = np.asarray([r["personal_tie_label"] for r in rows])
    raw = np.asarray([r["gpt_score"] for r in rows])
    specs = ["actual_gpt", "bias_only_offset", "public_feature_offset", "score_only_boost"]
    policy = {"scope": "Post-hoc historical V8 diagnostic only; no fresh model calls or profile outcomes",
              "outer": "Leave one whole world out", "inner": "4-fold GroupKFold on outer training worlds only",
              "residual_ridge": 1., "correction_strength": 1., "features": FEATURES,
              "boost_depth_choices": [1, 2], "boost_n_estimators": 60, "boost_learning_rate": .05,
              "boost_min_samples_leaf": 10, "thresholds": THRESHOLDS.tolist(),
              "selection": "Boost depth maximizes pooled inner OOF AP, tie smaller depth. Threshold maximizes inner OOF F1, then precision, closeness to .5, higher threshold.",
              "weighting": "Offset fits give equal total weight per world. Worlds all have 30 pairs; matched boost uses equal pair weights.",
              "methods": specs, "input_file_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    folder = ROOT / "private/relation_residual_diagnostic"
    write(folder / "fixed_policy.json", policy)
    output, saved_folds, predictions = {}, [], []
    for method in specs:
        scores = np.empty(len(rows)); decisions = np.empty(len(rows), dtype=bool); per_world = {}
        for held in worlds:
            train_idx, test_idx = np.flatnonzero(groups != held), np.flatnonzero(groups == held)
            train, test = [rows[i] for i in train_idx], [rows[i] for i in test_idx]
            train_worlds = sorted({r["world_id"] for r in train})
            record = {"method": method, "held_world": held, "training_world_ids": train_worlds}
            if method == "actual_gpt":
                p, threshold = raw[test_idx], .5
            elif method in {"bias_only_offset", "public_feature_offset"}:
                names = [] if method == "bias_only_offset" else FEATURES
                inner = np.empty(len(train))
                for a, b in GroupKFold(n_splits=4).split(train_idx, y[train_idx], groups[train_idx]):
                    subset = [train[i] for i in a]
                    model = fit_relation_residual(subset, {r["world_id"] for r in subset}, names,
                                                  ridge=1., purpose="historical_diagnostic")
                    inner[b] = [predict_relation_residual(model, train[i]["gpt_score"], train[i]["features"]) for i in b]
                threshold = pick_threshold(y[train_idx], inner)
                fitted = fit_relation_residual(train, train_worlds, names, ridge=1., purpose="historical_diagnostic")
                p = np.asarray([predict_relation_residual(fitted, r["gpt_score"], r["features"]) for r in test])
                record["model"] = fitted
                record["inner_oof_ap"] = float(average_precision_score(y[train_idx], inner))
            else:
                x = np.asarray([[logit(r["gpt_score"])] for r in rows])
                choices = []
                for depth in (1, 2):
                    inner = np.empty(len(train_idx))
                    for a, b in GroupKFold(n_splits=4).split(train_idx, y[train_idx], groups[train_idx]):
                        model = GradientBoostingClassifier(n_estimators=60, max_depth=depth, learning_rate=.05,
                                                           min_samples_leaf=10, random_state=SEED)
                        model.fit(x[train_idx[a]], y[train_idx[a]])
                        inner[b] = model.predict_proba(x[train_idx[b]])[:, 1]
                    choices.append((float(average_precision_score(y[train_idx], inner)), depth, pick_threshold(y[train_idx], inner)))
                chosen = max(choices, key=lambda z: (z[0], -z[1])); threshold = chosen[2]
                model = GradientBoostingClassifier(n_estimators=60, max_depth=chosen[1], learning_rate=.05,
                                                   min_samples_leaf=10, random_state=SEED)
                model.fit(x[train_idx], y[train_idx]); p = model.predict_proba(x[test_idx])[:, 1]
                import joblib
                model_path = folder / "boost_models" / (held.replace(":", "_") + ".joblib")
                model_path.parent.mkdir(parents=True, exist_ok=True); joblib.dump(model, model_path)
                record.update(inner_choices=choices, chosen_depth=chosen[1], model_sha256=hashlib.sha256(model_path.read_bytes()).hexdigest())
            scores[test_idx] = p; decisions[test_idx] = p >= threshold
            per_world[held] = metrics(y[test_idx], p, p >= threshold)
            record["threshold"] = threshold; saved_folds.append(record)
        result = metrics(y, scores, decisions)
        aps = [r["ap"] for r in per_world.values() if r["ap"] is not None]
        result.update(macro_world_ap=float(np.mean(aps)), ap_worlds=len(aps), per_world=per_world)
        output[method] = result
        for i, row in enumerate(rows):
            predictions.append({"method": method, "world_id": row["world_id"], "source_id": row["source_id"],
                                "target_id": row["target_id"], "label": int(y[i]), "score": float(scores[i]), "decision": bool(decisions[i])})
        print(json.dumps({"method": method, **{k: result[k] for k in ("precision", "recall", "f1", "macro_world_ap")}}), flush=True)
    report = {"status": "post_hoc_historical_diagnostic", "worlds": len(worlds), "pairs": len(rows),
              "positive_pairs": int(y.sum()), "policy": policy, "results": output,
              "elapsed_seconds": time.monotonic() - start,
              "limitations": ["Previously unblinded data are not fresh confirmation.",
                             "Latent personal ties may not be publicly identifiable.",
                             "No profile coverage, +20-point or general nonregression claim follows.",
                             "Zero residual preserves GPT but learned residual can worsen held-out results.",
                             "Comparisons with earlier diagnostics are descriptive and belong to the complete attempted-method ledger."]}
    write(folder / "outer_models.private.json", saved_folds)
    write(folder / "oof_predictions.private.json", predictions)
    write(ROOT / "reports/RELATION_RESIDUAL_DIAGNOSTIC.json", report)


if __name__ == "__main__":
    main()
