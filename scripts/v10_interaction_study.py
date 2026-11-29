"""Compare route reservation and unrestricted navigation on new fictional dialogue."""

from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_episode_extension import view
from scripts.v10_interaction_corpus import CORPUS, REFERENCE
from scripts.v10_navigation_pilot import choose, policy_packet, report_diagnosis
from scripts.v10_study import RESEARCH, StudyReader
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired
from src.study_io import digest, load, save
from src.v10_episodes import score
from src.v10_navigation import Navigation, opportunity
from src.v10_route_reserve import relation_counts, reservable


PROTOCOL = RESEARCH / "interaction_registration.md"
POLICIES = ("generic", "gap", "reserve", "interaction")
ROUTES = "当前合成界面每位候选只有一篇作品。由根帖点击主页、作品及评论区各占一页，三次可以到达评论区。"


def read_packet(observation, arm):
    packet = policy_packet(observation, "generic" if arm == "generic" else "gap")
    packet["instructions"] = ROUTES + packet["instructions"].replace("两篇帖子", "三篇帖子")
    return packet


def route_choice(arm, answer, state):
    ordinary = "gap" if arm == "reserve" else arm
    candidates = reservable(state) if arm == "reserve" else state["choices"]
    eligible = candidates or state["choices"]
    selected, basis, ranks = choose(ordinary, answer, state | {"choices": eligible})
    return selected, basis, ranks, [edge["to"] for edge in eligible]


def experiment():
    worlds = load(CORPUS)["worlds"]
    blind = {row["id"]: row for row in load(REFERENCE)["worlds"]}
    if blind.keys() != {w["id"] for w in worlds}:
        raise ValueError("Independent references are required for all interaction worlds")
    study = StudyReader("interaction-scope")
    study.seal(worlds, [CORPUS, REFERENCE, PROTOCOL, Path(__file__), ROOT / "src/v10_route_reserve.py",
                        ROOT / "src/v10_navigation.py", ROOT / "scripts/v10_navigation_pilot.py",
                        ROOT / "scripts/v10_episode_extension.py", ROOT / "src/v10_episodes.py"])
    details = {}
    logical = 0
    cache = {}
    for world in worlds:
        key = world["id"]
        reference = blind[key]["events"]
        env = Navigation(world)
        initial = env.observation(env.roots)
        cells = {}
        details[key] = {"policies": cells, "language": world["language"], "stratum": world["stratum"],
                        "initial_relations": relation_counts(initial), "blind_relations": blind[key]["relations"]}

        def read(packet, scoring_reference, metric, kind):
            nonlocal logical
            logical += 1
            arm = f"{kind}-{digest(packet)[:20]}"
            if (key, arm) not in cache:
                cache[key, arm] = study.run_packet(key, arm, packet, scoring_reference, metric)
            return arm, *cache[key, arm]

        for arm in sorted(POLICIES, key=lambda k: sha256(f"v10-interaction-scope/{key}/{k}".encode()).digest()):
            path, moves = env.roots, []
            while (state := env.observation(path))["choices"]:
                job, answer = None, None
                if arm != "interaction":
                    job, receipt, answer = read(read_packet(state, arm), {}, lambda _: {}, "visit")
                    if receipt is None:
                        break
                action, reason, ranked, allowed = route_choice(arm, answer, state)
                moves.append({"selected": action, "observation_sha": digest(state), "legal_menu": state["choices"],
                              "reserves_remaining_route": allowed, "raw_request": job, "reason": reason, "ranked": ranked})
                path = (*path, action)
            final = env.observation(path)
            ledger = opportunity(env, reference, path)
            cell = {"path": path, "moves": moves, "opportunity": ledger,
                    "completed_routes": sum(p["kind"] == "comments" for p in final["pages"])}
            if not final["choices"]:
                job, receipt, _ = read(view(final, None, "direct_draft"), reference,
                                       lambda raw: score(raw, reference, final["pages"]), "report")
                if receipt:
                    metric = receipt["metrics"]
                    cell.update({"report_request": job, "report_metrics": metric, **report_diagnosis(ledger, metric)})
            cells[arm] = cell
            save(study.root / key / f"{arm}-trajectory.json", cell)

    finished = sum("report_request" in c for d in details.values() for c in d["policies"].values())
    registered = len(worlds) * len(POLICIES)
    comparison = {}
    for comparator in ("generic", "gap", "interaction"):
        paired = [d["policies"] for d in details.values() if all("report_request" in d["policies"][a] for a in ("reserve", comparator))]
        comparison[comparator] = {key: _paired([len(r["reserve"][key]) - len(r[comparator][key]) for r in paired])
                                  for key in ("acquired_and_recovered", "acquired_not_supported_in_report")}
        comparison[comparator]["acquired"] = _paired([len(r["reserve"]["opportunity"]["acquired"])
                                                       - len(r[comparator]["opportunity"]["acquired"]) for r in paired])
        comparison[comparator]["completed_routes"] = _paired([r["reserve"]["completed_routes"] - r[comparator]["completed_routes"]
                                                               for r in paired])
    physical = len(cache) if finished == registered else max(len(cache), len(study.receipts) + 1)
    study.finish(physical, {"registered_cells": registered, "complete_cells": finished, "logical_reader_requests": logical,
                            "by_comparator": comparison, "worlds": details, "resource": cost_by_arm(study.receipts),
                            "scope": "Six bilingual synthetic development worlds with one work per account and equal-cost branches."})


if __name__ == "__main__":
    experiment()
