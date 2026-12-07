"""Known finite social-observation laws. All probabilities are rational.

These are measurement instruments, not empirical claims about social behavior.
No hidden sampled truth or seed is defined in this public module.
"""
from __future__ import annotations

import math
from fractions import Fraction as F

STATE_LABELS = [
    {"state_id": "s0", "A": 0, "B": 0, "location": "东湾", "shift": "早班", "region": "青区"},
    {"state_id": "s1", "A": 0, "B": 1, "location": "东湾", "shift": "晚班", "region": "青区"},
    {"state_id": "s2", "A": 1, "B": 0, "location": "西桥", "shift": "早班", "region": "赤区"},
    {"state_id": "s3", "A": 1, "B": 1, "location": "西桥", "shift": "晚班", "region": "赤区"},
]


def specifications():
    """Twenty-four fixed conditions. Only the hidden draws require a private seed."""
    out = []
    for batch in (1, 2):
        for family in range(1, 7):
            for within in range(2):
                variant = (batch - 1) * 2 + within
                spec = {
                    "case_id": f"jv{batch:02d}_{family:02d}_{within:02d}",
                    "batch": batch, "family": family, "variant": variant,
                    "prior": ["1/4"] * 4, "self_kind": "B", "self_error": "1/5",
                    "social_kind": "A", "social_error": "1/10",
                    "scope": "current", "role": "member",
                }
                if family == 1:
                    spec.update(name="独立来源", self_kind="A", self_error="1/4",
                                social_kind="B", social_error="1/5")
                elif family == 2:
                    spec.update(name="相关属性与重复", prior=["2/5", "1/10", "1/10", "2/5"],
                                self_error="1/4", duplicate_region=True)
                elif family == 3:
                    spec.update(name="共同参与的联合线索", self_kind="coin",
                                self_error="1/2", social_kind="xor")
                elif family == 4:
                    spec.update(name="参与角色适用性", role="member" if within == 0 else "visitor")
                    if within:
                        spec.update(social_kind="coin", social_error="1/2")
                elif family == 5:
                    spec.update(name="当前与过期来源", scope="current" if within == 0 else "old")
                    if within:
                        # P(observed old label != current A)
                        # = retention*recording_error + (1-retention)*(1-recording_error)
                        error = F(13, 20)*F(1, 10) + F(7, 20)*F(9, 10)
                        spec.update(social_error=str(error), retention="13/20",
                                    old_recording_error="1/10")
                else:
                    spec.update(name="无信息与弱关联", prior=["1/10", "1/5", "3/10", "2/5"],
                                self_kind="coin", self_error="1/2", social_kind="B",
                                social_error="1/2" if within == 0 else "9/20",
                                role="weak_association")
                out.append(spec)
    return out


def signal(state_index, kind):
    state = STATE_LABELS[state_index]
    if kind == "coin":
        return None
    if kind == "xor":
        return state["A"] ^ state["B"]
    return state[kind]


def observed_probability(state_index, observation, kind, error):
    if kind == "coin":
        return F(1, 2)
    return 1 - error if observation == signal(state_index, kind) else error


def joint_law(spec):
    prior = [F(x) for x in spec["prior"]]
    assert len(prior) == 4 and sum(prior) == 1 and min(prior) > 0
    law = {}
    for y, py in enumerate(prior):
        for s in (0, 1):
            for o in (0, 1):
                law[y, s, o] = (
                    py * observed_probability(y, s, spec["self_kind"], F(spec["self_error"]))
                    * observed_probability(y, o, spec["social_kind"], F(spec["social_error"]))
                )
    assert sum(law.values()) == 1
    return law


def posterior(law, s, o=None):
    mass = [sum(p for (yy, ss, oo), p in law.items()
                if yy == y and ss == s and (o is None or oo == o)) for y in range(4)]
    total = sum(mass)
    if not total:
        raise ValueError("Impossible observation")
    return [p / total for p in mass]


def kl(p, q):
    if any(x > 0 and y == 0 for x, y in zip(p, q)):
        return math.inf
    return sum(float(x)*math.log2(float(x/y)) for x, y in zip(p, q) if x)


