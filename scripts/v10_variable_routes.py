"""Run a same-budget comparison on fictional unequal-length navigation routes."""

from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_episode_extension import view
from scripts.v10_navigation_pilot import NAVIGATE, choose, policy_packet, report_diagnosis
from scripts.v10_study import RESEARCH, StudyReader
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired
from src.study_io import digest, load, save
from src.v10_completion_plan import choose_completion
from src.v10_episodes import decode, score, visible_ids
from src.v10_navigation import Navigation, available_facts, opportunity


CORPUS = RESEARCH / "variable_route_worlds.json"
REFERENCE = RESEARCH / "variable_route_independent_reference.json"
PROTOCOL = RESEARCH / "variable_route_registration.md"
ARMS = ("generic", "completion", "cost_blind", "interaction")
GUIDANCE = ("从可见文字里识别仍缺直接见证的新事实。指出能把该事实证实的一条或多条必要的后续路线。"
            "一条路线以现在合法菜单中的一页起步，估算从它起步合计还需要几次访问。说明依据是当前可见的哪几行。"
            "同一个已见事件复用同一个锚点行 ID，anchor 必须在 cites 中。用 field 指明 participation、role、time、state 或 label。"
            "如果一个事实需要不同路线才能证明，把它们同时写到同一计划的 entries；替代路线分开写但复用事件锚点和 field。"
            "不许用不可见编号、声称已读隐藏页，或把关系强弱当成事实见证。不给没有可见依据的具体事实分配计划。"
            "confidence 为 1（可能）或 2（可见线索明确）。总共最多八项。严格输出 "
            '{"plans":[{"claim":"待证事实","anchor":"见过的事件锚点行 ID","field":"role","confidence":1,"cites":["锚点行 ID"],'
            '"entries":[{"next":"合法页面 ID","total_pages":2}]}]}。')


def packet(observed, arm):
    if arm == "generic":
        out = policy_packet(observed, arm)
    else:
        out = observed | {"instructions": NAVIGATE + GUIDANCE}
    out["instructions"] = out["instructions"].replace("两篇帖子", "三篇帖子")
    return out


def choose_action(arm, raw, state):
    if arm in ("completion", "cost_blind"):
        return choose_completion(state, raw, ignore_cost=arm == "cost_blind")
    next_page, kind, ranking = choose(arm, raw, state)
    return next_page, {"source": kind, "ranked": ranking}


def two_author_max(env, reference):
    initial = available_facts(reference, env.lines(env.roots))
    authors = sorted({a["author"] for a in env.observation(env.roots)["choices"]})
    return max(len(available_facts(reference, env.lines(path)) - initial) for pair in combinations(authors, 2)
               for path in env.search(set(pair)))


def grade(answer, reference, pages):
    metrics = score(answer, reference, pages)
    membership = Counter(line for event in reference for line in set(event["member_lines"]))
    exclusive = {event["id"]: {line for line in event["member_lines"] if membership[line] == 1} for event in reference}
    visible = visible_ids(pages)
    predictions, _ = decode(answer, visible)
    merges = [index for index in metrics["merge_predictions"]
              if sum(bool(lines & predictions[index][0]) for lines in exclusive.values()) > 1]
    chosen = [row | {"member_lines": sorted(exclusive[row["id"]])} for row in reference]
    metrics["multi_event_membership_diagnostic"] = {
        "exclusive_lines_overlap_multiple_events": merges,
        "shared_line_or_ambiguous": [index for index in metrics["merge_predictions"] if index not in merges],
        "strict_with_exclusive_reference_members_only": score(answer, chosen, pages)["strict_events"],
        "reference_events_without_exclusive_visible_members": sorted(r for r, members in exclusive.items() if not members & visible),
    }
    return metrics


def experiment():
    worlds = load(CORPUS)["worlds"]
    blind = {w["id"]: w["events"] for w in load(REFERENCE)["worlds"]}
    if blind.keys() != {w["id"] for w in worlds}:
        raise ValueError("The unequal-route panel requires independent references")
    study = StudyReader("variable-routes")
    study.seal(worlds, [CORPUS, REFERENCE, PROTOCOL, Path(__file__), ROOT / "src/v10_completion_plan.py",
                        ROOT / "src/v10_navigation.py", ROOT / "scripts/v10_navigation_pilot.py",
                        ROOT / "scripts/v10_episode_extension.py", ROOT / "src/v10_episodes.py"])
    details, raw_cache = {}, {}
    logical = 0
    for world in worlds:
        key = world["id"]
        env = Navigation(world)
        ref = blind[key]
        cells = {}
        details[key] = {"policies": cells, "stratum": world["stratum"], "two_author_oracle_max": two_author_max(env, ref)}

        def read(payload, kind, evaluator, scoring_reference):
            nonlocal logical
            logical += 1
            job = f"{kind}-{digest(payload)[:20]}"
            if (key, job) not in raw_cache:
                raw_cache[key, job] = study.run_packet(key, job, payload, scoring_reference, evaluator)
            return job, *raw_cache[key, job]

        for arm in sorted(ARMS, key=lambda a: sha256(f"v10-variable/{key}/{a}".encode()).digest()):
            path, moves = env.roots, []
            while (state := env.observation(path))["choices"]:
                raw, job = None, None
                if arm != "interaction":
                    job, row, raw = read(packet(state, arm), "visit", lambda _: {}, {})
                    if row is None:
                        break
                destination, details_for_move = choose_action(arm, raw, state)
                if arm in ("completion", "cost_blind"):
                    alternative = "cost_blind" if arm == "completion" else "completion"
                    details_for_move["same_packet_other_cost_setting"] = choose_action(alternative, raw, state)[0]
                moves.append({"request": job, "legal_menu": state["choices"], "observation_sha": digest(state),
                              "selected": destination, "decision": details_for_move})
                path = (*path, destination)
            shown = env.observation(path)
            ledger = opportunity(env, ref, path)
            cell = {"path": path, "moves": moves, "opportunity": ledger}
            if not shown["choices"]:
                job, row, _ = read(view(shown, None, "direct_draft"), "report", lambda raw: grade(raw, ref, shown["pages"]), ref)
                if row:
                    cell.update({"report_request": job, "report_metrics": row["metrics"], **report_diagnosis(ledger, row["metrics"])})
            cells[arm] = cell
            save(study.root / key / f"{arm}-trajectory.json", cell)

    finished = sum("report_request" in result for w in details.values() for result in w["policies"].values())
    registered = len(worlds) * len(ARMS)
    paired = {}
    for arm in ("generic", "cost_blind", "interaction"):
        comparable = [w["policies"] for w in details.values() if all("report_request" in w["policies"][a] for a in ("completion", arm))]
        paired[arm] = {"acquired": _paired([len(w["completion"]["opportunity"]["acquired"]) - len(w[arm]["opportunity"]["acquired"]) for w in comparable]),
                       "recovered": _paired([len(w["completion"]["acquired_and_recovered"]) - len(w[arm]["acquired_and_recovered"]) for w in comparable])}
    expected = len(raw_cache) if finished == registered else max(len(study.receipts) + 1, len(raw_cache))
    study.finish(expected, {"registered_cells": registered, "complete_cells": finished, "planned_or_cached_input_packets": len(raw_cache),
        "logical_reader_requests": logical, "this_attempt_actual_submissions": study.submissions, "paired": paired,
        "worlds": details, "resource": cost_by_arm(study.receipts), "scope": "Blinded fictional development only, with unequal routes."})


if __name__ == "__main__":
    experiment()
