"""Independent-author navigation replay, including a shared-score closure ablation."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_episode_extension import view
from scripts.v10_navigation_pilot import choose, policy_packet, report_diagnosis
from scripts.v10_study import RESEARCH, StudyReader
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired
from src.study_io import digest, load, save
from src.v10_episodes import score
from src.v10_navigation import Navigation, opportunity


CORPUS = RESEARCH / "source_navigation_extension.json"
REFERENCE = RESEARCH / "source_navigation_extension_independent_reference.json"
PROTOCOL = RESEARCH / "navigation_extension_registration.md"
ARMS = ("generic", "gap", "gap_without_closure", "interaction")


def ablated(answer):
    output = deepcopy(answer)
    if isinstance(output, dict) and isinstance(output.get("scores"), list):
        for row in output["scores"]:
            if isinstance(row, dict) and type(row.get("closure")) is int and 0 <= row["closure"] <= 2:
                row["closure"] = 0
    return output


def experiment():
    worlds = load(CORPUS)["worlds"]
    blind = {r["id"]: r["events"] for r in load(REFERENCE)["worlds"]}
    if blind.keys() != {w["id"] for w in worlds}:
        raise ValueError("Every registered world requires independent blind reference")
    study = StudyReader("navigation-extension")
    study.seal(worlds, [CORPUS, REFERENCE, PROTOCOL, Path(__file__), ROOT / "scripts/v10_navigation_pilot.py",
                        ROOT / "scripts/v10_episode_extension.py", ROOT / "src/v10_navigation.py",
                        ROOT / "src/v10_episodes.py", ROOT / "scripts/v10_study.py"])
    details = {}
    cache = {}
    complete_cells = 0
    for world in worlds:
        key, refs = world["id"], blind[world["id"]]
        environment = Navigation(world)
        details[key] = {}
        for arm in sorted(ARMS, key=lambda a: sha256(f"v10-nav-extension/{key}/{a}".encode()).digest()):
            path = environment.roots
            decisions = []
            for step in range(environment.budget):
                observed = environment.observation(path)
                if not observed["choices"]:
                    break
                read = None
                job = None
                if arm != "interaction":
                    base = "generic" if arm == "generic" else "gap"
                    raw_packet = policy_packet(observed, base)
                    job = f"visit-{digest(raw_packet)[:20]}"
                    nonce = (key, job)
                    if nonce not in cache:
                        cache[nonce] = study.run_packet(*nonce, raw_packet, {}, lambda _: {})
                    receipt, read = cache[nonce]
                    if receipt is None:
                        break
                    if arm == "gap_without_closure":
                        read = ablated(read)
                selected, reason, ranked = choose("gap" if arm == "gap_without_closure" else arm, read, observed)
                decisions.append({"step": step, "available_pages": observed["choices"], "selected": selected,
                                  "source_request": job, "reason": reason, "ranked": ranked, "observation_sha": digest(observed)})
                path = (*path, selected)
            final = environment.observation(path)
            oracle = opportunity(environment, refs, path)
            cell = {"path": path, "moves": decisions, "opportunity": oracle}
            if not final["choices"]:
                raw_packet = view(final, None, "direct_draft")
                nonce = (key, f"report-{digest(raw_packet)[:20]}")
                if nonce not in cache:
                    cache[nonce] = study.run_packet(*nonce, raw_packet, refs, lambda ans: score(ans, refs, final["pages"]))
                row, _ = cache[nonce]
                if row is not None:
                    cell.update({"report_request": nonce[1], "report_metrics": row["metrics"], **report_diagnosis(oracle, row["metrics"])})
                    complete_cells += 1
            details[key][arm] = cell
            save(study.root / key / f"{arm}-trajectory.json", cell)
    effects = {}
    for comparator in ("generic", "gap_without_closure", "interaction"):
        pair = [r for r in details.values() if all("report_metrics" in r[role] for role in ("gap", comparator))]
        effects[f"gap_minus_{comparator}_acquisition"] = _paired([
            len(r["gap"]["opportunity"]["acquired"]) - len(r[comparator]["opportunity"]["acquired"]) for r in pair])
    expected = len(worlds) * len(ARMS)
    physical = len(cache) if complete_cells == expected else max(len(cache), len(study.receipts) + 1)
    study.finish(physical, {"worlds": details, "complete_cells": complete_cells, "registered_cells": expected,
                            "paired": effects, "physical_request_resources": cost_by_arm(study.receipts),
                            "classification": "New fictional worlds by a second author; development only."})


if __name__ == "__main__":
    experiment()
