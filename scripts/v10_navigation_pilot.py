"""Run the same fictional page interface under three model policies and a relation ranker."""

from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_episode_pilot import packet as episode_packet
from scripts.v10_study import RESEARCH, StudyReader
from scripts.v5_trials import POLICY
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired
from src.study_io import digest, load, save
from src.v10_episodes import score
from src.v10_navigation import Navigation, interaction_rank, opportunity


CORPUS = RESEARCH / "source_navigation_pilot.json"
REFERENCE = RESEARCH / "source_navigation_independent_reference.json"
MODEL_POLICIES = ("generic", "autoprofiler", "gap")
POLICIES = (*MODEL_POLICIES, "interaction")
NAVIGATE = ("在完全虚构的封闭环境内逐页阅读。初始材料是目标账户的两篇帖子，包括可见互动和入口。"
            "当前材料为已经读过的页面。choices 是此时所有合法动作。每次读一页，不可预见其正文。"
            "目标是在剩余页数内取得能支持目标人物实际参与和角色的新证据。允许不同作者提供联合见证。"
            "同一人频繁互动不保证其作品有新增事实。打开一页后可在下一轮继续决定。")
FREE = '选择一项合法的下一页，返回 JSON {"next":"合法 ID","because":"简短依据"}。'
GAP = ("先依据可见原文区分已支持事实、缺少证据的线索和无根据猜测。"
       "对所有有合理价值的可见入口独立估计三项整数 0、1、2。"
       "new 是有希望发现新的有据人物事实，closure 是补上已看到线索的另一必要证据，"
       "redundancy 是页面很可能只重复已知内容。未看正文的推估不当成事实。"
       '返回 JSON {"scores":[{"next":"合法 ID","new":0,"closure":0,"redundancy":0,"cites":["可见原文行 ID"]}]}。')


def policy_packet(observation, method):
    guidance = {"generic": "自由比较相关性、互动、信息增量和合法后续入口。",
                "autoprofiler": POLICY["autoprofiler"], "gap": ""}[method]
    return observation | {"instructions": NAVIGATE + guidance + (GAP if method == "gap" else FREE)}


def choose(method, answer, state):
    options = {row["to"] for row in state["choices"]}
    ordered = interaction_rank(state)
    if method == "interaction":
        return ordered[0]["to"], "interaction_rank", []
    if method == "gap" and isinstance(answer, dict) and isinstance(answer.get("scores"), list):
        citations = {line["id"] for page in state["pages"] for line in page["lines"]}
        candidates = {}
        for item in answer["scores"]:
            if (isinstance(item, dict) and isinstance(item.get("next"), str) and item["next"] in options
                    and isinstance(item.get("cites"), list) and all(isinstance(k, str) and k in citations for k in item["cites"])
                    and all(type(item.get(k)) is int and 0 <= item[k] <= 2 for k in ("new", "closure", "redundancy"))):
                # Fixed before the V10 navigation reader run. Each action costs one page.
                candidates.setdefault(item["next"], item["new"] + item["closure"] - item["redundancy"])
        if candidates:
            ranking = sorted(candidates, key=lambda k: (-candidates[k], k))
            return ranking[0], "gap_scores", [{"page": k, "score": candidates[k]} for k in ranking]
    if method != "gap" and isinstance(answer, dict) and isinstance(answer.get("next"), str) and answer["next"] in options:
        return answer["next"], "legal_model_choice", []
    return ordered[0]["to"], "invalid_answer_common_fallback", []


def report_diagnosis(ledger, metric):
    recovered = set()
    for row in metric["records"]:
        if row["reference"] is not None:
            recovered.update((row["reference"], field) for field, outcome in row["field_outcomes"].items()
                             if outcome == "supported")
    acquired = {tuple(f) for f in ledger["acquired"]}
    return {"acquired_and_recovered": sorted(acquired & recovered),
            "acquired_not_supported_in_report": sorted(acquired - recovered)}


def main():
    study = StudyReader("navigation-pilot")
    worlds = load(CORPUS)["worlds"]
    references = {row["id"]: row["events"] for row in load(REFERENCE)["worlds"]}
    if {w["id"] for w in worlds} != references.keys():
        raise ValueError("Independent navigation reference does not cover every registered world")
    study.seal(worlds, [CORPUS, REFERENCE, RESEARCH / "pilot_protocol.md", RESEARCH / "navigation_registration.md", Path(__file__),
                        ROOT / "src/v10_navigation.py", ROOT / "src/v10_episodes.py",
                        ROOT / "scripts/v10_episode_pilot.py", ROOT / "scripts/v10_study.py"])
    details = {}
    for world in worlds:
        key = world["id"]
        environment = Navigation(world)
        truth = references[key]
        details[key] = {}
        stable_order = sorted(POLICIES, key=lambda arm: sha256(f"nav-v10/{key}/{arm}".encode()).digest())
        for arm in stable_order:
            path = environment.roots
            moves = []
            for page_count in range(environment.budget):
                state = environment.observation(path)
                if not state["choices"]:
                    break
                answer = None
                if arm in MODEL_POLICIES:
                    row, answer = study.run_packet(key, f"{arm}-visit{page_count}", policy_packet(state, arm), {}, lambda _: {})
                    if row is None:
                        break
                action, decision, scores = choose(arm, answer, state)
                moves.append({"visible_page_ids": path, "legal_menu": state["choices"], "selected": action, "decision": decision,
                              "optional_scores": scores, "observation_sha": digest(state)})
                path = (*path, action)
            terminal = environment.observation(path)
            ledger = opportunity(environment, truth, path)
            snapshot = {"path": path, "moves": moves, "opportunity": ledger}
            if not terminal["choices"]:
                report_materials = {"target": environment.target, "pages": terminal["pages"]}
                group_report = episode_packet(report_materials)
                row, _ = study.run_packet(key, f"{arm}-report", group_report, truth,
                                           lambda result: score(result, truth, terminal["pages"]))
                if row:
                    snapshot["report_metrics"] = row["metrics"]
                    snapshot.update(report_diagnosis(ledger, row["metrics"]))
            save(study.root / key / f"{arm}-trajectory.json", snapshot)
            details[key][arm] = snapshot
    out = {arm: {"compared_worlds": sum("report_metrics" in values[arm] for values in details.values()),
                 **{k: sum(len(values[arm][k]) for values in details.values() if k in values[arm])
                    for k in ("acquired_and_recovered", "acquired_not_supported_in_report")}}
           for arm in POLICIES}
    effects = [len(arms["gap"]["opportunity"]["acquired"]) - len(arms["generic"]["opportunity"]["acquired"])
               for arms in details.values() if all("report_metrics" in arms[k] for k in ("gap", "generic"))]
    expected = sum(w["budget"] * len(MODEL_POLICIES) + len(POLICIES) for w in worlds)
    study.finish(expected, {"by_policy": out, "worlds": details, "gap_minus_direct_paired_new_facts": _paired(effects),
                            "resources": cost_by_arm(study.receipts),
                            "classification": "Four fictional development groups, not a formal comparison."})


if __name__ == "__main__":
    main()
