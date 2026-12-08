"""One exactly specified stochastic Chinese activity-post generator.

This is an artificial finite distribution, not an author's biography relabeled
as a known posterior. Its likelihoods are never included in reader packages.
"""
from __future__ import annotations

import hashlib
import math
import random
from fractions import Fraction as F

VERSION = "natural-report-v1"
STATES = [
    {"index": 0, "station": "青禾站", "day": "周六"},
    {"index": 1, "station": "青禾站", "day": "周日"},
    {"index": 2, "station": "白榆站", "day": "周六"},
    {"index": 3, "station": "白榆站", "day": "周日"},
]
PRIOR = (F(3, 8), F(1, 8), F(1, 8), F(3, 8))
TARGET_PROBABILITY = F(3, 4)
EVENT_STATES = {
    "E01": [0, 1], "E02": [0, 2], "E03": [0],
    "E04": [0, 1], "E05": [2, 3],
}
EVENT_TEXT = {
    "E01": "{name}这一期的常驻站点是青禾站。",
    "E02": "{name}这一期固定在周六值班。",
    "E03": "{name}这一期常驻青禾站，而且固定在周六值班。",
    "E04": "青禾、白榆两站中，{name}这一期登记常驻的那一站不是白榆站。",
    "E05": "{name}这一期的常驻站点是白榆站。",
}
SIZES = {"dev": 8, "test": 32}
BATCH_SIZE = {"dev": 8, "test": 16}
FLIPS = {(0, 0): F(7, 10), (1, 1): F(3, 20),
         (1, 0): F(1, 10), (0, 1): F(1, 20)}


def channel_law():
    """P(Y,S,G,Z_station,Z_day); G=1 means the post concerns the target."""
    law = {}
    for y, py in enumerate(PRIOR):
        station, day = divmod(y, 2)
        for s in range(2):
            ps = F(3, 4) if s == day else F(1, 4)
            for gate in range(2):
                pg = TARGET_PROBABILITY if gate else 1 - TARGET_PROBABILITY
                for z_station in range(2):
                    for z_day in range(2):
                        pz = FLIPS[(station ^ z_station, day ^ z_day)] if gate else F(1, 4)
                        law[(y, s, gate, z_station, z_day)] = py * ps * pg * pz
    assert sum(law.values()) == 1
    return law


def posterior(s, observation=None):
    weights = [F(0)] * 4
    for (y, ss, gate, zs, zd), mass in channel_law().items():
        if ss == s and (observation is None or (gate, zs, zd) == tuple(observation)):
            weights[y] += mass
    total = sum(weights)
    if not total:
        raise ValueError("Impossible observation")
    return [w / total for w in weights]


def kl(p, q):
    return math.fsum(float(a) * math.log2(float(a / b)) for a, b in zip(p, q) if a)


def population_information():
    value = 0.0
    by_gate = {0: 0.0, 1: 0.0}
    for (y, s, gate, zs, zd), mass in channel_law().items():
        p0, p1 = posterior(s), posterior(s, (gate, zs, zd))
        term = float(mass) * math.log2(float(p1[y] / p0[y]))
        value += term
        by_gate[gate] += term / float(TARGET_PROBABILITY if gate else 1 - TARGET_PROBABILITY)
    return {"exact_channel_cmi_bits": value,
            "exact_channel_cmi_by_attribution": {"other": by_gate[0], "target": by_gate[1]}}


def sample_once(rng, law):
    denominator = math.lcm(*(x.denominator for x in law.values()))
    pick = rng.randrange(denominator)
    for key, mass in law.items():
        weight = int(mass * denominator)
        if pick < weight:
            return key
        pick -= weight
    raise AssertionError("Sampling mass did not sum to one")


def render(case_id, split, ordinal, s, gate, z_station, z_day):
    """No Y argument: the renderer cannot condition on the private truth."""
    name = f"小桐{ordinal:02d}" if split == "dev" else f"小禾{ordinal:02d}"
    other = f"小榆{ordinal:02d}"
    source = f"阿川{ordinal:02d}"
    who = name if gate else other
    observed_day = ("周六", "周日")[s]
    zd, zs = ("周六", "周日")[z_day], ("青禾站", "白榆站")[z_station]
    if split == "dev":
        self_posts = [
            {"author": name, "text": f"上个{observed_day}去做了半天读书站志愿服务。回家时才想起伞还放在车上。"},
            {"author": name, "text": "这期四周排班已经登记好了，最近也可能抽空去别的班帮一下忙。"},
        ]
        social = {"author": source, "text": f"这周{zd}，我在{zs}门口碰见{who}帮着把捐来的书装箱，聊了几句才走。"}
    elif split == "test":
        self_posts = [
            {"author": name, "text": f"上个{observed_day}有半天在读书站做志愿服务，结束后去附近买了点水果。"},
            {"author": name, "text": "新一期四周的常驻站和固定班日都已登记；有空时也会临时帮班或串门。"},
        ]
        social = {"author": source, "text": f"{zd}到{zs}取书时，正好见到{who}在整理刚送来的箱子，隔着门打了个招呼。"}
    else:
        raise ValueError(split)
    return {"case_id": case_id, "target": name,
            "self_posts": self_posts, "other_posts": [social]}


def make_cases(split, seed_hex):
    rng = random.Random(int(seed_hex, 16))
    law = channel_law()
    rows = []
    for ordinal in range(1, SIZES[split] + 1):
        y, s, gate, zs, zd = sample_once(rng, law)
        # Random opaque identifiers reveal neither Y nor channel observations.
        cid = f"{split}-" + hashlib.sha256(f"{seed_hex}:id:{ordinal}".encode()).hexdigest()[:12]
        p0, p1 = posterior(s), posterior(s, (gate, zs, zd))
        rows.append({
            "case_id": cid, "split": split, "batch": (ordinal - 1) // BATCH_SIZE[split] + 1,
            "ordinal": ordinal, "truth_index": y,
            "observations": {"self_day": s, "attribution_target": gate, "other_station": zs, "other_day": zd},
            "posterior_self": [float(x) for x in p0], "posterior_full": [float(x) for x in p1],
            "posterior_self_exact": [str(x) for x in p0], "posterior_full_exact": [str(x) for x in p1],
            "oracle_local_kl_bits": kl(p1, p0),
            "oracle_realized_point_information_bits": math.log2(float(p1[y] / p0[y])),
            "public": render(cid, split, ordinal, s, gate, zs, zd),
        })
    return rows


def reader_case(case, view, report):
    source = case["public"]
    result = {"case_id": case["case_id"], "target": source["target"],
              "posts": source["self_posts"] + (source["other_posts"] if view == "full" else [])}
    if report == "events":
        result["questions"] = [{"event_id": key, "event": text.format(name=source["target"])}
                               for key, text in EVENT_TEXT.items()]
    return result
