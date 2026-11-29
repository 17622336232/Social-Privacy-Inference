"""Prospective open episode comparison on new fictional lifecycle worlds."""

from hashlib import sha256
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_episode_pilot import packet
from scripts.v10_study import RESEARCH, StudyReader
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired
from src.study_io import load
from src.v8_evaluation import prf
from src.v10_episodes import score


CORPUS = RESEARCH / "fictional_episodes_extension.json"
REFERENCE = RESEARCH / "fictional_episodes_extension_independent_reference.json"
PROTOCOL = RESEARCH / "episode_extension_registration.md"
REVIEW_ARMS = ("direct_review", "scoped_review")
COMMON = ("未知字段必须写 value:null 和空 citations 数组。角色可用支持文字的原语种简写，避免翻译时改变职责。"
          "一条引文可用于多个字段；独立场次分别分组。")
SCOPES = {
    "same_booking_candidate": r"same (?:tickets?|register|registration|booking|slips?)|still (?:valid|use)|改至|延期|原登记|原号|沿用",
    "new_booking_or_cancellation_candidate": r"cancel|new (?:sign|list|plan|registration|sheet)|另办|取消|新登记|另开|新表",
    "invitation_absence_or_alias_candidate": r"could not|did not|won't|invited|intend|\B@|没来|不参加|邀请|打算|昵称|账号|代为",
}


def view(world, draft, arm):
    data = packet(world, draft, "direct_draft" if arm == "direct_draft" else "direct_review")
    data["instructions"] += COMMON
    if arm == "scoped_review":
        data["instructions"] += ("对提示的版本证据做反例核验：原登记沿用还是重新登记。再把参与或岗位的证据"
                                  "限定在该场次和同一名参与者；独立判定计划、缺席和实际执行。完整处理其余原文。"
                                  "程序标出的行仅为候选，不是参考答案。")
        lines = [line for page in data["pages"] for line in page["lines"]]
        data["possible_scope_evidence"] = {key: [line["id"] for line in lines if re.search(pattern, line["text"], re.I)]
                                           for key, pattern in SCOPES.items()}
    return data


def main():
    worlds = load(CORPUS)["worlds"]
    refs = {r["id"]: r["events"] for r in load(REFERENCE)["worlds"]}
    if {w["id"] for w in worlds} != refs.keys():
        raise ValueError("Blind coverage differs from registration")
    study = StudyReader("episode-extension")
    study.seal(worlds, [CORPUS, REFERENCE, PROTOCOL, Path(__file__), ROOT / "src/v10_episodes.py",
                        ROOT / "scripts/v10_episode_pilot.py", ROOT / "scripts/v10_study.py"])
    details = {}
    variants = ("independent", "author")
    for world in worlds:
        key, pages = world["id"], world["pages"]
        truth = dict(zip(variants, (refs[key], world["events"]), strict=True))

        def grade(answer):
            return {name: score(answer, reference, pages) for name, reference in truth.items()}

        row, draft = study.run_packet(key, "direct_draft", view(world, None, "direct_draft"), truth, grade)
        if row is None:
            continue
        details[key] = {"direct_draft": row["metrics"]}
        for arm in sorted(REVIEW_ARMS, key=lambda a: sha256(f"episode-extension/{key}/{a}".encode()).digest()):
            row, _ = study.run_packet(key, arm, view(world, draft, arm), truth, grade)
            if row is not None:
                details[key][arm] = row["metrics"]
    by_arm = {}
    for arm in ("direct_draft", *REVIEW_ARMS):
        by_arm[arm] = {}
        for v in variants:
            rows = [world[arm][v]["strict_events"] for world in details.values() if arm in world]
            by_arm[arm][v] = prf(*(sum(r[k] for r in rows) for k in ("tp", "fp", "fn")))
    differences = []
    for world in details.values():
        if all(k in world for k in REVIEW_ARMS):
            a, b = (world[k]["independent"]["strict_events"]["f1"] for k in REVIEW_ARMS)
            if a is not None or b is not None:
                differences.append((b or 0) - (a or 0))
    study.finish(len(worlds) * 3, {"worlds": details, "strict_by_arm": by_arm,
                                   "scoped_minus_direct_paired_strict_f1": _paired(differences),
                                   "resource": cost_by_arm(study.receipts)})


if __name__ == "__main__":
    main()
