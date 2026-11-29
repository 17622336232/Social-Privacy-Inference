"""Compare direct self-review and its deterministic scope guard on new worlds."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_episode_extension import view
from scripts.v10_study import RESEARCH, StudyReader
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired
from src.study_io import load
from src.v10_episodes import score
from src.v10_identity_guard import guard


CORPUS = RESEARCH / "episode_identity_scope_challenge.json"
REFERENCE = RESEARCH / "episode_identity_scope_independent_reference.json"
PROTOCOL = RESEARCH / "identity_scope_registration.md"


def main():
    worlds = load(CORPUS)["worlds"]
    references = {row["id"]: row["events"] for row in load(REFERENCE)["worlds"]}
    if references.keys() != {w["id"] for w in worlds}:
        raise ValueError("Missing independent identity-scope reference")
    experiment = StudyReader("identity-scope")
    experiment.seal(worlds, [CORPUS, REFERENCE, PROTOCOL, Path(__file__), ROOT / "src/v10_identity_guard.py",
                             ROOT / "src/v10_episodes.py", ROOT / "scripts/v10_episode_extension.py",
                             ROOT / "scripts/v10_episode_pilot.py", ROOT / "scripts/v10_study.py"])
    detail, differences, rejected = {}, [], []
    for world in worlds:
        key = world["id"]
        refs = {"independent": references[key], "author": world["events"]}
        pages = world["pages"]

        def grade(answer):
            updated, actions = guard({"target": world["target"], "pages": pages}, answer)
            return {"scope_changes": actions, **{name: {"direct": score(answer, ref, pages),
                     "guarded": score(updated, ref, pages)} for name, ref in refs.items()}}

        first, draft = experiment.run_packet(key, "direct_draft", view(world, None, "direct_draft"), refs, grade)
        if first is None:
            continue
        final, _ = experiment.run_packet(key, "direct_review", view(world, draft, "direct_review"), refs, grade)
        if final is None:
            continue
        by_ref = final["metrics"]["independent"]
        before, after = (by_ref[a]["strict_events"]["f1"] for a in ("direct", "guarded"))
        if before is not None or after is not None:
            differences.append((after or 0) - (before or 0))
        rejected.append(by_ref["direct"]["fields"]["participation"]["value"]["fp"]
                        - by_ref["guarded"]["fields"]["participation"]["value"]["fp"])
        detail[key] = {"stratum": world["stratum"], "first": first["metrics"], "review": final["metrics"]}
    experiment.finish(len(worlds) * 2, {"worlds": detail,
        "paired_strict_f1_guarded_minus_direct": _paired(differences),
        "paired_participation_fp_direct_minus_guarded": _paired(rejected),
        "resource": cost_by_arm(experiment.receipts),
        "design": "New fictional development worlds. Both methods use the same raw full-text direct self-review, and the guard makes no model calls."})


if __name__ == "__main__":
    main()
