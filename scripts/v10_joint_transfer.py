"""Cross two real selector paths with two equal-call readers on new fictional worlds."""

from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_interaction_study as interaction, v10_variable_routes as variable
from scripts.v10_identity_bridge import prompt
from scripts.v10_navigation_pilot import report_diagnosis
from scripts.v10_replay import inputs
from scripts.v10_study import LOCAL, RESEARCH, RESULTS, StudyReader
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired
from src.study_io import digest, load
from src.v10_episodes import score
from src.v10_navigation import Navigation


PROTOCOL = RESEARCH / "joint_transfer_registration.md"
TRACKS = (("interaction-scope", interaction, "reserve"), ("variable-routes", variable, "completion"))
READERS = ("direct_review", "bridge_review")


def experiment():
    study = StudyReader("joint-transfer")
    source_sets = []
    archive = [Path(__file__), PROTOCOL, ROOT / "scripts/v10_identity_bridge.py", ROOT / "src/v10_episodes.py"]
    for track, module, candidate in TRACKS:
        worlds = load(module.CORPUS)["worlds"]
        refs = {row["id"]: row["events"] for row in load(module.REFERENCE)["worlds"]}
        result_file = RESULTS / f"{track}.json"
        result = load(result_file)
        if result["complete_cells"] != result["registered_cells"]:
            raise ValueError(f"Incomplete source selection cannot enter comparison: {track}")
        source_sets.append((track, candidate, worlds, refs, result["worlds"]))
        archive.extend([module.CORPUS, module.REFERENCE, result_file])
        for world in worlds:
            group = world["id"]
            for select in ("generic", candidate):
                cell = result["worlds"][group]["policies"][select]
                archive.extend([LOCAL / track / group / cell["report_request"] / "receipt.json",
                                LOCAL / track / group / f"{select}-trajectory.json"])
    study.seal([track[2] for track in source_sets], archive)

    results, seen, logical = {}, {}, set()
    contrasts = ("full", "selection", "reader_generic", "reader_candidate", "interaction")
    differences = {track: {key: [] for key in contrasts} for track, _, _, _, _ in source_sets}
    for track, candidate, worlds, refs, trials in source_sets:
        for world in worlds:
            key = world["id"]
            env = Navigation(world)
            ref = refs[key]
            cells = {}
            results[key] = {"selection_cohort": track, "cells": cells}
            for selection in ("generic", candidate):
                route = trials[key]["policies"][selection]
                directories = LOCAL / track / key
                original_receipt, original_packet, original = inputs(directories / route["report_request"])
                pages = env.observation(route["path"])["pages"]
                visible = {"target": world["target"], "pages": pages}
                if original_receipt["reference_sha"] != digest(ref) or original_packet != prompt(visible, None, "direct_draft"):
                    raise ValueError("Shared first draft came from other visible material or reference")
                cell = {"path": route["path"], "judged_acquired_facts": len(route["opportunity"]["acquired"]),
                        "first_read_recovered": len(route["acquired_and_recovered"]), "readers": {}}
                cells[selection] = cell
                order = sorted(READERS, key=lambda arm: sha256(f"joint-transfer/{key}/{selection}/{arm}".encode()).digest())
                for read in order:
                    packet = prompt(visible, original, read)
                    job = key, f"{read}-{digest(packet)[:16]}"
                    logical.add((key, selection, read))
                    if job not in seen:
                        scorer = variable.grade if track == "variable-routes" else score
                        seen[job] = study.run_packet(*job, packet, ref, lambda ans: scorer(ans, ref, pages))[0]
                    reply = seen[job]
                    if reply is None:
                        continue
                    archived = reply["metrics"]
                    cell["readers"][read] = {"request": job[1], "metrics": archived,
                                            **report_diagnosis(route["opportunity"], archived)}
            if all(set(value["readers"]) == set(READERS) for value in cells.values()):
                gd, gb = (len(cells["generic"]["readers"][arm]["acquired_and_recovered"]) for arm in READERS)
                cd, cb = (len(cells[candidate]["readers"][arm]["acquired_and_recovered"]) for arm in READERS)
                pair = {"full": cb - gd, "selection": cd - gd, "reader_generic": gb - gd,
                        "reader_candidate": cb - cd, "interaction": (cb - cd) - (gb - gd)}
                for name, delta in pair.items():
                    differences[track][name].append(delta)
    required = 4 * sum(len(batch[2]) for batch in source_sets)
    count = sum(len(cell["readers"]) for result in results.values() for cell in result["cells"].values())
    physically_expected = len(seen) if count == required else max(len(seen), len(study.receipts) + 1)
    study.finish(physically_expected, {"worlds": results, "registered_cells": required, "complete_cells": count,
        "reader_method_pairs_by_cohort": {track: {name: _paired(rows) for name, rows in pairs.items()}
                                        for track, pairs in differences.items()},
        "logical_read_requests": len(logical), "resource": cost_by_arm(study.receipts),
        "scope": "New author-set development navigation; no new selector calls or reuse of the first joint cohort."})


if __name__ == "__main__":
    experiment()