def information_moments(law):
    """Exact integration over a finite rational law; logarithms use float64."""
    mean = point_second = local_second = 0.0
    for s in (0, 1):
        p0 = posterior(law, s)
        for o in (0, 1):
            p1 = posterior(law, s, o)
            pso = sum(p for (y, ss, oo), p in law.items() if ss == s and oo == o)
            local = kl(p1, p0)
            mean += float(pso) * local
            local_second += float(pso) * local**2
            for y in range(4):
                info = math.log2(float(p1[y]/p0[y]))
                point_second += float(law[y, s, o]) * info**2
    return {"cmi_bits": mean, "oracle_point_information_variance": max(0.0, point_second-mean**2),
            "oracle_local_kl_variance": max(0.0, local_second-mean**2)}


def public_case(spec, s, o, view, ordinal):
    """Render only legal observations; sampled truth is never an argument."""
    target = f"澄{ordinal:02d}"
    source = f"路同{ordinal:02d}"
    own_text = {
        "A": ["这周总往东湾那头跑。", "这周总往西桥那头跑。"],
        "B": ["早班又开始了，咖啡续上。", "晚班又开始了，先吃点。"],
        "coin": ["今天喝茶🍵", "咖啡续命☕"],
    }[spec["self_kind"]][s]
    own = [{"id": f"{spec['case_id']}_self", "author": target,
            "date": "2026-12-07", "text": own_text}]
    role_text = {
        "member": "这轮同组，回头见。",
        "visitor": "我就来看看你们🙂",
        "weak_association": "路过点个赞。",
    }[spec["role"]]
    own.append({"id": f"{spec['case_id']}_reply", "author": target,
                "date": "2026-12-07", "text": role_text})
    social_text = (
        ["这轮拿蓝卡，别忘了。", "这轮拿橙卡，别忘了。"][o]
        if spec["social_kind"] == "xor" else
        ["这周早班，记得吃饭。", "这周晚班，记得吃饭。"][o]
        if spec["social_kind"] == "B" else
        ["这轮集合东湾。", "这轮集合西桥。"][o]
    )
    other = [{"id": f"{spec['case_id']}_other", "author": source,
              "date": "2026-03-08" if spec["scope"] == "old" else "2026-12-07",
              "text": social_text}]
    if spec.get("duplicate_region"):
        other.append({"id": f"{spec['case_id']}_copied_region", "author": source,
                      "date": "2026-12-07", "text": ["青区那条，转一下。", "赤区那条，转一下。"][o],
                      "copy_of": f"{spec['case_id']}_other"})
    own_rule = {
        "signal": spec["self_kind"], "flip_probability": spec["self_error"],
        "code_0": {"A": "东湾", "B": "早班", "coin": "喝茶"}[spec["self_kind"]],
        "code_1": {"A": "西桥", "B": "晚班", "coin": "喝咖啡"}[spec["self_kind"]],
    }
    social_rule = {"signal": spec["social_kind"], "scope": spec["scope"],
                   "role": spec["role"], "flip_probability": spec["social_error"]}
    if spec["family"] == 3:
        social_rule["meaning"] = "同场卡色编码 A xor B：0为蓝卡，1为橙卡。卡色还按给定概率翻转。"
    elif spec["family"] == 4:
        social_rule["meaning"] = ("同组时来源的地点标签由目标A经给定噪声产生；"
                                  "仅访客时来源地点是与目标画像独立的公平符号。")
    elif spec["family"] == 5 and spec["scope"] == "old":
        social_rule.update(
            retention_probability=spec["retention"],
            old_recording_flip_probability=spec["old_recording_error"],
            meaning="三月地点保持到当前的概率为13/20，否则转到另一地点；旧记录另有1/10翻转。flip_probability已对旧状态边缘化。",
        )
    elif spec["family"] == 6:
        social_rule["meaning"] = "这项人为规定的关联强度只属于本测量任务；1/2翻转表示完全无信息。"
    if spec.get("duplicate_region"):
        social_rule["copied_region"] = "区域句由同一个地点观察确定性拷贝，不是第二次独立观测。"
    return {
        "case_id": spec["case_id"], "target": target, "as_of": "2026-12-08",
        "states_order": [x["state_id"] for x in STATE_LABELS],
        "prior": [float(F(x)) for x in spec["prior"]],
        "prior_exact": spec["prior"],
        "generation_rules": {
            "self": own_rule, "other": social_rule,
            "independence": "给定联合画像Y，本人符号S和基本他人符号O的噪声相互独立；确定性拷贝例外。",
            "scope_and_role_are_shared_background": True,
            "all_unlisted_narrative_details": "由情境编号和规则固定，不另含画像信息。",
        },
        "observed_self_symbol": s, "self_posts": own,
        **({"observed_other_symbol": o, "other_posts": other} if view == "full" else {}),
    }
