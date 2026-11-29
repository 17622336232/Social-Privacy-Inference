"""Apply the visible-scope guard to all frozen V10 full-text episode reports."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_episode_extension as extension, v10_episode_pilot as pilot
from scripts.v10_replay import inputs
from scripts.v10_study import LOCAL, RESULTS
from src.study_io import load, save
from src.v10_episodes import score
from src.v10_identity_guard import guard


def main():
    results = {}
    for track, module in (("episode-pilot", pilot), ("episode-extension", extension)):
        worlds = {r["id"]: r for r in load(module.CORPUS)["worlds"]}
        independent = {r["id"]: r["events"] for r in load(module.REFERENCE)["worlds"]}
        rows = []
        for path in sorted((LOCAL / track).glob("*/*/receipt.json")):
            receipt, visible, actual = inputs(path.parent)
            group = receipt["group"]
            raw_world = worlds[group]
            if visible["target"] != raw_world["target"] or visible["pages"] != raw_world["pages"]:
                raise ValueError("The replay is limited to the original public pages")
            patched, operations = guard({"target": visible["target"], "pages": visible["pages"]}, actual)
            cells = {}
            for name, ref in (("independent", independent[group]), ("author", raw_world["events"])):
                original = score(actual, ref, visible["pages"])
                if original != receipt["metrics"][name]:
                    raise ValueError("The frozen ordinal score changed")
                updated = score(patched, ref, visible["pages"])
                cells[name] = {"frozen_strict": original["strict_events"], "guarded_strict": updated["strict_events"]}
            rows.append({"group": group, "arm": receipt["arm"], "scores": cells, "changes": operations})
        results[track] = rows
    count = sum(len(row["changes"]) for rows in results.values() for row in rows)
    save(RESULTS / "identity_scope_replay.json", {"edits": count, "tracks": results,
         "scope": "Outcome-informed development replay; the rule reads model-visible original pages only. "
                  "Every historical receipt and original reference remains fixed."})
    print(f"Checked {sum(len(x) for x in results.values())} real receipts; {count} guarded fields.")


if __name__ == "__main__":
    main()
