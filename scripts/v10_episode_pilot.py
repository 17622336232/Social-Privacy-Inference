"""Compare full-text open episode drafts and two equal-call reviewing methods."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_study import RESEARCH, StudyReader
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired
from src.study_io import load
from src.v8_evaluation import prf
from src.v10_episodes import canonical, score


CORPUS = RESEARCH / "fictional_episodes_pilot.json"
REFERENCE = RESEARCH / "fictional_episodes_independent_reference.json"
PROTOCOL = RESEARCH / "pilot_protocol.md"
FORMAT = '''仅返回 JSON {"events":[{"member_lines":["属于本场的原文行 ID"],"fields":{
"label":{"value":"活动名或简短描述","citations":["ID"]},"time":{"value":null,"citations":[]},
"state":{"value":null,"citations":[]},"participation":{"value":null,"citations":[]},
"role":{"value":null,"citations":[]}}}]}。各值分别引足够的原文行。'''
TASK = ("材料来自完全虚构的社交资料。识别材料实际提及的各场经历或正式安排，场次数、名称和提及均未给定。"
        "同名不同场次分开，确属同一安排的改期合并。目标人物的参与和实际职责与其他人的分开。"
        "出席为 attended，有明确不出席证据为 absent。邀请、计划、引用他人或证据不足填 null。"
        "未能确认实际职责填 null。time 用 YYYY-MM-DD 和有证据时的 morning 或 afternoon。"
        "state 为 occurred、planned、cancelled 或 null。无经历则给空数组。")
REVIEW = ("请重新完整阅读原文及上一份草稿。允许增删场次、合并或拆分，修正字段及各自引用。"
          "草稿不是事实依据。独立返回完整的新 JSON。")
CONTRAST = ("对提示的候选疑点，具体尝试反例：同名是否有两次，前后文字是一次改期还是另一场，"
            "被邀请、被转述及实际完成角色的人是否相同；只有能排除混淆时才保留目标参与或角色。"
            "提示可能为空或有误，全文中的新事件也必须处理。")
REVIEW_ARMS = ("direct_review", "contrast_review")


def packet(world, draft=None, arm="direct_draft"):
    data = {"instructions": TASK + FORMAT, "target": world["target"],
            "pages": [{k: p[k] for k in ("id", "author", "lines")} for p in world["pages"]]}
    if arm != "direct_draft":
        data["instructions"] += REVIEW
        data["draft"] = draft
    if arm == "contrast_review":
        data["instructions"] += CONTRAST
        data["possible_conflicts"] = conflicts(data["pages"], draft)
    return data


def conflicts(pages, draft):
    labels = Counter()
    memberships = Counter()
    if isinstance(draft, dict) and isinstance(draft.get("events"), list):
        for event in draft["events"]:
            if not isinstance(event, dict):
                continue
            fields = event.get("fields")
            label = fields.get("label") if isinstance(fields, dict) else None
            if isinstance(label, dict) and isinstance(label.get("value"), str):
                labels[canonical(label["value"])] += 1
            members = event.get("member_lines", [])
            if isinstance(members, list):
                memberships.update({k for k in members if isinstance(k, str)})
    ambiguous = re.compile(r"instead|reschedul|cancel|quoted|invite|could not|did not|morning|afternoon|改期|另办|取消|代班|转述|邀|没来|上午|下午", re.I)
    signals = [line["id"] for page in pages for line in page["lines"] if ambiguous.search(line["text"])]
    return {"lines_with_possible_time_or_actor_contrast": signals[:20],
            "draft_repeated_labels": sorted(k for k, n in labels.items() if n > 1),
            "draft_lines_used_for_multiple_records": sorted(k for k, n in memberships.items() if n > 1)}


def main():
    study = StudyReader("episode-pilot")
    worlds = load(CORPUS)["worlds"]
    second = {w["id"]: w["events"] for w in load(REFERENCE)["worlds"]}
    if {w["id"] for w in worlds} != second.keys():
        raise ValueError("Independent blind reference must cover all registered worlds")
    study.seal(worlds, [CORPUS, REFERENCE, PROTOCOL, Path(__file__), ROOT / "src/v10_episodes.py", ROOT / "scripts/v10_study.py"])
    per_world = {}
    for world in worlds:
        key = world["id"]
        ref = world["events"]
        blinded = second[key]

        def score_both(answer):
            return {"independent": score(answer, blinded, world["pages"]), "author": score(answer, ref, world["pages"])}

        direct, draft = study.run_packet(key, "direct_draft", packet(world), [blinded, ref], score_both)
        if direct is None:
            continue
        metrics = {"direct_draft": direct["metrics"]}
        for arm in sorted(REVIEW_ARMS, key=lambda a: sha256(f"episode-v10/{key}/{a}".encode()).digest()):
            row, _ = study.run_packet(key, arm, packet(world, draft, arm), [blinded, ref], score_both)
            if row:
                metrics[arm] = row["metrics"]
        per_world[key] = metrics
    arms = {}
    for arm in ("direct_draft", *REVIEW_ARMS):
        cases = [metrics[arm]["independent"]["strict_events"] for metrics in per_world.values() if arm in metrics]
        arms[arm] = {"worlds": len(cases), "strict_events": prf(*(sum(row[k] for row in cases) for k in ("tp", "fp", "fn")))}
    effect = []
    for values in per_world.values():
        if all(k in values for k in REVIEW_ARMS):
            a, b = [values[k]["independent"]["strict_events"]["f1"] for k in REVIEW_ARMS]
            if a is not None or b is not None:
                effect.append((b or 0) - (a or 0))
    study.finish(3 * len(worlds), {"by_arm": arms, "worlds": per_world,
        "contrast_minus_direct_group_f1": _paired(effect), "resource": cost_by_arm(study.receipts),
        "classification": "Fictional, open, development only. Both second rounds see identical original text and shared first draft."})


if __name__ == "__main__":
    main()
