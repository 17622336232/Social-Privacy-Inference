"""Cross real click trajectories with two equal-call open readers."""

from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_episode_extension import view
from scripts.v10_navigation_pilot import CORPUS, REFERENCE, POLICIES, report_diagnosis
from scripts.v10_study import LOCAL, RESEARCH, StudyReader
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired
from src.study_io import digest, load
from src.v10_episodes import score
from src.v10_navigation import Navigation


READERS = ("direct_review", "scoped_review")
PROTOCOL = RESEARCH / "joint_registration.md"


def run():
    study = StudyReader("joint-pilot")
    worlds = load(CORPUS)["worlds"]
    reference = {row["id"]: row["events"] for row in load(REFERENCE)["worlds"]}
    sources = []
    for world in worlds:
        key = world["id"]
        for selector in POLICIES:
            directory = LOCAL / "navigation-pilot" / key
            sources += [directory / f"{selector}-trajectory.json", directory / f"{selector}-report" / "receipt.json"]
    stage_inputs = [CORPUS, REFERENCE, PROTOCOL, Path(__file__), ROOT / "scripts/v10_episode_extension.py",
                    ROOT / "src/v10_episodes.py", ROOT / "src/v10_navigation.py", *sources]
    study.seal(worlds, stage_inputs)
    raw, results = {}, {}
    expected = set()
    for world in worlds:
        key = world["id"]
        environment = Navigation(world)
        refs = reference[key]
        cells = results.setdefault(key, {})
        for method in POLICIES:
            root = LOCAL / "navigation-pilot" / key
            trail = load(root / f"{method}-trajectory.json")
            draft_dir = root / f"{method}-report"
            old = load(draft_dir / "receipt.json")
            original = load(draft_dir / old["answer_path"])
            if digest(original) != old["response_sha"] or digest(refs) != old["reference_sha"]:
                raise ValueError("Archived navigation report has changed")
            stop = environment.observation(trail["path"])
            pages = stop["pages"]
            if stop["choices"] or old["metrics"] != score(original, refs, pages):
                raise ValueError("The draft is not the frozen score for this visited material")
            cells[method] = {"direct_draft": report_diagnosis(trail["opportunity"], old["metrics"]), "visits": trail["opportunity"]["paid_visits"]}
            reader_input = {"target": environment.target, "pages": pages}
            order = sorted(READERS, key=lambda a: sha256(f"v10-joint/{key}/{method}/{a}".encode()).digest())
            for arm in order:
                packet = view(reader_input, original, arm)
                nonce = digest(packet)[:18]
                job = key, f"{arm}-{nonce}"
                expected.add(job)
                if job not in raw:
                    row, _ = study.run_packet(*job, packet, refs, lambda answer: score(answer, refs, pages))
                    raw[job] = row
                if raw[job] is not None:
                    row = raw[job]["metrics"]
                    cells[method][arm] = {"receipt_arm": job[1], "metrics": row,
                                          **report_diagnosis(trail["opportunity"], row)}
    summaries = {}
    for selector in POLICIES:
        summaries[selector] = {reader: sum(len(by_selector[selector][reader]["acquired_and_recovered"])
                                           for by_selector in results.values() if reader in by_selector[selector])
                               for reader in ("direct_draft", *READERS)}
    paired = []
    for cell in results.values():
        if "scoped_review" in cell["gap"] and "direct_review" in cell["generic"]:
            candidate = cell["gap"]["scoped_review"]["acquired_and_recovered"]
            comparator = cell["generic"]["direct_review"]["acquired_and_recovered"]
            paired.append(len(candidate) - len(comparator))
    study.finish(len(expected), {"worlds": results, "supported_new_facts_by_cell": summaries,
                                  "paired_full_system_gain": _paired(paired), "resource": cost_by_arm(study.receipts),
                                  "efficiency_note": "Identical actual reader packets within a world share their verified response."})


if __name__ == "__main__":
    run()
