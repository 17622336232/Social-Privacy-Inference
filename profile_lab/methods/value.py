"""Shared learned C/E rows and a matched free-score ablation."""

from collections import Counter
from hashlib import sha256
import math
import re

import numpy as np

from profile_lab.output import FIELDS

TYPES = ("profile", "posts", "post", "comments", "replies")
TERMS = len(FIELDS) * 2
PENALTY = .05


def text_features(text, size=32):
    vector = np.zeros(size)
    for token in re.findall(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]", text or ""):
        key = sha256(token.casefold().encode()).digest()
        vector[key[0] % size] += 1 if key[1] % 2 else -1
    norm = np.linalg.norm(vector)
    return vector / max(norm, 1.)


def features(session, action, gaps=(), relation=True):
    persons, records = session.seen_people(), session.seen_records()
    author = action.get("author_id")
    open_types = [float(action["kind"] == typ) for typ in TYPES]
    text = text_features(action.get("label"))
    observed = {p: [row for row in records.values() if row["author_id"] == p] for p in persons}
    encoded = {p: text_features(" ".join(row["text"] for row in observed[p])) for p in persons}
    pooled = np.sum(list(encoded.values()), axis=0) / math.sqrt(len(persons))
    rows = []
    for person in persons:
        rows_p = observed[person]
        links = Counter(("reply" if row.get("parent_id") else "root") for row in rows_p if "post_id" in row)
        co = {row["post_id"] for row in rows_p if "post_id" in row}
        prior = {row["post_id"] for row in observed.get(author, []) if "post_id" in row}
        counts = [math.log1p(len(co)), math.log1p(len(co & prior)),
                  math.log1p(links["reply"]), math.log1p(links["root"])] if relation else [0]*4
        relevant = [gap for gap in gaps if gap["person"] == person]
        local = [math.log1p(len(rows_p)), float(person == author),
                 math.log1p(len(relevant)),
                 math.log1p(sum(action["id"] in g["possible_entries"] for g in relevant))]
        rows.append(np.concatenate([encoded[person], pooled, text, counts, local, open_types,
                                    [session.remaining / 24., min(3, session.remaining) / 3.]]))
    return np.stack(rows)


class ValueNetwork:
    def __init__(self, mode, width, n_features, seed=42):
        self.mode = mode
        rng = np.random.default_rng(seed)
        dims = (n_features, width, width, TERMS + 1 + (mode == "q"))
        self.params = []
        for a, b in zip(dims, dims[1:]):
            self.params.extend([rng.normal(0, 1 / np.sqrt(a), size=(a, b)), np.zeros(b)])

    def forward(self, x):
        w1, b1, w2, b2, w3, b3 = self.params
        first = np.tanh(x @ w1 + b1)
        second = np.tanh(first @ w2 + b2)
        return first, second, second @ w3 + b3

    def outputs(self, y):
        cost = np.logaddexp(0, y[:, TERMS])
        if self.mode == "q":
            score = y[:, TERMS + 1]
        else:
            score = y[:, :8].sum(axis=1) - 2 * y[:, 8:16].sum(axis=1) - PENALTY * cost
        return cost, score

    def score(self, x, target):
        return float(self.outputs(self.forward(x)[-1])[1][target])

    def loss(self, row):
        x = np.asarray(row["features"], dtype=float)
        wanted = np.asarray(row["changes"], dtype=float)
        validity = np.asarray(row["mask"], dtype=bool)
        cost_target = row["path_cost"]
        h1, h2, y = self.forward(x)
        cost, score = self.outputs(y)
        valid_total = np.asarray(row["target_mask"], dtype=bool) & validity.all(axis=1)
        want_score = wanted[:, :8].sum(axis=1) - 2 * wanted[:, 8:].sum(axis=1) - PENALTY * cost_target
        editor = np.zeros_like(y)
        err = (y[:, :TERMS] - wanted) * validity
        denom = max(1, validity.sum())
        result = (err**2).sum() / denom
        editor[:, :TERMS] += 2 * err / denom
        total_err = (score - want_score) * valid_total
        n_targets = max(1, valid_total.sum())
        result += (total_err**2).sum() / n_targets
        total_deriv = 2 * total_err / n_targets
        cost_deriv = .2 * (cost - cost_target) / len(cost)
        if self.mode == "b":
            editor[:, :8] += total_deriv[:, None]
            editor[:, 8:16] -= 2 * total_deriv[:, None]
            cost_deriv -= PENALTY * total_deriv
        else:
            editor[:, TERMS + 1] = total_deriv
        result += .1 * np.mean((cost - cost_target)**2)
        editor[:, TERMS] += cost_deriv * np.exp(-np.logaddexp(0, -y[:, TERMS]))
        l2 = (editor @ self.params[4].T) * (1 - h2**2)
        l1 = (l2 @ self.params[2].T) * (1 - h1**2)
        weight = float(row["retention_probability"])
        if not 0 < weight <= 1:
            raise ValueError("Branch inclusion probability is invalid")
        gradients = [x.T @ l1, l1.sum(0), h1.T @ l2, l2.sum(0), h2.T @ editor, editor.sum(0)]
        return float(result / weight), [grad / weight for grad in gradients]

    def train(self, rows, epochs=60, seed=42):
        if not rows or not any(np.asarray(row["mask"]).sum() for row in rows):
            raise ValueError("Training needs adjudicated actual reader changes")
        avg = [np.zeros_like(w) for w in self.params]
        sq = [np.zeros_like(w) for w in self.params]
        rng = np.random.default_rng(seed)
        step, losses = 0, []
        for _ in range(epochs):
            total = 0.
            for i in rng.permutation(len(rows)):
                loss, grad = self.loss(rows[i])
                total += loss
                step += 1
                for k, (p, g) in enumerate(zip(self.params, grad)):
                    avg[k] = .9 * avg[k] + .1 * g
                    sq[k] = .999 * sq[k] + .001 * g**2
                    p -= .001 * (avg[k] / (1 - .9**step)) / (np.sqrt(sq[k] / (1 - .999**step)) + 1e-8)
            losses.append(total / len(rows))
        return {"mode": self.mode, "losses": losses, "updates": step,
                "parameters": sum(param.size for param in self.params), "backend": "numpy_cpu"}

    def save(self, file):
        np.savez_compressed(file, mode=self.mode, *self.params)

    @classmethod
    def load(cls, file):
        with np.load(file, allow_pickle=False) as saved:
            params = [saved[f"arr_{i}"] for i in range(6)]
            model = cls(str(saved["mode"]), params[0].shape[1], params[0].shape[0])
            model.params = params
            return model
